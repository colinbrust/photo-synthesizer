import asyncio
import logging
import time
from datetime import datetime

from . import config, db, timelapse, wiring
from .config import Equipment, Pump, SetupConfig
from .hardware import MODE, Camera, RelayCamera, Relay, Rig, build_rig

log = logging.getLogger("photo_synthesizer")
WATCH_SECONDS = 10  # how often to look for new photos on the FTP server
PUMP_LOG_ID = "_pump"  # activity-log id for the shared pump (setup ids can't start with "_")


def _minutes(t: str) -> int:
    h, m = t.split(":")
    return int(h) * 60 + int(m)


def on_the_clock(now_min: int, interval_minutes: int) -> bool:
    """True in the minutes a photo is due: every `interval_minutes`, counted from midnight.

    So every 1 min = each minute, 15 min = :00, :15, :30, :45, 60 min = the top of each hour.
    The schedule follows the clock, not when the settings were saved.
    """
    return now_min % interval_minutes == 0


def in_window(now_min: int, start: str, end: str) -> bool:
    s, e = _minutes(start), _minutes(end)
    if s == e:
        return False
    return s <= now_min < e if s < e else (now_min >= s or now_min < e)


class Busy(Exception):
    """The setup or pump is in the middle of a photo or watering."""


class EquipmentConflict(ValueError):
    """Equipment that doesn't exist in wiring.json, or that another setup already uses."""


def _iso(d: datetime | None) -> str | None:
    return d.isoformat(timespec="seconds") if d else None


def _relay_status(device_id: str, role: str, r: Relay) -> dict:
    return {"id": device_id, "label": wiring.label(device_id), "role": role, "gpio": r.pin, "on": r.is_on}


class SetupController:
    """Runs the schedule for one timelapse setup, using the equipment it picked from the rig."""

    def __init__(self, setup_id: str, cfg: SetupConfig, rig: Rig) -> None:
        self.id = setup_id
        self.rig = rig
        self.config = cfg
        self.busy: str | None = None
        self._lock = asyncio.Lock()
        self._task: asyncio.Task | None = None
        self._use(cfg)
        # Restore from the activity log so a restart in the same minute doesn't take a second photo.
        self.last_photo_at = db.last(setup_id, "photo")
        self.last_error = db.last_error(setup_id)
        self.photo_count = db.count(setup_id, "photo")

    def _use(self, cfg: SetupConfig) -> None:
        """Point at the relays for the equipment in cfg."""
        eq = cfg.equipment
        self.grow_light: Relay | None = self.rig.grow_lights.get(eq.grow_light) if eq.grow_light else None
        self.film_lights: dict[str, Relay] = {f: self.rig.film_lights[f] for f in eq.film_lights}
        cam = self.rig.cameras.get(eq.camera) if eq.camera else None
        self.camera: Camera = RelayCamera(
            cfg.photo.camera, self.id, cam.focus if cam else None, cam.shutter if cam else None
        )

    def _owned(self) -> list[Relay]:
        relays = [*self.film_lights.values()] + ([self.grow_light] if self.grow_light else [])
        if isinstance(self.camera, RelayCamera) and self.camera.shutter:
            relays += [self.camera.focus, self.camera.shutter]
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

        g = self.config.grow_light
        if self.grow_light:
            want = g.enabled and in_window(nm, g.on_time, g.off_time)
            if want != self.grow_light.is_on:
                (self.grow_light.on if want else self.grow_light.off)()

        p = self.config.photo
        if p.enabled and in_window(nm, p.window_start, p.window_end) and on_the_clock(nm, p.interval_minutes):
            # One photo per due minute: skip if we already tried this minute (also after a restart).
            this_minute = now.replace(second=0, microsecond=0)
            if self.last_photo_at is None or self.last_photo_at < this_minute:
                asyncio.create_task(self.take_photo())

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
            lights = list(self.film_lights.values())
            started = datetime.now()
            self.last_photo_at = started  # set on attempt so a failure isn't retried until the next due minute
            error: Exception | None = None
            try:
                if not self.config.equipment.camera:
                    raise RuntimeError("no camera picked for this setup")
                for light in lights:
                    light.on()
                await asyncio.sleep(p.light_lead_seconds)
                await camera.capture(p.focus_seconds, p.press_seconds)
                await asyncio.sleep(p.light_tail_seconds)
                self.photo_count += 1
            except Exception as e:
                error = e
            finally:
                for light in lights:
                    light.off()
                self.busy = None
            self._log("photo", started, error, camera=camera.id)
        return True

    # ---- config ----
    def apply_config(self, cfg: SetupConfig) -> None:
        if cfg.equipment != self.config.equipment:
            if self.busy:
                raise Busy()
            old = self._owned()
            self._use(cfg)
            kept = {id(r) for r in self._owned()}
            for r in old:  # switch off anything this setup no longer uses
                if id(r) not in kept:
                    r.off()
        else:
            self._use(cfg)  # camera id (FTP folder) may have changed
        self.config = cfg
        config.save(self.id, cfg)

    def status(self) -> dict:
        eq = self.config.equipment
        equipment = []
        if eq.camera and isinstance(self.camera, RelayCamera) and self.camera.shutter:
            equipment += [
                _relay_status(eq.camera, "focus", self.camera.focus),
                _relay_status(eq.camera, "shutter", self.camera.shutter),
            ]
        if self.grow_light:
            equipment.append(_relay_status(eq.grow_light, "grow_light", self.grow_light))
        equipment += [_relay_status(f, "film_light", r) for f, r in self.film_lights.items()]
        ftp = timelapse.ftp_server()
        return {
            "id": self.id,
            "name": self.config.name,
            "busy": self.busy,
            "camera": {
                "id": self.camera.id,
                "device": eq.camera,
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
    """Holds every setup and the shared pump, makes sure no two setups use the same
    equipment, and keeps each camera's JPEGs in step with its FTP folder."""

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
        for setup_id, cfg in config.load_all().items():
            # A hand-edited file could name equipment that's gone or taken: drop just those items.
            problems = self._equipment_problems(setup_id, cfg.equipment)
            if problems:
                for msg in problems.values():
                    log.warning("[%s] %s, so it was removed from this setup", setup_id, msg)
                eq = cfg.equipment
                cfg.equipment = Equipment(
                    camera=None if eq.camera in problems else eq.camera,
                    grow_light=None if eq.grow_light in problems else eq.grow_light,
                    film_lights=[f for f in eq.film_lights if f not in problems],
                )
                config.save(setup_id, cfg)
            self._add(setup_id, cfg)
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

    def _add(self, setup_id: str, cfg: SetupConfig) -> SetupController:
        s = SetupController(setup_id, cfg, self.rig)
        self.setups[setup_id] = s
        s.start()
        return s

    def used_by(self) -> dict[str, str]:
        """device id -> id of the setup using it."""
        return {d: s.id for s in self.setups.values() for d in s.config.equipment.ids()}

    def _equipment_problems(self, setup_id: str, eq: Equipment) -> dict[str, str]:
        """device id -> what's wrong with picking it for this setup (empty if all fine)."""
        problems: dict[str, str] = {}
        expected = [(eq.camera, "camera"), (eq.grow_light, "grow_light")] + [(f, "film_light") for f in eq.film_lights]
        for device, kind in expected:
            if device is None:
                continue
            if self.wiring.kind(device) != kind:
                problems[device] = f"there is no {kind.replace('_', ' ')} called “{device}” in wiring.json"
                continue
            owner = self.used_by().get(device)
            if owner and owner != setup_id:
                problems[device] = f"{wiring.label(device)} is already used by “{self.setups[owner].config.name}”"
        return problems

    def get(self, setup_id: str) -> SetupController:
        return self.setups[setup_id]  # KeyError -> 404 in the API

    def create(self, name: str) -> SetupController:
        cfg = SetupConfig(name=name)  # starts with no equipment, so it can't clash
        setup_id = config.new_setup_id(name)
        config.save(setup_id, cfg)
        return self._add(setup_id, cfg)

    def update(self, setup_id: str, cfg: SetupConfig) -> None:
        s = self.get(setup_id)
        problems = self._equipment_problems(setup_id, cfg.equipment)
        if problems:
            raise EquipmentConflict("; ".join(problems.values()))
        s.apply_config(cfg)

    async def delete(self, setup_id: str) -> None:
        s = self.get(setup_id)
        if s.busy:
            raise Busy()
        await s.stop()
        del self.setups[setup_id]
        config.delete(setup_id)
        db.delete_setup(setup_id)  # a new setup with the same name mustn't inherit this history

    def catalog(self) -> list[dict]:
        """Every piece of wired-up equipment, with its pins and which setup (if any) uses it."""
        used = self.used_by()
        out = []
        for cam, c in self.wiring.cameras.items():
            out.append({
                "id": cam, "kind": "camera", "label": wiring.label(cam), "used_by": used.get(cam),
                "gpio": [c.focus.gpio, c.shutter.gpio], "header_pin": [c.focus.header_pin, c.shutter.header_pin],
            })
        for kind, group in (("grow_light", self.wiring.grow_lights), ("film_light", self.wiring.film_lights)):
            for dev, line in group.items():
                out.append({
                    "id": dev, "kind": kind, "label": wiring.label(dev), "used_by": used.get(dev),
                    "gpio": [line.gpio], "header_pin": [line.header_pin],
                })
        p = self.wiring.pump
        out.append({"id": "pump", "kind": "pump", "label": "Water pump", "used_by": None,
                    "gpio": [p.gpio], "header_pin": [p.header_pin]})
        return out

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
