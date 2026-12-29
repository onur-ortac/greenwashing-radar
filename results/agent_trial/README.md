# Claude verifier: agent trial on the dev reports (2026-12-28)

**Provisional.** This was an agent trial, not a run of the API, and the gold labels it is scored
against were also made by Claude and have not been checked by a human. Labels and verifier may
share the same misreadings. The 13 hold-out reports were not used.

## Question

Does `verify_kpis` (Claude confirms, corrects or rejects each value the rules found) improve on
the rules alone?

## Result: yes, on the dev set

| 41 dev reports, 558 KPI labels | right | wrong | missing | recall | precision | F1 |
|---|---|---|---|---|---|---|
| rules v3 | 406 | 52 | 100 | 0.728 | 0.886 | 0.799 |
| rules v3 + verifier | 427 | 15 | 116 | 0.765 | 0.966 | 0.854 |
| difference, 95% interval (reports resampled) | | | | +0.010 to +0.071 | +0.042 to +0.128 | +0.024 to +0.091 |

Turkish: recall 0.714 → 0.764, precision 0.873 → 0.958. English: 0.757 → 0.769 and 0.916 → 0.985.
The interval covers the choice of reports only. It does not cover label errors or a second run
giving different answers; the trial was run once.

Of the 52 wrong values, 26 were fixed, 11 were removed and 15 stayed wrong. Of the 406 right
values, 401 were kept and 5 were removed.

## What it cannot tell

- **Missing values.** The verifier only sees what the rules found, so the 100 misses are untouched.
  The separate `extract` pass aims at those and was not tried.
- **Values without a label.** The rules produced 655 values and 211 have no gold label. The
  verifier rejected 106 of those and corrected 3; whether it was right is not measured.
- **Unseen reports.** The rules were tuned on these same 41 reports, so this is not a
  generalisation number.

## Where it went wrong

- **"Total GHG" has no fixed meaning.** Four of the 5 right values it removed are Scope 1+2 totals
  that the labels accept and the verifier rejects because Scope 3 is missing. The labels themselves
  use both meanings: where it can be computed, 44 totals are Scope 1+2+3 and 13 are Scope 1+2.
  The prompt does not say which one is wanted.
- **Good corrections that the code threw away.** Four corrections equal the label but were dropped
  because the unit parser does not know "milyon L" or "1000 m3" (cimsa-2024 and sasa-2025 water).
  The old value, already judged wrong, is then kept.
- **Confirmed, but the label disagrees (6).** anadoluefes-2023 scope2 2022, sabanci-2023 total_ghg
  2021-2023, videndum-2023 total_ghg 2023, wellsfargo-2025 total_ghg 2025. These are worth looking
  at first in the label check: either side may be right.

## How it was run

- `scripts/agent_trial.py export` wrote the exact text `verify_kpis` sends (system prompt, excerpts,
  values) for each report. One report has no rule values, so there were 40 prompts.
- 8 independent agents (Claude Opus 5.6) answered 5 prompts each, under neutral file names, and were
  told to open nothing else. Their tool-call counts fit that; the transcripts were not available
  to confirm it.
- The answers went through the normal pipeline and grounding check via a replay provider, and were
  scored with the matching function of `greenradar eval`. The rules row reproduces the published
  0.728 / 0.886.

Differences from the API path: the code defaults to `claude-opus-5-5` at medium effort with one call
per report and an enforced JSON schema; the agents ran another model, saw 5 reports in one
conversation and had their own agent instructions around the prompt. In one prompt (microsoftfacts)
3 NUL characters were replaced by spaces so the file could be opened as text.

`answers/` holds the verdicts, each tied to its prompt by hash. `summary.json` lists every label
whose state changed. To score again: `python scripts/agent_trial.py score --reports data/reports`.
