"""
mmsp_solver.py  —  MILP for Mixed-Model Sequencing: Peak Buffer Minimization (Part II)

Stage 2 of a two-stage model:
  Stage 1 (Part I)  —  Long-term line design: assign tasks to workstations (SALBP-1).
  Stage 2 (Part II) —  Short-term sequencing: given the line, find the product sequence
                         that minimises peak inter-station buffer pressure.

Why not minimise total work overload?
  Total overload = sum_p demand[p] * sum_k max(0, t[k,p] - CT)
  This expression contains NO sequence index.  It is sequence-INVARIANT:
  any feasible permutation achieves the same value, so it cannot distinguish
  naive batching from interleaved sequencing.

Correct objective — Peak Buffer Minimization (Hopp & Spearman 2008):
  min  B_max  +  EPSILON * sum_{k,n} B[k,n]

Sets:
    N  =  sequence positions  {1, 2, ..., total_orders}
    P  =  product types       {PCB-STD, PCB-HPW, ..., PCB-OEM}
    K  =  workstations        {from Part I line design}

Parameters:
    demand[p]  =  number of boards of product p in the weekly order book
    t[k,p]     =  total processing time at station k for product p  (seconds)
    CT         =  cycle time  (180 seconds)
    EPSILON    =  0.0001  (tie-break weight for total buffer accumulation)

Decision variables:
    x[n,p]  ∈ {0,1}    1 if position n produces product p
    B[k,n]  ≥ 0        inter-station buffer pressure after station k at position n
    B_max   ≥ 0        peak buffer pressure across all stations and positions

Objective:
    Minimise  B_max  +  EPSILON * sum_k sum_n B[k,n]

Constraints:
    (1)  One product per position:  sum_p x[n,p] = 1              for each n
    (2)  Demand satisfaction:       sum_n x[n,p] = demand[p]      for each p
    (3)  Buffer balance (n=1):      B[k,1] >= sum_p t[k,p]*x[1,p] - CT    for each k
    (4)  Buffer balance (n>1):      B[k,n] >= B[k,n-1] + sum_p t[k,p]*x[n,p] - CT
    (5)  Peak buffer:               B_max >= B[k,n]                for each k,n
    (6)  Non-negativity:            x[n,p] in {0,1}, B[k,n]>=0, B_max>=0

References:
    Hopp, W. J., & Spearman, M. L. (2008). Factory Physics (3rd ed.). Waveland Press.
    Miltenburg, J. (1989). Level schedules for mixed-model assembly lines.
        Management Science, 35(2), 192-207.
    Boysen, N., Fliedner, M., & Scholl, A. (2009). Sequencing mixed-model assembly
        lines: Survey, classification and model critique. EJOR, 192(2), 349-373.
"""

import json
import os
import time

import pulp


# ─────────────────────────────────────────────────────────────────────────────
# Helper: load any JSON file
# ─────────────────────────────────────────────────────────────────────────────

def load_json(filepath):
    """Load and return the contents of a JSON file."""
    with open(filepath, "r") as f:
        return json.load(f)


# ─────────────────────────────────────────────────────────────────────────────
# Core computation: station × product load matrix  t[k, p]
# ─────────────────────────────────────────────────────────────────────────────

def build_station_product_loads(instance_data, part1_assignment, products):
    """
    Compute  t[k, p]  =  total processing time at station k for product type p.

    For each station k and each product p:
        t[k, p] = sum over tasks i assigned to station k of:
                     baseline_duration[i]  *  multiplier_{equipment_type[i], p}

    We use "duration_sec_original" (the single-product baseline stored by
    generate_products.py) rather than the overwritten weighted "duration_sec",
    because t[k,p] must reflect the *actual* load for product p specifically,
    not the demand-average.

    Parameters
    ----------
    instance_data : dict
        Loaded instance_*.json.  Tasks must have "duration_sec_original" and
        "equipment_type" fields (added by generate_products.py).
    part1_assignment : dict  {str(station_id): [task_id, ...]}
        From Part I results JSON ("assignment" key).
    products : list of dict
        Product catalog from products.json (mult_A, mult_B, mult_C per product).

    Returns
    -------
    t : dict  {(int station_id, str product_code): float seconds}
    product_codes : list of str  (ordering matches products list)
    """
    # Build a fast lookup: task_id -> {baseline, equipment_type}
    task_info = {}
    for task in instance_data["tasks"]:
        tid = task["task_id"]
        # Use the original baseline.  Fall back to duration_sec for backward
        # compatibility if generate_products has not yet been run.
        baseline = task.get("duration_sec_original", task["duration_sec"])
        task_info[tid] = {
            "baseline":       baseline,
            "equipment_type": task["equipment_type"],
        }

    # Build a fast lookup: product_code -> {A: mult, B: mult, C: mult}
    mult_by_product = {}
    for p in products:
        mult_by_product[p["code"]] = {
            "A": p["mult_A"],
            "B": p["mult_B"],
            "C": p["mult_C"],
        }

    product_codes = [p["code"] for p in products]

    # Compute t[k, p] for every (station, product) pair
    t = {}
    for station_key, task_ids in part1_assignment.items():
        k = int(station_key)
        for p_code in product_codes:
            load = 0.0
            for tid in task_ids:
                info     = task_info[tid]
                baseline = info["baseline"]
                eq_type  = info["equipment_type"]
                mult     = mult_by_product[p_code][eq_type]
                load    += baseline * mult
            t[(k, p_code)] = round(load, 2)

    return t, product_codes


# ─────────────────────────────────────────────────────────────────────────────
# Buffer-pressure simulation  (sequence-DEPENDENT metric)
# ─────────────────────────────────────────────────────────────────────────────

def compute_buffer_requirements(sequence, stations, t, CT):
    """
    Simulate inter-station buffer dynamics for a given production sequence.

    Model (discrete WIP buffer, Hopp & Spearman 2008 §8):
        B[k, n] = max(0,  B[k, n-1]  +  overload[k,n]  -  idle[k,n])
    where
        overload[k,n] = max(0,  t[k, p_n]  - CT)   (station k is busy beyond CT)
        idle[k,n]     = max(0,  CT  -  t[k, p_n])   (station k finishes early)

    Interpretation:
        When a board overloads station k it cannot leave within CT, so it
        accumulates in the output buffer of station k.  When station k is idle
        the buffer drains.  The peak buffer level (in seconds) divided by CT
        gives the number of buffer slots needed to prevent line stoppage.

    Parameters
    ----------
    sequence : list of str
        Ordered product codes (length N).
    stations : list of int
        Station IDs.
    t : dict  {(int station_id, str product_code): float seconds}
    CT : float
        Cycle time in seconds.

    Returns
    -------
    dict with keys:
        "max_buffer_sec"    : {str(station_id): float}  peak buffer in seconds
        "max_buffer_slots"  : {str(station_id): float}  = max_buffer_sec / CT
        "total_slots"       : float  sum of per-station peak slots
        "peak_station"      : str    station with largest peak buffer
        "peak_slots"        : float  largest single-station peak in slots
    """
    buffer      = {k: 0.0 for k in stations}
    max_buffer  = {k: 0.0 for k in stations}

    for p in sequence:
        for k in stations:
            load     = t[(k, p)]
            overload = max(0.0, load - CT)
            idle     = max(0.0, CT  - load)
            buffer[k] = max(0.0, buffer[k] + overload - idle)
            if buffer[k] > max_buffer[k]:
                max_buffer[k] = buffer[k]

    max_buffer_sec   = {str(k): round(max_buffer[k], 2) for k in stations}
    max_buffer_slots = {str(k): round(max_buffer[k] / CT, 3) for k in stations}
    total_slots      = round(sum(max_buffer[k] / CT for k in stations), 3)

    peak_station = max(stations, key=lambda k: max_buffer[k])
    peak_slots   = round(max_buffer[peak_station] / CT, 3)

    return {
        "max_buffer_sec":   max_buffer_sec,
        "max_buffer_slots": max_buffer_slots,
        "total_slots":      total_slots,
        "peak_station":     str(peak_station),
        "peak_slots":       peak_slots,
    }


# ─────────────────────────────────────────────────────────────────────────────
# MMSP MILP solver
# ─────────────────────────────────────────────────────────────────────────────

def solve_mmsp(scenario_name, order_size,
               part1_instance="medium", part1_method="solver",
               time_limit_seconds=120):
    """
    Solve one MMSP instance with PuLP / CBC.

    Parameters
    ----------
    scenario_name : str
        "balanced", "imbalanced", or "stressed".
    order_size : int
        Total orders in the sequence (10, 30, 100, or 200).
    part1_instance : str
        Which Part I instance to use for station assignments (default: "medium").
    part1_method : str
        "solver" or "heuristic"  —  which Part I solution to read assignments from.
    time_limit_seconds : int
        CBC solver time limit in seconds.

    Returns
    -------
    dict : result summary (also saved to results_sequencing/).
    """
    print(f"\n{'='*60}")
    print(f"  MMSP MILP — {scenario_name.upper()} / {order_size} orders")
    print(f"{'='*60}")

    # ── Locate file paths relative to this script ─────────────────────────────
    script_dir      = os.path.dirname(os.path.abspath(__file__))
    base_dir        = os.path.join(script_dir, "..")
    data_dir        = os.path.join(base_dir, "data")
    part1_results_dir = os.path.join(base_dir, "results")
    orders_dir      = os.path.join(data_dir, "orders")

    # ── Load all required data ────────────────────────────────────────────────

    # Instance data: task info (duration_sec_original, equipment_type, …)
    instance_data = load_json(
        os.path.join(data_dir, f"instance_{part1_instance}.json")
    )

    # Part I assignment: which tasks sit in which station
    prefix       = "solver" if part1_method == "solver" else "heuristic"
    part1_result = load_json(
        os.path.join(part1_results_dir, f"{prefix}_{part1_instance}.json")
    )
    assignment = part1_result["assignment"]   # {str(station): [task_ids]}

    # Product catalog: multipliers per (product, equipment type)
    products_data = load_json(os.path.join(data_dir, "products.json"))
    products      = products_data["products"]

    # Weekly order book: how many of each product to produce
    order_book = load_json(
        os.path.join(orders_dir, f"orders_{scenario_name}_{order_size}.json")
    )
    demand = order_book["demand"]   # {product_code: int}

    CT = instance_data["cycle_time"]   # 180 seconds

    # ── Build the t[k, p] matrix ──────────────────────────────────────────────
    t, product_codes = build_station_product_loads(
        instance_data, assignment, products
    )

    stations  = sorted(int(k) for k in assignment.keys())
    N         = order_size                       # total sequence positions
    positions = list(range(1, N + 1))            # 1 … N

    print(f"  Stations        : {len(stations)}")
    print(f"  Products        : {len(product_codes)}")
    print(f"  Sequence length : {N}")
    print(f"  Cycle time      : {CT}s")
    print(f"  Time limit      : {time_limit_seconds}s")

    # Print the t[k,p] matrix for the first 3 stations (for transparency)
    print(f"\n  Station-product loads t[k,p] [seconds] — first 3 stations:")
    header = "  " + f"{'Stn':>5}  " + "  ".join(f"{p:>8}" for p in product_codes)
    print(header)
    for k in stations[:3]:
        row = "  ".join(f"{t[(k, p)]:>8.1f}" for p in product_codes)
        print(f"  {k:>5}  {row}")
    if len(stations) > 3:
        print(f"  ...  ({len(stations) - 3} more stations not shown)")

    # ── Build PuLP model ──────────────────────────────────────────────────────
    #
    # WHY NOT minimize total overload?
    #   sum_k sum_n overload[k,n] = sum_p demand[p] * sum_k max(0, t[k,p]-CT)
    #   No sequence index => sequence-INVARIANT. Any permutation gives same value.
    #
    # CORRECT objective: minimize PEAK BUFFER PRESSURE
    #   min  B_max  +  EPSILON * sum_{k,n} B[k,n]
    #   The epsilon term breaks ties (prefer lower total accumulation at same peak).
    # ──────────────────────────────────────────────────────────────────────────
    EPSILON = 0.0001

    model = pulp.LpProblem("MMSP_MinPeakBuffer", pulp.LpMinimize)

    # x[n, p] = 1 if position n produces product p
    x = {
        (n, p): pulp.LpVariable(f"x_{n}_{p}", cat="Binary")
        for n in positions
        for p in product_codes
    }

    # B[k, n] = inter-station buffer pressure after station k at position n (seconds)
    B = {
        (k, n): pulp.LpVariable(f"B_{k}_{n}", lowBound=0, cat="Continuous")
        for k in stations
        for n in positions
    }

    # B_max = peak buffer pressure across all (station, position) pairs
    B_max = pulp.LpVariable("B_max", lowBound=0, cat="Continuous")

    # Objective: minimize peak buffer + epsilon * total buffer (tie-break)
    model += (
        B_max + EPSILON * pulp.lpSum(B[(k, n)] for k in stations for n in positions),
        "Minimize_Peak_Buffer_With_Tiebreak"
    )

    # Constraint 1: exactly one product per sequence position
    for n in positions:
        model += (
            pulp.lpSum(x[(n, p)] for p in product_codes) == 1,
            f"OneProduct_pos{n}"
        )

    # Constraint 2: each product's integer demand must be met exactly
    for p in product_codes:
        model += (
            pulp.lpSum(x[(n, p)] for n in positions) == demand[p],
            f"Demand_{p}"
        )

    # Constraints 3 & 4: buffer balance (linearises max(0, prev_buffer + load - CT))
    #   n=1:  B[k,1] >= load[k,1] - CT            (no prior buffer)
    #   n>1:  B[k,n] >= B[k,n-1] + load[k,n] - CT
    # Constraint 5: B_max tracks the worst-case buffer across all (k, n)
    for k in stations:
        for n in positions:
            station_load = pulp.lpSum(t[(k, p)] * x[(n, p)] for p in product_codes)
            if n == 1:
                model += (
                    B[(k, n)] >= station_load - CT,
                    f"BufferBalance_k{k}_n{n}"
                )
            else:
                model += (
                    B[(k, n)] >= B[(k, n - 1)] + station_load - CT,
                    f"BufferBalance_k{k}_n{n}"
                )
            model += (
                B_max >= B[(k, n)],
                f"PeakBuffer_k{k}_n{n}"
            )
    num_vars        = len(model.variables())
    num_constraints = len(model.constraints)
    print(f"\n  Variables       : {num_vars}")
    print(f"  Constraints     : {num_constraints}")

    # ── WARM-START: seed CBC with the goal-chasing sequence ───────────────────
    #
    # Without a warm start, CBC may time out on large instances (e.g.
    # balanced/200) while the best incumbent is WORSE than the heuristic.
    # Feeding the GC sequence gives CBC a known feasible incumbent early.
    # Academic reporting note: the raw CBC incumbent can still be worse than
    # Goal Chasing after a time limit, so the selected-output fallback below
    # protects the reported solution while preserving raw MILP values.
    # ──────────────────────────────────────────────────────────────────────────
    gc_sequence = None
    try:
        # Lazy import to avoid circular import at module load
        _heur_dir = os.path.join(base_dir, "heuristic")
        if _heur_dir not in os.sys.path:
            os.sys.path.insert(0, _heur_dir)
        from goal_chasing import run_goal_chasing as _run_gc

        # Redirect heuristic prints to keep output clean
        import io, contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            gc_result = _run_gc(scenario_name, order_size,
                                 part1_instance, part1_method)
        gc_sequence = gc_result.get("sequence")
    except Exception as e:
        print(f"  [warm-start] Goal-chasing seed unavailable: {e}")

    if gc_sequence and len(gc_sequence) == N:
        # Set initial values for x[n,p] based on GC sequence
        for n_idx, p_code in enumerate(gc_sequence, start=1):
            for p in product_codes:
                x[(n_idx, p)].setInitialValue(1 if p == p_code else 0)
        # Set initial values for B[k,n] and B_max via post-hoc simulation
        buf = {k: 0.0 for k in stations}
        b_max_init = 0.0
        for n_idx, p_code in enumerate(gc_sequence, start=1):
            for k in stations:
                load = t[(k, p_code)]
                overload = max(0.0, load - CT)
                idle     = max(0.0, CT  - load)
                buf[k]   = max(0.0, buf[k] + overload - idle)
                B[(k, n_idx)].setInitialValue(buf[k])
                if buf[k] > b_max_init:
                    b_max_init = buf[k]
        B_max.setInitialValue(b_max_init)
        print(f"  Warm-start      : Goal-chasing seed loaded "
              f"(B_max init = {b_max_init:.2f}s)")

    # ── Solve ─────────────────────────────────────────────────────────────────
    solver = pulp.PULP_CBC_CMD(
        timeLimit=time_limit_seconds,
        msg=1,
        gapRel=0.0,
        warmStart=bool(gc_sequence),
    )

    print(f"\n  Solving...")
    start_time = time.time()
    model.solve(solver)
    runtime    = time.time() - start_time

    status    = pulp.LpStatus[model.status]
    obj_value = pulp.value(model.objective)

    # Override status label when time limit was hit
    if runtime >= time_limit_seconds * 0.95:
        status = "Time Limit"

    # ── Safe MIP-gap / best-bound reporting ───────────────────────────────────
    #
    # Academic rule for this project:
    #   • If CBC proves Optimal: gap = 0.0 and best_bound = objective value.
    #   • If CBC stops at Time Limit: do NOT report 0.0% gap unless a reliable
    #     lower bound is available.  In this PuLP/CBC setup, the reliable LP
    #     relaxation bound is not exposed consistently after a time limit, so
    #     gap and best_bound are reported as None/null with an explanatory note.
    #
    # This fixes the previous reporting problem where Time Limit JSON files
    # showed mip_gap_percent = 0.0 even though optimality was not proven.
    # ──────────────────────────────────────────────────────────────────────────
    mip_gap_percent = None
    mip_gap_note    = None
    best_bound      = None
    best_bound_note = None

    if status == "Optimal":
        mip_gap_percent = 0.0
        best_bound = obj_value
        best_bound_note = "Optimal solution; best bound equals objective value."

    elif status == "Time Limit":
        mip_gap_percent = None
        best_bound = None
        mip_gap_note = (
            "Optimality gap unavailable; CBC stopped at time limit and "
            "PuLP/CBC did not expose a reliable LP relaxation bound."
        )
        best_bound_note = (
            "Best bound not reported because PuLP/CBC may return the incumbent "
            "instead of the true lower bound after a time limit."
        )

    else:
        mip_gap_percent = None
        best_bound = None
        mip_gap_note = f"Gap not reported for solver status: {status}."
        best_bound_note = f"Best bound not reported for solver status: {status}."

    # ── Extract CBC incumbent sequence ───────────────────────────────────────
    sequence = []
    if obj_value is not None:
        for n in positions:
            chosen = None
            for p in product_codes:
                val = pulp.value(x[(n, p)])
                if val is not None and val > 0.5:
                    chosen = p
                    break
            sequence.append(chosen)

    # ── Extract MILP-raw values (the actual incumbent CBC returned) ───────────
    #
    # We keep these as a separate, immutable record of what CBC actually found.
    # The "selected_*" fields below may differ if the GC-fallback is triggered.
    # ──────────────────────────────────────────────────────────────────────────
    b_max_val          = pulp.value(B_max) if obj_value is not None else None
    milp_raw_peak_sec   = round(b_max_val, 2)      if b_max_val is not None else None
    milp_raw_peak_slots = round(b_max_val / CT, 3) if b_max_val is not None else None

    milp_raw_buffer_per_station = {}
    milp_raw_peak_station       = None
    milp_raw_total_slots        = None
    if obj_value is not None:
        for k in stations:
            max_b_k = max((pulp.value(B[(k, n)]) or 0.0) for n in positions)
            milp_raw_buffer_per_station[str(k)] = round(max_b_k, 2)
        if milp_raw_buffer_per_station:
            milp_raw_peak_station = max(
                milp_raw_buffer_per_station,
                key=lambda k: milp_raw_buffer_per_station[k]
            )
            milp_raw_total_slots = round(
                sum(v / CT for v in milp_raw_buffer_per_station.values()), 3
            )

    milp_raw_sequence = list(sequence)   # snapshot before any fallback

    # ── Post-hoc simulation: verify MILP's claimed peak matches reality ───────
    naive_sequence     = order_book.get("naive_order_list", [])
    buffer_stats       = None   # always reflects the SELECTED sequence below
    naive_buffer_stats = None
    if sequence and None not in sequence:
        buffer_stats = compute_buffer_requirements(sequence, stations, t, CT)
    if naive_sequence:
        naive_buffer_stats = compute_buffer_requirements(naive_sequence, stations, t, CT)

    # ── GC reference (the warm-start solution, evaluated independently) ───────
    gc_peak_sec   = None
    gc_peak_slots = None
    if gc_sequence:
        gc_stats_ref   = compute_buffer_requirements(gc_sequence, stations, t, CT)
        gc_peak_sec    = round(gc_stats_ref["max_buffer_sec"][gc_stats_ref["peak_station"]], 2)
        gc_peak_slots  = round(gc_stats_ref["peak_slots"], 3)

    # ── Defensive selection: if MILP timed out with a sequence WORSE than the
    #    Goal-Chasing warm-start, present GC as the SELECTED solution instead.
    #    The MILP raw values above are preserved unchanged for auditability.
    # ──────────────────────────────────────────────────────────────────────────
    fallback_used   = False
    selected_method = "MILP"   # default
    if (gc_sequence and buffer_stats and status == "Time Limit"
            and gc_peak_slots is not None
            and gc_peak_slots < buffer_stats["peak_slots"]):
        print(f"  [fallback] MILP incumbent ({buffer_stats['peak_slots']:.3f} slots) "
              f"is worse than warm-start GC ({gc_peak_slots:.3f}); "
              f"reverting to GC sequence for SELECTED output.")
        sequence        = list(gc_sequence)
        buffer_stats    = gc_stats_ref
        fallback_used   = True
        selected_method = "GoalChasing_fallback"
        fallback_note = "GC-fallback applied to selected output."
        mip_gap_note = f"{mip_gap_note} {fallback_note}" if mip_gap_note else fallback_note

    # ── Build the SELECTED fields (what the project actually reports) ────────
    if selected_method == "MILP":
        selected_peak_sec       = milp_raw_peak_sec
        selected_peak_slots     = milp_raw_peak_slots
        selected_peak_station   = milp_raw_peak_station
        selected_total_slots    = milp_raw_total_slots
        selected_buffer_per_stn = milp_raw_buffer_per_station
    else:  # GoalChasing_fallback
        selected_peak_sec       = round(buffer_stats["max_buffer_sec"][buffer_stats["peak_station"]], 2)
        selected_peak_slots     = round(buffer_stats["peak_slots"], 3)
        selected_peak_station   = buffer_stats["peak_station"]
        selected_total_slots    = round(
            sum(v / CT for v in buffer_stats["max_buffer_sec"].values()), 3
        )
        selected_buffer_per_stn = {
            k: round(v, 2) for k, v in buffer_stats["max_buffer_sec"].items()
        }

    # Backward-compatibility aliases (older code/charts use these names)
    peak_buffer_sec         = selected_peak_sec
    peak_buffer_slots       = selected_peak_slots
    peak_station_milp       = selected_peak_station
    total_buffer_slots_milp = selected_total_slots
    buffer_per_station_milp = selected_buffer_per_stn

    # Final status reflects the selection
    if fallback_used:
        final_status = "Time Limit (GC-fallback)"
    else:
        final_status = status

    # Console display must also avoid fake 0.00% gaps on time-limit runs.
    if mip_gap_percent is None:
        gap_display = "n/a"
        if mip_gap_note:
            gap_display += f" — {mip_gap_note}"
    else:
        gap_display = f"{mip_gap_percent:.2f}%"
        if mip_gap_note:
            gap_display += f" — {mip_gap_note}"

    print(f"\n  -- RESULTS --")
    print(f"  CBC status      : {status}")
    print(f"  Final status    : {final_status}")
    print(f"  Selected method : {selected_method}")
    print(f"  MILP raw peak   : {milp_raw_peak_slots} slots  ({milp_raw_peak_sec}s)")
    if gc_peak_slots is not None:
        print(f"  GC warm-start   : {gc_peak_slots} slots  ({gc_peak_sec}s)")
    print(f"  Selected peak   : {selected_peak_slots} slots  ({selected_peak_sec}s)"
          + ("  [FALLBACK]" if fallback_used else ""))
    print(f"  Obj (B_max+eps) : {round(obj_value, 4) if obj_value is not None else None}")
    print(f"  Runtime         : {runtime:.2f}s")
    print(f"  MIP Gap         : {gap_display}")
    if selected_peak_station:
        print(f"  Peak station    : Station {selected_peak_station} "
              f"({selected_buffer_per_stn[selected_peak_station]:.1f}s)")
    if buffer_stats:
        print(f"  Sim verify      : {buffer_stats['peak_slots']:.3f} slots "
              f"(should match selected {selected_peak_slots})")
    if naive_buffer_stats:
        print(f"  Naive peak buf  : {naive_buffer_stats['peak_slots']:.3f} slots "
              f"(batched baseline)")
        if selected_peak_slots is not None and naive_buffer_stats['peak_slots'] > 0:
            saving = (1 - selected_peak_slots / naive_buffer_stats['peak_slots']) * 100
            print(f"  Selected vs Naive: {saving:.1f}% buffer reduction")
    if sequence:
        print(f"  First 10 pos    : {sequence[:10]}")

    # ── Save results ──────────────────────────────────────────────────────────
    seq_results_dir = os.path.join(base_dir, "results_sequencing")
    os.makedirs(seq_results_dir, exist_ok=True)

    results = {
        # ── Identity ─────────────────────────────────────────────────────────
        "method":               "MMSP_BufferMILP",  # the model formulation used
        "scenario":             scenario_name,
        "order_size":           order_size,
        "part1_instance":       part1_instance,
        "part1_method":         part1_method,
        "cycle_time":           CT,

        # ── CBC raw status & MILP incumbent ─────────────────────────────────
        # These describe what CBC ACTUALLY found, before any fallback.
        "status":                  status,            # CBC's own label
        "obj_value":               round(obj_value, 4) if obj_value is not None else None,
        "milp_raw_peak_sec":       milp_raw_peak_sec,
        "milp_raw_peak_slots":     milp_raw_peak_slots,
        "milp_raw_peak_station":   milp_raw_peak_station,
        "milp_raw_total_slots":    milp_raw_total_slots,
        "milp_raw_buffer_per_station": milp_raw_buffer_per_station,
        "milp_raw_sequence":       milp_raw_sequence,

        # ── Goal-Chasing reference (the warm-start solution) ────────────────
        "gc_warmstart_peak_sec":   gc_peak_sec,
        "gc_warmstart_peak_slots": gc_peak_slots,

        # ── Selected solution (what this project reports as the answer) ─────
        # This may equal the MILP incumbent OR the GC fallback — see selected_method.
        "selected_method":         selected_method,            # "MILP" or "GoalChasing_fallback"
        "final_status":            final_status,               # "Optimal", "Time Limit", or "Time Limit (GC-fallback)"
        "selected_peak_sec":       selected_peak_sec,
        "selected_peak_slots":     selected_peak_slots,
        "selected_peak_station":   selected_peak_station,
        "selected_total_slots":    selected_total_slots,
        "selected_buffer_per_station": selected_buffer_per_stn,

        # ── Backward-compatibility aliases (older charts use these names) ───
        # These mirror the SELECTED fields above.
        "peak_buffer_sec":      peak_buffer_sec,
        "peak_buffer_slots":    peak_buffer_slots,
        "total_buffer_slots":   total_buffer_slots_milp,
        "peak_station":         peak_station_milp,
        "buffer_per_station":   buffer_per_station_milp,

        # ── Solve metadata ──────────────────────────────────────────────────
        "runtime_seconds":      round(runtime, 4),
        "mip_gap_percent": (
            round(mip_gap_percent, 4) if mip_gap_percent is not None else None
        ),
        "mip_gap_note":         mip_gap_note,
        "best_bound": (
            round(best_bound, 4) if best_bound is not None else None
        ),
        "best_bound_note":      best_bound_note,
        "warm_start_used":      bool(gc_sequence),
        "gc_fallback_used":     fallback_used,
        "num_variables":        num_vars,
        "num_constraints":      num_constraints,

        # ── Sequence & verification ─────────────────────────────────────────
        "sequence":             sequence,            # backward-compatible SELECTED sequence
        "selected_sequence":    sequence,            # explicit selected sequence for auditability
        "gc_warmstart_sequence": gc_sequence,
        "buffer_stats":         buffer_stats,        # post-hoc sim of selected
        "naive_buffer_stats":   naive_buffer_stats,
    }

    out_path = os.path.join(
        seq_results_dir,
        f"mmsp_solver_{scenario_name}_{order_size}.json"
    )
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"  Saved           ->  {out_path}")

    return results


# ─────────────────────────────────────────────────────────────────────────────
# Standalone: quick smoke test on the smallest case
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    result = solve_mmsp(
        scenario_name="balanced",
        order_size=10,
        part1_instance="medium",
        part1_method="solver",
        time_limit_seconds=60,
    )
    print(f"\nSmoke test complete.")
    print(f"  Status         : {result['status']}")
    print(f"  Peak buffer    : {result['peak_buffer_sec']}s  ({result['peak_buffer_slots']} slots)")
    print(f"  Runtime        : {result['runtime_seconds']:.2f}s")
