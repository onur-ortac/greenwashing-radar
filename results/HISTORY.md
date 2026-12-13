# Evaluation history (honest log)

| date (UTC) | version | split | docs | KPI recall | KPI precision | report-year KPI acc. | target recall | target precision |
|---|---|---|---|---|---|---|---|---|
| 2026-12-13 20:45 | rules v1 (tuned on dev only) | dev (12) | 12 | 0.698 | 0.831 | 0.667 | 0.727 | 0.480 |
| 2026-12-13 20:45 | rules v1 | **test (13, never inspected)** | 13 | **0.222** | **0.376** | 0.264 | 0.606 | 0.351 |

Finding: hand-written rules tuned on 12 reports did not generalise to 13 unseen ones
(precision fell from 83% to 38%). Real report layouts vary far more than any rule set
anticipates. After this measurement the former test half was opened for development, and a
fresh hold-out set (labelled separately, never inspected) is used for the final number.
