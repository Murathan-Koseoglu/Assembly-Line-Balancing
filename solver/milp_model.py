import json
import time
import os
from pathlib import Path
from typing import Any, Dict, Iterable, Optional, Tuple

import pulp


def load_instance(instance_name):
    """Load one generated ALBP instance from the project data folder."""
    script_dir = os.path.dirname(os.path.abspath(__file__))
    data_dir = os.path.join(script_dir, "..", "data")
    filepath = os.path.join(data_dir, f"instance_{instance_name}.json")
    with open(filepath, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def _normalize_warm_start_assignment(warm_start_assignment: Optional[Any]) -> Dict[str, int]:
    """
    Convert supported warm-start assignment formats into {task_id: station_id}.

    Supported input formats:
    1) RPW/MILP result assignment: {"1": ["T001", "T002"], "4": ["T003"]}
    2) Direct task map: {"T001": 1, "T002": 1, "T003": 4}
    3) Full result JSON: {"assignment": {"1": ["T001"]}, ...}

    Station IDs are returned as 1-based integers to match the MILP candidate stations.
    """
    if not warm_start_assignment:
        return {}

    if isinstance(warm_start_assignment, dict) and "assignment" in warm_start_assignment:
        warm_start_assignment = warm_start_assignment.get("assignment")

    if not isinstance(warm_start_assignment, dict):
        return {}

    task_to_station: Dict[str, int] = {}

    # Format 1: station -> list[tasks]
    if any(isinstance(v, list) for v in warm_start_assignment.values()):
        for station_key, task_list in warm_start_assignment.items():
            try:
                station_id = int(station_key)
            except Exception:
                continue
            if not isinstance(task_list, list):
                continue
            for task_id in task_list:
                task_to_station[str(task_id)] = station_id
        return task_to_station

    # Format 2: task -> station
    for task_id, station_value in warm_start_assignment.items():
        try:
            task_to_station[str(task_id)] = int(station_value)
        except Exception:
            continue
    return task_to_station


def _coerce_task_ids_to_instance_types(task_to_station: Dict[Any, int], task_ids: Iterable[Any]) -> Tuple[Dict[Any, int], list]:
    """
    Convert task IDs from warm-start input to the exact task-id type used by the instance.

    Why this is needed:
    - JSON object keys are always strings, so an RPW assignment saved/loaded from JSON may contain "1".
    - The generated instance may use integer task IDs such as 1.
    - PuLP variables use the instance task IDs exactly, so "1" and 1 are different Python keys.

    The returned dictionary uses the native task IDs from the instance.
    """
    native_by_string = {str(task_id): task_id for task_id in task_ids}
    coerced: Dict[Any, int] = {}
    unknown = []

    for task_id, station in task_to_station.items():
        key = str(task_id)
        if key in native_by_string:
            coerced[native_by_string[key]] = int(station)
        else:
            unknown.append(task_id)

    return coerced, unknown


def _validate_task_to_station(
    task_to_station: Dict[Any, int],
    task_ids: Iterable[Any],
    stations: Iterable[int],
    duration: Dict[Any, float],
    equipment: Dict[Any, str],
    station_equipment: Dict[int, str],
    ergo: Dict[Any, float],
    max_ergo: float,
    max_tasks: int,
    skill_req: Dict[Any, int],
    station_skill: Dict[int, int],
    precedence: Iterable[Dict[str, Any]],
    cycle_time: float,
) -> Tuple[bool, list]:
    """Check whether the proposed MIP start satisfies the implemented Part I constraints."""
    task_ids = list(task_ids)
    stations = set(stations)
    violations = []

    missing = [task_id for task_id in task_ids if task_id not in task_to_station]
    extra = [task_id for task_id in task_to_station if task_id not in set(task_ids)]
    if missing:
        violations.append(f"Missing tasks in warm start: {missing[:10]}")
    if extra:
        violations.append(f"Unknown tasks in warm start: {extra[:10]}")

    station_to_tasks: Dict[int, list] = {}
    for task_id in task_ids:
        station = task_to_station.get(task_id)
        if station is None:
            continue
        if station not in stations:
            violations.append(f"Task {task_id} assigned to invalid station {station}")
            continue
        station_to_tasks.setdefault(station, []).append(task_id)

    for station, assigned_tasks in station_to_tasks.items():
        load = sum(duration[t] for t in assigned_tasks)
        ergo_load = sum(ergo[t] for t in assigned_tasks)
        if load > cycle_time + 1e-9:
            violations.append(f"Station {station}: load {load} > CT {cycle_time}")
        if ergo_load > max_ergo + 1e-9:
            violations.append(f"Station {station}: ergonomic load {ergo_load} > max {max_ergo}")
        if len(assigned_tasks) > max_tasks:
            violations.append(f"Station {station}: {len(assigned_tasks)} tasks > max {max_tasks}")
        for task_id in assigned_tasks:
            if equipment[task_id] != station_equipment[station]:
                violations.append(
                    f"Task {task_id}: equipment {equipment[task_id]} incompatible with station {station} ({station_equipment[station]})"
                )
            if skill_req[task_id] > station_skill[station]:
                violations.append(
                    f"Task {task_id}: skill {skill_req[task_id]} exceeds station {station} skill {station_skill[station]}"
                )

    for edge in precedence:
        pred = edge["predecessor_id"]
        succ = edge["successor_id"]
        pred_station = task_to_station.get(pred)
        succ_station = task_to_station.get(succ)
        if pred_station is not None and succ_station is not None and pred_station > succ_station:
            violations.append(f"Precedence violated: {pred} at {pred_station} after {succ} at {succ_station}")

    return len(violations) == 0, violations


def _apply_mip_start(x, y, task_ids, stations, task_to_station: Dict[Any, int]) -> None:
    """
    Apply initial values to PuLP decision variables.

    Important: this does NOT fix variables. CBC may improve or discard the start.
    """
    used_stations = set(task_to_station.values())

    for task_id in task_ids:
        assigned_station = task_to_station.get(task_id)
        for station in stations:
            x[(task_id, station)].setInitialValue(1 if station == assigned_station else 0)

    for station in stations:
        y[station].setInitialValue(1 if station in used_stations else 0)


def solve_albp(
    instance_name,
    time_limit_seconds=600,
    warm_start_assignment=None,
    warm_start_source=None,
    output_dir=None,
    output_filename=None,
    log_path=None,
    msg=1,
):
    """
    Solve the Part I assembly-line balancing MILP.

    Optional warm-start behavior:
    - Pass warm_start_assignment from RPW as either {station: [tasks]} or {task: station}.
    - The assignment is validated against the implemented MILP constraints.
    - If feasible, PuLP setInitialValue(...) is used and CBC is called with warmStart=True.
    - Variables are NOT fixed, so CBC can improve the heuristic solution.
    """

    print(f"\n{'='*60}")
    print(f"  MILP SOLVER — Instance: {instance_name.upper()}")
    print(f"{'='*60}")

    data = load_instance(instance_name)
    tasks = data["tasks"]
    precedence = data["precedence"]
    CT = data["cycle_time"]
    MAX_ERGO = data["max_ergonomic_load"]
    N = data["num_tasks"]
    M = N

    task_ids = [t["task_id"] for t in tasks]
    duration = {t["task_id"]: t["duration_sec"] for t in tasks}
    equipment = {t["task_id"]: t["equipment_type"] for t in tasks}
    ergo = {t["task_id"]: t["ergonomic_load"] for t in tasks}

    eq_cycle = ["A", "B", "C"]
    station_equipment = {k + 1: eq_cycle[k % 3] for k in range(M)}
    stations = list(range(1, M + 1))

    print(f"  Tasks           : {N}")
    print(f"  Precedence edges: {len(precedence)}")
    print(f"  Cycle time      : {CT}s")
    print(f"  Workstation UB  : {M}")
    print(f"  Time limit      : {time_limit_seconds}s")

    model = pulp.LpProblem("Assembly_Line_Balancing", pulp.LpMinimize)

    x = {
        (i, k): pulp.LpVariable(f"x_{i}_{k}", cat="Binary")
        for i in task_ids
        for k in stations
    }
    y = {
        k: pulp.LpVariable(f"y_{k}", cat="Binary")
        for k in stations
    }

    # Objective
    model += pulp.lpSum(y[k] for k in stations), "Minimize_Workstations"

    # Constraint 1: Each task assigned to exactly one workstation
    for i in task_ids:
        model += pulp.lpSum(x[i, k] for k in stations) == 1, f"Assign_{i}"

    # Constraint 2: Cycle time
    for k in stations:
        model += (
            pulp.lpSum(duration[i] * x[i, k] for i in task_ids) <= CT * y[k],
            f"CycleTime_{k}"
        )

    # Constraint 3: Precedence
    for edge in precedence:
        pred = edge["predecessor_id"]
        succ = edge["successor_id"]
        model += (
            pulp.lpSum(k * x[pred, k] for k in stations) <=
            pulp.lpSum(k * x[succ, k] for k in stations),
            f"Prec_{pred}_{succ}"
        )

    # Constraint 4: Equipment compatibility
    for i in task_ids:
        for k in stations:
            if equipment[i] != station_equipment[k]:
                model += x[i, k] == 0, f"Equip_{i}_{k}"

    # Constraint 5: Ergonomic load
    for k in stations:
        model += (
            pulp.lpSum(ergo[i] * x[i, k] for i in task_ids) <= MAX_ERGO * y[k],
            f"Ergo_{k}"
        )

    # Constraint 6: Workstation activation
    for i in task_ids:
        for k in stations:
            model += x[i, k] <= y[k], f"Act_{i}_{k}"

    # Constraint 7: Maximum tasks per workstation
    MAX_TASKS = data.get("max_tasks_per_station", 999)
    for k in stations:
        model += (
            pulp.lpSum(x[i, k] for i in task_ids) <= MAX_TASKS * y[k],
            f"MaxTasks_{k}"
        )

    # Constraint 8: Skill compatibility
    skill_cycle = [1, 2, 1]  # A=Skill1, B=Skill2, C=Skill1
    station_skill = {k + 1: skill_cycle[k % 3] for k in range(M)}
    skill_req = {t["task_id"]: t["skill_required"] for t in tasks}
    for i in task_ids:
        for k in stations:
            if skill_req[i] > station_skill[k]:
                model += x[i, k] == 0, f"Skill_{i}_{k}"

    num_vars = len(model.variables())
    num_constraints = len(model.constraints)
    print(f"  Variables       : {num_vars}")
    print(f"  Constraints     : {num_constraints}")

    # ── Optional RPW MIP-start / warm-start logic ────────────────────────────
    warm_start_task_to_station_raw = _normalize_warm_start_assignment(warm_start_assignment)
    warm_start_task_to_station, warm_start_unknown_task_ids = _coerce_task_ids_to_instance_types(
        warm_start_task_to_station_raw,
        task_ids,
    )
    warm_start_requested = bool(warm_start_task_to_station_raw)
    warm_start_used = False
    warm_start_feasible = False
    warm_start_violations = []
    warm_start_workstations = None

    if warm_start_requested:
        warm_start_feasible, warm_start_violations = _validate_task_to_station(
            warm_start_task_to_station,
            task_ids,
            stations,
            duration,
            equipment,
            station_equipment,
            ergo,
            MAX_ERGO,
            MAX_TASKS,
            skill_req,
            station_skill,
            precedence,
            CT,
        )
        if warm_start_unknown_task_ids:
            warm_start_violations.append(f"Unknown tasks in warm start after task-id coercion: {warm_start_unknown_task_ids[:10]}")
            warm_start_feasible = False
        if warm_start_feasible:
            _apply_mip_start(x, y, task_ids, stations, warm_start_task_to_station)
            warm_start_used = True
            warm_start_workstations = len(set(warm_start_task_to_station.values()))
            print(
                f"  Warm start      : loaded from {warm_start_source or 'provided assignment'} "
                f"({warm_start_workstations} active stations)"
            )
            print("                    Variables received initial values; they are NOT fixed.")
        else:
            print("  Warm start      : requested but not used because validation failed.")
            for violation in warm_start_violations[:8]:
                print(f"                    - {violation}")
    else:
        print("  Warm start      : none")

    solver_kwargs = {
        "timeLimit": time_limit_seconds,
        "msg": msg,
        "gapRel": 0.0,
        "warmStart": warm_start_used,
    }

    # PuLP/CBC on Windows requires keepFiles=True for warm starts,
    # because the .mst start file must be written and kept for CBC to read.
    # This does not fix variables; it only lets CBC load the initial incumbent.
    if warm_start_used:
        solver_kwargs["keepFiles"] = True

    if log_path:
        log_path = Path(log_path)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        solver_kwargs["logPath"] = str(log_path)
        # When logPath is used, PuLP/CBC writes solver details there; keep console cleaner.
        solver_kwargs["msg"] = 0

    solver = pulp.PULP_CBC_CMD(**solver_kwargs)

    print(f"\n  Solving...")
    start_time = time.time()
    model.solve(solver)
    runtime = time.time() - start_time

    status = pulp.LpStatus[model.status]
    obj_value = pulp.value(model.objective)

    # Fix status label FIRST based on runtime
    if runtime >= time_limit_seconds * 0.95:
        status = "Time Limit"

    # MIP gap reporting
    # For optimal runs, gap is 0.0.
    # For time-limit runs, report a gap only if CBC/PuLP exposes a reliable best bound.
    # Do NOT use hardcoded lower bounds.
    best_bound = None
    mip_gap = None
    mip_gap_note = ""

    try:
        # Some PuLP/CBC configurations do not expose this attribute reliably.
        best_bound = model.solverModel.bestBound
        if best_bound is not None:
            try:
                best_bound = float(best_bound)
            except Exception:
                best_bound = None

        if best_bound is not None and obj_value and abs(obj_value) > 1e-9:
            mip_gap = abs(obj_value - best_bound) / abs(obj_value) * 100
            mip_gap_note = "Gap computed from CBC best bound exposed through PuLP."
    except Exception:
        best_bound = None

    if status == "Optimal":
        mip_gap = 0.0
        mip_gap_note = "Optimal solution proven by CBC."
    elif status == "Time Limit" and mip_gap is None:
        mip_gap_note = (
            "CBC reached the time limit; PuLP did not expose a reliable best bound, "
            "so the MIP gap is reported as n/a."
        )

    # Set Feasible status if a reliable non-time-limit gap exists.
    if status != "Time Limit" and mip_gap is not None and mip_gap > 0.5:
        status = "Feasible (gap)"

    assignment = {}
    for k in stations:
        assigned = [i for i in task_ids if pulp.value(x[i, k]) and pulp.value(x[i, k]) > 0.5]
        if assigned:
            assignment[k] = assigned

    workstations_used = int(round(obj_value)) if obj_value else None

    workload = {}
    for k, task_list in assignment.items():
        workload[k] = sum(duration[i] for i in task_list)

    print(f"\n  ── RESULTS ──────────────────────────────────────")
    print(f"  Status          : {status}")
    print(f"  Workstations    : {workstations_used}")
    print(f"  Runtime         : {runtime:.2f}s")
    gap_display = f"{mip_gap:.2f}%" if mip_gap is not None else "n/a"
    print(f"  MIP Gap         : {gap_display}")
    print(f"  Objective value : {obj_value}")
    if warm_start_requested:
        print(f"  Warm start used : {'YES' if warm_start_used else 'NO'}")

    if assignment:
        print(f"\n  ── ASSIGNMENT ───────────────────────────────────")
        for k in sorted(assignment.keys()):
            task_list = assignment[k]
            load = workload[k]
            util = load / CT * 100
            eq = station_equipment[k]
            print(f"  Station {k:>2} (Eq:{eq}) | "
                  f"Load: {load:>3}s/{CT}s ({util:>5.1f}%) | "
                  f"Tasks: {task_list}")

    results = {
        "instance_name": instance_name,
        "method": "MILP_CBC",
        "status": status,
        "workstations_used": workstations_used,
        "objective_value": obj_value,
        "runtime_seconds": round(runtime, 4),
        "best_bound": best_bound,
        "mip_gap_percent": round(mip_gap, 4) if mip_gap is not None else None,
        "mip_gap_note": mip_gap_note,
        "num_variables": num_vars,
        "num_constraints": num_constraints,
        "cycle_time": CT,
        "assignment": {str(k): v for k, v in assignment.items()},
        "workload_per_station": {str(k): v for k, v in workload.items()},
        "warm_start_requested": warm_start_requested,
        "warm_start_used": warm_start_used,
        "warm_start_source": warm_start_source,
        "warm_start_feasible": warm_start_feasible,
        "warm_start_workstations": warm_start_workstations,
        "warm_start_raw_task_count": len(warm_start_task_to_station_raw),
        "warm_start_coerced_task_count": len(warm_start_task_to_station),
        "warm_start_unknown_task_ids": [str(t) for t in warm_start_unknown_task_ids[:25]],
        "warm_start_violations": warm_start_violations[:25],
        "warm_start_note": (
            "Heuristic assignment was passed to CBC as a MIP start using setInitialValue; variables were not fixed."
            if warm_start_used else
            "No feasible warm start was passed to CBC."
        ),
    }

    script_dir = os.path.dirname(os.path.abspath(__file__))
    if output_dir is None:
        results_dir = os.path.join(script_dir, "..", "results")
    else:
        results_dir = str(output_dir)
    os.makedirs(results_dir, exist_ok=True)

    if output_filename is None:
        output_filename = f"solver_{instance_name}.json"
    out_path = os.path.join(results_dir, output_filename)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"\n  Saved → {out_path}")

    return results


if __name__ == "__main__":
    all_results = {}
    for instance in ["small", "medium", "large", "xlarge"]:
        result = solve_albp(instance, time_limit_seconds=600)
        all_results[instance] = result

    print(f"\n{'='*60}")
    print(f"  FINAL COMPARISON TABLE")
    print(f"{'='*60}")
    print(f"  {'Instance':<10} {'Status':<12} {'Stations':<10} "
          f"{'Runtime(s)':<12} {'Gap%':<8}")
    print(f"  {'-'*52}")
    for name, r in all_results.items():
        gap_value = r.get("mip_gap_percent")
        gap_text = f"{gap_value:.2f}" if gap_value is not None else "n/a"
        print(f"  {name:<10} {r['status']:<12} "
              f"{str(r['workstations_used']):<10} "
              f"{r['runtime_seconds']:<12.2f} "
              f"{gap_text:<8}")

    print(f"\nAll solver runs complete!")
