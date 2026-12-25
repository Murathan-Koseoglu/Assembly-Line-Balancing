# Mathematical Model — Two-Stage Assembly Line Balancing and Mixed-Model Sequencing

## 1. Scope of the Mathematical Model

This document describes the mathematical logic implemented in the project for a mixed-model PCB assembly line. The core model has two deterministic optimization stages:

1. **Part I: SALBP-1 line balancing.** Assembly tasks are assigned to workstations while minimizing the number of opened workstations.
2. **Part II: Buffer-based mixed-model sequencing.** The medium Part I solver line is fixed, and weekly product orders are sequenced to reduce peak buffer pressure.

The project also contains simulation-based robustness extensions for stochastic task times and defects/rework. These extensions evaluate the same fixed line and sequences under uncertainty. They are not stochastic optimization models, and they do not optimize a new sequence under uncertainty.

## 2. Sets and Indices

| Symbol | Meaning |
|---|---|
| $i,j \in I$ | Assembly tasks |
| $k \in K=\lbrace 1,\ldots,M\rbrace$ | Candidate workstations in Part I; active stations in Part II |
| $(i,j) \in A$ | Precedence arc: task $i$ must not be after task $j$ |
| $e \in E$ | Equipment types, implemented as A, B, C |
| $q \in Q$ | Worker skill levels |
| $p \in P$ | PCB product variants |
| $n \in N=\lbrace 1,\ldots,\sum_p q_p\rbrace$ | Sequence positions in a weekly order book |
| $s \in S$ | Demand scenario, such as balanced, imbalanced, or stressed |
| $r \in R$ | Monte Carlo replication index for robustness simulations |

The symbol $K$ is reused intentionally. In Part I it is the candidate station set. In Part II it is the subset of stations opened by the chosen Part I line design.

## 3. Parameters

### Part I Line-Balancing Parameters

| Symbol | Meaning |
|---|---|
| $t_i$ | Demand-weighted deterministic processing time of task $i$, in seconds |
| $CT$ | Cycle time; baseline value $CT=180$ seconds |
| $A$ | Set of precedence arcs |
| $e_i$ | Equipment type required by task $i$ |
| $a_k$ | Equipment type available at station $k$; implemented by a repeating A/B/C station pattern |
| $s_i$ | Skill level required by task $i$ |
| $S_k$ | Skill capability of station/operator $k$; implemented by the station skill cycle |
| $g_i$ | Ergonomic load of task $i$ |
| $G_{\max}$ | Maximum ergonomic load per station |
| $m_{\max}$ | Maximum number of tasks per station |
| $M$ | Maximum number of candidate stations; implemented as $M=\lvert I\rvert$ |

Part I uses the product-mix weighted task duration stored in the instance data. This gives a long-term average line design for the mixed-model PCB family.

### Part II Sequencing Parameters

| Symbol | Meaning |
|---|---|
| $q_p$ | Required demand quantity of product $p$ in the weekly order book |
| $L_{kp}$ | Workload at station $k$ if product $p$ is produced |
| $CT$ | Cycle time used by the fixed line, baseline $180$ seconds |
| $\varepsilon$ | Small tie-breaking coefficient; implemented value $0.0001$ |
| $\pi=(p_1,\ldots,p_N)$ | Product sequence implied by the sequencing variables |

The station-product load matrix is computed from the Part I assignment, the baseline task duration `duration_sec_original`, each task's equipment type, and the product multipliers in `products.json`. Sequencing does not reassign tasks.

## 4. Part I Decision Variables

| Variable | Domain | Meaning |
|---|---|---|
| $x_{ik}$ | $\lbrace 0,1\rbrace$ | 1 if task $i$ is assigned to workstation $k$ |
| $y_k$ | $\lbrace 0,1\rbrace$ | 1 if workstation $k$ is opened/used |

No additional Part I optimization variables are needed in the implemented MILP.

## 5. Part I Objective

```math
\min \sum_{k \in K} y_k
```

The objective minimizes the number of opened workstations for a fixed cycle time. This is the SALBP-1 structure used by the project.

## 6. Part I Constraints

### 6.1 Assignment

```math
\sum_{k \in K} x_{ik}=1
\qquad \forall i \in I
```

Every task must be assigned to exactly one candidate workstation.

### 6.2 Cycle Time

```math
\sum_{i \in I} t_i x_{ik} \le CT\,y_k
\qquad \forall k \in K
```

The total assigned processing time at an opened station cannot exceed the cycle time. If $y_k=0$, no processing load can be assigned there.

### 6.3 Precedence

```math
\sum_{k \in K} kx_{ik} \le \sum_{k \in K} kx_{jk}
\qquad \forall (i,j) \in A
```

This uses station-index ordering. If $i$ precedes $j$, then $i$ must be assigned to the same or an earlier station than $j$. Same-station precedence is allowed by this implementation.

### 6.4 Workstation Activation

```math
x_{ik} \le y_k
\qquad \forall i \in I,\ k \in K
```

A task can be assigned only to an opened station.

### 6.5 Equipment Compatibility

```math
x_{ik}=0
\qquad \forall i,k \text{ such that } e_i \ne a_k
```

Tasks are allowed only at stations with the required equipment type.

### 6.6 Skill Compatibility

```math
x_{ik}=0
\qquad \forall i,k \text{ such that } s_i>S_k
```

A station/operator must have at least the required skill level for the assigned task.

### 6.7 Ergonomic Load

```math
\sum_{i \in I} g_i x_{ik} \le G_{\max}y_k
\qquad \forall k \in K
```

The total ergonomic load at an opened station cannot exceed the allowed limit.

### 6.8 Maximum Tasks Per Station

```math
\sum_{i \in I} x_{ik} \le m_{\max}y_k
\qquad \forall k \in K
```

This limits the number of separate tasks assigned to one station.

### 6.9 Variable Domains

```math
x_{ik}\in\{0,1\},\qquad y_k\in\{0,1\}
```

The line-balancing decisions are binary assignment and station-opening decisions.

## 7. Part I Interpretation

The baseline Part I results at $CT=180$ seconds are:

| Instance | Tasks | Solver stations | Solver status | Interpretation |
|---|---:|---:|---|---|
| small | 20 | 8 | Optimal | Proven optimum |
| medium | 40 | 14 | Optimal | Proven optimum and fixed line for Part II |
| large | 70 | 22 | Time Limit | Feasible CBC incumbent, not proven optimal |
| xlarge | 100 | 37 | Time Limit | Feasible CBC incumbent, not proven optimal |

Only `Optimal` runs are interpreted as proven optimal. A `Time Limit` result is a feasible incumbent returned by CBC within the time budget. When CBC/PuLP does not expose a reliable best bound after a time limit, the MIP gap is reported as `n/a`.

## 8. RPW Heuristic

The Ranked Positional Weight heuristic is a constructive line-balancing heuristic. For each task,

```math
PW_i = t_i + \sum_{j\in Succ(i)} t_j
```

where $Succ(i)$ is the set of successor tasks of $i$. Tasks with larger positional weights are considered earlier because they are longer and/or block more downstream work.

The implementation assigns tasks greedily while checking predecessor completion, station equipment, station skill, cycle time, ergonomic load, and maximum tasks per station. RPW is fast and produces feasible line designs for the tested instances, but it is not guaranteed to minimize the number of stations.

## 9. RPW Warm-Start / MIP-Start

The RPW assignment can be passed to CBC as a MIP start for the Part I MILP. This initializes the $x_{ik}$ and $y_k$ variables but does not fix them. CBC remains free to improve the assignment or prove optimality.

Therefore, warm start is a solver strategy, not a different mathematical model.

Observed 600-second warm-start results:

| Instance | Cold start | RPW warm start | Interpretation |
|---|---|---|---|
| small | 8 stations, Optimal | 8 stations, Optimal | Same optimum, faster |
| medium | 14 stations, Optimal | 14 stations, Optimal | Same optimum, much faster |
| large | 22 stations, Time Limit | 22 stations, Time Limit | Same time-limit incumbent |
| xlarge | 37 stations, Time Limit | 40 stations, Time Limit | Warm start worse under the time limit |

The xlarge warm-start result demonstrates that a feasible heuristic start is not automatically stronger than a cold-start search within a fixed time budget.

## 10. Part II Fixed-Line Input from Part I

Part II uses the medium Part I solver line as the fixed production line:

| Item | Value |
|---|---|
| Part I instance | medium |
| Part I method | solver |
| Opened stations | 14 |
| Solver status | Optimal |
| Cycle time | 180 seconds |

For each product $p$ and active station $k$, the station load $L_{kp}$ is calculated as:

```math
L_{kp} =
\sum_{i \in I_k}
\bar{t}_i\,m_{e_i p}
```

where $I_k$ is the set of tasks assigned to station $k$, $\bar{t}_i$ is the original baseline task duration, and $m_{e_i p}$ is the product multiplier for the task equipment type and product. Part II changes only the order of products; it does not redesign the line.

## 11. Part II Decision Variables

| Variable | Domain | Meaning |
|---|---|---|
| $z_{np}$ | $\lbrace 0,1\rbrace$ | 1 if product $p$ is produced at sequence position $n$ |
| $B_{kn}$ | $\mathbb{R}_+$ | Buffer pressure in seconds at station $k$ after position $n$ |
| $B_{\max}$ | $\mathbb{R}_+$ | Maximum buffer pressure over all stations and positions |

The implementation names the binary sequencing variable `x[n,p]`; this document uses $z_{np}$ to avoid confusion with the Part I task-assignment variable.

## 12. Part II Objective

```math
\min B_{\max} + \varepsilon \sum_{k\in K}\sum_{n\in N} B_{kn}
```

The primary objective is $B_{\max}$, the peak buffer pressure. The $\varepsilon$ term is only a tie-breaker that prefers lower total buffer area when two sequences have the same peak.

## 13. Part II Constraints

### 13.1 One Product Per Position

```math
\sum_{p\in P} z_{np}=1
\qquad \forall n\in N
```

Each sequence position receives exactly one product.

### 13.2 Demand Fulfillment

```math
\sum_{n\in N} z_{np}=q_p
\qquad \forall p\in P
```

The sequence produces exactly the required order-book quantity of every product.

### 13.3 Buffer Recursion

For $n=1$:

```math
B_{k1} \ge \sum_{p\in P} L_{kp}z_{1p}-CT
\qquad \forall k\in K
```

For $n=2,\ldots,N$:

```math
B_{kn} \ge B_{k,n-1}+\sum_{p\in P} L_{kp}z_{np}-CT
\qquad \forall k\in K
```

Together with $B_{kn}\ge 0$, the recurrence represents a Lindley-style buffer process:

```math
B_{kn}=\max\left\{0,\ B_{k,n-1}+L_{k,p_n}-CT\right\}
```

at the optimum or incumbent selected by the minimization objective. Products with station load below $CT$ can drain previously accumulated buffer pressure.

### 13.4 Peak Buffer Definition

```math
B_{\max} \ge B_{kn}
\qquad \forall k\in K,\ n\in N
```

$B_{\max}$ must cover the largest station-position buffer value.

### 13.5 Domains

```math
z_{np}\in\{0,1\},\qquad B_{kn}\ge 0,\qquad B_{\max}\ge 0
```

## 14. Sequence-Invariance of Total Overload

For a proposed sequence $\pi=(p_1,\ldots,p_N)$, define total overload as:

```math
\Omega(\pi)=
\sum_{n=1}^{N}\sum_{k\in K}
\max\{0,\ L_{k,p_n}-CT\}
```

Because the order book contains exactly $q_p$ units of each product $p$, this can be regrouped by product:

```math
\Omega(\pi)=
\sum_{p\in P}q_p
\sum_{k\in K}
\max\{0,\ L_{kp}-CT\}
```

The final expression contains no sequence-position index $n$. Therefore, total overload depends on demand quantities and station-product loads, not on product order.

This is why total overload is not a useful sequencing objective. Peak buffer pressure is sequence-dependent because the buffer recursion depends on the order in which heavy and light products arrive.

## 15. Goal Chasing Heuristic

Goal Chasing constructs a level mixed-model sequence by tracking target product proportions. At sequence position $n$, each candidate product is evaluated by the squared deviation between actual cumulative production and the ideal demand trajectory:

```math
Dev(p,n)=
\sum_{q\in P}
\left(A_{q,n}(p)-\frac{n}{N}q_q\right)^2
```

The product with the smallest deviation is selected among products with remaining demand. This is fast, produces feasible sequences, and is useful for large weekly order books. It is a heuristic and is not guaranteed to be optimal.

## 16. Selected Solution and Fallback Logic

Part II result files preserve several values separately:

- the raw CBC MILP incumbent,
- the Goal Chasing sequence,
- the selected sequence used for reporting,
- whether Goal Chasing fallback was used.

The Buffer-MILP may be seeded with the Goal Chasing sequence as an initial solution. If CBC reaches the time limit and its raw incumbent has worse peak buffer pressure than the Goal Chasing sequence, the selected result can transparently use Goal Chasing fallback. The raw MILP result remains stored, so solver weakness is not hidden.

For `Optimal` Part II cases, the MILP result is proven for the implemented objective. For `Time Limit` cases, the selected result is a feasible sequence or a labelled heuristic fallback, not a proven optimum.

## 17. Cycle-Time Sensitivity

Cycle time is a key parameter. In general, changing $CT$ can change the number of stations required by Part I and the buffer pressure observed in Part II.

The implemented CT sensitivity experiment evaluates:

```math
CT \in \{150,180,210,240\}
```

It holds the medium 14-station line fixed and recomputes peak buffer pressure for naive batching and Goal Chasing under different CT values. This isolates the effect of takt rate on buffer pressure. It is a parametric experiment, not a different mathematical model. If the factory permanently changes the cycle time, Part I should ideally be re-solved as well.

## 18. Extended Runtime Experiment

The extended-runtime experiment keeps the Part I MILP formulation unchanged and gives CBC more time on the difficult large and xlarge instances.

| Instance | 600-second baseline | Extended-runtime incumbent | Status |
|---|---:|---:|---|
| large | 22 stations | 21 stations | Time Limit |
| xlarge | 37 stations | 36 stations | Time Limit |

Longer runtime improves feasible incumbents, but the improved station counts are still not proven optima because the solver status remains `Time Limit`.

## 19. Stochastic Task-Time Robustness Extension

The stochastic robustness analysis converts deterministic task duration into a random variable for simulation:

```math
T_i^{(r)} \sim \text{Lognormal}
```

with expected value equal to the deterministic baseline task time. The implementation uses equipment-specific coefficients of variation:

| Equipment | CV |
|---|---:|
| A | 0.10 |
| B | 0.12 |
| C | 0.20 |

For replication $r$, station-product load becomes:

```math
L_{kp}^{(r)}=
\sum_{i\in I_k}
T_i^{(r)}m_{e_i p}
```

For a fixed sequence, the simulated buffer process is:

```math
B_{kn}^{(r)}=
\max\{0,\ B_{k,n-1}^{(r)}+L_{k,p_n}^{(r)}-CT\}
```

The simulation uses the fixed medium 14-station line, $CT=180$, and 2000 Monte Carlo replications for the tested 200-order scenarios. Metrics include deterministic peak, stochastic mean, standard deviation, median, p95, maximum, and probability of exceeding the deterministic peak.

This is not stochastic optimization. No new line assignment or product sequence is optimized under uncertainty.

## 20. Defects/Rework Robustness Extension

The defects/rework extension adds quality-related random extra time to the stochastic simulation. Let:

```math
R_{kn}^{(r)} \in \{0,1\}
```

be a defect/rework event indicator for station $k$ and sequence position $n$ in replication $r$. If an event occurs, extra rework time $W_{kn}^{(r)}$ is added:

```math
\widetilde{L}_{k,p_n}^{(r)}
=
L_{k,p_n}^{(r)} + R_{kn}^{(r)}W_{kn}^{(r)}
```

The buffer recurrence is then:

```math
\widetilde{B}_{kn}^{(r)}
=
\max\{0,\ \widetilde{B}_{k,n-1}^{(r)}
+\widetilde{L}_{k,p_n}^{(r)}-CT\}
```

The implementation uses synthetic defect probabilities by equipment, synthetic product risk multipliers, and lognormal rework-time samples. Output metrics include mean, p95, maximum peak buffer pressure, mean rework events, event rate, and mean rework seconds.

This extension is simulation-based. It does not optimize a new robust or rework-aware sequence, and it is not calibrated industrial validation. Real defect probabilities and measured rework-time distributions are required before using the numerical values for deployment decisions.

## 21. Calibration Requirements

Industrial deployment would require calibration with real factory data, including:

- measured task times,
- task-time variability distributions,
- validated precedence and routing data,
- product mix and weekly order books,
- equipment and station capabilities,
- worker skill matrices,
- ergonomic assessment data,
- physical buffer capacities,
- defect probabilities,
- rework time distributions,
- downtime, maintenance, and changeover data.

Without these data, the project should be interpreted as a realistic synthetic decision-support model.

## 22. Current Result Interpretation

Current results support the following interpretation:

- Part I small: 8 stations, proven optimal.
- Part I medium: 14 stations, proven optimal and used as the fixed line for Part II.
- Part I large: 22 stations, time-limit incumbent.
- Part I xlarge: 37 stations, time-limit incumbent.
- Extended runtime improves large to 21 stations and xlarge to 36 stations, but both remain time-limit incumbents.
- RPW warm start helps small and medium runtime, gives the same large incumbent, and gives a worse xlarge incumbent of 40 stations under the time limit.
- Part II sequencing should be evaluated by peak buffer pressure, not total overload.
- Representative Part II results show selected sequences reducing peak buffer pressure relative to naive batching, for example balanced/10 from 0.582 to 0.313 slots, imbalanced/200 from 24.168 to 17.352 slots, and stressed/200 from 6.404 to 0.626 slots.
- Stochastic task times and defects/rework increase buffer-risk measures, especially mean and upper-tail p95 values.

## 23. Limitations

The implemented model is coherent for its scope, but it has important limitations:

- Data are synthetic rather than factory-calibrated.
- CBC scalability is limited for large Part I instances and large Part II order books.
- Skill capability is represented by simplified station/operator levels.
- Setup and product-to-product changeover times are omitted or simplified.
- Physical finite buffer capacity is measured as pressure/slots but not enforced as a hard blocking constraint in the MILP.
- The stochastic and defects/rework analyses are simulation extensions, not optimized robust models.
- Time-limit incumbents are feasible solutions but not proof of global optimality.

## 24. Conclusion

The current project has a mathematically coherent two-stage structure. The Part I SALBP-1 MILP is appropriate for strategic line design under cycle time, precedence, equipment, skill, ergonomic, and station-capacity restrictions. The Part II Buffer-MILP is appropriate for short-term mixed-model sequencing because it optimizes a sequence-dependent peak-buffer metric.

The RPW and Goal Chasing heuristics are useful because they create feasible decisions quickly and support scalability. Warm starts and extended runtime are computational strategies, not new mathematical models. The stochastic and defects/rework simulations improve realism by testing deterministic decisions under uncertainty, while still clearly requiring industrial calibration before deployment.
