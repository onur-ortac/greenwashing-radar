"""Pluggable LLM provider layer.

`get_provider()` returns Claude when an API key / credential is configured, otherwise
None (the pipeline then runs fully rule-based). `MockProvider` gives deterministic
responses for tests and CI.
"""

from .base import LLMProvider, get_provider
from .mock import MockProvider

__all__ = ["LLMProvider", "MockProvider", "get_provider"]
