"""Synthetic sustainability-report generator (TR/EN) with known ground truth.

Used for unit tests, a controlled benchmark of the flag logic, and demo samples. PDFs are
laid out with real table geometry (cells placed at x positions) so that the full
PDF -> visual-line -> KPI pipeline is exercised, not just string parsing.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

COMPANIES_EN = [
    "Northwind Metals",
    "Bluepeak Foods",
    "Helios Cement",
    "Arcadia Textiles",
    "Vertex Logistics",
    "Lumen Chemicals",
]
COMPANIES_TR = [
    "Anadolu Çimento A.Ş.",
    "Ege Tekstil A.Ş.",
    "Marmara Gıda A.Ş.",
    "Toros Kimya A.Ş.",
    "Kuzey Lojistik A.Ş.",
    "Boğaziçi Metal A.Ş.",
]


@dataclass
class SyntheticReport:
    id: str
    language: str
    company: str
    years: list[int]
    kpis: dict[str, dict[int, float]]  # canonical units
    target: dict
    planted_flags: set[str] = field(default_factory=set)
    pages: list[list[tuple[float, float, str]]] = field(default_factory=list)  # (x, y, text)


def _fmt(v: float, lang: str, decimals: int = 0) -> str:
    s = f"{v:,.{decimals}f}"
    if lang == "tr":
        s = s.replace(",", "X").replace(".", ",").replace("X", ".")
    return s


def generate(seed: int, language: str | None = None) -> SyntheticReport:
    rng = random.Random(seed)
    lang = language or rng.choice(["en", "tr"])
    company = rng.choice(COMPANIES_TR if lang == "tr" else COMPANIES_EN)
    ry = rng.choice([2022, 2023, 2024])
    base_year = ry - rng.choice([3, 4, 5])
    years = [base_year, ry - 1, ry]
    planted: set[str] = set()

    s1_base = rng.uniform(20_000, 900_000)
    s2_base = s1_base * rng.uniform(0.3, 1.2)
    scenario = rng.choice(["on_track", "off_track", "rising"])
    target_pct = rng.choice([30, 42, 46, 50])
    tgt_year = 2030
    span = tgt_year - base_year
    if scenario == "on_track":
        f = 1 - target_pct / 100 * (ry - base_year) / span * rng.uniform(1.1, 1.5)
        prev_f = (1 + f) / 2 + 0.02
    elif scenario == "off_track":
        f = 1 - target_pct / 100 * (ry - base_year) / span * rng.uniform(0.0, 0.3)
        prev_f = f + 0.01
        planted.add("TARGET_OFF_TRACK")
    else:
        f = rng.uniform(1.08, 1.25)
        prev_f = f / rng.uniform(1.08, 1.15)
        planted.update({"EMISSIONS_UP_VS_BASELINE", "EMISSIONS_RISING"})
    s1 = {base_year: s1_base, ry - 1: s1_base * prev_f, ry: s1_base * f}
    s2 = {base_year: s2_base, ry - 1: s2_base * prev_f, ry: s2_base * f}
    s1 = {y: round(v) for y, v in s1.items()}
    s2 = {y: round(v) for y, v in s2.items()}
    disclose_s3 = rng.random() < 0.6
    s3_ratio = rng.uniform(3, 8)
    s3 = (
        {y: round((s1[y] + s2[y]) * s3_ratio * rng.uniform(0.98, 1.02)) for y in years}
        if disclose_s3
        else {}
    )
    energy = {y: round(s1[y] * rng.uniform(3, 6)) for y in years}  # MWh
    water = {y: round(rng.uniform(50_000, 5_000_000)) for y in years}  # m3
    renew = {y: round(rng.uniform(5, 60)) for y in years}
    net_zero = rng.random() < 0.6
    if net_zero and not disclose_s3:
        planted.add("NET_ZERO_WITHOUT_SCOPE3")
    offsets = net_zero and rng.random() < 0.5
    if offsets:
        planted.add("NEUTRALITY_VIA_OFFSETS")

    kpis = {
        "scope1": s1,
        "scope2_market": s2,
        "energy": energy,
        "water_withdrawal": water,
        "renewable_share": renew,
    }
    if s3:
        kpis["scope3"] = s3

    # unit variants exercise normalisation
    ghg_unit = (
        rng.choice(["tCO2e", "ktCO2e"])
        if lang == "en"
        else rng.choice(["ton CO2e", "bin ton CO2e"])
    )
    ghg_div = 1000 if ghg_unit.startswith(("kt", "bin")) else 1
    energy_unit = rng.choice(["MWh", "GJ"])
    energy_mult = 3.6 if energy_unit == "GJ" else 1
    water_unit = rng.choice(["m³", "megalitres"]) if lang == "en" else "m³"
    water_div = 1000 if water_unit == "megalitres" else 1

    def cell(v, div=1, mult=1):
        x = v / div * mult
        return _fmt(x, lang, 1 if div > 1 else 0)

    tr = lang == "tr"
    pages: list[list[tuple[float, float, str]]] = []
    # page 1: narrative
    p1 = [
        (
            50,
            60,
            f"{company} - {ry} {'Sürdürülebilirlik Raporu' if tr else 'Sustainability Report'}",
        )
    ]
    if tr:
        sentences = [
            f"Kapsam 1 ve 2 emisyonlarımızı {tgt_year} yılına kadar {base_year} yılına göre %{target_pct} azaltmayı hedefliyoruz.",
            *(
                ["2050 yılına kadar net sıfır emisyona ulaşmayı taahhüt ediyoruz."]
                if net_zero
                else []
            ),
            *(
                ["Bu hedefe ulaşmak için karbon kredisi ve dengeleme projelerinden yararlanıyoruz."]
                if offsets
                else []
            ),
            "Çevre dostu ürünlerimizle yeşil bir gelecek inşa ediyoruz.",
        ]
    else:
        sentences = [
            f"We aim to reduce absolute Scope 1 and 2 emissions by {target_pct}% by {tgt_year} from a {base_year} baseline.",
            *(["We are committed to reaching net zero emissions by 2050."] if net_zero else []),
            *(
                ["We will use carbon credits and offset projects on the way to net zero."]
                if offsets
                else []
            ),
            "Our eco-friendly products help build a greener future.",
        ]
    y = 100
    for s in sentences:
        p1.append((50, y, s))
        y += 22
    pages.append(p1)
    # page 2: KPI table
    cols = [300, 380, 460]
    p2 = [
        (
            50,
            60,
            "Çevresel Performans Göstergeleri" if tr else "Environmental Performance Indicators",
        )
    ]
    p2 += [(50, 100, "Gösterge" if tr else "Indicator")] + [
        (x, 100, str(yv)) for x, yv in zip(cols, years, strict=True)
    ]
    rows = [
        (
            f"Kapsam 1 emisyonları ({ghg_unit})" if tr else f"Scope 1 emissions ({ghg_unit})",
            s1,
            ghg_div,
            1,
        ),
        (
            f"Kapsam 2 emisyonları - piyasa bazlı ({ghg_unit})"
            if tr
            else f"Scope 2 emissions - market-based ({ghg_unit})",
            s2,
            ghg_div,
            1,
        ),
    ]
    if s3:
        rows.append(
            (
                f"Kapsam 3 emisyonları ({ghg_unit})" if tr else f"Scope 3 emissions ({ghg_unit})",
                s3,
                ghg_div,
                1,
            )
        )
    rows += [
        (
            f"Toplam enerji tüketimi ({energy_unit})"
            if tr
            else f"Total energy consumption ({energy_unit})",
            energy,
            1,
            energy_mult,
        ),
        (
            f"Toplam su çekimi ({water_unit})" if tr else f"Total water withdrawal ({water_unit})",
            water,
            water_div,
            1,
        ),
    ]
    y = 125
    for label, series, div, mult in rows:
        p2.append((50, y, label))
        for x, yr in zip(cols, years, strict=True):
            p2.append((x, y, cell(series[yr], div, mult)))
        y += 22
    p2.append(
        (50, y, "Yenilenebilir elektrik oranı (%)" if tr else "Renewable electricity share (%)")
    )
    for x, yr in zip(cols, years, strict=True):
        p2.append((x, y, f"{renew[yr]}%" if not tr else f"%{renew[yr]}"))
    pages.append(p2)

    return SyntheticReport(
        id=f"synthetic-{seed}-{lang}",
        language=lang,
        company=company,
        years=years,
        kpis=kpis,
        target={
            "type": "reduction",
            "scopes": ["scope1", "scope2"],
            "target_pct": target_pct,
            "base_year": base_year,
            "target_year": tgt_year,
        },
        planted_flags=planted,
        pages=pages,
    )


def to_pdf_bytes(rep: SyntheticReport) -> bytes:
    import pymupdf

    doc = pymupdf.open()
    for items in rep.pages:
        page = doc.new_page(width=595, height=842)
        for x, y, text in items:
            right = (560 if len(text) > 60 else 290) if x < 100 else x + 78
            # insert_htmlbox ships Unicode fallback fonts, so Turkish glyphs (ı, ş, ğ, İ) survive
            page.insert_htmlbox(
                pymupdf.Rect(x, y - 10, right, y + 30),
                text,
                css="* {font-size: 8.5px; font-family: sans-serif;}",
            )
    data = doc.tobytes()
    doc.close()
    return data
