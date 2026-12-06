import json, heapq, math
from pathlib import Path
from pyvis.network import Network
# JSON is a way to store a dictionary into a file
# Pyvis is a Python library dedicated to visualizing data structures such as graphs  |  https://pyvis.readthedocs.io/en/latest/tutorial.html#getting-started


# -----------------------
# CONFIGURATION
# -----------------------

EDGE_LENGTH_SCALE = 1000
DEFAULT_NODE_SIZE = 15
MAX_STOPS = 10


# -----------------------
# HELPER FUNCTIONS: GRAPH
# -----------------------

# Helper functions validate user input before passing it to Pyvis
def add_location(node_id: int, place: str, x_loc: float = None, y_loc: float = None, size: float = DEFAULT_NODE_SIZE):
    """Adds a new location on the map as a node on the graph."""
    node_kwargs = {"label": place, "size": size}
    if x_loc is not None and y_loc is not None:
        node_kwargs["x"] = x_loc * 100
        node_kwargs["y"] = y_loc * 100
        node_kwargs["fixed"] = True
    graph.add_node(node_id, **node_kwargs)

def add_road(node_a, node_b, distance, length: float = None, bidirectional: bool = False):
    """Denotes the directed (or merged bidirectional) distance between two locations as an edge."""
    edge_kwargs = {"label": str(distance)}
    if length is not None:
        edge_kwargs["length"] = length
    if bidirectional:
        edge_kwargs["arrows"] = {
            "to": {"enabled": True, "scaleFactor": 0.5},
            "from": {"enabled": True, "scaleFactor": 0.5},
        }
    graph.add_edge(node_a, node_b, **edge_kwargs)

def remove_location(node_id: int, persist: bool = False):
    """Removes a location and bridges its incoming/outgoing roads when no direct road already exists."""
    if node_id not in adj_list and node_id not in locations_meta:
        return None

    removed_place = locations_meta.get(node_id, {}).get("place", f"Node {node_id}")

    incoming = []
    for src_id, neighbors in adj_list.items():
        if src_id == node_id:
            continue
        for nbr_id, dist in neighbors:
            if nbr_id == node_id:
                incoming.append((src_id, dist))

    outgoing = [
        (nbr_id, dist)
        for nbr_id, dist in adj_list.get(node_id, [])
        if nbr_id != node_id
    ]

    bridged_roads = 0
    for src_id, w_in in incoming:
        for dst_id, w_out in outgoing:
            if src_id == dst_id:
                continue
            combined_dist = round(w_in + w_out, 6)

            existing_adj = {nbr: d for nbr, d in adj_list.get(src_id, [])}
            if dst_id not in existing_adj:
                _upsert_directed_neighbor(src_id, dst_id, combined_dist)
                bridged_roads += 1

    for src_id in adj_list:
        if src_id == node_id:
            continue
        adj_list[src_id] = [(nbr, d) for nbr, d in adj_list[src_id] if nbr != node_id]
    for src_id in locations_meta:
        if src_id == node_id:
            continue
        locations_meta[src_id]["neighbors"] = [
            nbr for nbr in locations_meta[src_id]["neighbors"] if int(nbr[0]) != node_id
        ]

    adj_list.pop(node_id, None)
    locations_meta.pop(node_id, None)

    graph.nodes[:] = [n for n in graph.nodes if n.get("id") != node_id]
    if node_id in graph.node_ids:
        graph.node_ids.remove(node_id)
    graph.node_map.pop(node_id, None)
    graph.edges.clear()
    for node_a, node_b, dist, shorter_dist, bidirectional in _build_display_edges():
        add_road(
            node_a,
            node_b,
            dist,
            length=round(shorter_dist * EDGE_LENGTH_SCALE, 2),
            bidirectional=bidirectional,
        )

    if persist:
        save_graph_data()

    return {"id": node_id, "place": removed_place, "bridged_roads": bridged_roads}

def _rebuild_pyvis_edges():
    """Rebuilds Pyvis graph.edges from _build_display_edges()."""
    graph.edges.clear()
    for node_a, node_b, dist, shorter_dist, bidirectional in _build_display_edges():
        add_road(
            node_a,
            node_b,
            dist,
            length=round(shorter_dist * EDGE_LENGTH_SCALE, 2),
            bidirectional=bidirectional,
        )

def remove_road(node_a: int, node_b: int, direction: str = "bidirectional", persist: bool = False):
    """Removes a directed or bidirectional road between node_a and node_b."""
    direction_clean = str(direction or "bidirectional").strip().lower()
    if direction_clean not in ("bidirectional", "outgoing"):
        raise ValueError(f"Invalid direction '{direction}'.")

    if node_a in adj_list:
        adj_list[node_a] = [(nbr, dist) for nbr, dist in adj_list[node_a] if nbr != node_b]
    if node_a in locations_meta:
        locations_meta[node_a]["neighbors"] = [
            nbr for nbr in locations_meta[node_a]["neighbors"] if int(nbr[0]) != node_b
        ]

    if direction_clean == "bidirectional":
        if node_b in adj_list:
            adj_list[node_b] = [(nbr, dist) for nbr, dist in adj_list[node_b] if nbr != node_a]
        if node_b in locations_meta:
            locations_meta[node_b]["neighbors"] = [
                nbr for nbr in locations_meta[node_b]["neighbors"] if int(nbr[0]) != node_a
            ]

    _rebuild_pyvis_edges()
    if persist:
        save_graph_data()

def update_location(node_id: int, place: str = None, x: float = None, y: float = None, size: float = None, persist: bool = True):
    """Updates an existing location's name, coordinates, and/or display size."""
    if node_id not in locations_meta:
        raise ValueError(f"Location Node {node_id} does not exist.")

    info = locations_meta[node_id]
    if place is not None:
        place_clean = str(place).strip()
        if not place_clean:
            raise ValueError("Location name cannot be empty.")
        info["place"] = place_clean

    if x is not None:
        x_val = float(x)
        if not math.isfinite(x_val):
            raise ValueError("Latitude (x) must be a finite number.")
        info["x"] = x_val

    if y is not None:
        y_val = float(y)
        if not math.isfinite(y_val):
            raise ValueError("Longitude (y) must be a finite number.")
        info["y"] = y_val

    if size is not None:
        size_val = float(size)
        if not math.isfinite(size_val) or size_val <= 0:
            raise ValueError("Node size must be greater than 0.")
        info["size"] = size_val

    for node in graph.nodes:
        if node.get("id") == node_id:
            node["label"] = info["place"]
            node["size"] = info.get("size", DEFAULT_NODE_SIZE)
            if info["x"] is not None and info["y"] is not None:
                node["x"] = info["x"] * 100
                node["y"] = info["y"] * 100
                node["fixed"] = True
            break

    if persist:
        save_graph_data()

    return info

def upsert_road(node_a: int, node_b: int, distance: float, direction: str = "bidirectional", persist: bool = True):
    """Adds or updates a directed or bidirectional road between two existing nodes."""
    if node_a not in locations_meta:
        raise ValueError(f"Origin Node {node_a} does not exist.")
    if node_b not in locations_meta:
        raise ValueError(f"Destination Node {node_b} does not exist.")
    if node_a == node_b:
        raise ValueError("Origin and destination nodes must be different.")

    dist_val = round(float(distance), 6)
    if not math.isfinite(dist_val) or dist_val <= 0:
        raise ValueError("Road distance must be greater than 0.")

    direction_clean = str(direction or "bidirectional").strip().lower()
    if direction_clean not in ("bidirectional", "outgoing"):
        raise ValueError(f"Invalid direction '{direction}'.")

    _upsert_directed_neighbor(node_a, node_b, dist_val)
    if direction_clean == "bidirectional":
        _upsert_directed_neighbor(node_b, node_a, dist_val)

    _rebuild_pyvis_edges()
    if persist:
        save_graph_data()

    return {"from": node_a, "to": node_b, "distance": dist_val, "direction": direction_clean}

def _upsert_directed_neighbor(src_id: int, dst_id: int, distance: float):
    """Inserts or updates a directed edge src_id -> dst_id in both adj_list and locations_meta."""
    adj_list[src_id] = [(nbr, d) for nbr, d in adj_list.get(src_id, []) if nbr != dst_id]
    adj_list[src_id].append((dst_id, distance))

    if src_id in locations_meta:
        meta_neighbors = [
            nbr for nbr in locations_meta[src_id].get("neighbors", []) if int(nbr[0]) != dst_id
        ]
        meta_neighbors.append([dst_id, distance])
        locations_meta[src_id]["neighbors"] = meta_neighbors

def save_graph_data(file_path=None):
    """Persists the current locations_meta graph to locations.json."""
    target_path = Path(file_path) if file_path else _DATA_FILE
    serialized = {}
    for node_id in sorted(locations_meta.keys()):
        info = locations_meta[node_id]
        serialized[str(node_id)] = {
            "place": [info["place"], info["x"], info["y"]],
            "neighbors": [[int(nbr[0]), float(nbr[1])] for nbr in info.get("neighbors", [])],
        }
    with open(target_path, "w", encoding="utf-8") as file:
        json.dump(serialized, file, indent=2)

def add_new_location_with_roads(place: str, x: float, y: float, roads: list = None, persist: bool = True):
    """Adds a new location node and connects it to existing neighboring nodes."""
    place_clean = str(place or "").strip()
    if not place_clean:
        raise ValueError("Location name is required.")

    try:
        x_val = float(x)
        y_val = float(y)
    except (TypeError, ValueError):
        raise ValueError("Valid numeric latitude (x) and longitude (y) coordinates are required.")

    if not (math.isfinite(x_val) and math.isfinite(y_val)):
        raise ValueError("Coordinates must be finite numbers.")

    validated_roads = []
    for idx, road in enumerate(roads or []):
        if not isinstance(road, dict):
            raise ValueError(f"Road entry #{idx + 1} must be an object.")
        try:
            nbr_id = int(road.get("neighbor_id"))
        except (TypeError, ValueError):
            raise ValueError(f"Road entry #{idx + 1} has an invalid neighbor ID.")
        if nbr_id not in locations_meta:
            raise ValueError(f"Neighbor node {nbr_id} does not exist on the graph.")

        try:
            dist_val = round(float(road.get("distance")), 6)
        except (TypeError, ValueError):
            raise ValueError(f"Road entry #{idx + 1} requires a valid numeric distance.")
        if not math.isfinite(dist_val) or dist_val <= 0:
            raise ValueError(f"Road entry #{idx + 1} distance must be greater than 0.")

        direction = str(road.get("direction", "bidirectional")).strip().lower()
        if direction not in ("bidirectional", "outgoing", "incoming"):
            raise ValueError(f"Road entry #{idx + 1} has invalid direction '{direction}'.")

        validated_roads.append((nbr_id, dist_val, direction))

    new_id = max(locations_meta.keys(), default=0) + 1
    locations_meta[new_id] = {
        "id": new_id,
        "place": place_clean,
        "x": x_val,
        "y": y_val,
        "size": DEFAULT_NODE_SIZE,
        "neighbors": [],
    }
    adj_list[new_id] = []

    for nbr_id, dist_val, direction in validated_roads:
        if direction in ("bidirectional", "outgoing"):
            _upsert_directed_neighbor(new_id, nbr_id, dist_val)
        if direction in ("bidirectional", "incoming"):
            _upsert_directed_neighbor(nbr_id, new_id, dist_val)

    add_location(new_id, place_clean, x_val, y_val, size=DEFAULT_NODE_SIZE)
    graph.edges.clear()
    for node_a, node_b, dist, shorter_dist, bidirectional in _build_display_edges():
        add_road(
            node_a,
            node_b,
            dist,
            length=round(shorter_dist * EDGE_LENGTH_SCALE, 2),
            bidirectional=bidirectional,
        )

    if persist:
        save_graph_data()

    return locations_meta[new_id]



# HELPER FUNCTIONS: DIJKSTRA
# Adjacency list stored in memory: {node_id: [(neighbor_id, distance), ...]}
adj_list = {}
locations_meta = {}

def register_directed_edge(node_a: int, node_b: int, distance: float):
    """Stores a single directed edge (node_a -> node_b) in adj_list for shortest-path search."""
    adj_list.setdefault(node_a, []).append((node_b, distance))

def _reconstruct_path(parent: dict, start_id: int, end_id: int):
    """Reconstructs node path from start_id to end_id using parent pointers."""
    path = []
    curr = end_id
    while curr is not None:
        path.append(curr)
        if curr == start_id:
            break
        curr = parent.get(curr)
    if not path or path[-1] != start_id:
        return []
    path.reverse()
    return path

def _dijkstra_with_steps(start_id: int, end_id: int = None):
    """Runs Dijkstra from start_id (stopping early at end_id if given) and returns (min_dist, parent, steps)."""
    if start_id not in adj_list or (end_id is not None and end_id not in adj_list):
        return {}, {}, 0

    pq = [(0.0, start_id)]
    min_dist = {node_id: float("inf") for node_id in adj_list}
    min_dist[start_id] = 0.0
    parent = {node_id: None for node_id in adj_list}
    visited = set()
    steps = 0

    while pq:
        current_dist, current_node = heapq.heappop(pq)
        if current_node in visited:
            continue
        visited.add(current_node)
        steps += 1

        if end_id is not None and current_node == end_id:
            break

        for neighbor_id, weight in adj_list.get(current_node, []):
            if neighbor_id in visited or neighbor_id not in min_dist:
                continue
            steps += 1
            new_dist = current_dist + weight
            if new_dist < min_dist[neighbor_id]:
                min_dist[neighbor_id] = new_dist
                parent[neighbor_id] = current_node
                heapq.heappush(pq, (new_dist, neighbor_id))

    return min_dist, parent, steps

def dijkstra(start_id: int, end_id: int):
    """
    Finds the shortest path from start_id to end_id.
    Returns: (total_distance, path_list)
      - total_distance: float('inf') if unreachable
      - path_list: list of node IDs from start_id to end_id (empty if unreachable)
    """
    if start_id not in adj_list or end_id not in adj_list:
        return float("inf"), []
    if start_id == end_id:
        return 0.0, [start_id]

    min_dist, parent, _ = _dijkstra_with_steps(start_id, end_id)
    if min_dist.get(end_id, float("inf")) == float("inf"):
        return float("inf"), []
    return min_dist[end_id], _reconstruct_path(parent, start_id, end_id)

def _coord_distance(node_a: int, node_b: int) -> float:
    """Returns straight-line coordinate distance between two nodes, or 0.0 if coordinates are missing."""
    info_a = locations_meta.get(node_a, {})
    info_b = locations_meta.get(node_b, {})
    ax, ay = info_a.get("x"), info_a.get("y")
    bx, by = info_b.get("x"), info_b.get("y")
    if ax is None or ay is None or bx is None or by is None:
        return 0.0
    dx = float(ax) - float(bx)
    dy = float(ay) - float(by)
    return (dx * dx + dy * dy) ** 0.5

def _greedy_leg_with_steps(start_id: int, end_id: int):
    """
    Finds an estimated path from start_id to end_id using Greedy Best-First Search
    guided by straight-line coordinate distance (or edge weight if coordinates are absent).
    Returns: (total_distance, path_list, steps)
    """
    if start_id not in adj_list or end_id not in adj_list:
        return float("inf"), [], 0
    if start_id == end_id:
        return 0.0, [start_id], 0

    pq = [(_coord_distance(start_id, end_id), 0.0, start_id)]
    visited = set()
    parent = {start_id: None}
    cum_dist = {start_id: 0.0}
    steps = 0

    while pq:
        _, curr_dist, curr_node = heapq.heappop(pq)
        if curr_node in visited:
            continue
        visited.add(curr_node)
        steps += 1

        if curr_node == end_id:
            return curr_dist, _reconstruct_path(parent, start_id, end_id), steps

        for neighbor_id, weight in adj_list.get(curr_node, []):
            if neighbor_id in visited or neighbor_id not in adj_list:
                continue
            steps += 1
            new_dist = curr_dist + weight
            if neighbor_id not in parent:
                parent[neighbor_id] = curr_node
                cum_dist[neighbor_id] = new_dist
                h = _coord_distance(neighbor_id, end_id)
                # Fall back to edge weight if coordinates are unavailable
                priority = h if h > 0.0 else weight
                heapq.heappush(pq, (priority, new_dist, neighbor_id))

    return float("inf"), [], steps

def _validate_stops(stops: list):
    if not stops:
        raise ValueError("At least one stop is required.")
    if len(stops) > MAX_STOPS:
        raise ValueError(f"At most {MAX_STOPS} stops are allowed.")
    for node_id in stops:
        if node_id not in adj_list:
            return False
    return True

def _append_leg(full_path: list, leg_path: list):
    if not full_path:
        full_path.extend(leg_path)
    else:
        full_path.extend(leg_path[1:])

def sequential_dijkstra(stops: list):
    """Exact shortest route through ordered stops using Sequential Dijkstra."""
    if not _validate_stops(stops):
        return float("inf"), [], 0
    if len(stops) == 1:
        return 0.0, [stops[0]], 0

    total_dist = 0.0
    full_path = []
    total_steps = 0

    for i in range(len(stops) - 1):
        u, v = stops[i], stops[i + 1]
        if u == v:
            _append_leg(full_path, [u])
            continue
        min_dist, parent, steps = _dijkstra_with_steps(u, v)
        total_steps += steps
        leg_dist = min_dist.get(v, float("inf"))
        if leg_dist == float("inf"):
            return float("inf"), [], total_steps
        leg_path = _reconstruct_path(parent, u, v)
        total_dist += leg_dist
        _append_leg(full_path, leg_path)

    return round(total_dist, 6), full_path, total_steps

def sequential_nearest_neighbor_dijkstra(stops: list):
    """Estimated route through ordered stops using Greedy Best-First / Nearest-Neighbor per leg."""
    if not _validate_stops(stops):
        return float("inf"), [], 0
    if len(stops) == 1:
        return 0.0, [stops[0]], 0

    total_dist = 0.0
    full_path = []
    total_steps = 0

    for i in range(len(stops) - 1):
        u, v = stops[i], stops[i + 1]
        leg_dist, leg_path, steps = _greedy_leg_with_steps(u, v)
        total_steps += steps
        if leg_dist == float("inf") or not leg_path:
            return float("inf"), [], total_steps
        total_dist += leg_dist
        _append_leg(full_path, leg_path)

    return round(total_dist, 6), full_path, total_steps

def nearest_neighbor_tsp(stops: list):
    """Estimated route from stops[0] visiting all remaining unordered stops via Nearest-Neighbor Dijkstra."""
    if not _validate_stops(stops):
        return float("inf"), [], 0

    start_id = stops[0]
    remaining = [s for s in dict.fromkeys(stops[1:]) if s != start_id]
    if not remaining:
        return 0.0, [start_id], 0

    curr = start_id
    total_dist = 0.0
    full_path = [start_id]
    total_steps = 0

    while remaining:
        min_dist, parent, steps = _dijkstra_with_steps(curr)
        total_steps += steps

        best_next = min(remaining, key=lambda node_id: min_dist.get(node_id, float("inf")))
        best_dist = min_dist.get(best_next, float("inf"))
        if best_dist == float("inf"):
            return float("inf"), [], total_steps

        leg_path = _reconstruct_path(parent, curr, best_next)
        total_dist += best_dist
        _append_leg(full_path, leg_path)
        remaining.remove(best_next)
        curr = best_next

    return round(total_dist, 6), full_path, total_steps

def branch_and_bound_tsp(stops: list):
    """Exact shortest route from stops[0] visiting all remaining unordered stops via Branch and Bound TSP."""
    if not _validate_stops(stops):
        return float("inf"), [], 0

    start_id = stops[0]
    targets = [s for s in dict.fromkeys(stops[1:]) if s != start_id]
    if not targets:
        return 0.0, [start_id], 0

    nodes_of_interest = [start_id] + targets
    dist_matrix = {}
    parent_matrix = {}
    total_steps = 0

    for src in nodes_of_interest:
        min_dist, parent, steps = _dijkstra_with_steps(src)
        total_steps += steps
        dist_matrix[src] = min_dist
        parent_matrix[src] = parent

    # Admissible lower bound: minimum incoming edge cost into each target from any other stop
    min_in = {}
    for t in targets:
        incoming_costs = [dist_matrix[u].get(t, float("inf")) for u in nodes_of_interest if u != t]
        min_in[t] = min(incoming_costs) if incoming_costs else float("inf")
        if min_in[t] == float("inf"):
            return float("inf"), [], total_steps

    best_cost = float("inf")
    best_order = None

    def _search(curr: int, remaining: set, curr_cost: float, order: list):
        nonlocal best_cost, best_order, total_steps
        total_steps += 1

        if not remaining:
            if curr_cost < best_cost:
                best_cost = curr_cost
                best_order = list(order)
            return

        lower_bound = curr_cost + sum(min_in[t] for t in remaining)
        if lower_bound >= best_cost:
            return

        candidates = sorted(remaining, key=lambda nxt: dist_matrix[curr].get(nxt, float("inf")))
        for nxt in candidates:
            edge_cost = dist_matrix[curr].get(nxt, float("inf"))
            if edge_cost == float("inf") or curr_cost + edge_cost >= best_cost:
                continue
            remaining.remove(nxt)
            order.append(nxt)
            _search(nxt, remaining, curr_cost + edge_cost, order)
            order.pop()
            remaining.add(nxt)

    _search(start_id, set(targets), 0.0, [start_id])

    if best_order is None:
        return float("inf"), [], total_steps

    full_path = []
    for i in range(len(best_order) - 1):
        u, v = best_order[i], best_order[i + 1]
        leg_path = _reconstruct_path(parent_matrix[u], u, v)
        _append_leg(full_path, leg_path)

    return round(best_cost, 6), full_path, total_steps

ROUTE_ALGORITHMS = {
    "ordered_exact": ("Sequential Dijkstra (Exact)", sequential_dijkstra),
    "ordered_estimated": ("Sequential Nearest-Neighbor Dijkstra (Estimated)", sequential_nearest_neighbor_dijkstra),
    "unordered_exact": ("Branch and Bound TSP (Exact)", branch_and_bound_tsp),
    "unordered_estimated": ("Nearest-Neighbor Dijkstra (Estimated)", nearest_neighbor_tsp),
}

def plan_multi_stop_route(stops: list, mode: str = "ordered_exact"):
    """Dispatches multi-stop routing across ordered/unordered and exact/estimated modes."""
    if mode not in ROUTE_ALGORITHMS:
        raise ValueError(f"Unsupported routing mode: {mode}")
    _, solver = ROUTE_ALGORITHMS[mode]
    return solver(stops)


# =========
# INITIALIZATION & DATA LOADING
# =========

# Initialize the directed graph
graph = Network(height="750px", width="100%", bgcolor="#222222", font_color="white", directed=True)
graph.barnes_hut(overlap=0.5)

# Find locations.json robustly relative to this file or current working directory
_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
_DATA_FILE = _DATA_DIR / "locations.json"
if not _DATA_FILE.exists():
    _DATA_FILE = Path("./data/locations.json")

def _build_directed_edges_with_lengths():
    """Builds directed edges from locations_meta, computing shorter pair distances for display length."""
    directed_edges = []
    pair_min_dist = {}

    for node_a, info in locations_meta.items():
        for neighbor in info["neighbors"]:
            node_b = int(neighbor[0])
            if node_b not in locations_meta:
                continue
            dist = float(neighbor[1])
            directed_edges.append((node_a, node_b, dist))
            pair_key = tuple(sorted((node_a, node_b)))
            if pair_key not in pair_min_dist or dist < pair_min_dist[pair_key]:
                pair_min_dist[pair_key] = dist

    return [
        (node_a, node_b, dist, pair_min_dist[tuple(sorted((node_a, node_b)))])
        for node_a, node_b, dist in directed_edges
    ]

def _build_display_edges():
    """Collapses symmetric equal-distance pairs into one bidirectional edge; keeps asymmetric/one-way edges separate."""
    directed_edges = _build_directed_edges_with_lengths()
    dist_lookup = {(node_a, node_b): dist for node_a, node_b, dist, _ in directed_edges}

    display_edges = []
    for node_a, node_b, dist, shorter_dist in directed_edges:
        reverse_dist = dist_lookup.get((node_b, node_a))
        if reverse_dist is not None and reverse_dist == dist:
            if node_a < node_b:
                display_edges.append((node_a, node_b, dist, shorter_dist, True))
        else:
            display_edges.append((node_a, node_b, dist, shorter_dist, False))
    return display_edges

def load_graph_data(file_path=None):
    """Loads graph nodes and directed edges from locations.json into memory."""
    target_path = Path(file_path) if file_path else _DATA_FILE
    with open(target_path, "r", encoding="utf-8") as file:
        raw_data = json.load(file)

    adj_list.clear()
    locations_meta.clear()
    graph.nodes.clear()
    graph.edges.clear()
    graph.node_ids.clear()
    graph.node_map.clear()

    # Step 1: Add all locations
    for key, value in raw_data.items():
        node_id = int(key)
        place_name = value['place'][0]
        x_coord = value['place'][1]
        y_coord = value['place'][2]
        node_size = value.get("size", DEFAULT_NODE_SIZE)
        locations_meta[node_id] = {
            "id": node_id,
            "place": place_name,
            "x": x_coord,
            "y": y_coord,
            "size": node_size,
            "neighbors": value.get("neighbors", [])
        }
        adj_list[node_id] = []
        add_location(node_id, place_name, x_coord, y_coord, size=node_size)

    # Step 2: Register all directed roads for Dijkstra, and collapsed display edges for Pyvis
    for node_a, node_b, dist, _ in _build_directed_edges_with_lengths():
        register_directed_edge(node_a, node_b, dist)
    for node_a, node_b, dist, shorter_dist, bidirectional in _build_display_edges():
        add_road(
            node_a,
            node_b,
            dist,
            length=round(shorter_dist * EDGE_LENGTH_SCALE, 2),
            bidirectional=bidirectional,
        )

    graph.toggle_physics(False)
    return raw_data

# Populate data when module is loaded
load_graph_data()

def get_graph_dict():
    """Returns nodes and display edges formatted for frontend consumption."""
    nodes = []
    for node_id, info in locations_meta.items():
        node_entry = {
            "id": node_id,
            "label": f"{info['place']}",
            "place": info["place"],
            "orig_x": info["x"],
            "orig_y": info["y"],
            "size": info.get("size", DEFAULT_NODE_SIZE),
            "neighbors": info["neighbors"]
        }
        if info["x"] is not None and info["y"] is not None:
            node_entry["x"] = info["x"] * 100
            node_entry["y"] = info["y"] * -100
        nodes.append(node_entry)

    edges = []
    for node_id, nbr_id, dist, shorter_dist, bidirectional in _build_display_edges():
        edges.append({
            "from": node_id,
            "to": nbr_id,
            "distance": dist,
            "shorter_distance": shorter_dist,
            "length": round(shorter_dist * EDGE_LENGTH_SCALE, 2),
            "bidirectional": bidirectional,
            "label": f"{dist} km"
        })

    return {
        "nodes": nodes,
        "edges": edges,
        "locations": locations_meta,
        "use_coordinates": True
    }

if __name__ == "__main__":
    print("Loading data!")
    print("Data loaded successfully!")

    # Generate and save the interactive HTML file
    # notebook=False tells Pyvis you are running this as a regular Python script, not in a Jupyter Notebook
    
    graph.set_options("""
    {
      "edges": {
        "hoverWidth": 0,
        "selectionWidth": 0,
        "color": {
          "hover": "#38bdf8",
          "highlight": "#0ea5e9"
        },
        "arrows": {
          "to": { "enabled": true, "scaleFactor": 0.5 }
        },
        "font": {
          "size": 12,
          "color": "white",
          "strokeWidth": 0
        }
      },
      "nodes": {
        "font": {
          "size": 12,
          "color": "white",
          "strokeWidth": 0
        }
      }
    }
    """)

    html = graph.generate_html(notebook=False)

    zoom_script = """
    <script type="text/javascript">
    (function () {

        var baseNodeFontSizes = {};
        var baseNodeSizes = {};
        var baseNodeStrokeWidths = {};
        var baseEdgeFontSizes = {};
        var baseEdgeStrokeWidths = {};
        var baseEdgeWidths = {};
        var baseArrowScales = {};
        var baseArrowFromScales = {};

        var baseScale = null;
        var initialized = false;
        var rafId = null;

        // HOW STRONGLY ELEMENTS SHRINK WHEN ZOOMING IN
        // 1.0 = constant apparent size
        // 1.5 = moderate shrinking (recommended)
        // 2.0 = aggressive shrinking
        var shrinkPower = 0.5;

        // Limits the apparent size relative to the initial view.
        var minScreenFactor = 0.05;
        var maxScreenFactor = 2.0;


        // ---------------------------------
        // CAPTURE ORIGINAL ELEMENT SIZES
        // ---------------------------------

        function captureBaseSizes() {

            if (initialized) return;

            baseScale = network.getScale();

            nodes.get().forEach(function (n) {

                baseNodeFontSizes[n.id] =
                    (n.font && typeof n.font.size === "number")
                        ? n.font.size : 12;

                baseNodeSizes[n.id] =
                    (typeof n.size === "number")
                        ? n.size : 25;

                baseNodeStrokeWidths[n.id] =
                    (n.font && typeof n.font.strokeWidth === "number")
                        ? n.font.strokeWidth : 0;

            });

            edges.get().forEach(function (e) {

                baseEdgeFontSizes[e.id] =
                    (e.font && typeof e.font.size === "number")
                        ? e.font.size : 12;

                baseEdgeStrokeWidths[e.id] =
                    (e.font && typeof e.font.strokeWidth === "number")
                        ? e.font.strokeWidth : 0;

                baseEdgeWidths[e.id] =
                    (typeof e.width === "number")
                        ? e.width : 1;

                var arrowTo = e.arrows && e.arrows.to;
                var arrowFrom = e.arrows && e.arrows.from;

                baseArrowScales[e.id] =
                    (typeof arrowTo === "object" &&
                    arrowTo !== null &&
                    typeof arrowTo.scaleFactor === "number")
                        ? arrowTo.scaleFactor : 0.5;

                baseArrowFromScales[e.id] =
                    (typeof arrowFrom === "object" &&
                    arrowFrom !== null &&
                    typeof arrowFrom.scaleFactor === "number")
                        ? arrowFrom.scaleFactor : 0.5;

            });

            initialized = true;

            console.log("Zoom scaling initialized.");
            console.log("Initial scale:", baseScale);
        }


        // ---------------------------------
        // APPLY INVERSE ZOOM SCALING
        // ---------------------------------

        function applyZoomScaling() {

            rafId = null;

            if (!initialized) {
                captureBaseSizes();
            }

            var currentScale = network.getScale();

            if (!currentScale || currentScale <= 0 ||
                !baseScale || baseScale <= 0) {
                return;
            }

            // Compare current zoom with the initial zoom.
            var relativeZoom = currentScale / baseScale;

            // Calculate the desired apparent size.
            // Higher zoom = smaller labels and arrowheads.
            var screenFactor = Math.pow(
                relativeZoom,
                1 - shrinkPower
            );

            // Prevent elements from becoming excessively
            // large or excessively small.
            screenFactor = Math.max(
                minScreenFactor,
                Math.min(screenFactor, maxScreenFactor)
            );

            // Compensate for the canvas's own zoom.
            var multiplier = screenFactor / relativeZoom;


            // ---------------------------------
            // UPDATE NODE LABELS
            // ---------------------------------

            var nodeUpdates = nodes.get().map(function (origNode) {

                var id = origNode.id;
                var baseFont = baseNodeFontSizes[id] || 12;
                var baseSize = baseNodeSizes[id] || 25;
                var baseStroke = baseNodeStrokeWidths[id] || 0;

                var existingFont =
                    (origNode.font && typeof origNode.font === "object")
                        ? origNode.font : {};

                return {
                    id: id,
                    size: baseSize * multiplier,

                    font: Object.assign({}, existingFont, {
                        color: "white",
                        size: baseFont * multiplier,
                        strokeWidth: baseStroke * multiplier
                    })
                };

            });


            // ---------------------------------
            // UPDATE EDGE LABELS AND ARROWHEADS
            // ---------------------------------

            var edgeUpdates = edges.get().map(function (origEdge) {

                var id = origEdge.id;
                var baseFont = baseEdgeFontSizes[id] || 12;
                var baseStroke = baseEdgeStrokeWidths[id] || 0;
                var baseWidth = baseEdgeWidths[id] || 1;
                var baseArrow = baseArrowScales[id] || 0.5;

                var existingArrows = origEdge.arrows || {};

                var existingTo =
                    (typeof existingArrows.to === "object" &&
                    existingArrows.to !== null)
                        ? existingArrows.to : {};

                var hasFromArrow = Boolean(
                    existingArrows.from === true ||
                    (typeof existingArrows.from === "object" &&
                    existingArrows.from !== null &&
                    existingArrows.from.enabled)
                );

                var existingFrom =
                    (typeof existingArrows.from === "object" &&
                    existingArrows.from !== null)
                        ? existingArrows.from : {};

                var existingFont =
                    (origEdge.font && typeof origEdge.font === "object")
                        ? origEdge.font : {};

                var updatedArrows = Object.assign({}, existingArrows, {
                    to: Object.assign({}, existingTo, {
                        enabled: true,
                        scaleFactor: baseArrow * multiplier
                    })
                });
                if (hasFromArrow) {
                    var baseArrowFrom = baseArrowFromScales[id] || 0.5;
                    updatedArrows.from = Object.assign({}, existingFrom, {
                        enabled: true,
                        scaleFactor: baseArrowFrom * multiplier
                    });
                }

                return {
                    id: id,
                    width: baseWidth * multiplier,

                    font: Object.assign({}, existingFont, {
                        color: "white",
                        size: baseFont * multiplier,
                        strokeWidth: baseStroke * multiplier
                    }),

                    arrows: updatedArrows
                };

            });


            // Apply the changes.
            if (nodeUpdates.length > 0) {
                nodes.update(nodeUpdates);
            }

            if (edgeUpdates.length > 0) {
                edges.update(edgeUpdates);
            }

        }


        // ---------------------------------
        // SCHEDULE UPDATES
        // ---------------------------------

        function scheduleZoomScaling() {

            if (rafId === null) {
                rafId = window.requestAnimationFrame(applyZoomScaling);
            }

        }


        // Capture original sizes after initial rendering.
        network.once("afterDrawing", function () {

            captureBaseSizes();
            applyZoomScaling();

        });

        // Listen for zoom changes.
        network.on("zoom", scheduleZoomScaling);

    })();
    </script>
    </body>
    """

    html = html.replace("</body>", zoom_script)


    with open("kargograph_map.html", "w", encoding="utf-8") as f:
        f.write(html)
    print("Graph exported to kargograph_map.html! Open this file in your web browser.")

    total_km, route = dijkstra(1, 9)
    print(f"Shortest distance: {round(total_km, 2)} km | Path: {route}")
