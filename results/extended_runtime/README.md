# Extended MILP runtime experiment

The main results use a 600-second CBC limit. This folder repeats the two instances that
hit that limit with 8 hours of runtime.

| Instance | 600 s | 8 h | CBC lower bound after 8 h |
| --- | ---: | ---: | ---: |
| Large (70 tasks) | 22 | 21 | 19.93, so at least 20 stations |
| Extra-large (100 tasks) | 37 | 36 | 32.56, so at least 33 stations |

Both 8-hour runs stopped at the time limit. 21 and 36 are feasible solutions, not proven optima.
