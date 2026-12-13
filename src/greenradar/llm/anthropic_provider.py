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

    def _create(self, system: str, prompt: str, output_format: dict | None = None):
        output_config: dict = {"effort": self.effort}
        if output_format:
            output_config["format"] = output_format
        # Server-side refusal fallback: if the model declines (e.g. classifier false
        # positive), the API retries on a fallback model inside the same call.
        resp = self.client.beta.messages.create(
            model=self.model,
            max_tokens=16000,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_config=output_config,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if resp.stop_reason == "refusal":
            raise RuntimeError("model refused the request")
        return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")

    def structured(self, system: str, prompt: str, schema: type[T]) -> T:
        js = schema.model_json_schema()
        raw = self._create(system, prompt, {"type": "json_schema", "schema": _strict(js)})
        return schema.model_validate(json.loads(raw))

    def text(self, system: str, prompt: str) -> str:
        return self._create(system, prompt)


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
