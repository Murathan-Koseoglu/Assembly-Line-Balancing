"""
run_warm_start_experiment.py

Part I RPW-to-MILP MIP-start experiment.

Purpose
-------
This script tests the professor's suggestion:
use the RPW heuristic line-balancing solution as a feasible MIP start for the
Part I MILP/CBC solver.

It compares two modes under the same time limit:
1. cold_start: CBC starts without a heuristic incumbent.
2. rpw_warm_start: CBC receives the RPW assignment via PuLP setInitialValue(...)
   and warmStart=True.

Important academic reporting note:
The RPW assignment is NOT fixed. CBC can improve it. A time-limit solution is
still reported as a feasible incumbent, not as a proven optimum.

Outputs
-------
results_warm_start/
  heuristic_<instance>_rpw.json
  solver_<instance>_cold_start.json
  solver_<instance>_rpw_warm_start.json
  warm_start_comparison.json
  warm_start_comparison.csv

logs_warm_start/
  cbc_<instance>_cold_start.log
  cbc_<instance>_rpw_warm_start.log
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


DEFAULT_INSTANCES = ["small", "medium", "large", "xlarge"]


def configure_utf8_console() -> None:
    """Avoid Windows Unicode print crashes when solver files print box-drawing text."""
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def load_json(path: Path) -> Any:
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def resolve_project_dirs(root: Path) -> Dict[str, Path]:
    results_dir = root / "Results"
    if not results_dir.exists():
        results_dir = root / "results"

    return {
        "root": root,
        "solver": root / "solver",
        "heuristic": root / "Heuristic" if (root / "Heuristic").exists() else root / "heuristic",
        "results": results_dir,
        "results_warm_start": root / "results_warm_start",
        "logs_warm_start": root / "logs_warm_start",
    }


def summarize_result(instance: str, mode: str, time_limit: int, result: Dict[str, Any], output_json: Path, log_file: Path) -> Dict[str, Any]:
    return {
        "instance": instance,
        "mode": mode,
        "time_limit_seconds": time_limit,
        "solver_status": result.get("status"),
        "workstations_used": result.get("workstations_used"),
        "objective_value": result.get("objective_value"),
        "runtime_seconds": result.get("runtime_seconds"),
        "best_bound": result.get("best_bound"),
        "mip_gap_percent": result.get("mip_gap_percent"),
        "mip_gap_note": result.get("mip_gap_note"),
        "warm_start_requested": result.get("warm_start_requested", False),
        "warm_start_used": result.get("warm_start_used", False),
        "warm_start_source": result.get("warm_start_source"),
        "warm_start_feasible": result.get("warm_start_feasible", False),
        "warm_start_workstations": result.get("warm_start_workstations"),
        "num_variables": result.get("num_variables"),
        "num_constraints": result.get("num_constraints"),
        "output_json": str(output_json.as_posix()),
        "log_file": str(log_file.as_posix()),
    }


def save_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        return
    fieldnames = list(rows[0].keys())
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def add_pairwise_comparison(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Add cold-vs-warm comparison fields to each row when both modes exist."""
    by_instance: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for row in rows:
        by_instance.setdefault(row["instance"], {})[row["mode"]] = row

    enriched = []
    for row in rows:
        inst_rows = by_instance.get(row["instance"], {})
        cold = inst_rows.get("cold_start")
        warm = inst_rows.get("rpw_warm_start")

        row = dict(row)
        row["station_change_vs_cold"] = None
        row["runtime_change_seconds_vs_cold"] = None
        row["runtime_change_percent_vs_cold"] = None

        if row["mode"] == "rpw_warm_start" and cold and warm:
            try:
                row["station_change_vs_cold"] = float(warm["workstations_used"]) - float(cold["workstations_used"])
            except Exception:
                pass
            try:
                cold_time = float(cold["runtime_seconds"])
                warm_time = float(warm["runtime_seconds"])
                row["runtime_change_seconds_vs_cold"] = round(warm_time - cold_time, 4)
                if cold_time > 0:
                    row["runtime_change_percent_vs_cold"] = round((warm_time - cold_time) / cold_time * 100, 2)
            except Exception:
                pass

        enriched.append(row)

    return enriched


def main() -> None:
    configure_utf8_console()

    parser = argparse.ArgumentParser(description="Run RPW MIP-start experiment for Part I ALBP.")
    parser.add_argument(
        "instances",
        nargs="*",
        default=DEFAULT_INSTANCES,
        help="Instances to run. Default: small medium large xlarge",
    )
    parser.add_argument(
        "--time-limit",
        type=int,
        default=600,
        help="CBC time limit in seconds for each cold/warm run. Default: 600",
    )
    parser.add_argument(
        "--skip-cold",
        action="store_true",
        help="Only run RPW warm-start mode. Useful if cold-start results already exist.",
    )
    parser.add_argument(
        "--skip-existing",
        action="store_true",
        help="Do not rerun a mode if its output JSON already exists.",
    )
    args = parser.parse_args()

    root = Path(__file__).resolve().parent
    dirs = resolve_project_dirs(root)
    dirs["results_warm_start"].mkdir(exist_ok=True)
    dirs["logs_warm_start"].mkdir(exist_ok=True)

    sys.path.insert(0, str(dirs["solver"]))
    sys.path.insert(0, str(dirs["heuristic"]))

    from milp_model import solve_albp
    from rpw_heuristic import run_rpw

    print("=" * 78)
    print("  RPW MIP-START / WARM-START EXPERIMENT")
    print("=" * 78)
    print(f"  Project root       : {root}")
    print(f"  Instances          : {args.instances}")
    print(f"  Time limit per run : {args.time_limit} seconds")
    print(f"  Results folder     : {dirs['results_warm_start']}")
    print(f"  Logs folder        : {dirs['logs_warm_start']}")
    print("=" * 78)

    summary_rows: List[Dict[str, Any]] = []
    experiment_started = datetime.now().isoformat(timespec="seconds")

    for instance in args.instances:
        print("\n" + "=" * 78)
        print(f"  INSTANCE: {instance.upper()}")
        print("=" * 78)

        # Step 1: Run RPW to get a feasible heuristic assignment.
        print("\n  Step 1: Running RPW heuristic to obtain starting solution...")
        rpw_result = run_rpw(instance)
        heuristic_output = dirs["results_warm_start"] / f"heuristic_{instance}_rpw.json"
        save_json(heuristic_output, rpw_result)

        if not rpw_result.get("feasible"):
            print("  WARNING: RPW did not report a feasible solution. Warm start may be rejected.")

        assignment = rpw_result.get("assignment", {})

        # Step 2: Cold start.
        if not args.skip_cold:
            cold_output = dirs["results_warm_start"] / f"solver_{instance}_cold_start.json"
            cold_log = dirs["logs_warm_start"] / f"cbc_{instance}_cold_start.log"

            if args.skip_existing and cold_output.exists():
                print(f"\n  Step 2: Cold start already exists, loading: {cold_output}")
                cold_result = load_json(cold_output)
            else:
                print("\n  Step 2: Solving MILP without warm start (cold start)...")
                cold_result = solve_albp(
                    instance,
                    time_limit_seconds=args.time_limit,
                    output_dir=dirs["results_warm_start"],
                    output_filename=cold_output.name,
                    log_path=cold_log,
                    msg=0,
                )
            summary_rows.append(summarize_result(instance, "cold_start", args.time_limit, cold_result, cold_output, cold_log))

        # Step 3: Warm start.
        warm_output = dirs["results_warm_start"] / f"solver_{instance}_rpw_warm_start.json"
        warm_log = dirs["logs_warm_start"] / f"cbc_{instance}_rpw_warm_start.log"

        if args.skip_existing and warm_output.exists():
            print(f"\n  Step 3: RPW warm start already exists, loading: {warm_output}")
            warm_result = load_json(warm_output)
        else:
            print("\n  Step 3: Solving MILP with RPW assignment as MIP start...")
            warm_result = solve_albp(
                instance,
                time_limit_seconds=args.time_limit,
                warm_start_assignment=assignment,
                warm_start_source="RPW heuristic",
                output_dir=dirs["results_warm_start"],
                output_filename=warm_output.name,
                log_path=warm_log,
                msg=0,
            )
        summary_rows.append(summarize_result(instance, "rpw_warm_start", args.time_limit, warm_result, warm_output, warm_log))

    summary_rows = add_pairwise_comparison(summary_rows)

    experiment = {
        "experiment_name": "rpw_mip_start_experiment",
        "description": (
            "Compares cold-start CBC with CBC initialized from the RPW heuristic assignment "
            "using PuLP setInitialValue and PULP_CBC_CMD(warmStart=True)."
        ),
        "academic_note": (
            "The RPW assignment is a MIP start only. Variables are not fixed. "
            "Time-limit solutions remain feasible incumbents, not proven optima."
        ),
        "started_at": experiment_started,
        "finished_at": datetime.now().isoformat(timespec="seconds"),
        "time_limit_seconds": args.time_limit,
        "instances": args.instances,
        "rows": summary_rows,
    }

    summary_json = dirs["results_warm_start"] / "warm_start_comparison.json"
    summary_csv = dirs["results_warm_start"] / "warm_start_comparison.csv"
    save_json(summary_json, experiment)
    save_csv(summary_csv, summary_rows)

    print("\n" + "=" * 78)
    print("  WARM-START EXPERIMENT SUMMARY")
    print("=" * 78)
    print(f"  Saved JSON summary : {summary_json}")
    print(f"  Saved CSV summary  : {summary_csv}")
    print()
    print(f"  {'Instance':<10} {'Mode':<16} {'Status':<12} {'Stations':<9} {'Runtime(s)':<11} {'Warm?'}")
    print(f"  {'-' * 72}")
    for row in summary_rows:
        print(
            f"  {row['instance']:<10} {row['mode']:<16} {str(row['solver_status']):<12} "
            f"{str(row['workstations_used']):<9} {str(row['runtime_seconds']):<11} "
            f"{str(row['warm_start_used']):<5}"
        )
    print("=" * 78)


if __name__ == "__main__":
    main()
