"""Deterministic provider for tests/CI: answers from a dict or a callable."""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class MockProvider:
    name = "mock"

    def __init__(
        self,
        responses: dict | None = None,
        fn: Callable[[str, str, type | None], object] | None = None,
    ):
        self.responses = responses or {}
        self.fn = fn
        self.calls: list[tuple[str, str]] = []

    def structured(
        self, system: str, prompt: str, schema: type[T], cached_prefix: str | None = None
    ) -> T:
        prompt = f"{cached_prefix}\n\n{prompt}" if cached_prefix else prompt
        self.calls.append((system, prompt))
        if self.fn:
            out = self.fn(system, prompt, schema)
            return out if isinstance(out, schema) else schema.model_validate(out)
        data = self.responses.get(schema.__name__, {})
        return schema.model_validate(data)

    def text(self, system: str, prompt: str, cached_prefix: str | None = None) -> str:
        prompt = f"{cached_prefix}\n\n{prompt}" if cached_prefix else prompt
        self.calls.append((system, prompt))
        if self.fn:
            return str(self.fn(system, prompt, None))
        return str(self.responses.get("text", "MOCK ANSWER"))
