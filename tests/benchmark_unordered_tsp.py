"""
Benchmarking Script for Option A: Unordered TSP Routing
Compares branch_and_bound_tsp (Exact) vs. nearest_neighbor_tsp (Estimated)
across synthetic graph sizes n = 10, 25, 50, 75, 100.

Measures mean execution time (ms) using time.perf_counter(), peak memory (KB)
using tracemalloc, speedup ratio, and algorithm step counts for Section 5.3 (Table 5).
"""

import random
import statistics
import sys
import time
import tracemalloc
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import backend.graph as bg

GRAPH_SIZES = [10, 25, 50, 75, 100]
NUM_STOPS = 6
TRIALS = 5


def build_synthetic_graph(n: int, seed: int):
    """Generates a connected synthetic weighted graph with n nodes."""
    rng = random.Random(seed)
    bg.adj_list.clear()
    bg.locations_meta.clear()

    for i in range(1, n + 1):
        bg.locations_meta[i] = {
            "place": f"Node_{i}",
            "x": rng.uniform(0, 1000),
            "y": rng.uniform(0, 1000),
            "size": 25,
        }
        bg.adj_list[i] = []

    # Spanning tree for guaranteed connectivity
    for i in range(2, n + 1):
        parent = rng.randint(1, i - 1)
        w = round(rng.uniform(1.0, 50.0), 2)
        bg.adj_list[parent].append((i, w))
        bg.adj_list[i].append((parent, w))

    # Additional random edges
    extra = min(n * 2, n * (n - 1) // 2)
    for _ in range(extra):
        u, v = rng.sample(range(1, n + 1), 2)
        w = round(rng.uniform(1.0, 50.0), 2)
        bg.adj_list[u].append((v, w))
        bg.adj_list[v].append((u, w))


def measure_solver(solver, stops: list):
    """Runs a single solver call and returns (elapsed_ms, peak_kb, steps, dist)."""
    tracemalloc.start()
    t0 = time.perf_counter()
    dist, _, steps = solver(stops)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return elapsed_ms, peak_bytes / 1024.0, steps, dist


def run_benchmarks():
    header = (
        f"{'Size (n)':<10} | {'BnB (ms)':<9} | {'NN (ms)':<8} | {'Speedup':<8} | "
        f"{'BnB KB':<7} | {'NN KB':<7} | {'BnB Steps':<9} | {'NN Steps':<8} | "
        f"{'BnB Dist (km)':<13} | {'NN Dist (km)':<12}"
    )
    sep = "-" * len(header)

    print(f"Benchmarking Option A (Unordered TSP) | Stops per route: {NUM_STOPS} | Trials per size: {TRIALS}")
    print(sep)
    print(header)
    print(sep)

    for n in GRAPH_SIZES:
        bnb_times, nn_times = [], []
        bnb_mems, nn_mems = [], []
        bnb_steps_list, nn_steps_list = [], []
        bnb_dists, nn_dists = [], []

        for trial in range(TRIALS):
            seed = 1000 + n * 10 + trial
            build_synthetic_graph(n, seed)
            rng = random.Random(seed)
            stops = rng.sample(range(1, n + 1), min(NUM_STOPS, n))

            # Both algorithms run on the exact same graph and a copy of the same stops
            t_bnb, m_bnb, s_bnb, d_bnb = measure_solver(bg.branch_and_bound_tsp, list(stops))
            t_nn, m_nn, s_nn, d_nn = measure_solver(bg.nearest_neighbor_tsp, list(stops))

            bnb_times.append(t_bnb)
            nn_times.append(t_nn)
            bnb_mems.append(m_bnb)
            nn_mems.append(m_nn)
            bnb_steps_list.append(s_bnb)
            nn_steps_list.append(s_nn)
            bnb_dists.append(d_bnb)
            nn_dists.append(d_nn)

        bnb_mean = statistics.mean(bnb_times)
        nn_mean = statistics.mean(nn_times)
        speedup = (bnb_mean / nn_mean) if nn_mean > 0 else 0.0
        bnb_mem = max(bnb_mems)
        nn_mem = max(nn_mems)
        bnb_steps_mean = statistics.mean(bnb_steps_list)
        nn_steps_mean = statistics.mean(nn_steps_list)
        bnb_dist_mean = statistics.mean(bnb_dists)
        nn_dist_mean = statistics.mean(nn_dists)

        print(
            f"n = {n:<6} | {bnb_mean:<9.3f} | {nn_mean:<8.3f} | {speedup:<7.2f}x | "
            f"{bnb_mem:<7.2f} | {nn_mem:<7.2f} | {bnb_steps_mean:<9.1f} | {nn_steps_mean:<8.1f} | "
            f"{bnb_dist_mean:<13.2f} | {nn_dist_mean:<12.2f}"
        )

    print(sep)


if __name__ == "__main__":
    run_benchmarks()
