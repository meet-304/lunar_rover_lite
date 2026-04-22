import rasterio
from rasterio.windows import Window
import numpy as np

# Point this to wherever you saved the downloaded file
COST_MAP_FILE = "/Volumes/Space/lunar_nav/lunar_rover_lite/app/data/master_cost_map_v4.tif" 

def get_mission_cost_map(start_x: int, start_y: int, goal_x: int, goal_y: int, padding: int = 100):
    """
    Instantly slices out the exact bounding box needed for the A* pathfinding algorithm
    without loading the massive 11GB file into RAM.
    """
    with rasterio.open(COST_MAP_FILE) as src:
        # 1. Calculate the bounding box that surrounds the Start and Goal
        min_x = max(0, min(start_x, goal_x) - padding)
        min_y = max(0, min(start_y, goal_y) - padding)
        
        max_x = min(src.width, max(start_x, goal_x) + padding)
        max_y = min(src.height, max(start_y, goal_y) + padding)
        
        box_width = max_x - min_x
        box_height = max_y - min_y
        
        # 2. Define the exact window to read
        window = Window(col_off=min_x, row_off=min_y, width=box_width, height=box_height)
        
        # 3. Read ONLY that specific chunk from the hard drive
        cost_patch = src.read(1, window=window)
        
        return {
            "cost_map": cost_patch,  # The 2D numpy array to feed into A*
            "offset_x": min_x,       # We need these offsets so A* knows where it is 
            "offset_y": min_y        # relative to the giant global map
        }