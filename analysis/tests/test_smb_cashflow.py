"""SMB V2 Cash Flow module (tenth module). Every expected number below is a HAND CALCULATION written in the test, not read back from the code."""
import base64
import io
import os

import pytest
from fastapi.testclient import TestClient

from global_markets.smb import cashflow, dashboard, demo_company as D, fields, importer, import_plan, modules, store as st, templates
from global_markets.smb.fields import MODULES, ORDER


def row(period, opening=None, closing=None, infl=None, outf=None, op=None, inv=None, fin=None, cur="NOK"):
    return {"period": period, "currency": cur, "opening_cash": opening, "closing_cash": closing, "cash_inflows": infl, "cash_outflows": outf,
            "operating_cf": op, "investing_cf": inv, "financing_cf": fin}


# ---------------------------------------------------------------- contract
def test_cashflow_is_the_tenth_module_with_basic_fields_templates_and_spec():
    assert ORDER[-1] == "cashflow" and len(ORDER) == 10
    spec = fields.spec("cashflow")
    names = [c["name"] for c in spec["columns"]]
    assert names == ["period", "currency", "opening_cash", "cash_inflows", "cash_outflows", "operating_cf", "investing_cf", "financing_cf", "closing_cash"]
    assert [c["name"] for c in spec["columns"] if c["required"]] == ["period"] and spec["anyOf"] == [["closing_cash", "opening_cash"]]
    assert {c["name"] for c in spec["columns"] if c["basic"]} == set(fields.BASIC["cashflow"])
    assert all(c["unlocks"] for c in spec["columns"] if not c["required"])
    csv = templates.csv_template("cashflow")
    assert csv.splitlines()[0] == ",".join(names)
    assert importer.from_csv("cashflow", csv.encode())["ok"]
    assert "Cash flow (`cashflow`)" in templates.guide_markdown()
    assert "cashflow" in templates.guide_markdown() and "## Cash flow (`cashflow`)" in templates.guide_markdown()


def test_optional_risk_fields_are_optional_and_existing_risk_data_stays_valid():
    old = {"period": "2025", "currency": "NOK", "current_assets": 950000, "current_liabilities": 620000, "retained_earnings": 410000, "operating_income": 260000,
           "total_assets": 2100000, "total_liabilities": 1250000, "total_equity": 850000}
    res = importer.from_records("risk", [old])
    assert res["ok"], res["issues"]
    for k in ("depreciation_amortization", "total_debt", "market_value_equity"):
        assert not next(c for c in MODULES["risk"].columns if c.name == k).required
    # the Altman Z'' formula of modules.py/ratios.py is unchanged: hand calculation
    wc, ta, tl = 950000 - 620000, 2100000, 1250000
    z = 6.56 * wc / ta + 3.26 * 410000 / ta + 6.72 * 260000 / ta + 1.05 * 850000 / tl
    assert modules.compute("risk", res["rows"])["years"][0]["altman"]["value"] == pytest.approx(z, abs=1e-4)


# ---------------------------------------------------------------- formulas
def test_net_change_three_routes_and_reconciliation_ok():
    # opening 100,000 + inflows 50,000 - outflows 40,000 = 110,000; operating 12,000 + investing -3,000 + financing 1,000 = 10,000
    res = cashflow.compute([row("2026-01", 100000, 110000, 50000, 40000, 12000, -3000, 1000)])
    p = res["periods"][0]
    assert p["netChange"] == 10000 and p["netChangeBasis"] == "closing minus opening"
    assert p["reconciliation"]["status"] == "ok" and p["reconciliation"]["difference"] == 0 and len(p["reconciliation"]["routes"]) == 3


def test_mismatch_is_reported_and_never_corrected():
    # closing - opening = 9,000 but inflows - outflows = 10,000 -> difference 1,000 (> 1 unit rounding tolerance)
    res = cashflow.compute([row("2026-01", 100000, 109000, 50000, 40000)])
    p = res["periods"][0]
    assert p["reconciliation"]["status"] == "mismatch" and p["reconciliation"]["difference"] == 1000
    assert p["closing_cash"] == 109000 and p["opening_cash"] == 100000                      # entered figures untouched
    assert [w["id"] for w in res["warnings"]] == ["reconciliation_mismatch"] and "never corrected" in p["reconciliation"]["rule"]
    # within rounding (difference 0.5 <= 1) is fine
    assert cashflow.compute([row("2026-01", 100000, 110000.5, 50000, 40000)])["periods"][0]["reconciliation"]["status"] == "ok"


def test_closing_only_row_is_enough_and_net_comes_from_consecutive_closings():
    res = cashflow.compute([row("2026-01", closing=100000), row("2026-02", closing=95000)])
    assert res["periods"][0]["netChange"] is None                                           # first period: nothing to compare with, never 0
    assert res["periods"][1]["netChange"] == -5000 and "previous period closing" in res["periods"][1]["netChangeBasis"]
    assert res["periods"][1]["reconciliation"]["status"] == "not_checkable"


def test_closing_is_derived_only_when_opening_and_flows_exist_and_is_labelled():
    p = cashflow.compute([row("2026-01", opening=100000, infl=30000, outf=20000)])["periods"][0]
    assert p["closing_cash"] == 110000 and p["closingCashBasis"].startswith("derived")


def test_rows_below_the_minimum_are_listed_and_excluded_never_zeroed():
    res = cashflow.compute([row("2026-01", opening=100000), row("2026-02", closing=50000), row("26-3", closing=1)])
    assert [x["row"] for x in res["invalidRows"]] == [1, 3] and [p["period"] for p in res["periods"]] == ["2026-02"]
    assert cashflow.compute([row("2026-01", infl=5, outf=3)])["available"] is False


def test_runway_hand_calculation_and_warning_rule():
    rows = [row("2026-01", 150000, 130000), row("2026-02", 130000, 115000), row("2026-03", 115000, 90000)]
    res = cashflow.compute(rows)
    # average net = (-20,000 - 15,000 - 25,000) / 3 = -20,000; runway = 90,000 / 20,000 = 4.5 months
    assert res["runway"]["averageMonthlyNet"] == -20000 and res["runway"]["value"] == 4.5 and res["runway"]["basis"] == "estimated"
    w = [x for x in res["warnings"] if x["id"] == "low_runway"][0]
    assert w["severity"] == "medium" and "below 6 months" in w["rule"]
    # high below 3 months: closing 50,000, burn 20,000/month -> 2.5
    res = cashflow.compute([row("2026-01", 110000, 90000), row("2026-02", 90000, 70000), row("2026-03", 70000, 50000)])
    assert res["runway"]["value"] == 2.5 and [x["severity"] for x in res["warnings"] if x["id"] == "low_runway"] == ["high"]


def test_no_runway_when_cash_grows_when_fewer_than_three_months_or_when_not_consecutive():
    up = cashflow.compute([row("2026-01", 100, 150), row("2026-02", 150, 190), row("2026-03", 190, 200)])
    assert up["runway"]["value"] is None and "not negative" in up["runway"]["reason"] and not [w for w in up["warnings"] if w["id"] == "low_runway"]
    two = cashflow.compute([row("2026-02", 150000, 130000), row("2026-03", 130000, 110000)])
    assert two["runway"]["value"] is None and "3 consecutive months" in two["runway"]["reason"]
    gap = cashflow.compute([row("2026-01", 150000, 130000), row("2026-03", 130000, 110000), row("2026-04", 110000, 90000)])
    assert gap["runway"]["value"] is None and any("not consecutive" in n for n in gap["notes"])


def test_yearly_row_spreads_net_over_twelve_months_and_zero_cash_gives_zero_runway():
    # net -120,000 in the year -> -10,000 per month; closing 60,000 -> 6 months
    r = cashflow.compute([row("2025", 180000, 60000)])["runway"]
    assert r["averageMonthlyNet"] == -10000 and r["value"] == 6.0
    z = cashflow.compute([row("2026-01", 30000, 20000), row("2026-02", 20000, 10000), row("2026-03", 10000, -5000)])
    assert z["runway"]["value"] == 0.0 and "negative_closing_cash" in [w["id"] for w in z["warnings"]]


def test_operating_cf_negative_warnings_and_closing_below_opening():
    rows = [row(f"2026-0{i}", 100000 - (i - 1) * 1000, 100000 - i * 1000, op=-500) for i in (1, 2, 3)]
    res = cashflow.compute(rows)
    ids = {w["id"]: w for w in res["warnings"]}
    assert ids["negative_operating_cf"]["severity"] == "high" and ids["negative_operating_cf"]["values"]["consecutive"] == 3
    assert ids["closing_below_opening"]["severity"] == "medium"
    one = cashflow.compute([row("2026-01", 100, 150, op=10), row("2026-02", 150, 160, op=-5)])
    assert [w["severity"] for w in one["warnings"] if w["id"] == "negative_operating_cf"] == ["medium"]


def test_chain_break_between_consecutive_periods_is_a_warning():
    res = cashflow.compute([row("2026-01", 100000, 110000), row("2026-02", 105000, 120000)])
    assert res["periods"][1]["chain"] == {"status": "break", "previousPeriod": "2026-01", "previousClosing": 110000, "difference": -5000}
    assert "chain_break" in [w["id"] for w in res["warnings"]]


def test_split_totals_and_free_cash_flow():
    res = cashflow.compute([row("2026-01", 100, 112, op=20, inv=-5, fin=-3), row("2026-02", 112, 120, op=15, inv=-4, fin=-3)])
    s = res["summary"]
    assert (s["operatingCfTotal"], s["investingCfTotal"], s["financingCfTotal"]) == (35, -9, -6) and s["freeCashFlow"] == 26      # 20-5 + 15-4
    assert s["netChangeTotal"] == 20 and s["cashChangeOverSpan"] == 20                       # (112-100) + (120-112); 120 - 100
    m = {x["id"]: x for x in res["metrics"]}
    assert m["free_cash_flow"]["formula"] and m["runway_months"]["basis"] == "estimated" and m["operating_cf_total"]["basis"] == "calculated"
    only_op = cashflow.compute([row("2026-01", 100, 112, op=20)])
    assert {x["id"]: x for x in only_op["metrics"]}["free_cash_flow"]["value"] is None       # investing not entered: not zero


# ---------------------------------------------------------------- demo company chain
def test_demo_cash_flow_chains_reconciles_and_ties_to_financial_health():
    rows = D.validated_rows()["cashflow"]
    assert [r["period"] for r in rows] == D.MONTHS
    risk = {r["period"]: r for r in D.validated_rows()["risk"]}
    assert rows[0]["opening_cash"] == risk["2024"]["cash"] == 220000 and rows[-1]["closing_cash"] == risk["2025"]["cash"] == 260000
    for a, b in zip(rows, rows[1:]):
        assert b["opening_cash"] == a["closing_cash"]                                        # month to month chain
    for r in rows:
        assert r["opening_cash"] + r["cash_inflows"] - r["cash_outflows"] == r["closing_cash"]
        assert r["opening_cash"] + r["operating_cf"] + r["investing_cf"] + r["financing_cf"] == r["closing_cash"]
        assert r["closing_cash"] > 0
    kpi = D.validated_rows()["kpi"]
    # operating cash flow = revenue - costs - interest/tax/working capital (80,000 a year): hand calculation of the annual figure
    assert sum(r["operating_cf"] for r in rows) == sum(k["revenue"] - k["costs"] for k in kpi) - 80000 == 260000 - 80000
    assert sum(r["investing_cf"] for r in rows) == -60000 and sum(r["financing_cf"] for r in rows) == 22000 - 102000
    res = cashflow.compute(rows)
    assert all(p["reconciliation"]["status"] == "ok" for p in res["periods"]) and not [w for w in res["warnings"] if w["id"] in ("chain_break", "reconciliation_mismatch")]
    assert res["summary"]["netChangeTotal"] == 40000 and res["runway"]["value"] is None


# ---------------------------------------------------------------- import
def test_norwegian_names_and_columns_are_detected():
    for name in ("Kontantstrøm", "Likviditet", "kontantstrom", "Cash flow"):
        assert import_plan._module_from_name(name) == "cashflow", name
    hdr = ["Periode", "Inngående kontanter", "Innbetalinger", "Utbetalinger", "Utgående kontanter"]
    mod, score, _ = import_plan.detect_module(hdr)
    assert mod == "cashflow"
    res = importer.normalize("cashflow", hdr, [["2026-01", "100 000", "50 000", "40 000", "110 000"]])
    assert res["ok"] and res["rows"][0]["closing_cash"] == 110000 and res["rows"][0]["cash_inflows"] == 50000


def test_csv_without_any_balance_column_is_rejected_and_duplicates_flagged():
    bad = importer.from_csv("cashflow", b"period,cash_inflows,cash_outflows\n2026-01,5,3\n")
    assert not bad["ok"] and "closing_cash or opening_cash" in bad["missingColumns"]
    dup = importer.from_csv("cashflow", b"period,closing_cash\n2026-01,5\n2026-01,6\n")
    assert [i["code"] for i in dup["issues"]] == ["duplicate_row"]


# ---------------------------------------------------------------- dashboard
def test_cash_tile_uses_only_the_cashflow_module_never_profit():
    kpi = {"rows": [{"period": "2026-01", "revenue": 1000.0, "costs": 400.0}], "confirmed": True, "source": "manual"}
    t = dashboard.tiles({"kpi": kpi}, "NOK")
    assert t["cash"]["value"] is None and "not a substitute" in t["cash"]["reason"] and t["profit"]["value"] == 600
    cf = {"rows": [row("2026-01", 150000, 130000), row("2026-02", 130000, 115000), row("2026-03", 115000, 90000)], "confirmed": True, "source": "manual"}
    t = dashboard.tiles({"kpi": kpi, "cashflow": cf}, "NOK")
    assert t["cash"]["value"] == 90000 and t["cash"]["from"] == "cashflow" and t["cash"]["period"] == "2026-03"
    assert t["cashRunway"]["value"] == 4.5 and t["cashRunway"]["unit"] == "months" and t["cash"]["extra"]["warnings"] == 2          # low runway + closing below opening


def test_dashboard_lists_ten_modules():
    full = {m: {"rows": rows, "confirmed": True, "source": "demo"} for m, rows in D.validated_rows().items()}
    d = dashboard.build(full, {"currency": "NOK"})
    assert [m["id"] for m in d["modules"]] == list(ORDER) and next(m for m in d["modules"] if m["id"] == "cashflow")["status"] == "analysed"
    assert d["tiles"]["cash"]["value"] == 260000


# ---------------------------------------------------------------- routes: standard CRUD, export, isolation
@pytest.fixture()
def client(monkeypatch, tmp_path):
    k = tmp_path / "master.key"
    k.write_text(st.generate_key_text())
    os.chmod(k, 0o600)
    monkeypatch.setenv("BIAP_GLOBAL_DATA_DIR", str(tmp_path / "gdata"))
    monkeypatch.setenv("SMB_MODULES_ENABLED", "1")
    monkeypatch.setenv(st.KEY_ENV, str(k))
    monkeypatch.delenv("BIAP_AUTH_JWT_SECRET", raising=False)
    from global_api_server import app
    return TestClient(app)


B = "/global/smb"
A, C = {"Authorization": "Bearer tenant-a"}, {"Authorization": "Bearer tenant-c"}


def test_standard_routes_work_for_cashflow_and_another_account_cannot_read_it(client):
    rows = [row("2026-01", 150000, 130000), row("2026-02", 130000, 115000), row("2026-03", 115000, 90000)]
    r = client.put(f"{B}/datasets/cashflow", headers=A, json={"rows": rows, "source": "manual", "confirmed": True})
    assert r.status_code == 200 and r.json()["saved"], r.text
    res = client.post(f"{B}/compute/cashflow", headers=A).json()
    assert res["module"] == "cashflow" and res["runway"]["value"] == 4.5
    assert any(m["id"] == "cashflow" for m in client.get(f"{B}/spec", headers=A).json()["modules"])
    assert client.get(f"{B}/templates/cashflow.csv", headers=A).text == templates.csv_template("cashflow")
    assert client.get(f"{B}/datasets/cashflow", headers=C).status_code == 404                   # tenant isolation
    assert client.post(f"{B}/compute/cashflow", headers=C).json().get("available") is False
    assert client.get(f"{B}/datasets/cashflow").status_code == 401                               # no token


def test_excel_export_has_cashflow_data_and_results_sheets_with_a_chart(client):
    rows = D.validated_rows()
    for m in ("kpi", "cashflow"):
        assert client.put(f"{B}/datasets/{m}", headers=A, json={"rows": rows[m], "source": "manual", "confirmed": True}).json()["saved"]
    out = client.post(f"{B}/export/xlsx", headers=A).json()
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(base64.b64decode(out["contentBase64"])))
    assert "cashflow data" in wb.sheetnames and "cashflow results" in wb.sheetnames
    assert len(wb["cashflow results"]._charts) == 1
    data = [[c.value for c in r] for r in wb["cashflow data"].iter_rows(min_row=1, max_row=3)]
    assert data[0][:3] == ["period", "currency", "opening_cash"] and data[1][2] == 220000
    assert "never derived from accounting profit" in " ".join(str(c.value) for r in wb["cashflow results"].iter_rows() for c in r if c.value)
