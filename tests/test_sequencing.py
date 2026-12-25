"""Part II: buffer recursion, demand fulfilment and the reported peak-buffer values."""
import random

import pytest

from mmsp_solver import build_station_product_loads, compute_buffer_requirements

CASES = [(scenario, size) for scenario in ("balanced", "imbalanced", "stressed") for size in (10, 30, 100, 200)]


@pytest.fixture
def line(load):
    instance = load("data/instance_medium.json")
    assignment = load("results/solver_medium.json")["assignment"]
    loads, _ = build_station_product_loads(instance, assignment, load("data/products.json")["products"])
    return sorted(int(k) for k in assignment), loads, instance["cycle_time"]


def test_buffer_fills_and_drains():
    loads = {(1, "heavy"): 200.0, (1, "light"): 150.0}
    batched = compute_buffer_requirements(["heavy", "heavy", "light", "light"], [1], loads, 180)
    mixed = compute_buffer_requirements(["heavy", "light", "heavy", "light"], [1], loads, 180)
    assert batched["max_buffer_sec"]["1"] == 40
    assert mixed["max_buffer_sec"]["1"] == 20


@pytest.mark.parametrize("scenario, size", CASES)
def test_recorded_sequences_meet_demand_and_reported_peak(load, line, scenario, size):
    stations, loads, cycle_time = line
    demand = {k: v for k, v in load(f"data/orders/orders_{scenario}_{size}.json")["demand"].items() if v}
    result = load(f"results/sequencing/mmsp_solver_{scenario}_{size}.json")
    sequence = result["selected_sequence"]
    assert {p: sequence.count(p) for p in set(sequence)} == demand
    peak = compute_buffer_requirements(sequence, stations, loads, cycle_time)["peak_slots"]
    assert peak == pytest.approx(result["selected_peak_slots"], abs=0.002)


@pytest.mark.parametrize("scenario, size", CASES)
def test_selected_sequence_is_never_worse_than_goal_chasing(load, scenario, size):
    selected = load(f"results/sequencing/mmsp_solver_{scenario}_{size}.json")["selected_peak_slots"]
    goal_chasing = load(f"results/sequencing/mmsp_heuristic_{scenario}_{size}.json")["buffer_stats"]["peak_slots"]
    assert selected <= goal_chasing + 1e-6


def test_total_overload_does_not_depend_on_the_order(load, line):
    stations, loads, cycle_time = line
    sequence = load("results/sequencing/mmsp_solver_stressed_30.json")["selected_sequence"]
    shuffled = random.Random(1).sample(sequence, len(sequence))

    def overload(seq):
        return sum(max(0.0, loads[(k, p)] - cycle_time) for p in seq for k in stations)

    assert overload(sequence) == pytest.approx(overload(shuffled))
