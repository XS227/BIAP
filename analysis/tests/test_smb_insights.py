"""Management Intelligence layer (insights, dashboard) on the Fjordbakeri AS fixtures through the real routes.
Expected values are plain arithmetic on the raw fixture figures; none are read from the modules' own output."""
import json
import re

from global_markets.smb.fields import ORDER
from test_smb_e2e_fixtures import A, B, C, FIXTURE, R24, R25, client, near, put_csv, z2  # noqa: F401

NINE = [m for m in ORDER if FIXTURE[m].exists()]          # modules with a shipped CSV fixture (cashflow is covered by its own rows in test_smb_insights_v2.py)

SECTIONS = ("executiveSummary", "keyFindings", "positive", "risks", "periodComparison", "actions", "missingInformation", "improve", "limits")      # 0.3.35 keys, still served


def load_all(client, headers=A):
    client.put(f"{B}/profile", headers=headers, json={"currency": "NOK"})
    for m in NINE:
        assert put_csv(client, m, headers)["saved"], m


def ins(client, m, headers=A):
    r = client.get(f"{B}/insights/{m}", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def alltext(obj) -> str:
    return json.dumps(obj, ensure_ascii=False)


def test_all_modules_keep_every_0335_section_and_a_priority_ordered_plan(client):
    load_all(client)
    for m in NINE:
        i = ins(client, m)
        assert i["available"] and i["module"] == m and i["sample"] is False and i["source"] == "csv" and i["currency"] == "NOK", m
        for s in SECTIONS:
            assert s in i, (m, s)
        assert i["executiveSummary"] and i["keyFindings"] and i["limits"]
        assert all(f["basis"] in ("calculated", "estimated") for f in i["keyFindings"])
        assert [a["priority"] for a in i["actions"]] == list(range(1, len(i["actions"]) + 1))
        assert all(a["horizon"] in ("short", "long") for a in i["actions"])
        sev = {"high": 3, "medium": 2, "low": 1}
        assert [sev[r["severity"]] for r in i["risks"]] == sorted([sev[r["severity"]] for r in i["risks"]], reverse=True)
        c = i["periodComparison"]
        assert c["available"] in (True, False) and (c["available"] or c["reason"])
    allj = client.get(f"{B}/insights", headers=A).json()
    assert allj["available"] == NINE and set(allj["insights"]) == set(NINE) and allj["sample"] is False


def test_kpi_numbers_and_direction_by_hand(client):
    load_all(client)
    i = ins(client, "kpi")
    rows = {r["label"]: r for r in i["periodComparison"]["rows"]}
    assert i["periodComparison"]["previousLabel"] == "2026-02" and i["periodComparison"]["currentLabel"] == "2026-03"
    near(rows["Revenue"]["change"], 197200 - 186500, 1e-6)
    near(rows["Revenue"]["changePct"], (197200 - 186500) / 186500 * 100, 6e-3)
    assert rows["Revenue"]["direction"] == "better"
    assert rows["Costs"]["direction"] == "worse" and rows["Costs"]["change"] == 140500 - 136000      # costs going up is worse, never "up = good"
    near(rows["Profit margin"]["current"], (197200 - 140500) / 197200 * 100, 6e-3)
    near(rows["Profit margin"]["previous"], (186500 - 136000) / 186500 * 100, 6e-3)
    assert rows["Profit margin"]["changePct"] is None and rows["Profit margin"]["direction"] == "better"
    assert i["period"] == {"from": "2026-01", "to": "2026-03", "label": "2026-01 to 2026-03"}
    text = " ".join(f["text"] for f in i["keyFindings"])
    assert "197,200 NOK" in text and f"{(197200 - 186500) / 186500 * 100:+.1f}%" in text
    jan_margin = (180000 - 132000) / 180000
    assert abs(jan_margin - 0.26667) < 1e-4
    assert "profit statement" in text                                                          # revenue minus entered costs is not an accounting profit


def test_risk_zone_is_a_screening_signal_never_a_guarantee(client):
    load_all(client)
    i = ins(client, "risk")
    assert abs(z2(R25) - 3.2133) < 1e-3
    assert f"{z2(R25):.2f}" in i["executiveSummary"] and "screening signal" in i["executiveSummary"]
    z_find = next(f for f in i["keyFindings"] if f["text"].startswith("Altman"))
    assert "safe zone" in z_find["text"] and "not a guarantee against bankruptcy" in z_find["text"]
    pos = next(p for p in i["positive"] if "safe zone" in p["text"])
    assert "not a guarantee" in pos["text"]
    for t in [f["text"] for f in i["keyFindings"]] + [p["text"] for p in i["positive"]]:
        assert not re.search(r"guarantee(s|d)? (safety|solvency|survival)|will not (go )?bankrupt|no risk of bankruptcy", t, re.I), t
    rows = {r["label"]: r for r in i["periodComparison"]["rows"]}
    near(rows["Altman Z'' (screening signal)"]["current"], z2(R25), 1e-3)
    near(rows["Altman Z'' (screening signal)"]["previous"], z2(R24), 1e-3)
    near(rows["Current ratio"]["current"], 950000 / 620000, 1e-4)
    assert rows["Liabilities / total assets"]["unit"] == "%"
    near(rows["Liabilities / total assets"]["current"], 1250000 / 2100000 * 100, 6e-3)
    assert rows["Liabilities / total assets"]["direction"] == "better"                           # 61.1% -> 59.5%: a lower debt share is better
    assert rows["Net income"]["direction"] == "better" and rows["Revenue"]["direction"] == "better"
    assert i["period"]["label"] == "2024 to 2025"


def test_unit_economics_direction_semantics_cac_and_churn_up_is_worse(client):
    load_all(client)
    i = ins(client, "unit_economics")
    rows = {r["label"]: r for r in i["periodComparison"]["rows"]}
    near(rows["CAC (spend / new customers)"]["previous"], 24000 / 60, 1e-4)
    near(rows["CAC (spend / new customers)"]["current"], 26000 / 58, 1e-3)
    assert rows["CAC (spend / new customers)"]["direction"] == "worse"
    near(rows["Churn rate"]["previous"], 18 / 420 * 100, 1e-3)
    near(rows["Churn rate"]["current"], 20 / 462 * 100, 1e-3)
    assert rows["Churn rate"]["direction"] == "worse" and rows["Marketing spend"]["direction"] == "neutral"
    est = [f for f in i["keyFindings"] if f["basis"] == "estimated"]
    assert est and all("Estimate" in f["text"] for f in est)                                    # LTV, LTV:CAC, payback are labelled as estimates
    assert any("not a statistical measure" in lim for lim in i["limits"])


def test_campaign_roas_text_is_never_a_profit_promise(client):
    load_all(client)
    i = ins(client, "campaign")
    roas = 36000 / 8000
    assert f"{roas:.2f}" in alltext(i["keyFindings"])
    for p in i["positive"]:
        assert "not profit" in p["text"] and "ROAS" in p["text"]
    assert any("not a guarantee of profit" in f["text"] for f in i["keyFindings"])
    assert "revenue minus ad spend" not in alltext(i).lower().replace("revenue minus ad spend is not profit", "")
    assert i["periodComparison"]["available"] is False and "2 different periods" in i["periodComparison"]["reason"]


def test_period_comparison_only_where_meaningful(client):
    load_all(client)
    for m in ("pricing", "governance", "journey", "voc"):
        c = ins(client, m)["periodComparison"]
        assert c["available"] is False and c["reason"] and "rows" not in c, m
    for m in ("kpi", "risk", "unit_economics", "behavior"):
        assert ins(client, m)["periodComparison"]["available"] is True, m
    beh = {r["label"]: r for r in ins(client, "behavior")["periodComparison"]["rows"]}
    assert beh["Cohort size"]["previous"] == 100 and beh["Cohort size"]["current"] == 90
    near(beh["Retention at period 1"]["previous"], 62.0, 1e-6)
    near(beh["Retention at period 1"]["current"], 58 / 90 * 100, 6e-3)
    assert beh["Retention at period 1"]["direction"] == "better"                                # 62.0% -> 64.4%: retention rising is better


def test_governance_journey_voc_by_hand(client):
    load_all(client)
    g = ins(client, "governance")
    risk_text = " ".join(r["text"] for r in g["risks"])
    assert "No-show rate is off track" in risk_text and "7.5" in risk_text and "Customer satisfaction is at risk" in risk_text
    assert g["risks"][0]["severity"] == "medium" and g["risks"][1]["severity"] == "low"
    j = ins(client, "journey")
    assert "'Booking started' (68.0%)" in j["executiveSummary"]                                                         # 1 - 320/1000
    assert "7.0%" in j["executiveSummary"]                                                                              # 70/1000
    v = ins(client, "voc")
    assert "Waiting time (76.0% of scale)" in v["executiveSummary"] and "Staff (94.0% of scale)" in v["executiveSummary"]
    assert any("Staff" in p["text"] and "94.0%" in p["text"] for p in v["positive"])


def test_incomplete_data_no_text_without_data_and_no_zero(client):
    client.put(f"{B}/profile", headers=A, json={"currency": "NOK"})
    client.put(f"{B}/datasets/kpi", headers=A, json={"rows": [{"period": "2026-01", "revenue": "1000"}]})
    i = ins(client, "kpi")
    assert i["available"] and i["periodComparison"]["available"] is False
    t = alltext(i)
    assert "margin" not in " ".join(f["text"] for f in i["keyFindings"]).lower() and "revenue minus the costs" not in t and "target" not in " ".join(f["text"] for f in i["keyFindings"])
    assert {m["field"] for m in i["missingInformation"]} >= {"costs", "period (a second period)"}
    assert {x["field"] for x in i["improve"]} == {"costs", "customers", "target_revenue"}
    assert i["risks"] == [] and any("1 period" in l for l in i["limits"])
    d = client.get(f"{B}/dashboard", headers=A).json()
    assert d["tiles"]["revenue"]["value"] == 1000 and d["tiles"]["costs"]["value"] is None and "costs" in d["tiles"]["costs"]["reason"].lower()
    for k in ("profit", "growthPct", "liquidity", "health"):
        assert d["tiles"][k]["value"] is None and d["tiles"][k]["reason"], k


def test_partial_columns_are_reported_as_missing_not_estimated(client):
    rows = [{"period": "2026-01", "revenue": "1000", "costs": "800"}, {"period": "2026-02", "revenue": "1100"}]
    client.put(f"{B}/datasets/kpi", headers=A, json={"rows": rows})
    i = ins(client, "kpi")
    assert any(m["field"] == "costs" and "1 of 2 rows" in m["neededFor"] for m in i["missingInformation"])
    cmp_rows = {r["label"]: r for r in i["periodComparison"]["rows"]}
    assert cmp_rows["Costs"]["direction"] == "unknown" and cmp_rows["Costs"]["current"] is None and cmp_rows["Costs"]["change"] is None


def test_no_data_and_unknown_module(client):
    i = ins(client, "voc")
    assert i["available"] is False and i["reason"] == "no_data" and i["executiveSummary"] == ""
    assert client.get(f"{B}/insights/nope", headers=A).status_code == 404
    assert client.get(f"{B}/insights", headers=A).json() == {"insights": {}, "available": [], "sample": False}
    d = client.get(f"{B}/dashboard", headers=A).json()
    assert all(t["value"] is None and t["reason"] for t in d["tiles"].values()) and all(m["status"] == "no_data" for m in d["modules"]) and d["alerts"] == []


def test_dashboard_tiles_by_hand_and_alerts_from_risks(client):
    load_all(client)
    d = client.get(f"{B}/dashboard", headers=A).json()
    t = d["tiles"]
    assert d["currency"] == "NOK" and d["sample"] is False
    assert (t["revenue"]["value"], t["costs"]["value"], t["profit"]["value"]) == (197200, 140500, 197200 - 140500) and t["revenue"]["period"] == "2026-03"
    near(t["growthPct"]["value"], (197200 - 186500) / 186500 * 100, 6e-3)
    near(t["liquidity"]["value"], 950000 / 620000, 1e-4)
    near(t["liquidity"]["extra"]["cashRatio"], 260000 / 620000, 1e-4)
    near(t["health"]["value"], z2(R25), 1e-3)
    assert t["health"]["extra"]["zone"] == "safe" and "not a guarantee" in t["health"]["extra"]["note"]
    assert "not an accounting profit" in t["profit"]["extra"]["basis"]
    assert {m["id"] for m in d["modules"] if m["status"] == "analysed"} == set(NINE) and all(m["headline"] for m in d["modules"])
    assert {a["module"] for a in d["alerts"]} >= {"governance", "journey"}                                   # medium risks of the fixtures
    assert all(a["severity"] in ("high", "medium") for a in d["alerts"])


def test_sample_is_never_mixed_with_real_and_is_labelled(client):
    demo_kpi = client.get(f"{B}/demo/kpi", headers=A).json()["rows"]
    assert client.put(f"{B}/datasets/kpi", headers=A, json={"rows": demo_kpi, "source": "demo"}).json()["saved"]
    i = ins(client, "kpi")
    assert i["sample"] is True and i["source"] == "demo"
    d = client.get(f"{B}/dashboard", headers=A).json()
    assert d["sample"] is True and "SAMPLE" in d["notice"]
    assert client.put(f"{B}/datasets/voc", headers=A, json={"rows": [{"theme": "a", "score": "4", "scale_max": "5"}]}).json()["saved"]
    d = client.get(f"{B}/dashboard", headers=A).json()
    assert d["sample"] is False and next(m for m in d["modules"] if m["id"] == "kpi")["status"] == "no_data"      # the demo kpi is left out once real data exists
    assert d["tiles"]["revenue"]["value"] is None
    assert ins(client, "kpi")["available"] is False
    assert list(client.get(f"{B}/insights", headers=A).json()["insights"]) == ["voc"]


def test_tenant_isolation_and_auth(client):
    load_all(client)
    assert client.get(f"{B}/insights/kpi").status_code == 401
    assert client.get(f"{B}/insights").status_code == 401
    assert client.get(f"{B}/dashboard").status_code == 401
    other = client.get(f"{B}/insights", headers=C).json()
    assert other == {"insights": {}, "available": [], "sample": False}
    assert all(t["value"] is None for t in client.get(f"{B}/dashboard", headers=C).json()["tiles"].values())
    assert ins(client, "kpi", C)["available"] is False


def test_never_a_confidence_percentage_and_no_external_ai_marker(client):
    load_all(client)
    blob = alltext(client.get(f"{B}/insights", headers=A).json()) + alltext(client.get(f"{B}/dashboard", headers=A).json())
    assert not re.search(r"\d\s*%\s*confiden|confidence (level|interval) of \d", blob, re.I)                  # a descriptive confidence label exists (dataQuality), never a percentage
    assert "No AI service" in blob or "no AI service" in blob


def test_text_matches_rows_after_the_data_changes(client):
    load_all(client)
    rows = client.get(f"{B}/datasets/kpi", headers=A).json()["rows"]
    rows[-1]["costs"] = 210000                                                                      # costs above revenue in the latest period
    assert client.put(f"{B}/datasets/kpi", headers=A, json={"rows": rows}).json()["saved"]
    i = ins(client, "kpi")
    assert i["risks"][0]["severity"] == "high" and "Costs exceed revenue" in i["risks"][0]["text"]
    near(i["risks"][0]["evidence"][0]["value"], (197200 - 210000) / 197200 * 100, 6e-3)
    assert not i["positive"] or all("improved" not in p["text"] for p in i["positive"])
    assert any(a["priority"] == 1 and a["horizon"] == "short" for a in i["actions"])
