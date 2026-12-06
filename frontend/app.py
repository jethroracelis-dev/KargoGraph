#!/usr/bin/env python3
"""
KargoGraph - Fuel-Efficient Logistics Route Optimizer
Group 5 | CPE 3104
Ayap | Lastimozo | Racelis

Frontend Web Server & API Handler
Runs Dijkstra's algorithm from backend/graph.py and serves the interactive UI.
"""

import sys
import json
import urllib.parse
from pathlib import Path
from http.server import HTTPServer, SimpleHTTPRequestHandler
import socketserver
import webbrowser

# Ensure root directory is in sys.path so backend modules can be imported
ROOT_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = Path(__file__).resolve().parent
LIB_DIR = ROOT_DIR / "lib"

if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

try:
    from backend.graph import (
        dijkstra,
        get_graph_dict,
        locations_meta,
        adj_list,
        plan_multi_stop_route,
        add_new_location_with_roads,
        update_location,
        remove_location,
        upsert_road,
        remove_road,
        ROUTE_ALGORITHMS,
        MAX_STOPS,
    )
except Exception as e:
    print(f"[Warning] Error importing from backend.graph: {e}")
    dijkstra = None
    get_graph_dict = None
    locations_meta = {}
    adj_list = {}
    plan_multi_stop_route = None
    add_new_location_with_roads = None
    update_location = None
    remove_location = None
    upsert_road = None
    remove_road = None
    ROUTE_ALGORITHMS = {}
    MAX_STOPS = 10

PORT = 5000
HOST = "127.0.0.1"

# Average cargo truck fuel consumption (approx 0.12 liters per km for light-medium logistics)
FUEL_RATE_L_PER_KM = 0.12
FUEL_COST_PER_LITER = 65.50  # PHP per liter reference


class KargoGraphHandler(SimpleHTTPRequestHandler):
    """Custom HTTP handler serving frontend assets and JSON API routes."""

    def end_headers(self):
        # Enable CORS for local testing
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)

        # Route 1: Serve Main UI Pages
        if path in ("/", "/home.html", "/index.html"):
            home_file = FRONTEND_DIR / "home.html"
            if home_file.exists():
                self._serve_static_file(home_file)
                return
            fallback_file = FRONTEND_DIR / "plan_route.html"
            if fallback_file.exists():
                self._serve_static_file(fallback_file)
                return
            self.send_error(404, "Homepage not found.")
            return

        # Serve any known frontend HTML or JS file directly
        FRONTEND_PAGES = {
            "/plan_route.html", "/modify_map.html", "/about.html",
            "/saved_routes.html", "/account.html",
            "/auth.js",
        }
        if path in FRONTEND_PAGES:
            f = FRONTEND_DIR / path.lstrip("/")
            if f.exists():
                self._serve_static_file(f)
                return
            self.send_error(404, f"{path} not found.")
            return

        # Route 2: API - Get Graph Structure
        if path == "/api/graph":
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            graph_data = get_graph_dict() if get_graph_dict else {}
            payload = json.dumps(graph_data).encode("utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return

        # Route 3: API - Calculate Route via GET query params
        if path == "/api/route":
            try:
                stops_param = query.get("stops", [None])[0]
                mode = query.get("mode", ["ordered_exact"])[0]
                if stops_param:
                    stops = [int(x.strip()) for x in stops_param.split(",") if x.strip()]
                else:
                    start_id = int(query.get("start", [None])[0])
                    dest_id = int(query.get("destination", [None])[0])
                    stops = [start_id, dest_id]
                result = self._calculate_route_response(stops, mode=mode)
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                payload = json.dumps(result).encode("utf-8")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return
            except Exception as e:
                self.send_response(400)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                error_resp = json.dumps({"error": str(e)}).encode("utf-8")
                self.send_header("Content-Length", str(len(error_resp)))
                self.end_headers()
                self.wfile.write(error_resp)
                return

        # Route 4: Static assets in lib/ (vis-network, etc.)
        if path.startswith("/lib/"):
            rel_path = path[len("/lib/"):]
            file_path = LIB_DIR / rel_path
            if file_path.exists() and file_path.is_file():
                self._serve_static_file(file_path)
                return

        # Route 5: Static assets in frontend/
        if path.startswith("/frontend/"):
            rel_path = path[len("/frontend/"):]
            file_path = FRONTEND_DIR / rel_path
            if file_path.exists() and file_path.is_file():
                self._serve_static_file(file_path)
                return

        # Fallback to standard handler
        return super().do_GET()

    def _send_json(self, status_code: int, data: dict):
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        payload = json.dumps(data).encode("utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        content_length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(content_length).decode("utf-8") if content_length > 0 else "{}"

        if path == "/api/route":
            try:
                params = json.loads(body)
                mode = params.get("mode", "ordered_exact")
                if "stops" in params and isinstance(params["stops"], list):
                    stops = [int(x) for x in params["stops"]]
                else:
                    start_id = int(params.get("start"))
                    dest_id = int(params.get("destination"))
                    stops = [start_id, dest_id]
                result = self._calculate_route_response(stops, mode=mode)
                self._send_json(200, result)
                return
            except Exception as e:
                self._send_json(400, {"error": str(e)})
                return

        if path == "/api/locations":
            if add_new_location_with_roads is None or get_graph_dict is None:
                self._send_json(503, {"error": "Backend graph module unavailable."})
                return
            try:
                params = json.loads(body)
                new_loc = add_new_location_with_roads(
                    place=params.get("place"),
                    x=params.get("x"),
                    y=params.get("y"),
                    roads=params.get("roads", []),
                    persist=True,
                )
                self._send_json(201, {"location": new_loc, "graph": get_graph_dict()})
                return
            except Exception as e:
                self._send_json(400, {"error": str(e)})
                return

        if path == "/api/locations/remove":
            if remove_location is None or get_graph_dict is None:
                self._send_json(503, {"error": "Backend graph module unavailable."})
                return
            try:
                params = json.loads(body)
                node_id = int(params.get("node_id"))
                if node_id not in locations_meta:
                    self._send_json(404, {"error": f"Location Node {node_id} does not exist."})
                    return
                removed = remove_location(node_id, persist=True)
                self._send_json(200, {"removed": removed, "graph": get_graph_dict()})
                return
            except Exception as e:
                self._send_json(400, {"error": str(e)})
                return

        if path == "/api/locations/update":
            if update_location is None or get_graph_dict is None:
                self._send_json(503, {"error": "Backend graph module unavailable."})
                return
            try:
                params = json.loads(body)
                node_id = int(params.get("node_id"))
                updated = update_location(
                    node_id=node_id,
                    place=params.get("place"),
                    x=params.get("x"),
                    y=params.get("y"),
                    size=params.get("size"),
                    persist=True,
                )
                self._send_json(200, {"location": updated, "graph": get_graph_dict()})
                return
            except Exception as e:
                self._send_json(400, {"error": str(e)})
                return

        if path == "/api/roads":
            if upsert_road is None or get_graph_dict is None:
                self._send_json(503, {"error": "Backend graph module unavailable."})
                return
            try:
                params = json.loads(body)
                road = upsert_road(
                    node_a=int(params.get("from_id")),
                    node_b=int(params.get("to_id")),
                    distance=float(params.get("distance")),
                    direction=params.get("direction", "bidirectional"),
                    persist=True,
                )
                self._send_json(200, {"road": road, "graph": get_graph_dict()})
                return
            except Exception as e:
                self._send_json(400, {"error": str(e)})
                return

        if path == "/api/roads/remove":
            if remove_road is None or get_graph_dict is None:
                self._send_json(503, {"error": "Backend graph module unavailable."})
                return
            try:
                params = json.loads(body)
                node_a = int(params.get("from_id"))
                node_b = int(params.get("to_id"))
                direction = params.get("direction", "bidirectional")
                remove_road(node_a, node_b, direction=direction, persist=True)
                self._send_json(200, {"graph": get_graph_dict()})
                return
            except Exception as e:
                self._send_json(400, {"error": str(e)})
                return

        self.send_error(404, "API endpoint not found")

    def _serve_static_file(self, file_path: Path):
        suffix = file_path.suffix.lower()
        content_types = {
            ".js": "application/javascript",
            ".css": "text/css",
            ".html": "text/html; charset=utf-8",
            ".json": "application/json",
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".svg": "image/svg+xml"
        }
        content_type = content_types.get(suffix, "application/octet-stream")
        content = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _calculate_route_response(self, stops: list, mode: str = "ordered_exact"):
        """Executes the selected Dijkstra variation from backend.graph and prepares detailed metrics."""
        if plan_multi_stop_route is None:
            raise RuntimeError("Backend routing algorithm is not loaded.")

        if not stops or len(stops) < 2:
            raise ValueError("At least 2 locations (start and destination) are required.")
        if len(stops) > MAX_STOPS:
            raise ValueError(f"At most {MAX_STOPS} locations are allowed.")
        if mode not in ROUTE_ALGORITHMS:
            raise ValueError(f"Unsupported routing mode: {mode}")

        algo_label, _ = ROUTE_ALGORITHMS[mode]
        start_id = stops[0]
        dest_id = stops[-1]
        total_distance, path, steps = plan_multi_stop_route(stops, mode=mode)

        if total_distance == float("inf") or not path:
            return {
                "success": False,
                "reachable": False,
                "start": start_id,
                "destination": dest_id,
                "stops": stops,
                "mode": mode,
                "steps": steps,
                "total_distance": None,
                "path": [],
                "hops": [],
                "algorithm": algo_label,
                "message": f"No accessible route found for stops {stops}."
            }

        # Build detailed step-by-step hops
        hops = []
        cumulative = 0.0
        for i in range(len(path)):
            curr_id = path[i]
            curr_info = locations_meta.get(curr_id, {})
            curr_name = curr_info.get("place", str(curr_id))

            leg_dist = 0.0
            if i > 0:
                prev_id = path[i - 1]
                # Look up edge distance between prev_id and curr_id in adj_list
                for nbr_id, weight in adj_list.get(prev_id, []):
                    if nbr_id == curr_id:
                        leg_dist = weight
                        break
                cumulative += leg_dist

            hops.append({
                "step": i + 1,
                "node_id": curr_id,
                "place_name": str(curr_name),
                "leg_distance": leg_dist,
                "cumulative_distance": round(cumulative, 2)
            })

        # Calculate estimated fuel consumption and cost
        est_liters = round(total_distance * FUEL_RATE_L_PER_KM, 2)
        est_cost = round(est_liters * FUEL_COST_PER_LITER, 2)

        start_name = locations_meta.get(start_id, {}).get("place", str(start_id))
        dest_name = locations_meta.get(dest_id, {}).get("place", str(dest_id))

        return {
            "success": True,
            "reachable": True,
            "start": start_id,
            "start_name": str(start_name),
            "destination": dest_id,
            "destination_name": str(dest_name),
            "stops": stops,
            "mode": mode,
            "steps": steps,
            "total_distance": round(total_distance, 2),
            "path": path,
            "hops": hops,
            "total_stops": len(path),
            "fuel_liters": est_liters,
            "fuel_cost_php": est_cost,
            "algorithm": algo_label
        }


def run_server(port=PORT):
    
    # Try preferred port, fallback to alternatives if occupied
    for candidate_port in [port, 5001, 5002, 8080]:
        try:
            server = socketserver.TCPServer((HOST, candidate_port), KargoGraphHandler)
            print("=" * 60)
            print("  KARGO GRAPH - Fuel-Efficient Logistics Route Optimizer")
            print("  CPE 3104 | GROUP 5 (Ayap | Lastimozo | Racelis)")
            print("=" * 60)
            print(f"  ✓ Server running at: http://{HOST}:{candidate_port}")
            print(f"  ✓ Interactive graph & Dijkstra loaded from backend/graph.py")
            print(f"  ✓ Open http://{HOST}:{candidate_port} in your browser")
            print("=" * 60)
            print("Press Ctrl+C to stop the server.")
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                print("\nServer shutting down.")
            finally:
                server.server_close()
            return
        except OSError as e:
            if "Address already in use" in str(e) or e.errno == 10048:
                continue
            raise e

    print(f"Error: Unable to bind server to ports {port}-8080.")


if __name__ == "__main__":
    cli_port = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else PORT
    run_server(cli_port)
