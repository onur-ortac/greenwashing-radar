#!/usr/bin/env bash
# Measure what the Claude pass adds on the DEV set (never the hold-out).
# Needs ANTHROPIC_API_KEY (or `ant auth login`). Prints the estimate first and asks to continue.
#   scripts/eval_llm.sh [reports_dir]            # default mode: both (verify + extract)
#   GREENRADAR_LLM_MODE=verify scripts/eval_llm.sh
set -euo pipefail
cd "$(dirname "$0")/.."
REPORTS="${1:-data/reports}"  # scripts/fetch_reports.py puts them there
MODE="${GREENRADAR_LLM_MODE:-both}"
echo "== cost estimate (dev set) =="
greenradar cost --gold data/eval/gold --reports "$REPORTS" | head -3
read -r -p "Run the Claude evaluation on the dev set? [y/N] " ok
[[ "$ok" == "y" || "$ok" == "Y" ]] || exit 0
mkdir -p results
greenradar eval --gold data/eval/gold --reports "$REPORTS" --out results/eval_dev_rules.json >/dev/null
greenradar eval --gold data/eval/gold --reports "$REPORTS" --llm anthropic --llm-mode "$MODE" \
  --out "results/eval_dev_llm_${MODE}.json" >/dev/null
python - "$MODE" <<'PY'
import json, sys
mode = sys.argv[1]
a = json.load(open("results/eval_dev_rules.json"))["summary"]
b = json.load(open(f"results/eval_dev_llm_{mode}.json"))["summary"]
for k in ("kpi_recall", "kpi_precision", "reporting_year_kpi_accuracy", "target_recall", "target_precision"):
    print(f"{k:30s} rules {a[k]:.3f}  ->  rules+claude[{mode}] {b[k]:.3f}")
print("usage:", b.get("llm_usage"))
PY
