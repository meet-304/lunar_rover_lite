"""app/geo/patch_extractor.py"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Tuple

import numpy as np
import rasterio
from rasterio.transform import from_bounds
from rasterio.windows import from_bounds as win_from_bounds

from app.core.exceptions import DatasetNotFoundError, PatchExtractionError
from app.core.logging import logger


@dataclass
class PatchResult:
    array: np.ndarray
    transform: Any
    meta: Dict[str, Any] = field(default_factory=dict)

    @property
    def shape(self) -> Tuple[int, int]:
        return self.array.shape  # type: ignore[return-value]


def extract_patch(
    jp2_file: Any,  # 🔥 THE FIX: We accept the old file path here so it doesn't shift the coordinates...
    start_lat: float, start_lon: float,
    goal_lat: float,  goal_lon: float,
    padding_deg: float = 0.5,
) -> PatchResult:
    """Extract a bounding-box patch from the AI Master Cost Map (Ignoring JP2)."""
    
    # 🔥 ...but we completely IGNORE the jp2_file and HARDCODE the new AI map!
    p = Path("app/data/master_cost_map_v4.tif").resolve()
    
    if not p.exists():
        raise DatasetNotFoundError(f"AI Cost Map not found at: {p}")

    min_lat = min(start_lat, goal_lat) - padding_deg
    max_lat = max(start_lat, goal_lat) + padding_deg
    min_lon = min(start_lon, goal_lon) - padding_deg
    max_lon = max(start_lon, goal_lon) + padding_deg

    try:
        # VSI_CACHE speeds up BigTIFF reads
        with rasterio.Env(VSI_CACHE=True):
            with rasterio.open(p) as ds:
                window = win_from_bounds(
                    left=min_lon, bottom=min_lat,
                    right=max_lon, top=max_lat,
                    transform=ds.transform,
                )
                window = window.intersection(
                    rasterio.windows.Window(0, 0, ds.width, ds.height)
                )
                col_off = int(window.col_off)
                row_off = int(window.row_off)
                w = int(window.width)
                h = int(window.height)

                if w <= 0 or h <= 0:
                    raise PatchExtractionError("Empty window — check coordinate bounds.")

                # Read the AI Cost Map patch
                array = ds.read(
                    1, window=rasterio.windows.Window(col_off, row_off, w, h)
                ).astype(np.float32)

                patch_transform = from_bounds(min_lon, min_lat, max_lon, max_lat, w, h)
                meta = {
                    "crs": str(ds.crs), "nodata": ds.nodata,
                    "bounds": dict(min_lat=min_lat, max_lat=max_lat,
                                   min_lon=min_lon, max_lon=max_lon),
                }
    except PatchExtractionError:
        raise
    except Exception as e:
        raise PatchExtractionError(f"Cost Map read failed: {e}") from e

    logger.info("🗺️ AI Cost Map patch extracted", shape=array.shape)
    return PatchResult(array=array, transform=patch_transform, meta=meta)