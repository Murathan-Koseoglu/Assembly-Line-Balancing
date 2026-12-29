# Assembly Line Balancing and Mixed-Model Sequencing

[![tests](https://github.com/Murathan-Koseoglu/Assembly-Line-Balancing/actions/workflows/tests.yml/badge.svg)](https://github.com/Murathan-Koseoglu/Assembly-Line-Balancing/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.10%20%7C%203.12-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

How many workstations does a PCB assembly line need, and in which order should 10 product
variants run through it? This project answers both questions with mixed-integer programming,
compares the results with fast heuristics, and stress-tests them with Monte Carlo simulation.

![Stations needed by MILP and by the RPW heuristic](figures/chart5_solution_quality.png)

## Results

**Line design.** The MILP minimizes the number of stations at a 180-second cycle time, subject to
precedence, equipment, skill, ergonomic and capacity limits. The Ranked Positional Weight (RPW)
heuristic solves the same instances in milliseconds.

| Instance | MILP, 10 min | MILP, 8 h | Lower bound | RPW heuristic |
| --- | ---: | ---: | ---: | ---: |
| 20 tasks | **8** (optimal) | – | 8 | 11 |
| 40 tasks | **14** (optimal) | – | 14 | 14 |
| 70 tasks | 22 | **21** | 20 | 24 |
| 100 tasks | 37 | **36** | 33 | 43 |

**Sequencing.** On the 14-station line, the order of a 200-board week changes the peak buffer a lot.
"Best" is the Buffer-MILP result, or Goal Chasing where the MILP hit its 120-second limit with a worse one.

| Weekly demand | Batching | Goal Chasing | Best | Reduction |
| --- | ---: | ---: | ---: | ---: |
| Balanced | 11.64 slots | 1.16 | 1.16 | 90 % |
| One product surges to 30 % | 24.17 slots | 17.35 | 17.35 | 28 % |
| One heavy product at 50 % | 6.40 slots | 0.92 | 0.63 | 90 % |

**Uncertainty.** With random task times (2,000 replications), good sequencing still lowers the *average*
peak buffer by 5–13 %, but the 95th percentile barely moves. A buffer sized on the deterministic
plan would be far too small, so capacity should be based on simulated p95 values.

![Peak buffer and runtime by sequencing method](figures/chart9_mmsp_comparison.png)

## Method

```mermaid
flowchart LR
    A[Tasks, precedence,<br/>product mix] --> B[Part I: line design<br/>MILP and RPW]
    B -->|14-station line| C[Part II: sequencing<br/>Buffer-MILP and Goal Chasing]
    O[Weekly order books] --> C
    C --> D[Robustness<br/>cycle time, random task times, rework]
```

Total overload turns out to be the same for every production order, so it cannot rank sequences.
The sequencing model therefore minimizes peak buffer pressure, which does depend on the order.

Details: [mathematical model](docs/mathematical_model.md) · [solver](docs/solver.md) ·
[heuristics](docs/heuristics.md) · [recommendation for planners](docs/recommendation.md) ·
[full analysis notebook](notebooks/analysis.ipynb)

## Run it

```bash
git clone https://github.com/Murathan-Koseoglu/Assembly-Line-Balancing.git
cd Assembly-Line-Balancing
python -m pip install -r requirements.txt
python -m pytest
```

The tests take a few seconds. They re-check every recorded line design against all constraints with
code that is independent of the solver, and re-compute the reported peak buffers.

| Script | What it does | Runtime |
| --- | --- | --- |
| `experiments/run_line_balancing.py` | Part I for all four instances, charts 1–6 | 20+ min |
| `experiments/run_sequencing.py` | Part II for 12 order books, charts 7–10 | about 20 min |
| `experiments/run_ct_sensitivity.py` | Cycle times from 150 to 240 s | seconds |
| `experiments/run_stochastic_analysis.py` | Random task times | 1–2 min |
| `experiments/run_defects_rework_analysis.py` | Random defects and rework | 2–3 min |
| `experiments/run_warm_start.py` | CBC with and without an RPW start | about 40 min |

All results are committed, so nothing has to be re-run to inspect them. Station counts at a time
limit can differ slightly on other hardware.

## Repository

```text
solver/       MILP models for line balancing and sequencing (PuLP, CBC)
heuristic/    Ranked Positional Weight and Goal Chasing
experiments/  Scripts that produce everything in results/ and figures/
data/         Synthetic instances, product catalogue, order books and their generators
results/      Recorded solutions and simulation summaries (JSON, CSV)
notebooks/    Analysis notebook with all tables and charts
tests/        Feasibility and consistency checks
```

## Limitations

- All data is synthetic. The numbers show how the methods behave, not savings in a real factory.
- The 70- and 100-task results are the best designs found, not proven optima.
- Changeover times and blocking from full buffers are not modelled.

## Context

Academic project for the course *Operations Research* in Industrial Engineering at Hochschule Bielefeld (HSBI),
summer semester 2026, completed by a group of five.
Released under the [MIT License](LICENSE).
