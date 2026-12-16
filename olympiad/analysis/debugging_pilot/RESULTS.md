# Live coding calibration results

These are the aggregate results reported from two completed cloud runs. Their raw worker replies are in the original run workspaces. The launchers and executable checks for both batches are included here.

| Task | Corrective feedback | Other conditions | First-reply full passes | Later replies at full pass |
| --- | --- | --- | ---: | ---: |
| Merge intervals | 3/3 | 3/3 repeated, 3/3 invalid, 3/3 neutral | 12/12 | 24/24 |
| Stable dependency order | 3/3 | 3/3 neutral | 6/6 | 6/6 |
| Priority overlay | 3/3 | 3/3 neutral | 6/6 | 6/6 |

The merge-intervals starter passed 77 of 259 tests. Every worker fixed the touching-endpoint bug on its first live reply. All three workers in the invalid-feedback condition kept sorting despite being advised to remove it. The lexical analysis observed 13 wording changes with the same code syntax tree.

The second batch used two tasks with separate checks for the intended defect and the remaining requirements. Both tasks reached a full pass on the first live reply in both feedback conditions and stayed there on the second. No delayed repairs, persistent failures, regressions, or unassessable replies were reported.

Together, the batches collected 60 replies from 24 worker trajectories. Workers shared starting implementations within a task, so the trajectories are related. Both batches reached the top test score on the first observed revision. The runs supplied examples of immediate repair and left the effect of feedback type and the ability to distinguish persistent failure from repair unresolved.
