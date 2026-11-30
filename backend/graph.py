import json, heapq
from pathlib import Path
from pyvis.network import Network
# JSON is a way to store a dictionary into a file
# Pyvis is a Python library dedicated to visualizing data structures such as graphs  |  https://pyvis.readthedocs.io/en/latest/tutorial.html#getting-started


# -----------------------
# CONFIGURATION
# -----------------------

EDGE_LENGTH_SCALE = 1000
DEFAULT_NODE_SIZE = 15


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

def remove_location(node_id: int):
    """Removes a location and bridges its incoming/outgoing roads to preserve connectivity."""
    if node_id not in adj_list and node_id not in locations_meta:
        return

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

    for src_id, w_in in incoming:
        for dst_id, w_out in outgoing:
            if src_id == dst_id:
                continue
            combined_dist = round(w_in + w_out, 6)

            existing_adj = {nbr: d for nbr, d in adj_list.get(src_id, [])}
            if dst_id not in existing_adj or combined_dist < existing_adj[dst_id]:
                new_neighbors = [(nbr, d) for nbr, d in adj_list.get(src_id, []) if nbr != dst_id]
                new_neighbors.append((dst_id, combined_dist))
                adj_list[src_id] = new_neighbors

            if src_id in locations_meta:
                best_dist = (
                    existing_adj[dst_id]
                    if dst_id in existing_adj and existing_adj[dst_id] <= combined_dist
                    else combined_dist
                )
                meta_neighbors = [
                    nbr for nbr in locations_meta[src_id]["neighbors"] if int(nbr[0]) != dst_id
                ]
                meta_neighbors.append([dst_id, best_dist])
                locations_meta[src_id]["neighbors"] = meta_neighbors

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

def remove_road(node_a: int, node_b: int):
    """Removes an edge from the adjacency list of both nodes it is associated with."""
    if node_a in adj_list:
        adj_list[node_a] = [(nbr, dist) for nbr, dist in adj_list[node_a] if nbr != node_b]
    if node_b in adj_list:
        adj_list[node_b] = [(nbr, dist) for nbr, dist in adj_list[node_b] if nbr != node_a]

    if node_a in locations_meta:
        locations_meta[node_a]["neighbors"] = [
            nbr for nbr in locations_meta[node_a]["neighbors"] if int(nbr[0]) != node_b
        ]
    if node_b in locations_meta:
        locations_meta[node_b]["neighbors"] = [
            nbr for nbr in locations_meta[node_b]["neighbors"] if int(nbr[0]) != node_a
        ]

    graph.edges[:] = [
        e for e in graph.edges
        if not (
            (e.get("from") == node_a and e.get("to") == node_b)
            or (e.get("from") == node_b and e.get("to") == node_a)
        )
    ]



# HELPER FUNCTIONS: DIJKSTRA
# Adjacency list stored in memory: {node_id: [(neighbor_id, distance), ...]}
adj_list = {}
locations_meta = {}

def register_directed_edge(node_a: int, node_b: int, distance: float):
    """Stores a single directed edge (node_a -> node_b) in adj_list for shortest-path search."""
    adj_list.setdefault(node_a, []).append((node_b, distance))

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

    # Min-heap entries: (cumulative_distance, current_node_id)
    pq = [(0.0, start_id)]
    min_dist = {node_id: float("inf") for node_id in adj_list}
    min_dist[start_id] = 0.0
    parent = {node_id: None for node_id in adj_list}
    visited = set()

    while pq:
        current_dist, current_node = heapq.heappop(pq)

        if current_node in visited:
            continue
        visited.add(current_node)

        # Early exit once we pop the destination with its shortest distance
        if current_node == end_id:
            break

        for neighbor_id, weight in adj_list.get(current_node, []):
            if neighbor_id in visited or neighbor_id not in min_dist:
                continue

            new_dist = current_dist + weight
            if new_dist < min_dist[neighbor_id]:
                min_dist[neighbor_id] = new_dist
                parent[neighbor_id] = current_node
                heapq.heappush(pq, (new_dist, neighbor_id))

    if min_dist[end_id] == float("inf"):
        return float("inf"), []

    # Reconstruct path from end_id back to start_id
    path = []
    curr = end_id
    while curr is not None:
        path.append(curr)
        curr = parent[curr]
    path.reverse()

    return min_dist[end_id], path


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
        var minScreenFactor = 0.1;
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
