"""Cost estimate for the Claude pass, before spending anything.

Prices are USD per million tokens for claude-opus-5-5 (Anthropic API list prices, Nov 2026):
input $4, output $20, cache write 1.25x input, cache read $0.20. Override with env vars
GREENRADAR_PRICE_IN / _OUT / _CACHE_READ if they change.

Per report the pipeline makes two calls that share one excerpt block (prompt-cached):
  1. verify: excerpts (cache write) + the rule values to check
  2. extract: excerpts (cache read) + the extraction task
Output includes adaptive thinking, so it is estimated generously.
"""

from __future__ import annotations

import os

from ..models import Document

PRICE_IN = float(os.getenv("GREENRADAR_PRICE_IN", 4.0))
PRICE_OUT = float(os.getenv("GREENRADAR_PRICE_OUT", 20.0))
PRICE_CACHE_READ = float(os.getenv("GREENRADAR_PRICE_CACHE_READ", 0.20))
PRICE_CACHE_WRITE = 1.25 * PRICE_IN
CHARS_PER_TOKEN = 3.2  # Turkish text and table digits tokenise denser than English prose
OUT_TOKENS_PER_CALL = 4000


def tokens(text: str) -> int:
    return int(len(text) / CHARS_PER_TOKEN) + 1


def estimate_document(doc: Document, n_rule_kpis: int, context: str) -> dict:
    ctx = tokens(context)
    task = 900 + 60 * n_rule_kpis  # instructions + one line per value to verify
    usd = (
        ctx * PRICE_CACHE_WRITE
        + task * PRICE_IN
        + OUT_TOKENS_PER_CALL * PRICE_OUT  # verify
        + ctx * PRICE_CACHE_READ
        + 600 * PRICE_IN
        + OUT_TOKENS_PER_CALL * PRICE_OUT  # extract
    ) / 1e6
    return {"context_tokens": ctx, "values_to_verify": n_rule_kpis, "usd": round(usd, 4)}


def actual_cost(usage: dict) -> float:
    """USD from the token totals an AnthropicProvider accumulated."""
    return round(
        (
            usage.get("input", 0) * PRICE_IN
            + usage.get("output", 0) * PRICE_OUT
            + usage.get("cache_read", 0) * PRICE_CACHE_READ
            + usage.get("cache_write", 0) * PRICE_CACHE_WRITE
        )
        / 1e6,
        4,
    )
