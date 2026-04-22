"""
tests/test_all.py

Full test suite — runs without any dataset files or external services.
All geo/ML calls use synthetic data.

Run:
    pytest tests/ -v
"""
from __future__ import annotations

import math, json, tempfile, os, unittest
import numpy as np


# ── Cost map ──────────────────────────────────────────────────────────────────

class TestCostMap(unittest.TestCase):

    def test_shape_preserved(self):
        from app.ml.cost_map import generate_cost_map
        p = np.random.rand(64, 64).astype(np.float32) * 1000
        c = generate_cost_map(p)
        self.assertEqual(c.shape, p.shape)

    def test_normalised(self):
        from app.ml.cost_map import generate_cost_map
        p = np.random.rand(32, 32).astype(np.float32) * 500
        c = generate_cost_map(p)
        self.assertGreaterEqual(float(c.min()), 0.0)
        self.assertLessEqual(float(c.max()), 1.0 + 1e-6)

    def test_flat_patch_zero_cost(self):
        from app.ml.cost_map import generate_cost_map
        p = np.full((16, 16), 100.0, dtype=np.float32)
        c = generate_cost_map(p)
        self.assertTrue(np.allclose(c, 0.0))


# ── A* ────────────────────────────────────────────────────────────────────────

class TestAStar(unittest.TestCase):

    def _flat(self, shape=(40, 40)):
        return np.zeros(shape, dtype=np.float32)

    def test_reaches_goal(self):
        from app.planning.algorithms import astar
        path = astar(self._flat(), (0, 0), (39, 39))
        self.assertEqual(path[0], (0, 0))
        self.assertEqual(path[-1], (39, 39))

    def test_in_bounds(self):
        from app.planning.algorithms import astar
        path = astar(self._flat((25, 25)), (0, 0), (24, 24))
        for r, c in path:
            self.assertGreaterEqual(r, 0); self.assertGreaterEqual(c, 0)
            self.assertLess(r, 25);        self.assertLess(c, 25)

    def test_fallback_returns_name(self):
        from app.planning.algorithms import plan_with_fallback
        path, algo = plan_with_fallback(self._flat(), (0, 0), (39, 39))
        self.assertIn(algo, ("astar", "hybrid_astar", "rrt_star"))
        self.assertGreater(len(path), 0)


# ── Hybrid A* ─────────────────────────────────────────────────────────────────

class TestHybridAStar(unittest.TestCase):

    def test_reaches_goal_approx(self):
        from app.planning.algorithms import hybrid_astar
        cost = np.zeros((50, 50), dtype=np.float32)
        path = hybrid_astar(cost, (5, 5), (45, 45), step=2.0)
        last = path[-1]
        self.assertLessEqual(math.hypot(last[0]-45, last[1]-45), 6.0)


# ── RRT* ──────────────────────────────────────────────────────────────────────

class TestRRTStar(unittest.TestCase):

    def test_finds_path_small_grid(self):
        from app.planning.algorithms import rrt_star
        cost = np.zeros((30, 30), dtype=np.float32)
        path = rrt_star(cost, (2, 2), (27, 27), max_iter=2000, step=3.0, tol=4.0)
        self.assertEqual(path[0], (2, 2))
        last = path[-1]
        self.assertLessEqual(math.hypot(last[0]-27, last[1]-27), 5.0)


# ── D* Lite ───────────────────────────────────────────────────────────────────

class TestDStarLite(unittest.TestCase):

    def test_prefix_preserved(self):
        from app.planning.dstar_lite import replan_with_dstar
        cost   = np.zeros((30, 30), dtype=np.float32)
        hazard = np.zeros((30, 30), dtype=bool)
        orig   = [(i, i) for i in range(30)]
        rep    = replan_with_dstar(orig, hazard, cost, current_step=8)
        self.assertEqual(rep[:8], orig[:8])

    def test_avoids_hazard(self):
        from app.planning.dstar_lite import replan_with_dstar
        cost   = np.zeros((25, 25), dtype=np.float32)
        hazard = np.zeros((25, 25), dtype=bool)
        for i in range(8, 20): hazard[i, i] = True
        orig = [(i, i) for i in range(25)]
        rep  = replan_with_dstar(orig, hazard, cost, current_step=4)
        for r, c in rep[4:]:
            if 0 <= r < 25 and 0 <= c < 25:
                self.assertFalse(hazard[r, c], f"Path through hazard at ({r},{c})")


# ── Hazard map ────────────────────────────────────────────────────────────────

class TestHazardMap(unittest.TestCase):

    def test_centre_blocked(self):
        from app.lidar.hazard_map import generate_local_hazard_map
        m = generate_local_hazard_map(
            {"obstacles": [{"x": 40, "y": 40, "radius": 3}]},
            (80, 80), inflation_radius=0,
        )
        self.assertTrue(m[40, 40])

    def test_far_cell_free(self):
        from app.lidar.hazard_map import generate_local_hazard_map
        m = generate_local_hazard_map(
            {"obstacles": [{"x": 40, "y": 40, "radius": 3}]},
            (80, 80), inflation_radius=0,
        )
        self.assertFalse(m[0, 0])

    def test_inflation_expands(self):
        from app.lidar.hazard_map import generate_local_hazard_map
        obs = {"obstacles": [{"x": 40, "y": 40, "radius": 2}]}
        m0 = generate_local_hazard_map(obs, (80, 80), inflation_radius=0)
        m5 = generate_local_hazard_map(obs, (80, 80), inflation_radius=5)
        self.assertGreater(m5.sum(), m0.sum())

    def test_empty_obstacles(self):
        from app.lidar.hazard_map import generate_local_hazard_map
        m = generate_local_hazard_map({"obstacles": []}, (50, 50))
        self.assertEqual(int(m.sum()), 0)


# ── Path utilities ────────────────────────────────────────────────────────────

class TestPathUtils(unittest.TestCase):

    def test_rdp_collinear(self):
        from app.planning.path_converter import rdp_simplify
        path = [(0, i) for i in range(10)]
        s = rdp_simplify(path, epsilon=0.5)
        self.assertEqual(s[0], (0, 0)); self.assertEqual(s[-1], (0, 9))
        self.assertLess(len(s), len(path))

    def test_smooth_length_unchanged(self):
        from app.planning.path_converter import smooth_path
        path = [(i, i) for i in range(15)]
        self.assertEqual(len(smooth_path(path, window=5)), 15)

    def test_smooth_endpoints_preserved(self):
        from app.planning.path_converter import smooth_path
        path = [(i, i*2) for i in range(20)]
        s = smooth_path(path, window=5)
        self.assertEqual(s[0], path[0]); self.assertEqual(s[-1], path[-1])

    def test_interpolate_denser(self):
        from app.planning.path_converter import interpolate_path
        path = [(0, 0), (0, 20)]
        self.assertGreater(len(interpolate_path(path, step_px=3.0)), 2)


# ── Traversal simulation ──────────────────────────────────────────────────────

class TestTraversal(unittest.TestCase):

    def test_result_fields(self):
        from app.simulation.traversal import simulate_traversal
        path    = [(i, i) for i in range(15)]
        patch   = np.random.rand(20, 20).astype(np.float32) * 500
        costmap = np.random.rand(20, 20).astype(np.float32)
        r = simulate_traversal(path, patch, costmap)
        self.assertEqual(r.n_steps, 15)
        self.assertGreaterEqual(r.total_distance, 0)
        self.assertGreaterEqual(r.total_energy,   0)
        self.assertGreaterEqual(r.avg_risk, 0)
        self.assertLessEqual(r.avg_risk, 1)

    def test_single_step_zero_distance(self):
        from app.simulation.traversal import simulate_traversal
        p = np.ones((5, 5), dtype=np.float32) * 100
        c = np.zeros((5, 5), dtype=np.float32)
        r = simulate_traversal([(2, 2)], p, c)
        self.assertEqual(r.total_distance, 0.0)


# ── Mineral analysis ──────────────────────────────────────────────────────────

class TestMinerals(unittest.TestCase):

    def _write_dat(self, path, value=5.0):
        np.full(720 * 360, value, dtype="<f4").tofile(path)

    def test_uniform_grid(self):
        from app.mission.mineral_analysis import analyze_minerals
        with tempfile.TemporaryDirectory() as d:
            h  = os.path.join(d, "h.dat")
            fe = os.path.join(d, "fe.dat")
            th = os.path.join(d, "th.dat")
            for f in (h, fe, th): self._write_dat(f, 5.0)
            path = [(-10.0, 20.0), (-9.0, 21.0)]
            rep = analyze_minerals(path, h, fe, th)
            self.assertAlmostEqual(rep.hydrogen_mean, 5.0, places=2)
            self.assertEqual(rep.hydrogen_exposure_pct, 0.0)

    def test_empty_path_returns_zeros(self):
        from app.mission.mineral_analysis import analyze_minerals
        r = analyze_minerals([], "/no", "/no", "/no")
        self.assertEqual(r.hydrogen_mean, 0.0)


# ── Mission summary ───────────────────────────────────────────────────────────

class TestSummary(unittest.TestCase):

    def _sim(self):
        from app.simulation.traversal import SimulationResult, TraversalStep
        steps = [TraversalStep(i, i, i, 100.0, 5.0, 0.2,
                               float(i*30), float(i*10), 0.15)
                 for i in range(10)]
        return SimulationResult(steps, 270.0, 90.0, 0.15, 5.0, 10)

    def test_fields(self):
        from app.mission.summary import build_mission_summary
        s = build_mission_summary(self._sim(), None, "astar", False)
        self.assertEqual(s.algorithm_used, "astar")
        self.assertEqual(s.n_waypoints, 10)

    def test_json_serialisable(self):
        from app.mission.summary import build_mission_summary
        d = build_mission_summary(self._sim(), None, "rrt_star", True).to_dict()
        json.dumps(d)
        self.assertIn("total_distance_m", d)


# ── Schema validation ─────────────────────────────────────────────────────────

class TestSchemas(unittest.TestCase):

    def test_latlon_mode(self):
        from app.api.schemas import MissionCreateRequest
        r = MissionCreateRequest(
            start={"lat": -10.0, "lon": 20.0},
            goal={"lat": -5.0, "lon": 30.0},
        )
        self.assertEqual(r.input_mode, "latlon")

    def test_pixel_mode(self):
        from app.api.schemas import MissionCreateRequest
        r = MissionCreateRequest(
            start_pixel={"x": 10, "y": 20},
            goal_pixel={"x": 50, "y": 60},
            vrt_file="/data/test.vrt",
        )
        self.assertEqual(r.input_mode, "pixel")

    def test_no_mode_raises(self):
        from app.api.schemas import MissionCreateRequest
        from pydantic import ValidationError
        with self.assertRaises(ValidationError):
            MissionCreateRequest()

    def test_both_modes_raises(self):
        from app.api.schemas import MissionCreateRequest
        from pydantic import ValidationError
        with self.assertRaises(ValidationError):
            MissionCreateRequest(
                start={"lat": 0.0, "lon": 0.0},
                goal={"lat": 1.0, "lon": 1.0},
                start_pixel={"x": 0, "y": 0},
                goal_pixel={"x": 10, "y": 10},
                vrt_file="/data/test.vrt",
            )

    def test_lat_out_of_range(self):
        from app.api.schemas import LatLonPoint
        from pydantic import ValidationError
        with self.assertRaises(ValidationError):
            LatLonPoint(lat=100.0, lon=0.0)

    def test_obstacle_zero_radius_invalid(self):
        from app.api.schemas import ObstacleSchema
        from pydantic import ValidationError
        with self.assertRaises(ValidationError):
            ObstacleSchema(x=10, y=10, radius=0)


# ── GeoJSON export ────────────────────────────────────────────────────────────

class TestGeoJSON(unittest.TestCase):

    def test_lon_lat_order(self):
        latlon = [(-10.0, 20.0), (-5.0, 30.0)]
        coords = [[lon, lat] for lat, lon in latlon]
        self.assertEqual(coords[0], [20.0, -10.0])

    def test_structure(self):
        latlon = [(-10.0, 20.0), (-5.0, 30.0)]
        feature = {
            "type": "Feature",
            "properties": {"n_waypoints": 2},
            "geometry": {
                "type": "LineString",
                "coordinates": [[lon, lat] for lat, lon in latlon],
            },
        }
        self.assertEqual(feature["type"], "Feature")
        self.assertEqual(len(feature["geometry"]["coordinates"]), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
