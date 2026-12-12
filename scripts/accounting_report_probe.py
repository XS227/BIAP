#!/usr/bin/env python3
"""Run one version of the accounting code on given files and print what it did (JSON). Used for before/after comparisons.
Usage: python accounting_report_probe.py <analysis dir of that version> <file>..."""
import hashlib
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from global_markets.accounting import docextract  # noqa: E402
from global_markets.accounting.ledger import Ledger  # noqa: E402

FIELDS = ("invoiceId", "issueDate", "currency", "supplier.name", "supplier.orgNumber", "supplier.country", "totals.net", "totals.vat", "totals.gross")


def get(d, path):
    for p in path.split("."):
        d = (d or {}).get(p)
    return d


out = {}
for f in sys.argv[2:]:
    path = Path(f)
    try:
        merged = docextract.extract(path.name, path.read_bytes())
        if not merged["sourcesPresent"]:
            out[path.name] = {"status": "nothing extracted", "proposal": False}
            continue
        inv = merged["invoice"]
        with tempfile.TemporaryDirectory() as tmp:
            led = Ledger(Path(tmp), "report")
            d = led.register_document("report", hashlib.sha256(path.read_bytes()).hexdigest(), merged, merged["sourcesPresent"])
            r = {k: get(inv, k) for k in FIELDS}
            r.update(lineText=inv.get("lineText"), status=d["status"], proposal=bool(d["entries"]),
                     errors=sorted({(i.get("field") or i["code"]) if i["code"] == "missing_field" else i["code"] for i in d["validation"]["issues"] if i["severity"] == "error"}),
                     lines=[[x["kind"], x["account"], x["amount"]] for x in d["entries"][-1]["lines"]] if d["entries"] else [])
            led.close()
        out[path.name] = r
    except Exception as exc:
        out[path.name] = {"status": f"error: {type(exc).__name__}: {exc}"[:200], "proposal": False}
print(json.dumps(out))
