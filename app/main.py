from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from .config import Config
from .controller import Controller

controller = Controller()


@asynccontextmanager
async def lifespan(app: FastAPI):
    controller.start()
    yield
    await controller.stop()


app = FastAPI(title="Photo Synthesizer", lifespan=lifespan)
STATIC = Path(__file__).parent / "static"


@app.get("/api/status")
def get_status():
    return controller.status()


@app.get("/api/config")
def get_config():
    return controller.config


@app.put("/api/config")
def put_config(cfg: Config):
    controller.set_config(cfg)
    return cfg


@app.post("/api/actions/photo")
async def action_photo():
    if not await controller.take_photo():
        raise HTTPException(409, "System is busy")
    return controller.status()


@app.post("/api/actions/pump")
async def action_pump():
    if not await controller.run_pump():
        raise HTTPException(409, "System is busy")
    return controller.status()


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")
