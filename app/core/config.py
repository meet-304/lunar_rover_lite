"""
app/core/config.py

Settings loaded from environment variables.
One codebase runs both locally (SQLite) and on GCP (Postgres).
The only thing that changes between environments is DATABASE_URL.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Database ──────────────────────────────────────────────────────────────
    # Local default: SQLite (no setup required)
    # GCP:           set to postgresql+asyncpg://... via Cloud Run env var
    database_url: str = "sqlite+aiosqlite:///./lunar_rover.db"

    # ── Dataset paths ──────────────────────────────────────────────────────────
    sldem_jp2_path: Path = Path("/Volumes/LunarData/SLDEM2015_512_60S_60N_000_360.JP2")
    crater_csv_path: Path = Path("/Volumes/LunarData/lunar_crater_database_robbins_2018.csv")
    hydrogen_dat: Path = Path("/Volumes/LunarData/hydrogenhd.dat")
    iron_dat: Path = Path("/Volumes/LunarData/ironhd.dat")
    thorium_dat: Path = Path("/Volumes/LunarData/thoriumhd.dat")
    default_vrt_path: Path = Path("/Volumes/LunarData/lunar_image.vrt")

    # ── App ───────────────────────────────────────────────────────────────────
    app_env: str = "development"
    log_level: str = "INFO"
    cors_origins: List[str] = ["http://localhost:3000", "http://localhost:5173"]

    # ── Planning ──────────────────────────────────────────────────────────────
    max_rrt_iterations: int = 3000
    path_simplification_tolerance: float = 1.0
    lidar_inflation_radius: int = 3

    # ── GCP (read at deploy time) ─────────────────────────────────────────────
    gcp_project_id: str = ""
    gcp_region: str = "us-central1"
    gcp_service_name: str = "lunar-rover-api"
    gcp_data_bucket: str = ""

    @property
    def is_sqlite(self) -> bool:
        return "sqlite" in self.database_url

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @field_validator("sldem_jp2_path", "crater_csv_path", mode="before")
    @classmethod
    def coerce_path(cls, v):
        return Path(v)


@lru_cache
def get_settings() -> Settings:
    return Settings()
