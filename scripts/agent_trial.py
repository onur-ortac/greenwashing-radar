"""Try the Claude verifier without an API key: export its prompts, replay saved answers.

An agent answers the exact text `verify_kpis` would send to the API. The answers then go
through the normal pipeline, so corrections face the same grounding check and the score comes
from the same evaluation code. DEV reports only: the hold-out folders are never read here.

    python scripts/agent_trial.py export --reports data/reports --work /tmp/trial
    #  -> /tmp/trial/in/rNN.txt; an agent writes /tmp/trial/out/rNN.json
    python scripts/agent_trial.py collect --work /tmp/trial    # answers -> results/agent_trial
    python scripts/agent_trial.py score --reports data/reports
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from greenradar.analyzer import analyze_document
from greenradar.evaluation import kpi_match
from greenradar.llm.extractor import LLMVerification
from greenradar.pdf import load_pdf

ROOT = Path(__file__).resolve().parents[1]
GOLD = ROOT / "data/eval/gold"  # dev labels; deliberately not configurable
ANSWERS = ROOT / "results/agent_trial/answers"
TOL = 0.01


def digest(system: str, prompt: str) -> str:
    return hashlib.sha256(f"{system}\n\n{prompt}".encode()).hexdigest()


class Recorder:
    """Keeps the prompt and answers nothing, so every rule value stays as it is."""

    name = "recorder"

    def __init__(self):
        self.calls: list[tuple[str, str]] = []

    def structured(self, system, prompt, schema, cached_prefix=None):
        self.calls.append((system, f"{cached_prefix}\n\n{prompt}"))
        return schema()


class Replay:
    """Returns a saved answer, but only for the prompt it was written for."""

    name = "agent-replay"

    def __init__(self, saved: dict):
        self.saved = saved

    def structured(self, system, prompt, schema, cached_prefix=None):
        if digest(system, f"{cached_prefix}\n\n{prompt}") != self.saved["prompt_sha256"]:
            raise RuntimeError("the prompt changed since this answer was recorded")
        return schema.model_validate({"checks": self.saved["checks"]})


def export_one(pdf: Path) -> tuple[str, str, str] | None:
    rec = Recorder()
    analyze_document(load_pdf(pdf), llm=rec, llm_mode="verify")
    return (pdf.stem, *rec.calls[0]) if rec.calls else None


def dev_pdfs(reports: Path) -> list[Path]:
    pdfs = [reports / f"{g.stem}.pdf" for g in sorted(GOLD.glob("*.json"))]
    missing = [p.name for p in pdfs if not p.exists()]
    if missing:
        raise SystemExit(f"missing reports: {missing}")
    return pdfs


def export(reports: Path, work: Path) -> None:
    (work / "in").mkdir(parents=True, exist_ok=True)
    (work / "out").mkdir(exist_ok=True)
    with ProcessPoolExecutor() as ex:
        rows = [r for r in ex.map(export_one, dev_pdfs(reports)) if r]
    index = {}
    for i, (doc_id, system, prompt) in enumerate(rows, 1):
        # neutral names: the agent does not need to know which label file belongs to a report
        (work / "in" / f"r{i:02d}.txt").write_text(f"{system}\n\n{prompt}", encoding="utf-8")
        index[f"r{i:02d}"] = {"id": doc_id, "prompt_sha256": digest(system, prompt)}
    (work / "index.json").write_text(json.dumps(index, indent=1), encoding="utf-8")
    print(f"{len(rows)} prompts written to {work / 'in'}")


def collect(work: Path) -> None:
    ANSWERS.mkdir(parents=True, exist_ok=True)
    for name, meta in json.loads((work / "index.json").read_text(encoding="utf-8")).items():
        raw = json.loads((work / "out" / f"{name}.json").read_text(encoding="utf-8"))
        checks = LLMVerification.model_validate(raw).model_dump(mode="json")["checks"]
        (ANSWERS / f"{meta['id']}.json").write_text(
            json.dumps(
                {"prompt_sha256": meta["prompt_sha256"], "checks": checks},
                ensure_ascii=False,
                indent=1,
            )
            + "\n",
            encoding="utf-8",
        )


def score_one(pdf: Path) -> dict:
    doc = load_pdf(pdf)
    gold = json.loads((GOLD / f"{pdf.stem}.json").read_text(encoding="utf-8"))
    base = analyze_document(doc)
    saved = ANSWERS / f"{pdf.stem}.json"
    after, checks = base, {}
    if saved.exists():
        ans = json.loads(saved.read_text(encoding="utf-8"))
        after = analyze_document(doc, llm=Replay(ans), llm_mode="verify")
        rule = [k for k in base.kpis if k.method == "rule" and k.page]
        by_id = {c["id"]: c for c in ans["checks"]}
        checks = {(k.metric.value, k.year): by_id.get(i) for i, k in enumerate(rule)}
    rows = []
    for g in gold["kpis"]:
        key = (g["metric"], g["year"])
        ra, rc = kpi_match(base, *key, g["value"], TOL)
        va, vc = kpi_match(after, *key, g["value"], TOL)
        c = checks.get(key) or {}
        rows.append(
            {
                "id": pdf.stem,
                "language": gold["language"],
                "metric": key[0],
                "year": key[1],
                "gold": g["value"],
                "rules": base.series.get(key[0], {}).get(key[1]),
                "verified": after.series.get(key[0], {}).get(key[1]),
                "rules_state": "right" if rc else "wrong" if ra else "missing",
                "verified_state": "right" if vc else "wrong" if va else "missing",
                "verdict": c.get("verdict"),
                "reason": c.get("reason"),
            }
        )
    verdicts: dict[str, int] = {}
    for c in checks.values():
        v = c["verdict"] if c else "unanswered"
        verdicts[v] = verdicts.get(v, 0) + 1
    return {"id": pdf.stem, "rows": rows, "verdicts": verdicts}


def rates(rows: list[dict], state: str) -> dict:
    right = sum(r[state] == "right" for r in rows)
    wrong = sum(r[state] == "wrong" for r in rows)
    p, r = right / max(right + wrong, 1), right / max(len(rows), 1)
    return {
        "right": right,
        "wrong": wrong,
        "missing": len(rows) - right - wrong,
        "recall": round(r, 3),
        "precision": round(p, 3),
        "f1": round(2 * p * r / max(p + r, 1e-9), 3),
    }


def bootstrap(docs: list[dict], n: int = 2000) -> dict:
    """95% interval of (verified - rules), resampling whole reports."""
    rng = random.Random(0)
    diffs: dict[str, list[float]] = {"recall": [], "precision": [], "f1": []}
    for _ in range(n):
        rows = [r for d in rng.choices(docs, k=len(docs)) for r in d["rows"]]
        a, b = rates(rows, "rules_state"), rates(rows, "verified_state")
        for k, v in diffs.items():
            v.append(b[k] - a[k])
    return {
        k: [round(sorted(v)[int(n * 0.025)], 3), round(sorted(v)[int(n * 0.975)], 3)]
        for k, v in diffs.items()
    }


def score(reports: Path) -> None:
    with ProcessPoolExecutor() as ex:
        docs = list(ex.map(score_one, dev_pdfs(reports)))
    rows = [r for d in docs for r in d["rows"]]
    moves: dict[str, int] = {}
    verdicts: dict[str, int] = {}
    for r in rows:
        k = f"{r['rules_state']} -> {r['verified_state']}"
        moves[k] = moves.get(k, 0) + 1
    for d in docs:
        for k, v in d["verdicts"].items():
            verdicts[k] = verdicts.get(k, 0) + v
    groups = {"all": rows}
    for lang in ("tr", "en"):
        groups[lang] = [r for r in rows if r["language"] == lang]
    out = {
        "documents": len(docs),
        "labels": len(rows),
        "scores": {
            g: {"rules": rates(x, "rules_state"), "rules+verifier": rates(x, "verified_state")}
            for g, x in groups.items()
        },
        "difference_95ci": bootstrap(docs),
        "moves": dict(sorted(moves.items())),
        "verdicts_on_all_rule_values": verdicts,
        "changed_or_disputed": [
            r
            for r in rows
            if r["rules_state"] != r["verified_state"]
            or (r["rules_state"] == "wrong" and r["verdict"] == "confirmed")
        ],
    }
    path = ANSWERS.parent / "summary.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "changed_or_disputed"}, indent=1))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=["export", "collect", "score"])
    ap.add_argument("--reports", type=Path, default=ROOT / "data/reports")
    ap.add_argument("--work", type=Path, default=Path("/tmp/greenradar-agent-trial"))
    a = ap.parse_args()
    if a.cmd == "export":
        export(a.reports, a.work)
    elif a.cmd == "collect":
        collect(a.work)
    else:
        score(a.reports)
