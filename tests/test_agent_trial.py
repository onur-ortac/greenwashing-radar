"""Replayed agent answers must belong to the exact prompt the pipeline builds."""

import importlib.util
from pathlib import Path

import pytest

from greenradar.analyzer import analyze_document
from greenradar.pdf import document_from_text

spec = importlib.util.spec_from_file_location(
    "agent_trial", Path(__file__).resolve().parents[1] / "scripts" / "agent_trial.py"
)
agent_trial = importlib.util.module_from_spec(spec)
spec.loader.exec_module(agent_trial)

TEXT = "GHG emissions (tCO2e) | 2022 | 2023\nScope 1 emissions | 1,200 | 1,100\n"


def _saved(doc, verdict):
    rec = agent_trial.Recorder()
    base = analyze_document(doc, llm=rec, llm_mode="verify")
    check = {
        "verdict": verdict,
        "corrected_value_as_printed": None,
        "corrected_unit_as_printed": None,
        "reason": "test",
    }
    n = sum(k.method == "rule" for k in base.kpis)
    return base, {
        "prompt_sha256": agent_trial.digest(*rec.calls[0]),
        "checks": [{"id": i, **check} for i in range(n)],
    }


def test_recording_changes_nothing_and_replay_applies_answers():
    doc = document_from_text(TEXT)
    base, saved = _saved(doc, "rejected")
    assert base.series == analyze_document(doc).series != {}
    after = analyze_document(doc, llm=agent_trial.Replay(saved), llm_mode="verify")
    assert after.kpis == []


def test_replay_refuses_an_answer_for_another_prompt():
    _, saved = _saved(document_from_text(TEXT), "confirmed")
    other = document_from_text(TEXT.replace("1,100", "1,150"))
    with pytest.raises(RuntimeError, match="prompt changed"):
        analyze_document(other, llm=agent_trial.Replay(saved), llm_mode="verify")
