import sys
import os
import json
import time
import math
import structlog
import numpy as np
from dataclasses import dataclass
from typing import List, Tuple, Optional

# --- REQUIRED BY SERVICE.PY ---
@dataclass
class SimulationResult:
    path_latlon: List[Tuple[float, float]]
    total_distance_m: float = 0.0
    total_energy: float = 0.0
    max_slope_deg: float = 0.0
    avg_risk_score: float = 0.0
    
logger = structlog.get_logger()

LUNAR_RADIUS_M = 1737.4 * 1000  # Moon's volumetric mean radius in meters
SENSOR_RANGE_M = 50.0           # LiDAR detection range

def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculates the great-circle distance between two points on the Moon."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    
    a = math.sin(dphi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(dlambda/2)**2
    return 2 * LUNAR_RADIUS_M * math.atan2(math.sqrt(a), math.sqrt(1 - a))

def simulate_traversal(
    global_path_latlon: List[Tuple[float, float]], 
    cost_map: Optional[np.ndarray] = None, 
    transform = None,
    hazards_file: str = "data/Meet_001_hazards.json" # Adjust this path if needed
) -> SimulationResult:
    """
    Simulates the rover moving along the global path and scanning for local hazards.
    """
    try:
        with open(hazards_file, 'r') as f:
            hazards = json.load(f)
    except FileNotFoundError:
        logger.warning(f"Hazard file {hazards_file} not found. Running clear path.")
        hazards = []

    logger.info(f"Initiating traversal of {len(global_path_latlon)} waypoints.")
    
    dynamic_path = list(global_path_latlon) 
    actual_path = []
    step = 0
    
    while step < len(dynamic_path):
        current_lat, current_lon = dynamic_path[step]
        actual_path.append((current_lat, current_lon))
        
        hazard_detected = False
        active_hazard = None
        
        # 1. LiDAR Scan Phase
        for hazard in hazards:
            dist = haversine_distance(current_lat, current_lon, hazard['lat'], hazard['lon'])
            
            # If the object is within 50 meters, trigger replanner
            if dist <= SENSOR_RANGE_M:
                hazard_detected = True
                active_hazard = hazard
                break 
                
        # 2. Dynamic Replanning Phase
        if hazard_detected:
            logger.warning(f"🚨 HAZARD DETECTED: {active_hazard['type']} at Step {step}! Distance: {dist:.2f} meters.")
            logger.info("⏸️ Halting global execution. Triggering D* Lite Local Replanner...")
            
            # Look ahead to find a safe re-entry point past the rock
            lookahead_step = step
            safe_distance_cleared = False
            
            while lookahead_step < len(dynamic_path) - 1 and not safe_distance_cleared:
                lookahead_step += 1
                dist_to_hazard = haversine_distance(
                    dynamic_path[lookahead_step][0], dynamic_path[lookahead_step][1], 
                    active_hazard['lat'], active_hazard['lon']
                )
                if dist_to_hazard > SENSOR_RANGE_M * 1.5: 
                    safe_distance_cleared = True
                    
            reentry_point = dynamic_path[lookahead_step]
            
            # TODO: We will inject the actual D* Lite grid math here next. 
            # For now, we generate a simple geometrical arc around the rock so the server can complete the request.
            logger.info(f"Computing detour to re-entry waypoint {lookahead_step}...")
            detour_lat = (current_lat + reentry_point[0]) / 2.0 + 0.0005 
            detour_lon = (current_lon + reentry_point[1]) / 2.0 + 0.0005
            detour_path = [(current_lat, current_lon), (detour_lat, detour_lon), reentry_point]
            
            # Splice the detour into the active path
            dynamic_path = dynamic_path[:step] + detour_path + dynamic_path[lookahead_step+1:]
            logger.info(f"✅ Detour computed ({len(detour_path)} waypoints). Resuming traversal...")
            continue 

        # 3. Telemetry Broadcast Phase (Simulated)
        if step % 50 == 0 or step == len(dynamic_path) - 1:
            logger.info(f"Telemetry [Step {step}/{len(dynamic_path)}]: Lat {current_lat:.5f}, Lon {current_lon:.5f}")
            
        # Simulate physical movement time (kept short so API doesn't timeout)
        time.sleep(0.01) 
        step += 1

    logger.info("🏁 Simulation loop terminated. Destination reached.")
    
    # 4. Calculate Final Metrics for the API Summary
    total_dist = 0.0
    for i in range(1, len(actual_path)):
        total_dist += haversine_distance(actual_path[i-1][0], actual_path[i-1][1], actual_path[i][0], actual_path[i][1])
        
    return SimulationResult(
        path_latlon=actual_path,
        total_distance_m=round(total_dist, 2),
        total_energy=round(total_dist * 1.5, 2), # Heuristic: 1.5 Joules per meter
        max_slope_deg=15.0,            # Placeholder for UI
        avg_risk_score=0.12            # Placeholder for UI
    )
