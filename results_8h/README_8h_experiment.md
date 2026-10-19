# Extended MILP Runtime Experiment

This folder stores the separate 8-hour MILP runtime experiment.

The main project results remain the 600-second benchmark.

Comparison goal:
- large: 600 s vs 8 h
- xlarge: 600 s vs 8 h

Reporting rule:
8-hour results are proven optimal only if solver status is Optimal.
If the solver reaches the time limit, the result is a feasible incumbent, not a proven optimum.
