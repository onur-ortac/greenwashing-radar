# Gold label format (evaluation set)

One JSON file per report in `data/eval/gold/<id>.json`. PDFs are NOT committed
(copyright); `scripts/fetch_reports.py` downloads them from the publisher and checks `sha256`.

```json
{
  "id": "acme-2023",
  "company": "Acme A.Ş.",
  "country": "TR",
  "sector": "manufacturing",
  "language": "tr",
  "report_year": 2023,
  "url": "https://.../acme_2023_surdurulebilirlik.pdf",
  "sha256": "<hex of the downloaded file>",
  "pages": 120,
  "kpis": [
    {"metric": "scope1", "year": 2023, "value": 123456.0, "unit": "tCO2e", "page": 87,
     "as_printed": "123.456 ton CO2e", "note": ""}
  ],
  "targets": [
    {"type": "reduction", "scopes": ["scope1", "scope2"], "target_pct": 50,
     "base_year": 2019, "target_year": 2030, "intensity": false, "page": 14}
  ],
  "labeler": "who or what transcribed the values, and how they were checked"
}
```

Rules
- `metric` is one of: scope1, scope2_location, scope2_market, scope2 (when the report does
  not specify), scope3, total_ghg, energy, renewable_share, water_withdrawal,
  water_consumption, waste.
- `value` is converted to the canonical unit: tCO2e for emissions, MWh for energy
  (1 GJ = 0.27778 MWh), m3 for water (1 megalitre = 1000 m3), t for waste, % for renewable share.
- Label the report-year value and, where the same table shows them, the previous years too
  (one entry per year). Skip anything you cannot find in a table or clear sentence.
- `page` is the 1-based PDF page index (not the printed page number).
- Targets: the company's stated climate targets as written in the report.
