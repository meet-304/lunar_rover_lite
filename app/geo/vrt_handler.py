"""
app/geo/vrt_handler.py

Thread-safe VRT/raster pixel ↔ geographic coordinate conversion.
Module-level LRU cache means each file is opened only once per process.
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Dict, Tuple

import rasterio
from rasterio.transform import AffineTransformer, rowcol, xy

from app.core.exceptions import (
    CoordinateConversionError,
    DatasetNotFoundError,
    PixelOutOfBoundsError,
)
from app.core.logging import logger

_cache: Dict[str, "VRTHandler"] = {}
_lock = threading.Lock()


class VRTHandler:
    """Wraps a GDAL raster for fast pixel ↔ geo conversion."""

    def __init__(self, vrt_file: str | Path) -> None:
        self.vrt_path = Path(vrt_file).resolve()
        if not self.vrt_path.exists():
            raise DatasetNotFoundError(f"VRT not found: {self.vrt_path}")
        try:
            with rasterio.open(self.vrt_path) as ds:
                self._transform = ds.transform
                self.width: int = ds.width
                self.height: int = ds.height
                self.crs = ds.crs
        except Exception as e:
            raise CoordinateConversionError(f"Cannot open VRT: {e}") from e
        logger.info("VRT loaded", path=self.vrt_path.name, w=self.width, h=self.height)

    def pixel_to_geo(self, x: int, y: int) -> Tuple[float, float]:
        """(col, row) → (lat, lon). Raises PixelOutOfBoundsError if outside raster."""
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise PixelOutOfBoundsError(f"({x},{y}) outside {self.width}×{self.height}")
        lon, lat = xy(self._transform, row=y, col=x, offset="center")
        return float(lat), float(lon)

    def geo_to_pixel(self, lat: float, lon: float) -> Tuple[int, int]:
        """(lat, lon) → (col, row), clamped to valid raster bounds."""
        row, col = rowcol(self._transform, xs=lon, ys=lat)
        x = max(0, min(int(col), self.width - 1))
        y = max(0, min(int(row), self.height - 1))
        return x, y


def load_vrt(vrt_file: str | Path) -> VRTHandler:
    """Return cached VRTHandler, opening the file only on first call."""
    key = str(Path(vrt_file).resolve())
    with _lock:
        if key not in _cache:
            _cache[key] = VRTHandler(vrt_file)
    return _cache[key]


def pixel_to_geo(vrt_file: str | Path, x: int, y: int) -> Tuple[float, float]:
    return load_vrt(vrt_file).pixel_to_geo(x, y)


def geo_to_pixel(vrt_file: str | Path, lat: float, lon: float) -> Tuple[int, int]:
    return load_vrt(vrt_file).geo_to_pixel(lat, lon)
