# 🌿 Greenwashing Radar

**Checks a company's climate claims against its own numbers.** Upload a sustainability report
(PDF, Turkish or English). Greenwashing Radar pulls out the emissions, energy, water and waste
KPIs, reads the climate targets, and flags places where the claims and the data disagree,
with the page numbers to check.

[![CI](https://github.com/onur-ortac/greenwashing-radar/actions/workflows/ci.yml/badge.svg)](https://github.com/onur-ortac/greenwashing-radar/actions/workflows/ci.yml)
![python](https://img.shields.io/badge/python-3.10%2B-blue) ![license](https://img.shields.io/badge/license-MIT-green)

> **Measured result.** On a hold-out set of 13 real sustainability reports (5 Turkish, 8 English,
> companies never seen during development, 147 hand-labelled values), the rule-based extractor
> recovers **49% of the labelled KPI values, and 72% of the values it outputs are correct**
> (±1%). On the core GHG metrics (Scope 1/2/3) it reaches **63% recall at 78% precision**. The
> first version scored 22% / 38% on unseen reports; the [evaluation log](results/HISTORY.md)
> keeps every number, including the bad ones.

![Demo (English)](docs/img/demo_en.png)

## Why

Turkey's sustainability reporting standards (TSRS, aligned with IFRS S1/S2) became mandatory
for large companies in 2024, so hundreds of new reports now appear every year, many of them
only in Turkish. Reading a 200-page report to check whether "-50% by 2030" fits the company's
own emission table takes an analyst hours. Few tools handle Turkish reports at all.

Greenwashing Radar does the first pass automatically and points the analyst to the pages that need a human look.

## What it does

| Step | How |
|---|---|
| **Read the PDF** | PyMuPDF. Visual lines are rebuilt from word coordinates so a table row stays one row; prose keeps reading order, so two-column layouts work. |
| **Extract KPIs** | Scope 1, Scope 2 (market/location), Scope 3, total GHG, energy, renewable share, water withdrawal/consumption, waste. Year columns are matched by **x-position** to the header. Number formats are handled for both locales (`1.234,5` vs `1,234.5`), and units are converted (tCO2e/kt/Mt, MWh/GJ/TJ/"million GJ", m³/ML, "bin ton"). |
| **Extract targets** | Reduction %, base year, target year, scopes, intensity vs absolute, net zero, carbon neutral, renewable %. Handles Turkish word order ("2030 yılına kadar 2019 yılına göre %42 azaltmayı…"). National pledges ("Türkiye'nin 2053 net sıfır hedefi") are excluded. |
| **Check claims** | 11 checks that explain themselves (below), each with the pages to read, plus a 0–100 risk score. |
| **Ask the report** | Hybrid retrieval (BM25 + character n-gram TF-IDF, fused with RRF) returns the cited passages. With Claude enabled, you also get a written answer with page citations. |
| **Optional LLM pass** | Claude reads only the retrieved pages and returns values *as printed*. Code then converts the units and **drops any value that does not literally appear on the cited page**, so a made-up number cannot get in. |

### The checks

| Code | Fires when |
|---|---|
| `EMISSIONS_UP_VS_BASELINE` | The scopes covered by a reduction target are *above* the target's base year |
| `TARGET_OFF_TRACK` | The reduction so far is >5 points behind a straight line to the target |
| `EMISSIONS_RISING` | Scope 1 / 3 / total rose >5% year-on-year while the report makes reduction pledges |
| `NET_ZERO_WITHOUT_SCOPE3` | A net-zero or carbon-neutral claim with no Scope 3 figure |
| `NEUTRALITY_VIA_OFFSETS` | A neutrality claim on pages that discuss offsets or credits |
| `NO_INTERIM_TARGET` | Only 2040+ targets |
| `INTENSITY_ONLY_TARGETS` | Every reduction target is per unit, not absolute |
| `TARGET_WITHOUT_BASELINE` | A percentage target with no base year |
| `VAGUE_GREEN_CLAIMS` | Many "eco-friendly / çevre dostu" sentences with no numbers in them |
| `INCONSISTENT_FIGURES` | The same KPI and year appear with values >5% apart on different pages |
| `SCOPE_SUM_MISMATCH` · `MISSING_CORE_GHG_DATA` | The total doesn't add up / no Scope 1 or 2 found |

A flag is a reason to look closer, not a verdict.

## Evaluation

**Data.** 38 public sustainability, integrated and TSRS reports (20 Turkish-language, 18 English;
energy, airlines, automotive, banking, cement, telecom, retail, tech and more). 411 KPI values and
102 targets were labelled by hand from the PDFs, with page numbers. Only values printed in the
report were labelled, never computed totals. The PDFs are not redistributed: each gold file stores
the URL and SHA-256 (see [`docs/gold_format.md`](docs/gold_format.md)).

**Protocol.**
1. 25 reports were split deterministically into dev and test halves. Rules were tuned only on dev errors.
2. v1 on the untouched test half: **22% recall / 38% precision.** The rules had overfit badly.
3. All 25 reports then became the development set, and 13 *new* reports were labelled separately as a
   hold-out set. Nobody looked at their errors before the single run.
4. v2 (git tag `rules-v2`) on the hold-out: **49% recall / 72% precision.**

| Set | Docs | Labels | KPI recall | KPI precision | Reporting-year values | Target recall | Target precision |
|---|---|---|---|---|---|---|---|
| Dev (25, tuned on) | 25 | 264 | 0.58 | 0.79 | 0.58 | 0.68 | 0.43 |
| **Hold-out (13, run once)** | 13 | 147 | **0.49** | **0.72** | 0.50 | 0.58 | 0.44 |
| Hold-out, Turkish only | 5 | 73 | 0.51 | 0.73 | | | |
| Hold-out, English only | 8 | 74 | 0.47 | 0.71 | | | |
| Hold-out, Scope 1/2/3 only | 13 | 80 | 0.63 | 0.78 | | | |

A value counts as correct within ±1% after unit conversion. Speed is about 2.7 s per report on a
laptop CPU, with no API calls.

**Synthetic benchmark** (sanity check, not the headline): 200 generated TR/EN PDFs with planted
problems give 100% KPI accuracy and 100% flag precision and recall. This only shows the logic
is wired correctly; real reports are much harder, as the table above shows.

```bash
greenradar eval --gold data/eval/gold_holdout --reports <pdf dir>   # real reports
greenradar bench -n 200                                             # synthetic
```

## Where it fails, and what I learned

Of the hold-out errors, **63% are misses** (no value found), **35% are wrong values** and 3% are
unit-scale errors. The main causes:

1. **Layout, not language.** Turkish and English score about the same. The hard part is visual:
   tables split across two columns, row labels that wrap to three lines, country-by-country tables
   where the total is the 12th column, and values printed inside infographics.
2. **"Total" means different things.** Scope 1+2 in one report, 1+2+3 in another, and "net of
   offsets" in a third. Total GHG is the weakest metric (21% recall on hold-out).
3. **Units are ambiguous.** `mtCO2e` means *metric tons* in US reports, while `MtCO2e` means
   *megatonnes*. Footnote markers glued to numbers (`180,5381` is 180,538 with footnote 1) look
   like decimals.
4. **Overfitting is easy to miss.** The first rule set looked like 70% on the reports I tuned it on
   and was 22% on new ones. Keeping a hold-out set was the most useful decision in the project.

The next step is the LLM pass (`--llm anthropic`): rules handle clean tables cheaply, and the
model reads the messy pages under the grounding check. The provider layer and its tests are
ready, but it has **not** been measured yet because no API key was available while building.

## Architecture

```mermaid
flowchart LR
  PDF[PDF] --> L[pdf.py<br/>visual lines + word boxes<br/>native reading order]
  L --> K[kpi_rules.py<br/>labels, x-aligned year columns,<br/>units, prose values]
  L --> T[targets.py<br/>reduction / net zero / neutral / RE]
  L --> R[rag/ hybrid BM25 + char-ngram]
  R --> LLM[llm/ Claude or Mock<br/>grounded: value must be on cited page]
  K --> M{merge}
  LLM -.optional.-> M
  T --> C[checks.py<br/>11 checks + risk score]
  M --> C
  C --> API[FastAPI] & UI[Streamlit TR/EN] & CLI[CLI]
```

## Quickstart

```bash
pip install -e ".[all]"
greenradar analyze report.pdf                 # rule-based, no key needed
greenradar ask report.pdf "Net sıfır hedef yılı nedir?"
streamlit run app/streamlit_app.py            # demo; ?sample=3&lang=en loads a sample
uvicorn greenradar.api:app                    # POST /analyze, POST /ask, GET /health
pytest -q                                     # 56 tests, no API key required

# Docker (demo on :8501, API target on :8000) — see docs/deploy.md
docker build -t greenradar . && docker run -p 8501:8501 greenradar

# optional: Claude (default model claude-opus-5-5)
export ANTHROPIC_API_KEY=...                  # GREENRADAR_LLM=anthropic|mock|none
greenradar analyze report.pdf --llm anthropic
```

## Project layout

```
src/greenradar/
  pdf.py            PDF -> pages (visual lines, word boxes, native text)
  extract/          numbers.py (TR/EN numbers, units) · kpi_rules.py · targets.py
  checks.py         greenwashing checks + risk score (TR/EN texts)
  llm/              provider protocol, Claude provider, mock, grounded extractor, RAG Q&A
  rag/              hybrid retriever
  evaluation.py     gold-label evaluation, dev/test split, synthetic benchmark
  api.py · cli.py · synthetic.py
app/streamlit_app.py
data/eval/          gold labels (no PDFs), index files
results/            evaluation outputs + HISTORY.md
```

## Design decisions

- **Rules first, LLM second.** Rules are free, fast, deterministic and testable in CI. The LLM is
  an optional layer that has to show the page its number came from.
- **Lexical retrieval instead of an embedding model.** Character n-grams handle Turkish suffixes
  (`emisyonlarımızı` ≈ `emisyon`) without a stemmer, and BM25 matches exact KPI terms. Nothing to
  download, so CI stays fast.
- **Explainable flags.** Each flag states the rule, the numbers and the pages, and every check has
  a Turkish and an English text.

---

### Türkçe özet
Greenwashing Radar, sürdürülebilirlik raporlarındaki (PDF, Türkçe/İngilizce) Kapsam 1/2/3, enerji,
su ve atık göstergelerini ve iklim hedeflerini çıkarır, sonra iddiaları raporun kendi verisiyle
karşılaştırır. Geliştirme sırasında hiç görülmemiş 13 gerçek raporda (147 elle etiketlenmiş değer)
değerlerin %49'unu buluyor ve verdiği değerlerin %72'si doğru (Kapsam 1/2/3'te %63 / %78). İlk
sürüm görülmemiş raporlarda %22 / %38'de kalmıştı; bu süreç [değerlendirme kaydında](results/HISTORY.md)
açıkça duruyor.

## License
MIT. Report PDFs belong to their publishers and are not included.
