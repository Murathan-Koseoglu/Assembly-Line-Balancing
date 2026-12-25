"""
run_stochastic_analysis.py
==========================

Stochastic processing-time robustness analysis for the fixed 14-station line.

Purpose
-------
The deterministic Part II sequencing model uses fixed/mean processing times.
This script does NOT replace the MILP. It adds a simulation/evaluation layer:
it takes the existing deterministic sequences and tests them under random
processing-time variation.

Industrial interpretation
-------------------------
In a real PCB assembly process, soldering, testing, inspection, handling, and
manual operations do not always take exactly the same time. This script asks:

    If processing times vary randomly, do the selected sequences still reduce
    buffer pressure compared with naive batching?

Method
------
For each evaluated scenario/order-size case, the script compares:

    1. Naive batching sequence
    2. Goal Chasing sequence
    3. Selected sequence from the Part II solver result

The fixed Part I line is the medium solver line. For each Monte Carlo
replication, each task duration is sampled from a lognormal distribution with
mean equal to the deterministic task duration. The coefficient of variation is
based on equipment type:

    A = 0.10  soldering / machine-oriented operations
    B = 0.12  testing / inspection-oriented operations
    C = 0.20  manual / general assembly operations

The buffer logic uses the same recurrence as the deterministic sequencing model:

    B[k,n] = max(0, B[k,n-1] + load[k,n] - CT)

Output
------
    results/stochastic_analysis.json
    results/stochastic_analysis_summary.csv
    figures/chart12_stochastic_robustness.png

Run
---
    python experiments/run_stochastic_analysis.py

Optional examples
-----------------
    python experiments/run_stochastic_analysis.py --replications 1000
    python experiments/run_stochastic_analysis.py --cases balanced:100 imbalanced:100 stressed:100

Interpretation
--------------
This is a robustness simulation, not a proof of stochastic optimality. If the
original Part II solver status was Time Limit, the evaluated selected sequence
is a feasible incumbent or heuristic fallback, not a proven optimum.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import statistics
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Tuple

# Use a non-interactive backend so the script also works from PowerShell/CMD.
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


# ---------------------------------------------------------------------------
# Default configuration
# ---------------------------------------------------------------------------
DEFAULT_SEED = 42
DEFAULT_REPLICATIONS = 2000
DEFAULT_CASES = [("balanced", 200), ("imbalanced", 200), ("stressed", 200)]
DEFAULT_CV_BY_EQUIPMENT = {"A": 0.10, "B": 0.12, "C": 0.20}

SCRIPT_DIR = Path(__file__).resolve().parents[1]  # repository root
DATA_DIR = SCRIPT_DIR / "data"
ORDERS_DIR = DATA_DIR / "orders"
RESULTS_DIR = SCRIPT_DIR / "results"
SEQ_RESULTS_DIR = RESULTS_DIR / "sequencing"
FIG_DIR = SCRIPT_DIR / "figures"


# ---------------------------------------------------------------------------
# Robust file loading
# ---------------------------------------------------------------------------
def load_json(path: Path) -> Any:
    """Load JSON safely, including files created by PowerShell with UTF-8 BOM."""
    if not path.exists():
        raise FileNotFoundError(f"Required file not found: {path}")
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def first_existing(paths: Iterable[Path]) -> Path:
    for path in paths:
        if path.exists():
            return path
    paths_str = "\n".join(str(p) for p in paths)
    raise FileNotFoundError(f"None of these paths exists:\n{paths_str}")


def load_order_book(scenario: str, size: int) -> Dict[str, Any]:
    return load_json(first_existing([
        ORDERS_DIR / f"orders_{scenario}_{size}.json",
        SCRIPT_DIR / f"orders_{scenario}_{size}.json",
    ]))


def load_solver_sequence_result(scenario: str, size: int) -> Dict[str, Any]:
    return load_json(first_existing([
        SEQ_RESULTS_DIR / f"mmsp_solver_{scenario}_{size}.json",
        SCRIPT_DIR / f"mmsp_solver_{scenario}_{size}.json",
    ]))


def load_heuristic_sequence_result(scenario: str, size: int) -> Dict[str, Any] | None:
    candidates = [
        SEQ_RESULTS_DIR / f"mmsp_heuristic_{scenario}_{size}.json",
        SCRIPT_DIR / f"mmsp_heuristic_{scenario}_{size}.json",
    ]
    for path in candidates:
        if path.exists():
            return load_json(path)
    return None


# ---------------------------------------------------------------------------
# Sequence extraction
# ---------------------------------------------------------------------------
def as_sequence(value: Any, name: str) -> List[str]:
    if not isinstance(value, list) or not value:
        raise ValueError(f"Missing or empty sequence for {name}.")
    return [str(x) for x in value]


def extract_sequences(scenario: str, size: int) -> Dict[str, List[str]]:
    """Extract Naive, Goal Chasing, and Selected sequences with fallbacks."""
    order_book = load_order_book(scenario, size)
    solver_result = load_solver_sequence_result(scenario, size)
    heuristic_result = load_heuristic_sequence_result(scenario, size)

    naive = as_sequence(order_book.get("naive_order_list"), "Naive batching")

    # Goal Chasing may be stored in solver result as a warm start, or in the
    # heuristic result as the final heuristic sequence.
    gc_raw = solver_result.get("gc_warmstart_sequence")
    if not gc_raw and heuristic_result:
        gc_raw = heuristic_result.get("sequence")
    goal_chasing = as_sequence(gc_raw, "Goal Chasing")

    # The current corrected project stores selected_sequence. Older result files
    # may only have sequence; for those, sequence is the selected/back-compatible
    # sequence. milp_raw_sequence is a final fallback.
    selected_raw = (
        solver_result.get("selected_sequence")
        or solver_result.get("sequence")
        or solver_result.get("milp_raw_sequence")
    )
    selected = as_sequence(selected_raw, "Selected solution")

    expected_length = int(size)
    for method, seq in {
        "Naive": naive,
        "GoalChasing": goal_chasing,
        "Selected": selected,
    }.items():
        if len(seq) != expected_length:
            raise ValueError(
                f"{scenario}/{size} {method} sequence length is {len(seq)}, "
                f"but expected {expected_length}."
            )

    return {
        "Naive": naive,
        "GoalChasing": goal_chasing,
        "Selected": selected,
    }


# ---------------------------------------------------------------------------
# Fixed line and stochastic processing model
# ---------------------------------------------------------------------------
def build_context() -> Dict[str, Any]:
    instance = load_json(first_existing([
        DATA_DIR / "instance_medium.json",
        SCRIPT_DIR / "instance_medium.json",
    ]))
    solver = load_json(first_existing([
        RESULTS_DIR / "solver_medium.json",
        SCRIPT_DIR / "solver_medium.json",
    ]))

    products_path = first_existing([
        DATA_DIR / "products.json",
        SCRIPT_DIR / "products.json",
    ])
    products_data = load_json(products_path)
    products = products_data["products"] if isinstance(products_data, dict) else products_data

    assignment = {int(k): list(v) for k, v in solver["assignment"].items()}
    task_by_id = {t["task_id"]: t for t in instance["tasks"]}

    # Defensive check: assignment task IDs must exist in the medium instance.
    missing = []
    for station, task_ids in assignment.items():
        for task_id in task_ids:
            if task_id not in task_by_id:
                missing.append((station, task_id))
    if missing:
        raise ValueError(f"Assignment references task IDs not found in instance_medium: {missing[:10]}")

    multipliers = {
        p["code"]: {
            "A": float(p["mult_A"]),
            "B": float(p["mult_B"]),
            "C": float(p["mult_C"]),
        }
        for p in products
    }

    return {
        "assignment": assignment,
        "stations": sorted(assignment.keys()),
        "task_by_id": task_by_id,
        "multipliers": multipliers,
        "cycle_time": float(solver.get("cycle_time", instance.get("cycle_time", 180))),
        "line_status": solver.get("status"),
        "workstations_used": solver.get("workstations_used"),
    }


def build_station_product_loads(
    assignment: Dict[int, List[Any]],
    stations: Sequence[int],
    task_by_id: Dict[Any, Dict[str, Any]],
    multipliers: Dict[str, Dict[str, float]],
    sampled_durations: Dict[Any, float] | None = None,
) -> Dict[int, Dict[str, float]]:
    """Return load[station][product_code] in seconds."""
    loads: Dict[int, Dict[str, float]] = {}
    for station in stations:
        loads[station] = {}
        for product_code, mult in multipliers.items():
            total = 0.0
            for task_id in assignment[station]:
                task = task_by_id[task_id]
                equipment = task["equipment_type"]
                base_duration = (
                    float(sampled_durations[task_id])
                    if sampled_durations is not None
                    else float(task.get("duration_sec_original", task.get("duration_sec")))
                )
                total += base_duration * float(mult[equipment])
            loads[station][product_code] = total
    return loads


def peak_buffer_slots(
    sequence: Sequence[str],
    stations: Sequence[int],
    loads: Dict[int, Dict[str, float]],
    cycle_time: float,
) -> float:
    """Lindley-style buffer recurrence; returns peak buffer pressure in slots."""
    buffer_seconds = {station: 0.0 for station in stations}
    peak_seconds = 0.0

    for product_code in sequence:
        for station in stations:
            station_load = loads[station][product_code]
            buffer_seconds[station] = max(0.0, buffer_seconds[station] + station_load - cycle_time)
            peak_seconds = max(peak_seconds, buffer_seconds[station])

    return peak_seconds / cycle_time


def sample_task_durations(
    task_by_id: Dict[Any, Dict[str, Any]],
    cv_by_equipment: Dict[str, float],
    rng: random.Random,
) -> Dict[Any, float]:
    """
    Lognormal sampling with E[X] equal to deterministic task duration.
    CV=0 returns the deterministic duration exactly.
    """
    sampled = {}
    for task_id, task in task_by_id.items():
        mean = float(task.get("duration_sec_original", task.get("duration_sec")))
        equipment = task["equipment_type"]
        cv = float(cv_by_equipment.get(equipment, 0.15))

        if cv <= 0.0:
            sampled[task_id] = mean
            continue

        # For lognormal: CV^2 = exp(sigma^2) - 1
        sigma = math.sqrt(math.log(1.0 + cv * cv))
        mu = math.log(mean) - 0.5 * sigma * sigma
        sampled[task_id] = rng.lognormvariate(mu, sigma)

    return sampled


# ---------------------------------------------------------------------------
# Statistics helpers
# ---------------------------------------------------------------------------
def percentile(values: Sequence[float], p: float) -> float:
    """Linear-interpolated percentile for a sorted or unsorted list."""
    if not values:
        raise ValueError("Cannot compute percentile of an empty sequence.")
    xs = sorted(float(v) for v in values)
    if len(xs) == 1:
        return xs[0]
    pos = (len(xs) - 1) * p
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return xs[lo]
    frac = pos - lo
    return xs[lo] * (1.0 - frac) + xs[hi] * frac


def round4(x: float) -> float:
    return round(float(x), 4)


def method_stats(values: Sequence[float], deterministic_peak: float) -> Dict[str, float]:
    xs = [float(v) for v in values]
    return {
        "deterministic_peak_slots": round4(deterministic_peak),
        "stochastic_mean_slots": round4(statistics.mean(xs)),
        "stochastic_std_slots": round4(statistics.pstdev(xs)),
        "stochastic_p50_slots": round4(percentile(xs, 0.50)),
        "stochastic_p95_slots": round4(percentile(xs, 0.95)),
        "stochastic_max_slots": round4(max(xs)),
        "prob_exceed_deterministic_pct": round4(sum(v > deterministic_peak for v in xs) / len(xs) * 100.0),
    }


# ---------------------------------------------------------------------------
# Case analysis
# ---------------------------------------------------------------------------
def analyse_case(
    scenario: str,
    size: int,
    context: Dict[str, Any],
    cv_by_equipment: Dict[str, float],
    replications: int,
    rng: random.Random,
) -> Dict[str, Any]:
    solver_result = load_solver_sequence_result(scenario, size)
    sequences = extract_sequences(scenario, size)

    assignment = context["assignment"]
    stations = context["stations"]
    task_by_id = context["task_by_id"]
    multipliers = context["multipliers"]
    cycle_time = context["cycle_time"]

    deterministic_loads = build_station_product_loads(
        assignment, stations, task_by_id, multipliers
    )
    deterministic_peaks = {
        method: peak_buffer_slots(seq, stations, deterministic_loads, cycle_time)
        for method, seq in sequences.items()
    }

    stochastic_peaks = {method: [] for method in sequences}
    for _ in range(replications):
        sampled_durations = sample_task_durations(task_by_id, cv_by_equipment, rng)
        sampled_loads = build_station_product_loads(
            assignment, stations, task_by_id, multipliers, sampled_durations
        )
        for method, seq in sequences.items():
            stochastic_peaks[method].append(
                peak_buffer_slots(seq, stations, sampled_loads, cycle_time)
            )

    methods = {
        method: method_stats(stochastic_peaks[method], deterministic_peaks[method])
        for method in sequences
    }

    naive_mean = methods["Naive"]["stochastic_mean_slots"]
    naive_p95 = methods["Naive"]["stochastic_p95_slots"]
    for method, stats in methods.items():
        if method == "Naive":
            stats["mean_saving_vs_naive_pct"] = 0.0
            stats["p95_saving_vs_naive_pct"] = 0.0
        else:
            stats["mean_saving_vs_naive_pct"] = round4((1.0 - stats["stochastic_mean_slots"] / naive_mean) * 100.0) if naive_mean else None
            stats["p95_saving_vs_naive_pct"] = round4((1.0 - stats["stochastic_p95_slots"] / naive_p95) * 100.0) if naive_p95 else None

    status = solver_result.get("status")
    selected_method = solver_result.get("selected_method", "unknown")
    time_limit = "time" in str(status).lower()

    return {
        "scenario": scenario,
        "order_size": size,
        "milp_status": status,
        "selected_method": selected_method,
        "gc_fallback_used": bool(solver_result.get("gc_fallback_used", False)),
        "optimality_note": (
            "Time-limit case: selected sequence is a feasible incumbent or Goal-Chasing fallback, not a proven optimum."
            if time_limit else
            "MILP status did not indicate a time limit; interpret according to solver status."
        ),
        "methods": methods,
    }


# ---------------------------------------------------------------------------
# Validation: CV=0 must reproduce deterministic result
# ---------------------------------------------------------------------------
def validate_cv_zero(context: Dict[str, Any], cases: Sequence[Tuple[str, int]]) -> None:
    print("VALIDATION: CV = 0 must reproduce deterministic peak buffer values.")
    zero_cv = {"A": 0.0, "B": 0.0, "C": 0.0}
    rng = random.Random(DEFAULT_SEED)
    all_ok = True

    for scenario, size in cases:
        result = analyse_case(scenario, size, context, zero_cv, replications=3, rng=rng)
        for method, stats in result["methods"].items():
            det = float(stats["deterministic_peak_slots"])
            mean = float(stats["stochastic_mean_slots"])
            max_v = float(stats["stochastic_max_slots"])
            ok = abs(det - mean) < 1e-9 and abs(det - max_v) < 1e-9
            all_ok = all_ok and ok
            flag = "OK" if ok else "FAIL"
            print(f"  {scenario}/{size:<3} {method:<12} det={det:>8.4f} cv0_mean={mean:>8.4f} cv0_max={max_v:>8.4f} [{flag}]")

    if not all_ok:
        raise SystemExit("Validation failed: CV=0 did not reproduce deterministic peaks. Aborting.")
    print("VALIDATION PASSED.\n")


# ---------------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------------
def flatten_summary(results: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows = []
    for case in results["cases"]:
        for method, stats in case["methods"].items():
            row = {
                "scenario": case["scenario"],
                "order_size": case["order_size"],
                "method": method,
                "milp_status": case["milp_status"],
                "selected_method": case["selected_method"],
                "gc_fallback_used": case["gc_fallback_used"],
            }
            row.update(stats)
            rows.append(row)
    return rows


def write_summary_csv(rows: List[Dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        return
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def make_chart(rows: List[Dict[str, Any]], path: Path, replications: int) -> None:
    """Create one report-ready p95 robustness chart."""
    path.parent.mkdir(parents=True, exist_ok=True)

    scenarios = []
    for row in rows:
        if row["scenario"] not in scenarios:
            scenarios.append(row["scenario"])
    methods = ["Naive", "GoalChasing", "Selected"]

    x = np.arange(len(scenarios))
    width = 0.25

    fig, ax = plt.subplots(figsize=(11, 5.5))
    for idx, method in enumerate(methods):
        heights = []
        for scenario in scenarios:
            match = next(
                r for r in rows
                if r["scenario"] == scenario and r["method"] == method
            )
            heights.append(float(match["stochastic_p95_slots"]))
        positions = x + (idx - 1) * width
        label = "Goal Chasing" if method == "GoalChasing" else method
        bars = ax.bar(positions, heights, width, label=label)
        for bar, value in zip(bars, heights):
            ax.text(bar.get_x() + bar.get_width() / 2, value + 0.4, f"{value:.1f}", ha="center", fontsize=9)

    ax.set_xticks(x)
    ax.set_xticklabels([s.capitalize() for s in scenarios])
    ax.set_ylabel("p95 peak buffer pressure (slots)")
    ax.set_title("Chart 12 — Stochastic processing-time robustness")
    ax.text(
        0.01, 0.98,
        f"Monte Carlo replications: {replications}. Metric: 95th percentile peak buffer pressure.",
        transform=ax.transAxes,
        va="top",
        fontsize=9,
        bbox=dict(boxstyle="round", facecolor="white", alpha=0.8),
    )
    ax.legend()
    ax.grid(axis="y", alpha=0.25)
    plt.tight_layout()
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)


def print_case_table(case: Dict[str, Any]) -> None:
    print(f"### {case['scenario'].upper()} / {case['order_size']} orders ###")
    print(f"  MILP status: {case['milp_status']} | selected method: {case['selected_method']} | fallback: {case['gc_fallback_used']}")
    print(f"  {case['optimality_note']}")
    print(f"  {'Method':<13} {'Det.':>8} {'Mean':>8} {'Std':>8} {'p95':>8} {'Max':>8} {'P(>det)':>9} {'Mean save':>10}")
    for method in ["Naive", "GoalChasing", "Selected"]:
        stats = case["methods"][method]
        label = "GoalChasing" if method == "GoalChasing" else method
        print(
            f"  {label:<13} "
            f"{stats['deterministic_peak_slots']:>8.3f} "
            f"{stats['stochastic_mean_slots']:>8.3f} "
            f"{stats['stochastic_std_slots']:>8.3f} "
            f"{stats['stochastic_p95_slots']:>8.3f} "
            f"{stats['stochastic_max_slots']:>8.3f} "
            f"{stats['prob_exceed_deterministic_pct']:>8.1f}% "
            f"{stats['mean_saving_vs_naive_pct']:>9.1f}%"
        )
    print()


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def parse_case(text: str) -> Tuple[str, int]:
    if ":" not in text:
        raise argparse.ArgumentTypeError("Cases must look like balanced:200")
    scenario, size_text = text.split(":", 1)
    scenario = scenario.strip().lower()
    if scenario not in {"balanced", "imbalanced", "stressed"}:
        raise argparse.ArgumentTypeError("Scenario must be balanced, imbalanced, or stressed")
    try:
        size = int(size_text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Order size must be an integer") from exc
    return scenario, size


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run stochastic processing-time robustness analysis.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--replications", type=int, default=DEFAULT_REPLICATIONS)
    parser.add_argument("--cases", nargs="*", type=parse_case, default=DEFAULT_CASES)
    parser.add_argument("--skip-validation", action="store_true", help="Skip the CV=0 validation gate.")
    return parser


def main() -> None:
    args = build_arg_parser().parse_args()
    if args.replications <= 0:
        raise ValueError("--replications must be positive")

    context = build_context()

    print("=" * 78)
    print("  STOCHASTIC PROCESSING-TIME ROBUSTNESS ANALYSIS")
    print("=" * 78)
    print(f"  Project root: {SCRIPT_DIR}")
    print(f"  Fixed line: medium solver line, stations={context['workstations_used']}, CT={context['cycle_time']} seconds")
    print("  Distribution: lognormal")
    print(f"  CV by equipment: {DEFAULT_CV_BY_EQUIPMENT}")
    print(f"  Replications: {args.replications}")
    print(f"  Seed: {args.seed}")
    print(f"  Cases: {', '.join(f'{s}:{n}' for s, n in args.cases)}")
    print()

    if not args.skip_validation:
        validate_cv_zero(context, args.cases)

    rng = random.Random(args.seed)
    all_results = {
        "analysis_name": "stochastic_processing_time_robustness",
        "seed": args.seed,
        "replications": args.replications,
        "distribution": "lognormal",
        "cv_by_equipment": DEFAULT_CV_BY_EQUIPMENT,
        "line": {
            "instance": "medium",
            "method": "solver",
            "solver_status": context["line_status"],
            "stations": context["workstations_used"],
            "cycle_time_seconds": context["cycle_time"],
        },
        "interpretation_note": (
            "This is a robustness simulation for existing deterministic sequences. "
            "It evaluates buffer risk under random task-time variation and does not prove stochastic optimality."
        ),
        "cases": [],
    }

    for scenario, size in args.cases:
        case_result = analyse_case(
            scenario=scenario,
            size=size,
            context=context,
            cv_by_equipment=DEFAULT_CV_BY_EQUIPMENT,
            replications=args.replications,
            rng=rng,
        )
        all_results["cases"].append(case_result)
        print_case_table(case_result)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    FIG_DIR.mkdir(parents=True, exist_ok=True)

    json_path = RESULTS_DIR / "stochastic_analysis.json"
    csv_path = RESULTS_DIR / "stochastic_analysis_summary.csv"
    chart_path = FIG_DIR / "chart12_stochastic_robustness.png"

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(all_results, f, indent=2)

    summary_rows = flatten_summary(all_results)
    write_summary_csv(summary_rows, csv_path)
    make_chart(summary_rows, chart_path, args.replications)

    print("Saved outputs:")
    print(f"  {json_path}")
    print(f"  {csv_path}")
    print(f"  {chart_path}")
    print()
    print("Conclusion:")
    print("  Stochastic task-time variation increases upper-tail buffer risk.")
    print("  Sequencing should therefore be evaluated by mean and p95 buffer pressure, not only by deterministic peak values.")


if __name__ == "__main__":
    main()
