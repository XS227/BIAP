"""BIAP Business Advisor on the Fjordbakeri AS fixtures (real routes) plus clearly synthetic rows for rules the fixtures do not trigger.
Expected values are plain arithmetic on the raw CSV figures."""
import base64
import csv
import inspect
import io

from openpyxl import load_workbook

from global_markets.smb import advisor
from global_markets.smb.fields import ORDER
from test_smb_e2e_fixtures import A, B, C, FIXTURE, client, near, put_csv  # noqa: F401


# modules with a shipped fixture (the V2 cashflow module has no Fjordbakeri sample unless one is added); the advisor must work with any subset
LOADED = [m for m in ORDER if FIXTURE[m].exists()]


def raw(m):
    with open(FIXTURE[m], encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def load_all(client, headers=A):
    client.put(f"{B}/profile", headers=headers, json={"currency": "NOK"})
    for m in LOADED:
        assert put_csv(client, m, headers)["saved"], m


def adv(client, headers=A):
    return client.get(f"{B}/advisor", headers=headers).json()


def test_fixtures_all_nine_integrated(client):
    load_all(client)
    a = adv(client)
    assert a["available"] and not a["sample"] and a["modulesUsed"] == LOADED and [x["module"] for x in a["modulesMissing"]] == [m for m in ORDER if m not in LOADED]
    ids = {f["id"] for f in a["findings"]}
    # break-even ROAS by hand: 1 / contribution margin of unit economics
    ue = raw("unit_economics")
    cm = sum(float(r["revenue"]) - float(r["variable_cost"]) for r in ue) / sum(float(r["revenue"]) for r in ue)
    be = next(m for m in a["metrics"] if m["id"] == "breakeven_roas")
    near(be["value"], 1 / cm, 1e-3); assert be["basis"] == "calculated"
    assert not any(i.startswith("roas_below") for i in ids)                       # both channels are above break-even
    # cohorts vs unit economics: implied churn after one period by hand
    coh = {}
    for r in raw("behavior"):
        coh.setdefault(r["cohort"], {})[int(r["period_offset"])] = float(r["active_users"])
    r1 = [c[1] / c[0] for c in coh.values() if 1 in c and 0 in c]
    implied = 1 - sum(r1) / len(r1)
    near(next(m for m in a["metrics"] if m["id"] == "implied_month1_churn")["value"], implied, 1e-3)
    assert "retention_vs_churn" in ids
    assert "governance_off" in ids                                                  # "No-show rate" is off track in the fixture
    sev = [f["severity"] for f in a["findings"]]
    order = {"high": 3, "medium": 2, "low": 1, "info": 0}
    assert [order[s] for s in sev] == sorted([order[s] for s in sev], reverse=True)       # most important first
    assert [r["priority"] for r in a["recommendations"]] == list(range(1, len(a["recommendations"]) + 1))
    assert all(r["horizon"] in ("short", "medium", "long") for r in a["recommendations"])
    assert a["plan"]["shortTerm"] and a["plan"]["longTerm"] is not None


def test_estimates_are_separated_and_never_get_a_made_up_confidence(client):
    load_all(client)
    a = adv(client)
    by = {m["id"]: m for m in a["metrics"]}
    for k in ("ltv", "ltv_to_cac", "payback_periods"):
        assert by[k]["basis"] == "estimated" and by[k]["adequacy"]["level"] == "very limited" and by[k]["assumptions"]       # fixture: 2 periods
    for k in ("cac", "arpu", "contribution_margin", "altman_z2"):
        assert by[k]["basis"] == "calculated" and "adequacy" not in by[k]
    text = repr(a).lower()
    assert "confidence" not in text.replace("not a confidence level", "").replace("not a statistical confidence", "").replace("not a confidence", "")
    assert not any(isinstance(v, float) and 0 < v <= 1 and "pct" in k.lower() and "confid" in k.lower() for k, v in a.items())


def test_forecast_is_withheld_with_thin_data_and_cash_flow_is_never_invented(client):
    load_all(client)
    a = adv(client)
    assert a["forecast"]["available"] is False and "6 consecutive months" in a["forecast"]["reason"]                # fixture KPI has 3 months
    assert a["cashFlow"]["available"] is False
    assert {w["what"] for w in a["withheld"]} == {"forecast", "cash-flow forecast"}


def test_forecast_on_synthetic_monthly_series():
    rows = [{"period": f"2026-{m:02d}", "revenue": 100 + 10 * (m - 1), "costs": 60 + 4 * (m - 1)} for m in range(1, 9)]     # synthetic, exact straight lines
    f = advisor.forecast(rows)
    assert f["available"] and f["basis"] == "estimated" and f["adequacy"]["level"] == "fair" and f["months"] == 8
    assert [p["value"] for p in f["revenue"]["points"]] == [180, 190, 200] and [p["period"] for p in f["revenue"]["points"]] == ["2026-09", "2026-10", "2026-11"]
    assert f["revenue"]["spread"] == 0 and [p["value"] for p in f["profit"]["points"]] == [(180 - 92), (190 - 96), (200 - 100)]
    assert any("not a confidence level" in x for x in f["limits"])
    assert advisor.forecast(rows[:5])["available"] is False                                                        # too few months
    gap = rows[:3] + rows[4:]
    assert advisor.forecast(gap)["available"] is False and "without gaps" in advisor.forecast(gap)["reason"]
    assert advisor.forecast([{"period": r["period"], "revenue": r["revenue"]} for r in rows]).get("profit") is None   # no costs, no profit forecast
    noisy = [{"period": f"2026-{m:02d}", "revenue": v} for m, v in enumerate([100, 140, 90, 150, 95, 160], 1)]
    assert advisor.forecast(noisy)["revenue"]["spread"] > 20                                                       # a wide past variation gives a wide range


def ds(rows, source="manual"):
    return {"rows": rows, "source": source, "confirmed": True}


def test_roas_below_break_even_is_a_high_conflict_and_missing_data_is_not_zero():
    data = {"campaign": ds([{"channel": "Ads", "spend": 1000.0, "revenue": 1500.0}]), "pricing": ds([{"product": "X", "price": 100.0, "quantity": 10, "unit_cost": 60.0}])}
    a = advisor.analyze(data)
    f = next(x for x in a["findings"] if x["id"] == "roas_below_Ads")
    assert f["severity"] == "high" and f["kind"] == "conflict" and set(f["modules"]) == {"campaign", "pricing"}
    near(next(m for m in a["metrics"] if m["id"] == "breakeven_roas")["value"], 1 / 0.4, 1e-3)
    only = advisor.analyze({"campaign": ds([{"channel": "Ads", "spend": 1000.0, "revenue": 1500.0}])})
    assert not any(m["id"] == "breakeven_roas" for m in only["metrics"]) and not any(x["id"].startswith("roas_") for x in only["findings"])    # no margin: no check, no guess
    assert len(only["modulesMissing"]) == len(ORDER) - 1


def test_revenue_mismatch_and_growth_vs_health_and_price_vs_voc():
    data = {"kpi": ds([{"period": "2026-01", "revenue": 100000.0, "costs": 80000.0}, {"period": "2026-02", "revenue": 120000.0, "costs": 100000.0}]),
            "unit_economics": ds([{"period": "2026-01", "revenue": 90000.0, "active_customers": 100}]),
            "risk": ds([{"period": "2025", "currency": "NOK", "current_assets": 100.0, "current_liabilities": 300.0, "retained_earnings": -50.0, "operating_income": -10.0, "total_assets": 500.0, "total_liabilities": 450.0, "total_equity": 50.0}]),
            "pricing": ds([{"product": "Cut", "price": 800.0, "quantity": 10, "unit_cost": 100.0, "competitor_price": 700.0}]),
            "voc": ds([{"theme": "Price", "score": 2.5}, {"theme": "Staff", "score": 4.5}])}
    ids = {f["id"]: f for f in advisor.analyze(data)["findings"]}
    assert "revenue_mismatch_2026-01" in ids and ids["revenue_mismatch_2026-01"]["severity"] == "high"
    assert "growth_vs_health" in ids and "liquidity_current_ratio" in ids
    assert "price_vs_voc_Cut" in ids and ids["price_vs_voc_Cut"]["kind"] == "conflict"


def test_sample_is_never_mixed_with_real():
    real = {"kpi": ds([{"period": "2026-01", "revenue": 1.0}])}
    demo = {"voc": ds([{"theme": "a", "score": 3.0}], "demo")}
    a = advisor.analyze({**real, **demo})
    assert not a["sample"] and a["modulesUsed"] == ["kpi"] and a["modulesExcluded"][0]["module"] == "voc"
    b = advisor.analyze(demo)
    assert b["sample"] and b["modulesUsed"] == ["voc"]
    assert advisor.analyze({})["available"] is False


def test_advisor_has_no_network_or_ai_dependency():
    src = inspect.getsource(advisor).lower()
    for word in ("anthropic", "openai", "requests", "urllib", "httpx", "socket"):
        assert word not in src


def test_tenant_isolation_and_empty(client):
    load_all(client)
    assert adv(client, C)["available"] is False
    assert client.get(f"{B}/advisor").status_code == 401


def test_excel_report_has_advisor_sheets_and_charts(client):
    load_all(client)
    r = client.post(f"{B}/advisor/export/xlsx", headers=A).json()
    wb = load_workbook(io.BytesIO(base64.b64decode(r["contentBase64"])))
    assert wb.sheetnames[0] == "Executive Dashboard" and wb.sheetnames[3:11] == ["Business Advisor", "Action Plan", "Advisor summary", "Advisor findings", "Advisor plan", "Advisor metrics", "Advisor data quality", "Advisor forecast"]
    assert sum(len(ws._charts) for ws in wb.worksheets) >= 9                                      # module charts + advisor findings chart
    ws = wb["Advisor metrics"]
    basis = {row[4].value for row in ws.iter_rows() if row[4].value and row[4].value != "Calculated or estimated"}
    assert basis == {"calculated", "estimated"}
    assert "withheld" in " ".join(str(c.value).lower() for row in wb["Advisor summary"].iter_rows() for c in row if c.value)
    assert client.post(f"{B}/advisor/export/xlsx", headers=C).status_code == 422
