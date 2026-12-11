"""What each GPIO pin is wired to, read from wiring.json in the project folder.

The wiring is fixed: setups pick equipment by name ("camera_2", "film_light_2_3"), never by pin.
"""

import re
from pathlib import Path

from pydantic import BaseModel, Field, model_validator

WIRING_PATH = Path(__file__).resolve().parent.parent / "wiring.json"

# Physical header pin -> BCM GPIO number for the Pi's 40-pin header
# (power, ground and the ID EEPROM pins GPIO 0/1 aren't usable for relays).
HEADER = {
    3: 2, 5: 3, 7: 4, 8: 14, 10: 15, 11: 17, 12: 18, 13: 27, 15: 22, 16: 23, 18: 24, 19: 10, 21: 9,
    22: 25, 23: 11, 24: 8, 26: 7, 29: 5, 31: 6, 32: 12, 33: 13, 35: 19, 36: 16, 37: 26, 38: 20, 40: 21,
}

MAX_FILM_LIGHTS = 4  # per setup


class Line(BaseModel):
    """One relay: the GPIO it's driven from."""

    gpio: int = Field(ge=2, le=27)
    header_pin: int
    active_high: bool = False  # most relay boards switch on when the pin goes LOW

    @model_validator(mode="after")
    def _header_matches(self):
        if HEADER.get(self.header_pin) != self.gpio:
            raise ValueError(f"header pin {self.header_pin} is not GPIO {self.gpio}")
        return self


class CameraLines(BaseModel):
    focus: Line
    shutter: Line


class Wiring(BaseModel):
    cameras: dict[str, CameraLines]
    grow_lights: dict[str, Line]
    film_lights: dict[str, Line]
    pump: Line

    @model_validator(mode="after")
    def _each_pin_once(self):
        seen: dict[int, str] = {}
        for name, line in self.lines():
            if line.gpio in seen:
                raise ValueError(f"GPIO {line.gpio} is used by both {seen[line.gpio]} and {name}")
            seen[line.gpio] = name
        ids = [*self.cameras, *self.grow_lights, *self.film_lights]
        if len(ids) != len(set(ids)):
            raise ValueError("Every piece of equipment needs a different name")
        return self

    def lines(self):
        """(name, line) for every relay, e.g. ("camera_1 shutter", Line(...))."""
        for cam, c in self.cameras.items():
            yield f"{cam} focus", c.focus
            yield f"{cam} shutter", c.shutter
        yield from self.grow_lights.items()
        yield from self.film_lights.items()
        yield "pump", self.pump

    def kind(self, device_id: str) -> str | None:
        for kind, group in (("camera", self.cameras), ("grow_light", self.grow_lights), ("film_light", self.film_lights)):
            if device_id in group:
                return kind
        return None


def label(device_id: str) -> str:
    """camera_2 -> Camera 2, film_light_2_3 -> Film light 2.3."""
    if m := re.fullmatch(r"(.+)_(\d+)_(\d+)", device_id):
        return f"{m[1].replace('_', ' ').capitalize()} {m[2]}.{m[3]}"
    return device_id.replace("_", " ").capitalize()


def old_film_light_id(device_id: str) -> str:
    """Film lights used to be numbered 1-12 (film_light_5); now they're in groups of four (film_light_2_1)."""
    if m := re.fullmatch(r"film_light_(\d+)", device_id):
        n = int(m[1]) - 1
        return f"film_light_{n // MAX_FILM_LIGHTS + 1}_{n % MAX_FILM_LIGHTS + 1}"
    return device_id


def load() -> Wiring:
    return Wiring.model_validate_json(WIRING_PATH.read_text())
