"""WildGuard API - AI early warning for human-wildlife conflict.

Run:  uvicorn app.main:app --reload --port 8000     (from /backend)
Docs: http://localhost:8000/docs
"""
import json
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from . import config, db
from .inference import get_engine
from .routers import alerts, circles, deterrents, farms, feedback, meta, pilot, predict, stats


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init()
    removed_media = db.cleanup_media(config.IMAGE_RETENTION_DAYS)
    if removed_media:
        print(f"Removed {removed_media} expired uploaded image(s)")
    try:
        get_engine()  # load model once at start-up so the first request is fast
    except FileNotFoundError:
        print("WARNING: no model found in backend/models - run ml/scripts/06_package_for_backend.py")
    yield


app = FastAPI(title="WildGuard API", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])
app.mount("/files", StaticFiles(directory=config.UPLOAD_DIR), name="files")

for r in (meta, farms, predict, alerts, feedback, circles, pilot, deterrents, stats):
    app.include_router(r.router, prefix="/api")
