import nbformat as nbf
from pathlib import Path

# -----------------------------------------------------------------------------
# create_notebook.py
# Generates main.ipynb for the CURRENT assembly_line_balancing_FLEXIBLE project.
#
# Purpose:
#   The reader should understand the current project version with corrected
#   solver-versus-heuristic reporting, chart wording, literature review, data
#   dictionary sections, stochastic robustness, and calibration-data requirements.
#
# How to use:
#   1. Put this file in the project root folder.
#   2. Run: python create_notebook.py
#   3. Open main.ipynb and Run All.
#
# Important:
#   This notebook is intentionally careful with wording. It does NOT claim that
#   all MILP results are optimal. It separates raw MILP results, selected results,
#   time-limit cases, and Goal-Chasing fallback cases.
# -----------------------------------------------------------------------------

nb = nbf.v4.new_notebook()
cells = []


def md(text: str):
    cells.append(nbf.v4.new_markdown_cell(text.strip()))


VISIBLE_CODE_MARKERS = [
    # Keep a small number of core analytical cells visible in the notebook/PDF.
    # Helper/import/plot-rendering cells are hidden as code but their outputs remain visible.
    "part1_rows = []",
    "scenarios = [\"balanced\", \"imbalanced\", \"stressed\"]",
    "# Empirical check: total overload equality",
    "extended_runtime_rows = []",
    "stochastic_summary_path = first_existing",
    "defects_rework_summary_path = first_existing",
    "warm_start_comparison_path = first_existing",
    "ct_path = first_existing",
]


def code(text: str, hide_input: bool | None = None):
    text = text.strip()
    if hide_input is None:
        hide_input = not any(marker in text for marker in VISIBLE_CODE_MARKERS)

    cell = nbf.v4.new_code_cell(text)

    if hide_input:
        # These metadata keys are recognized by common Jupyter/JupyterLab/nbconvert-style
        # workflows. They hide the source/input cell while keeping the output visible.
        cell.metadata["tags"] = ["hide-input"]
        cell.metadata["jupyter"] = {"source_hidden": True}
        cell.metadata["source_hidden"] = True
        cell.metadata["inputHidden"] = True

    cells.append(cell)


# =============================================================================
# 1. TITLE AND EXECUTIVE STATUS
# =============================================================================
md(r'''
# Assembly Line Balancing — Final Project Notebook

**Course:** Operations Research  
**Cluster:** Scheduling and Manufacturing  
**Main topic:** Assembly Line Balancing with mixed-model sequencing  
**Project context:** PCB assembly line with 10 product variants

---

## 1. Industrial scenario and project goal

This project models a **mixed-model printed circuit board (PCB) assembly factory** producing
industrial control boards. The factory manufactures **10 PCB variants**, including standard,
high-power, compact, extended-I/O, high-temperature, low-cost, marine-grade, aerospace-certified,
medical-grade, and custom-OEM boards. These variants share the same assembly resources but create
different workloads at soldering, testing/inspection, and general assembly stations.

The production target is based on an 8-hour shift and a baseline cycle time of **180 seconds per
board**, corresponding to approximately **160 boards per shift**. The goal of the project is to
support two connected production decisions: first, how to design a feasible long-term workstation
structure using the average product mix; second, how to sequence the actual weekly order book so
that temporary station overloads and buffer pressure are reduced.

The model is intentionally simplified, but it reflects the real decision logic of PCB/SMT assembly:
work must follow precedence relations, tasks require different equipment and skill levels, stations
have cycle-time and ergonomic limits, and short-term demand can become balanced, imbalanced, or
stressed toward one PCB variant.

## 1.1 Final-version status notice

This notebook documents the **current final working version** of the project. It is written
for transparency: the core optimization logic is implemented, the main result files exist,
and the project follows the required Operations Research structure.

The critical reporting issues have been corrected: time-limit MIP gaps are reported as
`n/a`/`null` when CBC/PuLP does not expose a reliable bound, best-bound fields or explanatory
notes are included where applicable, selected sequences are explicitly stored, and the charts
distinguish raw MILP incumbents from selected MILP/Goal-Chasing fallback results.

In addition, a separate extended MILP runtime experiment is documented for the difficult
`large` and `xlarge` line-balancing instances. This experiment compares the standard
600-second benchmark with configured 28,800-second runs. The longer runs improve the
feasible incumbents, but they still do not prove optimality, so the results are reported
as improved feasible solutions rather than optimal station counts.

A stochastic processing-time robustness analysis is also added as a realism extension.
It does not replace the deterministic MILP and sequencing results. Instead, it takes
the existing medium line and selected sequences, then simulates random task-time
variation using Monte Carlo replications to evaluate mean, p95, and maximum buffer
pressure under uncertainty.

A defects/rework robustness extension is also added as the next realism layer. It uses
the same fixed medium line and 200-order stress-test cases, but adds random quality-related
rework events. These events create extra station processing time and show how defect
probability and rework duration can increase mean and p95 buffer pressure. This extension
keeps the assumptions transparent and emphasizes the need for real defect logs and rework
time data for industrial calibration.

In response to the latest project feedback, the notebook now presents the
**solver-versus-heuristic reporting framework** explicitly and adds a
**calibration plan**. The calibration plan explains which real factory data would
be required to replace the current synthetic and deterministic assumptions with
measured industrial parameters.

The notebook is careful about academic wording:

- **Optimal** means the solver proved optimality.
- **Time Limit** means CBC returned a feasible incumbent but did not prove optimality.
- **Selected solution** means the reported final sequence, which may be either the raw
  MILP incumbent or a transparent Goal-Chasing fallback.
- **Peak buffer slots** are a deterministic buffer-pressure estimate, not a complete
  physical simulation of finite buffers, blocking, starvation, or stochastic processing.

The project is intentionally structured as a **two-stage decision-support model**:

| Stage | Planning horizon | Decision | Main method | Main output |
|---|---|---|---|---|
| Part I | Strategic / long-term | Assign assembly tasks to workstations | SALBP-1 MILP + RPW heuristic | Feasible line design under CT = 180 s |
| Part II | Operational / weekly | Sequence different product orders | Buffer-MILP + Goal Chasing | Reduced peak buffer pressure |

The key conceptual point is that the line is designed using a **long-term average product
mix**, while the weekly schedule is optimized using the **actual short-term order book**.
''')


md(r'''
## 2. Project requirement checklist

The project is evaluated against the project requirements and meeting feedback.

| Requirement | Current status |
|---|---|
| Real decision problem | Implemented: long-term PCB line design + short-term product sequencing |
| Literature review | Implemented: OR foundations plus PCB/SMT production-process sources |
| Mathematical variables, objective, constraints | Implemented for Part I and Part II |
| Realistic data model | Implemented: PCB tasks, equipment, skills, ergonomics, products, orders |
| Data dictionary | Implemented: field meanings, units/types, and valid ranges documented |
| Plausibility checks | Implemented: task, precedence, product, and order-book consistency checks |
| Medium instance complexity | Implemented: 40 tasks in medium instance |
| Precedence graph | Implemented in instance data and charts |
| Cycle time target | Implemented: baseline CT = 180 s |
| Equipment / skill restrictions | Implemented in data and Part I formulation |
| Workstation limits | Implemented: cycle time, max tasks, ergonomic load |
| Product demand rate / order books | Implemented: 10 product variants, 12 order books |
| Professional solver | Implemented: PuLP/CBC MILP models |
| Meaningful heuristic | Implemented: RPW for Part I, Goal Chasing for Part II |
| Stress test | Implemented: small/medium/large/xlarge and 10/30/100/200 orders |
| Solver status, runtime, objective, variables, constraints, gap/bound | Implemented; optimal runs report proven gaps; time-limit runs show `n/a` when CBC/PuLP does not expose a reliable bound |
| Solver-vs-heuristic comparison | Implemented for both parts |
| Solver-versus-heuristic reporting framework | Added explicitly: solver status, proven optimum vs incumbent, heuristic role, fallback rule, and reporting rule are separated |
| Calibration plan | Added: real factory data requirements for task times, variability, precedence, demand, skills, equipment, buffers, quality, changeovers, and downtime |
| Sensitivity analysis | Implemented: fixed-line CT sensitivity |
| Extended solver runtime experiment | Implemented: large/xlarge 600-second baseline vs configured 28,800-second runs |
| RPW MIP-start warm-start experiment | Implemented: RPW heuristic assignment is passed to CBC as a MIP start and compared against cold-start CBC under the same time limit |
| Stochastic processing-time robustness | Implemented: Monte Carlo stress test for balanced/imbalanced/stressed 200-order sequencing cases |
| Defects/rework robustness extension | Implemented: Monte Carlo extension with random defect/rework events and extra rework time |
| Managerial recommendation | Implemented with safe wording and no overclaiming of optimality |
''')



md(r"""
---
# 3. Literature review and OR classification

Printed circuit board assembly is a multi-stage manufacturing process in which boards move through
specialized operations such as component placement, soldering or reflow, inspection, testing, and
handling. PCB variants can differ in component density, processing requirements, testing effort, and
station-specific workloads. Therefore, a PCB assembly line is naturally modeled as a flow of tasks
through workstations with equipment requirements, precedence relations, possible bottlenecks, and
intermediate buffer effects. PCB/SMT production literature shows that balancing and scheduling decisions
in printed circuit board assembly are real industrial optimization problems, especially when different
board types share the same production resources.

This project therefore models a simplified mixed-model PCB assembly line rather than a generic assembly
example. The artificial data represents realistic planning logic: different PCB variants create different
workloads, tasks require different equipment categories, stations have cycle-time and ergonomic limits,
and weekly demand can differ from the long-term average product mix. The model is not intended to
reproduce one real factory exactly, but it is structured according to the operational logic of PCB
assembly: long-term line design must create a feasible station structure, while short-term sequencing
must reduce temporary buffer pressure when product demand changes.

The long-term line-design part is treated as a SALBP-1 type assembly line balancing problem, where tasks
are assigned to workstations while minimizing the number of active stations and respecting the 180-second
cycle time, precedence relations, equipment compatibility, ergonomic load, skill requirements, and maximum
tasks per station. This follows the classical assembly line balancing literature, where exact optimization
models are used to obtain high-quality or provably optimal solutions, while constructive heuristics are
used when instances become larger or faster decisions are required.

For the heuristic benchmark in Part I, the project uses the Ranked Positional Weight method. RPW is
suitable because it prioritizes tasks according to their own processing time and the processing times of
their successors. This makes it a meaningful constructive heuristic for precedence-constrained line
balancing. In this project, RPW is not used as a replacement for the MILP, but as a fast comparison method
to evaluate solution quality, scalability, and practical usefulness.

The short-term part is a mixed-model sequencing problem. After the line has been designed using the
long-term average product mix, weekly demand may become balanced, imbalanced, or stressed toward one
product type. Therefore, the operational question is no longer only how many stations are required, but
in which order the different PCB variants should be produced. Mixed-model sequencing and level-scheduling
literature motivates Goal Chasing as a fast heuristic for spreading product types across the sequence.

A central modeling insight is that total overload is sequence-invariant: if the same products are
produced, the total amount of overload does not depend on their order. Therefore, minimizing total overload
alone cannot distinguish naive batching from intelligent interleaving. For this reason, the project uses
peak buffer pressure as the main sequence-dependent metric. This is consistent with buffer and WIP logic
from factory physics: a better sequence allows buffers to fill and empty over time and reduces the maximum
temporary accumulation between stations.

The stochastic extension is motivated by simulation and factory-physics logic: real processing times are
not fixed constants. Manual handling, soldering, inspection, testing, rework, and small machine delays can
make the same task take slightly different times on different boards. Therefore, the project uses a Monte
Carlo robustness analysis to test whether the deterministic sequencing recommendation remains useful under
random processing-time variation. This does not replace the MILP; it stress-tests its recommendations.

Based on this literature logic, the project uses a two-stage decision model plus a robustness extension.
Part I uses MILP and RPW for long-term PCB assembly line design. Part II uses Buffer-MILP and Goal Chasing
for short-term mixed-model PCB sequencing. The stochastic section then evaluates whether the selected
sequences remain practically robust when processing times vary randomly. The solver, heuristic, and
simulation results are compared across balanced, imbalanced, and stressed demand scenarios to evaluate
solution quality, runtime, scalability, robustness, and practical usefulness.
""")


# =============================================================================
# 2. SETUP
# =============================================================================
md(r'''
---
# 4. Setup and helper functions

The notebook reads the existing JSON result files. It does **not** re-run the MILP
models by default. This makes the notebook suitable for quickly communicating the
current project state to the reader.
''')

code(r'''
import json
import os
from pathlib import Path
from collections import Counter, defaultdict

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

try:
    import pulp
    print(f"PuLP version: {pulp.__version__}")
except Exception as e:
    print("PuLP not available in this environment:", e)

pd.set_option("display.max_rows", 120)
pd.set_option("display.max_columns", 50)
pd.set_option("display.width", 160)

ROOT = Path.cwd()
DATA_DIR = ROOT / "data"
ORDERS_DIR = DATA_DIR / "orders"
RESULTS_DIR = ROOT / "results"
SEQ_RESULTS_DIR = ROOT / "results_sequencing"
FIG_DIR = ROOT / "figures"
RESULTS_8H_DIR = ROOT / "results_8h"
LOGS_8H_DIR = ROOT / "logs_8h"
WARM_START_RESULTS_DIR = ROOT / "results_warm_start"
WARM_START_LOGS_DIR = ROOT / "logs_warm_start"

print("Project root:", ROOT)
''')

code(r'''
def safe_load_json(path):
    path = Path(path)
    if not path.exists():
        print(f"MISSING: {path}")
        return None
    with open(path, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def first_existing(*paths):
    for p in paths:
        p = Path(p)
        if p.exists():
            return p
    return None


def fmt_ms(ms):
    if ms is None:
        return "n/a"
    try:
        ms = float(ms)
    except Exception:
        return str(ms)
    if ms == 0:
        return "< timer precision"
    if ms < 1:
        return "<1 ms"
    return f"{ms:.2f} ms"


def fmt_gap_for_display(status, gap, note=""):
    """Display MIP gaps safely; time-limit cases with unavailable bounds must show n/a, not a fake 0% gap."""
    status_str = str(status).lower()
    note_str = str(note).lower()
    if "time" in status_str and (gap == 0 or gap == 0.0) and ("unknown" in note_str or "bound" in note_str):
        return "n/a (bound unknown)"
    if gap is None:
        return "n/a"
    try:
        return f"{float(gap):.2f}%"
    except Exception:
        return str(gap)


def normalize_selected_method(method):
    if method is None:
        return "unknown"
    return str(method).replace("_", " ")

print("Helper functions loaded.")
''')


# =============================================================================
# 3. DATA MODEL
# =============================================================================
md(r'''
---
# 5. Data model

The project uses a synthetic but structured PCB assembly scenario. The data is not real
industrial time-study data, but it is designed to be plausible for an OR university
project: tasks have durations, equipment requirements, skill requirements, ergonomic
loads, and precedence relations. The PCB/SMT literature motivates the basic structure:
different board variants can create different station workloads, and a shared line must
be balanced and sequenced under equipment and process restrictions.

The most important project requirement here is that the medium instance must be a
real assembly-line balancing instance with at least 40 tasks, precedence relations,
cycle time, restrictions, and realistic data fields.

## 5.1 Data dictionary

| Field | Meaning | Unit / Type | Valid range or example |
|---|---|---|---|
| `task_id` | Unique identifier of an assembly task | String / ID | `T001`, `T002`, ... |
| `duration_sec_original` | Base processing time before product-mix weighting | Seconds | > 0 |
| `duration_sec` / weighted duration | Demand-weighted task time used in Part I | Seconds | > 0 and normally ≤ CT |
| `predecessors` / precedence arcs | Tasks that must be completed before another task | List / directed arcs | Must refer to existing task IDs |
| `equipment_type` | Equipment/resource family required by the task | Categorical | `A`, `B`, or `C` |
| `skill_required` | Minimum worker skill level required | Integer | 1 or 2 |
| `ergonomic_load` | Physical/ergonomic load score of a task | Integer score | usually 1–5 in data checks |
| `cycle_time` / `CT` | Maximum station workload per board in the baseline line | Seconds | 180 s baseline |
| `max_tasks_per_station` | Maximum number of tasks allowed at one station | Integer | positive integer |
| `max_ergonomic_load` | Maximum ergonomic load allowed per station | Integer score | example: 12 |
| `product_code` | Identifier of PCB product variant | String | example: `PCB-STD`, `PCB-MAR` |
| `demand_fraction_longterm` | Long-term expected share of a product variant | Float | 0–1, sums to 1 |
| `demand` | Number of boards of each product type in an order book | Integer count | sums to order size |
| `sequence` | Production order of product variants | List | length equals order size |
| `selected_sequence` | Final reported sequence after MILP/GC fallback logic | List | length equals order size |
| `peak_buffer_slots` | Maximum buffer pressure converted into slots | Slots | buffer seconds divided by CT |
| `selected_peak_slots` | Peak buffer of selected MILP or GC fallback solution | Slots | ≥ 0 |
| `gc_fallback_used` | Whether Goal Chasing replaced raw MILP incumbent | Boolean | `true` / `false` |
| `mip_gap_percent` | Solver optimality gap where reliably available | Percent or null | `0.0`, numeric gap, or `null` |
| `runtime_seconds` | Computation time of the method | Seconds | ≥ 0 |

## 5.2 Plausibility-check logic

| Check | Purpose | Expected result |
|---|---|---|
| Task IDs and precedence arcs valid | Avoid invalid precedence relations | Pass |
| Durations positive | Avoid impossible task times | Pass |
| No single task exceeds CT | Basic feasibility of line balancing | Pass |
| Equipment values valid | Ensure A/B/C resource consistency | Pass |
| Skill and ergonomic values in allowed ranges | Validate station restrictions | Pass |
| Product demand fractions sum to 1 | Validate long-term product-mix model | Pass |
| Order-book demand sums to order size | Validate weekly sequencing data | Pass |
| Naive order list matches demand | Validate baseline batching sequence | Pass |
''')

code(r'''
instances = {}
for name in ["small", "medium", "large", "xlarge"]:
    data = safe_load_json(DATA_DIR / f"instance_{name}.json")
    if data is not None:
        instances[name] = data

rows = []
for name, inst in instances.items():
    tasks = inst.get("tasks", [])
    durations = [t.get("duration_sec", 0) for t in tasks]
    ergo = [t.get("ergonomic_load", 0) for t in tasks]
    rows.append({
        "Instance": name,
        "Tasks": len(tasks),
        "Precedence edges": len(inst.get("precedence", [])),
        "Cycle time": inst.get("cycle_time"),
        "Min duration": round(min(durations), 2) if durations else None,
        "Max duration": round(max(durations), 2) if durations else None,
        "Avg duration": round(sum(durations) / len(durations), 2) if durations else None,
        "Min ergonomic": min(ergo) if ergo else None,
        "Max ergonomic": max(ergo) if ergo else None,
        "Max tasks/station": inst.get("max_tasks_per_station"),
        "Max ergo/station": inst.get("max_ergonomic_load"),
    })

df_instances = pd.DataFrame(rows)
display(df_instances)

if "medium" in instances and len(instances["medium"].get("tasks", [])) >= 40:
    print("PASS: Medium instance has at least 40 tasks.")
else:
    print("WARNING: Medium instance has fewer than 40 tasks or is missing.")
''')

code(r'''
# Data plausibility checks
check_rows = []
for name, inst in instances.items():
    tasks = inst.get("tasks", [])
    edges = inst.get("precedence", [])
    task_ids = {t.get("task_id") for t in tasks}
    CT = inst.get("cycle_time", 180)

    check_rows.append({
        "Instance": name,
        "Durations positive": all(t.get("duration_sec", 0) > 0 for t in tasks),
        "No task over CT": all(t.get("duration_sec", 0) <= CT for t in tasks),
        "Equipment in A/B/C": all(t.get("equipment_type") in {"A", "B", "C"} for t in tasks),
        "Skill in {1,2}": all(t.get("skill_required") in {1, 2} for t in tasks),
        "Ergo 1..5": all(1 <= t.get("ergonomic_load", 0) <= 5 for t in tasks),
        "Precedence IDs valid": all(e.get("predecessor_id") in task_ids and e.get("successor_id") in task_ids for e in edges),
        "No self loops": all(e.get("predecessor_id") != e.get("successor_id") for e in edges),
    })

df_checks = pd.DataFrame(check_rows)
display(df_checks)
''')

code(r'''
products_file = safe_load_json(DATA_DIR / "products.json")
products = products_file.get("products", []) if products_file else []
df_products = pd.DataFrame(products)
if not df_products.empty:
    display(df_products)
    print("Long-term demand fraction sum:", round(df_products.get("demand_fraction_longterm", pd.Series()).sum(), 6))
else:
    print("No products loaded.")
''')

code(r'''
# Order-book validation
scenario_names = ["balanced", "imbalanced", "stressed"]
order_sizes = [10, 30, 100, 200]
order_rows = []
product_codes = [p.get("code") for p in products] if products else []

for sc in scenario_names:
    for size in order_sizes:
        path = ORDERS_DIR / f"orders_{sc}_{size}.json"
        ob = safe_load_json(path)
        if ob is None:
            continue
        demand = ob.get("demand", {})
        naive = ob.get("naive_order_list", [])
        counts = Counter(naive)
        order_rows.append({
            "Scenario": sc,
            "Orders": size,
            "Demand sum": sum(demand.values()),
            "Naive length": len(naive),
            "Demand sum ok": sum(demand.values()) == size,
            "Naive length ok": len(naive) == size,
            "Naive counts match demand": all(counts.get(k, 0) == v for k, v in demand.items()),
            "Product codes valid": set(demand).issubset(set(product_codes)) if product_codes else "not checked",
        })

df_orders = pd.DataFrame(order_rows)
display(df_orders)

print("Note: naive_order_list is interpreted as a constructed batching baseline, not as the true customer arrival sequence.")
''')


# =============================================================================
# 4. MATHEMATICAL MODELS
# =============================================================================
md(r'''
---
# 6. Mathematical models

## 6.1 Part I — SALBP-1 line-design model

**Decision:** assign each task to a workstation.  
**Objective:** minimize the number of active workstations.  
**Main constraints:** each task assigned once, cycle time, precedence, equipment compatibility,
ergonomic load, maximum tasks per station, and skill compatibility.

### Sets

| Symbol | Meaning |
|---|---|
| $I$ | set of tasks |
| $K$ | candidate workstations |
| $E$ | precedence arcs $(i,j)$ |

### Variables

| Symbol | Meaning |
|---|---|
| $x_{ik}\in\{0,1\}$ | 1 if task $i$ is assigned to workstation $k$ |
| $y_k\in\{0,1\}$ | 1 if workstation $k$ is active |

### Objective

$$\min \sum_{k\in K} y_k$$

### Core constraints

$$\sum_{k\in K} x_{ik}=1 \quad \forall i\in I$$

$$\sum_{i\in I} t_i x_{ik} \le CT\cdot y_k \quad \forall k\in K$$

$$\sum_{k\in K} kx_{ik} \le \sum_{k\in K} kx_{jk} \quad \forall(i,j)\in E$$

Additional compatibility constraints enforce equipment, skill, ergonomic, and station-capacity limits.

**Important reporting note:** station numbers in the JSON files may be internal candidate-station
IDs and therefore not consecutive. The number of used workstations is the count of selected stations,
not the largest station ID. For example, chart labels such as `S2`, `S5`, or `S34` mean that these
candidate stations were selected by the MILP. In physical implementation, the selected stations can be
renumbered consecutively from 1 to the number of used workstations.
''')

md(r'''
## 6.2 Part II — mixed-model sequencing with buffer pressure

**Decision:** choose which product type is produced at each sequence position.  
**Objective:** minimize the maximum accumulated buffer pressure.

The old idea of minimizing total overload is not a valid sequencing objective because it is
sequence-invariant.

Let $p_n$ be the product at position $n$. Total overload is

$$Q=\sum_{n=1}^{N}\sum_{k\in K}\max(0,t[k,p_n]-CT).$$

Rearranging by product demand $D_p$:

$$Q=\sum_{p\in P}D_p\sum_{k\in K}\max(0,t[k,p]-CT).$$

There is no sequence-position index in the final expression. Therefore all permutations of the same
order book have the same total overload. The correct sequence-dependent quantity is the accumulated
buffer recurrence:

$$B[k,n]\ge B[k,n-1]+\sum_{p\in P}t[k,p]x[n,p]-CT.$$

The Buffer-MILP minimizes

$$\min B_{\max}+\varepsilon\sum_{k,n}B[k,n].$$

This makes the objective sequence-dependent and directly connected to the modeling feedback that
buffers can fill and empty depending on the product mix order.
''')



md(r'''
## 6.3 Solver-versus-heuristic reporting framework

This section directly addresses the project requirement to present the **solver-versus-heuristic reporting**.
The project does not report all computational outputs as if they had the same mathematical status. Exact
solver results, heuristic results, fallback choices, and simple baselines have different meanings and must
be reported differently.

| Method / result type | Where used | Role in the project | What it can prove | What it cannot prove | Reporting rule |
|---|---|---|---|---|---|
| MILP/CBC solver | Part I line design; Part II buffer sequencing | Exact optimization model for the formulated problem | If status is `Optimal`, it proves optimality for that formulation | If status is `Time Limit`, it does not prove optimality | Always report status, runtime, incumbent, gap/bound if available |
| Solver incumbent | Time-limit MILP cases | Best feasible solution found before the time limit | Feasibility of the reported design/sequence | Global optimality | Call it **best feasible incumbent**, not optimum |
| RPW heuristic | Part I line balancing | Fast constructive benchmark for workstation assignment | Fast feasible line design if constraints are satisfied | Optimal station count | Compare against MILP optimum when proven, otherwise only against solver incumbent |
| Goal Chasing heuristic | Part II mixed-model sequencing | Fast level-scheduling method for spreading products over time | Practical sequence with low buffer pressure | Optimal sequence | Compare against naive batching and MILP/selected result |
| Naive batching | Part II baseline | Simple reference where products are grouped by type | Baseline performance | Good scheduling quality | Use as a benchmark, not as recommendation |
| Selected solution | Part II final reported sequence | Final transparent reporting choice | Best available reported sequence under the implemented selection rule | Optimality if selected from a time-limit MILP or heuristic fallback | State whether selected = MILP or selected = Goal-Chasing fallback |

The most important distinction is between a **proven optimum** and a **feasible incumbent**. A proven optimum
requires solver status `Optimal`. A time-limit solution can be useful and feasible, but it is still only an
incumbent. Therefore, this notebook separates `Proven optimal stations`, `Best feasible incumbent`, `RPW
stations`, `MILP raw peak`, `Selected peak`, and `Selected method` instead of collapsing them into one
ambiguous result column.

The practical interpretation is:

- The solver is used when mathematical proof or high-quality exact optimization is valuable.
- The heuristics are used to provide fast feasible solutions and practical benchmarks.
- The selected result is reported transparently so the reader can see whether it came from MILP/CBC or a
  Goal-Chasing fallback.
- Time-limit results are never described as proven optima.
''')

# =============================================================================
# 5. PART I RESULTS
# =============================================================================
md(r'''
---
# 7. Part I results — long-term line design

This section compares the exact MILP solver with the RPW heuristic.

**Important reporting rule:** station counts must be interpreted together with solver status.

- If the solver status is `Optimal`, the station count is a **proven optimal station count**.
- If the solver status is `Time Limit`, the station count is only the **best feasible incumbent found before the time limit**, not a proven optimum.

Therefore, the table separates:

1. **Proven optimal stations** — shown only when optimality is proven.
2. **Best feasible incumbent** — the best feasible station count found by CBC.
3. **RPW comparison vs proven optimum** — only meaningful when the MILP is optimal.
4. **RPW comparison vs incumbent** — descriptive only for time-limit cases.

This avoids overclaiming solver quality while still preserving useful feasible-solution information.
''')

code(r'''
part1_rows = []
solver_results = {}
heuristic_results = {}

def is_proven_optimal(status):
    return str(status or "").strip().lower() == "optimal"

def fmt_pct(value):
    if value is None:
        return "n/a"
    try:
        return f"{float(value):.1f}%"
    except Exception:
        return "n/a"

for name in ["small", "medium", "large", "xlarge"]:
    s = safe_load_json(RESULTS_DIR / f"solver_{name}.json")
    h = safe_load_json(RESULTS_DIR / f"heuristic_{name}.json")

    if s:
        solver_results[name] = s
    if h:
        heuristic_results[name] = h

    if s and h:
        status = s.get("status")
        optimal = is_proven_optimal(status)

        solver_incumbent = s.get("workstations_used")
        heuristic_st = h.get("workstations_used")

        # If the solver is optimal, the incumbent is also the proven optimum.
        # If the solver hits the time limit, the proven optimum is unknown.
        proven_optimal_stations = solver_incumbent if optimal else None
        best_feasible_incumbent = solver_incumbent

        rpw_vs_proven = None
        if optimal and proven_optimal_stations is not None and heuristic_st is not None:
            rpw_vs_proven = (heuristic_st - proven_optimal_stations) / proven_optimal_stations * 100

        rpw_vs_incumbent = None
        if best_feasible_incumbent is not None and heuristic_st is not None:
            rpw_vs_incumbent = (heuristic_st - best_feasible_incumbent) / best_feasible_incumbent * 100

        part1_rows.append({
            "Instance": name,
            "Tasks": len(instances.get(name, {}).get("tasks", [])),
            "Solver status": status,

            # Academically careful separation:
            "Proven optimal stations": proven_optimal_stations if proven_optimal_stations is not None else "n/a",
            "Best feasible incumbent": best_feasible_incumbent if best_feasible_incumbent is not None else "n/a",

            "Solver runtime (s)": round(float(s.get("runtime_seconds", 0)), 2),
            "Solver MIP gap": fmt_gap_for_display(
                status,
                s.get("mip_gap_percent"),
                s.get("mip_gap_note", "")
            ),

            "RPW stations": heuristic_st,
            "RPW feasible": h.get("feasible"),
            "RPW runtime": fmt_ms(h.get("runtime_ms")),

            # Safe comparison columns:
            "RPW vs proven optimum": fmt_pct(rpw_vs_proven),
            "RPW vs solver incumbent": fmt_pct(rpw_vs_incumbent),
        })

df_part1 = pd.DataFrame(part1_rows)
display(df_part1)
''')

code(r'''
# Safe Part I quality chart:
# The MILP/CBC bar shows the best feasible incumbent.
# For Optimal rows, this incumbent is proven optimal.
# For Time Limit rows, it is NOT a proven optimum.
if not df_part1.empty:
    x = np.arange(len(df_part1))
    width = 0.35

    incumbent_values = pd.to_numeric(df_part1["Best feasible incumbent"], errors="coerce")
    rpw_values = pd.to_numeric(df_part1["RPW stations"], errors="coerce")

    fig, ax = plt.subplots(figsize=(11, 5))

    ax.bar(
        x - width / 2,
        incumbent_values,
        width,
        label="MILP/CBC best feasible incumbent"
    )
    ax.bar(
        x + width / 2,
        rpw_values,
        width,
        label="RPW heuristic"
    )

    ax.set_xticks(x)
    ax.set_xticklabels([str(i).capitalize() for i in df_part1["Instance"]])
    ax.set_ylabel("Number of workstations")
    ax.set_title("Part I: Workstations Used — MILP/CBC Incumbent vs RPW")
    ax.legend()

    for i, row in df_part1.iterrows():
        inc = incumbent_values.iloc[i]
        rpw = rpw_values.iloc[i]

        if not pd.isna(inc):
            ax.text(i - width / 2, inc + 0.4, str(int(inc)), ha="center")

        if not pd.isna(rpw):
            ax.text(i + width / 2, rpw + 0.4, str(int(rpw)), ha="center")

        status = str(row["Solver status"])
        if status.lower() == "optimal":
            status_label = "Optimal"
        else:
            status_label = "Time Limit\nincumbent only"

        top = np.nanmax([inc, rpw])
        ax.text(i, top + 2.0, status_label, ha="center", fontsize=9)

    plt.show()
''')

md(r'''
## 7.1 Part I interpretation

The Part I results demonstrate the expected solver/heuristic trade-off.

- The exact MILP is appropriate for strategic line design because station count matters.
- The RPW heuristic is appropriate for fast what-if reasoning because it is very fast and feasible.
- Time-limit cases must be communicated as **best feasible solutions**, not as proven optima.
- The medium solver design is especially important because Part II uses the 14-station medium line
  as the fixed line for mixed-model sequencing.
''')

md(r'''
## 7.2 Extended MILP runtime experiment — 600 seconds vs configured 28,800 seconds

The standard project benchmark uses a **600-second solver time limit**. To answer the instructor's
runtime/optimality question more directly, an additional extended MILP experiment was run for the two
hardest Part I instances: `large` and `xlarge`.

This experiment should be interpreted carefully:

- The 600-second files remain the **main benchmark results** in the normal `Results/` folder.
- The extended files are stored separately in `results_8h/` so that they do not overwrite the main benchmark.
- The configured extended time limit was **28,800 seconds**.
- If the solver status is still `Time Limit`, the station count is still only a **feasible incumbent**.
- The lower bound and MIP gap are useful evidence about how far the incumbent is from the best bound, but they do not prove optimality unless the status is `Optimal`.

The purpose of this table is not to replace the main benchmark, but to show how much solution quality
improves when CBC is given much more time.
''')

code(r'''
extended_runtime_rows = []


def fmt_number(value, digits=3):
    if value is None:
        return "n/a"
    try:
        return f"{float(value):.{digits}f}"
    except Exception:
        return str(value)


def fmt_seconds(value):
    if value is None:
        return "n/a"
    try:
        return f"{float(value):.2f}"
    except Exception:
        return str(value)


def load_runtime_result(instance, run_type, configured_limit, path):
    data = safe_load_json(path)
    if not data:
        return None

    status = data.get("status")
    optimal = is_proven_optimal(status)
    incumbent = data.get("workstations_used")
    proven = incumbent if optimal else None
    lower_bound = data.get("lower_bound", data.get("best_bound"))
    gap = data.get("mip_gap_percent")

    return {
        "Instance": instance,
        "Run type": run_type,
        "Configured limit (s)": configured_limit,
        "Actual runtime (s)": fmt_seconds(data.get("runtime_seconds")),
        "Solver status": status,
        "Proven optimal stations": proven if proven is not None else "n/a",
        "Best feasible incumbent": incumbent if incumbent is not None else "n/a",
        "Lower bound": fmt_number(lower_bound),
        "MIP gap": fmt_gap_for_display(status, gap, data.get("mip_gap_note", "")),
    }


for instance in ["large", "xlarge"]:
    # The copied 600-second baselines are preferred for a reproducible comparison.
    baseline_path = RESULTS_8H_DIR / f"solver_{instance}_600s.json"
    if not baseline_path.exists():
        baseline_path = RESULTS_DIR / f"solver_{instance}.json"

    extended_path = RESULTS_8H_DIR / f"solver_{instance}_8h.json"

    baseline_row = load_runtime_result(instance, "600-second benchmark", 600, baseline_path)
    extended_row = load_runtime_result(instance, "configured 28,800-second run", 28800, extended_path)

    if baseline_row:
        extended_runtime_rows.append(baseline_row)
    if extended_row:
        extended_runtime_rows.append(extended_row)


df_extended_runtime = pd.DataFrame(extended_runtime_rows)
display(df_extended_runtime)
''')

code(r'''
# Extended runtime comparison chart.
# The chart compares feasible incumbents only; time-limit incumbents are not proven optima.
if not df_extended_runtime.empty:
    plot_df = df_extended_runtime.copy()
    plot_df["Best feasible incumbent"] = pd.to_numeric(plot_df["Best feasible incumbent"], errors="coerce")
    plot_df["Label"] = plot_df["Instance"].str.capitalize() + "\n" + plot_df["Run type"].str.replace("configured ", "", regex=False)

    fig, ax = plt.subplots(figsize=(10, 5))
    x = np.arange(len(plot_df))
    ax.bar(x, plot_df["Best feasible incumbent"])
    ax.set_xticks(x)
    ax.set_xticklabels(plot_df["Label"], rotation=0)
    ax.set_ylabel("Best feasible workstation count")
    ax.set_title("Extended MILP Runtime Experiment: Feasible Incumbents")

    for i, row in plot_df.iterrows():
        value = row["Best feasible incumbent"]
        if not pd.isna(value):
            ax.text(i, value + 0.4, str(int(value)), ha="center")
        if str(row["Solver status"]).lower() != "optimal" and not pd.isna(value):
            ax.text(i, value + 1.7, "Time Limit\nincumbent", ha="center", fontsize=9)

    plt.tight_layout()
    plt.show()
''')

md(r'''
## 7.3 Interpretation of the extended runtime experiment

The extended runtime experiment improves the feasible incumbents for both difficult line-design instances:

- For the `large` instance, the best feasible station count improves from **22** to **21**.
- For the `xlarge` instance, the best feasible station count improves from **37** to **36**.

However, both extended runs still end with solver status `Time Limit`. Therefore, the improved station
counts are **not proven optima**. They are better feasible incumbents supported by longer computation.
The lower bounds show that additional optimization potential may still exist, but CBC did not close the
proof gap within the configured extended runtime.

This is an important Operations Research result: increasing computation time can improve solution quality,
but larger assembly-line balancing instances remain computationally difficult. In practical planning, the
manager can use the improved incumbents as better line-design candidates while still understanding that
optimality has not been mathematically certified.
''')





md(r'''
## 7.4 Heuristic MIP-start / warm-start experiment — RPW start for CBC

This section implements the warm-start suggestion to use the heuristic solution as a starting solution
for the solver. In Part I, the RPW heuristic produces a feasible task-to-station assignment. This
assignment can be passed to the MILP solver as a **MIP start** / **warm start**.

The idea is branch-and-bound logic:

- A feasible heuristic assignment gives the solver an immediate **upper bound**.
- The assignment is passed as initial values for the binary variables $x_{ik}$ and $y_k$.
- The variables are **not fixed**; CBC is still free to improve the solution.
- If the heuristic incumbent is strong, CBC may prune branches earlier and solve faster.
- A warm start is not guaranteed to improve every instance; it must be tested empirically.

The experiment compares two solver modes under the same 600-second time limit:

| Mode | Meaning |
|---|---|
| Cold start | CBC starts without a heuristic incumbent |
| RPW warm start | CBC receives the RPW assignment as an initial feasible MIP start |

The warm-start results are stored separately in `results_warm_start/` so the main `Results/` benchmark
files remain unchanged.
''')

code(r'''
warm_start_comparison_path = first_existing(
    WARM_START_RESULTS_DIR / "warm_start_comparison.csv",
    ROOT / "warm_start_comparison.csv",
)
warm_start_json_path = first_existing(
    WARM_START_RESULTS_DIR / "warm_start_comparison.json",
    ROOT / "warm_start_comparison.json",
)

if warm_start_comparison_path:
    df_warm = pd.read_csv(warm_start_comparison_path, encoding="utf-8-sig")
    print("Loaded warm-start comparison:", warm_start_comparison_path)
else:
    df_warm = pd.DataFrame()
    print("Warm-start comparison CSV not found.")

if not df_warm.empty:
    # Standard report-facing columns.
    display_cols = [
        "instance", "mode", "time_limit_seconds", "solver_status",
        "workstations_used", "objective_value", "runtime_seconds",
        "warm_start_used", "warm_start_feasible", "warm_start_workstations",
        "mip_gap_percent"
    ]
    display_cols = [c for c in display_cols if c in df_warm.columns]
    df_warm_display = df_warm[display_cols].copy()
    if "runtime_seconds" in df_warm_display.columns:
        df_warm_display["runtime_seconds"] = pd.to_numeric(df_warm_display["runtime_seconds"], errors="coerce").round(4)
    display(df_warm_display)
''')

code(r'''
# Build a compact cold-vs-warm summary table.
if not df_warm.empty:
    compact_rows = []
    for instance in ["small", "medium", "large", "xlarge"]:
        sub = df_warm[df_warm["instance"].astype(str).str.lower() == instance]
        cold = sub[sub["mode"] == "cold_start"]
        warm = sub[sub["mode"] == "rpw_warm_start"]
        if cold.empty or warm.empty:
            continue
        cold = cold.iloc[0]
        warm = warm.iloc[0]
        cold_runtime = float(cold.get("runtime_seconds"))
        warm_runtime = float(warm.get("runtime_seconds"))
        runtime_change = (warm_runtime - cold_runtime) / cold_runtime * 100 if cold_runtime > 0 else None
        station_change = int(warm.get("workstations_used")) - int(cold.get("workstations_used"))
        compact_rows.append({
            "Instance": instance,
            "Cold status": cold.get("solver_status"),
            "Cold stations": cold.get("workstations_used"),
            "Cold runtime (s)": round(cold_runtime, 4),
            "Warm-start used": bool(warm.get("warm_start_used")),
            "Warm status": warm.get("solver_status"),
            "Warm stations": warm.get("workstations_used"),
            "Warm runtime (s)": round(warm_runtime, 4),
            "Station change": station_change,
            "Runtime change": f"{runtime_change:+.1f}%" if runtime_change is not None else "n/a",
        })
    df_warm_compact = pd.DataFrame(compact_rows)
    display(df_warm_compact)
''')

code(r'''
# Warm-start chart: cold runtime vs RPW warm-start runtime.
if "df_warm_compact" in globals() and not df_warm_compact.empty:
    plot_df = df_warm_compact.copy()
    x = np.arange(len(plot_df))
    width = 0.35

    fig, ax = plt.subplots(figsize=(11, 5))
    ax.bar(x - width / 2, plot_df["Cold runtime (s)"], width, label="Cold start")
    ax.bar(x + width / 2, plot_df["Warm runtime (s)"], width, label="RPW warm start")

    ax.set_xticks(x)
    ax.set_xticklabels([str(v).capitalize() for v in plot_df["Instance"]])
    ax.set_ylabel("Runtime seconds")
    ax.set_title("Part I MIP-start experiment: CBC cold start vs RPW warm start")
    ax.legend()

    for i, row in plot_df.iterrows():
        ax.text(i - width / 2, row["Cold runtime (s)"], f"{row['Cold stations']} st.", ha="center", va="bottom", fontsize=9)
        ax.text(i + width / 2, row["Warm runtime (s)"], f"{row['Warm stations']} st.", ha="center", va="bottom", fontsize=9)

    plt.tight_layout()
    plt.show()
''')

md(r'''
## 7.5 Interpretation of the RPW MIP-start experiment

The RPW warm-start experiment shows that the warm-start idea can be implemented successfully. The RPW
assignment is validated first and then passed to CBC as an initial incumbent. It is not fixed; the solver
can still improve it.

The results should be interpreted instance by instance:

- For `small`, both modes prove the same 8-station optimum, and the warm start is slightly faster.
- For `medium`, the effect is strong: the same proven 14-station optimum is reached much faster with the
  RPW warm start.
- For `large`, both modes end at the same 22-station time-limit incumbent under the 600-second limit.
- For `xlarge`, the cold start finds a better time-limit incumbent than the RPW warm-start run. This means
  the RPW start is feasible but not strong enough to improve the largest instance under the same time limit.

Therefore, the conclusion is not that warm starts are always better. The correct OR conclusion is:

> A heuristic MIP start can improve branch-and-bound performance when the heuristic incumbent is strong
> enough. In this project it clearly helps for the medium instance, but it is not automatically superior
> for all larger time-limited instances. The method is useful as a solver enhancement experiment, but the
> final reported solution should still be chosen by comparing solver status, incumbent quality, runtime,
> and gap/bound information.
''')



# =============================================================================
# 6. PART II RESULTS
# =============================================================================
md(r'''
---
# 8. Part II results — short-term mixed-model sequencing

Part II compares three approaches:

1. **Naive batching baseline:** products grouped by type; useful as a bad-but-simple reference.
2. **Goal Chasing heuristic:** fast level scheduling method.
3. **Buffer-MILP / selected solution:** exact MILP where useful; selected result may use a transparent
   Goal-Chasing fallback if the raw time-limited MILP incumbent is worse than the heuristic.

The notebook reports raw/selected distinction when available.
''')

code(r'''
scenarios = ["balanced", "imbalanced", "stressed"]
sizes = [10, 30, 100, 200]

heur_seq = {}
solv_seq = {}
for sc in scenarios:
    for size in sizes:
        h = safe_load_json(SEQ_RESULTS_DIR / f"mmsp_heuristic_{sc}_{size}.json")
        s = safe_load_json(SEQ_RESULTS_DIR / f"mmsp_solver_{sc}_{size}.json")
        if h:
            heur_seq[(sc, size)] = h
        if s:
            solv_seq[(sc, size)] = s

rows = []
for sc in scenarios:
    for size in sizes:
        h = heur_seq.get((sc, size), {})
        s = solv_seq.get((sc, size), {})
        hb = h.get("buffer_stats", {}) or {}
        nb = h.get("naive_buffer_stats", {}) or {}

        naive_peak = nb.get("peak_slots")
        gc_peak = hb.get("peak_slots")
        raw_peak = s.get("milp_raw_peak_slots", s.get("peak_buffer_slots"))
        selected_peak = s.get("selected_peak_slots", s.get("peak_buffer_slots"))
        selected_method = normalize_selected_method(s.get("selected_method", "MILP/CBC result"))
        fallback = s.get("gc_fallback_used", False)
        status = s.get("status")
        final_status = s.get("final_status", status)
        gap_display = fmt_gap_for_display(status, s.get("mip_gap_percent"), s.get("mip_gap_note", ""))

        rows.append({
            "Scenario": sc,
            "Orders": size,
            "Naive peak": naive_peak,
            "Goal Chasing peak": gc_peak,
            "MILP raw peak": raw_peak,
            "Selected peak": selected_peak,
            "Selected method": selected_method,
            "Fallback used": fallback,
            "MILP status": status,
            "Final status": final_status,
            "MIP gap display": gap_display,
            "MILP runtime (s)": round(float(s.get("runtime_seconds", 0)), 2) if s else None,
            "GC runtime": fmt_ms(h.get("runtime_ms")) if h else "n/a",
        })

df_part2 = pd.DataFrame(rows)
display(df_part2)
''')

code(r'''
# Improvement table using selected peak, not automatically raw MILP
summary_rows = []
for _, row in df_part2.iterrows():
    naive = row["Naive peak"]
    gc = row["Goal Chasing peak"]
    sel = row["Selected peak"]
    summary_rows.append({
        "Scenario": row["Scenario"],
        "Orders": row["Orders"],
        "GC saving vs naive": f"{(1 - gc/naive)*100:.1f}%" if naive and gc is not None else "n/a",
        "Selected saving vs naive": f"{(1 - sel/naive)*100:.1f}%" if naive and sel is not None else "n/a",
        "Selected method": row["Selected method"],
        "Final status": row["Final status"],
    })

df_part2_savings = pd.DataFrame(summary_rows)
display(df_part2_savings)
''')

code(r'''
# Safe Part II comparison chart
if not df_part2.empty:
    labels = [f"{r['Scenario'][:3].upper()}-{int(r['Orders'])}" for _, r in df_part2.iterrows()]
    x = np.arange(len(labels))
    width = 0.25
    fig, ax = plt.subplots(figsize=(15, 6))
    ax.bar(x - width, df_part2["Naive peak"], width, label="Naive batching")
    ax.bar(x, df_part2["Goal Chasing peak"], width, label="Goal Chasing")
    ax.bar(x + width, df_part2["Selected peak"], width, label="Selected solution (MILP or GC fallback)")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=45, ha="right")
    ax.set_ylabel("Peak buffer slots")
    ax.set_title("Part II: Peak Buffer Comparison — Naive vs Goal Chasing vs Selected Solution")
    ax.legend()

    for i, r in df_part2.iterrows():
        marker = "F" if r["Fallback used"] else ("*" if "Time" in str(r["MILP status"]) else "")
        if marker:
            ax.text(i + width, r["Selected peak"] + 0.15, marker, ha="center", fontsize=12, fontweight="bold")

    ax.text(0.01, 0.98, "* = CBC time limit, F = GC fallback selected", transform=ax.transAxes,
            va="top", fontsize=10, bbox=dict(boxstyle="round", facecolor="white", alpha=0.8))
    plt.tight_layout()
    plt.show()
''')

md(r'''
## 8.1 Part II interpretation

The correct interpretation is not that the MILP is always optimal. The correct interpretation is:

- When the MILP status is **Optimal**, the MILP result is proven optimal for the implemented objective.
- When the MILP status is **Time Limit**, the raw MILP sequence is a feasible incumbent, not a proof of optimality.
- If the raw time-limited MILP incumbent is worse than Goal Chasing, the selected result may use a clearly labeled **Goal-Chasing fallback**.
- Goal Chasing is very fast and often improves substantially over naive batching, but it is a heuristic and should not be claimed as universally better than every baseline in every possible case.

This is academically important because it prevents overclaiming and keeps the project defensible.
''')


# =============================================================================
# 7. BUFFER DYNAMICS AND SEQUENCE INVARIANCE
# =============================================================================
md(r'''
---
# 9. Why peak buffer is the correct Part II metric

The key mathematical correction in this project was replacing total overload with peak buffer pressure.

Total overload is useful as a **diagnostic demand-pressure metric**, but it should not be used to compare
sequences because it is sequence-invariant. Peak buffer pressure is sequence-dependent because the buffer
recurrence depends on the order of product arrivals.
''')

code(r'''
# Empirical check: total overload equality between GC and naive where fields exist
rows = []
for (sc, size), h in heur_seq.items():
    total = h.get("total_overload_sec")
    naive_total = h.get("naive_batch_overload_sec")
    rows.append({
        "Scenario": sc,
        "Orders": size,
        "GC total overload": total,
        "Naive total overload": naive_total,
        "Equal?": abs((total or 0) - (naive_total or 0)) < 1e-6 if total is not None and naive_total is not None else "not available",
    })

df_overload_invariance = pd.DataFrame(rows).sort_values(["Scenario", "Orders"])
display(df_overload_invariance)
''')


# =============================================================================
# 8. CT SENSITIVITY
# =============================================================================
md(r'''
---
# 10. Sensitivity analysis — fixed-line CT sensitivity

The CT sensitivity experiment answers a specific question:

> If the same 14-station medium line design is operated at different cycle times, how does peak buffer pressure change?

It does **not** re-solve Part I for each CT. Therefore, the correct title is:

**Fixed-line CT sensitivity of short-term sequencing buffer pressure.**
''')

code(r'''
ct_path = first_existing(RESULTS_DIR / "ct_sensitivity.json", ROOT / "ct_sensitivity.json")
ct_rows = safe_load_json(ct_path) if ct_path else None

if ct_rows:
    df_ct = pd.DataFrame(ct_rows)
    display(df_ct.head(12))
    print(f"Loaded CT sensitivity rows: {len(df_ct)}")
else:
    df_ct = pd.DataFrame()
    print("CT sensitivity file not found.")
''')

code(r'''
# CT sensitivity chart for 100-order cases if data exists
if not df_ct.empty:
    df100 = df_ct[df_ct["order_size"] == 100]
    fig, axes = plt.subplots(1, 3, figsize=(16, 5), sharey=True)
    for ax, sc in zip(axes, scenarios):
        sub = df100[df100["scenario"] == sc].sort_values("CT")
        x = np.arange(len(sub))
        w = 0.35
        ax.bar(x - w/2, sub["naive_peak"], w, label="Naive")
        ax.bar(x + w/2, sub["gc_peak"], w, label="Goal Chasing")
        ax.set_title(f"{sc.capitalize()} — 100 orders")
        ax.set_xticks(x)
        ax.set_xticklabels([f"CT={int(v)}" for v in sub["CT"]])
        ax.set_xlabel("Cycle time")
        ax.grid(axis="y", alpha=0.3)
        if ax is axes[0]:
            ax.set_ylabel("Peak buffer slots")
        ax.legend()
    fig.suptitle("Fixed 14-station line: faster takt generally increases buffer pressure")
    plt.tight_layout()
    plt.show()
''')

md(r'''
## 10.1 CT sensitivity interpretation

- At **CT = 150 s**, the fixed 14-station line is too tight; sequencing alone may not compensate.
- At **CT = 180 s**, the baseline project recommendation is evaluated.
- At **CT = 210 s**, the line has more slack and Goal Chasing can strongly reduce remaining pressure.
- At **CT = 240 s**, buffer pressure may disappear in this fixed-line experiment, but this also means a slower takt and lower output rate.

Therefore CT = 240 is not automatically "best"; it is more stable but less productive.
''')


# =============================================================================
# 9. STOCHASTIC PROCESSING-TIME ROBUSTNESS
# =============================================================================
md(r'''
---
# 11. Stochastic processing-time robustness analysis

The deterministic sequencing model assumes that every task time is exactly equal to its planned value.
In real PCB assembly, this is optimistic. Soldering, inspection, testing, handling, and rework-related
activities can vary from board to board. Therefore, this section adds a **stochastic processing-time
robustness analysis**.

This section does **not** re-optimize the line and does **not** overwrite the deterministic results. It
uses the already selected 14-station medium line and the already generated sequences, then simulates random
processing-time variation. The purpose is to answer the industrial question:

> If task times vary randomly in real production, does the sequencing recommendation still reduce buffer pressure?

## 11.1 Method

The simulation uses the 200-order cases as stress-test cases because they are the largest order books and
show buffer effects most clearly. The tested cases are:

| Scenario | Order size | Methods compared |
|---|---:|---|
| Balanced | 200 | Naive batching, Goal Chasing, Selected sequence |
| Imbalanced | 200 | Naive batching, Goal Chasing, Selected sequence |
| Stressed | 200 | Naive batching, Goal Chasing, Selected sequence |

For each scenario and method, the script runs **2000 Monte Carlo replications**. In each replication, task
times are randomly sampled from a lognormal distribution with the deterministic task time as the mean. The
coefficient of variation depends on the equipment category:

| Equipment category | Interpretation | CV used |
|---|---|---:|
| A | machine/soldering-related tasks | 0.10 |
| B | testing/inspection-related tasks | 0.12 |
| C | more manual/general tasks | 0.20 |

The lognormal distribution is used because processing times are strictly positive and can be right-skewed.
The random seed is fixed so that the experiment is reproducible.

## 11.2 Metrics

| Metric | Meaning |
|---|---|
| Deterministic peak | Peak buffer from the original fixed-time model |
| Mean stochastic peak | Average peak buffer over the 2000 simulated runs |
| Standard deviation | Variability of the simulated peak buffer |
| p95 | 95th percentile; about 95% of simulated runs are at or below this value |
| Maximum | Worst simulated peak buffer observed |
| P(>det) | Share of simulations where stochastic peak exceeds deterministic peak |

The p95 value is especially important for industrial buffer planning. If p95 is 41.63 slots, then about
95% of the 2000 simulated production runs stayed at or below 41.63 slots, while the worst 5% exceeded that
value.

## 11.3 Validation

The stochastic simulator was validated by setting all coefficients of variation to zero. With CV = 0, the
simulation reproduced the deterministic peak buffer exactly for all tested method/scenario combinations.
This confirms that the stochastic script is a faithful extension of the deterministic buffer calculation.
''')

code(r'''
stochastic_summary_path = first_existing(
    RESULTS_DIR / "stochastic_analysis_summary.csv",
    ROOT / "Results" / "stochastic_analysis_summary.csv",
    ROOT / "stochastic_analysis_summary.csv",
)
stochastic_json_path = first_existing(
    RESULTS_DIR / "stochastic_analysis.json",
    ROOT / "Results" / "stochastic_analysis.json",
    ROOT / "stochastic_analysis.json",
)

if stochastic_json_path:
    stochastic_config = safe_load_json(stochastic_json_path)
    print("Loaded stochastic JSON:", stochastic_json_path)
    if stochastic_config:
        print("Replications:", stochastic_config.get("replications"))
        print("Distribution:", stochastic_config.get("distribution"))
        print("CV by equipment:", stochastic_config.get("cv_by_equipment"))
        print("Fixed line:", stochastic_config.get("line"))
else:
    stochastic_config = None
    print("Stochastic JSON not found.")

if stochastic_summary_path:
    df_stochastic = pd.read_csv(stochastic_summary_path, encoding="utf-8-sig")
    display(df_stochastic)
else:
    df_stochastic = pd.DataFrame()
    print("Stochastic summary CSV not found.")
''')

code(r'''
# Build a compact report-facing stochastic summary from JSON if the CSV is not available
# or if different column naming is used.
if df_stochastic.empty and stochastic_config:
    rows = []
    for case in stochastic_config.get("cases", []):
        for method, stats in case.get("methods", {}).items():
            rows.append({
                "Scenario": case.get("scenario"),
                "Orders": case.get("order_size"),
                "Method": method,
                "Deterministic peak": stats.get("deterministic_peak_slots"),
                "Mean stochastic peak": stats.get("stochastic_mean_slots"),
                "Std": stats.get("stochastic_std_slots"),
                "p95": stats.get("stochastic_p95_slots"),
                "Max": stats.get("stochastic_max_slots"),
                "P(>det) %": stats.get("prob_exceed_deterministic_pct"),
                "MILP status": case.get("milp_status"),
                "Selected method": case.get("selected_method"),
                "Fallback used": case.get("gc_fallback_used"),
            })
    df_stochastic = pd.DataFrame(rows)
    display(df_stochastic)

if not df_stochastic.empty:
    # Standardize likely column names for the interpretation table.
    colmap = {
        "scenario": "Scenario",
        "order_size": "Orders",
        "method": "Method",
        "deterministic_peak_slots": "Deterministic peak",
        "stochastic_mean_slots": "Mean stochastic peak",
        "stochastic_std_slots": "Std",
        "stochastic_p95_slots": "p95",
        "stochastic_max_slots": "Max",
        "prob_exceed_deterministic_pct": "P(>det) %",
    }
    df_stochastic_display = df_stochastic.rename(columns={k: v for k, v in colmap.items() if k in df_stochastic.columns}).copy()

    keep_cols = [
        c for c in [
            "Scenario", "Orders", "Method", "Deterministic peak", "Mean stochastic peak",
            "Std", "p95", "Max", "P(>det) %"
        ] if c in df_stochastic_display.columns
    ]
    numeric_cols = [c for c in keep_cols if c not in ["Scenario", "Method"]]
    for c in numeric_cols:
        if c != "Orders":
            df_stochastic_display[c] = pd.to_numeric(df_stochastic_display[c], errors="coerce").round(3)
    display(df_stochastic_display[keep_cols])
''')

code(r'''
from IPython.display import Image, display as ipy_display

chart12_path = first_existing(
    FIG_DIR / "chart12_stochastic_robustness.png",
    ROOT / "chart12_stochastic_robustness.png",
)

print("Chart 12 — Stochastic robustness: deterministic vs mean vs p95 buffer pressure")
if chart12_path:
    ipy_display(Image(filename=str(chart12_path)))
else:
    print(f"  [Figure not found: {chart12_path}]")
''')

md(r'''
## 11.4 Stochastic interpretation

The stochastic results add a realistic robustness layer to the deterministic sequencing model.

First, sequencing still helps in the **average** case. For example, in the balanced 200-order case, the
mean stochastic peak buffer decreases from about 22.17 slots with naive batching to about 19.25 slots with
Goal Chasing/selected sequencing.

Second, deterministic buffer values can be too optimistic. In the stressed 200-order case, the selected
sequence has a deterministic peak of about 0.63 slots, but the mean stochastic peak is about 18.63 slots.
This large difference occurs because random slowdowns can cluster over several boards and temporarily fill
buffers, even when the planned deterministic sequence is smooth.

Third, the p95 values show upper-tail risk. The p95 should be interpreted as a bad-but-realistic planning
value: about 95% of the 2000 simulated runs are at or below p95, while the worst 5% are above it. Therefore,
a real factory should not size physical buffers only from deterministic peak values.

The academic conclusion is:

> Sequencing optimization reduces average buffer pressure, but stochastic task-time variation increases
> upper-tail buffer risk. Therefore, long-term line capacity decisions and short-term sequencing decisions
> must be evaluated together. For physical buffer sizing, p95 stochastic buffer pressure is more realistic
> than the deterministic peak alone.
''')


# =============================================================================
# 10. DEFECTS / REWORK ROBUSTNESS EXTENSION
# =============================================================================
md(r'''
---
# 12. Defects/rework robustness extension

The previous stochastic robustness experiment tested random task-time variation. The next realism
layer is **defects and rework**. In a real PCB assembly line, some boards require additional work
after soldering, inspection/testing, or manual assembly. This additional work creates extra station
processing time and can increase buffer pressure even when the planned deterministic sequence is smooth.

This extension keeps the same fixed 14-station medium line and the same 200-order stress-test cases. It
then adds random defect/rework events to the stochastic simulation.

## 12.1 Method

For each Monte Carlo replication:

1. Task times are sampled from the same lognormal distributions used in the stochastic robustness analysis.
2. For each product-station visit, a defect/rework event may occur.
3. If rework occurs, extra processing time is added to that station.
4. The buffer recurrence is updated and peak buffer pressure is recorded.

The tested methods are:

| Method | Meaning |
|---|---|
| Naive | products are grouped by type |
| Goal Chasing | level-scheduling heuristic sequence |
| Selected | final selected sequence from the Part II reporting logic |

The tested cases are the 200-order balanced, imbalanced, and stressed scenarios. The extension uses
synthetic defect and rework assumptions because real defect logs are not available. Therefore, the
results should be interpreted as a realism stress test, not as calibrated factory prediction.

## 12.2 Defect/rework assumptions

| Parameter | Meaning | Value used |
|---|---|---:|
| Defect probability A | soldering/machine-related station visit | 0.012 |
| Defect probability B | testing/inspection-related station visit | 0.020 |
| Defect probability C | manual/general station visit | 0.015 |
| Rework time factor A | mean rework time as share of station load | 0.35 |
| Rework time factor B | mean rework time as share of station load | 0.45 |
| Rework time factor C | mean rework time as share of station load | 0.25 |
| Rework time CV | variability of the rework-time distribution | 0.40 |

Product-specific risk multipliers are also used to reflect that more complex or certified PCB variants
may have higher quality/rework risk. These assumptions are saved in the JSON result file so that the
experiment is transparent and reproducible.

## 12.3 Metrics

| Metric | Meaning |
|---|---|
| Deterministic peak | original fixed-time peak buffer pressure |
| Stochastic-only mean | random task-time variation without defects/rework |
| Defects/rework mean | random task times plus defect/rework events |
| Defects/rework p95 | upper-tail planning value under defect/rework uncertainty |
| Mean rework events | average number of rework events per simulated production run |
| Mean saving vs naive | percentage reduction in mean defects/rework peak compared with naive batching |
''')

code(r'''
defects_rework_summary_path = first_existing(
    RESULTS_DIR / "defects_rework_summary.csv",
    ROOT / "Results" / "defects_rework_summary.csv",
    ROOT / "defects_rework_summary.csv",
)
defects_rework_json_path = first_existing(
    RESULTS_DIR / "defects_rework_analysis.json",
    ROOT / "Results" / "defects_rework_analysis.json",
    ROOT / "defects_rework_analysis.json",
)

if defects_rework_json_path:
    defects_rework_config = safe_load_json(defects_rework_json_path)
    print("Loaded defects/rework JSON:", defects_rework_json_path)
    if defects_rework_config:
        print("Replications:", defects_rework_config.get("replications"))
        print("Fixed line:", defects_rework_config.get("fixed_line"))
        assumptions = defects_rework_config.get("assumptions", {})
        print("Defect probabilities:", assumptions.get("defect_probability_by_equipment"))
        print("Rework time factors:", assumptions.get("rework_time_factor_by_equipment"))
        print("Calibration note:", assumptions.get("calibration_note"))
else:
    defects_rework_config = None
    print("Defects/rework JSON not found.")

if defects_rework_summary_path:
    df_defects_rework = pd.read_csv(defects_rework_summary_path, encoding="utf-8-sig")
    print("Loaded defects/rework summary:", defects_rework_summary_path)
else:
    df_defects_rework = pd.DataFrame()
    print("Defects/rework summary CSV not found.")

if not df_defects_rework.empty:
    display_cols = [
        "scenario", "order_size", "method",
        "deterministic_peak_slots",
        "stochastic_only_mean_slots",
        "defects_rework_mean_slots",
        "defects_rework_p95_slots",
        "defects_rework_max_slots",
        "mean_rework_events",
        "mean_rework_seconds",
        "mean_saving_vs_naive_pct",
        "p95_saving_vs_naive_pct",
        "milp_status", "selected_method", "gc_fallback_used",
    ]
    display_cols = [c for c in display_cols if c in df_defects_rework.columns]
    df_defects_display = df_defects_rework[display_cols].copy()
    for c in df_defects_display.columns:
        if c not in ["scenario", "method", "milp_status", "selected_method"] and c != "gc_fallback_used":
            df_defects_display[c] = pd.to_numeric(df_defects_display[c], errors="coerce")
            if pd.api.types.is_numeric_dtype(df_defects_display[c]):
                df_defects_display[c] = df_defects_display[c].round(3)
    display(df_defects_display)
''')

code(r'''
# Compact report-facing comparison: Naive vs Goal Chasing vs Selected under defects/rework.
if "df_defects_rework" in globals() and not df_defects_rework.empty:
    compact_rows = []
    for scenario in ["balanced", "imbalanced", "stressed"]:
        sub = df_defects_rework[df_defects_rework["scenario"].astype(str).str.lower() == scenario]
        for method in ["Naive", "GoalChasing", "Selected"]:
            row = sub[sub["method"] == method]
            if row.empty:
                continue
            row = row.iloc[0]
            compact_rows.append({
                "Scenario": scenario,
                "Method": "Goal Chasing" if method == "GoalChasing" else method,
                "Deterministic peak": round(float(row["deterministic_peak_slots"]), 3),
                "Stochastic-only mean": round(float(row["stochastic_only_mean_slots"]), 3),
                "Defects/rework mean": round(float(row["defects_rework_mean_slots"]), 3),
                "Defects/rework p95": round(float(row["defects_rework_p95_slots"]), 3),
                "Mean rework events": round(float(row["mean_rework_events"]), 2),
                "Mean saving vs naive": f"{float(row['mean_saving_vs_naive_pct']):.1f}%",
            })
    df_defects_compact = pd.DataFrame(compact_rows)
    display(df_defects_compact)
''')

code(r'''
from IPython.display import Image, display as ipy_display

chart13_path = first_existing(
    FIG_DIR / "chart13_defects_rework_robustness.png",
    ROOT / "chart13_defects_rework_robustness.png",
)

print("Chart 13 — Defects/rework robustness extension")
if chart13_path:
    ipy_display(Image(filename=str(chart13_path)))
else:
    print(f"  [Figure not found: {chart13_path}]")
''')

md(r'''
## 12.4 Defects/rework interpretation

The defects/rework extension confirms the realism point: random task-time variation alone is
not the only source of production risk. Quality-related rework also increases buffer pressure.

In the 2000-replication experiment, defects/rework increase the mean peak buffer pressure compared with
the stochastic-only case in every scenario. The p95 values are much higher than the deterministic peaks,
which means physical buffer planning should not rely only on deterministic sequence results.

The sequencing recommendation remains useful in the mean-value sense. Goal Chasing and the selected
sequence usually reduce mean defects/rework peak buffer pressure compared with naive batching. However,
the p95 values can be very close across methods. This shows that rework uncertainty creates upper-tail
risk that cannot be fully removed by sequencing alone.

The academic conclusion is:

> The stochastic model now includes both normal task-time variation and random defects/rework. Defects and
> rework increase buffer risk and show why real defect probabilities, rework frequencies, and rework times
> are required for industrial calibration. Sequencing still helps reduce average buffer pressure, but
> quality-related rework can dominate the upper-tail risk.
''')


# =============================================================================
# 10. VISUAL ASSETS NOTE
# =============================================================================
md(r'''
---
# 13. Notes on chart files

The chart wording has been corrected to avoid overclaiming and to match the final result logic.

| Chart | Final interpretation |
|---|---|
| Chart 5 | Uses `MILP/CBC incumbent` wording and separates proven optimal station counts from feasible incumbents in the Part I table |
| Chart 8 | Labels total overload as sequence-invariant station demand pressure, not sequencing quality |
| Chart 9 | Reports selected solution values and distinguishes MILP incumbent from GC fallback |
| Chart 10 | Shows dynamic buffer fill-and-empty behavior for naive batching versus Goal Chasing |
| Chart 11 | States that CT sensitivity uses the fixed 14-station medium line and does not re-solve Part I |
| Chart 12 | Shows stochastic robustness: deterministic peak, stochastic mean, and stochastic p95 buffer pressure |
| Chart 13 | Shows defects/rework robustness: p95 buffer pressure under random task times plus rework events |

The notebook tables and regenerated figures are consistent: time-limit results are not described as proven optima, and selected/fallback results are labelled explicitly.
''')



md(r'''
## 13.1 Embedded chart PNG files

The following cell displays the final polished charts from the `figures/` folder.
These are the corrected visual assets generated by `utils/visualizer.py` and
`run_ct_sensitivity.py`. They are embedded here so the exported PDF contains the
same charts stored in the repository.
''')

code(r'''
from IPython.display import Image, display as ipy_display

chart_files = [
    ("Chart 1 — Precedence graph (small instance)", "chart1_precedence_small.png"),
    ("Chart 2a — Assignment: Solver (medium)", "chart2_assignment_medium_solver.png"),
    ("Chart 2b — Assignment: Heuristic (medium)", "chart2_assignment_medium_heuristic.png"),
    ("Chart 3a — Workload balance: Solver (medium)", "chart3_workload_medium_solver.png"),
    ("Chart 3b — Workload balance: Heuristic (medium)", "chart3_workload_medium_heuristic.png"),
    ("Chart 4 — Runtime comparison", "chart4_runtime_comparison.png"),
    ("Chart 5 — Solution quality (MILP/CBC incumbent vs RPW)", "chart5_solution_quality.png"),
    ("Chart 6 — Ergonomic heatmap (medium, solver)", "chart6_ergonomic_medium_solver.png"),
    ("Chart 7a — Sequence strip: imbalanced / 10 orders", "chart7_sequence_imbalanced_10.png"),
    ("Chart 7b — Sequence strip: imbalanced / 30 orders", "chart7_sequence_imbalanced_30.png"),
    ("Chart 8a — Sequence-invariant demand pressure: 10 orders", "chart8_overload_by_station_10_heuristic.png"),
    ("Chart 8b — Sequence-invariant demand pressure: 30 orders", "chart8_overload_by_station_30_heuristic.png"),
    ("Chart 9 — MMSP comparison: Naive vs GC vs Selected solution", "chart9_mmsp_comparison.png"),
    ("Chart 10a — Buffer dynamics: imbalanced / 10 orders", "chart10_buffer_dynamics_imbalanced_10.png"),
    ("Chart 10b — Buffer dynamics: imbalanced / 30 orders", "chart10_buffer_dynamics_imbalanced_30.png"),
    ("Chart 11 — CT sensitivity (fixed 14-station line)", "chart11_ct_sensitivity.png"),
    ("Chart 12 — Stochastic robustness analysis", "chart12_stochastic_robustness.png"),
    ("Chart 13 — Defects/rework robustness extension", "chart13_defects_rework_robustness.png"),
]

for title, filename in chart_files:
    path = FIG_DIR / filename
    print(f"\n{title}")
    if path.exists():
        ipy_display(Image(filename=str(path)))
    else:
        print(f"  [Figure not found: {path}]")
''')

# =============================================================================
# 10. LIMITATIONS AND POSSIBLE EXTENSIONS
# =============================================================================
md(r'''
---
# 14. Limitations and possible extensions

## 14.1 Technical limitations

| Limitation | Meaning | Possible extension |
|---|---|---|
| Synthetic data | Durations and product multipliers are generated, not measured | Calibrate with real time-study data |
| Deterministic optimization model | The MILP itself is deterministic; stochastic variation is evaluated afterward by simulation | Future robust/stochastic optimization model |
| No setup/changeover times | Switching product types has no penalty | Add sequence-dependent setup matrix |
| Infinite/soft buffer | Buffer pressure is measured, but physical capacity is not enforced | Add finite buffer capacity constraints |
| CBC time limits | Some cases are feasible incumbents only; extended runs improve incumbents but still may not prove optimality | Use Gurobi/CPLEX or decomposition |
| Fixed-line CT sensitivity | CT changes do not re-solve Part I | Re-optimize line design for each CT |

## 14.2 Reporting fixes already completed

The main solver-reporting risks have been corrected in the current result files.

| Completed fix | Current meaning |
|---|---|
| Time-limit MIP gaps | Time-limit runs report `mip_gap_percent = null` and display `n/a` when CBC/PuLP does not expose a reliable bound |
| Extended MILP runtime comparison | Separate `results_8h/` files compare 600-second and configured 28,800-second Part I incumbents for large/xlarge |
| RPW MIP-start experiment | `run_warm_start_experiment.py` compares cold-start CBC with CBC initialized by the RPW heuristic assignment |
| Stochastic robustness analysis | `run_stochastic_analysis.py` evaluates task-time variability using Monte Carlo simulation for the 200-order stress-test cases |
| Defects/rework robustness extension | `run_defects_rework_analysis.py` evaluates quality-related rework events and extra processing time under Monte Carlo simulation |
| Best-bound metadata | Solver result JSONs include best-bound fields or explanatory notes where applicable |
| Selected sequence auditability | Part II solver JSONs now include explicit `selected_sequence` in addition to backward-compatible `sequence` |
| Fallback transparency | Raw MILP results, selected results, and Goal-Chasing fallback cases are reported separately |

''')



md(r'''
## 14.3 Calibration plan — real data needed for industrial application

The current model is useful as an Operations Research decision-support prototype, but it is based on
synthetic data and mostly deterministic optimization assumptions. The next industrial step is **calibration**:
replace generated parameters with measured factory data and validate whether the model reproduces real
shop-floor behavior.

Calibration does not mean changing the model idea. It means replacing assumptions such as "task T001 takes
42 seconds" or "product mix is 10% per variant" with data measured from a real PCB assembly environment.
The table below lists the real data that would be needed to make the model more realistic.

| Model area | Current assumption | Real data needed for calibration | Possible data source | How it improves the model |
|---|---|---|---|---|
| Task processing times | Synthetic deterministic task durations | Measured processing time for each task and product variant | Time study, MES logs, barcode/RFID timestamps, operator observations | Replaces generated task durations with real mean times |
| Processing-time variability | Assumed CV values by equipment type | Mean, standard deviation, percentiles, and distribution shape per task | Repeated time measurements, MES timestamp history | Calibrates stochastic simulation instead of using assumed variability |
| Precedence relations | Synthetic precedence network | Real routing and work-instruction order of operations | Standard operating procedures, process plans, engineering routing sheets | Validates which tasks must occur before others |
| Product mix | Long-term artificial product shares | Historical demand shares by PCB variant | ERP/MRP sales orders and production history | Calibrates the long-term average mix used in Part I |
| Weekly order books | Balanced/imbalanced/stressed synthetic scenarios | Real weekly or daily production orders by product type | ERP/MES production schedule | Replaces artificial order books with actual short-term demand |
| Equipment compatibility | Simplified A/B/C categories | Real machine/tool requirement per task | Equipment master data, shop-floor audit, process engineers | Calibrates which tasks can be assigned to which station type |
| Skill requirements | Synthetic skill level 1/2 | Required certifications or experience level per task | HR skill matrix, supervisor assessment, training records | Makes worker/station feasibility more realistic |
| Ergonomic load | Synthetic ergonomic score | Real ergonomic risk scores per task | REBA/RULA assessment, internal safety evaluation | Calibrates ergonomic station constraints |
| Station layout and walking | Not explicitly modeled | Distances, walking times, workstation layout, material presentation | Layout drawings, spaghetti diagrams, time observations | Adds handling and movement realism |
| Physical buffer capacity | Soft/infinite buffer pressure metric | Actual buffer space between stations and WIP limits | Factory layout, racks/trolleys capacity, WIP policy | Allows finite-buffer constraints, blocking, and starvation analysis |
| Defects and rework | Not explicitly modeled | Defect probability and rework time by task/product | Quality inspection logs, repair/rework records | Adds quality-related workload and uncertainty |
| Changeover/setup times | No sequence-dependent setup penalty | Setup time when switching product families or equipment states | Setup logs, operator observations, MES events | Enables sequence-dependent setup modeling |
| Machine downtime | Not modeled | Failure frequency, repair times, planned maintenance | Maintenance logs, machine event logs | Adds availability and disruption realism |
| Shift calendar and breaks | Simplified 8-hour shift | Breaks, meetings, shift patterns, overtime rules | HR/production calendar | Converts theoretical capacity into real available capacity |

## 14.4 Calibration workflow

A realistic follow-up study would use the following workflow:

1. **Collect real data** from ERP/MES systems, work instructions, time studies, quality logs, and layout audits.
2. **Clean and structure the data** into the same input format used by this project: tasks, durations,
   precedence arcs, products, order books, equipment, skills, and station constraints.
3. **Estimate parameters** such as mean task time, variability, product mix, setup times, defect rates, and
   downtime distributions.
4. **Validate the deterministic model** by checking whether predicted station loads and bottlenecks match the
   real factory's observed bottlenecks.
5. **Validate the stochastic simulation** by comparing simulated p95/max buffer pressure with observed WIP and
   waiting-time behavior.
6. **Re-run optimization and sensitivity analysis** with calibrated parameters.
7. **Discuss implementation feasibility** with production planners, supervisors, and operators.

## 14.5 Minimum calibration dataset

For a first real industrial calibration, the minimum required dataset would be:

| Minimum data item | Why it is essential |
|---|---|
| Real task list and precedence graph | Defines the real assembly process |
| 30–50 repeated time observations per important task/product family | Estimates mean and variability of processing times |
| Real weekly order history for several weeks | Calibrates balanced, imbalanced, and stressed demand cases |
| Equipment and skill matrix | Makes station assignment constraints realistic |
| Observed WIP/buffer levels or waiting times | Validates whether the buffer model predicts real bottlenecks |

With these data, the project could move from a synthetic OR prototype to a calibrated factory decision-support
model. The model would then answer not only "what is a good design for our generated data?" but also "what
would be a good design and sequence for this actual PCB assembly line?"
''')

# =============================================================================
# 12. RECOMMENDATION
# =============================================================================
md(r'''
---
# 15. Current managerial recommendation

## Part I — strategic line design

Use the **Part I MILP** for strategic line design because station count is a long-term capacity decision.
The RPW heuristic is useful for fast what-if analysis, but the MILP gives better quality and proof of
optimality when it solves.

## Part II — weekly sequencing

Avoid naive batching when possible. Use **Goal Chasing** for fast operational scheduling because it is
feasible and very fast. Use the **Buffer-MILP** for small order books or as a weekly benchmark when
computation time is available.

For time-limit cases, communicate the result honestly:

> "CBC found a feasible sequence within the time limit, but did not prove optimality. The selected result
> may use a transparent Goal-Chasing fallback if the raw MILP incumbent is worse."

## Stochastic robustness recommendation

Use the stochastic analysis as a robustness check, not as a replacement for the deterministic MILP. The
deterministic model shows the planned sequence performance under mean task times. The stochastic simulation
shows how risky the same sequence becomes when real processing times vary. For physical buffer planning,
managers should consider mean and p95 stochastic buffer pressure, not only deterministic peak buffer slots.

## Calibration recommendation

Before implementing the model in a real factory, calibrate it with measured production data. The most important
calibration inputs are real task times, processing-time variability, routing/precedence data, product-mix history,
weekly order books, equipment and skill matrices, physical buffer capacities, defect/rework rates, setup times,
and downtime records. Without these data, the model should be presented as a realistic synthetic decision-support
prototype, not as a validated factory model.

## Practical decision-support message

The production manager should not only ask how many workstations are needed. They should also ask how
weekly demand is sequenced. The same 14-station line can behave very differently under balanced,
imbalanced, and stressed order books. Sequencing is therefore a real operational decision, not only a
technical detail.
''')


# =============================================================================
# 16. CONCLUSION AND REFERENCES
# =============================================================================
md(r'''
---
# 16. Conclusion

This current project version already satisfies the main Operations Research structure:

1. A real manufacturing decision problem is formulated.
2. A realistic synthetic PCB data model is used.
3. The long-term line-design problem is solved with a MILP and compared with RPW.
4. The short-term mixed-model sequencing problem is solved with Goal Chasing and Buffer-MILP.
5. Solver stress is demonstrated through time-limit cases and extended-runtime comparison.
6. The extended MILP experiment shows that longer runtime improves feasible incumbents for large/xlarge, but does not prove optimality.
7. The key mathematical insight — total overload is sequence-invariant — is identified and corrected.
8. Sensitivity analysis shows the importance of cycle time.
9. Solver-versus-heuristic reporting is presented explicitly, including optimality status, incumbents, heuristic roles, and fallback logic.
10. A calibration plan identifies the real factory data required to replace synthetic and deterministic assumptions.
11. Limitations, completed reporting fixes, and possible extensions are documented honestly.

The project is therefore strong conceptually and computationally. The literature review, data dictionary,
solver-versus-heuristic reporting, fallback logic, stochastic robustness analysis, calibration plan, and
corrected chart wording are documented in a final, reproducible notebook/report.
''')

md(r'''
---
# 17. Reference list used for project framing

## Assembly line balancing and OR foundations

- Helgeson, W. B., & Birnie, D. P. (1961). Assembly line balancing using the ranked positional weight technique. Journal of Industrial Engineering, 12(6), 394–398.
- Baybars, I. (1986). A survey of exact algorithms for the simple assembly line balancing problem. Management Science, 32(8), 909–932.
- Scholl, A., & Becker, C. (2006). State-of-the-art exact and heuristic solution procedures for simple assembly line balancing. European Journal of Operational Research, 168(3), 666–693.
- Boysen, N., Fliedner, M., & Scholl, A. (2007). A classification of assembly line balancing problems. European Journal of Operational Research, 183(2), 674–693.
- Peeters, M., & Degraeve, Z. (2006). A linear programming based lower bound for SALBP. European Journal of Operational Research, 168(3), 716–731.

## Mixed-model assembly, sequencing, buffers, and WIP

- Thomopoulos, N. T. (1967). Line balancing-sequencing for mixed-model assembly. Management Science, 14(2), 59–75.
- Miltenburg, J. (1989). Level schedules for mixed-model assembly lines in JIT production systems. Management Science, 35(2), 192–207.
- Yano, C. A., & Rachamadugu, R. (1991). Sequencing to minimize work overload in assembly lines with product options. Management Science, 37(5), 572–586.
- Boysen, N., Fliedner, M., & Scholl, A. (2009). Sequencing mixed-model assembly lines: survey, classification and model critique. European Journal of Operational Research, 192(2), 349–373.
- Hopp, W. J., & Spearman, M. L. (2008). Factory Physics (3rd ed.). Waveland Press.

## PCB / SMT production-process and PCB assembly-line literature

- Crama, Y., Kolen, A. W. J., Oerlemans, A. G., & Spieksma, F. C. R. (1990). Throughput rate optimization in the automated assembly of printed circuit boards. Annals of Operations Research, 26, 455–480.
- Sawik, T. (2002). Balancing and scheduling of surface mount technology lines. International Journal of Production Research, 40(9), 1973–1991.
- Lapierre, S. D., Debargis, L., & Soumis, F. (2000). Balancing printed circuit board assembly line systems. International Journal of Production Research, 38(16), 3899–3911.
- Rong, A., Figueira, G., & Koren, Y. (2011). Modeling the machine configuration and line-balancing problem of a PCB assembly line with modular placement machines. The International Journal of Advanced Manufacturing Technology, 54, 349–360.
- Groover, M. P. (2012). Fundamentals of Modern Manufacturing: Materials, Processes, and Systems (5th ed.). Wiley.
- IPC. IPC-A-610 / J-STD-001 standards for electronic assemblies and soldered electrical/electronic assemblies.

## Stochastic simulation and production variability

- Law, A. M. (2015). Simulation Modeling and Analysis (5th ed.). McGraw-Hill.
- Hopp, W. J., & Spearman, M. L. (2008). Factory Physics (3rd ed.). Waveland Press.

## Software documentation

- PuLP documentation.
- CBC solver documentation.
''')


# =============================================================================
# SAVE NOTEBOOK
# =============================================================================
nb.cells = cells
nb.metadata = {
    "kernelspec": {
        "display_name": "Python 3",
        "language": "python",
        "name": "python3",
    },
    "language_info": {
        "name": "python",
        "pygments_lexer": "ipython3",
    },
}

output_path = Path("main.ipynb")
with open(output_path, "w", encoding="utf-8") as f:
    nbf.write(nb, f)

print(f"Notebook created successfully: {output_path}")
print(f"Total cells: {len(cells)}")
print("\nRecommended next steps:")
print("  1. Put create_notebook.py in the project root if it is not already there.")
print("  2. Run: python create_notebook.py")
print("  3. Open main.ipynb and Run All.")
print("  4. Verify charts/tables, then export the final notebook/report to PDF.")
