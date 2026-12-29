"""SMB end to end on the shipped fixtures (Fjordbakeri AS samples and the per-module templates), through the real routes.

Expected values are computed here from the raw figures with plain arithmetic; none are read from the modules' own output.
"""
import base64
import io
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from global_markets.smb import importer, store as st
from global_markets.smb.fields import ORDER
from test_smb_core import STATEMENT, _pdf

B = "/global/smb"
A, C = {"Authorization": "Bearer tenant-a"}, {"Authorization": "Bearer tenant-c"}
DOCS = Path(__file__).resolve().parents[2] / "docs" / "smb"
FIXTURE = {m: (DOCS / ("samples" if m in ("risk", "kpi") else "templates") / f"{m}.csv") for m in ORDER}
XLSX = DOCS / "samples" / "BIAP_SMB_templates.xlsx"
PDF = DOCS / "samples" / "sample_accounts_2025.pdf"


def b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def near(a, b, tol=1e-3):
    assert a is not None and abs(a - b) <= tol, (a, b)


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


def put_csv(client, module, headers=A):
    return client.put(f"{B}/datasets/{module}", headers=headers, json={"filename": f"{module}.csv", "contentBase64": b64(FIXTURE[module].read_bytes())}).json()


def compute(client, module, headers=A):
    return client.post(f"{B}/compute/{module}", headers=headers).json()


# ---------------------------------------------------------------- risk: raw figures by hand, CSV and Excel give the same answer
R25 = dict(ca=950000, cl=620000, re=410000, ebit=260000, ta=2100000, tl=1250000, te=850000, rev=3400000, gp=1500000, ni=190000, intr=38000, cash=260000, inv=180000, ds=140000)
R24 = dict(ca=880000, cl=600000, re=330000, ebit=210000, ta=1980000, tl=1210000, te=770000, rev=3050000, gp=1350000, ni=150000, intr=41000, cash=220000, inv=170000, ds=140000)


def z2(f):
    return 6.56 * (f["ca"] - f["cl"]) / f["ta"] + 3.26 * f["re"] / f["ta"] + 6.72 * f["ebit"] / f["ta"] + 1.05 * f["te"] / f["tl"]


def check_risk(res):
    y25, y24 = res["years"][0], res["years"][1]
    assert (y25["period"], y24["period"]) == ("2025", "2024")
    near(y25["altman"]["value"], z2(R25), 1e-3)
    near(y24["altman"]["value"], z2(R24), 1e-3)
    assert abs(z2(R25) - 3.2133) < 1e-3 and abs(z2(R24) - 2.8519) < 1e-3          # the figures quoted in the sample README
    assert y25["altman"]["zone"] == "safe" and y24["altman"]["zone"] == "safe"
    near(res["trend"]["zChange"], z2(R25) - z2(R24), 2e-4)
    f = R25
    want = {"current_ratio": f["ca"] / f["cl"], "quick_ratio": (f["ca"] - f["inv"]) / f["cl"], "cash_ratio": f["cash"] / f["cl"], "gross_margin": f["gp"] / f["rev"],
            "operating_margin": f["ebit"] / f["rev"], "net_margin": f["ni"] / f["rev"], "equity_ratio": f["te"] / f["ta"], "liabilities_to_assets": f["tl"] / f["ta"],
            "debt_to_equity": f["tl"] / f["te"], "interest_coverage": f["ebit"] / f["intr"], "ebit_to_debt_service": f["ebit"] / f["ds"]}
    got = {m["id"]: m["value"] for m in y25["ratios"]}
    assert set(got) == set(want)
    for k, v in want.items():
        near(got[k], v, 1e-4)


def test_risk_by_hand_csv_and_excel_agree_with_independent_arithmetic(client):
    row = lambda f, p: {"period": p, "currency": "NOK", "current_assets": str(f["ca"]), "current_liabilities": str(f["cl"]), "retained_earnings": str(f["re"]),
                        "operating_income": str(f["ebit"]), "total_assets": str(f["ta"]), "total_liabilities": str(f["tl"]), "total_equity": str(f["te"]), "revenue": str(f["rev"]),
                        "gross_profit": str(f["gp"]), "net_income": str(f["ni"]), "interest_expense": str(f["intr"]), "cash": str(f["cash"]), "inventory": str(f["inv"]), "debt_service": str(f["ds"])}
    manual = client.put(f"{B}/datasets/risk", headers=A, json={"rows": [row(R25, "2025"), row(R24, "2024")]}).json()
    assert manual["saved"] and manual["source"] == "manual"
    check_risk(compute(client, "risk"))
    csv_out = put_csv(client, "risk")
    assert csv_out["saved"] and csv_out["source"] == "csv" and csv_out["rowCount"] == 2
    check_risk(compute(client, "risk"))
    xl = client.put(f"{B}/datasets/risk", headers=A, json={"filename": "t.xlsx", "contentBase64": b64(XLSX.read_bytes())}).json()
    assert xl["saved"] and xl["source"] == "xlsx"
    check_risk(compute(client, "risk"))


def test_pdf_extraction_has_twelve_fields_and_nothing_is_saved_until_confirmed(client):
    ext = client.post(f"{B}/pdf/extract", headers=A, json={"contentBase64": b64(PDF.read_bytes())}).json()
    assert ext["confirmationRequired"] is True and len(ext["fields"]) == 12
    want = {"total_assets": R25["ta"], "current_assets": R25["ca"], "current_liabilities": R25["cl"], "total_equity": R25["te"], "total_liabilities": R25["tl"],
            "retained_earnings": R25["re"], "operating_income": R25["ebit"], "revenue": R25["rev"], "net_income": R25["ni"], "interest_expense": R25["intr"], "cash": R25["cash"], "inventory": R25["inv"]}
    assert {k: v["value"] for k, v in ext["fields"].items()} == want
    assert client.get(f"{B}/datasets", headers=A).json()["datasets"] == {}
    row = {"period": "2025", "currency": "NOK", **want}
    assert client.put(f"{B}/datasets/risk", headers=A, json={"rows": [row], "source": "pdf"}).status_code == 422
    assert client.get(f"{B}/datasets", headers=A).json()["datasets"] == {}
    assert client.put(f"{B}/datasets/risk", headers=A, json={"rows": [row], "source": "pdf", "confirmed": True}).json()["saved"] is True
    near(compute(client, "risk")["years"][0]["altman"]["value"], z2(R25), 1e-3)


# ---------------------------------------------------------------- the other eight modules, CSV upload, hand-computed expectations
def test_kpi(client):
    assert put_csv(client, "kpi")["saved"]
    rows = [("2026-01", 180000, 132000, 420, 175000), ("2026-02", 186500, 136000, 431, 175000), ("2026-03", 197200, 140500, 455, 180000)]
    res = compute(client, "kpi")
    assert [p["period"] for p in res["periods"]] == [r[0] for r in rows]
    for i, (p, (_, rev, cost, cust, tgt)) in enumerate(zip(res["periods"], rows)):
        near(p["marginPct"], (rev - cost) / rev * 100, 6e-3)
        near(p["revenuePerCustomer"], rev / cust, 1e-3)
        near(p["targetAttainmentPct"], rev / tgt * 100, 6e-3)
        if i:
            near(p["growthPct"], (rev - rows[i - 1][1]) / rows[i - 1][1] * 100, 6e-3)
    assert res["periods"][0]["growthPct"] is None


def test_pricing(client):
    assert put_csv(client, "pricing")["saved"]
    res = {p["product"]: p for p in compute(client, "pricing")["products"]}
    qty, rev = 120 + 140, 650 * 120 + 600 * 140
    avg = rev / qty
    near(res["Haircut"]["averagePrice"], avg, 1e-3)
    near(res["Haircut"]["unitMargin"], avg - 210, 1e-3)
    near(res["Haircut"]["marginPct"], (avg - 210) / avg * 100, 6e-3)
    near(res["Haircut"]["priceVsCompetitorPct"], (avg / 690 - 1) * 100, 6e-3)
    near(res["Colour"]["unitMargin"], 1450 - 520)
    assert res["Haircut"]["elasticity"] is None and res["Colour"]["elasticity"] is None       # too few observations: not guessed


def test_unit_economics(client):
    assert put_csv(client, "unit_economics")["saved"]
    m = {x["id"]: x["value"] for x in compute(client, "unit_economics")["metrics"]}
    spend, new, rev, active, churned, var = 24000 + 26000, 60 + 58, 180000 + 186500, 420 + 462, 18 + 20, 72000 + 74000
    cac, arpu, churn, margin = spend / new, rev / active, churned / active, (rev - var) / rev
    ltv = arpu * margin / churn
    near(m["cac"], cac, 1e-3), near(m["arpu"], arpu, 1e-3), near(m["churn_rate"], churn, 1e-4), near(m["contribution_margin"], margin, 1e-4)
    near(m["ltv"], ltv, 1e-2), near(m["ltv_to_cac"], ltv / cac, 1e-3), near(m["payback_periods"], cac / (arpu * margin), 1e-3)


def test_campaign(client):
    assert put_csv(client, "campaign")["saved"]
    ch = {c["channel"]: c for c in compute(client, "campaign")["channels"]}
    near(ch["Google Ads"]["roas"], 36000 / 8000), near(ch["Instagram"]["roas"], 15400 / 4000)
    near(ch["Google Ads"]["ctrPct"], 1300 / 52000 * 100, 6e-3), near(ch["Instagram"]["ctrPct"], 900 / 90000 * 100, 6e-3)
    near(ch["Google Ads"]["cpc"], 8000 / 1300, 1e-3), near(ch["Google Ads"]["cpa"], 8000 / 40), near(ch["Instagram"]["cpa"], 4000 / 22, 1e-3)


def test_governance(client):
    assert put_csv(client, "governance")["saved"]
    res = compute(client, "governance")
    st_ = {i["kpi"]: i["status"] for i in res["items"]}
    # satisfaction 4.3 vs 4.5 (higher is better): 4.4 % short of target -> within 10 % -> at risk. No-show 7.5 vs 5 (lower is better): 50 % over -> off track.
    assert abs(0.2 / 4.5 - 0.0444) < 1e-3 and abs(2.5 / 5 - 0.5) < 1e-9
    assert st_ == {"Customer satisfaction": "at_risk", "No-show rate": "off_track"} and res["counts"] == {"at_risk": 1, "off_track": 1}


def test_journey(client):
    assert put_csv(client, "journey")["saved"]
    res = compute(client, "journey")
    users = [1000, 320, 190, 70]
    for i, s in enumerate(res["stages"]):
        near(s["fromFirstPct"], users[i] / users[0] * 100, 6e-3)
        if i:
            near(s["stepConversionPct"], users[i] / users[i - 1] * 100, 6e-3)
            near(s["dropOffPct"], (users[i - 1] - users[i]) / users[i - 1] * 100, 6e-3)
    drops = [(users[i - 1] - users[i]) / users[i - 1] for i in (1, 2, 3)]
    assert res["largestDropOff"] == ["Booking started", "Booking paid", "Repeat booking"][drops.index(max(drops))]


def test_voc(client):
    assert put_csv(client, "voc")["saved"]
    res = compute(client, "voc")
    got = {t["theme"]: t["scorePct"] for t in res["themes"]}
    for theme, score in (("Waiting time", 3.8), ("Staff", 4.7), ("Price", 3.9)):
        near(got[theme], score / 5 * 100, 6e-3)
    assert res["lowestTheme"] == "Waiting time"


def test_behavior(client):
    assert put_csv(client, "behavior")["saved"]
    res = {c["cohort"]: c for c in compute(client, "behavior")["cohorts"]}
    assert res["2026-01"]["size"] == 100 and res["2026-02"]["size"] == 90
    near(res["2026-01"]["retentionPct"]["1"], 62 / 100 * 100, 6e-3), near(res["2026-01"]["retentionPct"]["2"], 48 / 100 * 100, 6e-3)
    near(res["2026-02"]["retentionPct"]["1"], 58 / 90 * 100, 6e-3), near(res["2026-02"]["retentionPct"]["0"], 100.0)


def test_every_module_has_an_excel_sheet_that_agrees_with_its_csv(client):
    wb_bytes = b64(XLSX.read_bytes())
    for m in ORDER:
        out = client.put(f"{B}/datasets/{m}", headers=A, json={"filename": "t.xlsx", "contentBase64": wb_bytes}).json()
        assert out["saved"], (m, out["issues"][:2])
        from_xlsx = client.get(f"{B}/datasets/{m}", headers=A).json()["rows"]
        assert from_xlsx == importer.from_csv(m, FIXTURE[m].read_bytes())["rows"], m


# ---------------------------------------------------------------- persistence, replace, isolation, editing
def test_save_get_compute_again_is_equal_and_put_replaces_everything(client):
    put_csv(client, "kpi")
    first = compute(client, "kpi")
    got = client.get(f"{B}/datasets/kpi", headers=A).json()
    assert got["savedAt"] and got["source"] == "csv" and got["confirmed"] is True and len(got["rows"]) == 3
    assert compute(client, "kpi") == first
    rows = got["rows"][:2]
    rows[0]["revenue"] = 1000.0                                                              # the app edits the loaded rows and saves the whole set again
    assert client.put(f"{B}/datasets/kpi", headers=A, json={"rows": rows}).json()["rowCount"] == 2
    after = client.get(f"{B}/datasets/kpi", headers=A).json()
    assert len(after["rows"]) == 2 and after["rows"][0]["revenue"] == 1000.0 and after["source"] == "manual"          # replaced, never appended
    assert client.get(f"{B}/datasets", headers=A).json()["datasets"]["kpi"]["rowCount"] == 2


def test_two_users_never_see_each_others_data(client):
    put_csv(client, "kpi", A)
    assert client.get(f"{B}/datasets/kpi", headers=C).status_code == 404
    assert client.get(f"{B}/datasets", headers=C).json()["datasets"] == {}
    assert compute(client, "kpi", C)["reason"] == "needs_private_data"
    client.put(f"{B}/datasets/kpi", headers=C, json={"rows": [{"period": "2026-01", "revenue": "5"}, {"period": "2026-02", "revenue": "6"}]})
    assert len(client.get(f"{B}/datasets/kpi", headers=A).json()["rows"]) == 3
    assert client.post(f"{B}/export/xlsx", headers={"Authorization": "Bearer tenant-nobody"}).status_code == 422


# ---------------------------------------------------------------- duplicates
def test_duplicate_rows_are_reported_with_row_numbers_and_not_saved(client):
    rows = [{"period": "2026-01", "revenue": "1"}, {"period": "2026-02", "revenue": "2"}, {"period": "2026-01", "revenue": "3"}]
    out = client.put(f"{B}/datasets/kpi", headers=A, json={"rows": rows}).json()
    dup = [i for i in out["issues"] if i["code"] == "duplicate_row"]
    assert out["ok"] is False and out["saved"] is False and len(dup) == 1 and dup[0]["row"] == 3 and "row 1" in dup[0]["message"]
    assert client.get(f"{B}/datasets", headers=A).json()["datasets"] == {}


@pytest.mark.parametrize("module,rows,dup_row", [
    ("campaign", [{"period": "2026-01", "channel": "G", "spend": "1", "conversions": "1"}, {"period": "2026-01", "channel": "I", "spend": "1", "conversions": "1"},
                  {"period": "2026-01", "channel": "g", "spend": "2", "conversions": "1"}], 3),
    ("journey", [{"stage_order": "1", "stage": "a", "users": "9"}, {"stage_order": "2", "stage": "b", "users": "5"}, {"stage_order": "2", "stage": "c", "users": "4"}], 3),
    ("behavior", [{"cohort": "x", "period_offset": "0", "active_users": "9"}, {"cohort": "x", "period_offset": "1", "active_users": "5"}, {"cohort": "x", "period_offset": "1", "active_users": "4"}], 3),
    ("governance", [{"kpi_name": "a", "owner": "o", "target": "1"}, {"kpi_name": "A", "owner": "p", "target": "2"}], 2),
    ("voc", [{"theme": "a", "score": "4"}, {"theme": "a", "score": "3"}, {"theme": "a", "score": "4"}], 3),
    ("pricing", [{"product": "a", "price": "1", "quantity": "2"}, {"product": "a", "price": "2", "quantity": "2"}, {"product": "a", "price": "1", "quantity": "2"}], 3),
    ("unit_economics", [{"period": "2026-01", "marketing_spend": "1", "new_customers": "1", "revenue": "1", "active_customers": "1"}] * 2, 2),
    ("risk", [{"period": "2025"}] * 2, 2),
])
def test_duplicates_in_every_module(module, rows, dup_row):
    out = importer.from_records(module, rows)
    dups = [i for i in out["issues"] if i["code"] == "duplicate_row"]
    assert [d["row"] for d in dups] == [dup_row] and out["ok"] is False


def test_rows_that_merely_look_alike_are_not_duplicates():
    assert not [i for i in importer.from_records("voc", [{"theme": "a", "score": "4"}, {"theme": "a", "score": "3"}])["issues"] if i["code"] == "duplicate_row"]
    assert not [i for i in importer.from_records("campaign", [{"channel": "G", "spend": "1", "conversions": "1"}, {"channel": "G", "spend": "2", "conversions": "1"}])["issues"] if i["code"] == "duplicate_row"]
    for m in ORDER:                                                                          # every shipped fixture is clean
        assert importer.from_csv(m, FIXTURE[m].read_bytes())["ok"], m


# ---------------------------------------------------------------- demo data
def test_demo_route_returns_the_fixtures_for_every_module_and_saves_nothing(client):
    assert client.get(f"{B}/demo/kpi").status_code == 401
    assert client.get(f"{B}/demo/nope", headers=A).status_code == 404
    for m in ORDER:
        d = client.get(f"{B}/demo/{m}", headers=A).json()
        assert d["module"] == m and d["label"] == "Demo data (fictional company)" and d["notes"]
        assert d["rows"] == importer.from_csv(m, FIXTURE[m].read_bytes())["rows"]
        assert client.put(f"{B}/datasets/{m}", headers=A, json={"rows": d["rows"], "dryRun": True}).json()["ok"] is True, m
    assert client.get(f"{B}/datasets", headers=A).json()["datasets"] == {}
    for m in ORDER:
        assert (Path(__file__).resolve().parents[1] / "global_markets" / "smb" / "demo" / f"{m}.csv").read_bytes() == FIXTURE[m].read_bytes()      # byte copies, no edits


# ---------------------------------------------------------------- Excel export
def test_export_needs_saved_data(client):
    assert client.post(f"{B}/export/xlsx").status_code == 401
    r = client.post(f"{B}/export/xlsx", headers=A)
    assert r.status_code == 422 and "nothing to export" in r.json()["detail"]


def test_export_workbook_has_sheets_readable_results_and_native_charts(client):
    for m in ORDER:
        assert put_csv(client, m)["saved"]
    out = client.post(f"{B}/export/xlsx", headers=A).json()
    import re
    assert re.fullmatch(r"BIAP-My-Company-\d{8}\.xlsx", out["filename"])
    wb = load_workbook(io.BytesIO(base64.b64decode(out["contentBase64"])))
    assert wb.sheetnames[:4] == ["Executive Dashboard", "Management summary", "Period comparison", "Summary"]      # v0.3.33: dashboard first
    for m in ORDER:
        assert f"{m} data" in wb.sheetnames and f"{m} results" in wb.sheetnames
    summary = [[c.value for c in r] for r in wb["Summary"].iter_rows()]
    assert summary[0][:4] == ["Module", "Rows", "Source", "Saved"] and len([r for r in summary[1:] if r[1]]) == 10 and "Not investment" in summary[1][4]
    assert [c.value for c in wb["risk data"][1]][:3] == ["period", "currency", "current_assets"] and wb["risk data"].max_row == 3
    for m in ("kpi", "risk", "campaign", "journey", "behavior", "voc", "pricing", "unit_economics", "governance"):
        assert len(wb[f"{m} results"]._charts) >= 1, m
    assert len(wb["kpi results"]._charts) == 2 and len(wb["risk results"]._charts) == 2
    kpi = [[c.value for c in r] for r in wb["kpi results"].iter_rows(min_row=2, max_row=5)]
    assert kpi[1][:3] == ["Period", "Revenue", "Costs"] and kpi[2][0] == "2026-01"
    near(kpi[2][4], (180000 - 132000) / 180000 * 100, 6e-3)                                  # profit margin, in percent
    risk = [[c.value for c in r] for r in wb["risk results"].iter_rows(min_row=3, max_row=5)]
    assert risk[0][0] == "Year" and (risk[1][0], risk[2][0]) == ("2024", "2025")
    near(risk[1][1], z2(R24), 1e-3), near(risk[2][1], z2(R25), 1e-3)
    text = " ".join(str(c.value) for ws in wb for r in ws.iter_rows() for c in r if c.value is not None)
    assert "{" not in text and "'id'" not in text                                           # no raw dict dumps


def test_export_only_contains_saved_modules_and_never_runs_cell_text_as_formula(client):
    client.put(f"{B}/datasets/voc", headers=A, json={"rows": [{"theme": "=1+1", "score": "4", "responses": "3"}]})
    client.put(f"{B}/datasets/kpi", headers=C, json={"rows": [{"period": "2026-01", "revenue": "1"}, {"period": "2026-02", "revenue": "2"}]})
    wb = load_workbook(io.BytesIO(base64.b64decode(client.post(f"{B}/export/xlsx", headers=A).json()["contentBase64"])))
    assert wb.sheetnames == ["Executive Dashboard", "Management summary", "Period comparison", "Summary", "voc data", "voc results"]                           # nothing of the other user, nothing unsaved
    assert wb["voc data"]["A2"].data_type == "s" and wb["voc data"]["A2"].value == "=1+1"
