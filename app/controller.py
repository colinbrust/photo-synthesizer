import asyncio
import logging
import time
from datetime import datetime, timedelta

from . import config, db
from .config import SetupConfig
from .hardware import MODE, build_hardware, take_photo

log = logging.getLogger("photo_synthesizer")


def _minutes(t: str) -> int:
    h, m = t.split(":")
    return int(h) * 60 + int(m)


def in_window(now_min: int, start: str, end: str) -> bool:
    s, e = _minutes(start), _minutes(end)
    if s == e:
        return False
    return s <= now_min < e if s < e else (now_min >= s or now_min < e)


class Busy(Exception):
    """The setup is in the middle of a photo or watering."""


class PinConflict(ValueError):
    pass


class SetupController:
    """Runs the schedule for one timelapse setup."""

    def __init__(self, setup_id: str, cfg: SetupConfig) -> None:
        self.id = setup_id
        self.config = cfg
        self.hw = build_hardware(cfg.pins)
        self.busy: str | None = None
        self._lock = asyncio.Lock()
        self._task: asyncio.Task | None = None
        # Restore from the activity log so a restart doesn't reset the schedule.
        # Any photo attempt counts, so failures still wait for the next interval.
        self.last_photo_at = db.last(setup_id, "photo")
        self.last_pump_at = db.last(setup_id, "pump", ok_only=True)
        self.last_error = db.last_error(setup_id)
        self.photo_count = db.count(setup_id, "photo")
        # Don't water twice if we restart within the same minute as the last watering.
        last_pump_try = db.last(setup_id, "pump")
        self._pump_fired: set[str] = {f"{last_pump_try:%Y-%m-%d %H:%M}"} if last_pump_try else set()

    # ---- lifecycle ----
    def start(self) -> None:
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
        self.hw.close()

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
        want = g.enabled and in_window(nm, g.on_time, g.off_time)
        if want != self.hw.grow_light.is_on:
            (self.hw.grow_light.on if want else self.hw.grow_light.off)()

        p = self.config.photo
        if p.enabled and in_window(nm, p.window_start, p.window_end):
            due = self.last_photo_at is None or now - self.last_photo_at >= timedelta(
                minutes=p.interval_minutes
            )
            if due:
                asyncio.create_task(self.take_photo())

        pu = self.config.pump
        hhmm = f"{now:%H:%M}"
        key = f"{now:%Y-%m-%d} {hhmm}"
        if pu.enabled and hhmm in pu.times and key not in self._pump_fired:
            self._pump_fired.add(key)
            asyncio.create_task(self.run_pump())

    # ---- actions (return False if another action is running) ----
    def _log(self, kind: str, at: datetime, error: Exception | None) -> None:
        if error:
            log.error("[%s] %s failed: %s", self.id, kind, error, exc_info=error)
        self.last_error = f"{kind}: {error}" if error else None
        try:
            db.record(self.id, kind, at, ok=error is None, error=str(error) if error else None)
        except Exception:
            log.exception("[%s] couldn't write to the activity log", self.id)

    async def take_photo(self) -> bool:
        if self._lock.locked():
            return False
        async with self._lock:
            self.busy = "photo"
            p = self.config.photo
            started = datetime.now()
            self.last_photo_at = started  # set on attempt so failures wait for next interval
            error: Exception | None = None
            try:
                if self.hw.shutter.pin is None:
                    raise RuntimeError("no GPIO pin set for the shutter")
                self.hw.film_light.on()
                await asyncio.sleep(p.light_lead_seconds)
                await asyncio.to_thread(
                    take_photo, self.hw.focus, self.hw.shutter, p.focus_seconds, p.press_seconds
                )
                await asyncio.sleep(p.light_tail_seconds)
                self.photo_count += 1
            except Exception as e:
                error = e
            finally:
                self.hw.film_light.off()
                self.busy = None
            self._log("photo", started, error)
        return True

    async def run_pump(self) -> bool:
        if self._lock.locked():
            return False
        async with self._lock:
            self.busy = "pump"
            started = datetime.now()
            error: Exception | None = None
            try:
                if self.hw.pump.pin is None:
                    raise RuntimeError("no GPIO pin set for the pump")
                self.hw.pump.on()
                await asyncio.sleep(self.config.pump.run_seconds)
                self.last_pump_at = started
            except Exception as e:
                error = e
            finally:
                self.hw.pump.off()
                self.busy = None
            self._log("pump", started, error)
        return True

    # ---- config ----
    def apply_config(self, cfg: SetupConfig) -> None:
        if cfg.pins != self.config.pins:
            if self.busy:
                raise Busy()
            self.hw.close()
            try:
                self.hw = build_hardware(cfg.pins)
            except Exception:
                self.hw = build_hardware(self.config.pins)  # put the old pins back
                raise
        self.config = cfg
        config.save(self.id, cfg)

    def status(self) -> dict:
        iso = lambda d: d.isoformat(timespec="seconds") if d else None
        return {
            "id": self.id,
            "name": self.config.name,
            "busy": self.busy,
            "relays": {n: {"on": r.is_on, "pin": r.pin} for n, r in self.hw.relays().items()},
            "last_photo_at": iso(self.last_photo_at),
            "photo_count": self.photo_count,
            "last_pump_at": iso(self.last_pump_at),
            "last_error": self.last_error,
        }


class Manager:
    """Holds every setup and makes sure no two setups share a GPIO pin."""

    def __init__(self) -> None:
        self.started = time.time()
        self.setups: dict[str, SetupController] = {}

    def start(self) -> None:
        db.init()
        for setup_id, cfg in config.load_all().items():
            self._check_pins(setup_id, cfg)
            self._add(setup_id, cfg)

    async def stop(self) -> None:
        for s in self.setups.values():
            await s.stop()

    def _add(self, setup_id: str, cfg: SetupConfig) -> SetupController:
        s = SetupController(setup_id, cfg)
        self.setups[setup_id] = s
        s.start()
        return s

    def _check_pins(self, setup_id: str, cfg: SetupConfig) -> None:
        for other in self.setups.values():
            if other.id == setup_id:
                continue
            for pin, output in cfg.pins.used().items():
                if pin in other.config.pins.used():
                    label = output.replace("_", " ")
                    raise PinConflict(f"GPIO {pin} ({label}) is already used by “{other.config.name}”")

    def get(self, setup_id: str) -> SetupController:
        return self.setups[setup_id]  # KeyError -> 404 in the API

    def create(self, name: str) -> SetupController:
        cfg = SetupConfig(name=name)  # starts with no pins connected, so it can't clash
        setup_id = config.new_setup_id(name)
        config.save(setup_id, cfg)
        return self._add(setup_id, cfg)

    def update(self, setup_id: str, cfg: SetupConfig) -> None:
        s = self.get(setup_id)
        self._check_pins(setup_id, cfg)
        s.apply_config(cfg)

    async def delete(self, setup_id: str) -> None:
        s = self.get(setup_id)
        if s.busy:
            raise Busy()
        await s.stop()
        del self.setups[setup_id]
        config.delete(setup_id)
        db.delete_setup(setup_id)  # a new setup with the same name mustn't inherit this history

    def overview(self) -> dict:
        return {
            "now": datetime.now().isoformat(timespec="seconds"),
            "uptime_seconds": int(time.time() - self.started),
            "hardware_mode": MODE,
            "setups": [s.status() for s in self.setups.values()],
        }
