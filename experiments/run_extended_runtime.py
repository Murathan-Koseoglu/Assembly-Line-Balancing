"""
Extended-runtime run (default 8 h) for one hard Part I instance.

    python experiments/run_extended_runtime.py large 28800

Purpose:
- Run only one Part I instance, usually large first.
- Store the 8-hour result in results/extended_runtime/.
- Restore the normal 600-second results/solver_<instance>.json afterward.
- Keep the main project benchmark clean.
"""

import json
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path


VALID_INSTANCES = {"large", "xlarge"}


def load_json(path: Path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def main():
    root = Path(__file__).resolve().parents[1]

    instance = sys.argv[1] if len(sys.argv) >= 2 else "large"
    time_limit = int(sys.argv[2]) if len(sys.argv) >= 3 else 28800

    if instance not in VALID_INSTANCES:
        raise SystemExit(f"Allowed instances are: {sorted(VALID_INSTANCES)}")

    results_dir = root / "results"

    results_8h_dir = results_dir / "extended_runtime"
    logs_8h_dir = root / "logs_extended_runtime"
    results_8h_dir.mkdir(exist_ok=True)
    logs_8h_dir.mkdir(exist_ok=True)

    normal_result = results_dir / f"solver_{instance}.json"
    baseline_600s = results_8h_dir / f"solver_{instance}_600s.json"
    output_8h = results_8h_dir / f"solver_{instance}_8h.json"

    if not normal_result.exists():
        raise SystemExit(f"Missing normal result file: {normal_result}")

    if not baseline_600s.exists():
        print(f"600-second baseline not found. Creating it from {normal_result}")
        shutil.copy2(normal_result, baseline_600s)

    solver_dir = root / "solver"
    sys.path.insert(0, str(solver_dir))

    # The solver prints box-drawing characters; without UTF-8 a Windows console
    # crashes after the solve and the 8-hour result is lost.
    sys.stdout.reconfigure(encoding="utf-8")

    from milp_model import solve_albp

    print("=" * 70)
    print("SAFE PART I 8-HOUR SINGLE-INSTANCE RUN")
    print("=" * 70)
    print(f"Instance        : {instance}")
    print(f"Time limit      : {time_limit} seconds")
    print(f"Normal result   : {normal_result}")
    print(f"600s baseline   : {baseline_600s}")
    print(f"8h output       : {output_8h}")
    print("=" * 70)

    started_at = datetime.now().isoformat(timespec="seconds")
    wall_start = time.time()

    try:
        solve_albp(instance, time_limit_seconds=time_limit)
    except Exception:
        print("\nERROR during solve. Restoring normal 600-second result.")
        shutil.copy2(baseline_600s, normal_result)
        raise

    wall_runtime = time.time() - wall_start
    finished_at = datetime.now().isoformat(timespec="seconds")

    # solve_albp writes to the normal results/solver_<instance>.json.
    # Copy that result to the experiment folder.
    if not normal_result.exists():
        raise SystemExit(f"Expected solver output was not created: {normal_result}")

    shutil.copy2(normal_result, output_8h)

    data = load_json(output_8h)
    data["experiment_label"] = "8h_runtime_comparison"
    data["experiment_instance"] = instance
    data["experiment_time_limit_seconds"] = time_limit
    data["experiment_started_at"] = started_at
    data["experiment_finished_at"] = finished_at
    data["experiment_wallclock_seconds"] = round(wall_runtime, 4)
    data["baseline_600s_file"] = baseline_600s.name
    data["normal_results_restored_from_600s_baseline"] = True
    save_json(output_8h, data)

    # Restore the normal 600-second benchmark result.
    shutil.copy2(baseline_600s, normal_result)

    print("\n" + "=" * 70)
    print("8-HOUR EXPERIMENT FINISHED")
    print("=" * 70)
    print(f"Instance          : {instance}")
    print(f"Solver status     : {data.get('status')}")
    print(f"Stations/incumbent: {data.get('workstations_used')}")
    print(f"Runtime seconds   : {data.get('runtime_seconds')}")
    print(f"MIP gap percent   : {data.get('mip_gap_percent')}")
    print(f"8h result saved   : {output_8h}")
    print(f"Normal result restored from: {baseline_600s}")
    print("=" * 70)


if __name__ == "__main__":
    main()
