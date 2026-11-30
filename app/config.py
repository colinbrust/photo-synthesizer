import json
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, Field

CONFIG_PATH = Path("config.json")

TimeStr = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]


class GrowLight(BaseModel):
    enabled: bool = True
    on_time: TimeStr = "06:00"
    off_time: TimeStr = "20:00"


class Photo(BaseModel):
    enabled: bool = False
    camera: Literal["a7r5", "a7r6", "a9_3"] = "a7r5"
    interval_minutes: int = Field(60, ge=1, le=1440)
    window_start: TimeStr = "08:00"
    window_end: TimeStr = "18:00"
    light_lead_seconds: int = Field(3, ge=0, le=60)
    light_tail_seconds: int = Field(1, ge=0, le=60)


class Pump(BaseModel):
    enabled: bool = False
    times: list[TimeStr] = ["08:00"]
    run_seconds: int = Field(10, ge=1, le=300)  # hard cap: 5 minutes


class Config(BaseModel):
    grow_light: GrowLight = GrowLight()
    photo: Photo = Photo()
    pump: Pump = Pump()


def load_config() -> Config:
    if CONFIG_PATH.exists():
        return Config.model_validate_json(CONFIG_PATH.read_text())
    return Config()


def save_config(cfg: Config) -> None:
    CONFIG_PATH.write_text(json.dumps(cfg.model_dump(), indent=2))
