# Assembly Line Balancing & Mixed-Model Production Sequencing

**Operations Research · Python · Mixed-Integer Linear Programming · Production Planning · Simulation & Analytics**

A two-stage Operations Research project investigating how to design and operate a flexible **printed circuit board (PCB) assembly line**. It combines long-term workstation assignment with short-term production sequencing, and evaluates optimization quality, computation time, production-flow sensitivity, and robustness under uncertainty.

The project uses **synthetic manufacturing instances**, not confidential factory data or a validated industrial deployment.

## Engineering Objectives

| Planning horizon | Decision problem | Methods | Operational goal |
| --- | --- | --- | --- |
| **Strategic line design** | Assign assembly tasks to workstations | MILP with PuLP/CBC; Ranked Positional Weight (RPW) | Minimize the number of workstations while respecting production constraints |
| **Operational sequencing** | Choose the production order of PCB product variants | Naive batching; Goal Chasing; Buffer-MILP | Reduce peak inter-station buffer pressure on a fixed line |

The two stages connect **manufacturing system design** with **production scheduling and material-flow management**.

## 1. Assembly Line Balancing

The line-design model considers task precedence, a baseline **180-second cycle time**, equipment compatibility, required worker skills, ergonomic limits, and workstation task capacity. A mixed-integer linear programming (MILP) formulation is compared with an RPW construction heuristic.

### Baseline computational results

| Test instance | Tasks | MILP/CBC stations | RPW stations | MILP/CBC status |
| --- | ---: | ---: | ---: | --- |
| Small | 20 | **8** | 11 | **Optimal** |
| Medium | 40 | **14** | 14 | **Optimal** |
| Large | 70 | 22 | 24 | Time limit |
| Extra-large | 100 | 37 | 43 | Time limit |

**Interpretation:** Only the small and medium cases are proven optimal. The reported large and extra-large MILP solutions are **feasible incumbents at the time limit**, not verified global optima. Extended runtime experiments improved those incumbents to **21** and **36** stations respectively, still without a proof of optimality.

![Line-balancing solution quality comparison](figures/chart5_solution_quality.png)

The project also evaluates **RPW-based MIP starts (warm starts)** versus cold-start CBC. Warm starts accelerate some instances but do not consistently improve every time-limited solve.

## 2. Mixed-Model Production Sequencing

Using a fixed **14-station medium-instance line**, the second model sequences weekly demand for **10 PCB variants**. It compares naive batching, the **Goal Chasing heuristic**, and a **Buffer-MILP** approach across balanced, imbalanced, and stressed order books.

The objective is **peak buffer pressure**, because the timing of workload accumulation varies with product order. The project distinguishes raw solver solutions from selected solutions and heuristic fallbacks when optimization reaches time limits.

![Sequencing-method comparison](figures/chart9_mmsp_comparison.png)

## 3. Experiments and Robustness Analysis

The computational study includes:

- **Scalability and solver performance:** task instances from 20 to 100 tasks; heuristic versus MILP; time-limited and extended CBC runs.
- **Warm starts:** RPW feasible assignments supplied as MIP starts to CBC.
- **Cycle-time sensitivity:** influence of alternative cycle times on line design and buffer performance.
- **Stochastic processing times:** Monte Carlo evaluation of variable task durations, with **2,000 replications** in the recorded analysis.
- **Defects and rework:** a synthetic extension introducing additional processing time from random quality events, also evaluated with **2,000 replications**.

These experiments provide **decision-support insights** rather than measured factory performance improvements.

## Technologies and Skills Demonstrated

| Competency | Techniques and tools |
| --- | --- |
| **Operations Research** | SALBP-1, mixed-model production sequencing, constrained optimization |
| **Mathematical Optimization** | Mixed-Integer Linear Programming, PuLP, CBC, MIP starts, time limits and solver status interpretation |
| **Heuristic Algorithms** | Ranked Positional Weight, Goal Chasing, baseline comparisons |
| **Production Planning** | Workstation allocation, cycle time, task precedence, variant sequencing, material-flow bottlenecks |
| **Quantitative Analytics** | Computational benchmarking, sensitivity studies, Monte Carlo simulations, result interpretation |
| **Python & Visualization** | Python, NumPy, Pandas, NetworkX, Matplotlib, Jupyter |

## Implementation and Results

The runnable experiment scripts are located at the repository root, supported by the following directories:

| Location | Contents |
| --- | --- |
| [`solver/`](solver/) | MILP models for line balancing and sequencing |
| [`heuristic/`](heuristic/) | RPW and Goal Chasing implementations |
| [`data/`](data/) | Synthetic tasks, PCB products and generated order books |
| [`results/`](results/) | Core computational results and robustness summaries |
| [`results_sequencing/`](results_sequencing/) | Mixed-model sequencing experiments |
| [`results_warm_start/`](results_warm_start/) | Cold-start and MIP-start comparisons |
| [`results_8h/`](results_8h/) | Extended runtime results |
| [`figures/`](figures/) | Visualizations of assignments, solver quality, buffers and robustness |
| [`main.ipynb`](main.ipynb) | Consolidated experimental notebook |
| [`docs/`](docs/) | Mathematical formulation, methodology, reporting and full project report |

## Reproducing the Experiments

**Requirements:** Python and the dependencies in [`requirements.txt`](requirements.txt), including PuLP/CBC.

```bash
python -m pip install -r requirements.txt
```

Run selected experiments from the repository root:

```bash
python run_engine.py
python run_engine_sequencing.py
python run_ct_sensitivity.py
python run_stochastic_analysis.py
python run_warm_start_experiment.py small medium large xlarge --time-limit 600
python run_defects_rework_analysis.py --replications 2000
```

Some MILP instances are computationally demanding and may reach configured solver time limits. Runtime depends on hardware, installed solver versions and settings. Recorded results are included for inspection without rerunning long experiments.

## Technical Scope and Limitations

- The production environment, product demand, processing times and quality events are **synthetic**.
- Optimality is claimed **only where proven by the solver**; feasible time-limit incumbents are reported separately.
- The sequencing objective represents modeled buffer pressure rather than a measured physical buffer system.
- Stochastic and defects/rework studies are **robustness simulations**, not factory-calibrated predictions.
- Industrial application would require measured operation times, product mix, equipment capabilities, ergonomic data, buffer capacities and quality/rework records.

**Project context:** Academic Operations Research / Industrial Engineering case study.
