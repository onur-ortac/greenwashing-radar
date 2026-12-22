# Greenwashing Radar: real-report evaluation set

54 public sustainability, integrated and ESG reports with page-referenced KPIs and climate targets.

| Set | Reports | KPI labels | Target labels | Use |
|---|---|---|---|---|
| Development (`gold/`) | 41 | 558 | 93 | rules are tuned on it |
| Hold-out (`gold_holdout/`) | 13 | 147 | 36 | evaluation only, never tuned on |

Layout
- `gold/<id>.json`, `gold_holdout/<id>.json`: labels in the format of [`docs/gold_format.md`](../../docs/gold_format.md)
- `index.csv`, `index_holdout.csv`: id, company, country, sector, language, year, url, sha256, pages
- The PDFs are copyrighted and not included. `scripts/fetch_reports.py` downloads them and checks the SHA-256.

How the labels were made
- An AI assistant (Claude) transcribed the values from report tables or explicit sentences, with the 1-based PDF page index. **They have not been verified by a human yet.**
- Nothing was estimated or summed. Where a report gives only components (e.g. hazardous + non-hazardous waste), the total is skipped.
- Only the unit conversions in `gold_format.md` were applied; each is stated in `note`.
- `scripts/check_gold.py` confirms that every printed number occurs on the page it cites (0 of 705 missing). It cannot tell whether the right row, year or metric was chosen.

Deliberately hard cases kept in the set: offsets netted into the total (heinekenmy), intensity-only disclosure (brisa-2022), a baseline that differs between two reports of the same company (tofas-2021 and tofas-2024), different totals inside one report (cci-2024), footnote digits glued to numbers (videndum), two parallel emission tables (microsoftfacts), and summary reports with targets but no absolute data (arcelik-2022-trsum, enerjisauretim-2023-tr, microsoft-2025-en).

The notes describe what makes a document hard to parse. They are not judgements about the companies.

## Development set

| id | company | lang | sector | year | pages | KPIs | targets | note |
|---|---|---|---|---|---|---|---|---|
| aksaenerji-2023-tr | Aksa Enerji Üretim A.Ş. | tr | energy | 2023 | 116 | 11 | 0 | Energy table on p81 is electricity consumption only (Toplam 588.680,6 MWh in 2023), not total energy, so not … |
| arcelik-2022-trsum | Arçelik A.Ş. | tr | manufacturing | 2022 | 49 | 2 | 4 | Executive summary (49 pages): targets and progress percentages only; absolute emission figures are in the … |
| cci-2024-tr | Coca-Cola İçecek A.Ş. | tr | food_beverage | 2024 | 340 | 6 | 3 | 340-page integrated annual report; group KPIs only in multi-country annex tables (p308-309). Scope 1 group … |
| enerjisa-2024-tr | Enerjisa Enerji A.Ş. | tr | utilities | 2024 | 186 | 21 | 3 |  |
| enerjisauretim-2023-tr | Enerjisa Üretim Santralleri A.Ş. | tr | energy | 2023 | 19 | 1 | 3 | 19-page summary edition: targets stated, but no current-year scope 1/2 absolute figures in the document. |
| migros-2020-tr | Migros Ticaret A.Ş. | tr | retail | 2020 | 146 | 13 | 2 | All emission targets are intensity-based (kg CO2e per m2 sales area per day); scope coverage of the intensity … |
| tofas-2021-tr | Tofaş Türk Otomobil Fabrikası A.Ş. | tr | automotive | 2021 | 56 | 4 | 2 | Same 2030 -50% S1+2 target is stated with base year 2019 here but base year 2021 in tofas-2024-tr (p24) … |
| tofas-2024-tr | Tofaş Türk Otomobil Fabrikası A.Ş. | tr | automotive | 2024 | 27 | 4 | 2 |  |
| turktelekom-2023-tr | Türk Telekomünikasyon A.Ş. | tr | telecom | 2023 | 207 | 17 | 2 | Scope 2 for 2020-2022 restated (T&D losses moved to scope 3). Same emissions table repeated on p93. Water … |
| sabanci-2023-tr | Hacı Ömer Sabancı Holding A.Ş. | tr | conglomerate | 2023 | 247 | 12 | 4 | Holding-level KPI table with 2030/2050 target columns next to actuals (column trap). Emissions in Mt with 2 … |
| enka-2023-tr | ENKA İnşaat ve Sanayi A.Ş. | tr | construction | 2023 | 106 | 13 | 1 | Two side-by-side tables on p95 (intensity by project vs group absolute) - column interleaving trap. … |
| aygaz-2024-tr | Aygaz A.Ş. | tr | energy | 2024 | 25 | 10 | 2 | Also targets: process hazardous waste -50% vs 2017 by 2030; clean water consumption -25% vs 2023 by 2030 … |
| brisa-2022-tr | Brisa Bridgestone Sabancı Lastik A.Ş. | tr | manufacturing | 2022 | 88 | 4 | 3 | Scope 1/2 emissions are disclosed ONLY as intensity indices (2012=100 / 2018=100), no absolute tCO2e (p59) … |
| brisa-2024-tr | Brisa Bridgestone Sabancı Lastik A.Ş. | tr | manufacturing | 2024 | 54 | 8 | 3 |  |
| thy-2023-tr | Türk Hava Yolları A.O. | tr | airlines | 2023 | 218 | 21 | 1 | Only long-term 2050 carbon-neutral pledge; no quantified interim absolute target found. Total emissions grew … |
| siemens-2023-en | Siemens AG | en | industrials | 2023 | 158 | 11 | 7 | Siemens defines Net Zero as 90% reduction + compensation of residual (p59 footnote). Energy and waste are … |
| siemensenergy-2023-en | Siemens Energy AG | en | energy_equipment | 2023 | 105 | 10 | 4 | Scope 1 and 2 are only reported combined in the KPI table (p3). The net-zero 2050 snippet on p2 is partial … |
| microsoft-2025-en | Microsoft Corporation | en | technology | 2025 | 90 | 0 | 4 | Narrative report: absolute emission tables are in the companion data fact sheet (microsoftfacts-2025-en). … |
| microsoftfacts-2025-en | Microsoft Corporation | en | technology | 2025 | 25 | 20 | 0 | Data fact sheet only; climate targets (carbon negative 2030 etc.) are in the companion full report … |
| videndum-2023-en | Videndum plc | en | media_equipment | 2023 | 1 | 15 | 0 | Single-page ESG data extract. Footnote markers glued to numbers (180,5381 = 180,538 + footnote 1) are a … |
| wellsfargo-2025-en | Wells Fargo & Company | en | banking | 2025 | 6 | 4 | 0 | Assured GHG statement (6 pages). States EACs and carbon credits 'sufficient to cover its total Scope 1 and … |
| apple-2024-en | Apple Inc. | en | technology | 2024 | 113 | 12 | 3 | Scope 1 identical (55,200) for FY2021-2023 as printed. Carbon neutrality for corporate emissions relies on … |
| holcim-2023-en | Holcim Ltd | en | cement | 2023 | 92 | 15 | 6 | Emissions printed in whole Mt (coarse rounding). Rich mix of intensity vs absolute targets. |
| heinekenmy-2023-en | Heineken Malaysia Berhad | en | food_beverage | 2023 | 54 | 16 | 3 | Headline 'total GHG' (7,685 t, -65% since 2018) is net of a 100% scope 2 offset via green tariff … |
| hm-2023-en | H&M Group | en | retail | 2023 | 90 | 14 | 4 | Emissions table columns: 2019 baseline, 2021, 2022, 2023; energy columns 2020-2023 on the same page … |
| turkcell-2024-tr | Turkcell İletişim Hizmetleri A.Ş. | tr | telecom | 2024 | 191 | 13 | 5 | 4-column magazine layout (pdftotext interleaves columns), emissions given only in running text with ISO 14064 … |
| cimsa-2024-tr | Çimsa Çimento Sanayi ve Ticaret A.Ş. | tr | cement | 2024 | 176 | 18 | 3 | TSRS-style integrated report. Scope 1 and 3 in the annex are in million tonnes with decimal comma (4,75) … |
| akcansa-2023-tr | Akçansa Çimento Sanayi ve Ticaret A.Ş. | tr | cement | 2023 | 195 | 21 | 1 | 195-page integrated annual report with a two-table-per-page performance annex (p168-169) where columns of two … |
| kalekim-2023-tr | Kalekim Kimyevi Maddeler Sanayi ve Ticaret A.Ş. | tr | chemicals | 2023 | 74 | 18 | 1 | two-column performance table where left and right tables interleave line by line in text extraction (e.g. … |
| oyakcimento-2023-tr | OYAK Çimento Fabrikaları A.Ş. | tr | cement | 2023 | 45 | 7 | 2 | graphic-heavy integrated report; scope figures sit in a chart side-panel next to an unlabelled bar chart (7,9 … |
| emlakkatilim-2023-tr | Türkiye Emlak Katılım Bankası A.Ş. | tr | banking | 2023 | 75 | 6 | 0 | small bank. Scope 2 row ('Dolaylı CO2 Emisyonları') is printed as '-' although 5.4 GWh of grid electricity is … |
| tupras-2022-tr | Türkiye Petrol Rafinerileri A.Ş. (Tüpraş) | tr | oil_refining | 2022 | 105 | 30 | 4 | two unrelated five-year tables side by side on each annex page (operational/economic left, environmental … |
| garanti-2023-tr | Türkiye Garanti Bankası A.Ş. (Garanti BBVA) | tr | banking | 2023 | 8 | 42 | 0 | 8-page performance-indicator annex (EK 3) of the integrated annual report: dense multi-year tables, no … |
| anadoluefes-2023-tr | Anadolu Efes Biracılık ve Malt Sanayii A.Ş. | tr | beverages | 2023 | 132 | 24 | 1 | annex tables (p103-104) side by side; 2022 scope 1/2 differ between the KPI summary (p87: 216.351 / 137.338) … |
| sisecam-2025-tr | Türkiye Şişe ve Cam Fabrikaları A.Ş. (Şişecam) | tr | glass_chemicals | 2025 | 62 | 12 | 1 | TSRS (Turkish ISSB) report. Group tables have 2024 and 2025 group columns followed by seven business-segment … |
| sasa-2025-tr | SASA Polyester Sanayi A.Ş. | tr | chemicals | 2025 | 62 | 14 | 2 | emissions table with per-site rows and a 2024/2025 x (Scope 1, Scope 2, Total) column block whose header is … |
| turkiyesigorta-2025-tr | Türkiye Sigorta A.Ş. | tr | insurance | 2025 | 40 | 18 | 1 | insurer TSRS report. Scope 3 jumps from 4.659 to 309.598 tCO2e because financed emissions were added in 2025 … |
| storaenso-2023-en | Stora Enso Oyj | en | forest_products | 2023 | 212 | 31 | 3 | 212-page annual report; emissions in million tonnes with 2 decimals; Scope 2 row label has glued footnote … |
| demisas-2024-tr | Demisaş Döküm Emaye Mamülleri Sanayi A.Ş. | tr | metals | 2024 | 22 | 7 | 0 | small first-year TSRS report (22 pages). Emission unit column says 'MtonCO2e' for values that are tonnes … |
| kocmetalurji-2025-tr | Koç Metalurji A.Ş. | tr | steel | 2025 | 49 | 8 | 0 | TSRS steel report where scope 1 and scope 2 are printed ONLY per site (Genel Merkez / Hatay-Payas / Osmaniye) … |
| holmen-2023-en | Holmen AB | en | forest_products | 2023 | 120 | 25 | 3 | Swedish forest company; values in '000 tonnes with space thousands separators elsewhere (1 676); five-year … |

## Hold-out set

| id | company | lang | sector | year | pages | KPIs | targets | note |
|---|---|---|---|---|---|---|---|---|
| koc-2023-tr | Koç Holding A.Ş. (Koç Grubu) | tr | conglomerate | 2023 | 129 | 14 | 3 |  |
| otokar-2023-tr | Otokar Otomotiv ve Savunma Sanayi A.Ş. | tr | automotive | 2023 | 84 | 6 | 1 | GHG emissions are described (Scope 1-2-3 verified by BSI, base year 2021) but no emission figures are printed … |
| ulker-2024-tr | Ülker Bisküvi Sanayi A.Ş. | tr | food_beverage | 2024 | 176 | 24 | 4 | many boundaries (Türkiye factories, raw-material factories, overseas factories, consolidated). Gold uses the … |
| zorlugrup-2023-tr | Zorlu Holding A.Ş. (Zorlu Grubu) | tr | conglomerate | 2023 | 282 | 0 | 1 | Hard case / negative control: holding-company annual report (faaliyet raporu). No group-level environmental … |
| tekfen-2023-tr | Tekfen Holding A.Ş. | tr | construction | 2023 | 91 | 29 | 3 | Hard cases: (1) water reported in megalitres with Turkish thousands separator (120.319 ML = 120,319,000 m3) … |
| petkim-2023-en | Petkim Petrokimya Holding A.Ş. | en | chemicals | 2023 | 167 | 13 | 2 | Data tables repeated on p44 and p143-144. Renewable energy consumption printed as 0 MWh while 'Electricity … |
| erdemir-2023-en | Ereğli Demir ve Çelik Fabrikaları T.A.Ş. | en | steel | 2023 | 146 | 0 | 3 | Integrated annual report of a Turkish steelmaker in English: ambitious net-zero roadmap but no absolute GHG … |
| pegasus-2023-en | Pegasus Hava Taşımacılığı A.Ş. | en | airlines | 2023 | 103 | 9 | 2 | Bilingual layout (Turkish section headers, English body). Energy totals differ between p65 (41,853,908.99 GJ … |
| novonordisk-2024-en | Novo Nordisk A/S | en | pharma | 2024 | 16 | 8 | 3 |  |
| danone-2022-en | Danone S.A. | en | food_beverage | 2022 | 31 | 1 | 3 | 31-page integrated summary: targets and percentages only, no absolute emissions/energy/water figures (all in … |
| vestas-2022-en | Vestas Wind Systems A/S | en | energy_equipment | 2022 | 95 | 16 | 3 |  |
| nokia-2023-en | Nokia Oyj | en | telecom_equipment | 2023 | 128 | 18 | 4 | Numbers use space as thousands separator (e.g. 35 409 500). Report itself says SBT emissions are back at 2019 … |
| bt-2024-en | BT Group plc | en | telecom | 2024 | 23 | 9 | 4 |  |
