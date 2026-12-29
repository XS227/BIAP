"""Excel report v0.3.33: Executive Dashboard first, management summary, native charts, formats, widths, frozen headers, conditional formatting,
independent Data and Results sheets per module, sample marking and the source/period/currency record. Values checked against hand arithmetic."""
import base64
import io

from openpyxl import load_workbook

from global_markets.smb.fields import MODULES, ORDER
from test_smb_e2e_fixtures import A, B, C, R25, client, near, put_csv, z2  # noqa: F401


def load_all(client, headers=A):
    client.put(f"{B}/profile", headers=headers, json={"currency": "NOK", "companyName": "Fjordbakeri AS"})
    for m in ORDER:
        assert put_csv(client, m, headers)["saved"], m


def wb_of(client, path="/export/xlsx", headers=A):
    r = client.post(f"{B}{path}", headers=headers)
    assert r.status_code == 200, r.text
    return load_workbook(io.BytesIO(base64.b64decode(r.json()["contentBase64"])))


def cells(ws):
    return [[c.value for c in r] for r in ws.iter_rows()]


def text(wb):
    return " ".join(str(c.value) for ws in wb for r in ws.iter_rows() for c in r if c.value is not None)


def find_row(ws, first):
    return next(r for r in ws.iter_rows() if r[0].value == first)


def test_executive_dashboard_is_the_first_sheet_with_hand_checked_tiles(client):
    load_all(client)
    wb = wb_of(client)
    assert wb.sheetnames[:3] == ["Executive Dashboard", "Management summary", "Period comparison"]
    ws = wb["Executive Dashboard"]
    assert ws["A1"].value == "BIAP My Company: Executive Dashboard"
    rev = find_row(ws, "Revenue")
    assert (rev[1].value, rev[2].value, rev[3].value) == (197200, "NOK", "2026-03")
    assert find_row(ws, "Costs")[1].value == 140500
    assert find_row(ws, "Revenue minus entered costs (profit)")[1].value == 197200 - 140500
    near(find_row(ws, "Revenue growth")[1].value, (197200 - 186500) / 186500 * 100, 6e-3)
    near(find_row(ws, "Liquidity (current ratio)")[1].value, 950000 / 620000, 1e-4)
    health = find_row(ws, "Financial health (Altman Z'')")
    near(health[1].value, z2(R25), 1e-3)
    assert health[4].value == "safe" and "Zone (screening signal)" in [c.value for c in find_row(ws, "Indicator")]
    assert "Fjordbakeri AS" in [c.value for r in ws.iter_rows(max_row=5) for c in r]
    assert len(ws._charts) >= 2                                                                             # revenue/costs and Altman charts are native Excel charts
    assert ws.freeze_panes == "A4" and ws.column_dimensions["F"].width >= 60
    assert ws.conditional_formatting                                                                         # zone, severity and growth colouring
    assert "SAMPLE" not in text(wb)


def test_dashboard_never_shows_zero_for_missing_data(client):
    client.put(f"{B}/datasets/kpi", headers=A, json={"rows": [{"period": "2026-01", "revenue": "1000"}]})
    ws = wb_of(client)["Executive Dashboard"]
    assert find_row(ws, "Costs")[1].value == "not available" and "Costs are not entered" in find_row(ws, "Costs")[5].value
    for label in ("Revenue minus entered costs (profit)", "Revenue growth", "Liquidity (current ratio)", "Financial health (Altman Z'')"):
        r = find_row(ws, label)
        assert r[1].value == "not available" and r[5].value, label
    assert find_row(ws, "Revenue")[1].value == 1000


def test_management_summary_has_every_section_and_comparison_colours_by_meaning(client):
    load_all(client)
    wb = wb_of(client)
    ms = wb["Management summary"]
    head = next(i for i, r in enumerate(cells(ms), start=1) if r[0] == "Module")
    assert [c.value for c in ms[head]][:4] == ["Module", "Section", "Severity", "Text"] and ms.freeze_panes == f"A{head + 1}"
    sections = {r[1] for r in cells(ms)[head:] if r[1]}
    assert {"Executive summary", "Key finding", "Positive indicator", "Risk indicator", "Recommended action (short term)", "Limit"} <= sections
    assert ms.column_dimensions["D"].width >= 100 and ms.conditional_formatting
    pc = wb["Period comparison"]
    h = next(i for i, r in enumerate(cells(pc), start=1) if r[0] == "Module")
    assert [c.value for c in pc[h]][:10] == ["Module", "Metric", "Previous period", "Current period", "Previous value", "Current value", "Change (unit of metric)", "Change (%)", "Unit", "Direction"]
    assert pc.freeze_panes == f"A{h + 1}"
    rows = {(r[0], r[1]): r for r in cells(pc)[h:]}
    assert rows[("KPI", "Costs")][9] == "worse" and rows[("KPI", "Revenue")][9] == "better"
    near(rows[("KPI", "Revenue")][7], (197200 - 186500) / 186500 * 100, 6e-3)
    assert rows[("Unit economics", "Churn rate")][9] == "worse"
    assert rows[("Pricing", [k[1] for k in rows if k[0] == "Pricing"][0])][9] in (None, "")                                    # not available row has no direction
    assert any("(not available)" in str(k[1]) for k in rows if k[0] == "Customer journey" or k[0] == "Voice of customer")
    rules = [str(r.formula) for rng in pc.conditional_formatting for r in rng.rules]
    assert any('"worse"' in f for f in rules) and any('"better"' in f for f in rules)
    assert pc["G{}".format(h + 1)].number_format == "#,##0.00"


def test_data_and_results_sheets_are_independent_and_record_source_period_currency(client):
    load_all(client)
    wb = wb_of(client)
    for m in ORDER:
        d, r = wb[f"{m} data"], wb[f"{m} results"]
        cols = [c.name for c in MODULES[m].columns]
        assert [c.value for c in d[1]][: len(cols)] == cols and d.freeze_panes == "A2", m
        rec = d.cell(row=1, column=len(cols) + 2).value
        assert rec.startswith("Record of this data: Source: csv. Period: ") and "Currency: NOK." in rec, m
        assert d.cell(row=1, column=1).comment and "required" in d.cell(row=1, column=1).comment.text or "optional" in d.cell(row=1, column=1).comment.text
        assert len(r._charts) >= 1 and r["A1"].value == MODULES[m].en + " - results", m
    kpi_d = wb["kpi data"]
    assert kpi_d["B2"].value == 180000 and kpi_d["B2"].number_format == "#,##0.##"
    assert "Period: 2026-01 to 2026-03" in wb["kpi data"]["G1"].value
    assert wb["kpi results"]["A2"].value.startswith("Source: csv. Period: 2026-01 to 2026-03. Currency: NOK. Amounts in NOK.")
    k = cells(wb["kpi results"])
    near(k[3][4], (180000 - 132000) / 180000 * 100, 6e-3)                                                   # Jan margin in percent
    assert wb["kpi results"].conditional_formatting and wb["risk results"].conditional_formatting
    risk = wb["risk results"]
    assert "screening signal" in risk["C3"].value
    summ = cells(wb["Summary"])
    assert summ[0][5:7] == ["Period", "Currency"] and summ[1][6] == "NOK"
    for ws in wb:
        if ws.title.endswith(" results") or ws.title.endswith(" data"):
            assert max((ws.column_dimensions[c].width or 0) for c in "AB") >= 10, ws.title


def test_percent_and_unit_formats_in_results(client):
    load_all(client)
    wb = wb_of(client)
    k = wb["kpi results"]
    assert k["D5"].number_format == "0.0\"%\"" and k["B5"].number_format == "#,##0 \"NOK\"" and k["D3"].value == "Revenue growth (%)"
    assert wb["risk results"]["B5"].number_format == "0.00"
    assert "Return on ad spend (x)" in [c.value for c in wb["campaign results"][3]]


def test_sample_only_workbook_is_marked_everywhere(client):
    for m in ("kpi", "risk"):
        rows = client.get(f"{B}/demo/{m}", headers=A).json()["rows"]
        assert client.put(f"{B}/datasets/{m}", headers=A, json={"rows": rows, "source": "demo"}).json()["saved"]
    wb = wb_of(client)
    ws = wb["Executive Dashboard"]
    assert any(c.value and str(c.value).startswith("SAMPLE DATA") for r in ws.iter_rows(max_row=5) for c in r)
    assert ws.sheet_properties.tabColor is not None and wb["kpi data"].sheet_properties.tabColor is not None and wb["kpi results"].sheet_properties.tabColor is not None
    assert "SAMPLE DATA" in str(wb["kpi data"].cell(row=2, column=len(MODULES["kpi"].columns) + 2).value)
    assert "SAMPLE DATA" in wb["kpi results"]["A2"].value
    assert any("SAMPLE" in str(c.value) for r in wb["Management summary"].iter_rows(max_row=4) for c in r)


def test_real_data_workbook_does_not_include_sample_sheets(client):
    rows = client.get(f"{B}/demo/kpi", headers=A).json()["rows"]
    client.put(f"{B}/datasets/kpi", headers=A, json={"rows": rows, "source": "demo"})
    client.put(f"{B}/datasets/voc", headers=A, json={"rows": [{"theme": "Staff", "score": "4", "scale_max": "5"}]})
    wb = wb_of(client)
    assert "kpi data" not in wb.sheetnames and "voc data" in wb.sheetnames and "SAMPLE" not in text(wb)


def test_advisor_workbook_keeps_its_sheets_after_the_dashboard(client):
    load_all(client)
    wb = wb_of(client, "/advisor/export/xlsx")
    assert wb.sheetnames[:3] == ["Executive Dashboard", "Management summary", "Period comparison"]
    assert wb.sheetnames[3:11] == ["Business Advisor", "Action Plan", "Advisor summary", "Advisor findings", "Advisor plan", "Advisor metrics", "Advisor data quality", "Advisor forecast"]
    assert all(f"{m} data" in wb.sheetnames for m in ORDER)


def test_incomplete_modules_still_export_without_zero_or_dict_dumps(client):
    client.put(f"{B}/datasets/behavior", headers=A, json={"rows": [{"cohort": "a", "period_offset": "1", "active_users": "5"}, {"cohort": "a", "period_offset": "2", "active_users": "4"}]})
    client.put(f"{B}/datasets/kpi", headers=A, json={"rows": [{"period": "2026-01", "revenue": "10"}]})
    wb = wb_of(client)
    t = text(wb)
    assert "{" not in t and "'id'" not in t and "None" not in t
    pc = {(r[0], r[1]): r for r in cells(wb["Period comparison"])}
    assert any(k[0] == "KPI" and "(not available)" in str(k[1]) for k in pc)
    ms = cells(wb["Management summary"])
    assert any(r[0] == "Customer behaviour (cohort retention)" and r[1] == "Missing information" for r in ms)


def test_export_isolated_per_tenant_and_needs_login(client):
    load_all(client)
    client.put(f"{B}/datasets/voc", headers=C, json={"rows": [{"theme": "Only C", "score": "3"}]})
    wb = wb_of(client, headers=C)
    assert wb.sheetnames == ["Executive Dashboard", "Management summary", "Period comparison", "Summary", "voc data", "voc results"]
    assert "Fjordbakeri" not in text(wb) and "Only C" in text(wb)
    assert client.post(f"{B}/export/xlsx").status_code == 401


# ---------------------------------------------------------------- v0.3.35: management workbook structure and integrity
def raw_bytes(client, path="/advisor/export/xlsx", headers=A):
    r = client.post(f"{B}{path}", headers=headers)
    assert r.status_code == 200, r.text
    return base64.b64decode(r.json()["contentBase64"])


def test_management_workbook_order_formats_charts_and_widths(client):
    import warnings
    import zipfile
    load_all(client)
    data = raw_bytes(client)
    z = zipfile.ZipFile(io.BytesIO(data))
    assert z.testzip() is None
    from xml.dom import minidom
    for n in z.namelist():
        if n.endswith(".xml") or n.endswith(".rels"):
            minidom.parseString(z.read(n))                                                    # every part is well-formed XML
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        wb = load_workbook(io.BytesIO(data))                                                   # re-loads without any warning
    names = wb.sheetnames
    assert names[0] == "Executive Dashboard" and names[3:5] == ["Business Advisor", "Action Plan"] and "Advisor forecast" in names
    assert all(f"{m} data" in names and f"{m} results" in names for m in ORDER)
    # no formula errors, no real formulas from user text, no negative or missing widths
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                assert not (isinstance(c.value, str) and c.value.startswith("#") and c.value.endswith(("!", "?", "A"))), (ws.title, c.coordinate, c.value)
                assert c.data_type != "f", (ws.title, c.coordinate)
        for letter, d in ws.column_dimensions.items():
            assert d.width is None or 0 < d.width <= 120, (ws.title, letter, d.width)
    assert sum(len(ws._charts) for ws in wb.worksheets) >= 10
    assert len(wb["Executive Dashboard"]._charts) >= 1 and len(wb["Advisor forecast"]._charts) == 0       # fixture: 3 months, forecast withheld, so no chart
    # currency and percentage formats
    k = wb["kpi results"]
    assert k["B5"].number_format == '#,##0 "NOK"' and k["D5"].number_format == '0.0"%"'
    assert any(len(ws.conditional_formatting) > 0 for ws in wb.worksheets)
    # Business Advisor: summary, findings with evidence, conflicts, risk alerts
    ba = text(wb).split("BIAP Business Advisor", 1)
    ws = wb["Business Advisor"]
    t = " ".join(str(c.value) for r in ws.iter_rows() for c in r if c.value is not None)
    assert "Executive summary" in t and "Conflict between modules" in t and "Risk alerts" in t and "Evidence [period; basis; calculation; source]" in t
    assert "calculated" in t and "saved data" in t and "Cannot assess" not in t.replace("Cannot assess:", "")       # all six relationships are assessable with the fixtures
    # Action Plan: three horizons available, owner left blank, evidence present
    ap = [[c.value for c in r] for r in wb["Action Plan"].iter_rows()]
    hdr = next(i for i, r in enumerate(ap) if r[0] == "Horizon")
    first_table = []
    for r in ap[hdr + 1:]:
        if not any(r):
            break                                                                                        # the v2 four-horizon table follows after a blank row
        first_table.append(r)
    body = [r for r in first_table if r[0] and str(r[0]).startswith(("Short", "Medium", "Long"))]
    assert body and all(r[5] in (None, "") and r[4] for r in body)
    assert any(str(r[0]).startswith("Medium") for r in body)
    # source, period and currency are recorded on the data and result sheets
    assert "Source:" in text(wb) and "Currency: NOK" in text(wb)


def test_workbook_marks_demo_company_and_converts_with_libreoffice_when_available(client, tmp_path):
    import shutil
    import subprocess
    rows = client.get(f"{B}/demo/kpi", headers=A).json()["rows"]
    client.put(f"{B}/profile", headers=A, json={"currency": "NOK"})
    client.put(f"{B}/datasets/kpi", headers=A, json={"rows": rows, "source": "demo"})
    data = raw_bytes(client)
    wb = load_workbook(io.BytesIO(data))
    assert "SAMPLE DATA" in text(wb) and wb["Business Advisor"].sheet_properties.tabColor is not None and "demo (sample)" in text(wb)
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        import pytest
        pytest.skip("LibreOffice is not installed on this machine; the 'opens in a spreadsheet application' check was not run")
    f = tmp_path / "report.xlsx"
    f.write_bytes(data)
    subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", str(tmp_path), str(f)], check=True, timeout=180, capture_output=True)
    assert (tmp_path / "report.pdf").stat().st_size > 1000
