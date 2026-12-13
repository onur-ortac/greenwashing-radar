"""Core data model shared by extractors, checks, API and evaluation."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class Metric(str, Enum):
    """KPIs we extract. Canonical units are listed in CANONICAL_UNIT."""

    SCOPE1 = "scope1"
    SCOPE2_LOCATION = "scope2_location"
    SCOPE2_MARKET = "scope2_market"
    SCOPE2 = "scope2"  # scope 2 when the report does not say location/market
    SCOPE3 = "scope3"
    TOTAL_GHG = "total_ghg"
    ENERGY = "energy"  # total energy consumption
    RENEWABLE_SHARE = "renewable_share"  # % of electricity/energy from renewables
    WATER_WITHDRAWAL = "water_withdrawal"
    WATER_CONSUMPTION = "water_consumption"
    WASTE = "waste"  # total waste generated


CANONICAL_UNIT: dict[Metric, str] = {
    Metric.SCOPE1: "tCO2e",
    Metric.SCOPE2_LOCATION: "tCO2e",
    Metric.SCOPE2_MARKET: "tCO2e",
    Metric.SCOPE2: "tCO2e",
    Metric.SCOPE3: "tCO2e",
    Metric.TOTAL_GHG: "tCO2e",
    Metric.ENERGY: "MWh",
    Metric.RENEWABLE_SHARE: "%",
    Metric.WATER_WITHDRAWAL: "m3",
    Metric.WATER_CONSUMPTION: "m3",
    Metric.WASTE: "t",
}

EMISSION_METRICS = {
    Metric.SCOPE1,
    Metric.SCOPE2_LOCATION,
    Metric.SCOPE2_MARKET,
    Metric.SCOPE2,
    Metric.SCOPE3,
    Metric.TOTAL_GHG,
}


class Page(BaseModel):
    number: int  # 1-based
    text: str
    lines: list[str] = Field(default_factory=list)  # layout-reconstructed visual lines
    # word boxes (x0, x1, text) per visual line, for column alignment; not serialised
    boxes: list[list[tuple[float, float, str]]] = Field(default_factory=list, exclude=True)


class Document(BaseModel):
    name: str
    language: str = "en"  # "en" | "tr"
    pages: list[Page]

    @property
    def text(self) -> str:
        return "\n".join(p.text for p in self.pages)


class KPI(BaseModel):
    metric: Metric
    value: float  # in canonical unit
    unit: str  # canonical unit
    year: int | None = None
    page: int | None = None
    evidence: str = ""
    raw_value: str = ""
    raw_unit: str = ""
    confidence: float = 0.5
    method: str = "rule"  # "rule" | "llm"


class TargetType(str, Enum):
    REDUCTION = "reduction"
    NET_ZERO = "net_zero"
    CARBON_NEUTRAL = "carbon_neutral"
    RENEWABLE = "renewable"


class Target(BaseModel):
    type: TargetType
    scopes: list[str] = Field(default_factory=list)  # e.g. ["scope1", "scope2"]
    target_pct: float | None = None
    base_year: int | None = None
    target_year: int | None = None
    intensity: bool = False  # intensity-based (per unit revenue/product) vs absolute
    text: str = ""
    page: int | None = None
    method: str = "rule"


class Severity(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Flag(BaseModel):
    code: str
    severity: Severity
    title: str
    explanation: str
    pages: list[int] = Field(default_factory=list)
    title_tr: str = ""
    explanation_tr: str = ""


class AnalysisResult(BaseModel):
    document: str
    language: str
    n_pages: int
    reporting_year: int | None = None
    kpis: list[KPI] = Field(default_factory=list)
    series: dict[str, dict[int, float]] = Field(default_factory=dict)  # metric -> {year: value}
    targets: list[Target] = Field(default_factory=list)
    flags: list[Flag] = Field(default_factory=list)
    risk_score: int = 0  # 0 (low) .. 100 (high greenwashing risk)
    provider: str = "rules"

    def kpi(self, metric: Metric | str, year: int | None = None) -> KPI | None:
        metric = Metric(metric)
        cands = [k for k in self.kpis if k.metric == metric and (year is None or k.year == year)]
        if not cands:
            return None
        return max(cands, key=lambda k: ((k.year or 0), k.confidence))
