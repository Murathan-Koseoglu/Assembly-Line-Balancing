"""
goal_chasing.py  —  Goal-chasing heuristic for Mixed-Model Sequencing (Part II)

Reference:
    Miltenburg, J. (1989). Level schedules for mixed-model assembly lines in
    just-in-time production systems. Management Science, 35(2), 192-207.

Algorithm (Goal Chasing Method 1 — Miltenburg 1989):
    At each sequence position n = 1, 2, …, N:
        For each candidate product p with remaining demand > 0:
            Compute the deviation if we were to choose p:
                ideal count for product q after position n  =  (n / N) * demand[q]
                actual count for product q if we choose p  =  current_count[q] + (1 if q == p else 0)
                deviation(p) = sum over q of  (actual_count[q] - ideal_count[q])^2
        Choose the product p* with the minimum deviation.
        Update current_count[p*] += 1.

This produces a "level" sequence where each product's cumulative count stays
as close as possible to its ideal straight-line trajectory.  Sequences that
are level across all product types minimise peak station overload and reduce
the buffer requirements between consecutive stations.

Complexity:  O(N × P²)  —  polynomial, always produces a feasible sequence.
"""

import json
import os
import sys
import time


# ─────────────────────────────────────────────────────────────────────────────
# Make mmsp_solver importable when goal_chasing is run from the heuristic/ dir.
# We need two helper functions from mmsp_solver: load_json and
# build_station_product_loads.  They live in ../solver/.
# ─────────────────────────────────────────────────────────────────────────────
_script_dir  = os.path.dirname(os.path.abspath(__file__))
_solver_dir  = os.path.join(_script_dir, "..", "solver")
if _solver_dir not in sys.path:
    sys.path.insert(0, _solver_dir)

from mmsp_solver import load_json, build_station_product_loads, compute_buffer_requirements


# ─────────────────────────────────────────────────────────────────────────────
# Goal-chasing heuristic
# ─────────────────────────────────────────────────────────────────────────────

def run_goal_chasing(scenario_name, order_size,
                     part1_instance="medium", part1_method="solver"):
    """
    Run the goal-chasing heuristic for one MMSP instance.

    Parameters
    ----------
    scenario_name : str
        "balanced", "imbalanced", or "stressed".
    order_size : int
        Total orders in the sequence (10, 30, 100, or 200).
    part1_instance : str
        Which Part I instance to read station assignments from.
    part1_method : str
        "solver" or "heuristic"  —  which Part I result to use.

    Returns
    -------
    dict : result summary (also saved to results/sequencing/).
    """
    print(f"\n{'='*60}")
    print(f"  GOAL CHASING — {scenario_name.upper()} / {order_size} orders")
    print(f"{'='*60}")

    # ── Locate file paths relative to this script ─────────────────────────────
    base_dir  = os.path.join(_script_dir, "..")
    data_dir  = os.path.join(base_dir, "data")
    res_dir   = os.path.join(base_dir, "results")
    orders_dir = os.path.join(data_dir, "orders")

    # ── Load all required data ────────────────────────────────────────────────
    instance_data = load_json(
        os.path.join(data_dir, f"instance_{part1_instance}.json")
    )

    prefix       = "solver" if part1_method == "solver" else "heuristic"
    part1_result = load_json(
        os.path.join(res_dir, f"{prefix}_{part1_instance}.json")
    )
    assignment = part1_result["assignment"]   # {str(station): [task_ids]}

    products_data = load_json(os.path.join(data_dir, "products.json"))
    products      = products_data["products"]

    order_book = load_json(
        os.path.join(orders_dir, f"orders_{scenario_name}_{order_size}.json")
    )
    demand = order_book["demand"]   # {product_code: int}

    CT = instance_data["cycle_time"]   # 180 seconds

    # Build the station × product load matrix
    t, product_codes = build_station_product_loads(
        instance_data, assignment, products
    )
    stations = sorted(int(k) for k in assignment.keys())

    N = order_size
    print(f"  Stations        : {len(stations)}")
    print(f"  Products        : {len(product_codes)}")
    print(f"  Sequence length : {N}")
    print(f"  Cycle time      : {CT}s")

    # ── Goal-chasing algorithm ────────────────────────────────────────────────

    start_time = time.time()

    # Track how many of each product we have placed so far
    current_count = {p: 0 for p in product_codes}

    # Track how many of each product still need to be placed
    remaining = {p: demand[p] for p in product_codes}

    sequence = []   # the output: list of product codes, length N

    for n in range(1, N + 1):

        best_product   = None
        best_deviation = float("inf")

        # Try every product that still has remaining demand
        for p_candidate in product_codes:
            if remaining[p_candidate] <= 0:
                continue

            # Compute the sum-of-squared-deviations if we choose p_candidate.
            # For each product q:
            #   ideal_count[q] after placing position n = (n/N) * demand[q]
            #   actual_count[q] = current_count[q] + (1 if q == p_candidate else 0)
            total_deviation = 0.0
            for q in product_codes:
                ideal_q  = (n / N) * demand[q]
                actual_q = current_count[q] + (1 if q == p_candidate else 0)
                diff     = actual_q - ideal_q
                total_deviation += diff * diff

            # Keep the candidate with the smallest deviation.
            # Tie-break: the product that appears earlier in product_codes list wins
            # (deterministic, no random choice needed).
            if total_deviation < best_deviation:
                best_deviation = total_deviation
                best_product   = p_candidate

        # Place the chosen product at position n
        sequence.append(best_product)
        current_count[best_product] += 1
        remaining[best_product]     -= 1

    runtime = time.time() - start_time

    # ── Feasibility check ─────────────────────────────────────────────────────
    feasible = True
    for p in product_codes:
        if current_count[p] != demand[p]:
            feasible = False
            print(f"  ERROR: demand not satisfied for {p}: "
                  f"placed={current_count[p]}, required={demand[p]}")

    # ── Compute overload for the heuristic sequence ───────────────────────────
    #
    # Overload at position n for station k:
    #   overload[k,n] = max(0,  t[k, sequence[n]]  -  CT)
    # This is the same definition used in the MILP Constraint 3.
    #
    total_overload       = 0.0
    overload_per_station = {str(k): 0.0 for k in stations}

    for pos_idx, p in enumerate(sequence):
        for k in stations:
            station_load  = t[(k, p)]
            pos_overload  = max(0.0, station_load - CT)
            total_overload            += pos_overload
            overload_per_station[str(k)] += pos_overload

    total_overload = round(total_overload, 2)
    for k_str in overload_per_station:
        overload_per_station[k_str] = round(overload_per_station[k_str], 2)

    print("\n  ── RESULTS ──────────────────────────────────────")
    print(f"  Total overload  : {total_overload}s")
    print(f"  Runtime         : {runtime * 1000:.2f}ms")
    print(f"  Feasible        : {'YES' if feasible else 'NO'}")

    if overload_per_station:
        worst_k = max(overload_per_station, key=lambda k: overload_per_station[k])
        print(f"  Worst station   : Station {worst_k} "
              f"({overload_per_station[worst_k]:.1f}s)")

    print(f"  First 10 pos    : {sequence[:10]}")

    # ── Also compute the naive BATCH sequence overload (for comparison) ────────
    #
    # The order book stores a naive_order_list where all boards of the same type
    # are batched together.  Its total overload is the worst-case baseline.
    naive_sequence = order_book.get("naive_order_list", [])
    naive_overload = 0.0
    for p in naive_sequence:
        for k in stations:
            naive_overload += max(0.0, t[(k, p)] - CT)
    naive_overload = round(naive_overload, 2)
    print(f"  Naive batch OL  : {naive_overload}s  (all same-type boards together)")

    # ── Buffer simulation (sequence-dependent metric) ─────────────────────────
    #
    # Unlike total overload (which is sequence-invariant), the inter-station
    # buffer level at each time step depends on the ORDER in which boards arrive.
    # A naive batch sequence concentrates all heavy boards consecutively, forcing
    # the buffer to absorb many overloads before any idle slot drains it.
    # Goal chasing spreads heavy boards evenly, so the buffer never accumulates
    # more than ~1 overload event before a lighter board provides a drain.
    buffer_stats       = compute_buffer_requirements(sequence, stations, t, CT)
    naive_buffer_stats = (
        compute_buffer_requirements(naive_sequence, stations, t, CT)
        if naive_sequence else None
    )

    print("\n  ── BUFFER ANALYSIS (sequence-dependent) ─────────")
    print(f"  GC peak buffer  : {buffer_stats['peak_slots']:.3f} slots "
          f"(Station {buffer_stats['peak_station']})")
    print(f"  GC total slots  : {buffer_stats['total_slots']:.3f}")
    if naive_buffer_stats:
        print(f"  Naive peak buf  : {naive_buffer_stats['peak_slots']:.3f} slots  "
              f"<-- batching concentrates pressure")
        savings = 0.0
        if naive_buffer_stats["peak_slots"] > 0:
            savings = (1 - buffer_stats["peak_slots"] /
                       naive_buffer_stats["peak_slots"]) * 100
        print(f"  Buffer saving   : {savings:.1f}%  (goal chasing vs naive batch)")

    # ── Save results ──────────────────────────────────────────────────────────
    seq_results_dir = os.path.join(base_dir, "results", "sequencing")
    os.makedirs(seq_results_dir, exist_ok=True)

    # Sequence-DEPENDENT per-station buffer (the meaningful metric).
    # The "overload_per_station" field below is kept for backward compatibility
    # with old visualisations, but note that the SUM of overloads is
    # sequence-invariant — only the BUFFER metric reflects sequencing quality.
    buffer_per_station = buffer_stats["max_buffer_sec"] if buffer_stats else {}

    results = {
        "method":                "GoalChasing",
        "scenario":              scenario_name,
        "order_size":            order_size,
        "part1_instance":        part1_instance,
        "part1_method":          part1_method,
        "feasible":              feasible,
        "total_overload_sec":    total_overload,
        "naive_batch_overload_sec": naive_overload,
        "runtime_seconds":       round(runtime, 6),
        "runtime_ms":            round(runtime * 1000, 4),
        "sequence":              sequence,
        "overload_per_station":  overload_per_station,    # sequence-INVARIANT (legacy)
        "buffer_per_station":    buffer_per_station,      # sequence-DEPENDENT (preferred)
        "cycle_time":            CT,
        "buffer_stats":          buffer_stats,
        "naive_buffer_stats":    naive_buffer_stats,
    }

    out_path = os.path.join(
        seq_results_dir,
        f"mmsp_heuristic_{scenario_name}_{order_size}.json"
    )
    with open(out_path, "w") as f:
        json.dump(results, f, indent=2)
    print(f"  Saved           ->  {out_path}")

    return results


# ─────────────────────────────────────────────────────────────────────────────
# Standalone: quick smoke test
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    result = run_goal_chasing(
        scenario_name  = "balanced",
        order_size     = 10,
        part1_instance = "medium",
        part1_method   = "solver",
    )
    print("\nSmoke test complete.")
    print(f"  Total overload : {result['total_overload_sec']}s")
    print(f"  Feasible       : {result['feasible']}")
    print(f"  Runtime        : {result['runtime_ms']:.2f}ms")
