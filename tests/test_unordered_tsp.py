"""
Test Suite for Option A: Unordered TSP Routing
Covers Section 6.1 (Table 6: Functional, Tie-Breaker/Duplicate, Conflict/Invalid, Boundary, Stress)
for branch_and_bound_tsp and nearest_neighbor_tsp in backend/graph.py.
"""

import random
import sys
import time
import unittest
from pathlib import Path

# Ensure project root is on sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import backend.graph as bg


def _reset_graph(nodes: dict, edges: list):
    """
    Replaces backend.graph's in-memory adj_list and locations_meta with a controlled test graph.
    nodes: {node_id: (place, x, y)}
    edges: [(u, v, weight), ...] (bidirectional)
    """
    bg.adj_list.clear()
    bg.locations_meta.clear()
    for node_id, (place, x, y) in nodes.items():
        bg.locations_meta[node_id] = {"place": place, "x": x, "y": y, "size": 25}
        bg.adj_list[node_id] = []
    for u, v, w in edges:
        bg.adj_list[u].append((v, float(w)))
        bg.adj_list[v].append((u, float(w)))


def _build_synthetic_graph(n: int, seed: int = 42):
    """Builds a connected synthetic weighted graph with n nodes."""
    rng = random.Random(seed)
    nodes = {i: (f"Node_{i}", rng.uniform(0, 1000), rng.uniform(0, 1000)) for i in range(1, n + 1)}
    edges = []
    # Spanning tree to guarantee connectivity
    for i in range(2, n + 1):
        parent = rng.randint(1, i - 1)
        w = round(rng.uniform(1.0, 50.0), 2)
        edges.append((parent, i, w))
    # Extra random edges for alternative paths
    extra = min(n * 2, n * (n - 1) // 2)
    for _ in range(extra):
        u, v = rng.sample(range(1, n + 1), 2)
        w = round(rng.uniform(1.0, 50.0), 2)
        edges.append((u, v, w))
    return nodes, edges


class TestUnorderedTSP(unittest.TestCase):
    def test_tc01_functional_valid_route(self):
        """TC-01 (Functional): Valid unordered multi-stop route."""
        nodes = {
            1: ("Hub", 0, 0),
            2: ("StopA", 10, 0),
            3: ("StopB", 20, 0),
            4: ("StopC", 30, 0),
        }
        edges = [(1, 2, 5), (2, 3, 5), (3, 4, 5), (1, 4, 50)]
        _reset_graph(nodes, edges)

        exact_dist, exact_path, exact_steps = bg.plan_multi_stop_route([1, 4, 2, 3], mode="unordered_exact")
        est_dist, est_path, est_steps = bg.plan_multi_stop_route([1, 4, 2, 3], mode="unordered_estimated")

        self.assertEqual(exact_dist, 15.0)
        self.assertEqual(exact_path, [1, 2, 3, 4])
        self.assertGreater(exact_steps, 0)

        self.assertEqual(est_dist, 15.0)
        self.assertTrue(set([1, 2, 3, 4]).issubset(set(est_path)))
        self.assertGreater(est_steps, 0)

    def test_tc02_tie_breaker_and_duplicates(self):
        """TC-02 (Tie-Breaker / Duplicate): Equal-weight paths and duplicate stops."""
        nodes = {
            1: ("Start", 0, 0),
            2: ("A", 10, 10),
            3: ("B", 10, -10),
        }
        edges = [(1, 2, 10), (1, 3, 10), (2, 3, 5)]
        _reset_graph(nodes, edges)

        exact_dist, exact_path, _ = bg.branch_and_bound_tsp([1, 2, 2, 3, 1])
        est_dist, est_path, _ = bg.nearest_neighbor_tsp([1, 2, 2, 3, 1])

        self.assertEqual(exact_dist, 15.0)
        self.assertEqual(est_dist, 15.0)
        self.assertEqual(exact_path[0], 1)
        self.assertEqual(est_path[0], 1)

    def test_tc03_conflict_invalid_or_disconnected(self):
        """TC-03 (Conflict / Invalid): Non-existent node ID or disconnected stop."""
        nodes = {
            1: ("Start", 0, 0),
            2: ("Connected", 10, 0),
            3: ("Isolated", 100, 100),
        }
        edges = [(1, 2, 5)]
        _reset_graph(nodes, edges)

        # Disconnected stop
        d1, p1, _ = bg.branch_and_bound_tsp([1, 2, 3])
        d2, p2, _ = bg.nearest_neighbor_tsp([1, 2, 3])
        self.assertEqual(d1, float("inf"))
        self.assertEqual(p1, [])
        self.assertEqual(d2, float("inf"))
        self.assertEqual(p2, [])

        # Non-existent node ID
        d3, p3, _ = bg.branch_and_bound_tsp([1, 999])
        d4, p4, _ = bg.nearest_neighbor_tsp([1, 999])
        self.assertEqual(d3, float("inf"))
        self.assertEqual(p3, [])
        self.assertEqual(d4, float("inf"))
        self.assertEqual(p4, [])

    def test_tc04_boundary_empty_and_single_stop(self):
        """TC-04 (Boundary): Empty stop list and single-stop route."""
        nodes = {1: ("OnlyNode", 0, 0)}
        _reset_graph(nodes, [])

        # Empty stops raises ValueError via _validate_stops()
        with self.assertRaises(ValueError):
            bg.branch_and_bound_tsp([])
        with self.assertRaises(ValueError):
            bg.nearest_neighbor_tsp([])

        # Single stop
        d_single_ex, p_single_ex, _ = bg.branch_and_bound_tsp([1])
        d_single_est, p_single_est, _ = bg.nearest_neighbor_tsp([1])
        self.assertEqual(d_single_ex, 0.0)
        self.assertEqual(p_single_ex, [1])
        self.assertEqual(d_single_est, 0.0)
        self.assertEqual(p_single_est, [1])

    def test_tc05_stress_100_nodes(self):
        """TC-05 (Stress Test): 100-node synthetic graph with 6 unordered stops."""
        nodes, edges = _build_synthetic_graph(100, seed=42)
        _reset_graph(nodes, edges)
        stops = [1, 15, 33, 52, 78, 99]

        t0 = time.perf_counter()
        exact_dist, exact_path, _ = bg.branch_and_bound_tsp(stops)
        exact_ms = (time.perf_counter() - t0) * 1000

        t1 = time.perf_counter()
        est_dist, est_path, _ = bg.nearest_neighbor_tsp(stops)
        est_ms = (time.perf_counter() - t1) * 1000

        self.assertLess(exact_dist, float("inf"))
        self.assertLess(est_dist, float("inf"))
        self.assertLessEqual(exact_dist, est_dist + 1e-6)
        self.assertTrue(set(stops).issubset(set(exact_path)))
        self.assertTrue(set(stops).issubset(set(est_path)))
        self.assertLess(exact_ms, 5000.0)
        self.assertLess(est_ms, 5000.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
