"""Rule-based extraction of climate targets and claims (TR + EN)."""

from __future__ import annotations

import re

from ..models import Document, Target, TargetType

_SENT_SPLIT = re.compile(r"(?<=[.!?;])\s+(?=[A-ZÇĞİÖŞÜ0-9•▪-])|\n(?=[•▪\-–]\s)")

PCT = re.compile(
    r"(?:%\s?(\d{1,3}(?:[.,]\d+)?)|(\d{1,3}(?:[.,]\d+)?)\s?(?:%|percent|per\s+cent|yüzde))", re.I
)
PCT_TR_WORD = re.compile(r"yüzde\s?(\d{1,3})", re.I)
TARGET_YEAR = re.compile(
    r"(?:by|until|before|in|through|within|to)\s+(?:the\s+end\s+of\s+)?(?:FY\s?)?(20[2-6]\d)|"
    r"(20[2-6]\d)\s*(?:'?\s*(?:yılına|yılı\s+sonuna|e|a|ya|ye|’?e|’?a)\s+kadar|yılında|hedef)|"
    r"(20[2-6]\d)\s+(?:target|goal|hedef)",
    re.I,
)
BASE_YEAR = re.compile(
    r"(?:from|against|compared\s+(?:to|with)|relative\s+to|versus|vs\.?|over|baseline\s+(?:of|year)?)\s+(?:a\s+|the\s+|our\s+)?(?:FY\s?)?(20[0-2]\d|199\d)|"
    r"(20[0-2]\d|199\d)\s*(?:baseline|base[\s-]year|levels?|baz\s+yıl|baz\s+alınarak|yılına\s+(?:göre|kıyasla|oranla)|referans)|"
    r"(?:baz\s+yıl[ıi]?|base\s+year)\s*(?:olan|:|of|=)?\s*(20[0-2]\d|199\d)",
    re.I,
)
REDUCE = re.compile(r"reduc|cut|lower|decreas|abate|halv|azalt|düşür|indir", re.I)
NET_ZERO = re.compile(
    r"net[\s-]?zero|net[\s-]?sıfır|net\s+0\b|sıfır\s+net|climate\s+neutral(?:ity)?\b(?!.*operations)",
    re.I,
)
NEUTRAL = re.compile(
    r"carbon[\s-]neutral|karbon[\s-]nötr|carbon\s+neutrality|iklim\s+nötr|climate[\s-]neutral", re.I
)
RENEW = re.compile(
    r"(100|\d{2})\s?%\s+(?:renewable|yenilenebilir)|(?:renewable|yenilenebilir)[^.]{0,60}(100|\d{2})\s?%|%\s?(100|\d{2})\s+yenilenebilir|RE100",
    re.I,
)
INTENSITY = re.compile(
    r"intensity|per\s+(unit|tonne|ton|product|revenue|vehicle|employee)|yoğunlu|birim\s+başına|ton\s+başına",
    re.I,
)
COMMIT = re.compile(
    r"\b(aim|target|goal|commit|pledge|plan|strive|ambition|will|seek|hedef|taahhüt|amaçl|planl|hedefl)",
    re.I,
)
SCOPE_MENTION = re.compile(
    r"(?:scope|kapsam)s?\s*((?:\d\s*(?:,|and|&|\+|ve|-|–|/)?\s*){1,3})", re.I
)


def _scopes(sentence: str) -> list[str]:
    scopes: set[str] = set()
    for m in SCOPE_MENTION.finditer(sentence):
        for d in re.findall(r"[123]", m.group(1)):
            scopes.add(f"scope{d}")
    if not scopes and re.search(
        r"operational|operasyonel|own\s+operations|faaliyetlerimiz", sentence, re.I
    ):
        scopes = {"scope1", "scope2"}
    return sorted(scopes)


def split_sentences(text: str) -> list[str]:
    """Sentence-split page text; table rows (with ' | ' cell separators) stay on their own."""
    segments: list[str] = []
    buf: list[str] = []
    for line in text.splitlines():
        if " | " in line or not line.strip():
            if buf:
                segments.append(" ".join(buf))
                buf = []
            if line.strip():
                segments.append(line.replace(" | ", " "))
            continue
        if buf and (re.match(r"^[•▪\-–]\s", line) or re.search(r"[.:;!?]$", buf[-1])):
            segments.append(" ".join(buf))
            buf = []
        buf.append(line.strip())
    if buf:
        segments.append(" ".join(buf))
    out = []
    for seg in segments:
        seg = re.sub(r"[ \t]+", " ", seg)
        out.extend(x.strip() for x in _SENT_SPLIT.split(seg) if x.strip())
    return out


def extract_targets(doc: Document) -> list[Target]:
    targets: list[Target] = []
    seen: set[tuple] = set()
    for page in doc.pages:
        for s in split_sentences(page.text):
            if len(s) < 20 or len(s) > 600:
                continue
            ty = TARGET_YEAR.search(s)
            t_year = int(next(g for g in ty.groups() if g)) if ty else None
            by = BASE_YEAR.search(s)
            b_year = int(next(g for g in by.groups() if g)) if by else None
            if b_year and t_year and b_year >= t_year:
                b_year = None
            kind = None
            pct = None
            if NET_ZERO.search(s) and t_year:
                kind = TargetType.NET_ZERO
            elif NEUTRAL.search(s) and t_year:
                kind = TargetType.CARBON_NEUTRAL
            elif RENEW.search(s) and t_year and COMMIT.search(s):
                kind = TargetType.RENEWABLE
                m = RENEW.search(s)
                pct = float(next(g for g in m.groups() if g)) if m and any(m.groups()) else None
            elif (
                REDUCE.search(s)
                and t_year
                and COMMIT.search(s)
                and re.search(r"emission|emisyon|ghg|co2|carbon|karbon|sera\s+gaz", s, re.I)
            ):
                pm = PCT.search(s) or PCT_TR_WORD.search(s)
                if pm:
                    kind = TargetType.REDUCTION
                    pct = float(next(g for g in pm.groups() if g).replace(",", "."))
                    if not 0 < pct <= 100:
                        kind = None
            if kind is None:
                continue
            scopes = _scopes(s)
            key = (kind, tuple(scopes), pct, t_year)
            if key in seen:
                continue
            seen.add(key)
            targets.append(
                Target(
                    type=kind,
                    scopes=scopes,
                    target_pct=pct,
                    base_year=b_year,
                    target_year=t_year,
                    intensity=bool(INTENSITY.search(s)),
                    text=s[:400],
                    page=page.number,
                )
            )
    return targets
