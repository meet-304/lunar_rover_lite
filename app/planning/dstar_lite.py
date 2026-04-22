"""app/planning/dstar_lite.py — D* Lite local replanning"""
from __future__ import annotations

import heapq, math
from typing import Dict, List, Optional, Tuple
import numpy as np
from app.core.exceptions import PathPlanningError
from app.core.logging import logger

Pixel = Tuple[int, int]
_INF = float("inf")


class DStarLite:
    def __init__(self, cost_map, hazard_map, start: Pixel, goal: Pixel):
        self.rows, self.cols = cost_map.shape
        self.cost_map = cost_map.astype(np.float32)
        self.hazard_map = hazard_map.copy()
        self.start = start; self.goal = goal
        self._g: Dict[Pixel, float] = {}
        self._rhs: Dict[Pixel, float] = {}
        self._km = 0.0; self._heap: list = []
        self._rhs[goal] = 0.0
        heapq.heappush(self._heap, (self._key(goal), goal))
        self._compute()

    def _h(self, a, b): return math.hypot(a[0]-b[0], a[1]-b[1])
    def _key(self, u):
        g = self._g.get(u, _INF); r = self._rhs.get(u, _INF)
        m = min(g, r); return (m + self._h(self.start, u) + self._km, m)

    def _nb(self, u):
        r, c = u; res = []
        for dr, dc in [(-1,0),(1,0),(0,-1),(0,1),(-1,-1),(-1,1),(1,-1),(1,1)]:
            nr, nc = r+dr, c+dc
            if 0 <= nr < self.rows and 0 <= nc < self.cols: res.append((nr, nc))
        return res

    def _ec(self, u, v):
        r, c = v
        if self.hazard_map[r, c]: return _INF
        return math.hypot(u[0]-v[0], u[1]-v[1]) * (1 + 5*float(self.cost_map[r, c]))

    def _update(self, u):
        if u != self.goal:
            nbs = self._nb(u)
            self._rhs[u] = min((self._ec(u, s) + self._g.get(s, _INF) for s in nbs), default=_INF)
        if self._g.get(u, _INF) != self._rhs.get(u, _INF):
            heapq.heappush(self._heap, (self._key(u), u))

    def _compute(self):
        while self._heap:
            k_old, u = heapq.heappop(self._heap)
            if k_old < self._key(u):
                heapq.heappush(self._heap, (self._key(u), u)); continue
            g_u = self._g.get(u, _INF); rhs_u = self._rhs.get(u, _INF)
            if g_u > rhs_u:
                self._g[u] = rhs_u
                for s in self._nb(u): self._update(s)
            else:
                self._g[u] = _INF
                for s in list(self._nb(u)) + [u]: self._update(s)
            if not self._heap: break
            if (self._heap[0][0] >= self._key(self.start) and
                    self._rhs.get(self.start, _INF) == self._g.get(self.start, _INF)):
                break

    def extract_path(self) -> List[Pixel]:
        if self._g.get(self.start, _INF) == _INF:
            raise PathPlanningError("D* Lite: goal unreachable.")
        path = [self.start]; cur = self.start; vis = {cur}
        while cur != self.goal:
            best_nb, best = None, _INF
            for nb in self._nb(cur):
                c = self._ec(cur, nb) + self._g.get(nb, _INF)
                if c < best: best = c; best_nb = nb
            if best_nb is None or best_nb in vis: break
            vis.add(best_nb); path.append(best_nb); cur = best_nb
        return path


def replan_with_dstar(
    global_path: List[Pixel], hazard_map, cost_map,
    current_step: int = 0,
) -> List[Pixel]:
    """Replan suffix from current_step using D* Lite; preserve prefix."""
    if not global_path:
        raise PathPlanningError("Empty path.")
    current_step = max(0, min(current_step, len(global_path)-1))
    start = global_path[current_step]; goal = global_path[-1]
    if start == goal:
        return global_path[:current_step+1]
    planner = DStarLite(cost_map, hazard_map, start, goal)
    suffix = planner.extract_path()
    full = global_path[:current_step] + suffix
    logger.info("D* Lite replan", preserved=current_step, new_suffix=len(suffix))
    return full
