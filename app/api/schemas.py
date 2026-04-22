"""app/api/schemas.py — request / response models"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, model_validator


class LatLonPoint(BaseModel):
    lat: float = Field(..., ge=-90, le=90)
    lon: float = Field(..., ge=-180, le=360)


class PixelPoint(BaseModel):
    x: int = Field(..., ge=0)
    y: int = Field(..., ge=0)


class MissionCreateRequest(BaseModel):
    # Mode 1 — lat/lon
    start: Optional[LatLonPoint] = None
    goal:  Optional[LatLonPoint] = None
    # Mode 2 — image pixel
    start_pixel: Optional[PixelPoint] = None
    goal_pixel:  Optional[PixelPoint] = None
    vrt_file:    Optional[str] = None

    @model_validator(mode="after")
    def _check(self) -> "MissionCreateRequest":
        mode1 = self.start is not None and self.goal is not None
        mode2 = (self.start_pixel is not None and self.goal_pixel is not None
                 and self.vrt_file is not None)
        if not mode1 and not mode2:
            raise ValueError(
                "Provide (start+goal) for lat/lon mode, "
                "or (start_pixel+goal_pixel+vrt_file) for pixel mode."
            )
        if mode1 and mode2:
            raise ValueError("Provide only one input mode.")
        return self

    @property
    def input_mode(self) -> str:
        return "pixel" if self.start_pixel else "latlon"


class MissionCreateResponse(BaseModel):
    mission_id: str; status: str; input_mode: str
    start_lat: float; start_lon: float
    goal_lat: float;  goal_lon: float
    message: str = "Mission created. Processing started in background."


class ObstacleSchema(BaseModel):
    x: int = Field(..., ge=0)
    y: int = Field(..., ge=0)
    radius: int = Field(..., gt=0, le=200)


class LidarUpdateRequest(BaseModel):
    mission_id: str
    current_step: int = Field(default=0, ge=0)
    obstacles: List[ObstacleSchema]


class LidarUpdateResponse(BaseModel):
    mission_id: str; replanned: bool
    new_path_length: int; message: str


class MissionStatusResponse(BaseModel):
    mission_id: str; status: str
    algorithm_used: Optional[str] = None
    error_message:  Optional[str] = None
    created_at: str; updated_at: str


class MissionSummaryResponse(BaseModel):
    mission_id: str
    summary: Dict[str, Any]
    global_path_latlon:    Optional[List[List[float]]] = None
    replanned_path_latlon: Optional[List[List[float]]] = None
