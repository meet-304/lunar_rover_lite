"""
app/db/models.py

ORM models that work with both SQLite (local) and PostgreSQL (GCP).
UUID is stored as String on SQLite, native UUID on Postgres.
"""
from __future__ import annotations

import enum
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, DateTime, Enum, Float, Integer, String, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class MissionStatus(str, enum.Enum):
    PENDING = "pending"
    PLANNING = "planning"
    SIMULATING = "simulating"
    REPLANNING = "replanning"
    COMPLETED = "completed"
    FAILED = "failed"


class Mission(Base):
    """
    Single navigation mission — persisted to SQLite locally, Postgres on GCP.
    All JSON columns hold plain Python dicts/lists (SQLAlchemy handles
    JSON serialisation for both dialects automatically).
    """
    __tablename__ = "missions"

    # String UUID works on both SQLite and Postgres
    id: Mapped[str] = mapped_column(
        String(36), primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    status: Mapped[MissionStatus] = mapped_column(
        Enum(MissionStatus), default=MissionStatus.PENDING, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # ── Coordinates ───────────────────────────────────────────────────────────
    start_lat: Mapped[Optional[float]] = mapped_column(Float)
    start_lon: Mapped[Optional[float]] = mapped_column(Float)
    goal_lat: Mapped[Optional[float]] = mapped_column(Float)
    goal_lon: Mapped[Optional[float]] = mapped_column(Float)

    # Image-pixel mode (nullable)
    start_pixel_x: Mapped[Optional[int]] = mapped_column(Integer)
    start_pixel_y: Mapped[Optional[int]] = mapped_column(Integer)
    goal_pixel_x: Mapped[Optional[int]] = mapped_column(Integer)
    goal_pixel_y: Mapped[Optional[int]] = mapped_column(Integer)
    vrt_file: Mapped[Optional[str]] = mapped_column(String(512))

    # ── Planning outputs ──────────────────────────────────────────────────────
    algorithm_used: Mapped[Optional[str]] = mapped_column(String(32))
    global_path_pixels: Mapped[Optional[dict]] = mapped_column(JSON)
    global_path_latlon: Mapped[Optional[dict]] = mapped_column(JSON)
    replanned_path_latlon: Mapped[Optional[dict]] = mapped_column(JSON)
    replanning_triggered: Mapped[bool] = mapped_column(default=False)

    # ── Summary ───────────────────────────────────────────────────────────────
    summary: Mapped[Optional[dict]] = mapped_column(JSON)

    # ── Error ─────────────────────────────────────────────────────────────────
    error_message: Mapped[Optional[str]] = mapped_column(Text)

    def __repr__(self) -> str:
        return f"<Mission id={self.id!r} status={self.status}>"
