# Evaluation history (honest log)

| date (UTC) | version | split | docs | KPI recall | KPI precision | report-year KPI acc. | target recall | target precision |
|---|---|---|---|---|---|---|---|---|
| 2026-12-13 20:45 | rules v1 (tuned on dev only) | dev (12) | 12 | 0.698 | 0.831 | 0.667 | 0.727 | 0.480 |
| 2026-12-13 20:45 | rules v1 | **test (13, never inspected)** | 13 | **0.222** | **0.376** | 0.264 | 0.606 | 0.351 |

Finding: hand-written rules tuned on 12 reports did not generalise to 13 unseen ones
(precision fell from 83% to 38%). Real report layouts vary far more than any rule set
anticipates. After this measurement the former test half was opened for development, and a
fresh hold-out set (labelled separately, never inspected) is used for the final number.
| 2026-12-13 21:00 | rules v2 (`rules-v2`, commit [6d4eb28](https://github.com/onur-ortac/greenwashing-radar/commit/6d4eb28)) | dev, all 25 | 25 | 0.583 | 0.790 | 0.575 | 0.682 | 0.425 |
| 2026-12-13 21:00 | rules v2 | **hold-out (13 new reports, run once)** | 13 | **0.490** | **0.720** | 0.500 | 0.583 | 0.438 |

v2 changes that generalised: x-coordinate column alignment, cell-based year headers (incl. FY24),
Mt vs metric-ton disambiguation, label column never yields data, scale words before any unit,
two-column page handling, Turkish value-before-label prose order.
Hold-out by language: TR recall 0.507 / precision 0.725, EN 0.473 / 0.714.
Core GHG metrics only (Scope 1/2/3, 80 labels): recall 0.625 / precision 0.781.

## Round 2 (2026-12-13 21:00–22:10 UTC)

Dev set grew from 25 to 41 reports (+10 table-heavy Turkish, +6 TSRS/EN; 558 KPI labels).
The 10 new Turkish reports, scored with rules v2 *before* any tuning on them, gave recall
**0.32**: another fresh-data reminder that table layouts vary a lot.

| date (UTC) | version | split | docs | KPI recall | KPI precision | report-year KPI acc. | target recall | target precision |
|---|---|---|---|---|---|---|---|---|
| 2026-12-13 22:05 | rules v3 (`rules-v3`, commit [b9ee409](https://github.com/onur-ortac/greenwashing-radar/commit/b9ee409)) | dev, all 41 | 41 | 0.728 | 0.886 | 0.691 | 0.559 | 0.437 |
| 2026-12-13 22:10 | rules v3 | **hold-out (same 13, second use)** | 13 | **0.531** | **0.655** | 0.517 | 0.583 | 0.457 |

The hold-out was used a second time. No rule was changed after either hold-out run, so it is
still unseen by the tuning process, but readers should know it has now been reported twice.

What changed on the hold-out (v2 → v3): misses fell from 47 to 28, wrong values rose from 28 to
41. The new rules (right-hand tables, year-row tables, bare "Toplam" rows, label lines above unit
rows) find many more values, and on unseen layouts some of them land on the wrong cell. F1 is
flat (0.583 → 0.587). Turkish improved (recall 0.507 → 0.589, precision 0.725 → 0.694); English
did not (recall 0.473 → 0.473, precision 0.714 → 0.614). Core GHG (Scope 1/2/3, 80 labels):
recall 0.625 → 0.637, precision 0.781 → 0.729.

Conclusion: more rules move the errors around rather than removing them. The next real step
is a verifier (the grounded Claude pass) on top of the rules, not more rules.
Stopping bar: dev plateau (last three changes +0.5, +0.6, +0.0 points recall) reached;
the stretch bar (dev 0.80 / 0.88) was not.

## Claude verifier, agent trial (2026-12-28, provisional)

Independent agents answered the verifier prompts instead of the API. Dev reports only; the hold-out
was not used. Labels are Claude-made and not human-checked. Details: [agent_trial](agent_trial/README.md).

| date (UTC) | version | split | docs | KPI recall | KPI precision |
|---|---|---|---|---|---|
| 2026-12-28 | rules v3 | dev, all 41 | 41 | 0.728 | 0.886 |
| 2026-12-28 | rules v3 + verifier (agents, one run) | dev, all 41 | 41 | 0.765 | 0.966 |
