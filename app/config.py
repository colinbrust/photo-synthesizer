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
DATA_DIR = ROOT / "data"


def _load_env_file(path: Path) -> None:
    """Read KEY=value lines from .env (kept out of git, for secrets like the FTP password).

    Variables already set in the environment win.
    """
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))


_load_env_file(ROOT / ".env")

# Where the cameras upload their photos, e.g. ftp://camera:secret@192.168.7.133
# Each camera uploads into a folder named after its camera id.
FTP_URL = os.getenv("PHOTO_SYNTHESIZER_FTP_URL", "")

TimeStr = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]
SetupId = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]*$")]
# Short camera name like "a7rv". Also used as a folder name, so lowercase letters, digits and dashes only.
CameraId = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]*$", max_length=32)]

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
    camera: CameraId = "camera"  # which camera this setup uses, e.g. "a7rv"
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
    """Every saved setup. Empty on a fresh start: setups are created from the web page."""
    SETUPS_DIR.mkdir(exist_ok=True)
    return {
        p.stem: SetupConfig.model_validate_json(p.read_text())
        for p in sorted(SETUPS_DIR.glob("*.json"))
    }


def save(setup_id: str, cfg: SetupConfig) -> None:
    SETUPS_DIR.mkdir(exist_ok=True)
    _path(setup_id).write_text(json.dumps(cfg.model_dump(), indent=2))


def delete(setup_id: str) -> None:
    _path(setup_id).unlink(missing_ok=True)
