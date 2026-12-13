# Greenwashing Radar: real-report evaluation set

25 public sustainability / integrated / ESG reports (15 Turkish BIST companies, 10 English global companies) with hand-labelled gold KPIs and climate targets.
Total: 264 KPI labels, 66 target labels.

Layout
- `reports/<id>.pdf`: downloaded report (NOT for git: copyright; re-fetch from `index.csv` url and check sha256)
- `gold/<id>.json`: labels in the format of `docs/gold_format.md` (+ optional `notes`, target `text`)
- `index.csv`: id, company, country, sector, language, year, url, sha256, pages
- `sources.tsv`: raw source list used to build index.csv
- `tools/`: index.py (rebuild index), save.py (write a gold file), check.py (verifies every KPI's printed value really appears on the cited PDF page)

Labelling rules
- Values transcribed from report tables or explicit sentences only, with the 1-based PDF page index. Nothing estimated or summed by the labeller.
- Only unit conversions required by gold_format.md were applied (GJ/TJ to MWh x0.27778, ML or thousand m3 to m3, kt/Mt to t, US gallons to m3); each is stated in `note`.
- Where a report gives only components (e.g. hazardous + non-hazardous waste) the total is skipped.
- `check.py` result at delivery: 0 issues (every as_printed number found on its cited page).

Deliberately hard cases kept in the set: offsets netted into "total" (heinekenmy), intensity-only disclosure (brisa-2022), baseline shift between reports of the same company (tofas-2021 vs tofas-2024), mislabelled market/location rows (brisa-2024), inconsistent totals inside one report (cci-2024), footnote digits glued to numbers (videndum), two parallel emission tables (microsoftfacts), summary reports with targets but no absolute data (arcelik-2022-trsum, enerjisauretim-2023-tr, microsoft-2025-en).

Dropped: ViaCon emissions report (cells clipped inside the PDF, values unreadable). Not reachable from the cloud sandbox: Şişecam, Anadolu Efes, Ford Otosan, Tesco, Maersk, Nestlé (bot protection or blocked host).

| id | company | lang | sector | year | pages | KPIs | targets | why it is interesting |
|---|---|---|---|---|---|---|---|---|
| aksaenerji-2023-tr | Aksa Enerji Üretim A.Ş. | tr | energy | 2023 | 116 | 11 | 0 | Energy table on p81 is electricity consumption only (Toplam 588.680,6 MWh in 2023), not total energy, so not l |
| apple-2024-en | Apple Inc. | en | technology | 2023 | 113 | 12 | 3 | Scope 1 identical (55,200) for FY2021-2023 as printed. Carbon neutrality for corporate emissions relies on ret |
| arcelik-2022-trsum | Arçelik A.Ş. | tr | manufacturing | 2022 | 49 | 2 | 4 | Executive summary (49 pages): targets and progress percentages only; absolute emission figures are in the full |
| aygaz-2024-tr | Aygaz A.Ş. | tr | energy | 2024 | 25 | 10 | 2 | Also targets: process hazardous waste -50% vs 2017 by 2030; clean water consumption -25% vs 2023 by 2030 (p14) |
| brisa-2022-tr | Brisa Bridgestone Sabancı Lastik A.Ş. | tr | manufacturing | 2022 | 88 | 4 | 3 | Scope 1/2 emissions are disclosed ONLY as intensity indices (2012=100 / 2018=100), no absolute tCO2e (p59) - g |
| brisa-2024-tr | Brisa Bridgestone Sabancı Lastik A.Ş. | tr | manufacturing | 2024 | 54 | 8 | 3 |  |
| cci-2024-tr | Coca-Cola İçecek A.Ş. | tr | food_beverage | 2024 | 340 | 6 | 3 | 340-page integrated annual report; group KPIs only in multi-country annex tables (p308-309). Scope 1 group tot |
| enerjisa-2024-tr | Enerjisa Enerji A.Ş. | tr | utilities | 2024 | 186 | 21 | 3 |  |
| enerjisauretim-2023-tr | Enerjisa Üretim Santralleri A.Ş. | tr | energy | 2023 | 19 | 1 | 3 | 19-page summary edition: targets stated, but no current-year scope 1/2 absolute figures in the document. |
| enka-2023-tr | ENKA İnşaat ve Sanayi A.Ş. | tr | construction | 2023 | 106 | 13 | 1 | Two side-by-side tables on p95 (intensity by project vs group absolute) - column interleaving trap. Project-le |
| heinekenmy-2023-en | Heineken Malaysia Berhad | en | food_beverage | 2023 | 54 | 16 | 3 | Strong greenwashing test case: headline 'total GHG' (7,685 t, -65% since 2018) is net of a 100% scope 2 offset |
| hm-2023-en | H&M Group | en | retail | 2023 | 90 | 14 | 4 | Emissions table columns: 2019 baseline, 2021, 2022, 2023; energy columns 2020-2023 on the same page (column-ye |
| holcim-2023-en | Holcim Ltd | en | cement | 2023 | 92 | 15 | 6 | Emissions printed in whole Mt (coarse rounding). Rich mix of intensity vs absolute targets. |
| microsoft-2025-en | Microsoft Corporation | en | technology | 2024 | 90 | 0 | 4 | Narrative report: absolute emission tables are in the companion data fact sheet (microsoftfacts-2025-en). Repo |
| microsoftfacts-2025-en | Microsoft Corporation | en | technology | 2024 | 25 | 20 | 0 | Data fact sheet only; climate targets (carbon negative 2030 etc.) are in the companion full report (microsoft- |
| migros-2020-tr | Migros Ticaret A.Ş. | tr | retail | 2020 | 146 | 13 | 2 | All emission targets are intensity-based (kg CO2e per m2 sales area per day); scope coverage of the intensity  |
| sabanci-2023-tr | Hacı Ömer Sabancı Holding A.Ş. | tr | conglomerate | 2023 | 247 | 12 | 4 | Holding-level KPI table with 2030/2050 target columns next to actuals (column trap). Emissions in Mt with 2 de |
| siemens-2023-en | Siemens AG | en | industrials | 2023 | 158 | 11 | 7 | Siemens defines Net Zero as 90% reduction + compensation of residual (p59 footnote). Energy and waste are show |
| siemensenergy-2023-en | Siemens Energy AG | en | energy_equipment | 2023 | 105 | 10 | 4 | Scope 1 and 2 are only reported combined in the KPI table (p3). The net-zero 2050 snippet on p2 is partial; ve |
| thy-2023-tr | Türk Hava Yolları A.O. | tr | airlines | 2023 | 218 | 21 | 1 | Only long-term 2050 carbon-neutral pledge; no quantified interim absolute target found. Total emissions grew 5 |
| tofas-2021-tr | Tofaş Türk Otomobil Fabrikası A.Ş. | tr | automotive | 2021 | 56 | 4 | 2 | Same 2030 -50% S1+2 target is stated with base year 2019 here but base year 2021 in tofas-2024-tr (p24): basel |
| tofas-2024-tr | Tofaş Türk Otomobil Fabrikası A.Ş. | tr | automotive | 2024 | 27 | 4 | 2 |  |
| turktelekom-2023-tr | Türk Telekomünikasyon A.Ş. | tr | telecom | 2023 | 207 | 17 | 2 | Scope 2 for 2020-2022 restated (T&D losses moved to scope 3). Same emissions table repeated on p93. Water prin |
| videndum-2023-en | Videndum plc | en | media_equipment | 2023 | 1 | 15 | 0 | Single-page ESG data extract. Footnote markers glued to numbers (180,5381 = 180,538 + footnote 1) are a parser |
| wellsfargo-2025-en | Wells Fargo & Company | en | banking | 2025 | 6 | 4 | 0 | Assured GHG statement (6 pages). States EACs and carbon credits 'sufficient to cover its total Scope 1 and Sco |
