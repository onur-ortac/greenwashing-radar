"""Claude provider (Anthropic SDK) with JSON-schema structured outputs."""

from __future__ import annotations

import json
from typing import TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)

DEFAULT_MODEL = "claude-opus-5-5"


class AnthropicProvider:
    def __init__(self, model: str | None = None, effort: str = "medium", client=None):
        import anthropic

        self.client = client or anthropic.Anthropic()
        self.model = model or DEFAULT_MODEL
        self.effort = effort
        self.name = f"anthropic:{self.model}"
        # running token totals, for cost reporting (see greenradar.llm.cost)
        self.usage = {"input": 0, "output": 0, "cache_read": 0, "cache_write": 0, "calls": 0}

    def _create(
        self,
        system: str,
        prompt: str,
        output_format: dict | None = None,
        cached_prefix: str | None = None,
    ):
        output_config: dict = {"effort": self.effort}
        if output_format:
            output_config["format"] = output_format
        # Server-side refusal fallback: if the model declines (e.g. classifier false
        # positive), the API retries on a fallback model inside the same call.
        resp = self.client.beta.messages.create(
            model=self.model,
            max_tokens=16000,
            system=[{"type": "text", "text": system}],
            messages=[{"role": "user", "content": _content(prompt, cached_prefix)}],
            output_config=output_config,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        self._count(resp)
        if resp.stop_reason == "refusal":
            raise RuntimeError("model refused the request")
        return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")

    def _count(self, resp) -> None:
        u = getattr(resp, "usage", None)
        if u is None:
            return
        self.usage["calls"] += 1
        self.usage["input"] += getattr(u, "input_tokens", 0) or 0
        self.usage["output"] += getattr(u, "output_tokens", 0) or 0
        self.usage["cache_read"] += getattr(u, "cache_read_input_tokens", 0) or 0
        self.usage["cache_write"] += getattr(u, "cache_creation_input_tokens", 0) or 0

    def structured(
        self, system: str, prompt: str, schema: type[T], cached_prefix: str | None = None
    ) -> T:
        js = schema.model_json_schema()
        raw = self._create(
            system, prompt, {"type": "json_schema", "schema": _strict(js)}, cached_prefix
        )
        return schema.model_validate(json.loads(raw))

    def text(self, system: str, prompt: str, cached_prefix: str | None = None) -> str:
        return self._create(system, prompt, cached_prefix=cached_prefix)


def _content(prompt: str, cached_prefix: str | None) -> list[dict]:
    """User content. The report excerpts go first with a cache breakpoint, so the second call
    on the same report (verification after extraction) reads them from the prompt cache."""
    blocks: list[dict] = []
    if cached_prefix:
        blocks.append(
            {"type": "text", "text": cached_prefix, "cache_control": {"type": "ephemeral"}}
        )
    blocks.append({"type": "text", "text": prompt})
    return blocks


def _strict(schema: dict) -> dict:
    """Structured outputs require additionalProperties=false on every object."""
    if isinstance(schema, dict):
        if schema.get("type") == "object":
            schema.setdefault("additionalProperties", False)
            if "properties" in schema:
                schema["required"] = list(schema["properties"].keys())
        for v in schema.values():
            if isinstance(v, dict):
                _strict(v)
            elif isinstance(v, list):
                for x in v:
                    _strict(x)
    return schema
