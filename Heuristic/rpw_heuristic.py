import json
import time
import os

# ─────────────────────────────────────────────────────────────────────────────
# Ranked Positional Weight (RPW) Heuristic for Assembly Line Balancing
# Reference: Helgeson & Birnie (1961)
#
# Constraints enforced:
#   1. Cycle time per station
#   2. Equipment type compatibility
#   3. Ergonomic load limit
#   4. Precedence relationships
#   5. Max tasks per station
#   6. Skill requirement
# ─────────────────────────────────────────────────────────────────────────────

def load_instance(instance_name):
    script_dir = os.path.dirname(os.path.abspath(__file__))
    data_dir   = os.path.join(script_dir, "..", "data")
    filepath   = os.path.join(data_dir, f"instance_{instance_name}.json")
    with open(filepath, "r") as f:
        return json.load(f)


def build_successor_map(task_ids, precedence):
    direct_succ = {i: [] for i in task_ids}
    for edge in precedence:
        direct_succ[edge["predecessor_id"]].append(edge["successor_id"])
    all_successors = {}
    for task in task_ids:
        visited = set()
        stack   = list(direct_succ[task])
        while stack:
            node = stack.pop()
            if node not in visited:
                visited.add(node)
                stack.extend(direct_succ[node])
        all_successors[task] = visited
    return direct_succ, all_successors


def build_predecessor_map(task_ids, precedence):
    direct_pred = {i: [] for i in task_ids}
    for edge in precedence:
        direct_pred[edge["successor_id"]].append(edge["predecessor_id"])
    return direct_pred


def compute_positional_weights(task_ids, duration, all_successors):
    weights = {}
    for i in task_ids:
        succ_time  = sum(duration[s] for s in all_successors[i])
        weights[i] = duration[i] + succ_time
    return weights


def run_rpw(instance_name):

    print(f"\n{'='*60}")
    print(f"  RPW HEURISTIC — Instance: {instance_name.upper()}")
    print(f"{'='*60}")

    data       = load_instance(instance_name)
    tasks      = data["tasks"]
    precedence = data["precedence"]
    CT         = data["cycle_time"]
    MAX_ERGO   = data["max_ergonomic_load"]
    MAX_TASKS  = data.get("max_tasks_per_station", 999)
    N          = data["num_tasks"]

    task_ids  = [t["task_id"] for t in tasks]
    duration  = {t["task_id"]: t["duration_sec"]   for t in tasks}
    equipment = {t["task_id"]: t["equipment_type"] for t in tasks}
    ergo      = {t["task_id"]: t["ergonomic_load"] for t in tasks}
    skill     = {t["task_id"]: t["skill_required"] for t in tasks}

    print(f"  Tasks              : {N}")
    print(f"  Precedence edges   : {len(precedence)}")
    print(f"  Cycle time         : {CT}s")
    print(f"  Max tasks/station  : {MAX_TASKS}")
    print(f"  Max ergonomic load : {MAX_ERGO}")

    # Equipment and skill cycle per station index (0-based)
    eq_cycle    = ["A", "B", "C"]
    skill_cycle = [1, 2, 1]   # A=1, B=2, C=1

    def get_station_equipment(station_idx):
        return eq_cycle[station_idx % 3]

    def get_station_skill(station_idx):
        return skill_cycle[station_idx % 3]

    # Build maps
    direct_succ, all_successors = build_successor_map(task_ids, precedence)
    direct_pred                 = build_predecessor_map(task_ids, precedence)

    # Step 1: Compute positional weights
    weights = compute_positional_weights(task_ids, duration, all_successors)

    # Step 2: Sort by positional weight descending
    sorted_tasks = sorted(task_ids, key=lambda i: weights[i], reverse=True)

    print(f"\n  Top 5 tasks by positional weight:")
    for i in sorted_tasks[:5]:
        print(f"    Task {i:>3} | Weight: {weights[i]:>4}s | "
              f"Duration: {duration[i]:>3}s | "
              f"Equipment: {equipment[i]} | Skill: {skill[i]}")

    # Step 3: Greedy assignment
    start_time = time.time()

    station_list        = []
    assigned_station_of = {}

    def predecessors_satisfied(task_id):
        return all(pred in assigned_station_of
                   for pred in direct_pred[task_id])

    def predecessor_max_station(task_id):
        preds = [assigned_station_of[p]
                 for p in direct_pred[task_id]
                 if p in assigned_station_of]
        return max(preds) if preds else -1

    for task_id in sorted_tasks:

        if not predecessors_satisfied(task_id):
            continue

        min_station = predecessor_max_station(task_id) + 1
        placed      = False

        for s_idx in range(min_station, len(station_list)):
            station = station_list[s_idx]

            # Check equipment
            if get_station_equipment(s_idx) != equipment[task_id]:
                continue

            # Check skill
            if get_station_skill(s_idx) < skill[task_id]:
                continue

            # Check cycle time
            if station["load"] + duration[task_id] > CT:
                continue

            # Check ergonomic load
            if station["ergo"] + ergo[task_id] > MAX_ERGO:
                continue

            # Check max tasks per station
            if len(station["tasks"]) >= MAX_TASKS:
                continue

            # All checks passed
            station["tasks"].append(task_id)
            station["load"]  += duration[task_id]
            station["ergo"]  += ergo[task_id]
            assigned_station_of[task_id] = s_idx
            placed = True
            break

        if not placed:
            new_idx = len(station_list)
            while get_station_equipment(new_idx) != equipment[task_id]:
                station_list.append({"tasks": [], "load": 0, "ergo": 0})
                new_idx = len(station_list)
            station_list.append({
                "tasks": [task_id],
                "load":  duration[task_id],
                "ergo":  ergo[task_id],
            })
            assigned_station_of[task_id] = new_idx

    # Handle unassigned tasks
    unassigned = [t for t in task_ids if t not in assigned_station_of]
    for task_id in unassigned:
        new_idx = len(station_list)
        while get_station_equipment(new_idx) != equipment[task_id]:
            station_list.append({"tasks": [], "load": 0, "ergo": 0})
            new_idx = len(station_list)
        station_list.append({
            "tasks": [task_id],
            "load":  duration[task_id],
            "ergo":  ergo[task_id],
        })
        assigned_station_of[task_id] = new_idx

    runtime = time.time() - start_time

    # Active stations only
    active_stations   = [(i, s) for i, s in enumerate(station_list) if s["tasks"]]
    workstations_used = len(active_stations)

    # Feasibility checks
    feasible   = True
    violations = []

    for s_idx, station in active_stations:
        if station["load"] > CT:
            feasible = False
            violations.append(f"Station {s_idx+1}: load {station['load']}s > CT {CT}s")
        if station["ergo"] > MAX_ERGO:
            feasible = False
            violations.append(f"Station {s_idx+1}: ergo {station['ergo']} > max {MAX_ERGO}")
        if len(station["tasks"]) > MAX_TASKS:
            feasible = False
            violations.append(f"Station {s_idx+1}: {len(station['tasks'])} tasks > max {MAX_TASKS}")
        eq = get_station_equipment(s_idx)
        for t in station["tasks"]:
            if equipment[t] != eq:
                feasible = False
                violations.append(f"Task {t} equipment mismatch at station {s_idx+1}")
            if skill[t] > get_station_skill(s_idx):
                feasible = False
                violations.append(f"Task {t} skill mismatch at station {s_idx+1}")

    for edge in precedence:
        pred = edge["predecessor_id"]
        succ = edge["successor_id"]
        if assigned_station_of.get(pred, 999) > assigned_station_of.get(succ, 0):
            feasible = False
            violations.append(f"Precedence violated: {pred} before {succ}")

    print(f"\n  ── RESULTS ──────────────────────────────────────")
    print(f"  Workstations    : {workstations_used}")
    print(f"  Runtime         : {runtime*1000:.2f}ms")
    print(f"  Feasible        : {'YES' if feasible else 'NO'}")
    if violations:
        for v in violations[:5]:
            print(f"  WARNING: {v}")

    print(f"\n  ── ASSIGNMENT ───────────────────────────────────")
    for s_idx, station in active_stations:
        util = station["load"] / CT * 100
        eq   = get_station_equipment(s_idx)
        sk   = get_station_skill(s_idx)
        print(f"  Station {s_idx+1:>2} (Eq:{eq} Sk:{sk}) | "
              f"Load: {station['load']:>3}s/{CT}s ({util:>5.1f}%) | "
              f"Tasks({len(station['tasks'])}): {station['tasks']}")

    # Save results
    assignment_out = {}
    workload_out   = {}
    for s_idx, station in active_stations:
        assignment_out[str(s_idx + 1)] = station["tasks"]
        workload_out[str(s_idx + 1)]   = station["load"]

    results = {
        "instance_name":        instance_name,
        "method":               "RPW_Heuristic",
        "workstations_used":    workstations_used,
        "runtime_seconds":      round(runtime, 6),
        "runtime_ms":           round(runtime * 1000, 4),
        "feasible":             feasible,
        "cycle_time":           CT,
        "assignment":           assignment_out,
        "workload_per_station": workload_out,
        "positional_weights":   {str(k): v for k, v in weights.items()},
    }

    script_dir  = os.path.dirname(os.path.abspath(__file__))
    results_dir = os.path.join(script_dir, "..", "results")
    os.makedirs(results_dir, exist_ok=True)
    out_path    = os.path.join(results_dir, f"heuristic_{instance_name}.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(f"\n  Saved → {out_path}")

    return results


if __name__ == "__main__":
    all_results = {}

    for instance in ["small", "medium", "large", "xlarge"]:
        result = run_rpw(instance)
        all_results[instance] = result

    print(f"\n{'='*60}")
    print(f"  RPW HEURISTIC — FINAL COMPARISON TABLE")
    print(f"{'='*60}")
    print(f"  {'Instance':<10} {'Stations':<10} {'Runtime':<12} {'Feasible':<10}")
    print(f"  {'-'*44}")
    for name, r in all_results.items():
        print(f"  {name:<10} {r['workstations_used']:<10} "
              f"{r['runtime_ms']:<12.2f}ms "
              f"{'YES' if r['feasible'] else 'NO':<10}")

    print(f"\nAll heuristic runs complete!")