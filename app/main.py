"""
app/main.py — FastAPI application factory.

Run locally:  uvicorn app.main:app --reload
GCP deploys as a container via scripts/deploy_gcp.sh
"""
from __future__ import annotations
import os
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import get_settings
from app.core.exceptions import LunarRoverError, MissionNotFoundError
from app.core.logging import configure_logging, logger
from app.db.session import init_db
from app.api.routes.missions import router as mission_router
from app.api.routes.websocket import router as ws_router

settings = get_settings()

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    configure_logging(settings.log_level)
    logger.info("Starting", env=settings.app_env, db="sqlite" if settings.is_sqlite else "postgres")
    
    # --- Master Cost Map Sanity Check ---
    map_path = "/Volumes/Space/lunar_nav/lunar_rover_lite/app/data/master_cost_map_v4.tif" 
    if not os.path.exists(map_path):
        logger.error(f"🚨 CRITICAL WARNING: Cost map not found at '{map_path}'. Mission routing will fail!")
    else:
        size_gb = os.path.getsize(map_path) / (1024**3)
        logger.info(f"🗺️ Master Cost Map verified ({size_gb:.2f} GB)")
    # -----------------------------------------

    await init_db()
    yield
    logger.info("Shutdown")


def create_app() -> FastAPI:
    # 1. Create the folder for storing our generated images if it doesn't exist
    os.makedirs("static/patches", exist_ok=True)

    app = FastAPI(
        title="Lunar Rover Navigation API",
        description=(
            "AI-powered lunar navigation — SQLite locally, Postgres on GCP.\n\n"
            "Dual input (lat/lon or pixel→VRT), A*/Hybrid-A*/RRT* planning, "
            "D* Lite replanning, WebSocket telemetry, mineral analysis."
        ),
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # 2. Mount the static directory so React can access the images via URL
    app.mount("/static", StaticFiles(directory="static"), name="static")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(MissionNotFoundError)
    async def _not_found(req: Request, exc: MissionNotFoundError) -> JSONResponse:
        return JSONResponse(404, {"detail": str(exc)})

    @app.exception_handler(LunarRoverError)
    async def _domain(req: Request, exc: LunarRoverError) -> JSONResponse:
        logger.error("Domain error", path=req.url.path, error=str(exc))
        return JSONResponse(500, {"detail": str(exc)})

    app.include_router(mission_router)
    app.include_router(ws_router)

    @app.get("/health", tags=["System"])
    async def health() -> dict:
        return {
            "status": "ok",
            "db": "sqlite" if settings.is_sqlite else "postgres",
            "env": settings.app_env,
        }

    return app

app = create_app()