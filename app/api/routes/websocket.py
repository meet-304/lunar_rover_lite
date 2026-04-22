"""app/api/routes/websocket.py"""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.core.logging import logger
from app.db.session import get_db_session
from app.db.models import MissionStatus
from app.mission.service import MissionService

router = APIRouter(tags=["WebSocket"])
_svc   = MissionService()

_STEP_MS = 80  # ms between frames — tunable


@router.websocket("/ws/mission/{mission_id}/telemetry")
async def telemetry(websocket: WebSocket, mission_id: str) -> None:
    """
    Stream rover traversal frames in real time.

    Frames: {"type": "telemetry", "payload": {"step": N, "lat": ..., "lon": ..., "progress_pct": ...}}
    Final:  {"type": "complete",  "payload": {"total_steps": N, "summary": {...}}}
    """
    await websocket.accept()
    logger.info("WS connected", id=mission_id)

    try:
        # Poll for completion (up to 120 s)
        for _ in range(240):
            async with get_db_session() as db:
                m = await _svc.get_mission(db, mission_id)
            if m.status == MissionStatus.COMPLETED:
                break
            if m.status == MissionStatus.FAILED:
                await websocket.send_json({
                    "type": "error",
                    "payload": {"detail": m.error_message or "Mission failed"},
                })
                return
            await asyncio.sleep(0.5)
        else:
            await websocket.send_json({"type": "error", "payload": {"detail": "Timeout"}})
            return

        path    = m.replanned_path_latlon or m.global_path_latlon or []
        summary = m.summary or {}
        total   = max(len(path) - 1, 1)

        for i, (lat, lon) in enumerate(path):
            try:
                await websocket.send_json({
                    "type": "telemetry",
                    "payload": {
                        "step": i,
                        "lat": lat,
                        "lon": lon,
                        "progress_pct": round(100.0 * i / total, 2),
                    },
                })
            except WebSocketDisconnect:
                return
            await asyncio.sleep(_STEP_MS / 1000.0)

        await websocket.send_json({
            "type": "complete",
            "payload": {"total_steps": len(path), "summary": summary},
        })

    except WebSocketDisconnect:
        logger.info("WS disconnected", id=mission_id)
    except Exception as exc:
        logger.error("WS error", id=mission_id, error=str(exc))
        try:
            await websocket.send_json({"type": "error", "payload": {"detail": str(exc)}})
        except Exception:
            pass
    finally:
        try:
            await websocket.close()
        except Exception:
            pass
