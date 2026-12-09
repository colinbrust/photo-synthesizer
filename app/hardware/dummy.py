import logging

from .base import Relay

log = logging.getLogger("photo_synthesizer.dummy")


class DummyRelay(Relay):
    """Stands in for a real relay (on a laptop, or for an output that isn't connected)."""

    def __init__(self, name: str, pin: int | None = None):
        self.name = name
        self.pin = pin
        self._on = False

    def on(self) -> None:
        self._on = True
        log.info("[dummy] %s (pin %s) ON", self.name, self.pin)

    def off(self) -> None:
        self._on = False
        log.info("[dummy] %s (pin %s) OFF", self.name, self.pin)

    @property
    def is_on(self) -> bool:
        return self._on
