import logging
import time
from datetime import datetime

from .base import Camera, Relay

log = logging.getLogger("photo_synthesizer.dummy")


class DummyRelay(Relay):
    def __init__(self, name: str):
        self.name = name
        self._on = False

    def on(self) -> None:
        self._on = True
        log.info("[dummy] %s ON", self.name)

    def off(self) -> None:
        self._on = False
        log.info("[dummy] %s OFF", self.name)

    @property
    def is_on(self) -> bool:
        return self._on


class DummyCamera(Camera):
    def capture(self, model: str) -> str:
        time.sleep(1.5)  # pretend to shoot and transfer
        path = f"/photos/{datetime.now():%Y-%m-%d}/{model}_{datetime.now():%H%M%S}.arw"
        log.info("[dummy] captured %s", path)
        return path
