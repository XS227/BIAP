"""Complete demo company "Fjordbakeri AS (Demo)": 12 months x nine modules, consistency across modules, separation from real data, reset, workbook round trip."""
import io
from collections import defaultdict

import pytest
from openpyxl import load_workbook

from global_markets.smb import companies as C, demo_company as D, importer, modules
from global_markets.smb.fields import MODULES, ORDER
from test_smb_store_routes import A, B, C as TOKEN_C, client, keyfile  # noqa: F401

U = {"Authorization": "Bearer tenant-u"}
H_DEMO = {**A, "X-BIAP-Company": "demo"}


def load(client, headers=A):
    r = client.post(B + "/demo/company/load", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def test_twelve_months_for_every_module_and_all_rows_pass_the_importer():
    rows = D.validated_rows()
    assert set(rows) == set(ORDER) and len(ORDER) == 10
    assert [r["period"] for r in rows["kpi"]] == D.MONTHS and len(D.MONTHS) == 12
    assert [r["period"] for r in rows["unit_economics"]] == D.MONTHS
    assert {r["period"] for r in rows["campaign"]} == set(D.MONTHS) and len(rows["campaign"]) == 48
    assert {r["cohort"] for r in rows["behavior"]} == set(D.MONTHS)
    assert {r["currency"] for r in rows["risk"]} == {"NOK"}
    for mod in ORDER:
        assert modules.compute(mod, rows[mod]).get("available", True) is not False, mod


def test_generation_is_deterministic_and_the_workbook_is_byte_stable():
    assert D.build_rows() == D.build_rows()
    assert D.build_workbook() == D.build_workbook()
    assert D.csv_text("kpi") == D.csv_text("kpi")


def test_workbook_bytes_do_not_depend_on_the_clock(monkeypatch):
    """Regression: openpyxl writes dcterms:modified=now() on save, so two builds in different seconds differed."""
    import datetime as dt
    first = D.build_workbook()
    real = dt.datetime

    class Later(real):
        @classmethod
        def now(cls, tz=None):
            return real(2031, 1, 1, 12, 0, 7, tzinfo=tz)
    monkeypatch.setattr(dt, "datetime", Later)
    assert D.build_workbook() == first


def test_figures_agree_across_modules():
    r = D.validated_rows()
    kpi = {x["period"]: x for x in r["kpi"]}
    ue = {x["period"]: x for x in r["unit_economics"]}
    risk = {x["period"]: x for x in r["risk"]}["2025"]
    camp = defaultdict(float)
    for c in r["campaign"]:
        camp[c["period"]] += c["spend"]
    assert sum(x["revenue"] for x in kpi.values()) == risk["revenue"] == 3_400_000
    assert sum(x["costs"] for x in kpi.values()) == risk["revenue"] - risk["operating_income"]
    prev = None
    for p in D.MONTHS:
        assert kpi[p]["revenue"] == ue[p]["revenue"]
        assert ue[p]["marketing_spend"] == camp[p]
        assert kpi[p]["customers"] == ue[p]["active_customers"] + ue[p]["new_customers"]
        if prev:                                                    # customer base rolls forward
            assert ue[p]["active_customers"] == prev["active_customers"] + prev["new_customers"] - prev["churned_customers"]
        prev = ue[p]
    assert sum(x["variable_cost"] for x in ue.values()) == risk["revenue"] - risk["gross_profit"]
    pr = r["pricing"]
    assert sum(x["price"] * x["quantity"] for x in pr) == risk["revenue"]
    assert sum(x["unit_cost"] * x["quantity"] for x in pr) == pytest.approx(risk["revenue"] - risk["gross_profit"], rel=1e-4)
    cohorts = {x["cohort"]: x["active_users"] for x in r["behavior"] if x["period_offset"] == 0}
    assert all(cohorts[p] == ue[p]["new_customers"] for p in D.MONTHS)
    assert [s["users"] for s in r["journey"]][4] == sum(x["new_customers"] for x in ue.values())
    users = [s["users"] for s in r["journey"]]
    assert users == sorted(users, reverse=True)
    for cohort in D.MONTHS:                                          # retention never increases
        seq = [x["active_users"] for x in r["behavior"] if x["cohort"] == cohort]
        assert seq == sorted(seq, reverse=True)
    assert all(c["revenue"] <= kpi[c["period"]]["revenue"] for c in r["campaign"])
    assert max(x["revenue"] for x in kpi.values()) == kpi["2025-12"]["revenue"]       # Christmas peak


def test_the_story_has_findings_for_the_advisor():
    r = D.validated_rows()
    res = {x["channel"]: x["roas"] for x in modules.compute("campaign", r["campaign"])["channels"]}
    assert res["Facebook"] < 1 < res["Google Ads"]
    voc = {x["theme"]: x["score"] for x in r["voc"]}
    assert min(voc, key=voc.get) == "Price and value"
    assert any(g["owner"] is None for g in r["governance"])


def test_load_creates_the_demo_company_and_every_module_is_usable(client):
    out = load(client)
    assert out["months"] == 12 and out["modules"] == list(ORDER) and out["company"]["id"] == "demo" and out["company"]["demo"] is True
    comp = client.get(B + "/companies", headers=A).json()
    entry = next(c for c in comp["companies"] if c["id"] == "demo")
    assert entry["name"] == "Fjordbakeri AS (Demo)" and entry["currency"] == "NOK" and entry["country"] == "NO"
    ds = client.get(B + "/datasets", headers=H_DEMO).json()["datasets"]
    assert set(ds) == set(ORDER) and all(d["source"] == "demo" and d["confirmed"] and d["sample"] for d in ds.values())
    assert client.get(B + "/datasets", headers=A).json()["datasets"] == {}             # the main company stays empty
    for mod in ORDER:
        assert client.post(f"{B}/compute/{mod}", headers=H_DEMO).json().get("available") is not False, mod
        assert client.get(f"{B}/insights/{mod}", headers=H_DEMO).status_code == 200
    adv = client.get(B + "/advisor", headers=H_DEMO).json()
    assert adv["available"] and adv["sample"] is True
    dash = client.get(B + "/dashboard", headers=H_DEMO).json()
    assert dash["sample"] is True and dash["currency"] == "NOK"
    assert client.post(B + "/scenario", headers=H_DEMO, json={"changes": {"priceChangePct": 2}}).status_code == 200
    hist = client.get(B + "/history", headers=H_DEMO).json()["history"]
    assert {h["kind"] for h in hist} >= {"demo", "compute", "advisor"}


def test_load_twice_is_a_reset_and_edits_in_the_demo_are_undone(client):
    load(client)
    client.put(B + "/datasets/voc", headers=H_DEMO, json={"source": "demo", "rows": [{"theme": "x", "score": 1}]})
    assert len(client.get(B + "/datasets/voc", headers=H_DEMO).json()["rows"]) == 1
    load(client)
    assert len(client.get(B + "/datasets/voc", headers=H_DEMO).json()["rows"]) == len(D.validated_rows()["voc"])
    assert sum(c["id"] == "demo" for c in client.get(B + "/companies", headers=A).json()["companies"]) == 1
    assert client.post(B + "/demo/company/reset", headers=A).status_code == 200


def test_reset_without_a_demo_company_is_404(client):
    assert client.post(B + "/demo/company/reset", headers=A).status_code == 404


def test_reset_and_delete_never_touch_real_company_data(client):
    client.put(B + "/profile", headers=A, json={"currency": "SEK", "companyName": "Real AB"})
    client.put(B + "/datasets/kpi", headers=A, json={"rows": [{"period": "2026-01", "revenue": "100"}, {"period": "2026-02", "revenue": "120"}]})
    other = client.post(B + "/companies", headers=A, json={"name": "Second AS", "currency": "EUR"}).json()
    H2 = {**A, "X-BIAP-Company": other["id"]}
    client.put(B + "/datasets/kpi", headers=H2, json={"rows": [{"period": "2026-01", "revenue": "5"}]})
    load(client)
    client.post(B + "/demo/company/reset", headers=A)
    assert client.delete(B + "/demo/company", headers=A).status_code == 422                 # confirm required
    assert client.get(B + "/datasets", headers=H_DEMO).json()["datasets"]
    assert client.delete(B + "/demo/company?confirm=true", headers=A).json() == {"deleted": True}
    assert client.get(B + "/datasets", headers=H_DEMO).status_code == 404                  # demo company is gone
    assert client.delete(B + "/demo/company?confirm=true", headers=A).json() == {"deleted": False}
    assert client.get(B + "/datasets/kpi", headers=A).json()["rows"][0]["revenue"] == 100
    assert client.get(B + "/datasets/kpi", headers=H2).json()["rows"][0]["revenue"] == 5
    assert client.get(B + "/profile", headers=A).json()["profile"]["currency"] == "SEK"


def test_demo_and_real_data_cannot_be_written_into_each_other(client):
    load(client)
    real = client.put(B + "/datasets/kpi", headers=H_DEMO, json={"rows": [{"period": "2026-01", "revenue": "1"}]})
    assert real.status_code == 409 and "demo company" in real.json()["detail"]
    csv_in = client.put(B + "/datasets/kpi", headers=H_DEMO, json={"filename": "k.csv", "contentBase64": __import__("base64").b64encode(b"period,revenue\n2026-01,1\n").decode()})
    assert csv_in.status_code == 409
    dry = client.put(B + "/datasets/kpi", headers=H_DEMO, json={"dryRun": True, "rows": [{"period": "2026-01", "revenue": "1"}]})
    assert dry.status_code == 200 and not dry.json()["saved"]
    for p in ("fiken", "tripletex"):
        assert client.post(f"{B}/connections/{p}/start", headers=H_DEMO, json={}).status_code == 409
    # loading the demo never writes into a real company, even one that already has the same modules
    client.put(B + "/datasets/risk", headers=A, json={"rows": [{"period": "2025", "currency": "NOK", "current_assets": 1, "current_liabilities": 1, "retained_earnings": 1,
                                                               "operating_income": 1, "total_assets": 1, "total_liabilities": 1, "total_equity": 1}]})
    load(client)
    assert client.get(B + "/datasets/risk", headers=A).json()["source"] != "demo"
    assert client.get(B + "/datasets/risk", headers=H_DEMO).json()["source"] == "demo"


def test_another_user_cannot_see_or_reach_the_demo(client):
    load(client)
    assert all(c["id"] != "demo" for c in client.get(B + "/companies", headers=TOKEN_C).json()["companies"])
    assert client.get(B + "/datasets", headers={**TOKEN_C, "X-BIAP-Company": "demo"}).status_code == 404
    assert client.put(B + "/companies/demo", headers=TOKEN_C, json={"name": "x"}).status_code == 404
    assert client.delete(B + "/companies/demo?confirm=true", headers=TOKEN_C).status_code == 404
    assert client.get(B + "/datasets", headers=H_DEMO).json()["datasets"]                     # still there for its owner


def test_demo_routes_need_a_token(client):
    for method, path in (("post", "/demo/company/load"), ("post", "/demo/company/reset"), ("delete", "/demo/company?confirm=true"), ("get", "/demo/workbook.xlsx")):
        assert getattr(client, method)(B + path).status_code in (401, 403), path


def test_workbook_round_trips_through_the_importer_and_matches_the_stored_rows(client):
    load(client)
    resp = client.get(B + "/demo/workbook.xlsx", headers=A)
    assert resp.status_code == 200 and resp.content[:2] == b"PK" and "spreadsheetml" in resp.headers["content-type"]
    assert resp.content == D.build_workbook()
    wb = load_workbook(io.BytesIO(resp.content))
    assert wb.sheetnames == list(ORDER) + ["README"]
    assert "FICTIONAL" in wb["README"]["A2"].value
    stored = {m: client.get(f"{B}/datasets/{m}", headers=H_DEMO).json()["rows"] for m in ORDER}
    for mod in ORDER:
        assert [c.value for c in wb[mod][1]] == [c.name for c in MODULES[mod].columns]
        res = importer.from_excel(mod, resp.content, {"currency": "NOK"} if mod == "risk" else None)
        assert res["ok"], (mod, res["issues"][:3])
        assert res["rows"] == stored[mod], mod
    # the same bytes can be imported through the existing per-module dataset route into a REAL company
    client.put(B + "/profile", headers=A, json={"currency": "NOK"})
    out = client.put(B + "/datasets/kpi", headers=A, json={"filename": "demo.xlsx", "contentBase64": __import__("base64").b64encode(resp.content).decode()}).json()
    assert out["saved"] and out["source"] == "xlsx" and out["rowCount"] == 12


def test_workbook_bytes_do_not_depend_on_the_clock(monkeypatch):
    """Regression for the intermittent failure: openpyxl stamps core.xml `modified` with the save time, so two builds
    straddling a second boundary differed. The build must be identical whatever the clock says."""
    import datetime as _dt
    import openpyxl.writer.excel as _ex

    class _Clock(_dt.datetime):
        _n = 0

        @classmethod
        def now(cls, tz=None):
            cls._n += 1
            return _dt.datetime(2030, 1, 1, 0, 0, cls._n % 59, tzinfo=tz)

    monkeypatch.setattr(_ex.datetime, "datetime", _Clock)
    assert D.build_workbook() == D.build_workbook()
