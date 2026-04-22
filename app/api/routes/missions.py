"""app/api/routes/missions.py"""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import (
    LidarUpdateRequest, LidarUpdateResponse,
    MissionCreateRequest, MissionCreateResponse,
    MissionStatusResponse, MissionSummaryResponse,
)
from app.core.exceptions import MissionNotFoundError
from app.core.logging import logger
from app.db.session import get_db, get_db_session
from app.geo.vrt_handler import load_vrt
from app.mission.service import MissionService

router  = APIRouter(prefix="/mission", tags=["Mission"])
_svc    = MissionService()


@router.post("/create", response_model=MissionCreateResponse,
             status_code=status.HTTP_202_ACCEPTED)
async def create_mission(
    body: MissionCreateRequest,
    bg:   BackgroundTasks,
    db:   Annotated[AsyncSession, Depends(get_db)],
) -> MissionCreateResponse:
    """
    Create a mission. Two input modes:

    **Mode 1 — lat/lon:**
    ```json
    {"start": {"lat": -10, "lon": 20}, "goal": {"lat": -5, "lon": 30}}
    ```
    **Mode 2 — image pixel:**
    ```json
    {"start_pixel": {"x": 256, "y": 128}, "goal_pixel": {"x": 512, "y": 384},
     "vrt_file": "/Volumes/LunarData/lunar_image.vrt"}
    ```
    """
    if body.input_mode == "latlon":
        s_lat, s_lon = body.start.lat, body.start.lon
        g_lat, g_lon = body.goal.lat,  body.goal.lon
        s_px = g_px = vrt = None
    else:
        try:
            h = load_vrt(body.vrt_file)
            s_lat, s_lon = h.pixel_to_geo(body.start_pixel.x, body.start_pixel.y)
            g_lat, g_lon = h.pixel_to_geo(body.goal_pixel.x,  body.goal_pixel.y)
        except Exception as exc:
            raise HTTPException(422, detail=f"VRT conversion failed: {exc}")
        s_px = {"x": body.start_pixel.x, "y": body.start_pixel.y}
        g_px = {"x": body.goal_pixel.x,  "y": body.goal_pixel.y}
        vrt  = body.vrt_file

    mission = await _svc.create_mission(db, s_lat, s_lon, g_lat, g_lon,
                                        s_px, g_px, vrt)
    bg.add_task(_run_bg, mission.id)
    return MissionCreateResponse(
        mission_id=mission.id, status=mission.status,
        input_mode=body.input_mode,
        start_lat=s_lat, start_lon=s_lon,
        goal_lat=g_lat,  goal_lon=g_lon,
    )


@router.get("/{mission_id}/status", response_model=MissionStatusResponse)
async def get_status(
    mission_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MissionStatusResponse:
    try:
        m = await _svc.get_mission(db, mission_id)
    except MissionNotFoundError as exc:
        raise HTTPException(404, str(exc))
    return MissionStatusResponse(
        mission_id=m.id, status=m.status,
        algorithm_used=m.algorithm_used,
        error_message=m.error_message,
        created_at=m.created_at.isoformat(),
        updated_at=m.updated_at.isoformat(),
    )


@router.get("/{mission_id}/summary", response_model=MissionSummaryResponse)
async def get_summary(
    mission_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MissionSummaryResponse:
    try:
        m = await _svc.get_mission(db, mission_id)
    except MissionNotFoundError as exc:
        raise HTTPException(404, str(exc))
    if m.status != "completed":
        raise HTTPException(409, f"Mission not completed yet (status: {m.status})")
    return MissionSummaryResponse(
        mission_id=m.id, summary=m.summary or {},
        global_path_latlon=m.global_path_latlon,
        replanned_path_latlon=m.replanned_path_latlon,
    )


@router.get("/{mission_id}/path")
async def export_geojson(
    mission_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    use_replanned: bool = Query(default=False),
) -> dict:
    """Export path as GeoJSON LineString."""
    try:
        m = await _svc.get_mission(db, mission_id)
    except MissionNotFoundError as exc:
        raise HTTPException(404, str(exc))
    path = (m.replanned_path_latlon if use_replanned and m.replanned_path_latlon
            else m.global_path_latlon)
    if not path:
        raise HTTPException(404, "No path available yet.")
    return {
        "type": "Feature",
        "properties": {
            "mission_id": mission_id,
            "algorithm": m.algorithm_used,
            "n_waypoints": len(path),
            "replanning_triggered": m.replanning_triggered,
        },
        "geometry": {
            "type": "LineString",
            "coordinates": [[lon, lat] for lat, lon in path],
        },
    }


@router.post("/{mission_id}/lidar", response_model=LidarUpdateResponse)
async def lidar_update(
    mission_id: str,
    body: LidarUpdateRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> LidarUpdateResponse:
    """Push LiDAR obstacles and trigger D* Lite replanning."""
    if body.mission_id != mission_id:
        raise HTTPException(400, "mission_id mismatch.")
    try:
        obstacles = [o.model_dump() for o in body.obstacles]
        _, n = await _svc.apply_lidar_update(db, mission_id, body.current_step, obstacles)
    except MissionNotFoundError as exc:
        raise HTTPException(404, str(exc))
    except Exception as exc:
        raise HTTPException(500, f"Replan failed: {exc}")
    return LidarUpdateResponse(
        mission_id=mission_id, replanned=True,
        new_path_length=n, message="D* Lite replanning complete.",
    )


@router.get("", tags=["Mission"])
async def list_missions(
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> list:
    missions = await _svc.list_missions(db, limit=limit, offset=offset)
    return [
        {"mission_id": m.id, "status": m.status,
         "algorithm_used": m.algorithm_used,
         "start": {"lat": m.start_lat, "lon": m.start_lon},
         "goal":  {"lat": m.goal_lat,  "lon": m.goal_lon},
         "created_at": m.created_at.isoformat()}
        for m in missions
    ]


@router.delete("/{mission_id}", status_code=204, response_model=None)
async def delete_mission(
    mission_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    try:
        m = await _svc.get_mission(db, mission_id)
    except MissionNotFoundError as exc:
        raise HTTPException(404, str(exc))
    await db.delete(m)


async def _run_bg(mission_id: str) -> None:
    async with get_db_session() as db:
        try:
            await _svc.run_pipeline(db, mission_id)
        except Exception as exc:
            logger.error("BG pipeline error", id=mission_id, error=str(exc))
