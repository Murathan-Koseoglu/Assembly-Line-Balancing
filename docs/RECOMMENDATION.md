# Managerial Recommendation — Two-Stage Mixed-Model Assembly Line Balancing and Sequencing

**Project:** Assembly Line Balancing FLEXIBLE — PCB Production  
**Context:** Two-stage Operations Research model: long-term line design + short-term weekly sequencing, with robustness extensions for uncertainty and defects/rework.

---

## 1. The Two Decisions, Side by Side

| Stage | Horizon | Decision | Method | Runtime / Use Case |
|------:|---------|----------|--------|--------------------|
| **I — Line design (SALBP-1)** | Strategic / long-term | How many workstations are needed, and which tasks should be assigned to each station? | MILP with CBC + RPW heuristic | MILP for high-quality/proven line design where possible; RPW for fast feasible what-if analysis |
| **II — Production sequencing (MMSP)** | Weekly / operational | In what order should this week's product mix be produced? | Buffer-MILP + Goal Chasing heuristic | MILP for small/provable cases; Goal Chasing or selected MILP/GC result for larger time-limit cases |
| **III — Robustness / realism checks** | Planning risk analysis | What happens under task-time variation, defects, and rework? | Monte Carlo simulation | Tests whether deterministic recommendations remain useful under uncertainty |

The two main stages share the same line, the same product catalogue with 10 PCB variants, and the same production logic. However, they answer different planning questions:

- **Part I** designs the line structure.
- **Part II** sequences the weekly order book on that fixed line.
- **Robustness extensions** test how uncertainty and rework affect buffer risk.

---

## 2. Headline Results

### Part I — Line Design, CT = 180 s

| Instance | Tasks | MILP Stations | RPW Stations | MILP Gap | Solver Status | Interpretation |
|----------|------:|--------------:|-------------:|---------:|----------------|----------------|
| Small  | 20  | 8  | 11 | 0.00% | Optimal | Proven optimum |
| Medium | 40  | 14 | 14 | 0.00% | Optimal | Proven optimum and fixed line for Part II |
| Large  | 70  | 22 | 24 | n/a | Time Limit | Feasible CBC incumbent, not proven optimum |
| XLarge | 100 | 37 | 43 | n/a | Time Limit | Feasible CBC incumbent, not proven optimum |

**Take-away:** the MILP is the right tool for strategic line design when proof or high solution quality matters. The RPW heuristic is the right tool for fast feasibility checks and quick what-if reasoning.

The extended runtime experiment improves the difficult Part I incumbents:

| Instance | 600-second Baseline | Extended Runtime Incumbent | Interpretation |
|---|---:|---:|---|
| Large | 22 stations | 21 stations | Better feasible incumbent, still not proven optimal |
| XLarge | 37 stations | 36 stations | Better feasible incumbent, still not proven optimal |

The RPW warm-start experiment shows mixed results:

| Instance | Cold Start | RPW Warm Start | Interpretation |
|---|---:|---:|---|
| Small | 8 stations, Optimal | 8 stations, Optimal | Same optimum, faster |
| Medium | 14 stations, Optimal | 14 stations, Optimal | Same optimum, much faster |
| Large | 22 stations, Time Limit | 22 stations, Time Limit | Same time-limit incumbent |
| XLarge | 37 stations, Time Limit | 40 stations, Time Limit | Warm start worse under the time limit |

This means the RPW MIP start is useful as an experiment and can help branch-and-bound, but it is not automatically superior for every large instance.

---

## 3. Part II Sequencing Results

Part II studies weekly mixed-model production sequencing on the fixed medium 14-station line.

The sequencing comparison uses:

- **Naive batching**
- **Goal Chasing**
- **Buffer-MILP**
- **Selected solution** with transparent fallback logic

The most important performance measure is:

```text
peak buffer pressure
```

This is measured in buffer slots.

### Representative Results

| Scenario | Naive Peak (slots) | Goal Chasing Peak (slots) | Selected Peak (slots) | Best Saving vs Naive |
|----------|-------------------:|--------------------------:|----------------------:|---------------------:|
| Balanced / 10 | 0.58 | 0.57 | 0.31 | 46.2% |
| Imbalanced / 200 | 24.17 | 17.35 | 17.35 | 28.2% |
| Stressed / 200 | 6.40 | 0.92 | 0.63 | 90.2% |

**Take-away:** naive batching should be avoided for weekly production planning. Goal Chasing and selected MILP/GC sequences can strongly reduce peak buffer pressure.

---

## 4. The Key Academic Insight

Total overload is sequence-invariant:

```text
Total overload depends on the product quantities, not on the product order.
```

In simplified form:

\[
\sum_n \sum_k \text{overload}(k,n)
=
\sum_p d_p \sum_k \max(0, t(k,p)-CT)
\]

There is no sequence-position index in the final expression. Therefore, total overload cannot distinguish naive batching from intelligent interleaving when the same products are produced.

The correct sequencing metric is:

```text
peak buffer pressure
```

because buffer accumulation depends on the order of product arrivals.

This is the central operational insight:

> A good sequence is not necessarily the one with lower total work. A good sequence is the one that avoids large temporary buffer peaks by allowing buffers to fill and empty over time.

---

## 5. Recommendation for the Production Planner

### When to Use Which Method

| Situation | Recommended Method | Why |
|-----------|-------------------|-----|
| New factory / major line redesign | **Part I MILP** | Strategic decision; optimality or high-quality exact search matters |
| Fast re-balancing / what-if planning | **RPW heuristic** | Very fast and gives feasible line-design benchmarks |
| Weekly schedule with small order books | **Part II Buffer-MILP** | CBC can often prove optimality for smaller cases |
| Weekly schedule with larger order books | **Goal Chasing or selected MILP/GC result** | MILP may hit the time limit; Goal Chasing is fast and often gives lower peak buffer |
| Daily / hourly re-planning | **Goal Chasing** | Can be recomputed quickly when demand changes |
| Capacity or takt-time planning | **Part I + Part II together** | Line design and sequencing effects interact |
| Risk-aware buffer planning | **Stochastic + defects/rework robustness results** | Deterministic peak buffers can underestimate real buffer needs |

---

## 6. Buffer-Capacity Recommendation

The required physical buffer capacity between consecutive stations should be based on the **peak buffer slots** of the chosen sequence.

Example from the imbalanced 200-order case:

| Method | Approximate Peak Buffer Need |
|---|---:|
| Naive batching | about 25 slots |
| Goal Chasing | about 18 slots |
| Selected solution | about 18 slots |

This means that using a better sequence can reduce required WIP space by about 7 buffer slots in this case.

Managerial interpretation:

```text
Fewer peak buffer slots = less temporary WIP accumulation = less floor-space pressure and less working capital tied up in the line.
```

However, physical buffer planning should not rely only on deterministic peak values. The stochastic and defects/rework extensions show that uncertainty can create much higher upper-tail buffer pressure.

---

## 7. Robustness and Realism Recommendation

The project now includes two realism extensions.

### 7.1 Stochastic Task-Time Robustness

The stochastic task-time experiment tests random processing-time variation using Monte Carlo simulation.

It uses:

- the fixed medium 14-station line,
- CT = 180 seconds,
- balanced / imbalanced / stressed 200-order cases,
- lognormal task-time variation,
- 2000 Monte Carlo replications.

The main conclusion is:

> Deterministic buffer pressure can be too optimistic because random slowdowns can accumulate and create higher buffer peaks.

Therefore, for practical buffer planning, the **p95 stochastic buffer pressure** is more realistic than the deterministic peak alone.

### 7.2 Defects/Rework Robustness Extension

The defects/rework extension adds quality-related uncertainty.

It models random product-station rework events. If a rework event occurs, extra processing time is added to the affected station. The simulation then evaluates how this additional workload changes peak buffer pressure.

It uses:

- random task-time variation,
- random defects/rework events,
- synthetic defect probabilities by equipment type,
- synthetic rework-time factors by equipment type,
- 2000 Monte Carlo replications.

The main conclusion is:

> Defects and rework increase buffer risk. Sequencing still helps in the mean case, but upper-tail p95 buffer pressure can remain high. Real defect logs and measured rework times are needed before using the numbers for industrial deployment.

This makes the recommendation more realistic: the deterministic MILP and heuristic results are useful planning baselines, but industrial buffer capacity should be checked under uncertainty and rework risk.

---

## 8. Limitations and Future Work

| Limitation | Meaning | Future Work |
|---|---|---|
| Synthetic data | Task times, product multipliers, defect probabilities, and rework factors are not calibrated from a real factory | Calibrate with time studies, quality logs, MES data, and rework records |
| CBC scalability | Large MILP instances can hit the time limit | Try stronger solvers such as Gurobi/CPLEX, decomposition, or improved heuristics |
| No explicit setup/changeover matrix | Switching PCB types currently has no direct setup-time penalty | Add product-to-product changeover times if real setup data exists |
| No hard finite-buffer constraint | Buffer pressure is measured, but physical blocking is not enforced in the MILP | Add finite-buffer capacity constraints or blocking simulation |
| Single-period order book | Weekly demand is treated independently | Add rolling-horizon planning across multiple weeks |
| Static labor assumptions | Skill and ergonomic assumptions are simplified | Add real worker skill matrices, shift plans, fatigue, and learning effects |

---

## 9. Risks, Blockers, and Managerial Questions

1. **MILP scalability**
   - Large line-balancing and large sequencing instances may hit solver time limits.
   - Time-limit results should be treated as feasible incumbents, not proven optima.

2. **Calibration**
   - All task-time, defect, and rework values are synthetic.
   - Real industrial use requires measured data.

3. **Cycle-time sensitivity**
   - Faster takt rates increase buffer pressure.
   - If management changes CT, Part I should ideally be re-solved, not only Part II.

4. **Single-product surge**
   - Stressed demand scenarios can create high buffer pressure even when the line remains feasible.
   - Persistent surges may require a dedicated sub-line, extra capacity, or product-family-specific planning.

5. **Uncertainty and quality risk**
   - Stochastic task times and defects/rework increase upper-tail buffer risk.
   - Physical buffer capacity should be based on robustness metrics, not deterministic averages alone.

---

## 10. Bottom Line

For long-term line design, use the **Part I MILP** because it gives the best station assignment under cycle-time, precedence, equipment, ergonomic, skill, and station-capacity constraints.

For fast line-design what-if analysis, use the **RPW heuristic**.

For weekly sequencing, avoid naive batching. Use the **Part II Buffer-MILP** when the order book is small enough for CBC to prove optimality, or when exact search time is acceptable. For larger or time-limited cases, use **Goal Chasing** or the selected MILP/Goal-Chasing fallback result.

For buffer planning, do not rely only on deterministic peak buffer slots. Use the stochastic task-time and defects/rework robustness results to understand p95 risk and the possible effect of quality-related rework.

Final recommendation:

> Use MILP for strategic line design, Goal Chasing or selected MILP/GC results for operational sequencing, and robustness simulations for realistic buffer-capacity planning under uncertainty and rework risk.
