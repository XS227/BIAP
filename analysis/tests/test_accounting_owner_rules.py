"""Runs the hand-written cases of accounting_owner_cases.py. This file only computes ACTUAL values; it never writes expectations."""
import copy
import hashlib
import io
import tempfile
from pathlib import Path

import pytest

from accounting_owner_cases import CASES
from global_markets.accounting import advisor, coa, docextract, journal, ocr
from global_markets.accounting.ledger import Ledger, LedgerError

FIX = Path(__file__).parent / "fixtures" / "accounting"
NEEDS_OCR = {"file", "junk_layer"}


def _chart(inp):
    c = copy.deepcopy(coa.SAMPLE_CHART)
    if inp.get("inputVatAccount"):
        c["inputVatAccount"] = inp["inputVatAccount"]
        c["accounts"][inp["inputVatAccount"]] = {"name": "Tenant input VAT", "type": "liability"}
    for r in c["capitalisation"]:
        if inp.get("threshold") and r["from"]:
            r["threshold"] = inp["threshold"]
        if inp.get("unverified"):
            r["verified"] = False
    c["vatCodes"].update(inp.get("add") or {})
    return c


def _approve(led, entry):
    try:
        return led.approve_entry("u", entry["id"], confirm=True, expected_version=entry["version"])["status"] == "approved"
    except LedgerError:
        return False


def _ledger(tmp, chart):
    led = Ledger(tmp, "owner")
    led.set_chart(chart, "u")
    return led


def _invoice(led, inv):
    d = led.register_document("u", hashlib.sha256(repr(inv).encode()).hexdigest(), {"invoice": inv, "differences": [], "sourcesPresent": ["structured"]}, ["structured"])
    assert d["entries"], d["validation"]["issues"]
    return d["entries"][0]


def _doc(net, vat, rate=None, text=None, date="2026-01-10", currency="NOK"):
    gross = f"{float(net) + float(vat):.2f}"
    inv = {"invoiceId": "T-1", "issueDate": date, "currency": currency, "supplier": {"name": "Test Supplier AS", "orgNumber": "912345602", "country": "NO"},
           "totals": {"net": net, "vat": vat, "gross": gross}}
    if rate is not None:
        inv["lines"] = [{"id": "1", "description": text, "net": net, "vatRate": rate}]
        inv["vatBreakdown"] = [{"rate": rate, "taxable": net, "vat": vat}]
    elif text:
        inv["lineText"] = [text]
    return inv


def _degrade(data: bytes) -> bytes:
    from PIL import Image, ImageFilter
    im = Image.open(io.BytesIO(data)).convert("L").rotate(1.2, expand=True, fillcolor=205)
    im = im.point(lambda p: int(60 + p * 0.62)).filter(ImageFilter.GaussianBlur(0.9))
    out = io.BytesIO()
    im.save(out, "JPEG", quality=55)
    return out.getvalue()


def actual(kind, inp, expected, tmp, monkeypatch):
    chart = _chart(inp)
    if kind == "chart":
        return {"rounding": chart["roundingAccount"]}
    if kind == "classify":
        return {"account": journal._classify(inp["text"], chart["accounts"])[0]}
    if kind == "names":
        return {"names": [(chart["accounts"].get(c) or {}).get("name") for c in inp["codes"]]}
    if kind == "vat_gross":
        led = _ledger(tmp, chart)
        try:
            inv = _doc("0.00", "0.00")
            inv["totals"] = {k: v for k, v in inp.items()}
            d = led.register_document("u", hashlib.sha256(repr(inv).encode()).hexdigest(), {"invoice": inv, "differences": [], "sourcesPresent": ["text"]}, ["text"])
            return {"error": any(i["severity"] == "error" and i["message"].startswith("VAT cannot equal or exceed gross") for i in d["validation"]["issues"]),
                    "blocked": d["status"] == "blocked", "proposal": bool(d["entries"])}
        finally:
            led.close()
    if kind == "codes_present":
        return {"present": [c for c in inp["codes"] if c in chart["vatCodes"]]}
    if kind == "sales_codes":
        return {"codes": {c: [v["rate"], "VERIFIED" if v.get("verified") is True else "UNVERIFIED"] for c, v in chart["vatCodes"].items() if v["kind"] == "output"}}
    if kind == "codes_without_account":
        return {"with_account": sorted(c for c, v in chart["vatCodes"].items() if v.get("account"))}
    if kind == "advisor":
        r = advisor.answer(inp["q"], documents=[], entries=[], chart=chart)
        refs = " ".join(c["ref"] for c in r["citations"])
        got = {"cites8_3e": "§ 8-3 (1) e" in refs, "cites8_4": "§ 8-4" in refs, "notes": r["answer"].count("(National reference")}
        return {k: got[k] for k in expected}
    if kind == "text":
        lines = [inp.get("first", "Test Supplier AS"), "Org.nr: 912 345 602", "Fakturanr: INV-1", inp["line"]]
        p = docextract.parse_text("\n".join(lines), "ocr")
        got = {"gross": (p.get("totals") or {}).get("gross"), "currency": p.get("currency"), "supplier": (p.get("supplier") or {}).get("name")}
        return {k: got[k] for k in expected}
    if kind in NEEDS_OCR:
        data = (FIX / inp["file"]).read_bytes()
        name = inp["file"]
        if inp.get("degrade"):
            data, name = _degrade(data), "photo.jpg"
        if kind == "junk_layer":
            monkeypatch.setattr(docextract, "pdf_text", lambda _c: "Scanned with PhoneApp NOK")
        inv = docextract.extract(name, data)["invoice"]
        t, words = inv.get("totals") or {}, inv.get("lineText") or []
        got = {"supplier": (inv.get("supplier") or {}).get("name"), "org": (inv.get("supplier") or {}).get("orgNumber"), "invoiceId": inv.get("invoiceId"),
               "date": inv.get("issueDate"), "vat": t.get("vat"), "gross": t.get("gross"), "net": t.get("net"), "currency": inv.get("currency"),
               "lineText": words, "suggested": journal._classify(" ".join(words), chart["accounts"])[0]}
        return {k: got[k] for k in expected}
    led = _ledger(tmp, chart)
    try:
        if kind == "invoice":
            vat = f"{float(inp['net']) * float(inp['rate']) / 100:.2f}"
            e = _invoice(led, _doc(inp["net"], vat, inp["rate"], inp["text"]))
            v = next(l for l in e["lines"] if l["kind"] == "vat")
            return {"vatCode": v["vatCode"], "vatAccount": v["account"], "approved": _approve(led, e)}
        if kind == "manual_vat":
            e = _invoice(led, _doc("1000.00", "250.00"))
            lines = [{**l, **({"account": "6800"} if l["kind"] == "expense" else {"vatCode": inp["code"]} if l["kind"] == "vat" else {})} for l in e["lines"]]
            return {"approved": _approve(led, led.edit_entry("u", e["id"], lines))}
        if kind == "asset":
            cur = inp.get("currency", "NOK")
            e = _invoice(led, _doc(inp["net"], "0.00", None, inp.get("text"), inp["date"], cur))
            row = next(l for l in e["lines"] if l["kind"] == "expense")
            if inp.get("life"):
                e = led.edit_entry("u", e["id"], [{**l, "usefulLifeYears": inp["life"]} if l["kind"] == "expense" else l for l in e["lines"]])
                row = next(l for l in e["lines"] if l["kind"] == "expense")
            got = {"account": row["account"], "flagged": bool(row.get("assetReview"))}
            if inp.get("confirm"):
                e = led.edit_entry("u", e["id"], [{**l, "assetReviewed": l["account"]} if l["kind"] == "expense" else l for l in e["lines"]])
            if "approved" in expected:
                got["approved"] = _approve(led, e)
            return {k: got[k] for k in expected}
    finally:
        led.close()
    raise AssertionError(f"unknown case kind {kind}")


def run_case(case, tmp, monkeypatch):
    cid, area, what, kind, inp, expected = case
    try:
        got = actual(kind, inp, expected, tmp, monkeypatch)
    except Exception as exc:                      # a crash is a FAIL with the reason, never a missing row
        got = {"error": f"{type(exc).__name__}: {exc}"[:300]}
    return got == expected, got


@pytest.mark.parametrize("case", CASES, ids=[c[0] for c in CASES])
def test_owner_case(case, tmp_path, monkeypatch):
    if case[3] in NEEDS_OCR and not (ocr.status().get("ocrAvailable")):
        pytest.skip("OCR tools not installed")
    ok, got = run_case(case, tmp_path, monkeypatch)
    assert ok, f"{case[0]} {case[2]}\nexpected {case[5]}\nactual   {got}"
