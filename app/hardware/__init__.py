import os
from dataclasses import dataclass, field

from ..wiring import Line, Wiring
from .base import Relay
from .camera import Camera, RelayCamera
from .dummy import DummyRelay
from .shutter import take_photo

MODE = os.getenv("PHOTO_SYNTHESIZER_HARDWARE", "dummy")  # "dummy" or "gpio"
if MODE not in ("dummy", "gpio"):
    raise ValueError(f"Unknown PHOTO_SYNTHESIZER_HARDWARE mode: {MODE}")


@dataclass
class CameraRelays:
    focus: Relay
    shutter: Relay


@dataclass
class Rig:
    """Every relay in wiring.json, claimed once at startup and shared out to the setups."""

    cameras: dict[str, CameraRelays] = field(default_factory=dict)
    grow_lights: dict[str, Relay] = field(default_factory=dict)
    film_lights: dict[str, Relay] = field(default_factory=dict)
    pump: Relay | None = None

    def relays(self) -> list[Relay]:
        out = [r for c in self.cameras.values() for r in (c.focus, c.shutter)]
        out += [*self.grow_lights.values(), *self.film_lights.values()]
        return out + ([self.pump] if self.pump else [])

    def close(self) -> None:
        for relay in self.relays():
            relay.off()
            relay.close()


def _relay(name: str, line: Line) -> Relay:
    if MODE == "gpio":
        from .gpio import GpioRelay  # only import gpiozero on the Pi

        return GpioRelay(name, line.gpio, line.active_high)
    return DummyRelay(name, line.gpio)


def build_rig(wiring: Wiring) -> Rig:
    rig = Rig()
    try:
        for cam, c in wiring.cameras.items():
            rig.cameras[cam] = CameraRelays(_relay(f"{cam} focus", c.focus), _relay(f"{cam} shutter", c.shutter))
        for name, line in wiring.grow_lights.items():
            rig.grow_lights[name] = _relay(name, line)
        for name, line in wiring.film_lights.items():
            rig.film_lights[name] = _relay(name, line)
        rig.pump = _relay("pump", wiring.pump)
    except Exception:
        rig.close()  # free the pins we already grabbed
        raise
    return rig


__all__ = ["MODE", "Camera", "CameraRelays", "Relay", "RelayCamera", "Rig", "build_rig", "take_photo"]
