"""Part I: every recorded line design is re-checked against the model's constraints."""
import pytest

from milp_model import solve_albp
from rpw_heuristic import compute_positional_weights, build_successor_map, run_rpw

EQUIPMENT_CYCLE = "ABC"
SKILL_CYCLE = (1, 2, 1)

RECORDED = [
    *[(size, f"results/{kind}_{size}.json")
      for size in ("small", "medium", "large", "xlarge") for kind in ("solver", "heuristic")],
    *[(size, f"results/extended_runtime/solver_{size}_600s.json") for size in ("large", "xlarge")],
    *[(size, f"results/warm_start/solver_{size}_{mode}.json")
      for size in ("small", "medium", "large", "xlarge") for mode in ("cold_start", "rpw_warm_start")],
]


def violations(instance, assignment):
    """Independent feasibility check that shares no code with the solver."""
    tasks = {t["task_id"]: t for t in instance["tasks"]}
    station_of = {}
    found = []
    for key, members in assignment.items():
        k = int(key)
        for task_id in members:
            if task_id in station_of:
                found.append(f"task {task_id} assigned twice")
            station_of[task_id] = k
            if tasks[task_id]["equipment_type"] != EQUIPMENT_CYCLE[(k - 1) % 3]:
                found.append(f"task {task_id} on the wrong equipment")
            if tasks[task_id]["skill_required"] > SKILL_CYCLE[(k - 1) % 3]:
                found.append(f"task {task_id} exceeds the station skill")
        if sum(tasks[t]["duration_sec"] for t in members) > instance["cycle_time"] + 1e-6:
            found.append(f"station {k} exceeds the cycle time")
        if sum(tasks[t]["ergonomic_load"] for t in members) > instance["max_ergonomic_load"]:
            found.append(f"station {k} exceeds the ergonomic limit")
        if len(members) > instance["max_tasks_per_station"]:
            found.append(f"station {k} has too many tasks")
    if set(station_of) != set(tasks):
        found.append("not every task is assigned")
    for edge in instance["precedence"]:
        if station_of[edge["predecessor_id"]] > station_of[edge["successor_id"]]:
            found.append(f"precedence broken: {edge}")
    return found


@pytest.mark.parametrize("size, path", RECORDED)
def test_recorded_solution_is_feasible(load, size, path):
    result = load(path)
    assert violations(load(f"data/instance_{size}.json"), result["assignment"]) == []
    assert result["workstations_used"] == len(result["assignment"])


def test_checker_detects_a_broken_solution(load):
    instance = load("data/instance_small.json")
    everything_on_one_station = {"1": [t["task_id"] for t in instance["tasks"]]}
    assert violations(instance, everything_on_one_station)


def test_positional_weight_adds_all_successors():
    precedence = [{"predecessor_id": 1, "successor_id": 2}, {"predecessor_id": 2, "successor_id": 3}]
    _, successors = build_successor_map([1, 2, 3], precedence)
    assert compute_positional_weights([1, 2, 3], {1: 10, 2: 20, 3: 5}, successors) == {1: 35, 2: 25, 3: 5}


@pytest.mark.parametrize("size, stations", [("small", 11), ("medium", 14), ("large", 24), ("xlarge", 43)])
def test_rpw_reproduces_reported_station_counts(size, stations, tmp_path, monkeypatch, load):
    monkeypatch.setattr("rpw_heuristic.json.dump", lambda *a, **k: None)
    monkeypatch.setattr("rpw_heuristic.open", _read_only_open(tmp_path), raising=False)
    result = run_rpw(size)
    assert result["workstations_used"] == stations
    assert violations(load(f"data/instance_{size}.json"), result["assignment"]) == []


def _read_only_open(tmp_path):
    """Let run_rpw read the instances but send its result file to a temporary folder."""
    def opener(path, mode="r", **kwargs):
        return open(tmp_path / "out.json" if "w" in mode else path, mode, **kwargs)
    return opener


def test_milp_proves_eight_stations_for_the_small_instance(tmp_path):
    result = solve_albp("small", time_limit_seconds=60, output_dir=tmp_path, msg=0)
    assert (result["status"], result["workstations_used"]) == ("Optimal", 8)
