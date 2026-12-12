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
from accounting_owner_cases import CASES  # noqa: E402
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
    owner.append([case[0], case[1], case[2], j(case[4]), j(case[5]), j(got), "PASS" if ok else "FAIL"])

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
      [[n, len(r), sum(x[-1] == "PASS" for x in r), sum(x[-1] != "PASS" for x in r), "PASS" if all(x[-1] == "PASS" for x in r) else "FAIL"]
       for n, r in (("Hand-written owner cases", owner), ("All accounting server tests (includes the owner cases)", server), ("App tests: accounting screen logic", app))], [58, 9, 9, 12, 9], 4)
for line in (f"Code: commit {commit} of feat/accounting-agent-141-20261211. Expected results were committed in a50c50e, before the code.",
             "Run on the developer's server with Tesseract (eng+nor) and zbar. Synthetic data only. Not run on a phone."):
    ws.append([line])
table(wb.create_sheet("Owner cases"), ["ID", "Area", "Case", "Input", "Expected (written by hand)", "Actual", "Result"], owner, [6, 12, 60, 40, 60, 60, 8], 6)
table(wb.create_sheet("Server tests"), ["Test file", "Test", "Result"], server, [34, 100, 9], 2)
table(wb.create_sheet("App tests"), ["Test", "Result"], app, [110, 9], 1)
wb.save(sys.argv[1])
print(sys.argv[1], "owner", sum(r[-1] == "PASS" for r in owner), "/", len(owner), "server", sum(r[-1] == "PASS" for r in server), "/", len(server), "app", sum(r[-1] == "PASS" for r in app), "/", len(app))
