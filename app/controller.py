import asyncio
import logging
import time
from datetime import datetime, timedelta

from .config import Config, load_config, save_config
from .hardware import build_hardware

log = logging.getLogger("photo_synthesizer")


def _minutes(t: str) -> int:
    h, m = t.split(":")
    return int(h) * 60 + int(m)


def in_window(now_min: int, start: str, end: str) -> bool:
    s, e = _minutes(start), _minutes(end)
    if s == e:
        return False
    return s <= now_min < e if s < e else (now_min >= s or now_min < e)


class Controller:
    def __init__(self) -> None:
        self.config: Config = load_config()
        self.hw = build_hardware()
        self.started = time.time()
        self.busy: str | None = None
        self.last_photo_at: datetime | None = None
        self.last_photo_path: str | None = None
        self.last_pump_at: datetime | None = None
        self.last_error: str | None = None
        self._lock = asyncio.Lock()
        self._pump_fired: set[str] = set()
        self._task: asyncio.Task | None = None

    # ---- lifecycle ----
    def start(self) -> None:
        self._task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
        for relay in (self.hw.grow_light, self.hw.film_light, self.hw.pump):
            relay.off()

    async def _loop(self) -> None:
        while True:
            try:
                await self.tick()
            except Exception:
                log.exception("tick failed")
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
    async def take_photo(self) -> bool:
        if self._lock.locked():
            return False
        async with self._lock:
            self.busy = "photo"
            p = self.config.photo
            self.last_photo_at = datetime.now()  # set on attempt so failures wait for next interval
            try:
                self.hw.film_light.on()
                await asyncio.sleep(p.light_lead_seconds)
                self.last_photo_path = await asyncio.to_thread(self.hw.camera.capture, p.camera)
                await asyncio.sleep(p.light_tail_seconds)
                self.last_error = None
            except Exception as e:
                log.exception("photo failed")
                self.last_error = f"photo: {e}"
            finally:
                self.hw.film_light.off()
                self.busy = None
        return True

    async def run_pump(self) -> bool:
        if self._lock.locked():
            return False
        async with self._lock:
            self.busy = "pump"
            try:
                self.hw.pump.on()
                await asyncio.sleep(self.config.pump.run_seconds)
                self.last_pump_at = datetime.now()
                self.last_error = None
            except Exception as e:
                log.exception("pump failed")
                self.last_error = f"pump: {e}"
            finally:
                self.hw.pump.off()
                self.busy = None
        return True

    # ---- api helpers ----
    def set_config(self, cfg: Config) -> None:
        self.config = cfg
        save_config(cfg)

    def status(self) -> dict:
        iso = lambda d: d.isoformat(timespec="seconds") if d else None
        return {
            "now": iso(datetime.now()),
            "uptime_seconds": int(time.time() - self.started),
            "hardware_mode": self.hw.mode,
            "busy": self.busy,
            "camera": self.config.photo.camera,
            "relays": {
                "grow_light": self.hw.grow_light.is_on,
                "film_light": self.hw.film_light.is_on,
                "pump": self.hw.pump.is_on,
            },
            "last_photo_at": iso(self.last_photo_at),
            "last_photo_path": self.last_photo_path,
            "last_pump_at": iso(self.last_pump_at),
            "last_error": self.last_error,
        }
