"""
run_defects_rework_analysis.py
==============================

Defects/rework realism extension for the current
assembly_line_balancing_FLEXIBLE project.

Purpose
-------
The existing stochastic robustness experiment tests random task-time variation.
This script adds an additional realism layer: defects and rework.

Industrial interpretation
-------------------------
In a real PCB assembly line, some boards require rework after soldering,
inspection/testing, or manual assembly. Rework creates extra processing time,
temporary station overload, and additional buffer pressure.

This script asks:

    If random defects/rework occur, do the selected sequences still reduce
    buffer pressure compared with naive batching?

Method
------
For each evaluated scenario/order-size case, the script compares:

    1. Naive batching sequence
    2. Goal Chasing sequence
    3. Selected sequence from the Part II solver result

The fixed Part I line is the medium solver line. For each Monte Carlo replication:

    - base task times are sampled from a lognormal distribution,
    - each product at each station may trigger a rework event,
    - rework adds extra station time,
    - peak buffer pressure is calculated using the same recurrence as the
      deterministic sequencing model.

Outputs
-------
    results/defects_rework_analysis.json
    results/defects_rework_summary.csv
    figures/chart13_defects_rework_robustness.png

Run
---
    python run_defects_rework_analysis.py

Optional examples
-----------------
    python run_defects_rework_analysis.py --replications 1000
    python run_defects_rework_analysis.py --cases balanced:200 imbalanced:200 stressed:200

Academic wording
----------------------
This is a stochastic robustness simulation with synthetic defect/rework
assumptions. It is not a proof of stochastic optimality and it is not calibrated
with real defect logs. It shows how defect/rework uncertainty can change buffer
risk and why real quality/rework data would be needed for industrial deployment.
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

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


# ---------------------------------------------------------------------------
# Default configuration
# ---------------------------------------------------------------------------
DEFAULT_SEED = 77
DEFAULT_REPLICATIONS = 2000
DEFAULT_CASES = [("balanced", 200), ("imbalanced", 200), ("stressed", 200)]

# Same stochastic task-time logic as the existing robustness experiment.
DEFAULT_CV_BY_EQUIPMENT = {
    "A": 0.10,  # soldering / machine-oriented operations
    "B": 0.12,  # testing / inspection-oriented operations
    "C": 0.20,  # manual / general assembly operations
}

# Synthetic defect/rework assumptions.
# These are deliberately conservative and clearly reported in the JSON output.
# Probability is per product-station visit.
DEFAULT_DEFECT_PROB_BY_EQUIPMENT = {
    "A": 0.012,  # soldering/machine-related rework probability
    "B": 0.020,  # testing/inspection often detects defects/rework needs
    "C": 0.015,  # manual/general assembly rework probability
}

# Mean rework time as a fraction of the station's current product load.
DEFAULT_REWORK_TIME_FACTOR_BY_EQUIPMENT = {
    "A": 0.35,
    "B": 0.45,
    "C": 0.25,
}

DEFAULT_REWORK_TIME_CV = 0.40

# Product-specific quality/complexity multipliers.
# More demanding variants have higher rework risk.
DEFAULT_PRODUCT_REWORK_RISK_MULTIPLIER = {
    "PCB-STD": 1.00,
    "PCB-HPW": 1.20,
    "PCB-CMP": 0.90,
    "PCB-IO": 1.15,
    "PCB-HTP": 1.20,
    "PCB-LOW": 0.85,
    "PCB-MAR": 1.25,
    "PCB-AER": 1.35,
    "PCB-MED": 1.30,
    "PCB-OEM": 1.15,
}

SCRIPT_DIR = Path(__file__).resolve().parent


def find_dir(*names: str) -> Path:
    for name in names:
        path = SCRIPT_DIR / name
        if path.exists():
            return path
    # Prefer the first name if no folder exists yet.
    path = SCRIPT_DIR / names[0]
    path.mkdir(parents=True, exist_ok=True)
    return path


DATA_DIR = find_dir("data", "Data")
ORDERS_DIR = DATA_DIR / "orders"
RESULTS_DIR = find_dir("results", "Results")
SEQ_RESULTS_DIR = find_dir("results_sequencing", "Results_sequencing")
FIG_DIR = find_dir("figures", "Figures")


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

    gc_raw = solver_result.get("gc_warmstart_sequence")
    if not gc_raw and heuristic_result:
        gc_raw = heuristic_result.get("sequence")
    goal_chasing = as_sequence(gc_raw, "Goal Chasing")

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
# Fixed line and product/station load model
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
    products_data = load_json(first_existing([
        DATA_DIR / "products.json",
        SCRIPT_DIR / "products.json",
    ]))
    products = products_data["products"] if isinstance(products_data, dict) else products_data

    assignment = {int(k): list(v) for k, v in solver["assignment"].items()}
    task_by_id = {int(t["task_id"]): t for t in instance["tasks"]}

    missing = []
    for station, task_ids in assignment.items():
        for task_id in task_ids:
            task_id_int = int(task_id)
            if task_id_int not in task_by_id:
                missing.append((station, task_id))
    if missing:
        raise ValueError(f"Assignment references task IDs not found in instance_medium: {missing[:10]}")

    # Normalize task IDs to int in assignment.
    assignment = {int(st): [int(tid) for tid in tids] for st, tids in assignment.items()}

    multipliers = {
        p["code"]: {
            "A": float(p["mult_A"]),
            "B": float(p["mult_B"]),
            "C": float(p["mult_C"]),
        }
        for p in products
    }

    station_equipment = {}
    for station, task_ids in assignment.items():
        equipment_values = [str(task_by_id[tid]["equipment_type"]) for tid in task_ids]
        counts = {e: equipment_values.count(e) for e in set(equipment_values)}
        # Usually all tasks at a station share one equipment type.
        # If mixed, use the most common one as a conservative station category.
        station_equipment[station] = max(counts, key=counts.get)

    return {
        "assignment": assignment,
        "stations": sorted(assignment.keys()),
        "task_by_id": task_by_id,
        "multipliers": multipliers,
        "station_equipment": station_equipment,
        "cycle_time": float(solver.get("cycle_time", instance.get("cycle_time", 180))),
        "line_status": solver.get("status"),
        "workstations_used": solver.get("workstations_used"),
    }


def build_station_product_loads(
    assignment: Dict[int, List[int]],
    stations: Sequence[int],
    task_by_id: Dict[int, Dict[str, Any]],
    multipliers: Dict[str, Dict[str, float]],
    sampled_durations: Dict[int, float] | None = None,
) -> Dict[int, Dict[str, float]]:
    """Return load[station][product_code] in seconds."""
    loads: Dict[int, Dict[str, float]] = {}
    for station in stations:
        loads[station] = {}
        for product_code, mult in multipliers.items():
            total = 0.0
            for task_id in assignment[station]:
                task = task_by_id[int(task_id)]
                equipment = task["equipment_type"]
                base_duration = (
                    float(sampled_durations[int(task_id)])
                    if sampled_durations is not None
                    else float(task.get("duration_sec_original", task.get("duration_sec")))
                )
                total += base_duration * float(mult[equipment])
            loads[station][product_code] = total
    return loads


# ---------------------------------------------------------------------------
# Random sampling helpers
# ---------------------------------------------------------------------------
def sample_lognormal_with_mean(mean: float, cv: float, rng: random.Random) -> float:
    """Sample lognormal random variable with target mean and coefficient of variation."""
    mean = float(mean)
    cv = float(cv)
    if mean <= 0:
        return 0.0
    if cv <= 0.0:
        return mean
    sigma = math.sqrt(math.log(1.0 + cv * cv))
    mu = math.log(mean) - 0.5 * sigma * sigma
    return rng.lognormvariate(mu, sigma)


def sample_task_durations(
    task_by_id: Dict[int, Dict[str, Any]],
    cv_by_equipment: Dict[str, float],
    rng: random.Random,
) -> Dict[int, float]:
    """Lognormal task-time sampling with E[X] equal to deterministic task duration."""
    sampled = {}
    for task_id, task in task_by_id.items():
        mean = float(task.get("duration_sec_original", task.get("duration_sec")))
        equipment = str(task["equipment_type"])
        cv = float(cv_by_equipment.get(equipment, 0.15))
        sampled[int(task_id)] = sample_lognormal_with_mean(mean, cv, rng)
    return sampled


def sample_rework_time(
    station_load: float,
    equipment: str,
    rework_time_factor_by_equipment: Dict[str, float],
    rework_time_cv: float,
    rng: random.Random,
) -> float:
    """Rework time is modeled as a positive, right-skewed extra station load."""
    factor = float(rework_time_factor_by_equipment.get(equipment, 0.30))
    mean_rework = max(0.0, station_load * factor)
    return sample_lognormal_with_mean(mean_rework, rework_time_cv, rng)


# ---------------------------------------------------------------------------
# Buffer simulation with optional defects/rework
# ---------------------------------------------------------------------------
def simulate_peak_buffer(
    sequence: Sequence[str],
    stations: Sequence[int],
    loads: Dict[int, Dict[str, float]],
    cycle_time: float,
    station_equipment: Dict[int, str] | None = None,
    rng: random.Random | None = None,
    defect_prob_by_equipment: Dict[str, float] | None = None,
    product_rework_risk_multiplier: Dict[str, float] | None = None,
    rework_time_factor_by_equipment: Dict[str, float] | None = None,
    rework_time_cv: float = DEFAULT_REWORK_TIME_CV,
) -> Dict[str, float]:
    """
    Lindley-style buffer recurrence.

    If defect_prob_by_equipment is None or all probabilities are zero, this is the
    standard stochastic processing-time-only buffer calculation.

    If defect probabilities are positive, random rework events add extra station
    load before the buffer recurrence is updated.
    """
    buffer_seconds = {station: 0.0 for station in stations}
    peak_seconds = 0.0
    total_rework_events = 0
    total_rework_seconds = 0.0
    max_single_rework_seconds = 0.0

    use_rework = (
        station_equipment is not None
        and rng is not None
        and defect_prob_by_equipment is not None
        and product_rework_risk_multiplier is not None
        and rework_time_factor_by_equipment is not None
        and any(float(v) > 0 for v in defect_prob_by_equipment.values())
    )

    for product_code in sequence:
        for station in stations:
            station_load = float(loads[station][product_code])
            rework_seconds = 0.0

            if use_rework:
                equipment = str(station_equipment[station])
                base_prob = float(defect_prob_by_equipment.get(equipment, 0.0))
                product_factor = float(product_rework_risk_multiplier.get(product_code, 1.0))
                defect_prob = min(0.50, max(0.0, base_prob * product_factor))

                if rng.random() < defect_prob:
                    rework_seconds = sample_rework_time(
                        station_load=station_load,
                        equipment=equipment,
                        rework_time_factor_by_equipment=rework_time_factor_by_equipment,
                        rework_time_cv=rework_time_cv,
                        rng=rng,
                    )
                    total_rework_events += 1
                    total_rework_seconds += rework_seconds
                    max_single_rework_seconds = max(max_single_rework_seconds, rework_seconds)

            load_with_rework = station_load + rework_seconds
            buffer_seconds[station] = max(0.0, buffer_seconds[station] + load_with_rework - cycle_time)
            peak_seconds = max(peak_seconds, buffer_seconds[station])

    board_station_visits = len(sequence) * len(stations)
    event_rate_pct = (
        total_rework_events / board_station_visits * 100.0
        if board_station_visits > 0 else 0.0
    )

    return {
        "peak_slots": peak_seconds / cycle_time,
        "total_rework_events": float(total_rework_events),
        "total_rework_seconds": total_rework_seconds,
        "max_single_rework_seconds": max_single_rework_seconds,
        "rework_event_rate_pct": event_rate_pct,
    }


# ---------------------------------------------------------------------------
# Statistics helpers
# ---------------------------------------------------------------------------
def percentile(values: Sequence[float], p: float) -> float:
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


def safe_mean(xs: Sequence[float]) -> float:
    return statistics.mean([float(x) for x in xs]) if xs else 0.0


def safe_pstdev(xs: Sequence[float]) -> float:
    return statistics.pstdev([float(x) for x in xs]) if xs else 0.0


def stats_for_method(
    deterministic_peak: float,
    stochastic_only_values: Sequence[float],
    rework_values: Sequence[float],
    rework_events: Sequence[float],
    rework_seconds: Sequence[float],
    rework_event_rates: Sequence[float],
) -> Dict[str, float]:
    stoch = [float(v) for v in stochastic_only_values]
    rw = [float(v) for v in rework_values]
    events = [float(v) for v in rework_events]
    seconds = [float(v) for v in rework_seconds]
    rates = [float(v) for v in rework_event_rates]

    return {
        "deterministic_peak_slots": round4(deterministic_peak),

        "stochastic_only_mean_slots": round4(safe_mean(stoch)),
        "stochastic_only_std_slots": round4(safe_pstdev(stoch)),
        "stochastic_only_p95_slots": round4(percentile(stoch, 0.95)),
        "stochastic_only_max_slots": round4(max(stoch)),

        "defects_rework_mean_slots": round4(safe_mean(rw)),
        "defects_rework_std_slots": round4(safe_pstdev(rw)),
        "defects_rework_p50_slots": round4(percentile(rw, 0.50)),
        "defects_rework_p95_slots": round4(percentile(rw, 0.95)),
        "defects_rework_max_slots": round4(max(rw)),

        "mean_added_peak_vs_stochastic_only_slots": round4(safe_mean(rw) - safe_mean(stoch)),
        "p95_added_peak_vs_stochastic_only_slots": round4(percentile(rw, 0.95) - percentile(stoch, 0.95)),

        "mean_rework_events": round4(safe_mean(events)),
        "p95_rework_events": round4(percentile(events, 0.95)),
        "mean_rework_seconds": round4(safe_mean(seconds)),
        "p95_rework_seconds": round4(percentile(seconds, 0.95)),
        "mean_rework_event_rate_pct": round4(safe_mean(rates)),
    }


# ---------------------------------------------------------------------------
# Case analysis
# ---------------------------------------------------------------------------
def analyse_case(
    scenario: str,
    size: int,
    context: Dict[str, Any],
    cv_by_equipment: Dict[str, float],
    defect_prob_by_equipment: Dict[str, float],
    rework_time_factor_by_equipment: Dict[str, float],
    product_rework_risk_multiplier: Dict[str, float],
    rework_time_cv: float,
    replications: int,
    rng: random.Random,
) -> Dict[str, Any]:
    solver_result = load_solver_sequence_result(scenario, size)
    sequences = extract_sequences(scenario, size)

    assignment = context["assignment"]
    stations = context["stations"]
    task_by_id = context["task_by_id"]
    multipliers = context["multipliers"]
    station_equipment = context["station_equipment"]
    cycle_time = context["cycle_time"]

    deterministic_loads = build_station_product_loads(
        assignment, stations, task_by_id, multipliers
    )

    deterministic_peaks = {
        method: simulate_peak_buffer(
            seq, stations, deterministic_loads, cycle_time
        )["peak_slots"]
        for method, seq in sequences.items()
    }

    stochastic_only_peaks = {method: [] for method in sequences}
    rework_peaks = {method: [] for method in sequences}
    rework_events = {method: [] for method in sequences}
    rework_seconds = {method: [] for method in sequences}
    rework_event_rates = {method: [] for method in sequences}

    for _ in range(replications):
        sampled_durations = sample_task_durations(task_by_id, cv_by_equipment, rng)
        sampled_loads = build_station_product_loads(
            assignment, stations, task_by_id, multipliers, sampled_durations
        )

        for method, seq in sequences.items():
            stoch_only = simulate_peak_buffer(
                sequence=seq,
                stations=stations,
                loads=sampled_loads,
                cycle_time=cycle_time,
            )
            with_rework = simulate_peak_buffer(
                sequence=seq,
                stations=stations,
                loads=sampled_loads,
                cycle_time=cycle_time,
                station_equipment=station_equipment,
                rng=rng,
                defect_prob_by_equipment=defect_prob_by_equipment,
                product_rework_risk_multiplier=product_rework_risk_multiplier,
                rework_time_factor_by_equipment=rework_time_factor_by_equipment,
                rework_time_cv=rework_time_cv,
            )

            stochastic_only_peaks[method].append(stoch_only["peak_slots"])
            rework_peaks[method].append(with_rework["peak_slots"])
            rework_events[method].append(with_rework["total_rework_events"])
            rework_seconds[method].append(with_rework["total_rework_seconds"])
            rework_event_rates[method].append(with_rework["rework_event_rate_pct"])

    methods = {}
    for method in sequences:
        methods[method] = stats_for_method(
            deterministic_peak=deterministic_peaks[method],
            stochastic_only_values=stochastic_only_peaks[method],
            rework_values=rework_peaks[method],
            rework_events=rework_events[method],
            rework_seconds=rework_seconds[method],
            rework_event_rates=rework_event_rates[method],
        )

    naive_mean = methods["Naive"]["defects_rework_mean_slots"]
    naive_p95 = methods["Naive"]["defects_rework_p95_slots"]

    for method, stats in methods.items():
        if method == "Naive":
            stats["mean_saving_vs_naive_pct"] = 0.0
            stats["p95_saving_vs_naive_pct"] = 0.0
        else:
            stats["mean_saving_vs_naive_pct"] = (
                round4((1.0 - stats["defects_rework_mean_slots"] / naive_mean) * 100.0)
                if naive_mean else None
            )
            stats["p95_saving_vs_naive_pct"] = (
                round4((1.0 - stats["defects_rework_p95_slots"] / naive_p95) * 100.0)
                if naive_p95 else None
            )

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
            "Interpret according to solver status."
        ),
        "methods": methods,
    }


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
def validate_zero_noise(context: Dict[str, Any], cases: Sequence[Tuple[str, int]]) -> None:
    """
    With CV = 0 and defect probabilities = 0, the simulation must reproduce
    deterministic peak buffer values.
    """
    print("VALIDATION: CV = 0 and defect probabilities = 0 must reproduce deterministic peak buffer values.")

    zero_cv = {"A": 0.0, "B": 0.0, "C": 0.0}
    zero_defects = {"A": 0.0, "B": 0.0, "C": 0.0}
    rng = random.Random(DEFAULT_SEED)
    all_ok = True

    for scenario, size in cases:
        result = analyse_case(
            scenario=scenario,
            size=size,
            context=context,
            cv_by_equipment=zero_cv,
            defect_prob_by_equipment=zero_defects,
            rework_time_factor_by_equipment=DEFAULT_REWORK_TIME_FACTOR_BY_EQUIPMENT,
            product_rework_risk_multiplier=DEFAULT_PRODUCT_REWORK_RISK_MULTIPLIER,
            rework_time_cv=DEFAULT_REWORK_TIME_CV,
            replications=3,
            rng=rng,
        )
        for method, stats in result["methods"].items():
            det = float(stats["deterministic_peak_slots"])
            mean_rw = float(stats["defects_rework_mean_slots"])
            max_rw = float(stats["defects_rework_max_slots"])
            ok = abs(det - mean_rw) < 1e-9 and abs(det - max_rw) < 1e-9
            all_ok = all_ok and ok
            flag = "OK" if ok else "FAIL"
            print(f"  {scenario}/{size:<3} {method:<12} det={det:>8.4f} zero_noise_mean={mean_rw:>8.4f} zero_noise_max={max_rw:>8.4f} [{flag}]")

    if not all_ok:
        raise SystemExit("Validation failed: zero-noise simulation did not reproduce deterministic peaks. Aborting.")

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
    """
    Create one report-friendly chart:
    p95 peak buffer pressure under stochastic task times + defects/rework.
    """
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
            heights.append(float(match["defects_rework_p95_slots"]))

        positions = x + (idx - 1) * width
        label = "Goal Chasing" if method == "GoalChasing" else method
        bars = ax.bar(positions, heights, width, label=label)
        for bar, value in zip(bars, heights):
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                value + 0.4,
                f"{value:.1f}",
                ha="center",
                fontsize=9,
            )

    ax.set_xticks(x)
    ax.set_xticklabels([s.capitalize() for s in scenarios])
    ax.set_ylabel("p95 peak buffer pressure (slots)")
    ax.set_title("Chart 13 — Defects/rework robustness extension")
    ax.text(
        0.01,
        0.98,
        f"Monte Carlo replications: {replications}. Includes random task times and synthetic defect/rework events.",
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
    print(
        f"  {'Method':<13} {'Det.':>8} {'StochMean':>10} {'ReworkMean':>11} "
        f"{'Rework p95':>11} {'Events':>8} {'Mean save':>10}"
    )
    for method in ["Naive", "GoalChasing", "Selected"]:
        stats = case["methods"][method]
        label = "GoalChasing" if method == "GoalChasing" else method
        print(
            f"  {label:<13} "
            f"{stats['deterministic_peak_slots']:>8.3f} "
            f"{stats['stochastic_only_mean_slots']:>10.3f} "
            f"{stats['defects_rework_mean_slots']:>11.3f} "
            f"{stats['defects_rework_p95_slots']:>11.3f} "
            f"{stats['mean_rework_events']:>8.2f} "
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
    try:
        size = int(size_text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Order size must be an integer.") from exc
    if scenario not in {"balanced", "imbalanced", "stressed"}:
        raise argparse.ArgumentTypeError("Scenario must be balanced, imbalanced, or stressed.")
    return scenario, size


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Defects/rework robustness extension.")
    parser.add_argument("--replications", type=int, default=DEFAULT_REPLICATIONS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--cases", nargs="*", type=parse_case, default=DEFAULT_CASES)
    parser.add_argument("--rework-time-cv", type=float, default=DEFAULT_REWORK_TIME_CV)
    parser.add_argument("--skip-validation", action="store_true")
    return parser


def main() -> None:
    args = build_arg_parser().parse_args()

    if args.replications <= 0:
        raise SystemExit("--replications must be positive.")

    context = build_context()
    rng = random.Random(args.seed)

    print("=" * 78)
    print(" DEFECTS / REWORK ROBUSTNESS EXTENSION")
    print("=" * 78)
    print(f"Project root       : {SCRIPT_DIR}")
    print(f"Results folder     : {RESULTS_DIR}")
    print(f"Figures folder     : {FIG_DIR}")
    print(f"Fixed line         : medium solver line")
    print(f"Stations used      : {context['workstations_used']}")
    print(f"Cycle time         : {context['cycle_time']:.0f}s")
    print(f"Replications       : {args.replications}")
    print(f"Seed               : {args.seed}")
    print(f"Cases              : {args.cases}")
    print(f"Task-time CV       : {DEFAULT_CV_BY_EQUIPMENT}")
    print(f"Defect probabilities by equipment: {DEFAULT_DEFECT_PROB_BY_EQUIPMENT}")
    print(f"Rework time factor by equipment  : {DEFAULT_REWORK_TIME_FACTOR_BY_EQUIPMENT}")
    print(f"Rework time CV     : {args.rework_time_cv}")
    print("=" * 78)
    print()

    if not args.skip_validation:
        validate_zero_noise(context, args.cases)

    cases = []
    for scenario, size in args.cases:
        case = analyse_case(
            scenario=scenario,
            size=size,
            context=context,
            cv_by_equipment=DEFAULT_CV_BY_EQUIPMENT,
            defect_prob_by_equipment=DEFAULT_DEFECT_PROB_BY_EQUIPMENT,
            rework_time_factor_by_equipment=DEFAULT_REWORK_TIME_FACTOR_BY_EQUIPMENT,
            product_rework_risk_multiplier=DEFAULT_PRODUCT_REWORK_RISK_MULTIPLIER,
            rework_time_cv=float(args.rework_time_cv),
            replications=int(args.replications),
            rng=rng,
        )
        cases.append(case)
        print_case_table(case)

    results = {
        "experiment": "defects_rework_robustness",
        "interpretation": (
            "Stochastic simulation of random processing-time variation plus synthetic "
            "defect/rework events. This is a realism extension and not a proof of "
            "stochastic optimality."
        ),
        "replications": int(args.replications),
        "seed": int(args.seed),
        "fixed_line": {
            "part1_instance": "medium",
            "part1_method": "solver",
            "solver_status": context["line_status"],
            "workstations_used": context["workstations_used"],
            "cycle_time": context["cycle_time"],
        },
        "assumptions": {
            "task_time_distribution": "lognormal with deterministic task time as mean",
            "cv_by_equipment": DEFAULT_CV_BY_EQUIPMENT,
            "defect_probability_by_equipment": DEFAULT_DEFECT_PROB_BY_EQUIPMENT,
            "rework_time_factor_by_equipment": DEFAULT_REWORK_TIME_FACTOR_BY_EQUIPMENT,
            "rework_time_distribution": "lognormal with mean = station load × rework time factor",
            "rework_time_cv": float(args.rework_time_cv),
            "product_rework_risk_multiplier": DEFAULT_PRODUCT_REWORK_RISK_MULTIPLIER,
            "calibration_note": (
                "Defect probabilities and rework-time factors are synthetic assumptions. "
                "For industrial use, calibrate them with quality logs, rework records, "
                "inspection outcomes, and measured rework times."
            ),
        },
        "cases": cases,
    }

    rows = flatten_summary(results)

    json_path = RESULTS_DIR / "defects_rework_analysis.json"
    csv_path = RESULTS_DIR / "defects_rework_summary.csv"
    chart_path = FIG_DIR / "chart13_defects_rework_robustness.png"

    json_path.parent.mkdir(parents=True, exist_ok=True)
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

    write_summary_csv(rows, csv_path)
    make_chart(rows, chart_path, int(args.replications))

    print("=" * 78)
    print("DEFECTS / REWORK EXTENSION COMPLETE")
    print("=" * 78)
    print(f"Saved JSON summary : {json_path}")
    print(f"Saved CSV summary  : {csv_path}")
    print(f"Saved chart        : {chart_path}")
    print()
    print("Academic conclusion:")
    print("  The stochastic model now includes task-time variation plus random defects/rework.")
    print("  Defects/rework increase buffer risk and show why real defect logs and rework")
    print("  times are needed for industrial calibration.")
    print("=" * 78)


if __name__ == "__main__":
    main()
