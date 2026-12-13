"""Greenwashing risk checks.

Each check compares what a report *claims* (targets, adjectives) with what its own data
shows. Checks are intentionally conservative and explainable: every flag says why it fired
and which pages to read. A flag is a prompt for scrutiny, not a verdict.
"""

from __future__ import annotations

import re
from collections import defaultdict

from .extract.kpi_rules import Candidate
from .extract.targets import split_sentences
from .models import KPI, Document, Flag, Metric, Severity, Target, TargetType

VAGUE_TERMS = [
    # English
    r"eco[\s-]?friendly",
    r"environmentally\s+friendly",
    r"\bgreen(er)?\b(?!house)",
    r"climate[\s-]friendly",
    r"planet[\s-]friendly",
    r"sustainable\s+(product|solution|future|choice)",
    r"carbon[\s-]?free",
    r"clean(er)?\s+(energy|future|product)",
    r"nature[\s-]positive",
    r"zero\s+impact",
    r"100\s?%\s+natural",
    r"responsible\s+choice",
    r"better\s+for\s+the\s+planet",
    # Turkish
    r"çevre\s+dostu",
    r"doğa\s+dostu",
    r"yeşil\s+(ürün|gelecek|dönüşüm|çözüm)",
    r"sürdürülebilir\s+(ürün|gelecek|çözüm)",
    r"temiz\s+(enerji|gelecek)",
    r"iklim\s+dostu",
    r"doğaya\s+saygılı",
    r"sıfır\s+etki",
]
VAGUE_RE = re.compile("|".join(VAGUE_TERMS), re.I)
OFFSET_RE = re.compile(
    r"offset|carbon\s+credit|VER\b|gold\s+standard|karbon\s+kredi|dengeleme|denkleştirme|telafi",
    re.I,
)
SCOPE2_KEYS = (Metric.SCOPE2_MARKET, Metric.SCOPE2, Metric.SCOPE2_LOCATION)


def build_series(kpis: list[KPI]) -> dict[str, dict[int, float]]:
    series: dict[str, dict[int, float]] = defaultdict(dict)
    for k in kpis:
        if k.year:
            series[k.metric.value][k.year] = k.value
    return dict(series)


def _scope2(series: dict[str, dict[int, float]], year: int) -> float | None:
    for m in SCOPE2_KEYS:
        v = series.get(m.value, {}).get(year)
        if v is not None:
            return v
    return None


def _covered_value(
    series: dict[str, dict[int, float]], scopes: list[str], year: int
) -> float | None:
    """Sum of the scopes a target covers for a given year (None if any part is missing)."""
    scopes = scopes or ["scope1", "scope2"]
    total = 0.0
    for s in scopes:
        v = _scope2(series, year) if s == "scope2" else series.get(s, {}).get(year)
        if v is None:
            return None
        total += v
    return total


def check_target_progress(targets: list[Target], series, reporting_year: int | None) -> list[Flag]:
    flags = []
    for t in targets:
        if (
            t.type != TargetType.REDUCTION
            or t.intensity
            or not (t.base_year and t.target_year and t.target_pct)
        ):
            continue
        years = sorted(y for y in series.get("scope1", {}) if y > t.base_year)
        latest = reporting_year if reporting_year in years else (years[-1] if years else None)
        if latest is None:
            continue
        base = _covered_value(series, t.scopes, t.base_year)
        cur = _covered_value(series, t.scopes, latest)
        if not base or cur is None:
            continue
        achieved = (base - cur) / base * 100
        span = t.target_year - t.base_year
        expected = t.target_pct * (latest - t.base_year) / span if span > 0 else t.target_pct
        scope_txt = "+".join(s.replace("scope", "S") for s in (t.scopes or ["scope1", "scope2"]))
        if achieved < 0:
            flags.append(
                Flag(
                    code="EMISSIONS_UP_VS_BASELINE",
                    severity=Severity.HIGH,
                    title=f"{scope_txt} emissions are above the {t.base_year} baseline",
                    title_tr=f"{scope_txt} emisyonları {t.base_year} baz yılının üzerinde",
                    explanation_tr=f"Hedef: {t.target_year} yılına kadar {t.base_year} yılına göre -%{t.target_pct:g}. Raporun kendi verisi: {base:,.0f} -> {cur:,.0f} tCO2e ({latest} yılında %{-achieved:.1f} artış).",
                    explanation=(
                        f"Target: -{t.target_pct:g}% by {t.target_year} vs {t.base_year}. "
                        f"Reported data: {base:,.0f} -> {cur:,.0f} tCO2e ({-achieved:+.1f}% change) in {latest}."
                    ),
                    pages=[p for p in [t.page] if p],
                )
            )
        elif achieved + 5 < expected:
            flags.append(
                Flag(
                    code="TARGET_OFF_TRACK",
                    severity=Severity.MEDIUM,
                    title=f"{scope_txt} reduction is behind a linear path to the {t.target_year} target",
                    title_tr=f"{scope_txt} azaltımı {t.target_year} hedefine giden doğrusal yolun gerisinde",
                    explanation_tr=f"{t.target_year} yılında -%{t.target_pct:g} hedefine doğrusal bir yol {latest} yılı için yaklaşık -%{expected:.0f} gerektirir; raporun kendi verisi -%{achieved:.1f} gösteriyor ({base:,.0f} -> {cur:,.0f} tCO2e).",
                    explanation=(
                        f"A linear path to -{t.target_pct:g}% by {t.target_year} implies about -{expected:.0f}% by {latest}; "
                        f"the report's own data show -{achieved:.1f}% ({base:,.0f} -> {cur:,.0f} tCO2e)."
                    ),
                    pages=[p for p in [t.page] if p],
                )
            )
    return flags


def check_rising_emissions(targets: list[Target], series, reporting_year: int | None) -> list[Flag]:
    if not any(
        t.type in (TargetType.REDUCTION, TargetType.NET_ZERO, TargetType.CARBON_NEUTRAL)
        for t in targets
    ):
        return []
    flags = []
    for metric in ("scope1", "scope3", "total_ghg"):
        s = series.get(metric, {})
        if len(s) < 2:
            continue
        ys = sorted(s)
        y1 = reporting_year if reporting_year in s else ys[-1]
        prev = [y for y in ys if y < y1]
        if not prev:
            continue
        y0 = prev[-1]
        if s[y0] > 0 and (s[y1] - s[y0]) / s[y0] > 0.05:
            flags.append(
                Flag(
                    code="EMISSIONS_RISING",
                    severity=Severity.MEDIUM if metric != "scope3" else Severity.LOW,
                    title=f"{metric.replace('_', ' ').title()} rose {100 * (s[y1] - s[y0]) / s[y0]:.0f}% year-on-year despite reduction commitments",
                    title_tr=f"{metric.replace('scope', 'Kapsam ').replace('total_ghg', 'Toplam sera gazı')} emisyonları azaltım taahhütlerine rağmen bir önceki yıla göre %{100 * (s[y1] - s[y0]) / s[y0]:.0f} arttı",
                    explanation=f"{y0}: {s[y0]:,.0f} tCO2e -> {y1}: {s[y1]:,.0f} tCO2e.",
                )
            )
    return flags


def check_net_zero_scope3(targets: list[Target], series) -> list[Flag]:
    nz = [t for t in targets if t.type in (TargetType.NET_ZERO, TargetType.CARBON_NEUTRAL)]
    if not nz or series.get("scope3"):
        return []
    return [
        Flag(
            code="NET_ZERO_WITHOUT_SCOPE3",
            severity=Severity.HIGH,
            title="Net-zero / carbon-neutral claim without disclosed Scope 3 emissions",
            title_tr="Kapsam 3 emisyonu açıklanmadan net sıfır / karbon nötr iddiası",
            explanation_tr="Rapor net sıfır veya karbon nötrlük iddia ediyor ancak Kapsam 3 verisi bulunamadı. Değer zinciri emisyonları genellikle toplamın en büyük kısmıdır (çoğu zaman %70'in üzeri), bu yüzden iddia değerlendirilemez.",
            explanation=(
                "The report claims net-zero or carbon neutrality but no Scope 3 figure was found. "
                "Value-chain emissions are typically the largest share (often >70%), so the claim cannot be assessed."
            ),
            pages=sorted({t.page for t in nz if t.page}),
        )
    ]


def check_missing_baseline(targets: list[Target]) -> list[Flag]:
    bad = [t for t in targets if t.type == TargetType.REDUCTION and not t.base_year]
    if not bad:
        return []
    return [
        Flag(
            code="TARGET_WITHOUT_BASELINE",
            severity=Severity.LOW,
            title=f"{len(bad)} reduction target(s) without a stated base year",
            title_tr=f"Baz yılı belirtilmemiş {len(bad)} azaltım hedefi",
            explanation="A percentage reduction is unverifiable without a baseline year and value. Example: "
            + bad[0].text[:200],
            pages=sorted({t.page for t in bad if t.page}),
        )
    ]


def check_no_interim(targets: list[Target]) -> list[Flag]:
    climate = [
        t
        for t in targets
        if t.type in (TargetType.NET_ZERO, TargetType.CARBON_NEUTRAL, TargetType.REDUCTION)
    ]
    if not climate:
        return []
    if all((t.target_year or 0) >= 2040 for t in climate):
        return [
            Flag(
                code="NO_INTERIM_TARGET",
                severity=Severity.MEDIUM,
                title="Only long-dated climate targets (2040+) and no interim milestone",
                title_tr="Yalnızca uzun vadeli (2040+) iklim hedefleri var, ara hedef yok",
                explanation="Long-term pledges without a near-term (e.g. 2030) target are hard to hold accountable.",
                pages=sorted({t.page for t in climate if t.page}),
            )
        ]
    return []


def check_intensity_only(targets: list[Target]) -> list[Flag]:
    red = [t for t in targets if t.type == TargetType.REDUCTION]
    if red and all(t.intensity for t in red):
        return [
            Flag(
                code="INTENSITY_ONLY_TARGETS",
                severity=Severity.LOW,
                title="All reduction targets are intensity-based",
                title_tr="Tüm azaltım hedefleri yoğunluk bazlı",
                explanation="Intensity targets can be met while absolute emissions grow with production.",
                pages=sorted({t.page for t in red if t.page}),
            )
        ]
    return []


def check_offsets(doc: Document, targets: list[Target]) -> list[Flag]:
    if not any(t.type in (TargetType.NET_ZERO, TargetType.CARBON_NEUTRAL) for t in targets):
        return []
    pages = [
        p.number
        for p in doc.pages
        if OFFSET_RE.search(p.text)
        and re.search(r"neutral|nötr|net[\s-]?zero|net\s+sıfır", p.text, re.I)
    ]
    if not pages:
        return []
    return [
        Flag(
            code="NEUTRALITY_VIA_OFFSETS",
            severity=Severity.MEDIUM,
            title="Neutrality claim discussed alongside carbon offsets/credits",
            title_tr="Nötrlük iddiası karbon dengeleme/kredileriyle birlikte anılıyor",
            explanation="Neutrality achieved mainly through offsets rather than reductions is a common greenwashing pattern; check the offset share and quality.",
            pages=pages[:10],
        )
    ]


def check_vague_language(doc: Document, targets: list[Target]) -> list[Flag]:
    hits = []
    for p in doc.pages:
        for s in split_sentences(p.text):
            if VAGUE_RE.search(s) and not re.search(r"\d", s):
                hits.append((p.number, s))
    n_words = max(len(doc.text.split()), 1)
    per_10k = len(hits) / n_words * 10_000
    quantified = sum(1 for t in targets if t.target_pct or t.target_year)
    if len(hits) >= 3 and per_10k >= 4 and quantified <= 1:
        sev = Severity.MEDIUM
    elif len(hits) >= 5 and per_10k >= 8:
        sev = Severity.LOW
    else:
        return []
    return [
        Flag(
            code="VAGUE_GREEN_CLAIMS",
            severity=sev,
            title=f"{len(hits)} unquantified 'green' claims ({per_10k:.1f} per 10k words)",
            title_tr=f"{len(hits)} sayısal dayanağı olmayan 'yeşil' ifade (10 bin kelimede {per_10k:.1f})",
            explanation="Examples: " + " / ".join(h[1][:120] for h in hits[:3]),
            pages=sorted({h[0] for h in hits})[:10],
        )
    ]


def check_inconsistent_figures(cands: list[Candidate]) -> list[Flag]:
    by_key: dict[tuple, list[Candidate]] = defaultdict(list)
    for c in cands:
        if (
            c.year
            and c.confidence >= 0.75
            and c.metric in (Metric.SCOPE1, Metric.SCOPE3, Metric.TOTAL_GHG)
        ):
            by_key[(c.metric, c.year)].append(c)
    flags = []
    for (metric, year), cs in by_key.items():
        vals = sorted({round(c.value) for c in cs})
        if len(vals) < 2:
            continue
        lo, hi = vals[0], vals[-1]
        pages = sorted({c.page for c in cs})
        if lo > 0 and (hi - lo) / lo > 0.05 and len(pages) >= 2:
            flags.append(
                Flag(
                    code="INCONSISTENT_FIGURES",
                    severity=Severity.LOW,
                    title=f"{metric.value} {year} reported with different values ({lo:,} vs {hi:,} tCO2e)",
                    title_tr=f"{metric.value} {year} farklı değerlerle raporlanmış ({lo:,} / {hi:,} tCO2e)",
                    explanation="The same KPI appears with materially different values on different pages. This can be a boundary difference (e.g. country vs group) but should be explained.",
                    pages=pages[:10],
                )
            )
    return flags[:5]


def check_scope_sum(series, reporting_year: int | None) -> list[Flag]:
    if not reporting_year:
        return []
    y = reporting_year
    total = series.get("total_ghg", {}).get(y)
    s1 = series.get("scope1", {}).get(y)
    s2 = _scope2(series, y)
    if total is None or s1 is None or s2 is None:
        return []
    s3 = series.get("scope3", {}).get(y, 0.0)
    options = [s1 + s2, s1 + s2 + s3]
    for m in SCOPE2_KEYS:
        v = series.get(m.value, {}).get(y)
        if v is not None:
            options += [s1 + v, s1 + v + s3]
    if min(abs(total - o) / max(total, 1) for o in options) > 0.03:
        return [
            Flag(
                code="SCOPE_SUM_MISMATCH",
                severity=Severity.LOW,
                title=f"Total GHG ({total:,.0f}) does not match Scope 1+2(+3) for {y}",
                title_tr=f"{y} toplam sera gazı ({total:,.0f}) Kapsam 1+2(+3) toplamıyla uyuşmuyor",
                explanation=f"Scope 1 = {s1:,.0f}, Scope 2 = {s2:,.0f}, Scope 3 = {s3:,.0f}. Check boundaries or extraction.",
            )
        ]
    return []


def check_missing_core(series) -> list[Flag]:
    missing = []
    if not series.get("scope1"):
        missing.append("Scope 1")
    if not any(series.get(m.value) for m in SCOPE2_KEYS):
        missing.append("Scope 2")
    if not missing:
        return []
    return [
        Flag(
            code="MISSING_CORE_GHG_DATA",
            severity=Severity.MEDIUM,
            title="No " + " / ".join(missing) + " emissions found",
            title_tr=" / ".join(missing).replace("Scope", "Kapsam") + " emisyonu bulunamadı",
            explanation="Core operational emissions were not found in a machine-readable table or sentence. They may be missing, in an image, or phrased unusually.",
        )
    ]


SEVERITY_POINTS = {Severity.HIGH: 25, Severity.MEDIUM: 12, Severity.LOW: 5}


def run_checks(
    doc: Document,
    kpis: list[KPI],
    cands: list[Candidate],
    targets: list[Target],
    reporting_year: int | None,
):
    series = build_series(kpis)
    flags: list[Flag] = []
    flags += check_target_progress(targets, series, reporting_year)
    flags += check_rising_emissions(targets, series, reporting_year)
    flags += check_net_zero_scope3(targets, series)
    flags += check_missing_baseline(targets)
    flags += check_no_interim(targets)
    flags += check_intensity_only(targets)
    flags += check_offsets(doc, targets)
    flags += check_vague_language(doc, targets)
    flags += check_inconsistent_figures(cands)
    flags += check_scope_sum(series, reporting_year)
    flags += check_missing_core(series)
    order = {Severity.HIGH: 0, Severity.MEDIUM: 1, Severity.LOW: 2}
    flags.sort(key=lambda f: order[f.severity])
    score = min(100, sum(SEVERITY_POINTS[f.severity] for f in flags))
    return flags, series, score
