"""Setup configs. Each timelapse setup lives in its own file: setups/<id>.json."""

import json
import os
import re
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, Field, model_validator

# Project folder. Override with PHOTO_SYNTHESIZER_HOME (handy for testing against a scratch folder).
ROOT = Path(os.getenv("PHOTO_SYNTHESIZER_HOME") or Path(__file__).resolve().parent.parent)
SETUPS_DIR = ROOT / "setups"
LEGACY_CONFIG = ROOT / "config.json"
DATA_DIR = ROOT / "data"

TimeStr = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]
SetupId = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]*$")]

# Raspberry Pi BCM GPIO numbers that are safe to drive relays from.
GPIO_PINS = list(range(2, 28))
OUTPUTS = ("grow_light", "film_light", "pump", "focus", "shutter")


class Output(BaseModel):
    pin: int | None = Field(None, ge=2, le=27)  # None = not connected
    active_high: bool = False  # most relay boards switch on when the pin goes LOW


class Pins(BaseModel):
    grow_light: Output = Output()
    film_light: Output = Output()
    pump: Output = Output()
    focus: Output = Output()
    shutter: Output = Output(active_high=True)

    def used(self) -> dict[int, str]:
        """Map of pin number -> output name, for connected outputs only."""
        return {o.pin: name for name in OUTPUTS if (o := getattr(self, name)).pin is not None}

    @model_validator(mode="after")
    def _no_duplicate_pins(self):
        pins = [getattr(self, n).pin for n in OUTPUTS if getattr(self, n).pin is not None]
        if len(pins) != len(set(pins)):
            raise ValueError("Each output in a setup needs its own GPIO pin")
        return self


class GrowLight(BaseModel):
    enabled: bool = True
    on_time: TimeStr = "06:00"
    off_time: TimeStr = "20:00"


class Photo(BaseModel):
    enabled: bool = False
    interval_minutes: int = Field(60, ge=1, le=1440)
    window_start: TimeStr = "08:00"
    window_end: TimeStr = "18:00"
    light_lead_seconds: int = Field(3, ge=0, le=60)
    light_tail_seconds: int = Field(1, ge=0, le=60)
    focus_seconds: float = Field(1.0, ge=0, le=10)  # half-press before the shutter fires
    press_seconds: float = Field(1.0, ge=0.1, le=10)  # how long the shutter is held down


class Pump(BaseModel):
    enabled: bool = False
    times: list[TimeStr] = ["08:00"]
    run_seconds: int = Field(10, ge=1, le=300)  # hard cap: 5 minutes


class SetupConfig(BaseModel):
    name: str = Field("New setup", min_length=1, max_length=40)
    pins: Pins = Pins()
    grow_light: GrowLight = GrowLight()
    photo: Photo = Photo()
    pump: Pump = Pump()


def _path(setup_id: str) -> Path:
    return SETUPS_DIR / f"{setup_id}.json"


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "setup"


def new_setup_id(name: str) -> str:
    base, n = slugify(name), 1
    setup_id = base
    while _path(setup_id).exists():
        n += 1
        setup_id = f"{base}-{n}"
    return setup_id


def load_all() -> dict[str, SetupConfig]:
    SETUPS_DIR.mkdir(exist_ok=True)
    setups = {
        p.stem: SetupConfig.model_validate_json(p.read_text())
        for p in sorted(SETUPS_DIR.glob("*.json"))
    }
    if not setups:
        # First run: carry over the old single config.json if there is one.
        cfg = (
            SetupConfig.model_validate_json(LEGACY_CONFIG.read_text())
            if LEGACY_CONFIG.exists()
            else SetupConfig()
        )
        cfg.name = "Setup 1"
        # Pins from examples/test_pins.py and examples/test_intervalometer.py.
        cfg.pins = Pins(
            grow_light=Output(pin=17),
            film_light=Output(pin=27),
            pump=Output(pin=22),
            focus=Output(pin=5),
            shutter=Output(pin=6, active_high=True),
        )
        setup_id = new_setup_id(cfg.name)
        save(setup_id, cfg)
        setups = {setup_id: cfg}
    return setups


def save(setup_id: str, cfg: SetupConfig) -> None:
    SETUPS_DIR.mkdir(exist_ok=True)
    _path(setup_id).write_text(json.dumps(cfg.model_dump(), indent=2))


def delete(setup_id: str) -> None:
    _path(setup_id).unlink(missing_ok=True)
