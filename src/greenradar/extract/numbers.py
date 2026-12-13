"""Locale-aware number parsing and unit normalisation (Turkish + English conventions).

Turkish reports write 1.234.567,8 while English ones write 1,234,567.8. A lone separator
followed by exactly three digits ("12.345" / "12,345") is ambiguous; we resolve it with the
document language and treat it as a thousands separator, which is what reports mean in
practically every KPI table.
"""

from __future__ import annotations

import re

NUM_RE = re.compile(
    r"(?<![\w.,])"  # not glued to a word or another number
    r"[-−]?\(?"
    r"(?:\d{1,3}(?:[.,  ]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)"
    r"\)?%?"
    r"(?![\w])"
)

YEAR_RE = re.compile(r"(?<!\d)(?:FY\s?|MY\s?)?(20[0-4]\d|19[89]\d)(?!\d)")


def parse_number(raw: str, lang: str = "en") -> float | None:
    s = raw.strip().replace("−", "-").replace(" ", "").replace(" ", "").rstrip("%")
    neg = s.startswith("-") or (s.startswith("(") and s.endswith(")"))
    s = s.strip("-()")
    if not s or not re.fullmatch(r"[\d.,]+", s):
        return None
    if "." in s and "," in s:
        dec = "," if s.rfind(",") > s.rfind(".") else "."
        thou = "." if dec == "," else ","
        s = s.replace(thou, "").replace(dec, ".")
    elif "," in s or "." in s:
        sep = "," if "," in s else "."
        parts = s.split(sep)
        if len(parts) > 2:  # 1.234.567 or 1,234,567
            s = "".join(parts)
        else:
            frac = parts[1]
            if len(frac) == 4 and 2 <= len(parts[0]) <= 3:
                # "180,5381": thousands group with a glued footnote marker -> 180,538
                frac = frac[:3]
                parts = [parts[0], frac]
            if len(frac) == 3 and parts[0] != "0":
                s = "".join(parts)  # thousands separator (both locales in KPI tables)
            else:
                s = parts[0] + "." + frac  # decimal
        _ = lang
    try:
        v = float(s)
    except ValueError:
        return None
    return -v if neg else v


def is_year(v: float, raw: str) -> bool:
    return raw.strip().isdigit() and len(raw.strip()) == 4 and 1990 <= v <= 2060


# ---------------------------------------------------------------- units
# (regex, canonical unit, multiplier to canonical)
_MILLION = r"(?:million|mn|mio|milyon)"
_THOUSAND = r"(?:thousand|['’]000|000s|bin|k|1[,.]000)"
UNIT_PATTERNS: list[tuple[re.Pattern[str], str, float]] = [
    # emissions
    (
        re.compile(
            rf"\b{_MILLION}\s*(?:metric\s+)?(?:tonnes?|tons?|t)\s*(?:of\s*)?co\s?[2₂]\s*-?\s*e?",
            re.I,
        ),
        "tCO2e",
        1e6,
    ),
    # "MtCO2e" (capital M, small t) = million tonnes; "mtCO2e"/"MTCO2e"/"MT CO2e" = metric tonnes (US usage)
    (re.compile(r"\bMt\s*CO\s?[2₂]\s*-?\s*e?(?:q)?\b|\bMt\b"), "tCO2e", 1e6),
    (
        re.compile(r"\b(?:mt|MT|mT)\s*co\s?[2₂]\s*-?\s*e?(?:q)?\b|\bmetric\s+tons?\b", re.I),
        "tCO2e",
        1.0,
    ),
    (re.compile(r"\bkt\b"), "tCO2e", 1e3),
    (
        re.compile(
            rf"\b{_THOUSAND}\s*(?:metric\s+)?(?:tonnes?|tons?|t)\s*(?:of\s*)?co\s?[2₂]", re.I
        ),
        "tCO2e",
        1e3,
    ),
    (
        re.compile(r"\bkt\s*co\s?[2₂]|\bkilotonnes?\s*co\s?[2₂]|\bkton\s*co\s?[2₂]", re.I),
        "tCO2e",
        1e3,
    ),
    (
        re.compile(
            r"\b(?:metric\s+)?(?:tonnes?|tons?|ton|t)\s*(?:of\s*)?co\s?[2₂]\s*-?\s*(?:e|eq|eşd|eşdeğer)?",
            re.I,
        ),
        "tCO2e",
        1.0,
    ),
    (re.compile(r"\btco\s?[2₂]", re.I), "tCO2e", 1.0),
    # energy
    (re.compile(r"\btwh\b", re.I), "MWh", 1e6),
    (re.compile(r"\bgwh\b", re.I), "MWh", 1e3),
    (re.compile(r"\bmwh\b", re.I), "MWh", 1.0),
    (re.compile(r"\bkwh\b", re.I), "MWh", 1e-3),
    (re.compile(r"\bpj\b", re.I), "MWh", 277777.78),
    (re.compile(r"\btj\b", re.I), "MWh", 277.77778),
    (re.compile(r"\bgj\b|\bgigajoules?\b", re.I), "MWh", 0.27777778),
    (re.compile(r"\bterajoules?\b", re.I), "MWh", 277.77778),
    (re.compile(r"\bmegawatt[\s-]?hours?\b", re.I), "MWh", 1.0),
    (re.compile(r"\bgigawatt[\s-]?hours?\b", re.I), "MWh", 1e3),
    (re.compile(r"\bmj\b", re.I), "MWh", 0.00027777778),
    # water
    (re.compile(rf"\b{_MILLION}\s*(?:m3|m³|cubic\s+met(?:er|re)s?)", re.I), "m3", 1e6),
    (re.compile(rf"\b{_THOUSAND}\s*(?:m3|m³|cubic\s+met(?:er|re)s?)", re.I), "m3", 1e3),
    (re.compile(r"\b(?:megalit(?:er|re)s?|ml)\b", re.I), "m3", 1e3),
    (re.compile(r"\b(?:m3|m³|cubic\s+met(?:er|re)s?|metreküp)", re.I), "m3", 1.0),
    # waste (generic mass) - must stay after CO2 patterns
    (re.compile(r"\b(?:metric\s+)?(?:tonnes?|tons?|ton)\b", re.I), "t", 1.0),
    (re.compile(r"%"), "%", 1.0),
]


def find_unit(text: str, expected: str | None = None) -> tuple[str, float, str] | None:
    """Return (canonical_unit, multiplier, matched_text) for the first unit in text.

    If ``expected`` is given, only units with that canonical dimension are considered.
    """
    best = None
    for pat, canon, mult in UNIT_PATTERNS:
        if expected and canon != expected:
            if not (expected == "tCO2e" and canon == "t"):
                continue
            canon = "tCO2e"  # "milyon ton" in an emissions row means tonnes of CO2e
        m = pat.search(text)
        if m and (best is None or m.start() < best[3]):
            best = (canon, mult, m.group(0), m.start())
    if best is None:
        return None
    canon, mult, matched, start = best
    if canon in ("MWh", "m3", "t") or (canon == "tCO2e" and mult == 1.0):
        # scale word right before the unit: "million GJ", "bin m³", "thousand tonnes"
        before = text[max(0, start - 14) : start].lower()
        if re.search(r"(million|mn|milyon|mio)\.?\s*$", before) or re.search(
            r"(?:^|[\s(])M\s*$", text[max(0, start - 14) : start]
        ):
            mult *= 1e6
            matched = before.strip().split()[-1] + " " + matched
        elif re.search(r"(thousand|bin|['’]000|1[,.]000)\s*$", before) and not re.search(
            r"\d\s*(bin)\s*$", before
        ):
            mult *= 1e3
            matched = before.strip().split()[-1] + " " + matched
    return canon, mult, matched


def scale_word_multiplier(text: str) -> float:
    """Detect table-level scale words such as '(in thousands)' / '(bin)'."""
    t = text.lower()
    if re.search(r"\(?\s*(?:in\s+)?millions?\s*\)?|milyon", t):
        return 1e6
    if re.search(r"\(?\s*(?:in\s+)?thousands?\s*\)?|\bbin\b|['’]000", t):
        return 1e3
    return 1.0
