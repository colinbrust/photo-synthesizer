import os
from dataclasses import dataclass

from ..config import OUTPUTS, Pins
from .base import Relay
from .camera import Camera, RelayCamera
from .dummy import DummyRelay
from .shutter import take_photo

MODE = os.getenv("PHOTO_SYNTHESIZER_HARDWARE", "dummy")  # "dummy" or "gpio"
if MODE not in ("dummy", "gpio"):
    raise ValueError(f"Unknown PHOTO_SYNTHESIZER_HARDWARE mode: {MODE}")


@dataclass
class Hardware:
    grow_light: Relay
    film_light: Relay
    pump: Relay
    focus: Relay
    shutter: Relay

    def relays(self) -> dict[str, Relay]:
        return {name: getattr(self, name) for name in OUTPUTS}

    def close(self) -> None:
        for relay in self.relays().values():
            relay.off()
            relay.close()


def _relay(name: str, pin: int | None, active_high: bool) -> Relay:
    if MODE == "gpio" and pin is not None:
        from .gpio import GpioRelay  # only import gpiozero on the Pi

        return GpioRelay(name, pin, active_high)
    return DummyRelay(name, pin)


def build_hardware(pins: Pins) -> Hardware:
    relays: dict[str, Relay] = {}
    try:
        for n in OUTPUTS:
            out = getattr(pins, n)
            relays[n] = _relay(n, out.pin, out.active_high)
    except Exception:
        for r in relays.values():  # free the pins we already grabbed
            r.close()
        raise
    return Hardware(**relays)


__all__ = ["MODE", "Camera", "Hardware", "Relay", "RelayCamera", "build_hardware", "take_photo"]
