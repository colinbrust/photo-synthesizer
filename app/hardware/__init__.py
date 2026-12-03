import os
from dataclasses import dataclass

from .base import Camera, Relay


@dataclass
class Hardware:
    mode: str
    grow_light: Relay
    film_light: Relay
    pump: Relay
    camera: Camera


def build_hardware() -> Hardware:
    mode = os.getenv("PHOTO_SYNTHESIZER_HARDWARE", "dummy")
    if mode == "dummy":
        from .dummy import DummyCamera, DummyRelay

        return Hardware(
            mode,
            DummyRelay("grow_light"),
            DummyRelay("film_light"),
            DummyRelay("pump"),
            DummyCamera(),
        )
    # Later: add hardware/real.py with GpioRelay (gpiozero) and SonyCamera (Sony SDK),
    # then return them here when PHOTO_SYNTHESIZER_HARDWARE=real.
    raise ValueError(f"Unknown PHOTO_SYNTHESIZER_HARDWARE mode: {mode}")
