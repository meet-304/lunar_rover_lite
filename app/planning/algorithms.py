#app/planning/algorithms.py

import heapq
import math
import numpy as np
import structlog
from typing import List, Tuple

logger = structlog.get_logger()

# --- Helper: Collision Line of Sight ---
def is_collision_free(cost_map: np.ndarray, r1: int, c1: int, r2: int, c2: int) -> bool:
    """Uses Bresenham's line algorithm to check if a path hits an obstacle."""
    rows, cols = cost_map.shape
    r1, c1, r2, c2 = int(r1), int(c1), int(r2), int(c2)
    dr, dc = abs(r2 - r1), abs(c2 - c1)
    sr, sc = (1 if r1 < r2 else -1), (1 if c1 < c2 else -1)
    err = dr - dc
    while r1 != r2 or c1 != c2:
        if not (0 <= r1 < rows and 0 <= c1 < cols) or cost_map[r1, c1] >= 250:
            return False
        e2 = 2 * err
        if e2 > -dc:
            err -= dc
            r1 += sr
        if e2 < dr:
            err += dr
            c1 += sc
    return True

# ---------------------------------------------------------
# 1. Standard A* Algorithm (Fully Implemented)
# ---------------------------------------------------------
def heuristic(a: Tuple[int, int], b: Tuple[int, int]) -> float:
    """Euclidean distance heuristic for A*."""
    return math.hypot(b[0] - a[0], b[1] - a[1])

def run_astar(cost_map: np.ndarray, start: Tuple[int, int], goal: Tuple[int, int]) -> List[Tuple[int, int]]:
    """
    Standard A* algorithm operating on the U-Net 2D heuristic cost map.
    Returns a list of (row, col) pixel coordinates.
    """
    logger.info("Executing Standard A* Search...")
    rows, cols = cost_map.shape
    
    # 8-way movement (Diagonals included)
    directions = [(0, 1), (1, 0), (0, -1), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)]
    
    # Priority queue: (f_score, (row, col))
    open_set = []
    heapq.heappush(open_set, (0.0, start))
    
    came_from = {}
    g_score = {start: 0.0}
    
    while open_set:
        _, current = heapq.heappop(open_set)
        
        # Goal reached! Reconstruct the path
        if current == goal:
            path = []
            while current in came_from:
                path.append(current)
                current = came_from[current]
            path.append(start)
            logger.info(f"✅ A* Path found! ({len(path)} waypoints)")
            return path[::-1]
            
        for dr, dc in directions:
            neighbor = (current[0] + dr, current[1] + dc)
            
            # Check map boundaries
            if 0 <= neighbor[0] < rows and 0 <= neighbor[1] < cols:
                # Movement cost (diagonal is sqrt(2), straight is 1)
                move_cost = 1.414 if dr != 0 and dc != 0 else 1.0
                
                # Fetch terrain cost from your U-Net map!
                terrain_cost = cost_map[neighbor[0], neighbor[1]]
                
                # If terrain cost is exceptionally high, treat as an impassable obstacle
                if terrain_cost >= 250:
                    continue
                    
                # Calculate tentative g_score (distance from start + cost of terrain)
                tentative_g_score = g_score[current] + (move_cost * terrain_cost)
                
                if neighbor not in g_score or tentative_g_score < g_score[neighbor]:
                    came_from[neighbor] = current
                    g_score[neighbor] = tentative_g_score
                    f_score = tentative_g_score + heuristic(neighbor, goal)
                    heapq.heappush(open_set, (f_score, neighbor))
                    
    logger.warning("❌ A* could not find a valid path to the goal.")
    return []

# ---------------------------------------------------------
# 2. Hybrid A* (Kinematic Constraints)
# ---------------------------------------------------------
def run_hybrid_astar(cost_map: np.ndarray, start: Tuple[int, int], goal: Tuple[int, int]) -> List[Tuple[int, int]]:
    """
    Grid-based Hybrid A* approximation. 
    Restricts movement to forward-ish directions and penalizes turning to simulate a rover's steering radius.
    """
    logger.info("Executing Hybrid A* Search...")
    rows, cols = cost_map.shape
    
    # Headings: 0=N, 1=NE, 2=E, 3=SE, 4=S, 5=SW, 6=W, 7=NW
    directions = [(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)]
    
    # State: (f_score, (row, col, heading_index))
    # Assume rover starts facing the goal roughly
    start_heading = int(round(math.atan2(goal[0]-start[0], goal[1]-start[1]) / (math.pi/4))) % 8
    
    open_set = []
    heapq.heappush(open_set, (0.0, (start[0], start[1], start_heading)))
    
    came_from = {}
    g_score = {(start[0], start[1], start_heading): 0.0}
    
    while open_set:
        _, current = heapq.heappop(open_set)
        curr_r, curr_c, curr_h = current
        
        # Goal check (ignore final heading)
        if math.hypot(goal[0] - curr_r, goal[1] - curr_c) < 2.0:
            path = []
            while current in came_from:
                path.append((current[0], current[1]))
                current = came_from[current]
            path.append((start[0], start[1]))
            logger.info(f"✅ Hybrid A* Path found! ({len(path)} waypoints)")
            return path[::-1]
            
        # Rover can only move Forward (0), Slight Left (-1), Slight Right (+1)
        allowed_moves = [-1, 0, 1] 
        
        for turn in allowed_moves:
            new_h = (curr_h + turn) % 8
            dr, dc = directions[new_h]
            neighbor_r, neighbor_c = curr_r + dr, curr_c + dc
            neighbor = (neighbor_r, neighbor_c, new_h)
            
            if 0 <= neighbor_r < rows and 0 <= neighbor_c < cols:
                terrain_cost = cost_map[neighbor_r, neighbor_c]
                if terrain_cost >= 250: continue
                
                move_dist = 1.414 if dr != 0 and dc != 0 else 1.0
                turn_penalty = 5.0 if turn != 0 else 0.0 # Heavy penalty for steering
                
                tentative_g = g_score[current] + (move_dist * terrain_cost) + turn_penalty
                
                if neighbor not in g_score or tentative_g < g_score[neighbor]:
                    came_from[neighbor] = current
                    g_score[neighbor] = tentative_g
                    h_score = math.hypot(goal[0] - neighbor_r, goal[1] - neighbor_c)
                    heapq.heappush(open_set, (tentative_g + h_score, neighbor))
                    
    logger.warning("❌ Hybrid A* failed.")
    return []


# ---------------------------------------------------------
# 3. RRT* (Randomized Fallback)
# ---------------------------------------------------------
class RRTNode:
    def __init__(self, r: float, c: float):
        self.r = r
        self.c = c
        self.parent = None

def run_rrt_star(cost_map: np.ndarray, start: Tuple[int, int], goal: Tuple[int, int], max_iter=3000) -> List[Tuple[int, int]]:
    """
    RRT Exploration. Throws random points and connects them. 
    Excellent for breaking out of complex local minima where A* gets trapped.
    """
    logger.info("Executing RRT* Search...")
    rows, cols = cost_map.shape
    start_node = RRTNode(start[0], start[1])
    goal_node = RRTNode(goal[0], goal[1])
    nodes = [start_node]
    
    step_size = 15.0 # pixels to move per expansion
    
    for i in range(max_iter):
        # 20% Goal bias to pull the tree toward the end
        if random.random() < 0.2:
            rnd_r, rnd_c = goal_node.r, goal_node.c
        else:
            rnd_r = random.randint(0, rows - 1)
            rnd_c = random.randint(0, cols - 1)
            
        # Find nearest node in tree
        nearest = min(nodes, key=lambda n: math.hypot(n.r - rnd_r, n.c - rnd_c))
        
        # Steer toward random point
        dist = math.hypot(rnd_r - nearest.r, rnd_c - nearest.c)
        if dist == 0: continue
        ratio = min(step_size / dist, 1.0)
        
        new_r = nearest.r + ratio * (rnd_r - nearest.r)
        new_c = nearest.c + ratio * (rnd_c - nearest.c)
        
        # Collision check
        if 0 <= int(new_r) < rows and 0 <= int(new_c) < cols:
            if is_collision_free(cost_map, nearest.r, nearest.c, new_r, new_c):
                new_node = RRTNode(new_r, new_c)
                new_node.parent = nearest
                nodes.append(new_node)
                
                # Check if we reached the goal
                if math.hypot(new_node.r - goal_node.r, new_node.c - goal_node.c) <= step_size:
                    if is_collision_free(cost_map, new_node.r, new_node.c, goal_node.r, goal_node.c):
                        goal_node.parent = new_node
                        nodes.append(goal_node)
                        
                        # Reconstruct path
                        path = []
                        curr = goal_node
                        while curr is not None:
                            path.append((int(curr.r), int(curr.c)))
                            curr = curr.parent
                        logger.info(f"✅ RRT* Path found! ({len(path)} waypoints)")
                        return path[::-1]

    logger.warning("❌ RRT* reached max iterations without finding a path.")
    return []

# ---------------------------------------------------------
# 3. The Orchestrator Fallback / Selection Logic
# ---------------------------------------------------------
def plan_with_fallback(cost_map: np.ndarray, start_px: Tuple[int, int], goal_px: Tuple[int, int], 
                       preferred_algorithm: str = "auto", max_rrt_iterations=3000) -> Tuple[List[Tuple[int, int]], str]:
    """
    If 'preferred_algorithm' is specified from the React frontend, it forces that algorithm.
    If 'auto', it runs the strict execution logic: A* -> Hybrid A* -> RRT*
    """
    
    # --- MANUAL SELECTION MODE ---
    if preferred_algorithm == "astar":
        path = run_astar(cost_map, start_px, goal_px)
        if not path: raise ValueError("Forced A* failed to find a path.")
        return path, "astar"
        
    elif preferred_algorithm == "hybrid_astar":
        path = run_hybrid_astar(cost_map, start_px, goal_px)
        if not path: raise ValueError("Forced Hybrid A* failed to find a path.")
        return path, "hybrid_astar"

    # --- AUTO FALLBACK MODE (Your Core Architecture) ---
    logger.info("Auto-Fallback mode engaged. Attempting primary planner: A*")
    path = run_astar(cost_map, start_px, goal_px)
    if path: return path, "astar"

    logger.warning("A* failed. Falling back to Hybrid A*...")
    path = run_hybrid_astar(cost_map, start_px, goal_px)
    if path: return path, "hybrid_astar"

    logger.warning("Hybrid A* failed. Final Fallback to RRT*...")
    path = run_rrt_star(cost_map, start_px, goal_px, max_iter=max_rrt_iterations)
    if path: return path, "rrt_star"

    raise ValueError("CRITICAL: All global planners failed to find a path across the map.")