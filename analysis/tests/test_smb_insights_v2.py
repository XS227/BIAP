"""Insights v2: eleven sections, contextual cross-metric reading, confirmed vs possible, cohort reading. Expected values are hand calculations."""
import json
import re

from global_markets.smb import demo_company as D, insights as I
from global_markets.smb.fields import ORDER

V2 = ("executiveSummary", "keyFindings", "positiveIndicators", "riskIndicators", "earlyWarnings", "possibleExplanations", "periodComparison", "recommendedActions",
      "missingInformation", "dataQuality", "limitations")
OLD = ("positive", "risks", "actions", "limits", "improve", "headline", "notice", "periodComparison")
CAUSAL = re.compile(r"caused by|because|due to|led to|result of|resulted in|driven by|thanks to|is the reason|as a consequence|owing to", re.I)


def ds(rows, source="csv"):
    return {"confirmed": True, "rows": rows, "source": source}


def kpi(*pairs):
    return I.insight("kpi", ds([{"period": f"2026-{i + 1:02d}", "revenue": r, "costs": c} for i, (r, c) in enumerate(pairs)]), {"currency": "NOK"})


def texts(items):
    return " ".join(i["text"] for i in items)


def test_kpi_worked_example_revenue_5_7_costs_3_3_profit_12_3():
    i = kpi((186500, 136000), (197200, 140500))
    assert abs((197200 - 186500) / 186500 * 100 - 5.74) < 0.01 and abs((140500 - 136000) / 136000 * 100 - 3.31) < 0.01
    assert abs(((197200 - 140500) - (186500 - 136000)) / (186500 - 136000) * 100 - 12.28) < 0.01
    f = next(x["text"] for x in i["keyFindings"] if "costs entered" in x["text"])
    assert "revenue +5.7%" in f and "costs entered +3.3%" in f and "revenue minus entered costs +12.3%" in f and "2026-01 to 2026-02" in f
    pos = next(p["text"] for p in i["positiveIndicators"] if "operating efficiency" in p["text"])
    assert "below revenue growth" in pos and "Only the costs you entered are compared" in pos
    assert not any("cost" in r["text"].lower() and "faster" in r["text"].lower() for r in i["riskIndicators"])        # a cost increase is not negative here
    assert any("operating leverage" in x["text"] and x["kind"] == "possible" for x in i["possibleExplanations"])
    assert i["positiveIndicators"] is not None and i["positive"] == i["positiveIndicators"]


def test_costs_growing_faster_than_revenue_is_flagged_and_equal_growth_is_neutral():
    i = kpi((100000, 80000), (105000, 90000))                      # revenue +5.0 %, costs +12.5 %
    r = next(x for x in i["riskIndicators"] if "grew faster than revenue" in x["text"])
    assert "costs +12.5%" in r["text"] and "revenue +5.0%" in r["text"] and r["severity"] == "medium"
    assert not any("operating efficiency" in p["text"] for p in i["positiveIndicators"])
    j = kpi((100000, 50000), (110000, 55000))                      # both +10.0 %
    assert not any("operating efficiency" in p["text"] for p in j["positiveIndicators"])
    assert not any("faster than revenue" in r["text"] for r in j["riskIndicators"])
    assert any("same pace" in f["text"] and "neither classified as better nor worse" in f["text"] for f in j["keyFindings"])
    k = kpi((100000, 80000), (90000, 68000))                       # revenue -10 %, costs -15 %: costs fall faster
    assert any("fell" in f["text"] and "revenue decline itself remains to be understood" in f["text"] for f in k["keyFindings"])
    assert any(r["severity"] in ("medium", "high") and "Revenue fell" in r["text"] for r in k["riskIndicators"])      # the revenue fall is still flagged
    m = kpi((100000, 80000), (90000, 75000))                       # costs -6.25 % vs revenue -10 %: costs fall less
    assert any("fell less than revenue" in r["text"] for r in m["riskIndicators"])


def test_kpi_early_warnings_are_specific_rules_with_status():
    i = kpi((100000, 80000), (102000, 84000), (104000, 89000))     # costs +5.0 %, +5.95 %; revenue +2.0 %, +1.96 %
    w = {x["id"]: x for x in i["earlyWarnings"]}
    assert "kpi_cost_outpacing_revenue" in w and "two periods in a row" in w["kpi_cost_outpacing_revenue"]["text"] and w["kpi_cost_outpacing_revenue"]["rule"]
    assert "kpi_margin_decline" in w and "20.0%" in w["kpi_margin_decline"]["text"]                              # (100-80)/100
    st = {r["id"]: r["status"] for r in i["earlyWarningRules"]}
    assert st["kpi_growth_slowing"] == "not_enough_data" and st["kpi_cost_outpacing_revenue"] == "triggered"
    ok = kpi((100000, 80000), (110000, 85000), (120000, 90000))
    assert ok["earlyWarnings"] == [] and {r["id"]: r["status"] for r in ok["earlyWarningRules"]}["kpi_cost_outpacing_revenue"] == "not_triggered"
    assert ok["sectionStatus"]["earlyWarnings"] == "none_triggered"


def test_every_module_returns_all_eleven_sections_and_old_keys():
    rows = D.validated_rows()
    cp = {"currency": "NOK"}
    assert set(rows) == set(ORDER)
    for m in ORDER:
        i = I.insight(m, ds(rows[m]), cp)
        assert i["available"], m
        for k in V2 + OLD:
            assert k in i, (m, k)
        assert i["executiveSummary"] and i["keyFindings"] and i["limitations"] and i["limits"] == i["limitations"]
        assert i["dataQuality"]["level"] in ("good", "fair", "limited", "insufficient") and i["dataQuality"]["confidence"] in ("high", "moderate", "low") and i["dataQuality"]["factors"]
        assert i["confirmed"]["keyFindings"] == i["keyFindings"] and i["possible"]["explanations"] == i["possibleExplanations"]
        assert all(f["period"] for f in i["keyFindings"] + i["positiveIndicators"] + i["riskIndicators"]), m                      # every item cites its period
        assert i["earlyWarningRules"], m and set(i["sectionStatus"]) >= set(V2) - {"dataQuality", "limitations"}


def test_possible_explanations_are_labelled_hypotheses_without_causal_wording():
    rows = D.validated_rows()
    n = 0
    for m in ORDER:
        for src in (ds(rows[m]), ds(rows[m][: max(2, len(rows[m]) // 2)])):
            i = I.insight(m, src, {"currency": "NOK"})
            for x in i["possibleExplanations"]:
                n += 1
                assert x["kind"] == "possible" and x["basis"] == "hypothesis" and x["wouldConfirm"] and x["wouldRefute"], (m, x)
                assert not CAUSAL.search(x["text"] + " " + x["wouldConfirm"] + " " + x["wouldRefute"]), (m, x["text"])
                assert re.search(r"possible|could be consistent|could equally|cannot show", x["text"], re.I), (m, x["text"])
            assert "Correlation is not causation" in i["possible"]["basis"]
    assert n >= 10
    for f in ("keyFindings", "positiveIndicators", "riskIndicators"):                                      # confirmed items are never labelled possible
        assert all(x["kind"] in ("confirmed", "estimated", "rule") for x in I.insight("kpi", ds(rows["kpi"]), None)[f])


def test_no_data_and_incomplete_modules_state_not_enough_data():
    for m in ORDER:
        i = I.insight(m, None, None)
        assert i["available"] is False and i["reason"] == "no_data"
        for k in V2:
            assert k in i, (m, k)
        assert i["dataQuality"]["level"] == "insufficient" and i["dataQuality"]["confidence"] == "low" and i["limitations"]
        assert all(v == "not_enough_data" for k, v in i["sectionStatus"].items()), m
    short = I.insight("journey", ds([{"stage": "a", "users": 10}]), None)                                       # needs 2 rows
    assert short["available"] is False and short["missingInformation"] and short["sectionStatus"]["keyFindings"] == "not_enough_data"


def test_missing_values_are_never_read_as_zero():
    i = I.insight("kpi", ds([{"period": "2026-01", "revenue": 1000, "costs": 800}, {"period": "2026-02", "revenue": 1100}]), {"currency": "NOK"})
    t = json.dumps(i)
    assert "costs entered" not in texts(i["keyFindings"]) and any("costs" in m["field"] for m in i["missingInformation"])
    assert not any("kpi_cost_outpacing_revenue" == w["id"] for w in i["earlyWarnings"])
    rows = [{"period": "2026-01", "revenue": 1000, "costs": 800}, {"period": "2026-02", "revenue": 1100}]
    dq = i["dataQuality"]
    assert dq["level"] in ("limited", "insufficient") and any(f["factor"] == "completeness" for f in dq["factors"]) and rows


def test_data_quality_levels_follow_periods_and_completeness():
    full = I.insight("kpi", ds(D.validated_rows()["kpi"]), None)["dataQuality"]
    assert full["level"] == "good" and full["confidence"] == "high"
    f = {x["factor"]: x for x in full["factors"]}
    assert f["periods"]["value"] == 12 and f["completeness"]["value"] == 100.0 and f["period_continuity"]["value"] == 0
    thin = I.insight("kpi", ds(D.validated_rows()["kpi"][:2]), None)["dataQuality"]
    assert thin["level"] == "limited" and thin["confidence"] == "low"
    assert {x["factor"] for x in thin["factors"]} >= {"periods", "completeness", "missing_information"}
    gap = I.insight("kpi", ds([{"period": "2026-01", "revenue": 1, "costs": 1}, {"period": "2026-04", "revenue": 2, "costs": 1}]), None)["dataQuality"]
    assert next(x for x in gap["factors"] if x["factor"] == "period_continuity")["value"] == 1
    est = I.insight("unit_economics", ds(D.validated_rows()["unit_economics"]), None)["dataQuality"]
    share = next(x for x in est["factors"] if x["factor"] == "calculated_vs_estimated")
    assert 0 < share["value"] < 100 and "estimates" in share["note"]


def test_pricing_price_volume_margin_context_and_early_warning():
    rows = [{"product": "Loaf", "price": 50, "quantity": 1000, "unit_cost": 30}, {"product": "Loaf", "price": 55, "quantity": 900, "unit_cost": 30},
            {"product": "Loaf", "price": 60, "quantity": 800, "unit_cost": 31}, {"product": "Bun", "price": 20, "quantity": 100, "unit_cost": 10}]
    i = I.insight("pricing", ds(rows), {"currency": "NOK"})
    f = next(x["text"] for x in i["keyFindings"] if x["text"].startswith("Loaf, first to last"))
    assert "price +20.0%" in f and "volume -20.0%" in f and "revenue at those figures -4.0%" in f               # 50*1000=50000 -> 60*800=48000
    assert any("volume fell" in r["text"] and "-4.0%" in r["text"] for r in i["riskIndicators"])
    w = next(x for x in i["earlyWarnings"] if x["id"].startswith("pricing_price_up_volume_down"))
    assert "price rose twice in a row" in w["text"]
    assert any("responding to price" in x["text"] and "equally reflect seasonality" in x["text"] for x in i["possibleExplanations"])
    j = I.insight("pricing", ds([{"product": "A", "price": 50, "quantity": 100, "unit_cost": 30}, {"product": "A", "price": 55, "quantity": 99, "unit_cost": 30}]), None)
    assert any("did not coincide with a volume loss" in p["text"] for p in j["positiveIndicators"]) or any("outweighed" in p["text"] for p in j["positiveIndicators"])


def test_unit_economics_cac_vs_arpu_is_not_automatically_negative():
    rows = [{"period": "2026-01", "marketing_spend": 6000, "new_customers": 60, "revenue": 40000, "active_customers": 400, "churned_customers": 12, "variable_cost": 20000},
            {"period": "2026-02", "marketing_spend": 6600, "new_customers": 60, "revenue": 50000, "active_customers": 400, "churned_customers": 12, "variable_cost": 25000}]
    i = I.insight("unit_economics", ds(rows), {"currency": "NOK"})
    f = next(x for x in i["keyFindings"] if "CAC +10.0%" in x["text"])                                          # 100 -> 110
    assert "revenue per active customer +25.0%" in f["text"] and f["basis"] == "estimated" and "Estimate" in f["text"]
    assert any("not read as negative on its own" in p["text"] for p in i["positiveIndicators"])
    loss = [dict(rows[0]), dict(rows[1], new_customers=60, churned_customers=70)]
    j = I.insight("unit_economics", ds(loss), None)
    assert {r["id"]: r["status"] for r in j["earlyWarningRules"]}["ue_net_customer_loss"] == "triggered"


def test_financial_health_combines_liquidity_leverage_and_profitability():
    def yr(p, ca, cl, ta, tl, te, ebit, ni, rev):
        return {"period": p, "currency": "NOK", "current_assets": ca, "current_liabilities": cl, "retained_earnings": 100000, "operating_income": ebit, "total_assets": ta,
                "total_liabilities": tl, "total_equity": te, "revenue": rev, "net_income": ni, "interest_expense": 10000}
    tension = I.insight("risk", ds([yr("2025", 500000, 620000, 2000000, 800000, 1200000, 200000, 150000, 3000000), yr("2024", 600000, 580000, 1900000, 800000, 1100000, 180000, 120000, 2800000)]), None)
    assert any("timing of short-term liabilities" in f["text"] for f in tension["keyFindings"])                 # liquidity weak, equity and result solid: not read as insolvency
    comp = I.insight("risk", ds([yr("2025", 500000, 620000, 1000000, 950000, 50000, -20000, -30000, 3000000), yr("2024", 600000, 580000, 1000000, 900000, 100000, 20000, 10000, 2800000)]), None)
    r = next(x for x in comp["riskIndicators"] if "compound" in x["text"])
    assert r["severity"] == "high"
    assert {w["id"] for w in comp["earlyWarnings"]} >= {"risk_multi_ratio_deterioration"}


def test_governance_journey_voc_campaign_contextual_findings():
    g = I.insight("governance", ds([{"kpi_name": "A", "target": 10, "current_value": 8, "owner": "X"}, {"kpi_name": "B", "target": 5, "current_value": 3, "owner": "X"},
                                    {"kpi_name": "C", "target": 1, "current_value": 1}, {"kpi_name": "D", "target": 4}]), None)
    assert any("A: actual 8 against target 10 (-20.0% versus target" in f["text"] for f in g["keyFindings"])
    ids = {w["id"] for w in g["earlyWarnings"]}
    assert {"governance_no_owner", "governance_no_value"} <= ids
    j = I.insight("journey", ds([{"stage": "Visit", "users": 1000}, {"stage": "Basket", "users": 200}, {"stage": "Paid", "users": 150}]), None)
    f = next(x["text"] for x in j["keyFindings"] if "accounts for" in x["text"])
    assert "'Basket' accounts for 94.1% of all people lost" in f and "800 of 850" in f                         # 800/850
    assert any("overall conversion" in x["text"].lower() and "15.0%" in x["text"] for x in j["keyFindings"])
    v = I.insight("voc", ds([{"theme": "Wait", "score": 2.8, "responses": 50}, {"theme": "Staff", "score": 4.6, "responses": 10}]), None)
    assert any(w["id"] == "voc_low_theme_many_responses" and "56.0%" in w["text"] for w in v["earlyWarnings"])
    assert any(w["id"] == "voc_few_responses" for w in v["earlyWarnings"])
    assert any("weighted overall score" in x["text"].lower() and "62.0%" in x["text"] for x in v["keyFindings"])   # (56*50+92*10)/60
    c = I.insight("campaign", ds([{"channel": "A", "spend": 1000, "revenue": 500}, {"channel": "B", "spend": 1000, "revenue": 4000}]), None)
    assert any("50.0% of ad spend" in x["text"] for x in c["keyFindings"]) and any(w["id"] == "campaign_spend_in_low_roas" for w in c["earlyWarnings"])


def test_cashflow_and_unknown_modules_get_rule_based_reading_without_a_calculator():
    rows = [{"period": f"2026-0{i}", "operating_cf": -5000, "investing_cf": 0, "financing_cf": 0, "cash_inflows": 20000, "cash_outflows": 25000, "closing_cash": 30000 - 5000 * (i - 1)} for i in (1, 2, 3, 4)]
    i = I.insight("cashflow", ds(rows), {"currency": "NOK"})
    assert i["available"] and "Accounting profit is never used as a cash flow" in texts(i["keyFindings"])
    w = {x["id"] for x in i["earlyWarnings"]}
    assert {"cashflow_negative_operating", "cashflow_closing_declining"} <= w
    assert any("illustration" in x["text"] and x["basis"] == "estimated" for x in i["keyFindings"])             # runway: 15000 / 5000 = 3.0 periods
    assert "3.0 periods" in texts(i["keyFindings"]) and "cashflow_runway_short" in w
    assert I.insight("cashflow", ds([{"period": "2026-01", "closing_cash": 100}]), None)["dataQuality"]["level"] in ("limited", "insufficient")


FJORD = [{"cohort": "2026-01", "period_offset": 0, "active_users": 100}, {"cohort": "2026-01", "period_offset": 1, "active_users": 62},
         {"cohort": "2026-01", "period_offset": 2, "active_users": 48}, {"cohort": "2026-02", "period_offset": 0, "active_users": 90},
         {"cohort": "2026-02", "period_offset": 1, "active_users": 58}]


def test_behavior_fjordbakeri_cohort_reading_size_period_one_and_january_48():
    i = I.insight("behavior", ds(FJORD), {"currency": "NOK"})
    allf = texts(i["keyFindings"])
    assert "Cohort size 2026-01 to 2026-02: 100 to 90 (-10, -10.0%)" in allf                                     # (i) size down 100 -> 90
    assert "62.0% to 64.4%, +2.4 pp absolute and +3.9% relative" in allf                                         # (ii) 58/90 = 64.44 ; +2.44 pp ; +3.94 %
    assert "cohort sizes 100 and 90" in allf and "2.2 customer(s)" in allf                                       # 2.44 pp is about 2.2 customers of the 90-customer cohort
    assert any("62.0% to 64.4%" in p["text"] and "tentative improvement, not proof of a lasting trend" in p["text"] for p in i["positiveIndicators"])
    assert "Cohort 2026-01 (n = 100) fell from 62.0% at period 1 to 48.0% at period 2 (-14.0 pp, -22.6% relative)" in allf          # (iii) January 48%
    assert "38.0%" in allf and "22.6%" in allf                                                                  # churn per period: 38/100 then 14/62
    assert "38 of the 52 customers lost by period 2 (73.1%) were lost in the first period" in allf
    mon = next(f["text"] for f in i["keyFindings"] if "observation to monitor" in f["text"])
    assert "not a risk finding" in mon and "no deterioration is declared" in mon and "no other cohort has been observed at period 2" in mon
    assert i["riskIndicators"] == []                                                                            # nothing unsupported is declared a risk
    assert any(a["text"].startswith("Check onboarding") for a in i["recommendedActions"]) and any("Track 2026-02 at period 2" in a["text"] for a in i["recommendedActions"])
    p1 = next(f["text"] for f in i["keyFindings"] if f["text"].startswith("Period 1:"))
    assert "2 eligible cohort(s) (2026-01, 2026-02)" in p1 and "63.2% unweighted" in p1 and "63.2% size-weighted" in p1 and "(120 of 190 customers)" in p1
    p2 = next(f["text"] for f in i["keyFindings"] if f["text"].startswith("Period 2:"))
    assert "1 eligible cohort(s) (2026-01)" in p2 and "not counted as zero" in p2
    ca = i["context"]["cohortAnalysis"]
    assert ca["periodChanges"][0]["unweighted"]["pp"] == -14.0 and ca["periodChanges"][0]["cohorts"] == ["2026-01"]
    expl = " ".join(x["text"] for x in i["possibleExplanations"])
    assert "fewer customers being acquired" in expl and "weak onboarding" in expl and all(x["kind"] == "possible" for x in i["possibleExplanations"])
    assert any("one customer equals 1.0 pp" in l for l in i["limitations"]) and any("Small cohorts make percentages volatile" in l for l in i["limitations"])
    rows = {r["label"]: r for r in i["periodComparison"]["rows"]}
    assert rows["Cohort size"]["previous"] == 100 and rows["Cohort size"]["current"] == 90
    r1 = rows["Retention at period 1"]
    assert r1["changeUnit"] == "pp" and abs(r1["change"] - 2.4444) < 1e-3 and abs(r1["relativeChangePct"] - 3.94) < 6e-3 and r1["direction"] == "better"
    assert "63.2% unweighted and 63.2% size-weighted" in i["executiveSummary"] and "+2.4 pp" in i["executiveSummary"]
    assert {r["id"]: r["status"] for r in i["earlyWarningRules"]}["behavior_consecutive_decline"] == "not_enough_data"      # needs 3 cohorts


def test_behavior_missing_observation_never_counts_as_zero_in_the_text():
    rows = FJORD + [{"cohort": "2026-03", "period_offset": 0, "active_users": 20}]                              # no later observation for 2026-03
    i = I.insight("behavior", ds(rows), None)
    p1 = next(f["text"] for f in i["keyFindings"] if f["text"].startswith("Period 1:"))
    assert "2 eligible cohort(s)" in p1 and "2026-03" not in p1
    assert any(w["id"] == "behavior_small_cohorts" and "2026-03" in w["text"] for w in i["earlyWarnings"])


def test_behavior_three_cohorts_consecutive_decline_triggers_the_early_warning():
    rows = []
    for n, (s, r1) in zip(("2026-01", "2026-02", "2026-03"), ((100, 70), (100, 65), (100, 60))):
        rows += [{"cohort": n, "period_offset": 0, "active_users": s}, {"cohort": n, "period_offset": 1, "active_users": r1}]
    i = I.insight("behavior", ds(rows), None)
    w = next(x for x in i["earlyWarnings"] if x["id"] == "behavior_consecutive_decline")
    assert "70.0% -> 65.0% -> 60.0%" in w["text"]


def test_routes_keep_old_keys_and_add_v2_keys(monkeypatch, tmp_path):
    import os
    from fastapi.testclient import TestClient
    from global_markets.smb import store as st
    k = tmp_path / "master.key"
    k.write_text(st.generate_key_text())
    os.chmod(k, 0o600)
    monkeypatch.setenv("BIAP_GLOBAL_DATA_DIR", str(tmp_path / "gdata"))
    monkeypatch.setenv("SMB_MODULES_ENABLED", "1")
    monkeypatch.setenv(st.KEY_ENV, str(k))
    monkeypatch.delenv("BIAP_AUTH_JWT_SECRET", raising=False)
    from global_api_server import app
    c, h, B = TestClient(app), {"Authorization": "Bearer tenant-a"}, "/global/smb"
    assert c.put(f"{B}/datasets/behavior", headers=h, json={"rows": [{k2: str(v) for k2, v in r.items()} for r in FJORD]}).json()["saved"]
    one = c.get(f"{B}/insights/behavior", headers=h).json()
    for k2 in V2 + OLD:
        assert k2 in one, k2
    allj = c.get(f"{B}/insights", headers=h).json()
    assert allj["available"] == ["behavior"] and "possibleExplanations" in allj["insights"]["behavior"]
    assert "Cohort size 2026-01 to 2026-02: 100 to 90" in texts(one["keyFindings"])
