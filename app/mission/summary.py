"""app/mission/summary.py"""
from __future__ import annotations
from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional
from app.mission.mineral_analysis import MineralReport
from app.simulation.traversal import SimulationResult


@dataclass
class MissionSummary:
    total_distance_m: float; total_energy: float
    avg_risk_score: float; max_slope_deg: float; n_waypoints: int
    hydrogen_mean: float; hydrogen_exposure_pct: float
    iron_mean: float;     iron_exposure_pct: float
    thorium_mean: float;  thorium_exposure_pct: float
    algorithm_used: str;  replanning_triggered: bool

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def build_mission_summary(
    simulation: SimulationResult,
    minerals: Optional[MineralReport],
    algorithm_used: str,
    replanning_triggered: bool,
) -> MissionSummary:
    m = minerals or MineralReport(0,0,0,0,0,0)
    return MissionSummary(
        round(simulation.total_distance, 2), round(simulation.total_energy, 4),
        round(simulation.avg_risk, 4), round(simulation.max_slope, 2), simulation.n_steps,
        round(m.hydrogen_mean, 6), round(m.hydrogen_exposure_pct, 2),
        round(m.iron_mean, 6),     round(m.iron_exposure_pct, 2),
        round(m.thorium_mean, 6),  round(m.thorium_exposure_pct, 2),
        algorithm_used, replanning_triggered,
    )
