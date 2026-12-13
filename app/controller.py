import asyncio
import logging
import time
from datetime import datetime, timedelta

from . import config, db, timelapse, wiring
from .config import Equipment, Pump, SetupConfig
from .hardware import MODE, Camera, RelayCamera, Relay, Rig, build_rig

log = logging.getLogger("photo_synthesizer")
WATCH_SECONDS = 10  # how often to look for new photos on the FTP server
PUMP_LOG_ID = "_pump"  # activity-log id for the shared pump (setup ids can't start with "_")


def _minutes(t: str) -> int:
    h, m = t.split(":")
    return int(h) * 60 + int(m)


def due_at(now: datetime, every_seconds: int) -> datetime:
    """When the most recent photo was due: every `every_seconds`, counted from midnight.

    So every 30 s = :00 and :30 of each minute, 15 min = :00, :15, :30, :45, 60 min = the top of each hour.
    The schedule follows the clock, not when the settings were saved.
    """
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    since = int((now - midnight).total_seconds())
    return midnight + timedelta(seconds=since - since % every_seconds)


def in_window(now_min: int, start: str, end: str) -> bool:
    s, e = _minutes(start), _minutes(end)
    if s == e:
        return False
    return s <= now_min < e if s < e else (now_min >= s or now_min < e)


def _iso(d: datetime | None) -> str | None:
    return d.isoformat(timespec="seconds") if d else None


def _relay_status(device_id: str, role: str, r: Relay) -> dict:
    return {"id": device_id, "label": wiring.label(device_id), "role": role, "gpio": r.pin, "on": r.is_on}


class SetupController:
    """Runs the schedule for one timelapse setup, using its fixed equipment from the rig."""

    def __init__(self, setup_id: str, name: str, equipment: Equipment, cfg: SetupConfig, rig: Rig) -> None:
        self.id = setup_id
        self.name = name
        self.equipment = equipment
        self.rig = rig
        self.config = cfg
        self.busy: str | None = None
        self._lock = asyncio.Lock()
        self._task: asyncio.Task | None = None
        eq = equipment
        self.grow_light: Relay | None = rig.grow_lights[eq.grow_light] if eq.grow_light else None
        self.film_light: Relay | None = rig.film_lights[eq.film_light] if eq.film_light else None
        self._camera_relays = rig.cameras[eq.camera] if eq.camera else None
        self._use_camera(cfg)
        # Restore from the activity log so a restart in the same minute doesn't take a second photo.
        self.last_photo_at = db.last(setup_id, "photo")
        self.last_error = db.last_error(setup_id)
        self.photo_count = db.count(setup_id, "photo")

    def _use_camera(self, cfg: SetupConfig) -> None:
        """The camera id (its FTP folder) comes from the settings, the relays from the equipment."""
        cam = self._camera_relays
        self.camera: Camera = RelayCamera(
            cfg.photo.camera, self.id, cam.focus if cam else None, cam.shutter if cam else None
        )

    def _owned(self) -> list[Relay]:
        relays = [r for r in (self.film_light, self.grow_light) if r]
        if self._camera_relays:
            relays += [self._camera_relays.focus, self._camera_relays.shutter]
        return relays

    # ---- lifecycle ----
    def start(self) -> None:
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
        for r in self._owned():
            r.off()

    async def _loop(self) -> None:
        while True:
            try:
                await self.tick()
            except Exception:
                log.exception("[%s] tick failed", self.id)
            await asyncio.sleep(1)

    # ---- scheduling ----
    async def tick(self) -> None:
        now = datetime.now()
        nm = now.hour * 60 + now.minute

        if self.busy != "photo":  # a photo switches the grow light off for the shot
            self._sync_grow_light(nm)

        p = self.config.photo
        if p.enabled and in_window(nm, p.window_start, p.window_end):
            due = due_at(now, p.every_seconds)
            # Fire once per due time, and only soon after it: a restart halfway through a
            # long interval waits for the next one. last_photo_at also survives restarts.
            fresh = (now - due).total_seconds() < min(p.every_seconds, 60)
            if fresh and (self.last_photo_at is None or self.last_photo_at < due):
                asyncio.create_task(self.take_photo())

    def _sync_grow_light(self, now_min: int) -> None:
        """Switch the grow light to what its schedule says. Only touches the relay if that's a change."""
        g = self.config.grow_light
        if self.grow_light:
            want = g.enabled and in_window(now_min, g.on_time, g.off_time)
            if want != self.grow_light.is_on:
                (self.grow_light.on if want else self.grow_light.off)()

    # ---- actions (return False if another action is running) ----
    def _log(self, kind: str, at: datetime, error: Exception | None, camera: str | None = None) -> None:
        if error:
            log.error("[%s] %s failed: %s", self.id, kind, error, exc_info=error)
        self.last_error = f"{kind}: {error}" if error else None
        try:
            db.record(self.id, kind, at, ok=error is None, error=str(error) if error else None, camera=camera)
        except Exception:
            log.exception("[%s] couldn't write to the activity log", self.id)

    async def take_photo(self) -> bool:
        if self._lock.locked():
            return False
        async with self._lock:
            self.busy = "photo"
            p = self.config.photo
            camera = self.camera
            lights = [self.film_light] if self.film_light else []
            # Only the film lights should light the shot: the grow light goes off for the photo.
            # If it's already off (e.g. for the night), its relay isn't touched at all.
            grow = self.grow_light if self.grow_light and self.grow_light.is_on else None
            started = datetime.now()
            self.last_photo_at = started  # set on attempt so a failure isn't retried until the next due time
            error: Exception | None = None
            try:
                if not self.equipment.camera:
                    raise RuntimeError("this setup has no camera")
                # Count back from the shutter: the grow light goes off grow_light_off_seconds before it,
                # the film lights come on light_lead_seconds before focusing starts.
                shot = p.before_shot_seconds(grow_light_on=grow is not None)
                steps = [(shot - p.grow_light_off_seconds, grow.off)] if grow else []
                steps += [(shot - p.focus_seconds - p.light_lead_seconds, light.on) for light in lights]
                elapsed = 0.0
                for at, switch in sorted(steps, key=lambda s: s[0]):  # stable: grow light first on a tie
                    await asyncio.sleep(at - elapsed)
                    elapsed = at
                    switch()
                await asyncio.sleep(shot - p.focus_seconds - elapsed)
                await camera.capture(p.focus_seconds, p.press_seconds)
                await asyncio.sleep(p.light_tail_seconds)
                self.photo_count += 1
            except Exception as e:
                error = e
            finally:
                for light in lights:
                    light.off()
                self.busy = None
                if grow:  # back to the schedule (on, unless its off time passed during the photo)
                    now = datetime.now()
                    self._sync_grow_light(now.hour * 60 + now.minute)
            self._log("photo", started, error, camera=camera.id)
        return True

    # ---- config ----
    def apply_config(self, cfg: SetupConfig) -> None:
        self._use_camera(cfg)  # camera id (FTP folder) may have changed
        self.config = cfg
        config.save(self.id, cfg)

    def status(self) -> dict:
        eq = self.equipment
        equipment = []
        if self._camera_relays:
            equipment += [
                _relay_status(eq.camera, "focus", self._camera_relays.focus),
                _relay_status(eq.camera, "shutter", self._camera_relays.shutter),
            ]
        if self.grow_light:
            equipment.append(_relay_status(eq.grow_light, "grow_light", self.grow_light))
        if self.film_light:
            equipment.append(_relay_status(eq.film_light, "film_light", self.film_light))
        ftp = timelapse.ftp_server()
        return {
            "id": self.id,
            "name": self.name,
            "busy": self.busy,
            "camera": {
                "id": self.camera.id,
                "device": eq.camera,
                "label": wiring.label(eq.camera) if eq.camera else None,
                "ftp": ftp.display(self.camera.ftp_folder) if ftp else None,
            },
            "equipment": equipment,
            "last_photo_at": _iso(self.last_photo_at),
            "photo_count": self.photo_count,
            "last_error": self.last_error,
        }


class PumpController:
    """The water pump, shared by every setup, with its own schedule (pump.json)."""

    def __init__(self, relay: Relay) -> None:
        self.relay = relay
        self.config: Pump = config.load_pump()
        self.busy = False
        self._lock = asyncio.Lock()
        self._task: asyncio.Task | None = None
        self.last_pump_at = db.last(PUMP_LOG_ID, "pump", ok_only=True)
        self.last_error = db.last_error(PUMP_LOG_ID)
        # Don't water twice if we restart within the same minute as the last watering.
        last_try = db.last(PUMP_LOG_ID, "pump")
        self._fired: set[str] = {f"{last_try:%Y-%m-%d %H:%M}"} if last_try else set()

    def start(self) -> None:
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
        self.relay.off()

    async def _loop(self) -> None:
        while True:
            try:
                now = datetime.now()
                key = f"{now:%Y-%m-%d %H:%M}"
                if self.config.enabled and f"{now:%H:%M}" in self.config.times and key not in self._fired:
                    self._fired.add(key)
                    asyncio.create_task(self.run())
            except Exception:
                log.exception("[pump] tick failed")
            await asyncio.sleep(1)

    async def run(self) -> bool:
        if self._lock.locked():
            return False
        async with self._lock:
            self.busy = True
            started = datetime.now()
            error: Exception | None = None
            try:
                self.relay.on()
                await asyncio.sleep(self.config.run_seconds)
                self.last_pump_at = started
            except Exception as e:
                error = e
                log.error("[pump] failed: %s", e, exc_info=e)
            finally:
                self.relay.off()
                self.busy = False
            self.last_error = f"pump: {error}" if error else None
            try:
                db.record(PUMP_LOG_ID, "pump", started, ok=error is None, error=str(error) if error else None)
            except Exception:
                log.exception("[pump] couldn't write to the activity log")
        return True

    def set_config(self, cfg: Pump) -> None:
        self.config = cfg
        config.save_pump(cfg)

    def status(self) -> dict:
        return {
            "busy": self.busy,
            "on": self.relay.is_on,
            "gpio": self.relay.pin,
            "last_pump_at": _iso(self.last_pump_at),
            "last_error": self.last_error,
        }


class Manager:
    """Holds the fixed setups (config.SETUPS) and the shared pump, and keeps each
    camera's JPEGs in step with its FTP folder. Setups without equipment aren't run."""

    def __init__(self) -> None:
        self.started = time.time()
        self.wiring = wiring.load()
        self.rig: Rig | None = None
        self.pump: PumpController | None = None
        self.setups: dict[str, SetupController] = {}
        self._watchers: dict[str, timelapse.Watcher] = {}  # by camera id
        self.ftp_errors: dict[str, str] = {}  # camera id -> last FTP error
        self._watch_task: asyncio.Task | None = None

    def start(self) -> None:
        log.info("Hardware mode: %s", MODE)
        db.init()
        self.rig = build_rig(self.wiring)
        self.pump = PumpController(self.rig.pump)
        self.pump.start()
        self._check_equipment()
        for setup_id, setup in config.SETUPS.items():
            if setup.equipment is None:
                continue
            s = SetupController(setup_id, setup.name, setup.equipment, config.load(setup_id), self.rig)
            self.setups[setup_id] = s
            s.start()
        self._watch_task = asyncio.create_task(self._watch_loop())

    async def stop(self) -> None:
        if self._watch_task:
            self._watch_task.cancel()
        for s in self.setups.values():
            await s.stop()
        if self.pump:
            await self.pump.stop()
        if self.rig:
            self.rig.close()

    async def _watch_loop(self) -> None:
        """Check every camera's FTP folder for new (or removed) JPEGs."""
        while True:
            server = timelapse.ftp_server()
            cameras = {s.camera.ftp_folder for s in self.setups.values()}
            self._watchers = {c: self._watchers.get(c) or timelapse.Watcher(c) for c in cameras}
            for camera, watcher in list(self._watchers.items()):
                if server is None:
                    break
                try:
                    await asyncio.to_thread(watcher.poll, server)
                    self.ftp_errors.pop(camera, None)
                except Exception as e:
                    if self.ftp_errors.get(camera) != str(e):
                        log.warning("FTP check for %s failed: %s", camera, e)
                    self.ftp_errors[camera] = str(e)
            await asyncio.sleep(WATCH_SECONDS)

    def _check_equipment(self) -> None:
        """Every piece of equipment in config.SETUPS must be in wiring.json, and used only once."""
        seen: dict[str, str] = {}
        for setup_id, setup in config.SETUPS.items():
            eq = setup.equipment or Equipment()
            for device, kind in ((eq.camera, "camera"), (eq.grow_light, "grow_light"), (eq.film_light, "film_light")):
                if device is None:
                    continue
                if self.wiring.kind(device) != kind:
                    raise ValueError(f"{setup_id}: there is no {kind.replace('_', ' ')} called “{device}” in wiring.json")
                if device in seen:
                    raise ValueError(f"{device} is used by both {seen[device]} and {setup_id}")
                seen[device] = setup_id

    def get(self, setup_id: str) -> SetupController:
        return self.setups[setup_id]  # KeyError -> 404 in the API

    def update(self, setup_id: str, cfg: SetupConfig) -> None:
        self.get(setup_id).apply_config(cfg)

    def all_setups(self) -> list[dict]:
        """Every setup, connected or not, with its settings."""
        return [
            {
                "id": setup_id,
                "name": setup.name,
                "active": setup_id in self.setups,
                "config": self.setups[setup_id].config if setup_id in self.setups else None,
            }
            for setup_id, setup in config.SETUPS.items()
        ]

    def overview(self) -> dict:
        return {
            "now": datetime.now().isoformat(timespec="seconds"),
            "uptime_seconds": int(time.time() - self.started),
            "hardware_mode": MODE,
            "ftp_configured": timelapse.ftp_server() is not None,
            "pump": self.pump.status() if self.pump else None,
            "setups": [
                {
                    **s.status(),
                    "jpegs": db.jpeg_stats(s.camera.ftp_folder),
                    "ftp_error": self.ftp_errors.get(s.camera.ftp_folder),
                }
                for s in self.setups.values()
            ],
        }
