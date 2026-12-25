# Heuristic Approach

This repository includes meaningful heuristic methods for both stages of the project::

| Stage | Exact Solver Model | Heuristic Method |
|---|---|---|
| Part I — Long-term line design | SALBP-1 MILP | RPW — Ranked Positional Weight heuristic |
| Part II — Short-term sequencing | Buffer-MILP | Goal Chasing heuristic |

The heuristics are not trivial shortcuts. They solve the same decision problems as the solver models, but they use constructive rules to generate feasible solutions much faster.

---

## 1. Why a Heuristic Is Needed

The exact MILP solver is useful because it can produce high-quality solutions and, for small and medium cases, prove optimality. However, the MILP becomes computationally difficult as the instance size increases.

For this reason, the project includes heuristic methods as a second solution approach.

The heuristic methods are used to answer the practical question:

> If the exact solver becomes too slow, can we still produce a feasible and useful production decision quickly?

This is important for real production planning because a factory manager may not always have time to wait for a MILP solver, especially for large instances or frequent short-term schedule changes.

---

# Part I Heuristic — Ranked Positional Weight Method

## 2. Basic Idea of the RPW Heuristic

For the long-term assembly line balancing problem, the project uses the **Ranked Positional Weight (RPW)** heuristic.

The basic idea is:

> Tasks that are long and have many successor tasks should be assigned earlier, because delaying them may block many later operations.

For each task, the heuristic calculates a positional weight:

```math
PW_i = t_i + \sum_{j \in Succ(i)} t_j
```

where:

- $t_i$ is the processing time of task $i$,
- $Succ(i)$ is the set of successor tasks that depend on task $i$.

Tasks with higher positional weight are considered more important because they influence more downstream work.

---

## 3. Why RPW Fits the Line-Balancing Problem

The Part I problem has a strong precedence structure. Some assembly tasks must be completed before others can start.

RPW fits this structure because it explicitly considers successor relationships. It does not simply assign tasks by processing time alone. Instead, it prioritizes tasks that are important in the precedence graph.

This makes RPW a meaningful heuristic for assembly line balancing because:

- it respects the precedence structure,
- it considers task processing times,
- it builds a feasible workstation assignment step by step,
- it is fast enough for quick what-if analysis,
- it can be directly compared to the MILP solver.

---

## 4. How RPW Creates Feasible Solutions

The RPW heuristic creates a feasible line design using a constructive process:

1. Calculate the positional weight of every task.
2. Sort tasks from highest to lowest positional weight.
3. Select the next available task whose predecessors have already been assigned.
4. Try to assign the task to a feasible workstation.
5. A workstation is feasible only if all restrictions are satisfied:
   - cycle time is not exceeded,
   - equipment type is compatible,
   - precedence relations are respected,
   - ergonomic load limit is respected,
   - maximum number of tasks per workstation is respected,
   - skill requirement is respected.
6. If no current workstation can accept the task, open a new workstation.
7. Continue until every task is assigned.

In real-world language:

> RPW builds the assembly line by placing the most structurally important tasks first, while checking whether each station can realistically perform the assigned work.

---

## 5. How RPW Is Compared to the Solver

The RPW heuristic is compared to the Part I MILP solver using:

| Criterion | Meaning |
|---|---|
| Number of workstations | Main quality measure |
| Feasibility | Whether all restrictions are satisfied |
| Runtime | How fast the method produces a result |
| Difference from MILP | How many extra stations the heuristic uses compared with the solver |
| Scalability | Whether the method remains fast for large instances |

The expected interpretation is:

* MILP usually gives better or proven solutions, but can be slow.
* RPW gives feasible solutions very quickly, but may use more workstations.

---

## 6. Current RPW Heuristic Status

The RPW heuristic is implemented and produces feasible solutions for all tested instance sizes.

Current final-project interpretation:

* Small instance: feasible RPW solution exists and is used as a fast comparison against the MILP.
* Medium instance: feasible RPW solution exists and is directly comparable with the 14-station MILP line design.
* Large instance: feasible RPW solution exists and supports scalability comparison when the MILP reaches the time limit.
* XLarge instance: feasible RPW solution exists and shows the practical value of a fast constructive heuristic for larger instances.

The heuristic is therefore functional as a second method for the Part I line-balancing decision problem. It does not replace the MILP, but it provides a meaningful fast benchmark for solution quality, runtime, and scalability.

---

# Part II Heuristic — Goal Chasing Method

## 7. Basic Idea of Goal Chasing

For the short-term sequencing problem, the project uses the **Goal Chasing** heuristic.

The basic idea is:

> The production sequence should follow the ideal product mix as closely as possible at every sequence position.

At each position $n$, the heuristic chooses the product that minimizes the deviation between:

- the actual cumulative production so far,
- the ideal cumulative production according to demand proportions.

For each possible product choice, the heuristic calculates a deviation score:

```math
Dev(p,n) = \sum_{q \in P} \left( Actual_{q,n} - Ideal_{q,n} \right)^2
```

The product with the smallest deviation is selected for the next position.

---

## 8. Why Goal Chasing Fits the Sequencing Problem

The Part II problem is a mixed-model sequencing problem. Different PCB variants create different station workloads. If the same heavy product type is produced many times consecutively, a station may fall behind and buffer pressure can accumulate.

Goal Chasing fits this problem because it spreads product types over the sequence instead of batching them.

This is useful because:

- it avoids long blocks of the same product type,
- it keeps the product mix level over time,
- it creates smoother station workloads,
- it can reduce peak buffer pressure,
- it runs extremely fast compared with the Buffer-MILP.

In real-world language:

> Goal Chasing tries to feed products into the line in a balanced rhythm, so heavy and lighter products are mixed instead of creating long overload periods.

---

## 9. How Goal Chasing Creates Feasible Solutions

Goal Chasing creates a feasible product sequence as follows:

1. Read the weekly demand quantity $D_p$ for every product type.
2. Start with an empty production sequence.
3. At each sequence position $n$, consider only products with remaining demand.
4. For each candidate product, calculate how close the resulting cumulative production would be to the ideal demand trajectory.
5. Choose the product with the smallest deviation.
6. Reduce the remaining demand of the selected product by one.
7. Repeat until all required products are sequenced.

The sequence is feasible because:

- every position receives exactly one product,
- no product is selected more times than its demand,
- the final sequence contains exactly the required weekly demand quantity for every product.

---

## 10. How Goal Chasing Is Compared to the Solver

Goal Chasing is compared to the Part II Buffer-MILP and to a naive batching baseline.

The comparison uses:

| Criterion | Meaning |
|---|---|
| Peak buffer slots | Main quality measure |
| Runtime | How quickly the method produces a sequence |
| Feasibility | Whether the sequence satisfies all product demands |
| Improvement over naive batching | Practical value of mixed sequencing |
| Difference from MILP | Quality gap compared with solver result |
| Scalability | Whether the method remains fast for 100 and 200 orders |

The naive batching baseline produces all units of one product type together. This is useful as a comparison because it represents a simple but usually poor production policy.

---

## 11. Current Goal Chasing Heuristic Status

The Goal Chasing heuristic is implemented and has been tested on:

- 3 demand scenarios:
  - balanced,
  - imbalanced,
  - stressed,
- 4 order-book sizes:
  - 10,
  - 30,
  - 100,
  - 200.

The current result files show that Goal Chasing produces feasible sequences for the tested order books.

The heuristic is therefore already functional as a second method for the Part II sequencing decision problem.

---

## 12. What the heuristic does not guarantee

Goal Chasing is a heuristic, not an exact optimization method.

Therefore, the project should not claim that Goal Chasing is always optimal or always better than every baseline in every possible case.

The correct interpretation is:

> Goal Chasing is a fast constructive heuristic that usually improves over naive batching in the tested cases and provides a practical fallback or benchmark when the Buffer-MILP reaches the time limit.

This wording is important because some solver cases are time-limited, and some sensitivity cases show that heuristic performance can depend on cycle time and demand structure.

---

## 13. Why the Heuristics Are Meaningful

The heuristics are meaningful because they solve the same decision problems as the MILP models:

| Stage | Solver Decision | Heuristic Decision |
|---|---|---|
| Part I | Assign tasks to stations | Assign tasks to stations |
| Part II | Assign products to sequence positions | Assign products to sequence positions |

They are not just shortcuts that ignore the main problem. They create feasible production decisions and allow direct comparison with the solver approach.

---

## 14. Heuristic Approach Conclusion

The heuristic methods are implemented and evaluated.

The current heuristic approach includes:

- RPW for long-term line balancing,
- Goal Chasing for short-term mixed-model sequencing,
- feasibility checking,
- runtime comparison,
- quality comparison against MILP,
- comparison against naive batching for sequencing.

The heuristic approach is implemented and documented. Further extensions could include additional industrial data, setup times, and stochastic processing-time experiments.

- improve runtime precision where values show 0.0 ms,
- clearly label heuristic results as heuristic, not optimal,
- avoid claiming that Goal Chasing always dominates naive batching,
- keep fallback cases transparent in charts and tables,
- compare heuristic and solver results using the same objective metrics.

Overall, the heuristic approach is already a meaningful second method for the project and satisfies the repository-state requirement.
