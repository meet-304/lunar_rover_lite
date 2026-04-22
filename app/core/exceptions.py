"""app/core/exceptions.py — domain exception hierarchy"""


class LunarRoverError(Exception):
    """Base for all domain errors."""


class CoordinateConversionError(LunarRoverError):
    """Pixel ↔ geo conversion failed."""


class PatchExtractionError(LunarRoverError):
    """JP2 patch extraction failed."""


class PathPlanningError(LunarRoverError):
    """All path-planning algorithms failed."""


class MissionNotFoundError(LunarRoverError):
    """Mission ID does not exist."""


class DatasetNotFoundError(LunarRoverError):
    """Required dataset file is missing."""


class PixelOutOfBoundsError(CoordinateConversionError):
    """Pixel coordinates exceed raster dimensions."""
