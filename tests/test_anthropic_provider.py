"""Request shape of the Claude provider, checked offline with a fake client."""

import json
from types import SimpleNamespace

import pytest

pytest.importorskip("anthropic")

from greenradar.llm.anthropic_provider import AnthropicProvider  # noqa: E402
from greenradar.llm.cost import actual_cost  # noqa: E402
from greenradar.llm.extractor import LLMVerification  # noqa: E402


class FakeMessages:
    def __init__(self):
        self.kwargs = None

    def create(self, **kwargs):
        self.kwargs = kwargs
        usage = SimpleNamespace(
            input_tokens=100,
            output_tokens=50,
            cache_read_input_tokens=1000,
            cache_creation_input_tokens=0,
        )
        body = json.dumps({"checks": []})
        return SimpleNamespace(
            stop_reason="end_turn", usage=usage, content=[SimpleNamespace(type="text", text=body)]
        )


def test_request_shape_caching_and_usage():
    fake = FakeMessages()
    client = SimpleNamespace(beta=SimpleNamespace(messages=fake))
    p = AnthropicProvider(client=client)
    out = p.structured("SYS", "TASK", LLMVerification, cached_prefix="EXCERPTS: ...")
    assert out.checks == []
    kw = fake.kwargs
    assert kw["model"] == "claude-opus-5-5"
    assert kw["fallbacks"] == "default" and "server-side-fallback-2026-07-01" in kw["betas"]
    blocks = kw["messages"][0]["content"]
    assert blocks[0]["cache_control"] == {"type": "ephemeral"} and blocks[1]["text"] == "TASK"
    fmt = kw["output_config"]["format"]
    assert fmt["type"] == "json_schema" and fmt["schema"]["additionalProperties"] is False
    assert p.usage["calls"] == 1 and p.usage["cache_read"] == 1000
    assert actual_cost(p.usage) > 0
