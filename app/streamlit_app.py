"""Streamlit demo for Greenwashing Radar.

Run: streamlit run app/streamlit_app.py
"""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st

from greenradar.analyzer import analyze_document
from greenradar.llm import get_provider
from greenradar.llm.extractor import answer_question
from greenradar.models import TargetType
from greenradar.pdf import load_pdf
from greenradar.synthetic import generate, to_pdf_bytes

T = {
    "en": {
        "title": "Greenwashing Radar",
        "sub": "Upload a sustainability report (PDF, Turkish or English). The radar extracts emissions, energy and water KPIs, reads the climate targets, and checks the claims against the report's own numbers.",
        "upload": "Sustainability report (PDF)",
        "sample": "...or try a generated sample report",
        "risk": "Greenwashing risk score",
        "flags": "Flags",
        "noflags": "No flags raised.",
        "kpis": "Extracted KPIs",
        "calib": "On the 41 development reports, values with confidence ≥ 0.9 were right 95% of the time, values below 0.7 about 70%. Rows marked 'check' deserve a look at the cited page.",
        "check": "check",
        "targets": "Climate targets",
        "trend": "Emissions vs. target path",
        "ask": "Ask the report",
        "askph": "e.g. What is the net-zero target year?",
        "notext": "No readable text found in this PDF. It may be a scan; run OCR on it and try again.",
        "pages": "pages",
        "llm": "Use Claude (if an API key is configured)",
        "disclaimer": "Flags are prompts for scrutiny, not verdicts. Always check the cited pages.",
    },
    "tr": {
        "title": "Greenwashing Radar",
        "sub": "Bir sürdürülebilirlik raporu yükleyin (PDF, Türkçe veya İngilizce). Radar emisyon, enerji ve su göstergelerini çıkarır, iklim hedeflerini okur ve iddiaları raporun kendi verisiyle karşılaştırır.",
        "upload": "Sürdürülebilirlik raporu (PDF)",
        "sample": "...veya üretilmiş örnek bir raporla deneyin",
        "risk": "Greenwashing risk skoru",
        "flags": "Uyarılar",
        "noflags": "Uyarı yok.",
        "kpis": "Çıkarılan göstergeler",
        "calib": "41 geliştirme raporunda güveni 0,9 ve üstü olan değerler %95 oranında doğruydu, 0,7'nin altındakiler ise yaklaşık %70. 'kontrol et' işaretli satırlar için kaynak sayfaya bakmak gerekir.",
        "check": "kontrol et",
        "targets": "İklim hedefleri",
        "trend": "Emisyonlar ve hedef yolu",
        "ask": "Rapora soru sorun",
        "askph": "örn. Net sıfır hedef yılı nedir?",
        "notext": "Bu PDF'de okunabilir metin bulunamadı. Taranmış bir belge olabilir; OCR uygulayıp tekrar deneyin.",
        "pages": "sayfa",
        "llm": "Claude kullan (API anahtarı tanımlıysa)",
        "disclaimer": "Uyarılar bir hüküm değil, dikkat çağrısıdır. Atıf yapılan sayfaları mutlaka kontrol edin.",
    },
}
SEV_ICON = {"high": "🔴", "medium": "🟠", "low": "🟡"}

st.set_page_config(page_title="Greenwashing Radar", page_icon="🌿", layout="wide")
lang = st.sidebar.radio(
    "Language / Dil",
    ["tr", "en"],
    index=1 if st.query_params.get("lang") == "en" else 0,
    format_func=lambda x: {"tr": "Türkçe", "en": "English"}[x],
)
t = T[lang]
provider = get_provider()
use_llm = st.sidebar.checkbox(t["llm"], value=provider is not None, disabled=provider is None)
st.sidebar.caption(f"LLM: {provider.name if provider else 'none (rule-based)'}")

st.title("🌿 " + t["title"])
st.write(t["sub"])

up = st.file_uploader(t["upload"], type=["pdf"])
_samples = ["-"] + [f"seed {i}" for i in range(1, 9)]
_qp = st.query_params.get("sample")  # deep link: ?sample=3
sample = st.selectbox(
    t["sample"],
    _samples,
    index=_samples.index(f"seed {_qp}") if _qp and f"seed {_qp}" in _samples else 0,
)


@st.cache_data(show_spinner=False)
def _load(data: bytes, name: str):
    return load_pdf(data, name=name)


data, name = None, None
if up is not None:
    data, name = up.getvalue(), up.name
elif sample != "-":
    rep = generate(int(sample.split()[1]))
    data, name = to_pdf_bytes(rep), f"{rep.company} ({rep.language}).pdf"

if data:
    with st.spinner("..."):
        doc = _load(data, name)
        res = analyze_document(doc, llm=provider if use_llm else None)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric(t["risk"], f"{res.risk_score}/100")
    c2.metric("Lang / Dil", res.language.upper())
    c3.metric(t["pages"].title(), res.n_pages)
    c4.metric("Year / Yıl", res.reporting_year or "?")

    st.subheader(t["flags"])
    if not res.flags:
        st.success(t["noflags"])
    for f in res.flags:
        with st.expander(
            f"{SEV_ICON[f.severity.value]} {(f.title_tr if lang == 'tr' and f.title_tr else f.title)}",
            expanded=f.severity.value == "high",
        ):
            st.write(f.explanation_tr if lang == "tr" and f.explanation_tr else f.explanation)
            if f.pages:
                st.caption(f"{t['pages']}: {', '.join(map(str, f.pages))} · `{f.code}`")
    st.caption(t["disclaimer"])

    left, right = st.columns([3, 2])
    with left:
        st.subheader(t["trend"])
        rows = []
        for metric in ("scope1", "scope2_market", "scope2", "scope2_location", "scope3"):
            for y, v in res.series.get(metric, {}).items():
                rows.append({"year": y, "tCO2e": v, "series": metric})
        red = [
            x
            for x in res.targets
            if x.type == TargetType.REDUCTION
            and x.base_year
            and x.target_year
            and x.target_pct
            and not x.intensity
        ]
        if red:
            tg = red[0]
            s1 = res.series.get("scope1", {})
            s2 = (
                res.series.get("scope2_market")
                or res.series.get("scope2")
                or res.series.get("scope2_location")
                or {}
            )
            if tg.base_year in s1 and tg.base_year in s2:
                base = s1[tg.base_year] + s2[tg.base_year]
                rows += [
                    {"year": tg.base_year, "tCO2e": base, "series": "target path (S1+S2)"},
                    {
                        "year": tg.target_year,
                        "tCO2e": base * (1 - tg.target_pct / 100),
                        "series": "target path (S1+S2)",
                    },
                ]
                for y in sorted(set(s1) & set(s2)):
                    rows.append({"year": y, "tCO2e": s1[y] + s2[y], "series": "actual S1+S2"})
        if rows:
            df = pd.DataFrame(rows)
            chart = (
                alt.Chart(df)
                .mark_line(point=True)
                .encode(
                    x=alt.X("year:O"),
                    y=alt.Y("tCO2e:Q"),
                    color="series:N",
                    strokeDash=alt.condition(
                        alt.datum.series == "target path (S1+S2)", alt.value([6, 4]), alt.value([0])
                    ),
                    tooltip=["series", "year", alt.Tooltip("tCO2e:Q", format=",.0f")],
                )
            )
            st.altair_chart(chart, width="stretch")
    with right:
        st.subheader(t["targets"])
        if res.targets:
            st.dataframe(
                pd.DataFrame(
                    [
                        {
                            "type": x.type.value,
                            "scopes": ",".join(x.scopes),
                            "%": x.target_pct,
                            "base": x.base_year,
                            "by": x.target_year,
                            "p.": x.page,
                        }
                        for x in res.targets
                    ]
                ),
                hide_index=True,
            )

    st.subheader(t["kpis"])
    st.caption(t["calib"])
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "metric": k.metric.value,
                    "year": k.year,
                    "value": round(k.value, 1),
                    "unit": k.unit,
                    "page": k.page,
                    "confidence": k.confidence,
                    "": "⚠ " + t["check"] if k.confidence < 0.7 else "",
                    "method": k.method,
                    "evidence": k.evidence,
                }
                for k in res.kpis
            ]
        ),
        hide_index=True,
        width="stretch",
    )

    st.subheader(t["ask"])
    q = st.text_input(t["ask"], placeholder=t["askph"], label_visibility="collapsed")
    if q:
        out = answer_question(doc, q, llm=provider if use_llm else None)
        if out["mode"] == "no_text":
            st.warning(t["notext"])
        elif out["answer"]:
            st.write(out["answer"])
        for s in out["sources"][:3]:
            st.caption(f"p. {s['page']}")
            st.text(s["text"][:600])
