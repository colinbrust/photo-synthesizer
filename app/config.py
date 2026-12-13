"""Setup configs. The setups are fixed (SETUPS); each one's schedules live in setups/<id>.json."""

import json
import os
from pathlib import Path
from typing import Annotated, NamedTuple

from pydantic import BaseModel, Field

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
# Short camera name like "a7rv". Also used as a folder name, so lowercase letters, digits and dashes only.
CameraId = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]*$", max_length=32)]

PUMP_PATH = ROOT / "pump.json"  # the pump is shared by every setup


class Equipment(BaseModel):
    """Which wired-up equipment (names from wiring.json) a setup uses. None = not connected."""

    camera: str | None = None
    grow_light: str | None = None
    film_light: str | None = None  # one relay switches all of the setup's film lights

    def ids(self) -> list[str]:
        return [d for d in (self.camera, self.grow_light, self.film_light) if d]


class Setup(NamedTuple):
    name: str
    equipment: Equipment | None  # None = not connected yet: shown in the web page but not run


# The setups are fixed for now. Only Setup 1 is wired up.
SETUPS: dict[str, Setup] = {
    "setup-1": Setup("Setup 1", Equipment(camera="camera_1", grow_light="grow_light_1", film_light="film_lights_1")),
    "setup-2": Setup("Setup 2", None),
    "setup-3": Setup("Setup 3", None),
}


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
    """The schedules for one setup (its name and equipment are fixed, in SETUPS).
    Older files also hold a name and equipment: those are ignored."""

    grow_light: GrowLight = GrowLight()
    photo: Photo = Photo()


def _path(setup_id: str) -> Path:
    return SETUPS_DIR / f"{setup_id}.json"


def load(setup_id: str) -> SetupConfig:
    path = _path(setup_id)
    return SetupConfig.model_validate_json(path.read_text()) if path.exists() else SetupConfig()


def save(setup_id: str, cfg: SetupConfig) -> None:
    SETUPS_DIR.mkdir(exist_ok=True)
    _path(setup_id).write_text(json.dumps(cfg.model_dump(), indent=2))


def load_pump() -> Pump:
    if PUMP_PATH.exists():
        return Pump.model_validate_json(PUMP_PATH.read_text())
    # Before the pump was shared, each setup had its own pump settings: carry over the first enabled one.
    for p in sorted(SETUPS_DIR.glob("*.json")):
        old = json.loads(p.read_text()).get("pump")
        if old and old.get("enabled"):
            return Pump.model_validate(old)
    return Pump()


def save_pump(pump: Pump) -> None:
    PUMP_PATH.write_text(json.dumps(pump.model_dump(), indent=2))
