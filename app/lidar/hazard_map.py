"""app/lidar/hazard_map.py"""
from __future__ import annotations
from typing import Any, Dict, List, Tuple
import numpy as np
from app.core.config import get_settings
from app.core.logging import logger


def generate_local_hazard_map(
    lidar_data: Dict[str, Any],
    patch_shape: Tuple[int, int],
    inflation_radius: int | None = None,
) -> np.ndarray:
    """Convert LiDAR obstacle list to a boolean hazard mask."""
    if inflation_radius is None:
        inflation_radius = get_settings().lidar_inflation_radius
    H, W = patch_shape
    mask = np.zeros((H, W), dtype=bool)
    for obs in lidar_data.get("obstacles", []):
        cx, cy = int(obs["x"]), int(obs["y"])
        r = int(obs["radius"]) + inflation_radius
        r0, r1 = max(0, cy-r), min(H, cy+r+1)
        c0, c1 = max(0, cx-r), min(W, cx+r+1)
        rows = np.arange(r0, r1); cols = np.arange(c0, c1)
        rr, cc = np.meshgrid(rows, cols, indexing="ij")
        within = np.sqrt((rr-cy)**2 + (cc-cx)**2) <= r
        mask[rr[within], cc[within]] = True
    logger.info("Hazard map", n_obstacles=len(lidar_data.get("obstacles", [])),
                hazard_cells=int(mask.sum()))
    return mask
