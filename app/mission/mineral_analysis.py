"""app/mission/mineral_analysis.py"""
from __future__ import annotations
from dataclasses import dataclass
from typing import List, Tuple
import rasterio
import numpy as np
from app.core.logging import logger

LatLon = Tuple[float, float]

@dataclass
class MineralReport:
    hydrogen_mean: float; hydrogen_exposure_pct: float
    iron_mean: float;     iron_exposure_pct: float
    thorium_mean: float;  thorium_exposure_pct: float

def _sample_tif(tif_path: str, path_coords: List[LatLon]) -> np.ndarray:
    """Sample exact values from a GeoTIFF along a list of (lat, lon) coordinates."""
    try:
        with rasterio.open(tif_path) as dataset:
            # Rasterio expects (Longitude, Latitude) for sampling
            lon_lats = [(lon, lat) for lat, lon in path_coords]
            
            # Sample the tif file at exactly those coordinates
            samples = [val[0] for val in dataset.sample(lon_lats)]
            return np.array(samples, dtype=np.float32)
    except Exception as e:
        logger.error(f"Failed to read mineral TIF at {tif_path}: {e}")
        return np.array([])

def _exp(vals: np.ndarray) -> float:
    """Calculate the percentage of the path that exceeds a certain threshold."""
    if vals.size == 0: return 0.0
    t = vals.mean() + 0.5 * vals.std()
    return float((vals > t).mean() * 100)

def analyze_minerals(path: List[LatLon], h_path: str, fe_path: str, th_path: str) -> MineralReport:
    """Reads three TIF files and returns the mineral exposure along the rover path."""
    if not path:
        return MineralReport(0, 0, 0, 0, 0, 0)
    
    h = _sample_tif(h_path, path)
    fe = _sample_tif(fe_path, path)
    th = _sample_tif(th_path, path)
    
    # Safely handle means if a file was missing
    h_mean = float(h.mean()) if h.size > 0 else 0.0
    fe_mean = float(fe.mean()) if fe.size > 0 else 0.0
    th_mean = float(th.mean()) if th.size > 0 else 0.0

    logger.info("Mineral TIFs Sampled", h_mean=round(h_mean, 4), fe_mean=round(fe_mean, 4))
    
    return MineralReport(
        h_mean, _exp(h),
        fe_mean, _exp(fe),
        th_mean, _exp(th),
    )