---
title: Greenwashing Radar
emoji: 🌿
colorFrom: green
colorTo: gray
sdk: docker
app_port: 8501
pinned: false
license: mit
short_description: Check sustainability-report claims against their own numbers
---

# Greenwashing Radar (demo)

Upload a Turkish or English sustainability report (PDF), or pick a generated sample.
The radar extracts emissions, energy and water KPIs, reads the climate targets and
flags claims that the report's own numbers don't support.

Runs rule-based by default. Add `ANTHROPIC_API_KEY` as a Space secret to enable the
Claude-assisted extraction and Q&A.

Source: https://github.com/onur-ortac/greenwashing-radar
