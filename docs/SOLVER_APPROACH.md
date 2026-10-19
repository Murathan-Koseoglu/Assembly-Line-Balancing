# Solver Approach

This document explains the solver-based implementation for the two-stage Operations Research model of a mixed-model PCB assembly line.

The project combines:

1. **Part I — Long-term assembly line balancing**
2. **Part II — Short-term mixed-model sequencing**
3. **Additional realism and robustness experiments**

The implementation is not presented as a final industrial deployment system. It is an academic decision-support prototype that documents the mathematical model, solver logic, computational results, runtime behavior, heuristic comparisons, robustness checks, and limitations.

---

## 1. Solver and Modeling Library

The current implementation uses:

| Component | Current Choice |
|---|---|
| Modeling library | PuLP |
| Solver | CBC — COIN-OR Branch and Cut |
| Model type | Mixed-Integer Linear Programming (MILP) |
| Programming language | Python |
| Output format | JSON result files, CSV summaries, solver logs, charts, notebook tables |

PuLP is used because it allows the project to express binary assignment variables, binary sequencing variables, continuous buffer variables, linear objective functions, and linear constraints in a clear Python-based modeling structure.

CBC is used because it is an open-source MILP solver and can solve small and medium academic instances without requiring a commercial license.

---

## 2. Why MILP Fits This Problem

The project contains binary yes/no decisions and continuous performance measures.

### Part I — Long-Term Line Balancing

The long-term line-design problem asks:

> Should task \(i\) be assigned to workstation \(k\)?

This is naturally modeled with binary variables:

\[
x_{ik} =
\begin{cases}
1, & \text{if task } i \text{ is assigned to workstation } k \\
0, & \text{otherwise}
\end{cases}
\]

The objective is to minimize the number of opened workstations. The main constraints are linear: assignment, cycle time, precedence, equipment compatibility, ergonomic limit, skill compatibility, and maximum tasks per station.

Therefore, Part I is modeled as a **SALBP-1 type MILP**.

### Part II — Short-Term Mixed-Model Sequencing

The short-term sequencing problem asks:

> Should product \(p\) be produced at sequence position \(n\)?

This is also naturally modeled with binary variables:

\[
x_{np} =
\begin{cases}
1, & \text{if product } p \text{ is produced at position } n \\
0, & \text{otherwise}
\end{cases}
\]

The model also uses continuous variables to track accumulated buffer pressure:

\[
B_{kn} \geq 0
\]

where \(B_{kn}\) is the buffer pressure at station \(k\) after sequence position \(n\).

Therefore, Part II is modeled as a **mixed-model sequencing MILP with buffer-pressure variables**.

---

## 3. Part I — SALBP-1 MILP Implementation

The Part I solver includes:

- binary task-to-station assignment variables,
- binary workstation activation variables,
- objective function minimizing the number of active workstations,
- cycle-time constraints,
- precedence constraints,
- equipment compatibility constraints,
- ergonomic load constraints,
- maximum task count per station,
- skill compatibility logic,
- JSON result export,
- solver status, runtime, objective value, variable/constraint counts, and MIP-gap reporting.

The baseline cycle time is:

```text
CT = 180 seconds
```

The Part I solver has been run on four instance sizes:

| Instance | Tasks | Solver Status | Workstations Used | Interpretation |
|---|---:|---|---:|---|
| Small | 20 | Optimal | 8 | Proven optimum |
| Medium | 40 | Optimal | 14 | Proven optimum |
| Large | 70 | Time Limit | 22 | Feasible CBC incumbent, not proven optimum |
| XLarge | 100 | Time Limit | 37 | Feasible CBC incumbent, not proven optimum |

The small and medium instances are solved to proven optimality. The large and xlarge instances hit the 600-second time limit and must be interpreted as feasible CBC incumbents, not proven optimal solutions.

For time-limit cases, the MIP gap is reported as `n/a` when PuLP/CBC does not expose a reliable best-bound value in the saved Python result object. This avoids reporting a false 0% gap.

---

## 4. Small Instance Status

The small Part I instance is solved by the MILP solver.

| Item | Result |
|---|---|
| Instance | Small |
| Number of tasks | 20 |
| Solver | CBC through PuLP |
| Status | Optimal |
| Objective value | 8 workstations |
| MIP gap | 0.00% |

This confirms that the Part I MILP implementation is functional and can solve the small line-balancing instance to proven optimality.

---

## 5. Medium Instance Status

The medium instance is the central line-design case because it contains 40 tasks and is later used as the fixed production line for Part II sequencing.

| Item | Result |
|---|---|
| Instance | Medium |
| Number of tasks | 40 |
| Solver status | Optimal |
| Objective value | 14 workstations |
| MIP gap | 0.00% |

This is the main strategic line design used in the sequencing experiments.

---

## 6. Large and XLarge Solver Behavior

The large and xlarge instances are intentionally used as computational stress tests.

| Instance | 600-second CBC result | Interpretation |
|---|---:|---|
| Large | 22 workstations | Feasible time-limit incumbent |
| XLarge | 37 workstations | Feasible time-limit incumbent |

These results show that the exact MILP solver becomes computationally difficult as the number of tasks increases. The outputs are still useful as feasible line-design candidates, but they are not proof of global optimality.

This supports the academic point that exact MILP is useful for proof and high-quality solutions on smaller instances, while heuristic methods and extended experiments are useful for larger-scale planning.

---

## 7. Extended Runtime Experiment

An extended runtime experiment was performed for the large and xlarge Part I instances.

The purpose is to test whether more computation time improves the feasible incumbent.

| Instance | 600-second baseline | Extended runtime incumbent | Interpretation |
|---|---:|---:|---|
| Large | 22 workstations | 21 workstations | Improved feasible incumbent, still not proven optimal |
| XLarge | 37 workstations | 36 workstations | Improved feasible incumbent, still not proven optimal |

The extended runtime experiment shows that longer computation can improve solution quality. However, because the solver still reaches the time limit, the improved station counts remain feasible incumbents rather than proven optima.

The extended results are stored separately from the baseline benchmark results.

---

## 8. RPW MIP-Start / Warm-Start Experiment

A warm-start experiment was added for Part I.

The RPW heuristic produces a feasible task-to-station assignment. This assignment is passed to CBC as a MIP start / warm start:

```text
RPW heuristic assignment → initial feasible incumbent for CBC
```

Important distinction:

```text
The RPW assignment is initialized, not fixed.
CBC can still improve the solution or prove optimality.
```

The experiment compares:

```text
CBC cold start
vs
CBC with RPW warm start
```

under the same 600-second time limit.

| Instance | Cold Start Result | RPW Warm Start Result | Interpretation |
|---|---:|---:|---|
| Small | 8 stations, Optimal, about 1.44 s | 8 stations, Optimal, about 0.91 s | Same optimum, faster |
| Medium | 14 stations, Optimal, about 19.95 s | 14 stations, Optimal, about 2.84 s | Same optimum, much faster |
| Large | 22 stations, Time Limit | 22 stations, Time Limit | Same time-limit incumbent |
| XLarge | 37 stations, Time Limit | 40 stations, Time Limit | Warm start worse under time limit |

The warm-start experiment shows that heuristic MIP starts can help branch-and-bound when the heuristic incumbent is useful. However, a warm start is not guaranteed to improve every instance. For xlarge, the cold-start run found a better time-limit incumbent than the RPW warm-start run.

Therefore, the RPW warm start is reported as an additional solver experiment, not as an automatic replacement for the standard cold-start benchmark.

---

## 9. Part II Solver Implementation

The Part II solver is a **Buffer-MILP** for short-term mixed-model sequencing.

It uses:

- binary variables for product-position assignment,
- demand-fulfillment constraints,
- one-product-per-position constraints,
- continuous buffer-pressure variables,
- peak-buffer tracking,
- an objective minimizing peak buffer pressure plus a small tie-breaking total-buffer term.

The objective is:

\[
\min B_{\max} + \varepsilon \sum_{k \in K} \sum_{n=1}^{N} B_{kn}
\]

where:

- \(B_{\max}\) is the maximum buffer pressure across all stations and sequence positions,
- \(B_{kn}\) is the buffer pressure at station \(k\) after sequence position \(n\),
- \(\varepsilon\) is a small tie-breaking weight.

This objective is used because total overload is sequence-invariant and cannot distinguish good and bad product sequences. Peak buffer pressure is sequence-dependent and better represents temporary production stress.

---

## 10. Part II Current Solver Results

The Part II solver has been tested on:

- 3 demand scenarios: balanced, imbalanced, stressed,
- 4 order-book sizes: 10, 30, 100, 200.

The 10-order cases can be solved to optimality.

For larger order books, many Part II MILP runs hit the 120-second time limit. Therefore, those results are treated as feasible incumbents or selected solutions, not as proven optima.

The project reports:

- raw MILP result,
- selected result,
- Goal Chasing result,
- fallback status,
- solver status,
- runtime,
- MIP gap where reliably available.

---

## 11. Fallback and Heuristic Comparison

The current project does not rely only on the MILP solver.

It also implements heuristic methods:

| Project Part | Heuristic |
|---|---|
| Part I | RPW — Ranked Positional Weight |
| Part II | Goal Chasing |

For Part II, the solver output separates:

- raw MILP result,
- Goal Chasing result,
- selected reported result,
- fallback status.

If the raw time-limited MILP incumbent is worse than the Goal Chasing solution, the reporting layer can select the Goal Chasing sequence as a transparent fallback while preserving the raw MILP result.

This is important for academic honesty: the project does not hide solver weakness and does not claim that every selected result is a proven MILP optimum.

---

## 12. Current Solver Status Interpretation

The current solver state can be summarized as follows:

| Area | Current Status |
|---|---|
| Part I small instance | Solves to proven optimality |
| Part I medium instance | Solves to proven optimality |
| Part I large/xlarge | Feasible time-limit incumbents found |
| Extended Part I runtime | Improves large/xlarge incumbents but still does not prove optimality |
| RPW warm start | Implemented and tested |
| Part II 10-order cases | Solves to optimality |
| Part II 30/100/200-order cases | Often time limit reached |
| Heuristic comparison | Implemented |
| Solver status reporting | Implemented |
| Runtime reporting | Implemented |
| Gap reporting | Implemented with `n/a/null` for unreliable time-limit gaps |
| Fallback labeling | Implemented for selected Part II sequences |

---

## 13. Solver-Reporting Safeguards Implemented

The following reporting safeguards are implemented to avoid overclaiming solver quality:

1. **Time-limit MIP gaps**
   - When CBC/PuLP does not expose a reliable LP relaxation bound after a time limit, the MIP gap is reported as `null / n/a`, not as `0.00%`.

2. **Best-bound reporting**
   - Result files include best-bound fields where reliable information is available, or explanatory notes when the bound is not reliably available through the PuLP/CBC interface.

3. **Selected sequence field**
   - Part II result files explicitly store `selected_sequence` so the final reported sequence is transparent and distinguishable from the raw MILP sequence.

4. **Fallback labeling**
   - Tables and charts distinguish raw MILP incumbents from selected results. When Goal Chasing fallback is used, the selected method is labelled explicitly.

5. **Optimality wording**
   - Only solver runs with status `Optimal` are described as proven optimal. Time-limit runs are described as feasible incumbents or selected solutions.

6. **Warm-start reporting**
   - RPW warm-start experiments report whether the warm start was used, whether it was feasible, and how the result compares with the cold-start benchmark.

---

## 14. Robustness and Realism Extensions

Although these sections are not part of the core MILP solver, they are important for evaluating whether deterministic solver recommendations remain useful under more realistic conditions.

### 14.1 Stochastic Task-Time Robustness

The stochastic task-time experiment uses Monte Carlo simulation with random processing times.

Main features:

- fixed medium 14-station line,
- CT = 180 seconds,
- balanced / imbalanced / stressed 200-order cases,
- lognormal task-time variation,
- equipment-specific coefficients of variation,
- 2000 Monte Carlo replications,
- metrics such as mean, standard deviation, p95, maximum, and probability of exceeding the deterministic peak.

This extension shows that deterministic buffer values can underestimate real buffer pressure when task times vary.

### 14.2 Defects/Rework Robustness Extension

A defects/rework extension was added as an additional realism layer.

It models random defect/rework events at product-station level. If a rework event occurs, extra processing time is added to the affected station. The simulation then evaluates how this additional quality-related workload changes peak buffer pressure.

The extension uses:

- fixed medium 14-station line,
- CT = 180 seconds,
- balanced / imbalanced / stressed 200-order cases,
- random task-time variation,
- random defects/rework events,
- synthetic defect probabilities by equipment type,
- synthetic rework-time factors by equipment type,
- 2000 Monte Carlo replications.

Outputs include:

- `Results/defects_rework_analysis.json` or `results/defects_rework_analysis.json`,
- `Results/defects_rework_summary.csv` or `results/defects_rework_summary.csv`,
- `figures/chart13_defects_rework_robustness.png`.

The defects/rework extension is a synthetic robustness simulation, not calibrated industrial validation. Real industrial use would require quality logs, inspection outcomes, defect probabilities, rework records, and measured rework times.

---

## 15. Current Submission State

The solver implementation is complete for the current academic project scope.

The current version includes:

- correct time-limit gap reporting,
- best-bound fields or explanatory notes where available,
- explicit selected-sequence fields in Part II result files,
- honest fallback labeling in charts, tables, and console output,
- no overclaiming of optimality for time-limit results,
- extended runtime comparison,
- RPW MIP-start / warm-start comparison,
- stochastic task-time robustness,
- defects/rework robustness extension,
- calibration discussion for real industrial application.

The main remaining requirement for final submission is consistency: the notebook, exported report files, README, and auxiliary documentation should all describe the same current results.

---

## 16. Solver Approach Conclusion

The solver implementation is appropriate for the academic project scope.

The project demonstrates:

- a working Part I SALBP-1 MILP,
- a working Part II Buffer-MILP,
- small line-balancing instance solved to proven optimality,
- medium line-balancing instance solved to proven optimality,
- large and xlarge line-balancing instances used as solver stress tests,
- extended runtime improvement for large and xlarge incumbents,
- RPW warm-start testing for CBC,
- solver status, objective value, runtime, and gap reporting,
- heuristic comparison using RPW and Goal Chasing,
- transparent handling of time-limit and fallback cases,
- stochastic and defects/rework robustness checks.

The solver approach fits the project because both the line-balancing and sequencing decisions are naturally represented with binary variables and linear constraints. MILP with PuLP/CBC is therefore an appropriate solver-based approach for the implemented academic decision-support model.
