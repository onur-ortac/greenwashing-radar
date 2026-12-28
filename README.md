# 🌿 Greenwashing Radar

[![CI](https://github.com/onur-ortac/greenwashing-radar/actions/workflows/ci.yml/badge.svg)](https://github.com/onur-ortac/greenwashing-radar/actions/workflows/ci.yml)
![python](https://img.shields.io/badge/python-3.10%2B-blue) ![license](https://img.shields.io/badge/license-MIT-green)

**Reads a company's sustainability report (PDF, Turkish or English) and flags climate claims that
its own numbers do not support, with the pages to check.**

![Recall and precision of three rule versions on tuned-on and unseen reports](docs/img/eval_progress.png)

- **Result:** on 13 reports never used for tuning, it finds **53%** of the 147 labelled values, and
  **66%** of the values it outputs are correct. For Scope 1/2/3 emissions: 64% and 73%.
- **Main finding:** the first rule set scored 70% recall on the reports it was tuned on and 22% on
  new ones. Keeping unseen reports aside is what exposed it.
- **Status:** the labels were made by an AI assistant and are not yet human-checked, so the scores
  are provisional ([details](#evaluation)).

[Quickstart](#quickstart) · [How it works](#what-it-does) · [Evaluation](#evaluation) · [Where it fails](#where-it-fails-and-what-i-learned) · [Türkçe özet](#türkçe-özet)

<sub>v1's unseen set was 13 other reports, which later joined the tuning set. v2 and v3 share one
hold-out set. All runs are in the [evaluation log](results/HISTORY.md).</sub>

## Why

Turkey's sustainability reporting standards (TSRS, aligned with IFRS S1/S2) became mandatory
for large companies in 2024, and many of the reports are published only in Turkish. Reading a 200-page report to check whether "-50% by 2030" fits the company's
own emission table takes an analyst hours.

Greenwashing Radar does the first pass automatically and points the analyst to the pages that need a human look.

## What it does

![Demo on a generated sample report](docs/img/demo_en.png)

| Step | How |
|---|---|
| **Read the PDF** | PyMuPDF. Visual lines are rebuilt from word coordinates so a table row stays one row; prose keeps reading order, so two-column layouts work. |
| **Extract KPIs** | Scope 1, Scope 2 (market/location), Scope 3, total GHG, energy, renewable share, water withdrawal/consumption, waste. Year columns are matched by **x-position** to the header. Number formats are handled for both locales (`1.234,5` vs `1,234.5`), and units are converted (tCO2e/kt/Mt, MWh/GJ/TJ/"million GJ", m³/ML, "bin ton"). |
| **Extract targets** | Reduction %, base year, target year, scopes, intensity vs absolute, net zero, carbon neutral, renewable %. Handles Turkish word order ("2030 yılına kadar 2019 yılına göre %42 azaltmayı…"). National pledges ("Türkiye'nin 2053 net sıfır hedefi") are excluded. |
| **Check claims** | 11 checks that explain themselves (below), each with the pages to read, plus a 0–100 risk score. |
| **Ask the report** | Hybrid retrieval (BM25 + character n-gram TF-IDF, fused with RRF) returns the cited passages. With Claude enabled, you also get a written answer with page citations. An [optional HNSW retriever](#optional-dense-search-with-hnsw) adds multilingual embeddings. |
| **Optional Claude pass** | Two calls per report over one prompt-cached block of excerpts (the pages the rules read, plus retrieved passages). **Verify:** Claude confirms, corrects or rejects each rule value against its page. **Extract:** it adds values and targets the rules missed, *as printed*. Code converts the units and **drops any value or correction that does not literally appear on the cited page**, so a made-up number cannot get in. |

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

**Data.** 54 public sustainability, integrated and TSRS reports (34 Turkish-language, 20 English;
energy, airlines, automotive, banking, cement, steel, chemicals, telecom, retail, tech and more).
705 KPI values and 129 targets are labelled with page numbers. Only values printed in the report
were labelled, never computed totals. The PDFs are not redistributed: each gold file stores the
URL and SHA-256, and `scripts/fetch_reports.py` downloads them from the publishers
(see [`docs/gold_format.md`](docs/gold_format.md)).

**Who labelled it.** The labels were transcribed by an AI assistant (Claude) reading the PDFs, not
by a human annotator. `scripts/check_gold.py` confirms that all 705 printed numbers occur on the
page they cite; it cannot confirm that the right row, year or metric was picked. A human check of
the hold-out labels against the PDFs has not been done yet, so treat the scores as provisional.
It also means that a future Claude-based extractor would be scored against Claude-made labels,
so that comparison needs human-verified labels first.

**Protocol.**
1. 25 reports were split deterministically into dev and test halves. Rules were tuned only on dev errors.
2. v1 on the untouched test half: **22% recall / 38% precision.** The rules had overfit badly.
3. All 25 reports then became the development set, and 13 *new* reports were labelled separately as a
   hold-out set. v2 (`rules-v2`, commit [6d4eb28](https://github.com/onur-ortac/greenwashing-radar/commit/6d4eb28)) was run on it once: 49% / 72%.
4. Round 2 added 16 harder reports to the dev set (scored 32% recall before any tuning on them) and
   tuned until dev gains plateaued. v3 (`rules-v3`, commit [b9ee409](https://github.com/onur-ortac/greenwashing-radar/commit/b9ee409)) was run on the same hold-out a second time.
   No rule was changed after either hold-out run.

No hold-out *report* or reporting entity is in the dev set, but the groups overlap: Koç Holding and
Otokar (hold-out) belong to the same group as Tüpraş, Arçelik, Aygaz and Tofaş (dev), so their
reports may share some style. With 13 reports, differences of a few points are within noise.

| Set | Docs | Labels | KPI recall | KPI precision | Reporting-year values | Target recall | Target precision |
|---|---|---|---|---|---|---|---|
| Dev (41, tuned on) | 41 | 558 | 0.73 | 0.89 | 0.69 | 0.56 | 0.44 |
| **Hold-out, rules-v3** | 13 | 147 | **0.53** | **0.66** | 0.52 | 0.58 | 0.46 |
| Hold-out, rules-v2 (earlier run) | 13 | 147 | 0.49 | 0.72 | 0.50 | 0.58 | 0.44 |
| Hold-out v3, Turkish only | 5 | 73 | 0.59 | 0.69 | | | |
| Hold-out v3, English only | 8 | 74 | 0.47 | 0.61 | | | |
| Hold-out v3, Scope 1/2/3 only | 13 | 80 | 0.64 | 0.73 | | | |

v3 finds more values than v2 but is less precise on the unseen reports; F1 is about the same
(0.58 vs 0.59). Turkish reports improved, English ones lost precision.

A value counts as correct within ±1% after unit conversion. Speed is about 2.8 s per report on a
4-vCPU cloud VM, with no API calls.

**Synthetic benchmark** (sanity check, not the headline): 200 generated TR/EN PDFs with planted
problems give 100% KPI accuracy and 100% flag precision and recall. This only shows the logic
is wired correctly; real reports are much harder, as the table above shows.

```bash
python scripts/fetch_reports.py --index data/eval/index_holdout.csv --out data/reports_holdout
python scripts/check_gold.py --gold data/eval/gold_holdout --reports data/reports_holdout
greenradar eval --gold data/eval/gold_holdout --reports data/reports_holdout   # real reports
greenradar bench -n 200                                             # synthetic
```

## Where it fails, and what I learned

On the hold-out, v3 makes 69 errors on 147 labels: **28 misses** (no value found) and **41 wrong
values**. The main causes:

1. **Layout, not language.** The hard part is visual: two tables printed side by side whose rows
   interleave, tables with years as rows instead of columns, row labels that wrap onto the next
   line, country-by-country tables where the total is the 12th column, and values inside charts.
2. **More rules move errors around.** Round 2 cut hold-out misses from 47 to 28, but wrong values
   rose from 28 to 41. Each new layout rule also fires on layouts it was not written for.
3. **"Total" means different things.** Scope 1+2 in one report, 1+2+3 in another, and "net of
   offsets" in a third. Total GHG is still the weakest metric (29% recall on hold-out).
4. **Units are ambiguous.** `mtCO2e` means *metric tons* in US reports, while `MtCO2e` means
   *megatonnes*. "M GJ", "’000 tonnes", "milyon ton" and footnote markers glued to numbers
   (`180,5381` is 180,538 with footnote 1; a `202111` header is 2021 with footnote 11) all needed
   their own handling.
5. **Overfitting is easy to miss.** The first rule set looked like 70% on the reports I tuned it on
   and was 22% on new ones. Keeping a hold-out set was the most useful decision in the project.

The next step is a verifier, not more rules: the grounded LLM pass (`--llm anthropic`) can check
each table value against its page. The provider layer and its tests are ready, but it has **not**
been measured yet because no API key was available while building.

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
pytest -q                                     # 76 tests, no API key required

# Docker (demo on :8501, API target on :8000) — see docs/deploy.md
docker build -t greenradar . && docker run -p 8501:8501 greenradar

# optional: Claude (default model claude-opus-5-5)
ant auth login                                # or: export ANTHROPIC_API_KEY=...
greenradar analyze report.pdf --llm anthropic # GREENRADAR_LLM_MODE=verify|extract|both
greenradar cost --reports <pdf dir>           # estimate first: ~$0.21 per report, ~$8.5 for the 41 dev reports
scripts/eval_llm.sh data/reports               # rules vs rules+Claude on the dev set, with real token cost
```

## Optional: dense search with HNSW

`--retriever hnsw` fuses the default lexical ranking with multilingual embeddings
(`multilingual-e5-small`), searched in an index from my
[hnsw-from-scratch](https://github.com/onur-ortac/hnsw-from-scratch) project. It is off by default,
and the normal install does not include it.

```bash
pip install -e ".[hnsw]"      # adds PyTorch; the model is downloaded on first use
greenradar ask report.pdf "Kapsam 3 emisyonları ne kadar?" --retriever hnsw
export GREENRADAR_RETRIEVER=hnsw   # same switch for the API, the demo and the Claude pass
python scripts/eval_retrieval.py --reports data/reports --out results/retrieval_dev.json
```

Measured on the 41 **development** reports, without any Claude call (`results/retrieval_dev.json`).
The hold-out set was not used for this.

| | lexical (default) | hnsw |
|---|---|---|
| Right page in the top 5 (219 queries) | 72% | **82%** (27 gained, 5 lost) |
| Right page in the top 10 | 88% | 91% |
| Printed number is in the excerpts sent to Claude, for the 152 labels the rules got wrong or missed | 133 (88%) | 139 (91%) |
| Mean time to index a report (one thread each, 4 reports in parallel) | 0.6 s | 81 s |
| `greenradar ask` on a 363-passage report, whole command, 4 cores | 2.7 s | 37 s |

- **It helps questions, hardly extraction.** The rule-based extractor does not use retrieval at all.
  For the Claude pass, the default excerpts already hold most of the numbers the rules miss, and the
  6 extra ones are the net result of only 3 reports (2 better, 1 worse). Whether Claude would then
  read them correctly has not been measured.
- **The cost is the embedding model, not the index.** One report is a few hundred passages, so exact
  search would be just as good here. HNSW pays off with one index over many reports.
- The API and the demo keep the last 4 indexed reports in memory; the command line re-embeds on
  every call.
- The page labels are AI-made (see [Evaluation](#evaluation)), so these numbers are provisional too.

## Project layout

```
src/greenradar/
  pdf.py            PDF -> pages (visual lines, word boxes, native text)
  extract/          numbers.py (TR/EN numbers, units) · kpi_rules.py · targets.py
  checks.py         greenwashing checks + risk score (TR/EN texts)
  llm/              provider protocol, Claude provider, mock, grounded extractor, RAG Q&A
  rag/              lexical retriever (default), optional HNSW hybrid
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
  download, so CI stays fast. A later study in
  [hnsw-from-scratch](https://github.com/onur-ortac/hnsw-from-scratch) measured the cost of that
  choice: on 51 of these reports the right page is in the top 5 for 70% of queries with this
  retriever and 81% with multilingual embeddings (66% vs 69% on the hold-out, where a hybrid of
  both reached 76%, on only 58 queries). That hybrid is now available as an
  [option](#optional-dense-search-with-hnsw), off by default.
- **Explainable flags.** Each flag states the rule, the numbers and the pages, and every check has
  a Turkish and an English text.

---

### Türkçe özet
Greenwashing Radar, sürdürülebilirlik raporlarındaki (PDF, Türkçe/İngilizce) Kapsam 1/2/3, enerji,
su ve atık göstergelerini ve iklim hedeflerini çıkarır, sonra iddiaları raporun kendi verisiyle
karşılaştırır. Ayarda hiç kullanılmamış 13 gerçek raporda (147 etiketli değer) güncel
kurallar (rules-v3) değerlerin %53'ünü buluyor ve verdiği değerlerin %66'sı doğru (Kapsam 1/2/3'te
%64 / %73). 41 geliştirme raporunda bu oran %73 / %89; yeni raporlarda bu farkı beklemek gerekir. İlk
sürüm görülmemiş raporlarda %22 / %38'de kalmıştı; tüm süreç [değerlendirme kaydında](results/HISTORY.md)
açıkça duruyor. Etiketleri PDF'lerden bir yapay zeka asistanı (Claude) çıkardı; sayıların belirtilen
sayfada geçtiği otomatik olarak doğrulandı, insan kontrolü ise henüz yapılmadı.

## How this was built
I built this project with Claude (Claude Code) as a coding assistant. It wrote most of the code,
tests, labels and documentation under my direction. The early commit messages do not mark this
individually, so I state it here.

## License
The code in this repository is MIT. Report PDFs belong to their publishers and are not included.
PDF parsing uses [PyMuPDF](https://pymupdf.readthedocs.io/), which is licensed under AGPL-3.0 or a
commercial licence; if you distribute or host this software with it, check that you meet its terms.
