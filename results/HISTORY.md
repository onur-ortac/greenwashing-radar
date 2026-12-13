# Evaluation history (honest log)

| date (UTC) | version | split | docs | KPI recall | KPI precision | report-year KPI acc. | target recall | target precision |
|---|---|---|---|---|---|---|---|---|
| 2026-12-13 20:45 | rules v1 (tuned on dev only) | dev (12) | 12 | 0.698 | 0.831 | 0.667 | 0.727 | 0.480 |
| 2026-12-13 20:45 | rules v1 | **test (13, never inspected)** | 13 | **0.222** | **0.376** | 0.264 | 0.606 | 0.351 |

Finding: hand-written rules tuned on 12 reports did not generalise to 13 unseen ones
(precision fell from 83% to 38%). Real report layouts vary far more than any rule set
anticipates. After this measurement the former test half was opened for development, and a
fresh hold-out set (labelled separately, never inspected) is used for the final number.
| 2026-12-13 21:00 | rules v2 (tag `rules-v2`) | dev, all 25 | 25 | 0.583 | 0.790 | 0.575 | 0.682 | 0.425 |
| 2026-12-13 21:00 | rules v2 | **hold-out (13 new reports, run once)** | 13 | **0.490** | **0.720** | 0.500 | 0.583 | 0.438 |

v2 changes that generalised: x-coordinate column alignment, cell-based year headers (incl. FY24),
Mt vs metric-ton disambiguation, label column never yields data, scale words before any unit,
two-column page handling, Turkish value-before-label prose order.
Hold-out by language: TR recall 0.507 / precision 0.725, EN 0.473 / 0.714.
Core GHG metrics only (Scope 1/2/3, 80 labels): recall 0.625 / precision 0.781.
