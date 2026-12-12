#!/usr/bin/env python3
"""Run the hand-written owner cases, the accounting tests and the app tests, and write PASS/FAIL to Excel.
Usage: python scripts/export_accounting_results_xlsx.py output.xlsx   (needs tesseract eng+nor, zbar, node)"""
import json
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "analysis"), str(ROOT / "analysis" / "tests")]
from accounting_owner_cases import CASES, WHY  # noqa: E402
from test_accounting_owner_rules import run_case  # noqa: E402

GREEN, RED = PatternFill("solid", fgColor="D8F3DC"), PatternFill("solid", fgColor="FDE2E2")


def table(ws, header, rows, widths, result_col):
    ws.append(header)
    for c in ws[1]:
        c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3A5F")
    for r in rows:
        ws.append(r)
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
        row[result_col].fill = GREEN if row[result_col].value == "PASS" else RED
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


def j(v):
    return json.dumps(v, ensure_ascii=False)


owner = []
for case in CASES:
    with tempfile.TemporaryDirectory() as tmp, pytest.MonkeyPatch.context() as mp:
        ok, got = run_case(case, Path(tmp), mp)
    owner.append([case[0], case[1], case[2], j(case[4]), j(case[5]), j(got), "PASS" if ok else "FAIL",
                  WHY[case[0]] if ok else WHY[case[0]] + " NOT MET: compare Expected and Actual."])

with tempfile.TemporaryDirectory() as tmp:
    report = Path(tmp) / "junit.xml"
    files = sorted(str(p.relative_to(ROOT / "analysis")) for p in (ROOT / "analysis" / "tests").glob("test_accounting_*.py"))
    subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--junitxml={report}", *files], cwd=ROOT / "analysis", capture_output=True, check=False)
    server = [[t.get("classname", "").replace("tests.", ""), t.get("name"),
               "FAIL" if t.find("failure") is not None or t.find("error") is not None else "SKIPPED" if t.find("skipped") is not None else "PASS"]
              for t in ET.parse(report).getroot().iter("testcase")]

tap = subprocess.run(["node", "--test", "--experimental-strip-types", "--test-reporter=tap", "tests/accounting-format.test.mjs"], cwd=ROOT / "mobile-global", capture_output=True, text=True, check=False).stdout
app = [[ln.split(" - ", 1)[1], "FAIL" if ln.startswith("not ok") else "PASS"] for ln in tap.splitlines() if ln.startswith(("ok ", "not ok ")) and " - " in ln]
assert server and app, "no test results read"

commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
wb = Workbook()
ws = wb.active
ws.title = "Summary"
table(ws, ["Set", "Total", "Passed", "Not passed", "Result"],
      [[n, len(r), sum(x[i] == "PASS" for x in r), sum(x[i] != "PASS" for x in r), "PASS" if all(x[i] == "PASS" for x in r) else "FAIL"]
       for n, r, i in (("Hand-written owner cases", owner, 6), ("All accounting server tests (includes the owner cases)", server, 2), ("App tests: accounting screen logic", app, 1))],
      [58, 9, 9, 12, 9], 4)
for line in (f"Code: commit {commit} of feat/accounting-agent-141-20261211. Expected results were committed before the code (a50c50e; decisions: 4a1ac67; VAT >= gross: see the branch history).",
             "Run on the developer's server with Tesseract (eng+nor) and zbar. Synthetic data only. Not run on a phone."):
    ws.append([line])
table(wb.create_sheet("Owner cases"), ["ID", "Area", "Case", "Input", "Expected (written by hand)", "Actual", "Result", "Explanation"], owner, [6, 12, 52, 36, 50, 50, 8, 70], 6)
table(wb.create_sheet("Server tests"), ["Test file", "Test", "Result"], server, [34, 100, 9], 2)
table(wb.create_sheet("App tests"), ["Test", "Result"], app, [110, 9], 1)
CHANGED = [  # older tests edited when the owner's rules replaced the earlier sample rules: written by hand
    ("test_entry_is_balanced_with_reasoning", "Office paper expects 6540", "6800", "Owner chart: 6800 is office supplies, 6540 is furniture.", "Same strength"),
    ("test_advisor_cites_rule_and_states_uncertainty", "Cites a ref containing 8-4", "8-3 (1) e", "8-4 is passenger vehicles; the old citation was wrong.", "Same, more exact"),
    ("test_typing_the_supplier_name_unblocks_and_creates_a_draft_proposal", "Open lines exist; approval fails: account not chosen", "No open line, not balanced, VAT line on 2710 without code; approval fails: choose a VAT code",
     "The VAT line now gets the tenant's default account.", "First edit dropped the openLines check (looser); now tightened"),
    ("test_full_path_from_blocked_to_approved", "Books 6540 + 2710", "Books 6800 + 2710 and picks VAT code 1", "A VAT line needs a VAT code now.", "Same checks, stricter rule"),
    ("test_vat_line_of_a_totals_only_document_can_be_booked_on_2710_and_approved", "Books 6540 + 2710", "Books 6800 + 2710 and picks VAT code 1", "Same as above.", "Same checks, stricter rule"),
    ("keywords[Cloud-hosting]", "6800", "6420", "Owner chart: software and hosting licences are 6420.", "Same strength"),
    ("keywords[Verktøy]", "Verktøy -> 6500", "Håndverktøy -> 6510, plus a new test: Verktøy -> no account", "6500 is now motor-driven tools only; a bare 'tool' is not guessed.",
     "First edit replaced the input (lost a check); now restored"),
    ("keywords[Papir A4]", "6540", "6800", "Owner chart: office supplies.", "Same strength"),
    ("test_ambiguous_vat_goes_to_human_review_and_blocks_approval_until_chosen", "Test VAT codes without a verification mark", "Test VAT codes marked verified",
     "Unmarked codes are now blocked; the test is about ambiguity. Assertions unchanged.", "Setup only; assertions unchanged"),
    ("INV-5202 round: typing the supplier name", "Supplier name alone gives a proposal", "Stays blocked until net and country are typed", "Net and country are now required.", "Stricter"),
    ("INV-5202 round: full path from blocked to approved", "Types supplier and net", "Also types country", "VAT needs a supplier country.", "Stricter"),
    ("INV-5202 round: other missing fields can be typed", "Proposal after number, date, supplier", "Blocked until net is typed too", "Net is required.", "Stricter"),
    ("INV-5202 round: fields over HTTP (QR)", "Proposal after number and date", "Blocked until net is typed too", "A QR code has no net.", "Stricter"),
    ("INV-5202 round: VAT line booked on 2710", "Types supplier and net", "Also types country", "VAT needs a supplier country.", "Stricter"),
]
table2 = wb.create_sheet("Changed old tests")
table2.append(["Test", "Before", "After", "Why", "Looser or not"])
for row in CHANGED:
    table2.append(list(row))
for i, w in enumerate((70, 40, 55, 70, 40), 1):
    table2.column_dimensions["ABCDE"[i - 1]].width = w
for row in table2.iter_rows():
    for cell in row:
        cell.alignment = Alignment(wrap_text=True, vertical="top")
for cell in table2[1]:
    cell.font = Font(bold=True)
table2.append(["Also changed by the owner's decisions of 12 Dec (hand-written cases): V04 (12 % is now code 13, approvable), V08 (uses an unverified test code instead of 12), "
               "A07 (below the limit is expensed regardless of life)."])
wb.save(sys.argv[1])
print(sys.argv[1], "owner", sum(r[6] == "PASS" for r in owner), "/", len(owner), "server", sum(r[-1] == "PASS" for r in server), "/", len(server), "app", sum(r[-1] == "PASS" for r in app), "/", len(app))
