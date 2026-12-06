import unittest
import sys
from pathlib import Path

# Add project root to sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import backend.graph as graph_module
from backend.graph import (
    dijkstra,
    load_graph_data,
    get_graph_dict,
    add_location,
    update_location,
    remove_location,
    upsert_road,
    remove_road,
    sequential_dijkstra,
    sequential_nearest_neighbor_dijkstra,
    branch_and_bound_tsp,
    nearest_neighbor_tsp,
    plan_multi_stop_route,
    EDGE_LENGTH_SCALE,
    DEFAULT_NODE_SIZE,
    MAX_STOPS,
)

class TestDijkstra(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Ensure locations.json is loaded
        load_graph_data()

    def tearDown(self):
        load_graph_data()

    def test_shortest_path_known_route(self):
        # Shortest path between node 1 and 9 in locations.json
        dist, path = dijkstra(1, 9)
        self.assertAlmostEqual(dist, 5.82, places=6)
        self.assertEqual(path, [1, 2, 3, 4, 5, 6, 7, 8, 9])

    def test_directed_asymmetric_weights(self):
        # 19 -> 20 is 0.4 km, while 20 -> 19 is 0.08 km
        dist_forward, path_forward = dijkstra(19, 20)
        dist_reverse, path_reverse = dijkstra(20, 19)
        self.assertAlmostEqual(dist_forward, 0.4, places=6)
        self.assertEqual(path_forward, [19, 20])
        self.assertAlmostEqual(dist_reverse, 0.08, places=6)
        self.assertEqual(path_reverse, [20, 19])

    def test_directed_one_way_traffic(self):
        # 14 -> 11 exists (2.2 km), but 11 -> 14 is one-way (unreachable)
        dist_allowed, path_allowed = dijkstra(14, 11)
        dist_blocked, path_blocked = dijkstra(11, 14)
        self.assertAlmostEqual(dist_allowed, 2.2, places=6)
        self.assertEqual(path_allowed, [14, 11])
        self.assertEqual(dist_blocked, float("inf"))
        self.assertEqual(path_blocked, [])

    def test_edge_length_uses_shorter_distance(self):
        graph_dict = get_graph_dict()
        edges_by_pair = {(e["from"], e["to"]): e for e in graph_dict["edges"]}
        self.assertAlmostEqual(edges_by_pair[(19, 20)]["distance"], 0.4, places=6)
        self.assertAlmostEqual(edges_by_pair[(20, 19)]["distance"], 0.08, places=6)
        expected_length = 0.08 * EDGE_LENGTH_SCALE
        self.assertAlmostEqual(edges_by_pair[(19, 20)]["length"], expected_length, places=6)
        self.assertAlmostEqual(edges_by_pair[(20, 19)]["length"], expected_length, places=6)

    def test_coordinates_always_present_and_node_size(self):
        graph_dict = get_graph_dict()
        self.assertTrue(graph_dict["use_coordinates"])
        for node in graph_dict["nodes"]:
            self.assertIn("x", node)
            self.assertIn("y", node)
            self.assertIn("orig_x", node)
            self.assertIn("orig_y", node)
            self.assertEqual(node["size"], DEFAULT_NODE_SIZE)

        add_location(999, "Custom Node", 1.5, 2.5, size=42)
        added_node = next(n for n in graph_module.graph.nodes if n["id"] == 999)
        self.assertEqual(added_node["x"], 150.0)
        self.assertEqual(added_node["y"], 250.0)
        self.assertTrue(added_node["fixed"])
        self.assertEqual(added_node["size"], 42)

    def test_remove_location_bridges_directed_edges(self):
        # Node 2 connects 1 -> 2 (2.1 km) and 2 -> 3 (0.2 km)
        remove_location(2)
        self.assertNotIn(2, graph_module.adj_list)
        self.assertNotIn(2, graph_module.locations_meta)
        self.assertFalse(any(n["id"] == 2 for n in graph_module.graph.nodes))

        # 1 -> 3 should now exist with combined distance 2.3 km (no self-loop 1 -> 1)
        nbrs_1 = dict(graph_module.adj_list[1])
        self.assertNotIn(1, nbrs_1)
        self.assertNotIn(2, nbrs_1)
        self.assertAlmostEqual(nbrs_1[3], 2.3, places=6)

        dist, path = dijkstra(1, 3)
        self.assertAlmostEqual(dist, 2.3, places=6)
        self.assertEqual(path, [1, 3])

    def test_remove_location_does_not_override_existing_direct_road(self):
        # 21 -> 23 = 0.12, 23 -> 24 = 0.03 (sum 0.15), while 21 -> 24 = 0.17 already exists
        remove_location(23)
        nbrs_21 = dict(graph_module.adj_list[21])
        self.assertNotIn(23, nbrs_21)
        # Existing 21 -> 24 (0.17) must remain untouched rather than being redefined to 0.15
        self.assertAlmostEqual(nbrs_21[24], 0.17, places=6)

    def test_remove_road_updates_both_nodes(self):
        # 1 <-> 2 is bidirectional in locations.json
        remove_road(1, 2)
        self.assertNotIn(2, dict(graph_module.adj_list[1]))
        self.assertNotIn(1, dict(graph_module.adj_list[2]))
        self.assertFalse(
            any(
                (e["from"] == 1 and e["to"] == 2) or (e["from"] == 2 and e["to"] == 1)
                for e in graph_module.graph.edges
            )
        )
        dist, path = dijkstra(1, 2)
        self.assertEqual(dist, float("inf"))
        self.assertEqual(path, [])

    def test_update_location_and_upsert_road(self):
        updated = update_location(1, place="Updated Outlet", x=14.1, y=121.2, size=33, persist=False)
        self.assertEqual(updated["place"], "Updated Outlet")
        self.assertEqual(updated["x"], 14.1)
        self.assertEqual(updated["y"], 121.2)
        self.assertEqual(updated["size"], 33.0)

        upsert_road(1, 3, 1.5, direction="outgoing", persist=False)
        self.assertEqual(dict(graph_module.adj_list[1])[3], 1.5)
        self.assertNotIn(1, dict(graph_module.adj_list[3]))

    def test_bidirectional_display_edges(self):
        graph_dict = get_graph_dict()
        edges_by_pair = {(e["from"], e["to"]): e for e in graph_dict["edges"]}

        # Equal two-way (1 <-> 2, both 2.1 km) collapses into a single bidirectional edge
        self.assertIn((1, 2), edges_by_pair)
        self.assertNotIn((2, 1), edges_by_pair)
        self.assertTrue(edges_by_pair[(1, 2)]["bidirectional"])

        # Unequal two-way (19 -> 20 = 0.4, 20 -> 19 = 0.08) stays two directed edges
        self.assertIn((19, 20), edges_by_pair)
        self.assertIn((20, 19), edges_by_pair)
        self.assertFalse(edges_by_pair[(19, 20)]["bidirectional"])
        self.assertFalse(edges_by_pair[(20, 19)]["bidirectional"])

        # One-way (14 -> 11) stays one directed edge
        self.assertIn((14, 11), edges_by_pair)
        self.assertNotIn((11, 14), edges_by_pair)
        self.assertFalse(edges_by_pair[(14, 11)]["bidirectional"])

        # Pyvis graph edge 1 -> 2 has both to and from arrows enabled
        pyvis_edge_1_2 = next(
            e for e in graph_module.graph.edges if e["from"] == 1 and e["to"] == 2
        )
        self.assertTrue(pyvis_edge_1_2["arrows"]["to"]["enabled"])
        self.assertTrue(pyvis_edge_1_2["arrows"]["from"]["enabled"])

    def test_same_start_and_destination(self):
        dist, path = dijkstra(1, 1)
        self.assertEqual(dist, 0.0)
        self.assertEqual(path, [1])

    def test_direct_neighbors(self):
        dist, path = dijkstra(1, 2)
        self.assertEqual(dist, 2.1)
        self.assertEqual(path, [1, 2])

    def test_multi_stop_ordered_and_unordered_algorithms(self):
        # Ordered: 1 -> 5 -> 9 (must visit 5 before 9)
        dist_ord_exact, path_ord_exact, steps_ord_exact = plan_multi_stop_route([1, 5, 9], mode="ordered_exact")
        self.assertAlmostEqual(dist_ord_exact, 5.82, places=6)
        self.assertEqual(path_ord_exact, [1, 2, 3, 4, 5, 6, 7, 8, 9])
        self.assertGreater(steps_ord_exact, 0)

        dist_ord_est, path_ord_est, steps_ord_est = plan_multi_stop_route([1, 5, 9], mode="ordered_estimated")
        self.assertGreaterEqual(dist_ord_est, dist_ord_exact)
        self.assertEqual(path_ord_est[0], 1)
        self.assertIn(5, path_ord_est)
        self.assertEqual(path_ord_est[-1], 9)
        self.assertGreater(steps_ord_est, 0)

        # Unordered: Start at 1, visit {9, 5, 3} in any order (optimal is 1 -> 3 -> 5 -> 9)
        dist_unord_exact, path_unord_exact, steps_unord_exact = plan_multi_stop_route([1, 9, 5, 3], mode="unordered_exact")
        dist_unord_est, path_unord_est, steps_unord_est = plan_multi_stop_route([1, 9, 5, 3], mode="unordered_estimated")
        self.assertAlmostEqual(dist_unord_exact, 5.82, places=6)
        self.assertLessEqual(dist_unord_exact, dist_unord_est)
        for stop in (1, 3, 5, 9):
            self.assertIn(stop, path_unord_exact)
            self.assertIn(stop, path_unord_est)
        self.assertGreater(steps_unord_exact, 0)
        self.assertGreater(steps_unord_est, 0)

    def test_multi_stop_enforces_max_stops_cap(self):
        too_many = list(range(1, MAX_STOPS + 2))
        with self.assertRaises(ValueError):
            plan_multi_stop_route(too_many, mode="ordered_exact")

    def test_nonexistent_node(self):
        dist, path = dijkstra(999, 1)
        self.assertEqual(dist, float("inf"))
        self.assertEqual(path, [])

if __name__ == "__main__":
    unittest.main()
