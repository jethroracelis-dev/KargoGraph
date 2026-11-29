import unittest
import sys
from pathlib import Path

# Add project root to sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import backend.graph as graph_module
from backend.graph import dijkstra, load_graph_data, get_graph_dict, EDGE_LENGTH_SCALE

class TestDijkstra(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Ensure locations.json is loaded
        load_graph_data()

    def tearDown(self):
        graph_module.USE_COORDINATES = False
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

    def test_coordinates_ignored_and_restorable(self):
        graph_dict = get_graph_dict()
        self.assertFalse(graph_dict["use_coordinates"])
        for node in graph_dict["nodes"]:
            self.assertNotIn("x", node)
            self.assertNotIn("y", node)
            self.assertIn("orig_x", node)
            self.assertIn("orig_y", node)

        # Restoring coordinates re-enables x/y display fields
        graph_module.USE_COORDINATES = True
        load_graph_data()
        restored_dict = get_graph_dict()
        self.assertTrue(restored_dict["use_coordinates"])
        for node in restored_dict["nodes"]:
            self.assertIn("x", node)
            self.assertIn("y", node)

    def test_same_start_and_destination(self):
        dist, path = dijkstra(1, 1)
        self.assertEqual(dist, 0.0)
        self.assertEqual(path, [1])

    def test_direct_neighbors(self):
        dist, path = dijkstra(1, 2)
        self.assertEqual(dist, 2.1)
        self.assertEqual(path, [1, 2])

    def test_nonexistent_node(self):
        dist, path = dijkstra(999, 1)
        self.assertEqual(dist, float("inf"))
        self.assertEqual(path, [])

if __name__ == "__main__":
    unittest.main()
