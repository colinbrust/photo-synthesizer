import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import db, timelapse
from .config import GPIO_PINS, SetupConfig, SetupId
from .controller import Busy, Manager, PinConflict, SetupController

logging.basicConfig(level=logging.INFO)
manager = Manager()


@asynccontextmanager
async def lifespan(app: FastAPI):
    manager.start()
    yield
    await manager.stop()


app = FastAPI(title="Photo Synthesizer", lifespan=lifespan)
STATIC = Path(__file__).parent / "static"


def _setup(setup_id: str) -> SetupController:
    try:
        return manager.get(setup_id)
    except KeyError:
        raise HTTPException(404, "No setup with that id")


class NewSetup(BaseModel):
    name: str = Field(min_length=1, max_length=40)


@app.get("/api/status")
def get_status():
    """Live status of every setup."""
    return manager.overview()


@app.get("/api/setups")
def list_setups():
    """Every setup's config, plus the GPIO pins you can pick from."""
    return {
        "gpio_pins": GPIO_PINS,
        "setups": [{"id": s.id, "config": s.config} for s in manager.setups.values()],
    }


@app.post("/api/setups")
async def create_setup(body: NewSetup):
    s = manager.create(body.name)
    return {"id": s.id, "config": s.config}


@app.put("/api/setups/{setup_id}")
def update_setup(setup_id: SetupId, cfg: SetupConfig):
    _setup(setup_id)
    try:
        manager.update(setup_id, cfg)
    except PinConflict as e:
        raise HTTPException(409, str(e))
    except Busy:
        raise HTTPException(409, "Wait for the current photo or watering to finish before changing pins")
    except Exception as e:  # e.g. the pin is held by another program
        raise HTTPException(500, f"Couldn't set up the pins: {e}")
    return cfg


@app.delete("/api/setups/{setup_id}")
async def delete_setup(setup_id: SetupId):
    _setup(setup_id)
    try:
        await manager.delete(setup_id)
    except Busy:
        raise HTTPException(409, "Wait for the current photo or watering to finish")
    return {"deleted": setup_id}


@app.get("/api/setups/{setup_id}/events")
def setup_events(setup_id: SetupId, limit: int = Query(20, ge=1, le=500)):
    """Most recent photos and waterings for one setup, newest first."""
    _setup(setup_id)
    return db.recent(setup_id, limit)


@app.post("/api/setups/{setup_id}/actions/photo")
async def action_photo(setup_id: SetupId):
    s = _setup(setup_id)
    if not await s.take_photo():
        raise HTTPException(409, "This setup is busy")
    return s.status()


@app.post("/api/setups/{setup_id}/actions/pump")
async def action_pump(setup_id: SetupId):
    s = _setup(setup_id)
    if not await s.run_pump():
        raise HTTPException(409, "This setup is busy")
    return s.status()


@app.get("/api/setups/{setup_id}/jpegs")
def setup_jpegs(setup_id: SetupId, after: int = Query(0, ge=0)):
    """Every JPEG in the setup's camera folder on the FTP server, oldest first.
    Pass after=<last id> to get only newer ones."""
    return db.jpegs(_setup(setup_id).camera.ftp_folder, after)


@app.get("/api/jpegs/{jpeg_id}/preview")
def jpeg_preview(jpeg_id: int):
    j = db.jpeg(jpeg_id)
    path = timelapse.preview_path(j["camera"], j["path"]) if j else None
    if not path or not path.exists():
        raise HTTPException(404, "No preview for that photo")
    # A preview never changes (a replaced photo gets a new id), so the browser can keep it.
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=31536000, immutable"})


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")
