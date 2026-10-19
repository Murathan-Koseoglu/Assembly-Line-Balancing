"""
╔══════════════════════════════════════════════════════════════════════════════╗
║              ASSEMBLY LINE BALANCING — FLEXIBLE ENGINE                       ║
║                                                                              ║
║  This is the CONTROL PANEL of your optimization engine.                      ║
║  Change the numbers below, then press the Play button (▶) in VS Code.        ║
║  The engine will generate data, solve with MILP, solve with Heuristic,       ║
║  and save all results automatically.                                         ║
║                                                                              ║
║  The mathematical model NEVER changes. Only the parameters change.           ║
╚══════════════════════════════════════════════════════════════════════════════╝
"""

import os
import sys
import random

# Force UTF-8 output so box-drawing characters print correctly on Windows
sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

# ═══════════════════════════════════════════════════════════════════════════════
# USER INPUTS — CHANGE THESE TO TEST DIFFERENT SCENARIOS
# ═══════════════════════════════════════════════════════════════════════════════

CYCLE_TIME            = 180    # Target cycle time in seconds (try: 150, 180, 240)
MAX_ERGONOMIC         = 12     # Max ergonomic load per workstation (try: 8 to 20)
MAX_TASKS_PER_STATION = 8      # Max tasks allowed per workstation (try: 5, 8, 10)
RANDOM_SEED           = 42     # Random seed for data reproducibility
SOLVER_TIME_LIMIT     = 600    # MILP solver time limit in seconds (600 = 10 min)

# Which instance sizes to run? You can add, remove, or rename entries.
INSTANCES = {
    "small":  20,
    "medium": 40,
    "large":  70,
    "xlarge": 100,
}


# ═══════════════════════════════════════════════════════════════════════════════
# ENGINE LOGIC — DO NOT MODIFY BELOW THIS LINE
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    """Run the full optimization pipeline with the parameters defined above."""

    # Set up folder paths based on this file's location
    script_dir    = os.path.dirname(os.path.abspath(__file__))
    data_dir      = os.path.join(script_dir, "data")
    solver_dir    = os.path.join(script_dir, "solver")
    heuristic_dir = os.path.join(script_dir, "heuristic")
    results_dir   = os.path.join(script_dir, "results")

    # Tell Python where to find our modules
    sys.path.insert(0, data_dir)
    sys.path.insert(0, solver_dir)
    sys.path.insert(0, heuristic_dir)

    # Make sure output directories exist
    os.makedirs(results_dir, exist_ok=True)
    os.makedirs(data_dir,    exist_ok=True)

    # Set the random seed ONCE before generating any instances.
    # This matches the original benchmark behavior (seed 42 set once).
    random.seed(RANDOM_SEED)

    # Print the configuration banner
    print("=" * 70)
    print("  ASSEMBLY LINE BALANCING — FLEXIBLE ENGINE")
    print("=" * 70)
    print(f"  Cycle Time            : {CYCLE_TIME} seconds")
    print(f"  Max Ergonomic Load    : {MAX_ERGONOMIC} points")
    print(f"  Max Tasks per Station : {MAX_TASKS_PER_STATION}")
    print(f"  Random Seed           : {RANDOM_SEED}")
    print(f"  Solver Time Limit     : {SOLVER_TIME_LIMIT} seconds")
    print(f"  Instances to run      : {list(INSTANCES.keys())}")
    print("=" * 70)

    # STEP 1: Generate the instance data
    print("\n" + "=" * 70)
    print("  STEP 1: GENERATING INSTANCES")
    print("=" * 70)

    from generate_instances import generate_instance

    for instance_name, n_tasks in INSTANCES.items():
        print(f"\n  Generating '{instance_name}' ({n_tasks} tasks)...")
        generate_instance(
            n_tasks=n_tasks,
            instance_name=instance_name,
            cycle_time=CYCLE_TIME,
            max_ergonomic=MAX_ERGONOMIC,
            max_tasks_per_station=MAX_TASKS_PER_STATION,
            # NOTE: seed is intentionally NOT passed.
            # The module-level random.seed(RANDOM_SEED) above governs the
            # whole sequence, which matches the original benchmark behavior.
        )

    print("\n  All instances generated.\n")

    # STEP 1B: Patch instances with demand-weighted durations (Part II extension).
    # generate_products reads the four instance JSONs, computes the weighted average
    # duration per task (Thomopoulos 1967 aggregation), and overwrites "duration_sec"
    # so the MILP and RPW below automatically use multi-product weighted averages
    # without any changes to milp_model.py or rpw_heuristic.py.
    print("=" * 70)
    print("  STEP 1B: ADDING WEIGHTED DURATIONS (10-product catalog)")
    print("=" * 70)
    from generate_products import generate_products
    generate_products(list(INSTANCES.keys()))
    print()

    # STEP 2: Solve each instance with the MILP solver
    print("=" * 70)
    print("  STEP 2: SOLVING WITH MILP (Exact Method)")
    print("=" * 70)

    from milp_model import solve_albp

    solver_results = {}
    for instance_name in INSTANCES.keys():
        result = solve_albp(instance_name, time_limit_seconds=SOLVER_TIME_LIMIT)
        solver_results[instance_name] = result

    print("\n  All MILP solutions complete.\n")

    # STEP 3: Solve each instance with the RPW heuristic
    print("=" * 70)
    print("  STEP 3: SOLVING WITH RPW HEURISTIC (Fast Method)")
    print("=" * 70)

    from rpw_heuristic import run_rpw

    heuristic_results = {}
    for instance_name in INSTANCES.keys():
        result = run_rpw(instance_name)
        heuristic_results[instance_name] = result

    print("\n  All heuristic solutions complete.\n")

    # STEP 4: Print a final comparison table
    print("=" * 70)
    print("  STEP 4: FINAL COMPARISON TABLE")
    print("=" * 70)
    print()
    print(f"  {'Instance':<10} {'Tasks':<7} {'Solver':<10} {'Heuristic':<12} "
          f"{'Gap':<10} {'Solver Time':<14} {'Status'}")
    print(f"  {'-' * 75}")

    for name in INSTANCES.keys():
        s = solver_results[name]
        h = heuristic_results[name]
        s_stations = s["workstations_used"]
        h_stations = h["workstations_used"]
        gap = (h_stations - s_stations) / s_stations * 100 if s_stations else 0
        print(f"  {name:<10} {INSTANCES[name]:<7} {s_stations:<10} {h_stations:<12} "
              f"{gap:>+6.1f}%    {s['runtime_seconds']:<14.2f} {s['status']}")

    print(f"\n  {'-' * 75}")
    print(f"  Parameters used: CT={CYCLE_TIME}s | Ergo<={MAX_ERGONOMIC} | "
          f"MaxTasks<={MAX_TASKS_PER_STATION} | Seed={RANDOM_SEED}")
    print()
    print("=" * 70)
    print("  ENGINE RUN COMPLETE")
    print("=" * 70)

    # STEP 5: Generate Part I charts (saved to figures/ folder)
    print("\n" + "=" * 70)
    print("  STEP 5: GENERATING PART I CHARTS")
    print("=" * 70)

    utils_dir = os.path.join(script_dir, "utils")
    sys.path.insert(0, utils_dir)

    try:
        from visualizer import (
            plot_precedence_graph,
            plot_assignment,
            plot_workload_balance,
            plot_runtime_comparison,
            plot_solution_quality,
            plot_ergonomic_heatmap,
        )

        # Use the first instance name as the "small" representative for the
        # precedence graph; use the second (medium) for detail charts.
        instance_list  = list(INSTANCES.keys())
        small_instance  = instance_list[0]
        medium_instance = instance_list[1] if len(instance_list) > 1 else instance_list[0]

        print(f"\n  Chart 1: Precedence graph ({small_instance})")
        plot_precedence_graph(small_instance)

        print(f"\n  Chart 2a: Assignment -- Solver ({medium_instance})")
        plot_assignment(medium_instance, "solver")

        print(f"\n  Chart 2b: Assignment -- Heuristic ({medium_instance})")
        plot_assignment(medium_instance, "heuristic")

        print(f"\n  Chart 3a: Workload balance -- Solver ({medium_instance})")
        plot_workload_balance(medium_instance, "solver")

        print(f"\n  Chart 3b: Workload balance -- Heuristic ({medium_instance})")
        plot_workload_balance(medium_instance, "heuristic")

        print("\n  Chart 4: Runtime comparison")
        plot_runtime_comparison()

        print("\n  Chart 5: Solution quality comparison")
        plot_solution_quality()

        print(f"\n  Chart 6: Ergonomic heatmap -- Solver ({medium_instance})")
        plot_ergonomic_heatmap(medium_instance, "solver")

        print("\n  All Part I charts saved to the figures/ folder.")

    except Exception as e:
        print(f"  WARNING: Chart generation failed: {e}")
        print("  You can generate charts manually by running utils/visualizer.py")

    print()
    print("=" * 70)
    print("  ALL DONE")
    print("=" * 70)


if __name__ == "__main__":
    main()