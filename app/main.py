import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse

from . import db, timelapse
from .config import Pump, SetupConfig
from .controller import PUMP_LOG_ID, Manager, SetupController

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
        raise HTTPException(404, "No connected setup with that id")


@app.get("/api/status")
def get_status():
    """Live status of every setup."""
    return manager.overview()


@app.get("/api/setups")
def list_setups():
    """Every setup (fixed: Setup 1-3), with settings for the ones that are connected."""
    return manager.all_setups()


@app.put("/api/setups/{setup_id}")
def update_setup(setup_id: str, cfg: SetupConfig):
    _setup(setup_id)
    manager.update(setup_id, cfg)
    return cfg


@app.get("/api/setups/{setup_id}/events")
def setup_events(setup_id: str, limit: int = Query(20, ge=1, le=500)):
    """Most recent photos and waterings for one setup, newest first."""
    _setup(setup_id)
    return db.recent(setup_id, limit)


@app.post("/api/setups/{setup_id}/actions/photo")
async def action_photo(setup_id: str):
    s = _setup(setup_id)
    if not await s.take_photo():
        raise HTTPException(409, "This setup is busy")
    return s.status()


@app.get("/api/pump")
def get_pump():
    """The shared water pump's settings."""
    return manager.pump.config


@app.put("/api/pump")
def put_pump(cfg: Pump):
    manager.pump.set_config(cfg)
    return cfg


@app.post("/api/pump/run")
async def run_pump():
    if not await manager.pump.run():
        raise HTTPException(409, "The pump is already running")
    return manager.pump.status()


@app.get("/api/pump/events")
def pump_events(limit: int = Query(20, ge=1, le=500)):
    return db.recent(PUMP_LOG_ID, limit)


@app.get("/api/setups/{setup_id}/jpegs")
def setup_jpegs(setup_id: str, after: int = Query(0, ge=0)):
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


@app.get("/live")
def live():
    """View-only timelapse page: safe to share, it can't change anything."""
    return FileResponse(STATIC / "live.html")
