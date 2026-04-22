"""
app/db/session.py

Async SQLAlchemy engine that works for both:
  - SQLite  (local dev, file = ./lunar_rover.db)
  - Postgres (GCP Cloud SQL, injected via DATABASE_URL env var)

SQLite WAL mode is enabled on startup for better read/write concurrency
without needing a separate Redis or connection pool.
"""
from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings

settings = get_settings()

# ── Engine ────────────────────────────────────────────────────────────────────
_engine_kwargs = {
    "echo": False,
    "future": True,
}

if settings.is_sqlite:
    # SQLite: single file, no pool needed
    _engine_kwargs["connect_args"] = {"check_same_thread": False}
else:
    # Postgres: connection pool for concurrent Cloud Run requests
    _engine_kwargs["pool_size"] = 5
    _engine_kwargs["max_overflow"] = 10
    _engine_kwargs["pool_pre_ping"] = True

engine = create_async_engine(settings.database_url, **_engine_kwargs)

# Enable WAL mode for SQLite (dramatically better concurrency)
if settings.is_sqlite:
    @event.listens_for(engine.sync_engine, "connect")
    def _set_wal(dbapi_conn, _):
        dbapi_conn.execute("PRAGMA journal_mode=WAL")
        dbapi_conn.execute("PRAGMA synchronous=NORMAL")
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)


async def init_db() -> None:
    """Create all tables on startup (idempotent)."""
    from app.db.models import Base
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


@asynccontextmanager
async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Context manager: opens session, commits on exit, rolls back on error."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency injection."""
    async with get_db_session() as session:
        yield session
