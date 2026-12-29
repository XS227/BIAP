#!/usr/bin/env python3
"""Writes mobile-global/tests/fixtures/results.json: for each of the nine modules the fixture rows (docs/smb/samples for risk and kpi, docs/smb/templates for the rest)
and the server's calculation result. The mobile test then checks the CHARTS against values it computes itself from the raw CSV files. usage: dump_fixture_results.py"""
import json, sys
from pathlib import Path
repo = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(repo / "analysis"))
from global_markets.smb import importer, modules   # noqa: E402
out = {}
for m in ("risk", "kpi", "campaign", "pricing", "unit_economics", "journey", "behavior", "voc", "governance"):
    src = repo / "docs" / "smb" / ("samples" if m in ("risk", "kpi") else "templates") / f"{m}.csv"
    parsed = importer.from_csv(m, src.read_bytes())
    out[m] = {"file": str(src.relative_to(repo)), "rows": parsed["rows"], "result": modules.compute(m, parsed["rows"])}
(repo / "mobile-global/tests/fixtures/results.json").write_text(json.dumps(out, indent=1, default=str))
print("ok", list(out))
