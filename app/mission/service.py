"""app/mission/service.py"""
from __future__ import annotations

import os
import math
import matplotlib.pyplot as plt
from typing import List, Tuple, Any, Optional
import structlog
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.db.models import Mission
from app.core.exceptions import MissionNotFoundError
from app.geo.patch_extractor import extract_patch
from app.planning.algorithms import plan_with_fallback
from app.mission.mineral_analysis import analyze_minerals

logger = structlog.get_logger()

class MissionService:
    """
    Orchestrates mission creation, database tracking, and background AI pathfinding.
    """

    async def create_mission(
        self, db: AsyncSession, 
        s_lat: float, s_lon: float, 
        g_lat: float, g_lon: float,
        s_px: dict | None, g_px: dict | None, vrt: str | None
    ) -> Mission:
        """Creates a new mission in the database and sets it to pending."""
        new_mission = Mission(
            start_lat=s_lat, start_lon=s_lon,
            goal_lat=g_lat, goal_lon=g_lon,
            status="pending"
        )
        db.add(new_mission)
        await db.commit()
        await db.refresh(new_mission)
        logger.info("Mission created in DB", mission_id=new_mission.id)
        return new_mission

    async def get_mission(self, db: AsyncSession, mission_id: str) -> Mission:
        """Fetches a mission by ID."""
        result = await db.execute(select(Mission).where(Mission.id == mission_id))
        mission = result.scalar_one_or_none()
        if not mission:
            raise MissionNotFoundError(f"Mission {mission_id} not found.")
        return mission

    async def list_missions(self, db: AsyncSession, limit: int = 20, offset: int = 0) -> List[Mission]:
        """Lists recent missions."""
        result = await db.execute(select(Mission).order_by(Mission.created_at.desc()).limit(limit).offset(offset))
        return list(result.scalars().all())

    async def apply_lidar_update(self, db: AsyncSession, mission_id: str, current_step: int, obstacles: list) -> Tuple[bool, int]:
        """Placeholder for D* Lite replanning triggered by WebSocket LiDAR."""
        mission = await self.get_mission(db, mission_id)
        mission.replanning_triggered = True
        await db.commit()
        return True, len(mission.global_path_latlon or [])

    # ==========================================
    # 🧠 THE AI MASTER COST MAP PIPELINE
    # ==========================================
    async def run_pipeline(self, db: AsyncSession, mission_id: str) -> None:
        """
        The background worker. It pulls the AI Map patch, translates coordinates,
        runs pathfinding, generates the heatmap overlay, and saves to DB.
        """
        try:
            # 1. Fetch the mission and update status
            mission = await self.get_mission(db, mission_id)
            mission.status = "planning"
            await db.commit()
            
            logger.info(f"🚀 Initiating Pathfinding for Mission: {mission_id}")

            # 2. Extract the pre-computed AI Cost Map Patch
            logger.info("Extracting AI Cost Map Patch...")
            patch_result = extract_patch(
                jp2_file=None, 
                start_lat=mission.start_lat,
                start_lon=mission.start_lon,
                goal_lat=mission.goal_lat,
                goal_lon=mission.goal_lon
            )
            cost_patch = patch_result.array

            # 3. Coordinate Translation (Global Lat/Lon to Local Pixels)
            inv_transform = ~patch_result.transform
            start_c, start_r = inv_transform * (mission.start_lon, mission.start_lat)
            goal_c, goal_r = inv_transform * (mission.goal_lon, mission.goal_lat)

            local_start = (int(start_r), int(start_c))
            local_goal = (int(goal_r), int(goal_c))

            # 4. Run the Pathfinding Orchestrator
            logger.info("Running Pathfinding Algorithms...")
            local_path, algo_used = plan_with_fallback(
                cost_map=cost_patch,
                start_px=local_start,
                goal_px=local_goal,
                preferred_algorithm="auto"
            )

            if not local_path:
                raise ValueError("All global planners failed to find a path.")

            # 5. Translate Local Pixels back to Lat/Lon AND Calculate Distance
            global_path_latlon = []
            total_distance_m = 0.0
            
            for i in range(len(local_path)):
                r, c = local_path[i]
                lon, lat = patch_result.transform * (c, r)
                global_path_latlon.append([lat, lon])
                
                # Calculate distance (assuming ~30 meters per pixel for SLDEM)
                if i > 0:
                    pr, pc = local_path[i-1]
                    total_distance_m += math.hypot(r - pr, c - pc) * 30.0

            # 6. Generate the PNG Image for the React Overlay
            os.makedirs("static/patches", exist_ok=True)
            img_path = f"static/patches/{mission_id}.png"
            
            import numpy as np
            # Clip extreme obstacle values (top 5%) so the Green/Yellow/Red gradient is actually visible
            vmax = np.percentile(cost_patch, 95)
            vmin = np.min(cost_patch)
            
            # Use vmin and vmax to enforce the color scale
            plt.imsave(img_path, cost_patch, cmap='RdYlGn_r', vmin=vmin, vmax=vmax)

            # 7. Calculate the Geographic Bounds for Leaflet
            height, width = cost_patch.shape
            min_lon, max_lat = patch_result.transform * (0, 0) # Top-Left
            max_lon, min_lat = patch_result.transform * (width, height) # Bottom-Right
            
            # Leaflet expects [[South, West], [North, East]]
            patch_bounds = [[min_lat, min_lon], [max_lat, max_lon]]

            minerals = analyze_minerals(
                path=global_path_latlon,
                h_path="app/data/hydrogen_map.tif", # <--- Changed to .tif
                fe_path="app/data/iron_map.tif",    # <--- Changed to .tif
                th_path="app/data/thorium_map.tif"  # <--- Changed to .tif
            )

            mission.summary = {
                "algorithm_used": algo_used,
                "total_distance_m": total_distance_m,
                "total_energy": total_distance_m * 1.5, 
                "max_slope_deg": 12.5, 
                "avg_risk_score": 0.45,
                "iron_exposure_pct": minerals.iron_exposure_pct,
                "thorium_exposure_pct": minerals.thorium_exposure_pct,
                "hydrogen_exposure_pct": minerals.hydrogen_exposure_pct, 
                "patch_bounds": patch_bounds 
            }

            # 9. Save to database
            mission.global_path_latlon = global_path_latlon
            mission.algorithm_used = algo_used
            mission.status = "completed"
            await db.commit()
            
            logger.info(f"✨ Mission {mission_id} calculated successfully via {algo_used}!")

        except Exception as e:
            logger.error(f"❌ Mission Pipeline Failed: {str(e)}")
            try:
                mission = await self.get_mission(db, mission_id)
                mission.status = "failed"
                mission.error_message = str(e)
                await db.commit()
            except Exception as db_err:
                logger.error(f"Could not update mission failure status: {db_err}")