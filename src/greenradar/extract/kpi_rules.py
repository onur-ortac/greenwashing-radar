"""Deterministic (rule-based) KPI extractor for TR/EN sustainability reports.

Pipeline per visual line:
  1. match a metric label (bilingual regexes) and reject lines that describe intensities,
     targets or reductions rather than absolute values;
  2. tokenise the remainder into numeric cells (placeholders like "-" or "n/a" keep their
     column position);
  3. map cells to years using the nearest table header above the row;
  4. resolve the unit from the row, the header, the caption or a table scale word.

It is deliberately transparent: every KPI carries the page, the raw line and a confidence.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from ..models import CANONICAL_UNIT, KPI, Document, Metric
from .numbers import YEAR_RE, find_unit, parse_number, scale_word_multiplier

_S = r"[\s\-–:]*"

LABELS: list[tuple[Metric, re.Pattern[str]]] = [
    (
        Metric.SCOPE2_LOCATION,
        re.compile(
            rf"(scope|kapsam){_S}2\b.*?(location|lokasyon|konum)|(location|lokasyon|konum)[\s\-]*(based|bazl[ıi]|esasl[ıi]).*?(scope|kapsam){_S}2\b",
            re.I,
        ),
    ),
    (
        Metric.SCOPE2_MARKET,
        re.compile(
            rf"(scope|kapsam){_S}2\b.*?(market|piyasa|pazar)|(market|piyasa|pazar)[\s\-]*(based|bazl[ıi]|esasl[ıi]).*?(scope|kapsam){_S}2\b",
            re.I,
        ),
    ),
    (
        Metric.SCOPE1,
        re.compile(
            rf"(scope|kapsam){_S}1(?:\d(?=\s*\|))?\b(?!\s*(\+|&|and|ve|,|-|–|/)\s*2)|\bdirect\s+(ghg\s+)?emissions|doğrudan\s+(sera\s+gaz[ıi]\s+)?emisyon",
            re.I,
        ),
    ),
    (
        Metric.SCOPE2,
        re.compile(
            rf"(scope|kapsam){_S}2(?:\d(?=\s*\|))?\b(?!\s*(\+|&|and|ve|,|-|–|/)\s*3)|energy\s+indirect\s+(ghg\s+)?emissions|enerji\s+(kaynakl[ıi]\s+)?dolayl[ıi]|(?<!diğer\s)(?<!other\s)(toplam\s+)?dolayl[ıi]\s+sera\s+gaz[ıi]\s+emisyon",
            re.I,
        ),
    ),
    (
        Metric.SCOPE3,
        re.compile(
            rf"(scope|kapsam){_S}3(?:\d(?=\s*\|))?\b|other\s+indirect\s+(ghg\s+)?emissions|diğer\s+dolayl[ıi]",
            re.I,
        ),
    ),
    (
        Metric.TOTAL_GHG,
        re.compile(
            r"total\s+(ghg|greenhouse\s+gas|carbon|co2e?)\s+emissions|toplam\s+(sera\s+gaz[ıi]|karbon|ghg|sg)\s+emisyon|(scope|kapsam)\s*1\s*(\+|&|and|ve|,)\s*2\s*(\+|&|and|ve|,)\s*3|total\s+(of\s+)?all\s+scopes|total\s+emissions\s*(\(scope|$|\|)|toplam\s+emisyon\s*(\(kapsam|$|\|)",
            re.I,
        ),
    ),
    (
        Metric.RENEWABLE_SHARE,
        re.compile(
            r"(renewable|yenilenebilir).*?(share|ratio|percentage|proportion|%|oran|pay)|(share|percentage|proportion|oran[ıi]|pay[ıi])\s+(of\s+)?(renewable|yenilenebilir)",
            re.I,
        ),
    ),
    (
        Metric.ENERGY,
        re.compile(
            r"total\s+energy\s+(consumption|use|consumed)|energy\s+consumption\s+(total|within\s+the\s+organi[sz]ation)|toplam\s+(net\s+)?enerji\s+(tüketimi|kullan[ıi]m[ıi])|total\s+net\s+energy\s+(consumption|use)|^energy\s+consumption\b|^enerji\s+tüketimi\b",
            re.I,
        ),
    ),
    (
        Metric.WATER_WITHDRAWAL,
        re.compile(
            r"(total\s+)?water\s+withdra(wal|wn)|su\s+çekimi|çekilen\s+(toplam\s+)?su|"
            r"^\s*(total\s+)?water\s+use\b|^\s*(toplam\s+)?su\s+kullanım\s+miktar",
            re.I,
        ),
    ),
    (
        Metric.WATER_CONSUMPTION,
        re.compile(
            r"(total\s+)?water\s+consum(ption|ed)|(toplam\s+)?su\s+tüketimi|tüketilen\s+(toplam\s+)?su\b",
            re.I,
        ),
    ),
    (
        Metric.WASTE,
        re.compile(
            r"total\s+(amount\s+of\s+)?waste(\s+generated)?|waste\s+generated|toplam\s+atık|atık\s+miktar[ıi]|oluşan\s+atık",
            re.I,
        ),
    ),
]

# "Scope 1+2" subtotals: used as total_ghg only when the report has no explicit total.
SCOPE12 = re.compile(
    rf"(scope|kapsam)s?{_S}1\s*(\+|&|and|ve|,|-|–|/)\s*(scope\s*|kapsam\s*)?2\b(?!\s*(\+|&|and|ve|,|-|–|/)\s*(scope\s*|kapsam\s*)?3)|sum\s+(of\s+)?scopes?\s+1\s+and\s+2",
    re.I,
)
LABELS = [*LABELS, (Metric.TOTAL_GHG, SCOPE12)]
LABELS_BY_METRIC = {}
for _m, _p in LABELS:
    LABELS_BY_METRIC.setdefault(_m, _p)

# Lines that mention a metric but are not an absolute value of it.
REJECT = re.compile(
    r"intensity|yoğunlu|spesifik|\bspecific\b|per\s+(unit|employee|tonne|ton|revenue|m|million|\$|€)|/\s*(revenue|ciro|ton|tonne|unit)|"
    r"reduction|azalt|target|hedef|goal|amaç|avoided|önlenen|biogenic|biyojenik|"
    r"\bchange\b|değişim|compared|kıyasla|vs\.?\s|increase|decrease|artış|düşüş|"
    r"\bcategory\b(?!.*total)|kategori\s*\d|\bcat\.?\s*\d|"
    r"\brecycl|geri\s+dönüş|hazardous(?!.*total)|tehlikeli|offset|dengeleme|başına|\bper\s+capita|"
    r"(co2e?|m3|m³|gj|mwh|kwh|tonnes?|ton|t)\s*/\s*(?!yıl|year|yr\b|annum|a\b)[a-zçğıöşü$€£]|tasarruf|savings?|saved|hariç|excluding|\bexcl\b",
    re.I,
)
PER_UNIT = re.compile(
    r"/\s*[a-zçğıöşü€$£]|başına|\bper\s+(unit|car|vehicle|employee|revenue|ton|tonne)", re.I
)
PLACEHOLDER = re.compile(r"^(?:-|–|—|n/?a|na|n\.a\.|nd|n/?r|yok|\*)$", re.I)
TOKEN_RE = re.compile(
    r"%\s?\(?\d{1,3}(?:[.,]\d+)?\)?(?![\d])|\(%\s?\d{1,3}(?:[.,]\d+)?\)"
    r"|[-−]?\(?(?<![\d.,A-Za-z])(?:\d{1,3}(?:[.,]\d{3})+(?:[.,]\d+)?|\d{1,3}(?:[  ]\d{3})+(?![.,]?\d)(?:[.,]\d+)?|\d+(?:[.,]\d+)?)\)?%?"
    r"|(?<!\w)(?:-|–|—|n/?a|N/?A|n\.a\.)(?!\w)"
)
UNIT_STRIP = re.compile(
    r"co\s?[2₂]\s*-?\s*e?q?|m[3³]|ch4|n2o|sf6|hfcs?|pfcs?|nf3|(scope|kapsam)\s*\d(\s*(\+|&|and|ve|,)\s*\d)*|"
    r"gri\s*\d+(-\d+)?|tsrs\s*\d+|s\d|\b[a-z]\d\b|\[\d+\]|\(\d\)|\b\d\)|\(\w\)",
    re.I,
)


@dataclass
class Candidate:
    metric: Metric
    year: int | None
    value: float
    unit: str
    page: int
    line: str
    raw_value: str
    raw_unit: str
    confidence: float


_YEAR_CELL = re.compile(r"^\s*(?:FY\s?|MY\s?)?'?(20[0-4]\d|19[89]\d)(?:/\d{2})?\s*\*?\s*$", re.I)


_YEAR_FN = re.compile(r"^\s*(20[0-4]\d)\d{1,2}\s*$")
_FY2_CELL = re.compile(r"^\s*FY\s?'?(\d{2})\s*\*?\s*$", re.I)


def _header_years(ln: str) -> list[int] | None:
    """Years of a table header line, or None if the line is not a year header."""
    if " | " in ln:
        # cell-based: only cells that are exactly a year count ("2023", "FY 2022", "2022/23")
        segs = ln.split(" | ")
        years = []
        for g in segs:
            # a segment may hold several closely printed year cells: "FY20 FY21 FY22"
            parts = (
                g.split()
                if all(_YEAR_CELL.match(x) or _FY2_CELL.match(x) for x in g.split())
                else [g]
            )
            toks = g.split()
            if (
                len(parts) == 1
                and 2 <= len(toks) <= 4
                and _YEAR_CELL.match(toks[0])
                and not re.search(r"\d", " ".join(toks[1:]))
            ):
                parts = [toks[0]]  # "2023 Dış Güvence" / "2023 Assured": year + a note column
            if (
                len(parts) == 1
                and _YEAR_FN.match(parts[0])
                and any(_YEAR_CELL.match(x.split()[0]) for x in segs if x.split() and x is not g)
            ):
                parts = [_YEAR_FN.match(parts[0]).group(1)]  # "202111": year + footnote 11
            for part in parts:
                if m := _YEAR_CELL.match(part):
                    years.append(int(m.group(1)))
                elif m := _FY2_CELL.match(part):
                    years.append(2000 + int(m.group(1)))
        if len(years) >= 2 and len(set(years)) == len(years):
            return years
        u = len(set(years))
        if u >= 2 and len(years) >= 3:
            # the same year columns repeated by side-by-side tables, or a consolidated
            # block followed by per-segment columns ("2024 | 2025 | ... | 2025 | 2025")
            return years
    years = [int(y) for y in YEAR_RE.findall(ln)]
    if len(years) >= 2:
        nums = TOKEN_RE.findall(UNIT_STRIP.sub(" ", ln))
        if len(years) >= 0.6 * max(len(nums), 1) and len(set(years)) == len(years):
            return years
    return None


def _year_header(lines: list[str], idx: int, lookback: int = 60) -> list[int] | None:
    hit = _year_header_idx(lines, idx, lookback)
    return hit[0] if hit else None


def _year_header_idx(
    lines: list[str], idx: int, lookback: int = 60
) -> tuple[list[int], int] | None:
    for j in range(idx - 1, max(-1, idx - lookback - 1), -1):
        years = _header_years(lines[j])
        if years:
            return years, j
    return None


def _segments(
    boxes: list[tuple[float, float, str]], gap: float = 18
) -> list[tuple[float, float, str]]:
    segs: list[list] = []
    for x0, x1, t in boxes:
        if segs and x0 - segs[-1][1] <= gap:
            segs[-1][1] = x1
            segs[-1][2] += " " + t
        else:
            segs.append([x0, x1, t])
    return [tuple(s) for s in segs]


def _align_by_x(
    header_boxes, row_boxes, lang: str, start_seg: int = 0
) -> list[tuple[int, str, float | None]] | None:
    """Map row numbers to year columns by horizontal position.

    Each header cell that is exactly a year defines a column centre; each number in the row
    goes to the nearest centre (within ~half a column). This survives restated columns,
    "% change" columns, target columns, empty cells and two tables printed side by side,
    which positional (left/right) alignment cannot.
    """
    centers = []
    for x0, x1, t in _segments(header_boxes):
        words = [w for w in header_boxes if w[0] >= x0 and w[1] <= x1]
        if len(words) > 1 and all(_YEAR_CELL.match(w[2]) or _FY2_CELL.match(w[2]) for w in words):
            cells = [(w[0], w[1], w[2]) for w in words]  # several year cells in one segment
        elif len(words) == 1 and _YEAR_FN.match(t):
            cells = [(x0, x1, _YEAR_FN.match(t).group(1))]
        elif (
            len(words) >= 2
            and _YEAR_CELL.match(words[0][2])
            and not re.search(r"\d", " ".join(w[2] for w in words[1:]))
        ):
            cells = [(words[0][0], words[0][1], words[0][2])]
        else:
            cells = [(x0, x1, t)]
        for cx0, cx1, ct in cells:
            m = _YEAR_CELL.match(ct) or _FY2_CELL.match(ct)
            if m:
                y = int(m.group(1))
                centers.append((y + 2000 if y < 100 else y, (cx0 + cx1) / 2))
    segs = _segments(row_boxes)
    if len(segs) < start_seg + 2:
        return None
    label_end = segs[start_seg][1]
    centers = [(y, c) for y, c in centers if c > label_end] if start_seg else centers
    if len({y for y, _ in centers}) != len(centers):
        # side-by-side tables repeat the year columns: use the block nearest right of the label
        seen, block = set(), []
        for y, c in sorted(centers, key=lambda t: t[1]):
            if c <= label_end:
                continue
            if y in seen:
                break
            seen.add(y)
            block.append((y, c))
        centers = block
    if len(centers) < 2 or len({y for y, _ in centers}) != len(centers):
        return None
    xs = sorted(c for _, c in centers)
    spacing = min(b - a for a, b in zip(xs, xs[1:], strict=False))
    tol = max(0.55 * spacing, 10)
    nums = []
    for x0, x1, t in row_boxes:
        if x0 <= label_end:
            continue
        t = t.strip().rstrip("*")
        if "%" in t:
            continue
        if PLACEHOLDER.match(t):
            nums.append(((x0 + x1) / 2, t, None))
            continue
        if re.fullmatch(r"\(?\d[\d.,]*\)?", t):
            nums.append(((x0 + x1) / 2, t, parse_number(t, lang)))
    if not nums:
        return None
    out, used = [], set()
    for year, cx in centers:
        best = min(((abs(n[0] - cx), i) for i, n in enumerate(nums) if i not in used), default=None)
        if best and best[0] <= tol:
            used.add(best[1])
            _, tok, v = nums[best[1]]
            out.append((year, tok, v))
    return out if any(v is not None for _, _, v in out) else None


def _same_line_years(rest: str) -> list[int] | None:
    years = [int(y) for y in YEAR_RE.findall(rest)]
    return years if len(years) >= 2 else None


def _cells(rest: str, lang: str) -> list[tuple[str, float | None]]:
    cleaned = UNIT_STRIP.sub(" ", rest)
    cells: list[tuple[str, float | None]] = []
    for tok in TOKEN_RE.findall(cleaned):
        t = tok.strip()
        if PLACEHOLDER.match(t):
            cells.append((t, None))
            continue
        if "%" in t:
            cells.append((t, None))  # percentage column (e.g. YoY change)
            continue
        v = parse_number(t, lang)
        cells.append((t, v))
    return cells


def _header_line(lines: list[str], idx: int, lookback: int = 60) -> str | None:
    for j in range(idx - 1, max(-1, idx - lookback - 1), -1):
        if _year_header([lines[j]], 1, 1):
            return lines[j]
    return None


def _context_unit(
    lines: list[str], idx: int, metric: Metric, page_text: str
) -> tuple[str, float, str, float] | None:
    canon = CANONICAL_UNIT[metric]
    for j in range(idx - 1, max(-1, idx - 12), -1):
        u = find_unit(lines[j], canon)
        if u:
            return (*u, 0.1)
    hdr = _header_line(lines, idx)
    if hdr:
        u = find_unit(hdr, canon)
        if u:
            return (*u, 0.1)
    if canon == "tCO2e":
        u = find_unit(page_text, canon)
        if u:
            return (*u, 0.0)
    return None


_HAS_NUM = re.compile(r"\d[\d.,]*\d|\b\d\b")


def _match_label(text: str) -> tuple[Metric, re.Match] | None:
    for met, pat in LABELS:
        m = pat.search(text)
        if m:
            if met in (Metric.SCOPE1, Metric.SCOPE2, Metric.SCOPE2_MARKET, Metric.SCOPE2_LOCATION):
                m12 = SCOPE12.search(text)
                if m12 and m12.start() <= m.start():
                    return Metric.TOTAL_GHG, m12
            return met, m
    return None


def _is_text_only(line: str) -> bool:
    """A label fragment: no data cells (digits only inside words like CO2 / m3 / Scope 1)."""
    stripped = UNIT_STRIP.sub(" ", line)
    return " | " not in line and len(line) < 80 and not re.search(r"\d{2,}", stripped)


def _with_wrapped_label(lines: list[str], idx: int) -> str:
    """Re-attach label fragments that wrapped onto the previous/next visual line.

    Real report tables often wrap long row labels: "Scope 2 emissions - | 1,234 | ..." followed
    by "market-based (tCO2e)". We prepend/append neighbouring text-only fragments to the label
    part of the row (everything before the first cell separator).
    """
    line = lines[idx]
    if " | " not in line:
        return line
    label, _, cells = line.partition(" | ")
    if (
        idx > 0
        and _is_text_only(lines[idx - 1])
        and not _match_label(lines[idx - 1])
        and len(lines[idx - 1]) < 60
    ):
        prev = lines[idx - 1]
        # only a real continuation if the previous fragment is not itself a heading of a table
        if not _year_header([prev], 1, 1):
            label = f"{prev} {label}" if not _match_label(label) else label
    elif (
        idx > 0
        and _is_text_only(lines[idx - 1])
        and _match_label(lines[idx - 1])
        and not _match_label(label)
        and len(label) <= 25
        and find_unit(label) is not None
    ):
        # label on its own line, unit + data on the next: "Kapsam 1 Emisyon Miktarı" / "(tCO2e) | 7.190.470"
        label = f"{lines[idx - 1]} {label}"
    if idx + 1 < len(lines) and _is_text_only(lines[idx + 1]) and not _match_label(lines[idx + 1]):
        label = f"{label} {lines[idx + 1]}"
    return f"{label} | {cells}"


_BARE_TOTAL = re.compile(
    r"^\s*(?:toplam|total|grand\s+total|genel\s+toplam)\s*(?:\(t?co2e?\)|\(ton\s*co2e?\))?\s*$",
    re.I,
)
_SCOPE_ROW = re.compile(r"(?:^|\| )(?:kapsam|scope)\s*-?\s*[23]\b[^|]{0,40} \| ", re.I)
_CODE_CELL = re.compile(
    r"^\s*(?:[A-Z]{2}-[A-Z]{2,3}-\d{3}[a-z]\.\d|GRI\s*\d{3}(?:-\d+)?|\d{3}-\d{1,2}|TSRS\s*\d)[\s,;]*$"
)


def _label_starts_cell(segs: list[str], k: int, start: int) -> bool:
    """True when the label begins its own cell of a second table to the right of a numeric one."""
    if k >= len(segs):
        return False
    pos = sum(len(g) + 3 for g in segs[:k])
    return start - pos <= 2 and len(segs) - k >= 2


def extract_from_line(
    lines: list[str],
    idx: int,
    page_no: int,
    lang: str,
    page_text: str,
    boxes: list | None = None,
    from_seg: int = 0,
) -> list[Candidate]:
    if from_seg:
        # a second table to the right: start the row at its label cell
        segs = lines[idx].split(" | ")
        lines = [*lines[:idx], " | ".join(segs[from_seg:]), *lines[idx + 1 :]]
    line = _with_wrapped_label(lines, idx) if not from_seg else lines[idx]
    if (
        line != lines[idx]
        and REJECT.search(line)
        and not REJECT.search(lines[idx])
        and _match_label(lines[idx].split(" | ")[0])
    ):
        line = lines[idx]  # the attached fragment is the next section's title, not our label
    seg_offset = from_seg
    if len(line) > 400:
        return []
    hit = _match_label(line)
    if hit is None:
        return []
    metric, m = hit
    if " | " in line and m.start() > line.index(" | "):
        # Label is not in the first segment. On two-column pages a prose column can sit left
        # of a table; drop leading text-only segments, otherwise reject.
        segs = line.split(" | ")
        pos, k = 0, 0
        while k < len(segs) and pos + len(segs[k]) < m.start():
            pos += len(segs[k]) + 3
            k += 1
        if any(
            _HAS_NUM.search(UNIT_STRIP.sub(" ", g)) and not _CODE_CELL.match(g) for g in segs[:k]
        ) and not _label_starts_cell(segs, k, m.start()):
            return []
        line = " | ".join(segs[k:])
        seg_offset = k
        hit = _match_label(line)
        if hit is None:
            return []
        metric, m = hit
    if " | " in line:
        # table row: only the label decides rejection; per-unit cells ("152 kg CO2e / car")
        # are dropped so that an absolute and an intensity column can share a row
        label_part, *segs = line.split(" | ")
        if metric != Metric.RENEWABLE_SHARE and REJECT.search(label_part):
            return []
        segs = [g for g in segs if not PER_UNIT.search(g)]
        line = " | ".join([label_part, *segs]) if segs else label_part
        m = LABELS_BY_METRIC[metric].search(line) or m
    elif metric != Metric.RENEWABLE_SHARE and REJECT.search(line):
        return []
    if metric == Metric.RENEWABLE_SHARE and re.search(r"target|hedef|goal", line, re.I):
        return []
    rest = line[m.end() :]
    if " | " in rest:
        # two tables side by side: stop at the first text cell that follows numeric cells
        segs = rest.split(" | ")
        kept, seen_num = [], False
        for seg in segs:
            core = UNIT_STRIP.sub(" ", seg).strip()
            is_text = bool(re.search(r"[A-Za-zÇĞİŞÖÜçğışöü]{3,}", core)) and not PLACEHOLDER.match(
                core
            )
            if seen_num and is_text:
                break
            seen_num = seen_num or bool(re.search(r"\d", core))
            kept.append(seg)
        rest = " | ".join(kept)
    if " | " in rest:
        # table row: data cells start at the first column separator after the label; text in
        # between (e.g. "(m3) - Mains water") belongs to the label, and its dashes are not cells
        # The label column never holds data: footnote markers ("Mt)22"), dashes and units
        # there must not become cells. Keep only words (for unit lookup) from the label tail.
        label_tail, _, cells_part = rest.partition(" | ")
        label_words = re.sub(r"[\d\-–]+", " ", label_tail)
        rest = label_words + " | " + cells_part
    canon = CANONICAL_UNIT[metric]
    conf = 0.45
    if m.re is SCOPE12:
        conf -= 0.2  # subtotal: loses against an explicit "total" row for the same year

    unit = find_unit(line, canon) if canon != "%" else ("%", 1.0, "%")
    if canon == "%" and "%" not in line:
        return []
    if unit:
        conf += 0.25
    else:
        unit_ctx = _context_unit(lines, idx, metric, page_text) if " | " in line else None
        if unit_ctx:
            unit = unit_ctx[:3]
            conf += unit_ctx[3]
        elif canon == "tCO2e" and " | " in line:
            unit = ("tCO2e", scale_word_multiplier(" ".join(lines[max(0, idx - 8) : idx + 1])), "")
            conf -= 0.1
        else:
            return []
    canon_unit, mult, raw_unit = unit
    if mult < 1e5 and len(re.findall(r"\d\s*(?:milyon|million|mn)\b", rest, re.I)) >= 2:
        mult *= 1e6  # "18,3 milyon | 21,3 milyon": the scale word sits in every cell

    # avoid numbers that are part of the unit text, e.g. "tCO2e"
    rest_wo_unit = rest.replace(raw_unit, " ") if raw_unit and canon != "%" else rest
    years_inline = _same_line_years(rest_wo_unit)
    if (
        years_inline
        and len(TOKEN_RE.findall(UNIT_STRIP.sub(" ", rest_wo_unit))) <= len(years_inline) + 1
    ):
        return []  # this is a header row, not a data row
    cells = _cells(rest_wo_unit, lang)
    if canon == "%":
        cells = [
            (t, parse_number(t.lstrip("%"), lang)) if "%" in t else (t, None) for t, _ in cells
        ]
        cells = [c for c in cells if c[1] is not None or PLACEHOLDER.match(c[0])]
    else:
        cells = [c for c in cells if "%" not in c[0]]
    # drop stray years inside prose rows; remember one as the value's year
    prose_year = None
    filtered = []
    for t, v in cells:
        if v is not None and t.isdigit() and len(t) == 4 and 1990 <= v <= 2060:
            prose_year = int(v)
            continue
        filtered.append((t, v))
    cells = filtered
    if not any(v is not None for _, v in cells):
        return []

    is_table = " | " in line
    line_years = [int(y) for y in YEAR_RE.findall(line)]
    if not is_table and len(line_years) == 1:
        prose_year = line_years[0]
    elif is_table and prose_year is None:
        first = line.split(" | ")[0]
        fy = [int(y) for y in YEAR_RE.findall(first)]
        if len(first) > 50 and len(fy) == 1:
            prose_year = fy[0]  # a sentence cell: "Çimsa'nın 2024 yılı toplam brüt kapsam 1 ..."
    header = (
        _year_header(lines, idx)
        if (is_table or sum(v is not None for _, v in cells) >= 2) and prose_year is None
        else None
    )
    out: list[Candidate] = []
    if is_table:
        conf += 0.1
    aligned = None
    if header and boxes and " | " in lines[idx]:
        hj = _year_header_idx(lines, idx)
        if hj and hj[1] < len(boxes) and idx < len(boxes):
            aligned = _align_by_x(boxes[hj[1]], boxes[idx], lang, seg_offset)
    if aligned:
        conf += 0.2
        for year, tok, v in aligned:
            if v is None or v < 0:
                continue
            out.append(
                Candidate(
                    metric,
                    year,
                    v * mult,
                    canon_unit,
                    page_no,
                    line,
                    tok,
                    raw_unit,
                    min(conf, 0.98),
                )
            )
    elif header:
        conf += 0.15
        # Align cells to years from the right: extra leading columns are usually restated or
        # base-year figures ("2022 | 2022 (restated) | 2023 | 2024"); trailing "% change"
        # columns were already removed above.
        # Target columns ("... | 2023 | 2030 | 2050") sit right of the data: cut the header at
        # the first jump of 3+ years into the future and align those columns from the left.
        cut = next(
            (
                i
                for i in range(1, len(header))
                if header[i] - header[i - 1] >= 3 and header[i] >= 2025
            ),
            None,
        )
        if len(set(header)) != len(header):
            u = len(set(header))
            if len(header) % u or header != header[:u] * (len(header) // u):
                return []  # irregular repeated years: only x-alignment can map these
            header = header[-u:]
            cut = None
        if cut is not None:
            hdr, cl = header[:cut], cells[:cut]
        else:
            n = min(len(header), len(cells))
            hdr, cl = header[-n:], cells[-n:]
        for year, (tok, v) in zip(hdr, cl, strict=False):
            if v is None or v < 0:
                continue
            out.append(
                Candidate(
                    metric,
                    year,
                    v * mult,
                    canon_unit,
                    page_no,
                    line,
                    tok,
                    raw_unit,
                    min(conf, 0.98),
                )
            )
    else:
        values = [c for c in cells if c[1] is not None]
        if len(values) != 1 and not prose_year:
            return []  # several unlabeled columns: we cannot tell which year is which
        tok, v = values[0]
        if v < 0:
            return []
        out.append(
            Candidate(
                metric,
                prose_year,
                v * mult,
                canon_unit,
                page_no,
                line,
                tok,
                raw_unit,
                min(conf - 0.1, 0.9),
            )
        )
    # implausible values (e.g. footnote markers) are dropped
    out = [
        c
        for c in out
        if not (c.unit != "%" and c.value < 1) and not (c.unit == "%" and c.value > 100)
    ]
    return out


_VALUE_UNIT = re.compile(
    r"(?P<num>\d[\d.,  ]*\d|\d)\s*(?P<unit>(?:million|mn|milyon|thousand|bin)?\s*(?:metric\s+)?"
    r"(?:k?t(?:onnes?|ons?|on)?\s*(?:of\s+)?co\s?[2₂]\s*-?\s*(?:e|eq|eşd\w*|eşdeğer\w*)?|mtco2e?|"
    r"[mgtk]wh|[gtp]j|m3|m³|megalit(?:er|re)s?))",
    re.I,
)


_LIST_SEP = re.compile(r"^[\s,;/&]*(?:ve|and|ile|,)?[\s,]*$", re.I)


def extract_prose(doc: Document) -> list[Candidate]:
    """Values stated in sentences, e.g. 'scope 2 market-based (14.10 tCO2e), and scope 3 (590.47 tCO2e)'.

    For every metric label in a sentence we take the first "<number> <unit>" that follows it
    before the next label, so one sentence can yield several KPIs.
    """
    from .targets import split_sentences

    out: list[Candidate] = []
    for page in doc.pages:
        for sent in split_sentences(page.text):
            if len(sent) > 700 or not _VALUE_UNIT.search(sent):
                continue
            labels = []
            for met, pat in LABELS:
                for m in pat.finditer(sent):
                    labels.append((m.start(), m.end(), met))
            if not labels:
                continue
            labels.sort()
            # drop overlapping label matches (keep the first, most specific in LABELS order)
            dedup = []
            for lab in labels:
                if dedup and lab[0] < dedup[-1][1]:
                    continue
                dedup.append(lab)
            years = sorted({int(y) for y in YEAR_RE.findall(sent)})
            year = years[0] if len(years) == 1 else None
            # "Kapsam-1, Kapsam-2 ve Kapsam-3 ... 1.926.462 tCO2e 135.094 tCO2e 1.162.228 tCO2e"
            # -> a list of labels followed by the same number of values: pair them in order
            skip: set[int] = set()
            i = 0
            while i < len(dedup):
                j = i
                while j + 1 < len(dedup) and _LIST_SEP.match(sent[dedup[j][1] : dedup[j + 1][0]]):
                    j += 1
                if j > i:
                    group = dedup[i : j + 1]
                    tail = sent[group[-1][1] : group[-1][1] + 160]
                    vals = list(_VALUE_UNIT.finditer(tail))
                    n = len(group)
                    if len(vals) >= n and not REJECT.search(
                        sent[group[0][0] : group[-1][1] + vals[n - 1].end()]
                    ):
                        for (_st, _en, met), vm in zip(group, vals[:n], strict=True):
                            canon = CANONICAL_UNIT[met]
                            u = find_unit(vm.group("unit"), canon)
                            v = parse_number(vm.group("num"), doc.language)
                            if u is None or v is None or v < 0:
                                continue
                            out.append(
                                Candidate(
                                    met,
                                    year,
                                    v * u[1],
                                    u[0],
                                    page.number,
                                    sent[:300],
                                    vm.group("num"),
                                    vm.group("unit"),
                                    0.6,
                                )
                            )
                    skip.update(range(i, j + 1))
                i = j + 1
            for i, (st, en, met) in enumerate(dedup):
                if i in skip:
                    continue
                stop = dedup[i + 1][0] if i + 1 < len(dedup) else min(len(sent), en + 90)
                window = sent[en:stop]
                vm = _VALUE_UNIT.search(window)
                if vm and vm.start() <= 60:
                    span = sent[max(0, st - 25) : en + vm.end()]
                else:
                    # Turkish word order puts the value first: "206.595 m3 toplam su tüketimi"
                    before = sent[max(0, st - 45) : st]
                    vms = list(_VALUE_UNIT.finditer(before))
                    if not vms or len(before) - vms[-1].end() > 25:
                        continue
                    vm = vms[-1]
                    span = before[vm.start() :] + sent[st:en]
                if REJECT.search(span) or met == Metric.RENEWABLE_SHARE:
                    continue
                ctx_before = sent[max(0, sent.find(vm.group(0)) - 6) : sent.find(vm.group(0))]
                if re.search(r"\bin\s*$|\(\s*$", ctx_before, re.I) and vm.group("num").replace(
                    ",", ""
                ).replace(".", "") in ("1000", "1000000"):
                    continue  # "(in 1,000 metric tons CO2e)" is a scale, not a value
                canon = CANONICAL_UNIT[met]
                u = find_unit(vm.group("unit"), canon)
                v = parse_number(vm.group("num"), doc.language)
                if u is None or v is None or v < 0:
                    continue
                out.append(
                    Candidate(
                        met,
                        year,
                        v * u[1],
                        u[0],
                        page.number,
                        sent[:300],
                        vm.group("num"),
                        vm.group("unit"),
                        0.6,
                    )
                )
    return out


_YEAR_VALUE = re.compile(
    r"(?P<year>(?:19|20)\d{2})(?:\s+(?:yılında|yılı\s+sonu(?:nda)?(?:\s+itibarıyla)?|yılı)|\s*:)?,?\s+"
    r"(?:(?:it\s+)?(?:was|were|stood\s+at|amounted\s+to|totall?ed)\s+)?"
    r"(?P<vu>" + _VALUE_UNIT.pattern + r")"
    r"|\bin\s+(?P<year2>(?:19|20)\d{2}),?\s+(?:(?:it\s+)?(?:was|were)\s+)?(?P<vu2>"
    + _VALUE_UNIT.pattern.replace("?P<num>", "?P<num2>").replace("?P<unit>", "?P<unit2>")
    + r")",
    re.I,
)
_TARGET_CTX = re.compile(r"hedef|target|aim|goal|plan|commit|by\s+20\d\d|kadar", re.I)


def extract_year_value_prose(doc: Document) -> list[Candidate]:
    """Year-tagged values in prose with exactly one metric label in the sentence.

    '2022 yılında 15.050 ton CO2e ve 2023 yılında 14.905 ton CO2e olan toplam Kapsam 1 ve 2
    emisyonları' -> total_ghg 2022 = 15,050 and 2023 = 14,905.
    """
    from .targets import split_sentences

    out: list[Candidate] = []
    for page in doc.pages:
        for sent in split_sentences(page.text):
            if len(sent) > 600:
                continue
            mets = set()
            for met, pat in LABELS:
                if met != Metric.RENEWABLE_SHARE and pat.search(sent):
                    mets.add(met)
            if len(mets) != 1:
                continue
            met = mets.pop()
            canon = CANONICAL_UNIT[met]
            if re.search(
                r"intensity|yoğunlu|per\s+(unit|employee|ton)|başına|avoided|önlenen|offset",
                sent,
                re.I,
            ):
                continue
            for m in _YEAR_VALUE.finditer(sent):
                year = int(m.group("year") or m.group("year2"))
                num = m.group("num") or m.group("num2")
                unit = m.group("unit") or m.group("unit2")
                before = sent[max(0, m.start() - 40) : m.start()]
                if _TARGET_CTX.search(before) and not re.search(
                    r"olan|was|were", sent[m.end() : m.end() + 30]
                ):
                    continue
                u = find_unit(unit, canon)
                v = parse_number(num, doc.language)
                if u is None or v is None or v <= 0 or (1900 <= v <= 2100 and u[1] == 1.0):
                    continue
                out.append(
                    Candidate(met, year, v * u[1], u[0], page.number, sent[:300], num, unit, 0.55)
                )
    return out


_RENEW_PROSE = re.compile(
    r"(?:(?P<a>\d{1,3}(?:[.,]\d+)?)\s?%|%\s?(?P<b>\d{1,3}(?:[.,]\d+)?))\s+(?:of\s+(?:our|the|its)\s+)?(?:total\s+)?"
    r"(?:electricity|power|energy|elektri\w*|enerji\w*)[^.%]{0,80}?(?:renewable|yenilenebilir)"
    r"|(?:renewable|yenilenebilir)\s+(?:electricity|energy|elektrik|enerji)\w*[^.%]{0,40}?(?:(?P<c>\d{1,3}(?:[.,]\d+)?)\s?%|%\s?(?P<d>\d{1,3}(?:[.,]\d+)?))",
    re.I,
)


def extract_renewable_prose(doc: Document) -> list[Candidate]:
    from .targets import split_sentences

    out = []
    for page in doc.pages:
        for sent in split_sentences(page.text):
            if len(sent) > 400 or re.search(
                r"target|hedef|goal|aim|by\s+20[3-6]\d|20[3-6]\d\s+yılına|commit|plan", sent, re.I
            ):
                continue
            m = _RENEW_PROSE.search(sent)
            if not m:
                continue
            raw = next(g for g in (m.group("a"), m.group("b"), m.group("c"), m.group("d")) if g)
            v = parse_number(raw, doc.language)
            years = sorted({int(y) for y in YEAR_RE.findall(sent)})
            if v is None or not 0 < v <= 100 or len(years) > 1:
                continue
            out.append(
                Candidate(
                    Metric.RENEWABLE_SHARE,
                    years[0] if years else None,
                    v,
                    "%",
                    page.number,
                    sent[:300],
                    raw,
                    "%",
                    0.55,
                )
            )
    return out


_YEAR_ROW_CELL = re.compile(r"^(?:FY\s?)?((?:19|20)\d{2})\*{0,3}$", re.I)
_NUM_WORD = re.compile(r"^-?%?\(?\d[\d.,]*\)?%?\**$")


def _year_row(words) -> int | None:
    """Year of a transposed-table row ('2023 | 18.073 | 0 | 11.445'), else None."""
    if len(words) < 3:
        return None
    m = _YEAR_ROW_CELL.match(words[0][2].strip())
    if not m:
        return None
    if (
        sum(
            bool(_NUM_WORD.match(w[2].strip()) or PLACEHOLDER.match(w[2].strip()))
            for w in words[1:]
        )
        < 2
    ):
        return None
    if any(re.search(r"[A-Za-zÇĞİŞÖÜçğışöü]{3,}", w[2]) for w in words[1:]):
        return None
    return int(m.group(1))


def extract_transposed(page, lang: str) -> list[Candidate]:
    """Tables with years as rows and metrics as columns.

    KAPSAM 1 | KAPSAM 2 | KAPSAM 3 | TOPLAM (KAPSAM 1 & 2)
    2023     | 18.073   | 0        | 11.445 | 18.073
    Column labels are rebuilt from the header words above each column (by x position).
    """
    boxes = page.boxes or []
    lines = page.lines or []
    out: list[Candidate] = []
    i = 0
    while i < min(len(lines), len(boxes)):
        if _year_row(boxes[i]) is None:
            i += 1
            continue
        start = i
        rows = []
        while i < min(len(lines), len(boxes)) and (y := _year_row(boxes[i])) is not None:
            rows.append((y, boxes[i]))
            i += 1
        if len(rows) < 2 or len({y for y, _ in rows}) != len(rows):
            continue
        # column centres from the data rows
        first = rows[0][1]
        year_x1 = first[0][1]
        cols = sorted((w[0] + w[1]) / 2 for w in first[1:])
        if len(cols) < 2:
            continue
        spacing = min(b - a for a, b in zip(cols, cols[1:], strict=False))
        tol = max(0.5 * spacing, 8)
        # header words: up to 5 lines above the block, stop at another data row
        hdr_lines = []
        for j in range(start - 1, max(-1, start - 6), -1):
            if j >= len(boxes) or _year_row(boxes[j]) is not None:
                break
            hdr_lines.insert(0, boxes[j])
        parts: list[list[str]] = [[] for _ in cols]
        for hb in hdr_lines:
            for x0, x1, t in _segments(hb, gap=10):
                if x1 <= year_x1:
                    continue
                cx = (x0 + x1) / 2
                k = min(range(len(cols)), key=lambda q: abs(cols[q] - cx))
                if abs(cols[k] - cx) <= 1.5 * tol:
                    parts[k].append(t)
        labels = [" ".join(p) for p in parts]
        for c, text in zip(cols, labels, strict=True):
            if not text:
                continue
            hit = _match_label(text)
            if hit is None:
                continue
            metric = hit[0]
            if REJECT.search(text) or "%" in text:
                continue
            canon = CANONICAL_UNIT[metric]
            if canon == "%":
                continue
            unit = find_unit(text, canon)
            if unit is None:
                if canon != "tCO2e":
                    continue
                unit = ("tCO2e", 1.0, "")
            conf = 0.75 if hit[1].re is not SCOPE12 else 0.55
            for year, ws in rows:
                for w in ws[1:]:
                    t = w[2].strip().rstrip("*")
                    if abs((w[0] + w[1]) / 2 - c) > tol or not _NUM_WORD.match(t) or "%" in t:
                        continue
                    v = parse_number(t, lang)
                    if v is None or v < 0:
                        continue
                    out.append(
                        Candidate(
                            metric,
                            year,
                            v * unit[1],
                            unit[0],
                            page.number,
                            f"{text} | {year} | {t}",
                            t,
                            unit[2],
                            conf,
                        )
                    )
    return out


def extract_candidates(doc: Document) -> list[Candidate]:
    cands: list[Candidate] = []
    for page in doc.pages:
        lines = page.lines or page.text.splitlines()
        for i in range(len(lines)):
            cands.extend(
                extract_from_line(lines, i, page.number, doc.language, page.text, page.boxes)
            )
            segs = lines[i].split(" | ")
            for k, seg in enumerate(segs[:-1]):
                if not _BARE_TOTAL.match(seg) or len(segs) - k < 2:
                    continue
                if k and not _HAS_NUM.search(UNIT_STRIP.sub(" ", segs[k - 1])):
                    continue
                if not any(_SCOPE_ROW.search(lines[j]) for j in range(max(0, i - 3), i)):
                    continue
                # a bare "Toplam" row right under the scope rows is the GHG total
                new_line = " | ".join([*segs[:k], "Total GHG emissions", *segs[k + 1 :]])
                relabeled = [*lines[:i], new_line, *lines[i + 1 :]]
                for c in extract_from_line(
                    relabeled, i, page.number, doc.language, page.text, page.boxes, from_seg=k
                ):
                    c.confidence -= 0.1
                    cands.append(c)
            for k in range(2, len(segs) - 1):
                hit = _match_label(segs[k])
                if (
                    hit
                    and hit[1].start() <= 2
                    and _HAS_NUM.search(UNIT_STRIP.sub(" ", segs[k - 1]))
                ):
                    cands.extend(
                        extract_from_line(
                            lines, i, page.number, doc.language, page.text, page.boxes, from_seg=k
                        )
                    )
    for page in doc.pages:
        cands.extend(extract_transposed(page, doc.language))
    cands.extend(extract_prose(doc))
    cands.extend(extract_year_value_prose(doc))
    cands.extend(extract_renewable_prose(doc))
    seen, out = set(), []
    for c in cands:
        key = (c.metric, c.year, round(c.value, 3), c.page, c.line[:60])
        if key not in seen:
            seen.add(key)
            out.append(c)
    return out


def infer_reporting_year(doc: Document, cands: list[Candidate]) -> int | None:
    years = Counter(c.year for c in cands if c.year)
    if years:
        top = max(years)
        # the reporting year is the latest year with reasonably many values
        for y in sorted(years, reverse=True):
            if years[y] >= max(2, 0.25 * years.most_common(1)[0][1]):
                return y
        return top
    text = doc.text
    pats = [
        r"(20[1-4]\d)\s*(?:yılı\s+)?(?:sustainability|annual|integrated|esg|impact|tsrs|sürdürülebilirlik|faaliyet|entegre)\s+(?:report|raporu|rapor)",
        r"(?:sustainability|annual|integrated|esg|impact)\s+report\s+(?:fy\s?)?(20[1-4]\d)",
        r"(?:sürdürülebilirlik|faaliyet|entegre|tsrs)\s+raporu\s+(20[1-4]\d)",
        r"(?:reporting\s+(?:period|year)|raporlama\s+(?:dönemi|yılı))[^.\n]{0,40}?(20[1-4]\d)",
    ]
    found = [y for pat in pats for y in re.findall(pat, text, re.I)]
    if found:
        return int(Counter(found).most_common(1)[0][0])
    m = re.findall(r"(?<!\d)(20[1-4]\d)(?!\d)", doc.name)
    if m:
        return int(m[0])
    return None


def _is_subtotal(c: Candidate) -> bool:
    label = c.line.split(" | ")[0]
    return bool(SCOPE12.search(label)) and not re.search(
        r"(scope|kapsam)\s*-?\s*3|1\s*[-+,]\s*2\s*[-+,]\s*3", label, re.I
    )


def select_kpis(cands: list[Candidate], reporting_year: int | None) -> list[KPI]:
    """Pick one value per (metric, year): highest confidence, then most frequent value."""
    groups: dict[tuple[Metric, int | None], list[Candidate]] = {}
    for c in cands:
        year = c.year if c.year is not None else reporting_year
        groups.setdefault((c.metric, year), []).append(c)
    kpis: list[KPI] = []
    for (metric, year), cs in groups.items():
        if metric == Metric.TOTAL_GHG:
            # prefer an all-scope total over a Scope 1+2 subtotal when the report prints both
            sub = max((c.value for c in cs if _is_subtotal(c)), default=0.0)
            full = [
                c
                for c in cs
                if not _is_subtotal(c) and c.confidence >= 0.6 and c.value >= 0.95 * sub
            ]
            if full and sub:
                cs = full
        # values seen several times across the report are more trustworthy
        counts = Counter(round(c.value, 1) for c in cs)

        def score(c: Candidate, counts: Counter = counts) -> float:
            return c.confidence + 0.05 * (counts[round(c.value, 1)] - 1)

        best = max(cs, key=score)
        kpis.append(
            KPI(
                metric=metric,
                value=best.value,
                unit=best.unit,
                year=year,
                page=best.page,
                evidence=best.line[:300],
                raw_value=best.raw_value,
                raw_unit=best.raw_unit,
                confidence=round(min(score(best), 0.99), 2),
                method="rule",
            )
        )
    kpis.sort(key=lambda k: (k.metric.value, k.year or 0))
    return kpis


def extract_kpis(doc: Document) -> tuple[list[KPI], list[Candidate], int | None]:
    cands = extract_candidates(doc)
    ry = infer_reporting_year(doc, cands)
    return select_kpis(cands, ry), cands, ry
