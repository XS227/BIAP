"""Basic Mode / shared data layer on the Fjordbakeri AS fixtures, through the real routes. Expected values are plain arithmetic on the raw CSV figures."""
import csv
import os
from collections import defaultdict

import pytest
from fastapi.testclient import TestClient

from global_markets.smb import modules, shared, store as st
from global_markets.smb.fields import BASIC, MODULES, ORDER, spec
from test_smb_e2e_fixtures import A, B, C, FIXTURE, client, near  # noqa: F401  (client fixture)


def raw(module):
    with open(FIXTURE[module], encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def basic_rows(module):
    keep = BASIC[module] + (("currency",) if module == "risk" else ())
    return [{k: v for k, v in r.items() if k in keep} for r in raw(module)]


def put(client, module, rows, headers=A, **extra):
    return client.put(f"{B}/datasets/{module}", headers=headers, json={"rows": rows, **extra})


def compute(client, module, headers=A):
    return client.post(f"{B}/compute/{module}", headers=headers).json()


def test_basic_fields_are_a_subset_and_every_required_field_is_basic():
    for mid in ORDER:
        names = {c.name for c in MODULES[mid].columns}
        assert set(BASIC[mid]) <= names
        need = {c.name for c in MODULES[mid].columns if c.required and c.name != "currency"}
        assert need <= set(BASIC[mid]), (mid, need - set(BASIC[mid]))
    cols = {c["name"]: c for c in spec("campaign")["columns"]}
    assert cols["spend"]["basic"] and not cols["clicks"]["basic"] and cols["clicks"]["unlocks"]


def test_every_module_saves_and_computes_from_basic_fields_only(client):
    client.put(f"{B}/profile", headers=A, json={"currency": "NOK", "market": "NO"})
    for m in ORDER:
        r = put(client, m, basic_rows(m))
        assert r.json()["saved"], (m, r.json())
        res = compute(client, m)
        assert res.get("available") is not False, (m, res)
        assert "improve" in res


def test_kpi_one_period_gives_margin_and_says_growth_needs_two(client):
    rows = [{"period": "2026-01", "revenue": "180000", "costs": "132000"}]
    assert put(client, "kpi", rows).json()["saved"]
    res = compute(client, "kpi")
    near(res["periods"][0]["marginPct"], (180000 - 132000) / 180000 * 100, 0.01)
    assert res["periods"][0]["growthPct"] is None and "2 periods" in res["note"]
    assert {i["field"] for i in res["improve"]} == {"customers", "target_revenue"}


def test_kpi_without_costs_has_no_margin_and_no_zero(client):
    put(client, "kpi", [{"period": "2026-01", "revenue": "100"}, {"period": "2026-02", "revenue": "110"}])
    p = compute(client, "kpi")["periods"]
    assert p[0]["marginPct"] is None and p[1]["marginPct"] is None
    near(p[1]["growthPct"], 10.0)


def test_unit_economics_basic_and_missing_cac_is_not_zero(client):
    rows = raw("unit_economics")
    spend, new = sum(float(r["marketing_spend"]) for r in rows), sum(float(r["new_customers"]) for r in rows)
    rev, act = sum(float(r["revenue"]) for r in rows), sum(float(r["active_customers"]) for r in rows)
    assert put(client, "unit_economics", basic_rows("unit_economics")).json()["saved"]
    m = {x["id"]: x["value"] for x in compute(client, "unit_economics")["metrics"]}
    near(m["cac"], spend / new); near(m["arpu"], rev / act)
    assert m["ltv"] is None and m["ltv_to_cac"] is None and m["payback_periods"] is None
    # without marketing spend and new customers: ARPU only, CAC is None (not 0)
    lean = [{"period": r["period"], "revenue": r["revenue"], "active_customers": r["active_customers"]} for r in rows]
    assert put(client, "unit_economics", lean).json()["saved"]
    res = compute(client, "unit_economics")
    m = {x["id"]: x["value"] for x in res["metrics"]}
    assert m["cac"] is None and m["ltv"] is None and abs(m["arpu"] - rev / act) < 1e-3
    assert any("CAC" in n for n in res["notes"])
    assert {i["field"] for i in res["improve"]} >= {"marketing_spend", "new_customers", "churned_customers", "variable_cost"}


def test_unit_economics_advanced_keeps_full_formula(client):
    rows = raw("unit_economics")
    assert put(client, "unit_economics", rows).json()["saved"]
    m = {x["id"]: x["value"] for x in compute(client, "unit_economics")["metrics"]}
    spend, new = sum(float(r["marketing_spend"]) for r in rows), sum(float(r["new_customers"]) for r in rows)
    act = sum(float(r["active_customers"]) for r in rows)
    arpu = sum(float(r["revenue"]) for r in rows) / act
    churn = sum(float(r["churned_customers"]) for r in rows) / act
    margin = sum(float(r["revenue"]) - float(r["variable_cost"]) for r in rows) / sum(float(r["revenue"]) for r in rows)
    ltv = arpu * margin / churn
    near(m["ltv"], ltv, 1e-2); near(m["ltv_to_cac"], ltv / (spend / new), 1e-2); near(m["payback_periods"], (spend / new) / (arpu * margin), 1e-3)


def test_campaign_basic_then_advanced_metrics(client):
    rows = raw("campaign")
    by = defaultdict(lambda: defaultdict(float))
    for r in rows:
        for k in ("spend", "impressions", "clicks", "conversions", "revenue"):
            by[r["channel"]][k] += float(r[k])
    assert put(client, "campaign", basic_rows("campaign")).json()["saved"]
    ch = {c["channel"]: c for c in compute(client, "campaign")["channels"]}
    for name, t in by.items():
        near(ch[name]["roas"], t["revenue"] / t["spend"])
        assert ch[name]["cpc"] is None and ch[name]["cpm"] is None and ch[name]["ctrPct"] is None and ch[name]["cpa"] is None and ch[name]["conversionRatePct"] is None
        assert "profit" not in " ".join(ch[name].keys()).lower()
    assert put(client, "campaign", rows).json()["saved"]
    ch = {c["channel"]: c for c in compute(client, "campaign")["channels"]}
    for name, t in by.items():
        near(ch[name]["cpc"], t["spend"] / t["clicks"], 1e-3); near(ch[name]["cpm"], t["spend"] / t["impressions"] * 1000, 1e-3)
        near(ch[name]["ctrPct"], t["clicks"] / t["impressions"] * 100, 1e-2); near(ch[name]["cpa"], t["spend"] / t["conversions"], 1e-3)
        near(ch[name]["conversionRatePct"], t["conversions"] / t["clicks"] * 100, 1e-2)


def test_governance_without_owner_still_gets_a_status(client):
    rows = [{"kpi_name": r["kpi_name"], "current_value": r["current_value"], "target": r["target"]} for r in raw("governance")]
    assert put(client, "governance", rows).json()["saved"]
    res = compute(client, "governance")
    assert res["counts"] and "no_owner" not in res["counts"]
    assert "owner" in {i["field"] for i in res["improve"]}


def test_currency_comes_from_the_profile_and_is_never_guessed(client):
    rows = [{k: v for k, v in r.items() if k != "currency"} for r in basic_rows("risk")]
    r = put(client, "risk", rows, dryRun=True).json()
    assert not r["ok"] and "currency" in r["missingColumns"]            # no profile: refused, nothing invented
    assert client.put(f"{B}/profile", headers=A, json={"currency": "NOK"}).json()["profile"]["currency"] == "NOK"
    assert put(client, "risk", rows).json()["saved"]
    assert {x["currency"] for x in client.get(f"{B}/datasets/risk", headers=A).json()["rows"]} == {"NOK"}
    assert client.put(f"{B}/profile", headers=A, json={"currency": "XXX"}).status_code == 422
    assert client.get(f"{B}/profile", headers=C).json()["profile"] == {"companyType": "smb"}            # another tenant sees nothing (only the default company type)


def test_suggestions_same_period_year_sum_currency_and_isolation(client):
    client.put(f"{B}/profile", headers=A, json={"currency": "NOK"})
    kpi = raw("kpi")
    assert put(client, "kpi", [{"period": r["period"], "revenue": r["revenue"], "costs": r["costs"]} for r in kpi]).json()["saved"]
    s = client.get(f"{B}/suggestions/unit_economics?period=2026-01", headers=A).json()["suggestions"]
    assert s == [{"field": "revenue", "value": float(kpi[0]["revenue"]), "from": "kpi", "fromPeriod": "2026-01", "how": "same period", "currency": "NOK"}] or \
        (len(s) == 1 and s[0]["from"] == "kpi" and abs(s[0]["value"] - float(kpi[0]["revenue"])) < 1e-6 and s[0]["fromPeriod"] == "2026-01")
    assert client.get(f"{B}/suggestions/unit_economics?period=2030-01", headers=A).json()["suggestions"] == []       # no match, no value
    assert client.get(f"{B}/suggestions/unit_economics?period=2026-01", headers=C).json()["suggestions"] == []       # tenant isolation
    # a year is suggested from KPI only when all 12 months are saved
    year = [{"period": f"2026-{m:02d}", "revenue": "100", "costs": "50"} for m in range(1, 13)]
    put(client, "kpi", year)
    y = client.get(f"{B}/suggestions/risk?period=2026", headers=A).json()["suggestions"]
    assert y and y[0]["value"] == 1200 and y[0]["how"] == "sum of 12 saved months"
    put(client, "kpi", year[:11])
    assert client.get(f"{B}/suggestions/risk?period=2026", headers=A).json()["suggestions"] == []
    # risk revenue in another currency is not reused
    assert shared.suggestions({"risk": {"confirmed": True, "source": "manual", "rows": [{"period": "2025", "currency": "SEK", "revenue": 5}]}}, "unit_economics", "2025", "NOK") == []


def test_sample_data_is_separate_from_real_data(client):
    real = [{"period": "2026-01", "revenue": "100", "costs": "50"}, {"period": "2026-02", "revenue": "110", "costs": "60"}]
    assert put(client, "kpi", real).json()["saved"]
    r = put(client, "kpi", real, source="demo")
    assert r.status_code == 409                                                   # sample never overwrites or mixes with real data
    assert client.get(f"{B}/datasets/kpi", headers=A).json()["source"] == "manual"
    client.delete(f"{B}/datasets/kpi", headers=A)
    assert put(client, "kpi", real, source="demo").json()["saved"]
    res = compute(client, "kpi")
    assert res["sample"] is True
    assert client.get(f"{B}/suggestions/unit_economics?period=2026-01", headers=A).json()["suggestions"] == []   # sample is never offered to real data
    assert put(client, "kpi", real).json()["saved"]                               # real data replaces the sample
    assert compute(client, "kpi")["sample"] is False


def test_reuse_full_customer_year_and_refuse_conflicts_and_currency_changes(client):
    def offered():
        return client.get(f"{B}/suggestions/risk?period=2026", headers=A).json()["suggestions"]

    client.put(f"{B}/profile", headers=A, json={"currency": "NOK"})
    year = [{"period": f"2026-{m:02d}", "revenue": 1000 * m, "active_customers": 20} for m in range(1, 13)]
    assert put(client, "unit_economics", year[:11]).json()["saved"]
    assert offered() == []
    assert put(client, "unit_economics", year).json()["saved"]
    assert offered() == [{"from": "unit_economics", "field": "revenue", "value": 78000, "currency": "NOK",
                          "how": "sum of 12 saved months", "fromPeriod": "2026"}]
    assert put(client, "kpi", [{"period": "2026", "revenue": 78000}]).json()["saved"]
    assert len(offered()) == 1 and offered()[0]["value"] == 78000
    assert put(client, "kpi", [{"period": "2026", "revenue": 79000}]).json()["saved"]
    assert offered() == []
    client.delete(f"{B}/datasets/kpi", headers=A)
    r = client.put(f"{B}/profile", headers=A, json={"currency": "EUR"})
    assert r.status_code == 409 and r.json()["needsDecision"]               # saved figures are labelled NOK: the user must decide
    assert client.put(f"{B}/profile", headers=A, json={"currency": "EUR", "currencyAction": "relabel"}).status_code == 200
    assert offered() == []                                                  # relabelled, not converted: the NOK figures are never offered as EUR


def test_reuse_requires_known_currency_on_saved_data():
    old = {"kpi": {"confirmed": True, "source": "manual", "rows": [{"period": "2026", "revenue": 1}]}}
    assert shared.suggestions(old, "risk", "2026", "NOK") == []
    assert shared.suggestions(old, "risk", "2026", None) == []


def test_reuse_after_a_converted_currency_uses_the_converted_figures(client):
    def offered():
        return client.get(f"{B}/suggestions/risk?period=2026", headers=A).json()["suggestions"]

    client.put(f"{B}/profile", headers=A, json={"currency": "NOK"})
    year = [{"period": f"2026-{m:02d}", "revenue": 1000 * m, "active_customers": 20} for m in range(1, 13)]
    assert put(client, "unit_economics", year).json()["saved"]
    assert offered()[0]["value"] == 78000
    assert client.put(f"{B}/profile", headers=A, json={"currency": "EUR", "currencyAction": "convert", "rate": 0.1}).status_code == 200
    got = offered()
    assert got and got[0]["currency"] == "EUR" and got[0]["value"] == pytest.approx(7800.0, abs=0.05)
