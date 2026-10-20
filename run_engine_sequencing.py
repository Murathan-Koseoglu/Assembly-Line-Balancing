"""
╔══════════════════════════════════════════════════════════════════════════════╗
║         ASSEMBLY LINE BALANCING — PART II: SEQUENCING ENGINE                 ║
║                                                                              ║
║  This is the CONTROL PANEL for Mixed-Model Sequencing (Part II).             ║
║  Change the parameters in the USER INPUTS section, then press ▶ in VS Code. ║
║                                                                              ║
║  The engine will:                                                            ║
║    1. Generate the 12 weekly order books (3 scenarios × 4 sizes)             ║
║    2. Run the goal-chasing heuristic on every combination                    ║
║    3. Run the MMSP MILP solver on every combination                          ║
║    4. Print a side-by-side comparison table                                  ║
║                                                                              ║
║  PREREQUISITE: run_engine.py must have been run at least once so that        ║
║  the Part I station assignments (results/solver_medium.json, etc.) exist.   ║
╚══════════════════════════════════════════════════════════════════════════════╝
"""

import os
import sys
import json

# Force UTF-8 output on Windows
sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")


# ═══════════════════════════════════════════════════════════════════════════════
# USER INPUTS — CHANGE THESE TO TEST DIFFERENT SCENARIOS
# ═══════════════════════════════════════════════════════════════════════════════

# Which Part I instance to use? (must match a run_engine.py output)
PART1_INSTANCE = "medium"

# Use the MILP solver's station assignment or the RPW heuristic's?
# "solver" gives the proven-optimal assignment for Part II (medium: 14 stations, proven optimal).
PART1_METHOD = "solver"

# CBC time limit per MMSP instance (seconds)
SOLVER_TIME_LIMIT = 120

# Which demand scenarios to include?  Remove entries to skip.
SCENARIOS = ["balanced", "imbalanced", "stressed"]

# Which order-book sizes to include?  Remove entries to speed up a quick test.
ORDER_SIZES = [10, 30, 100, 200]

# Toggle individual engines on/off
RUN_HEURISTIC = True    # goal-chasing is always fast (milliseconds)
RUN_MILP      = True    # MILP may be slow for large sizes


# ═══════════════════════════════════════════════════════════════════════════════
# SAFE REPORTING HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def format_gap_for_console(gap, status=None, note=None):
    """
    Format MIP-gap values safely for console tables.

    Important academic rule:
    - A numerical 0.00% gap is printed only when a real numeric gap exists.
    - If mmsp_solver.py reports None/null for time-limit cases, print "n/a"
      instead of crashing or pretending that the gap is 0.00%.

    This helper does not change solver logic. It only changes reporting.
    """
    status_str = str(status or "").lower()
    note_str = str(note or "").lower()

    if gap is None:
        if "time" in status_str or "unknown" in note_str or "unavailable" in note_str:
            return "n/a"
        return "n/a"

    try:
        return f"{float(gap):.2f}%"
    except Exception:
        return "n/a"


def safe_float(value, default=0.0):
    """Return value as float for printing; use default if conversion is impossible."""
    try:
        return float(value)
    except Exception:
        return default


# ═══════════════════════════════════════════════════════════════════════════════
# ENGINE LOGIC — DO NOT MODIFY BELOW THIS LINE
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    """Run the full Part II sequencing pipeline."""

    # ── Set up module search paths ────────────────────────────────────────────
    script_dir    = os.path.dirname(os.path.abspath(__file__))
    data_dir      = os.path.join(script_dir, "data")
    solver_dir    = os.path.join(script_dir, "solver")
    heuristic_dir = os.path.join(script_dir, "heuristic")

    for path in [data_dir, solver_dir, heuristic_dir]:
        sys.path.insert(0, path)

    # ── Banner ────────────────────────────────────────────────────────────────
    print("=" * 70)
    print("  ASSEMBLY LINE BALANCING — PART II: SEQUENCING ENGINE")
    print("=" * 70)
    print(f"  Part I instance   : {PART1_INSTANCE}")
    print(f"  Part I method     : {PART1_METHOD}")
    print(f"  Scenarios         : {SCENARIOS}")
    print(f"  Order sizes       : {ORDER_SIZES}")
    print(f"  MILP time limit   : {SOLVER_TIME_LIMIT}s per instance")
    print(f"  Run heuristic     : {RUN_HEURISTIC}")
    print(f"  Run MILP          : {RUN_MILP}")
    print("=" * 70)

    # ── Quick prerequisite check ──────────────────────────────────────────────
    # Make sure the Part I results exist before trying to run Part II.
    prefix         = "solver" if PART1_METHOD == "solver" else "heuristic"
    part1_results  = os.path.join(
        script_dir, "results", f"{prefix}_{PART1_INSTANCE}.json"
    )
    if not os.path.exists(part1_results):
        print(f"\n  ERROR: Part I results not found at:\n  {part1_results}")
        print("  Please run run_engine.py first to generate Part I results.")
        sys.exit(1)

    # Also check that the instance JSON has "duration_sec_original" — i.e.,
    # generate_products.py has been run.
    instance_path = os.path.join(data_dir, f"instance_{PART1_INSTANCE}.json")
    if os.path.exists(instance_path):
        with open(instance_path) as f:
            inst = json.load(f)
        if "duration_sec_original" not in inst["tasks"][0]:
            print("\n  WARNING: Instance JSON does not have 'duration_sec_original'.")
            print("  Running generate_products.py now to patch instances...")
            from generate_products import generate_products
            generate_products()

    # ── STEP 1: Generate order books ─────────────────────────────────────────
    print("\n" + "=" * 70)
    print("  STEP 1: GENERATING ORDER BOOKS")
    print("=" * 70)

    from generate_order_books import generate_all_order_books
    generate_all_order_books()

    # ── STEP 2: Goal-chasing heuristic ───────────────────────────────────────
    heuristic_results = {}

    if RUN_HEURISTIC:
        print("\n" + "=" * 70)
        print("  STEP 2: GOAL-CHASING HEURISTIC  (Miltenburg 1989)")
        print("=" * 70)

        from goal_chasing import run_goal_chasing

        for scenario in SCENARIOS:
            for size in ORDER_SIZES:
                key    = (scenario, size)
                result = run_goal_chasing(
                    scenario_name  = scenario,
                    order_size     = size,
                    part1_instance = PART1_INSTANCE,
                    part1_method   = PART1_METHOD,
                )
                heuristic_results[key] = result

        print("\n  All heuristic runs complete.\n")

    # ── STEP 3: MMSP MILP solver ──────────────────────────────────────────────
    solver_results = {}

    if RUN_MILP:
        print("\n" + "=" * 70)
        print("  STEP 3: MMSP MILP SOLVER  (Yano & Rachamadugu 1991)")
        print("=" * 70)

        from mmsp_solver import solve_mmsp

        for scenario in SCENARIOS:
            for size in ORDER_SIZES:
                key    = (scenario, size)
                result = solve_mmsp(
                    scenario_name      = scenario,
                    order_size         = size,
                    part1_instance     = PART1_INSTANCE,
                    part1_method       = PART1_METHOD,
                    time_limit_seconds = SOLVER_TIME_LIMIT,
                )
                solver_results[key] = result

        print("\n  All MILP runs complete.\n")

    # ── STEP 4: Three-way buffer comparison ──────────────────────────────────
    print("\n" + "=" * 70)
    print("  STEP 4A: THREE-WAY BUFFER COMPARISON  (peak slots = peak_buffer_sec / CT)")
    print("  Naive batch  vs  Goal Chasing  vs  Selected solution  (sequence-DEPENDENT)")
    print()
    print("  IMPORTANT: when MILP times out with a sequence worse than the GC")
    print("  warm-start, the SELECTED peak is the GC fallback (marked '*'),")
    print("  and the MILP-raw peak is shown in parentheses for full transparency.")
    print("=" * 70)
    print()
    hdr = (f"  {'Scenario':<14} {'Size':>5}  "
           f"{'Naive':>7}  {'GC':>7}  {'MILP-raw':>9}  {'Selected':>10}  "
           f"{'Sel-Save%':>10}  {'Method':>14}  {'Runtime':>9}  Status")
    print(hdr)
    print(f"  {'-'*120}")

    for scenario in SCENARIOS:
        for size in ORDER_SIZES:
            key = (scenario, size)

            # ── Goal-chasing fields ───────────────────────────────────────────
            if key in heuristic_results:
                h        = heuristic_results[key]
                gc_bs    = h.get("buffer_stats") or {}
                gc_nb    = h.get("naive_buffer_stats") or {}
                gc_peak  = gc_bs.get("peak_slots")
                naive_pk = gc_nb.get("peak_slots")
                gc_pk_s  = f"{gc_peak:.3f}" if gc_peak is not None else "N/A"
                nv_pk_s  = f"{naive_pk:.3f}" if naive_pk is not None else "N/A"
            else:
                gc_peak = naive_pk = None
                gc_pk_s = nv_pk_s = "N/A"

            # ── MILP fields (raw + selected) ──────────────────────────────────
            if key in solver_results:
                s            = solver_results[key]
                ml_raw       = s.get("milp_raw_peak_slots",
                                      s.get("peak_buffer_slots"))
                sel_peak     = s.get("selected_peak_slots",
                                      s.get("peak_buffer_slots"))
                sel_method   = s.get("selected_method", "MILP")
                fb           = s.get("gc_fallback_used", False)
                ml_rt        = s.get("runtime_seconds", 0.0)
                fin_status   = s.get("final_status", s.get("status", "?"))
                ml_raw_s     = f"{ml_raw:.3f}" if ml_raw is not None else "N/A"
                sel_s        = (f"{sel_peak:.3f}*" if fb else f"{sel_peak:.3f}") \
                                if sel_peak is not None else "N/A"
                ml_rt_s      = f"{ml_rt:.1f}s"
                if sel_peak is not None and naive_pk and naive_pk > 0:
                    sel_save = (1 - sel_peak / naive_pk) * 100
                    sel_sv_s = f"{sel_save:+.1f}%"
                else:
                    sel_sv_s = "N/A"
            else:
                ml_raw_s = sel_s = sel_sv_s = ml_rt_s = "N/A"
                sel_method = "Not run"
                fin_status = "Not run"

            print(f"  {scenario:<14} {size:>5}  "
                  f"{nv_pk_s:>7}  {gc_pk_s:>7}  {ml_raw_s:>9}  {sel_s:>10}  "
                  f"{sel_sv_s:>10}  {sel_method:>14}  {ml_rt_s:>9}  {fin_status}")

    print(f"\n  {'-'*120}")
    print(f"  Naive    = naive batch baseline    GC = Goal Chasing  (Miltenburg 1989)")
    print(f"  MILP-raw = CBC's actual incumbent  Selected = best of (MILP, GC warm-start)")
    print(f"  '*'      = GC-fallback applied (CBC timed out worse than warm-start)")
    print(f"  Sel-Save% = (1 - Selected / Naive) * 100  (reduction vs naive batching)")
    print(f"  When MILP is Optimal: the MILP value is proven for the implemented objective.")
    print(f"  When MILP hits Time Limit: Selected may use the GC fallback if raw MILP is worse.")
    print(f"  Time-limit MIP gap may be printed as n/a when CBC/PuLP bound is unavailable.")
    print(f"  Part I base: {PART1_INSTANCE} instance | {PART1_METHOD} assignment | CT=180s")
    print()

    # ── Step 4B: MILP solver performance ─────────────────────────────────────
    print("=" * 70)
    print("  STEP 4B: MILP SOLVER PERFORMANCE SUMMARY")
    print("=" * 70)
    print()
    print(f"  {'Scenario':<14} {'Size':>5}  "
          f"{'Variables':>10}  {'Constraints':>13}  "
          f"{'Runtime':>9}  {'MIP Gap':>9}  {'Status':<16}  Peak-Stn")
    print(f"  {'-'*95}")

    for scenario in SCENARIOS:
        for size in ORDER_SIZES:
            key = (scenario, size)
            if key in solver_results:
                s  = solver_results[key]
                nv = s.get("num_variables",    "?")
                nc = s.get("num_constraints",  "?")
                rt = safe_float(s.get("runtime_seconds", 0.0))
                st = s.get("status", "?")
                gp = format_gap_for_console(
                    s.get("mip_gap_percent"),
                    st,
                    s.get("mip_gap_note")
                )
                ps = s.get("peak_station", s.get("selected_peak_station", "?"))
                print(f"  {scenario:<14} {size:>5}  "
                      f"{str(nv):>10}  {str(nc):>13}  "
                      f"{rt:>8.2f}s  {gp:>9}  {st:<16}  Stn {ps}")
            else:
                print(f"  {scenario:<14} {size:>5}  {'N/A':>10}  {'N/A':>13}  "
                      f"{'N/A':>9}  {'N/A':>9}  {'Not run':<16}")

    print(f"\n  {'-'*95}")
    print(f"  Variables = |x| + |B| + 1 (B_max)  |  Constraints = balance + peak + assignment")
    print(f"  Stress test: larger order books, especially 100/200 orders, are expected to hit the 120s time limit.")
    print()
    print("=" * 70)
    print("  SEQUENCING ENGINE RUN COMPLETE")
    print("=" * 70)

    # ── STEP 5: Academic insight ──────────────────────────────────────────────
    print()
    print("  KEY FINDINGS (for Section 8C interpretation):")
    print()
    print("  FINDING 1 — Total overload is SEQUENCE-INVARIANT (mathematical proof):")
    print("    total_overload = sum_p demand[p] * sum_k max(0, t[k,p] - CT)")
    print("    This sum contains NO sequence-position index n.")
    print("    Consequence: any permutation of the production order gives the")
    print("    same total overload.  Minimising overload is therefore meaningless")
    print("    as a sequencing objective — it cannot distinguish good from bad sequences.")
    print()
    print("  FINDING 2 — Peak buffer pressure IS sequence-dependent (correct objective):")
    print("    B[k,n] = accumulated inter-station delay at station k after position n.")
    print("    Recurrence: B[k,1] >= load[k,1]-CT;  B[k,n] >= B[k,n-1]+load[k,n]-CT.")
    print("    Objective: minimise B_max + epsilon * sum B[k,n]  (peak + tie-break).")
    print()
    print("  FINDING 3 — Three-way ranking (see Step 4A table):")
    print("    When MILP reaches OPTIMAL status, its peak buffer is provably no")
    print("      worse than any feasible sequence, including Goal Chasing and")
    print("      Naive Batch (MILP is optimal by definition).")
    print("    GC <= Naive is observed empirically across tested cases, not")
    print("      mathematically guaranteed — see the Step 4A table case by case.")
    print("    When MILP hits the TIME LIMIT, its sequence is feasible but its")
    print("      optimality is not proven. Judge by status, selected method,")
    print("      runtime, and the gap/bound note; the MIP gap may be n/a.")
    print("    The Step 4A table gives the empirical comparison case by case.")
    print("      Naive batching concentrates heavy boards consecutively;")
    print("      goal chasing interleaves heavy and light boards so the buffer")
    print("      can drain between peaks.")
    print("    Fewer buffer slots = lower WIP inventory = shorter lead times.")
    print()

    # ── STEP 6: Generate Part II charts ──────────────────────────────────────
    # Charts are saved to the figures/ folder.
    # They are generated here (after results exist) so the student never has
    # to run visualizer.py separately.
    print("=" * 70)
    print("  STEP 6: GENERATING PART II CHARTS")
    print("=" * 70)

    utils_dir = os.path.join(script_dir, "utils")
    sys.path.insert(0, utils_dir)

    try:
        from visualizer import (
            plot_sequence_strip,
            plot_overload_by_station,
            plot_mmsp_comparison,
            plot_buffer_dynamics,
        )

        # Pick the best order size to display in Charts 7, 8, 10:
        # use the largest size that was actually run, minimum 10.
        display_size = max(
            (sz for sz in ORDER_SIZES if sz <= 30),
            default=ORDER_SIZES[0]
        )
        display_scenario = "imbalanced" if "imbalanced" in SCENARIOS else SCENARIOS[0]

        print(f"\n  Chart 7: Sequence strip "
              f"({display_scenario} scenario, {display_size} orders)")
        plot_sequence_strip(
            scenario_name = display_scenario,
            order_size    = display_size,
            n_show        = min(display_size, 30),
        )

        print(f"\n  Chart 8: Sequence-invariant station demand pressure "
              f"({display_size} orders, goal-chasing)")
        plot_overload_by_station(
            order_size = display_size,
            method     = "heuristic",
        )

        print(f"\n  Chart 9: MILP vs goal-chasing full comparison")
        plot_mmsp_comparison()

        print(f"\n  Chart 10: Buffer dynamics fill-and-empty "
              f"({display_scenario}, {display_size} orders)")
        plot_buffer_dynamics(
            scenario_name  = display_scenario,
            order_size     = display_size,
            part1_instance = PART1_INSTANCE,
            part1_method   = PART1_METHOD,
        )

        print("\n  All Part II charts saved to the figures/ folder.")

    except Exception as e:
        print(f"  WARNING: Chart generation failed: {e}")
        print("  Results were still saved to results_sequencing/.")
        print("  You can generate charts later by running utils/visualizer.py")

    print()
    print("=" * 70)
    print("  ALL DONE")
    print("=" * 70)


if __name__ == "__main__":
    main()
