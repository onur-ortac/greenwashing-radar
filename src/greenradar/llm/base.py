from __future__ import annotations

import os
from typing import Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class LLMProvider(Protocol):
    name: str

    def structured(
        self, system: str, prompt: str, schema: type[T], cached_prefix: str | None = None
    ) -> T:
        """Return an instance of `schema` produced by the model.

        `cached_prefix` (report excerpts shared by several calls) is sent before `prompt`
        and marked for prompt caching where the provider supports it.
        """
        ...

    def text(self, system: str, prompt: str, cached_prefix: str | None = None) -> str: ...


def get_provider(name: str | None = None) -> LLMProvider | None:
    """Resolve a provider from an explicit name or the GREENRADAR_LLM env var.

    "anthropic" (default when ANTHROPIC_API_KEY is set) | "mock" | "none".
    """
    name = (
        name
        or os.getenv("GREENRADAR_LLM")
        or ("anthropic" if os.getenv("ANTHROPIC_API_KEY") else "none")
    ).lower()
    if name == "none":
        return None
    if name == "mock":
        from .mock import MockProvider

        return MockProvider()
    if name in ("anthropic", "claude"):
        from .anthropic_provider import AnthropicProvider

        return AnthropicProvider(model=os.getenv("GREENRADAR_MODEL"))
    raise ValueError(f"unknown LLM provider: {name}")
