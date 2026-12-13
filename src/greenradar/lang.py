"""Tiny dependency-free Turkish/English language detector."""

from __future__ import annotations

import re

_TR_CHARS = set("çğışöüÇĞİŞÖÜ")
_TR_WORDS = {
    "ve",
    "bir",
    "bu",
    "için",
    "ile",
    "olarak",
    "olan",
    "da",
    "de",
    "yılı",
    "yılında",
    "emisyon",
    "emisyonları",
    "enerji",
    "tüketimi",
    "kapsam",
    "şirket",
    "sürdürülebilirlik",
    "toplam",
    "göre",
    "kadar",
    "hedef",
    "azaltım",
}
_EN_WORDS = {
    "the",
    "and",
    "of",
    "to",
    "in",
    "for",
    "our",
    "with",
    "is",
    "are",
    "emissions",
    "energy",
    "scope",
    "total",
    "target",
    "reduction",
    "by",
    "we",
}


def detect_language(text: str) -> str:
    sample = text[:200_000]
    tokens = re.findall(r"[A-Za-zÇĞİŞÖÜçğışöü]+", sample.lower())
    if not tokens:
        return "en"
    tr = sum(t in _TR_WORDS for t in tokens) + 0.5 * sum(c in _TR_CHARS for c in sample)
    en = sum(t in _EN_WORDS for t in tokens)
    return "tr" if tr > en else "en"
