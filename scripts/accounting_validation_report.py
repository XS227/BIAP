#!/usr/bin/env python3
"""Build the Accounting Agent validation report: synthetic invoices (PDF/JPG/XML), Excel workbook with expected vs actual and PASS/FAIL.

Every EXPECTED value in this file is typed by hand from what is printed on the synthetic documents and from the rules; nothing is
generated from the code under test. Synthetic data only; reads no secrets.

Usage: python scripts/accounting_validation_report.py <out dir> --phone <dir> --phone2 <dir> [--before "label=/path/to/old/analysis"]...
Needs: tesseract (eng+nor), zbar, node, openpyxl, pytest."""
import argparse
import ast
import base64
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ANALYSIS = ROOT / "analysis"
sys.path[:0] = [str(ANALYSIS), str(ANALYSIS / "tests")]

import pytest  # noqa: E402
from openpyxl import Workbook  # noqa: E402
from openpyxl.styles import Alignment, Font, PatternFill  # noqa: E402

import invoice_layouts as L  # noqa: E402
from accounting_owner_cases import CASES, WHY  # noqa: E402
from global_markets.accounting import coa, validate as val  # noqa: E402
from global_markets.accounting.ledger import Ledger, LedgerError  # noqa: E402
from test_accounting_agent import ubl  # noqa: E402
from test_accounting_owner_rules import run_case  # noqa: E402

# ------------------------------------------------------------------ hand-written expectations
BASE = {"supplier.name": "Test Supplier AS", "supplier.orgNumber": "912345602", "currency": "NOK"}
D5202 = {**BASE, "supplier.country": "NO", "totals.net": "1200.00", "totals.vat": "300.00", "totals.gross": "1500.00", "proposal": True}
DOCUMENTS = [  # (id, invoice, file, expected)
    ("DOC-5201", "INV-5201", "INV-5201.png", {**BASE, "invoiceId": "INV-5201", "supplier.country": None, "totals.net": None, "totals.vat": "500.00",
                                             "totals.gross": "2500.00", "proposal": False}),     # no country and no net are printed: must stay blocked
    ("DOC-5202a", "INV-5202", "INV-5202.pdf", {**D5202, "invoiceId": "INV-5202"}),
    ("DOC-5202b", "INV-5202", "INV-5202.jpg", {**D5202, "invoiceId": "INV-5202"}),
    ("DOC-5202c", "INV-5202", "INV-5202.xml", {**D5202, "invoiceId": "INV-5202"}),
    ("DOC-6202", "INV-6202", "INV-6202.pdf", {**D5202, "invoiceId": "INV-6202"}),
    ("DOC-6203", "INV-6203", "INV-6203.jpg", {**D5202, "invoiceId": "INV-6203"}),
]
# country: (printed lines, currency, net, vat, gross, rate)
COUNTRIES = {
    "NO": (["Land: Norge", "Netto / ekskl. MVA: 1 200,00", "MVA 25%: 300,00", "Sum å betale (NOK): 1 500,00"], "NOK", "1200.00", "300.00", "1500.00", "25"),
    "SE": (["Land: Sverige", "Summa exkl. moms: 1 200,00", "Moms 25%: 300,00", "Att betala: 1 500,00 SEK"], "SEK", "1200.00", "300.00", "1500.00", "25"),
    "DK": (["Land: Danmark", "Subtotal ekskl. moms: 1.200,00", "Moms 25 %: 300,00", "I alt at betale: DKK 1.500,00"], "DKK", "1200.00", "300.00", "1500.00", "25"),
    "DE": (["Land: Deutschland", "Nettobetrag: 1.200,00 €", "MwSt. 19%: 228,00 €", "Gesamtbetrag: 1.428,00 €"], "EUR", "1200.00", "228.00", "1428.00", "19"),
    "FI": (["Maa: Suomi", "Veroton: 1 200,00", "ALV 25,5 %: 306,00", "Maksettava: 1 506,00 EUR"], "EUR", "1200.00", "306.00", "1506.00", "25.5"),
    "GB": (["Country: United Kingdom", "Subtotal (excl. VAT): £1,200.00", "VAT @ 20%: £240.00", "Total due (incl. VAT): £1,440.00"], "GBP", "1200.00", "240.00", "1440.00", "20"),
}
RATES = {"NO": [25, 15, 12, 0], "SE": [25, 12, 6, 0], "DK": [25, 0], "DE": [19, 7, 0], "FI": [25.5, 13.5, 10, 0], "GB": [20, 5, 0]}


def xml_invoice(number, cc="NO", currency="NOK", net="1200.00", vat="300.00", gross="1500.00", rate="25"):
    x = ubl(invoice_id=number, net=net, vat=vat, gross=gross, rate=rate, date="2026-12-12", desc="Kontorrekvisita og papir").decode()
    return x.replace(">NO</cbc:IdentificationCode>", f">{cc}</cbc:IdentificationCode>").replace("NOK", currency).encode()


def make_invoices(out: Path, phone: Path, phone2: Path):
    from PIL import Image
    main = out / "invoices" / "documents"
    main.mkdir(parents=True)
    test = out / "invoices" / "phone-test-files"
    test.mkdir()
    for d in (phone, phone2):
        for f in d.iterdir():
            shutil.copy(f, test / f.name)
    shutil.copy(phone / "2-photo.png", main / "INV-5201.png")
    im = Image.open(phone / "2-photo.png").convert("RGB")
    im.save(main / "INV-5201.jpg", quality=90)
    im.save(main / "INV-5201.pdf", resolution=150)
    (main / "INV-5201.xml").write_bytes(xml_invoice("INV-5201", net="2000.00", vat="500.00", gross="2500.00"))
    (main / "INV-5202.pdf").write_bytes(L.pdf())
    (main / "INV-5202.jpg").write_bytes(L.jpg())
    (main / "INV-5202.xml").write_bytes(xml_invoice("INV-5202"))
    (main / "INV-6202.pdf").write_bytes((phone2 / "5-inv5202-layout.pdf").read_bytes())
    (main / "INV-6203.jpg").write_bytes((phone2 / "5-inv5202-layout.jpg").read_bytes())
    ctry = out / "invoices" / "countries"
    ctry.mkdir()
    for cc, (lines, cur, net, vat, gross, rate) in COUNTRIES.items():
        head = ["Test Supplier AS", "Org.nr: 912 345 602", lines[0], f"Fakturanr: C-{cc}", "Fakturadato: 12.12.2026"]
        totals = [(a.split(": ", 1)[0] + ":", a.split(": ", 1)[1]) for a in lines[1:]]
        (ctry / f"{cc}.pdf").write_bytes(L.pdf(head, totals, columns_apart=True))
        (ctry / f"{cc}.jpg").write_bytes(L.jpg(head, totals))
        (ctry / f"{cc}.xml").write_bytes(xml_invoice(f"C-{cc}", cc, cur, net, vat, gross, rate))
    return main, ctry


def probe(analysis: Path, files):
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "accounting_report_probe.py"), str(analysis), *map(str, files)], capture_output=True, text=True, cwd=analysis)
    if r.returncode:
        raise SystemExit("probe failed: " + r.stderr[-800:])
    return json.loads(r.stdout.strip().splitlines()[-1])


def cell(v):
    return v if isinstance(v, (str, int, float)) else json.dumps(v, ensure_ascii=False)


def sheet(wb, title, header, rows, widths, result=None):
    ws = wb.create_sheet(title)
    ws.append(header)
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3A5F")
    for r in rows:
        ws.append([cell(v) for v in r])
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
        if result is not None:
            row[result].fill = PatternFill("solid", fgColor={"PASS": "D8F3DC", "FAIL": "FDE2E2"}.get(row[result].value, "FFF4CC"))
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    return ws


def verdict(ok):
    return "PASS" if ok else "FAIL"


# ------------------------------------------------------------------ rules, sources, limits
NOT_TESTED = ["credit notes", "reverse charge", "import VAT", "non-deductible VAT", "partial deduction", "mixed rates", "exempt/zero-rated invoices",
              "place-of-supply and buyer-VAT-registration logic"]
LIMITS = [
    "No real client document and no phone run is part of this report. Invoices are synthetic.",
    "The INV-5202 files reproduce the layout in the bug report; the original file was not available.",
    "OCR language data installed: English and Norwegian only. German, Finnish, Swedish and Danish photos are tested on clean rendered images only.",
    "Text and OCR give header fields and totals, not line items.",
    "The tenant is Norwegian: any VAT from another country is blocked, also from structured XML. How to book it is an open owner decision.",
    "Rate tables for SE, DK, DE, FI (except the 13.5/14 change) and GB are samples, not verified rule by rule.",
    "Date-dependent rates use the invoice date; the law goes by the delivery date, which is not read from documents.",
    "Sweden's food rate gives a warning only: the system does not know whether the goods are food.",
    "NOT YET TESTED: " + "; ".join(NOT_TESTED) + ".",
    "Code 32 (raw fish, 11.11%): the code is in the SAF-T list, the percentage is not confirmed. It blocks approval.",
    "Test app 0.3.28-b3 has not yet been checked on a phone.",
    "An accountant has not reviewed or signed off the rules.",
]


def rule_rows():
    rows = []
    for code, v in coa.SAMPLE_CHART["vatCodes"].items():
        rows.append([f"VAT code {code} (NO)", f"{v['rate']}% {v['kind']}: {v['note']}", "verified" if v["verified"] else "UNVERIFIED", v["source"]])
    for c in coa.SAMPLE_CHART["capitalisation"]:
        rows.append([f"Capitalisation from {c['from'] or 'before 2024'}", f"{c['threshold']} {c['currency']}, life at least {c['minLifeYears']} years", "verified" if c["verified"] else "UNVERIFIED", c["source"]])
    rows.append(["SE food 6%", "2026-04-01 to 2027-12-31, otherwise 12%. Warning only: 6% and 12% also apply to other supplies", "dates verified (Riksdag)", val.SE_SOURCE])
    rows.append(["SE rate table", "25, 12, 6, 0", "sample, UNVERIFIED", ""])
    rows.append(["FI reduced rate", "14% up to 2025-12-31, 13.5% from 2026-01-01", "verified (Vero), approved by the owner", val.FI_SOURCE])
    rows.append(["FI other rates", "25.5, 10, 0", "sample, UNVERIFIED (not date-dependent)", ""])
    for cc in ("NO", "DK", "DE", "GB"):
        rows.append([f"VAT rate table {cc}", ", ".join(map(str, val.VAT_RATES[cc])), "codes verified, table not re-checked" if cc == "NO" else "sample, UNVERIFIED", ""])
    rows += [["Check: VAT smaller than gross", "arithmetic", "rule of the system", ""], ["Check: net + VAT = gross; VAT = net x printed rate", "arithmetic, 0.02 tolerance", "rule of the system", ""],
             ["Check: foreign VAT not booked as Norwegian input VAT", "blocks for an accountant", "owner safety rule", ""]]
    return rows


# ------------------------------------------------------------------ test suites
def backend_tests():
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "junit.xml"
        files = sorted(str(p.relative_to(ANALYSIS)) for p in (ANALYSIS / "tests").glob("test_accounting_*.py"))
        subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--junitxml={report}", *files], cwd=ANALYSIS, capture_output=True, check=False)
        cases = list(ET.parse(report).getroot().iter("testcase"))
    about = {}
    for p in (ANALYSIS / "tests").glob("test_accounting_*.py"):
        tree = ast.parse(p.read_text(encoding="utf-8"))
        mod = (ast.get_docstring(tree) or "").split("\n")[0]
        for n in tree.body:
            if isinstance(n, ast.FunctionDef) and n.name.startswith("test_"):
                about[(p.stem, n.name)] = (ast.get_docstring(n) or n.name[5:].replace("_", " ")).split("\n")[0], mod
    rows = []
    for i, t in enumerate(cases, 1):
        mod = t.get("classname", "").split(".")[-1]
        what, modtext = about.get((mod, t.get("name").split("[")[0]), (t.get("name"), ""))
        bad = t.find("failure") is not None or t.find("error") is not None
        res = "FAIL" if bad else "SKIPPED" if t.find("skipped") is not None else "PASS"
        rows.append([f"BE-{i:03d}", mod, t.get("name"), "all assertions of the test hold", "assertions held" if res == "PASS" else res, res, f"{what}. File covers: {modtext}"])
    return rows


def app_tests():
    script = json.loads((ROOT / "mobile-global" / "package.json").read_text())["scripts"]["test:api"].split()
    rows, i = [], 0
    for f in [a for a in script if a.endswith(".test.mjs")]:
        tap = subprocess.run(["node", "--experimental-strip-types", "--no-warnings", "--test", "--test-reporter=tap", f], cwd=ROOT / "mobile-global", capture_output=True, text=True).stdout
        for ln in tap.splitlines():
            if ln.startswith(("ok ", "not ok ")) and " - " in ln:
                i += 1
                res = "FAIL" if ln.startswith("not ok") else "PASS"
                name = ln.split(" - ", 1)[1]
                rows.append([f"APP-{i:03d}", f, name, "all assertions of the test hold", "assertions held" if res == "PASS" else "assertion failed", res,
                             ("Accounting screen logic: " if "accounting" in f else "Other BIAP Global app logic (run to show nothing else broke): ") + name])
    return rows


def owner_cases():
    rows = []
    for case in CASES:
        with tempfile.TemporaryDirectory() as tmp, pytest.MonkeyPatch.context() as mp:
            ok, got = run_case(case, Path(tmp), mp)
        rows.append([case[0], case[1], case[2], case[4], case[5], got, verdict(ok), WHY[case[0]]])
    return rows


# ------------------------------------------------------------------ countries, rates, workflow
def country_rows(ctry):
    got = probe(ANALYSIS, [ctry / f"{cc}.{e}" for cc in COUNTRIES for e in ("pdf", "jpg", "xml")])
    rows = []
    for cc, (_, cur, net, vat, gross, _rate) in COUNTRIES.items():
        for e in ("pdf", "jpg", "xml"):
            g = got[f"{cc}.{e}"]
            exp = {"supplier.country": cc, "currency": cur, "totals.net": net, "totals.vat": vat, "totals.gross": gross}
            act = {k: g.get(k) for k in exp}
            rows.append([f"CX-{cc}-{e}", cc, e.upper(), "extraction", exp, act, verdict(act == exp), "Values printed on the synthetic invoice."])
            expv = {"proposal": True} if cc == "NO" else {"proposal": False, "foreign_vat_blocked": True}
            actv = {"proposal": g["proposal"]} if cc == "NO" else {"proposal": g["proposal"], "foreign_vat_blocked": "vat_treatment_undetermined" in g.get("errors", [])}
            rows.append([f"CV-{cc}-{e}", cc, e.upper(), "VAT validation", expv, {**actv, "errors": g.get("errors")},
                         verdict(actv == expv), "Norwegian tenant: NO is proposed; VAT of another country is never booked as input VAT automatically."])
    return rows


def rate_rows():
    rows = []
    for cc, rates in RATES.items():
        for rate, ok in [(r, True) for r in rates] + [(19.7, False)]:
            net = 1000.0
            vat = round(net * rate / 100, 2)
            inv = {"invoiceId": "R", "issueDate": "2026-12-12", "currency": "NOK", "vatRate": str(rate), "supplier": {"name": "T AS", "country": cc},
                   "totals": {"net": f"{net:.2f}", "vat": f"{vat:.2f}", "gross": f"{net + vat:.2f}"}}
            codes = {i["code"] for i in val.validate(inv, differences=[])["issues"]}
            act = "vat_rate_unsupported" not in codes
            rows.append([f"RT-{cc}-{rate}", cc, rate, "accepted" if ok else "rejected", "accepted" if act else "rejected", verdict(act == ok),
                         "Rate table check." if cc == "NO" else "Sample rate table for this country: NOT verified against an official source."])
    dated = [("FI", 14, "2025-12-31", True), ("FI", 14, "2026-01-01", False), ("FI", 13.5, "2025-12-31", False), ("FI", 13.5, "2026-01-01", True)]
    for cc, rate, date, ok in dated:
        inv = {"invoiceId": "R", "issueDate": date, "currency": "EUR", "supplier": {"name": "T", "country": cc}, "vatRate": str(rate),
               "totals": {"net": "1000.00", "vat": f"{rate * 10:.2f}", "gross": f"{1000 + rate * 10:.2f}"}}
        act = "vat_rate_unsupported" not in {i["code"] for i in val.validate(inv, differences=[])["issues"]}
        rows.append([f"RT-{cc}-{rate}-{date}", cc, rate, "accepted" if ok else "rejected", "accepted" if act else "rejected", verdict(act == ok), f"Invoice date {date}."])
    for date, want in (("2026-03-31", 12), ("2026-04-01", 6), ("2027-12-31", 6), ("2028-01-01", 12)):
        got = val.food_rate("SE", date)
        rows.append([f"RT-SE-food-{date}", "SE", want, f"food rate {want}", f"food rate {got}", verdict(got == want), f"Swedish food, invoice date {date}."])
    return rows


def workflow_rows():
    rows = []

    def add(cid, area, what, expected, actual):
        rows.append([cid, area, what, expected, actual, verdict(expected == actual)])

    def inv(number="W-1", **totals):
        return {"invoiceId": number, "issueDate": "2026-12-12", "currency": "NOK", "vatRate": "25", "lineText": ["Kontorrekvisita"],
                "supplier": {"name": "Test Supplier AS", "orgNumber": "912345602", "country": "NO"}, "totals": totals or {"net": "1200.00", "vat": "300.00", "gross": "1500.00"}}

    def reg(led, i, salt=""):
        return led.register_document("u", hashlib.sha256((repr(i) + salt).encode()).hexdigest(), {"invoice": i, "differences": [], "sourcesPresent": ["text"]}, ["text"])

    def refused(fn):
        try:
            fn()
            return "allowed"
        except LedgerError:
            return "refused"

    with tempfile.TemporaryDirectory() as tmp:
        led = Ledger(Path(tmp), "u")
        d = reg(led, inv())
        again = reg(led, inv())
        add("W01", "Duplicates", "Same file uploaded twice returns the first record", True, again["id"] == d["id"] and again.get("duplicateOfExisting") is True)
        other = reg(led, inv(), "different bytes")
        add("W02", "Duplicates", "Same supplier and invoice number in another file is blocked", "blocked", other["status"])
        e = d["entries"][0]
        ap = lambda entry, confirm=True, version=None: led.approve_entry("u", entry["id"], confirm=confirm, expected_version=version or entry["version"])
        add("W03", "Approval", "No VAT code on the VAT line", "refused", refused(lambda: ap(e)))

        def with_code(code, entry):
            return led.edit_entry("u", entry["id"], [{**x, "vatCode": code} if x["kind"] == "vat" else x for x in entry["lines"]])
        e = with_code("32", e)
        add("W04", "Approval", "UNVERIFIED VAT code", "refused", refused(lambda: ap(e)))
        e = with_code("3", e)
        add("W05", "Approval", "Sales (output) VAT code on a purchase", "refused", refused(lambda: ap(e)))
        e = led.edit_entry("u", e["id"], [{**x, "vatCode": "1" if x["kind"] == "vat" else x["vatCode"], "amount": {"expense": "1000.00", "vat": "500.00"}.get(x["kind"], x["amount"])} for x in e["lines"]])
        add("W06", "Approval", "Balanced entry whose amounts differ from the document", "refused", refused(lambda: ap(e)))
        e = led.edit_entry("u", e["id"], [{**x, "amount": {"expense": "1200.00", "vat": "300.00"}.get(x["kind"], x["amount"])} for x in e["lines"]])
        add("W07", "Approval", "Without explicit confirmation", "refused", refused(lambda: ap(e, confirm=False)))
        add("W08", "Approval", "Stale version (entry changed since review)", "refused", refused(lambda: ap(e, version=e["version"] - 1)))
        add("W09", "Approval", "Correct, confirmed, current version", "allowed", refused(lambda: ap(e)))
        add("W10", "Manual correction", "Fields are locked after approval", "refused", refused(lambda: led.complete_document("u", d["id"], {"totals.net": "1.00"})))
        bad = reg(led, inv("W-2", vat="1200.00", gross="1200.00"))
        add("W11", "Approval blocking", "VAT equal to gross: blocked with no proposal", ["blocked", 0], [bad["status"], len(bad["entries"])])
        add("W12", "Manual correction", "Invalid typed value is refused", "refused", refused(lambda: led.complete_document("u", bad["id"], {"issueDate": "nope"})))
        fixed = led.complete_document("u", bad["id"], {"totals.net": "1200.00", "totals.vat": "300.00", "totals.gross": "1500.00"})
        add("W13", "Manual correction", "Typed correction is revalidated and gives a draft", ["needs_review or ok", 1],
            ["needs_review or ok" if fixed["status"] in ("ok", "needs_review") else fixed["status"], sum(x["status"] == "draft" for x in fixed["entries"])])
        log = led.db.execute("SELECT detail FROM audit WHERE action='document.fields_entered' ORDER BY seq DESC").fetchone()["detail"]
        add("W14", "Manual correction", "Audit trail records old and new value", {"from": "1200.00", "to": "300.00"}, json.loads(log)["changed"]["totals.vat"])
        add("W15", "Audit chain", "Hash chain verifies after all of the above", True, led.verify_audit())
        led.db.execute("UPDATE audit SET actor='someone-else' WHERE seq=2")
        led.db.commit()
        add("W16", "Audit chain", "A changed audit row is detected", False, led.verify_audit())
        led.close()
    with tempfile.TemporaryDirectory() as tmp:
        os.environ.update(BIAP_GLOBAL_DATA_DIR=tmp, AI_ACCOUNTING_ENABLED="1")
        os.environ.pop("BIAP_AUTH_JWT_SECRET", None)
        from fastapi.testclient import TestClient
        from global_api_server import app
        c = TestClient(app)
        a, b = {"Authorization": "Bearer report-a"}, {"Authorization": "Bearer report-b"}
        d = c.post("/global/accounting/documents", headers=a, json={"filename": "i.xml", "contentBase64": base64.b64encode(xml_invoice("W-9")).decode()}).json()
        add("W17", "Access", "Request without a token", 401, c.get("/global/accounting/documents").status_code)
        add("W18", "Access", "Another tenant cannot open the document", 409, c.get(f"/global/accounting/documents/{d['id']}", headers=b).status_code)
    return rows


def staging_rows(data: Path, token_file: Path):
    """Read-only, on a copy: what the phone-test records look like now. No token or address is written out."""
    token = dict(x.strip().split("=", 1) for x in token_file.read_text().splitlines() if "=" in x)["TOK"]
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(data / "accounting", Path(tmp) / "accounting")
        os.environ.update(BIAP_GLOBAL_DATA_DIR=tmp, AI_ACCOUNTING_ENABLED="1")
        from fastapi.testclient import TestClient
        from global_api_server import app
        c = TestClient(app)
        h = {"Authorization": "Bearer " + token}
        rows = []
        for r in c.get("/global/accounting/documents", headers=h).json()["documents"]:
            if r["invoiceId"] not in ("INV-5201", "INV-5202", "INV-6202", "INV-6203"):
                continue
            d = c.get(f"/global/accounting/documents/{r['id']}", headers=h).json()
            rows.append([r["invoiceId"], d["status"], d["invoice"].get("totals"), (d["invoice"].get("supplier") or {}).get("country"), d["invoice"].get("userEntered"),
                         [e["status"] for e in d["entries"]], d["approval"]["eligible"], [i["message"] for i in d["validation"]["issues"] if i["severity"] == "error"]])
        chain = c.get("/global/accounting/audit", headers=h).json()["verified"]
    return rows, chain


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--phone", type=Path, required=True)
    ap.add_argument("--phone2", type=Path, required=True)
    ap.add_argument("--before", action="append", default=[])
    ap.add_argument("--staging-data", type=Path)
    ap.add_argument("--staging-token-file", type=Path)
    a = ap.parse_args()
    a.out.mkdir(parents=True)                                     # never writes over an earlier report
    main_dir, ctry = make_invoices(a.out, a.phone, a.phone2)
    backend, app_rows, owner = backend_tests(), app_tests(), owner_cases()

    docs_now = probe(ANALYSIS, [main_dir / d[2] for d in DOCUMENTS])
    doc_rows = []
    for cid, number, f, exp in DOCUMENTS:
        act = {k: docs_now[f].get(k) for k in exp}
        doc_rows.append([cid, number, f, exp, act, verdict(act == exp), docs_now[f].get("status"), docs_now[f].get("errors"), docs_now[f].get("lines")])

    versions = [(x.split("=", 1)[0], Path(x.split("=", 1)[1])) for x in a.before] + [("after (this commit)", ANALYSIS)]
    cmp_files = [d for d in DOCUMENTS if d[0] in ("DOC-5201", "DOC-5202a", "DOC-5202b")]
    results = [probe(path, [main_dir / d[2] for d in cmp_files] + [a.phone / "4-scanned.pdf"]) for _, path in versions]
    scanned = ("DOC-4S", "INV-5301", "4-scanned.pdf", {**BASE, "invoiceId": "INV-5301", "totals.vat": "150.00", "totals.gross": "750.00"})
    ba = []
    for cid, number, f, exp in cmp_files + [scanned]:
        for k, want in exp.items():
            got = [r[f].get(k) for r in results]
            ba.append([cid, f, k, want, *got, verdict(got[-1] == want)])

    countries, rates, flow = country_rows(ctry), rate_rows(), workflow_rows()
    staging, chain = staging_rows(a.staging_data, a.staging_token_file) if a.staging_data else ([], None)

    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    when = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    wb = Workbook()
    wb.remove(wb.active)
    groups = [("Backend tests (all accounting server tests)", backend, 5), ("Application tests (whole app test command)", app_rows, 5), ("Owner cases (hand-written)", owner, 6),
              ("Documents INV-5201/5202/6202/6203", doc_rows, 5), ("Countries: extraction and VAT", countries, 6), ("VAT rate acceptance", rates, 5),
              ("Workflow: duplicates, correction, blocking, audit", flow, 5)]
    summary = [[n, len(r), sum(x[i] == "PASS" for x in r), sum(x[i] == "FAIL" for x in r), sum(x[i] not in ("PASS", "FAIL") for x in r)] for n, r, i in groups]
    ws = sheet(wb, "Summary", ["Set", "Total", "PASS", "FAIL", "Other"], summary, [52, 8, 8, 8, 8])
    for line in (f"Code commit: {commit}", f"Test date: {when}", "Synthetic data only. Not run on a phone. Accounting Agent only; unrelated to Risk Agent research."):
        ws.append([line])
    sheet(wb, "Backend tests", ["ID", "File", "Test", "Expected", "Actual", "Result", "Explanation"], backend, [9, 30, 70, 30, 16, 8, 90], 5)
    sheet(wb, "App tests", ["ID", "File", "Test", "Expected", "Actual", "Result", "Explanation"], app_rows, [9, 34, 80, 30, 16, 8, 90], 5)
    sheet(wb, "Owner cases", ["ID", "Area", "Case", "Input", "Expected (hand-written)", "Actual", "Result", "Explanation"], owner, [6, 11, 52, 36, 48, 48, 8, 66], 6)
    sheet(wb, "Documents", ["ID", "Invoice", "File", "Expected (hand-written)", "Actual", "Result", "Status", "Blocking errors", "Proposed lines"], doc_rows, [11, 10, 15, 60, 60, 8, 13, 36, 46], 5)
    sheet(wb, "Phone-test records", ["Invoice", "Status now", "Stored totals", "Country", "Typed by user", "Entry statuses", "Approval possible", "Blocking errors"], staging, [11, 12, 40, 9, 36, 28, 10, 70])
    sheet(wb, "Before-after", ["Document", "File", "Field", "Expected", *[n for n, _ in versions], "After"], ba, [11, 15, 18, 20] + [26] * len(versions) + [8], 4 + len(versions))
    sheet(wb, "Countries", ["ID", "Country", "Format", "Check", "Expected", "Actual", "Result", "Explanation"], countries, [11, 8, 8, 14, 52, 70, 8, 60], 6)
    sheet(wb, "VAT rates", ["ID", "Country", "Rate %", "Expected", "Actual", "Result", "Note"], rates, [12, 8, 8, 10, 10, 8, 70], 5)
    sheet(wb, "Workflow checks", ["ID", "Area", "Check", "Expected", "Actual", "Result"], flow, [6, 18, 60, 30, 30, 8], 5)
    sheet(wb, "VAT rules and sources", ["Rule", "Content", "Status", "Source"], rule_rows(), [44, 56, 34, 100])
    sheet(wb, "Limitations", ["Limitation"], [[x] for x in LIMITS], [150])
    wb.save(a.out / "ACCOUNTING_VALIDATION_REPORT.xlsx")
    meta = {"commit": commit, "date": when, "summary": summary, "auditChainStaging": chain,
            "failed": [x[0] for n, r, i in groups for x in r if x[i] != "PASS"],
            "beforeAfterFailed": [f"{x[0]} {x[2]}" for x in ba if x[-1] != "PASS"]}
    (a.out / "summary.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta))


if __name__ == "__main__":
    main()
