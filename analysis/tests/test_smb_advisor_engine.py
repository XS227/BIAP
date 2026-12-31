"""Business Advisor as a management analysis engine (v0.3.35): evidence on everything, medium plan, evidence based scenarios, 'cannot assess' for missing data,
calculated / estimated / assumption labels, reliability per module. Uses the Fjordbakeri fixtures and small synthetic rows; no external service."""
import copy

from global_markets.smb import advisor
from global_markets.smb.fields import ORDER
from test_smb_advisor import LOADED, adv, load_all
from test_smb_e2e_fixtures import A, B, client  # noqa: F401

EV_KEYS = {"module", "metric", "value", "unit", "period", "basis", "calculation", "source"}
BASES = {"calculated", "estimated", "assumption"}


def ds(rows, source="manual"):
    return {"rows": rows, "source": source, "confirmed": True}


def check_ev(e):
    assert EV_KEYS <= set(e), e
    assert e["basis"] in BASES and e["calculation"] and e["source"] in ("saved data", "demo"), e


def test_every_finding_and_recommendation_carries_complete_evidence(client):
    load_all(client)
    a = adv(client)
    assert a["findings"] and a["recommendations"]
    for f in a["findings"]:
        assert f["basis"] in BASES and f["domain"] in ("financial", "operational")
        if f["id"] != "few_modules":
            assert f["evidence"], f["id"]
        [check_ev(e) for e in f["evidence"]]
    for r in a["recommendations"]:
        assert r["evidence"], r["basedOn"]
        [check_ev(e) for e in r["evidence"]]
    for k in a["keyFindings"]:
        assert k["evidence"]
    for rel in a["relationships"]:
        [check_ev(e) for e in rel["evidence"]]
    # the evidence value is the figure the module computed (break-even ROAS case is checked by hand in test_smb_advisor)
    gov = next(f for f in a["findings"] if f["id"] == "governance_off")
    assert gov["evidence"][0]["module"] == "governance" and gov["evidence"][0]["source"] == "saved data"


def test_response_structure_and_backward_compatible_fields(client):
    load_all(client)
    a = adv(client)
    for k in ("executiveSummary", "keyFindings", "riskAlerts", "conflicts", "planShortTerm", "planMedium", "planLong", "forecasts", "scenarios", "missingInformation", "dataQuality",
              "relationships", "findings", "recommendations", "plan", "forecast", "cashFlow", "metrics", "counts", "overall", "withheld"):
        assert k in a, k
    assert set(a["riskAlerts"]) == {"financial", "operational", "cannotAssess"}
    assert a["plan"]["shortTerm"] == a["planShortTerm"] and a["plan"]["longTerm"] == a["planLong"]
    assert a["planMedium"], "a medium (3-12 months) plan is present"
    assert all(r["horizon"] == "medium" for r in a["planMedium"])
    assert {r["id"] for r in a["relationships"]} == {"revenue_profitability", "pricing_margins", "advertising_cac", "retention_ltv", "liquidity_risk", "objectives_actual", "revenue_vs_cost_growth", "profit_vs_cash_flow", "debt_vs_investment", "liquidity_vs_capex", "retention_vs_acquisition", "retained_earnings_vs_equity_debt", "short_term_vs_long_term_investment"}
    assert all(c["kind"] in ("conflict", "data") for c in a["conflicts"])
    assert a["executiveSummary"]["headline"] and f"{len(LOADED)} of {len(ORDER)}" in a["executiveSummary"]["text"]
    assert not a["forecasts"]["revenueProfit"]["available"] and a["forecasts"]["cashFlow"]["available"] is False   # fixture has 3 months: withheld
    assert "confidence" not in repr([q["reliability"] for q in a["dataQuality"]]).replace("not a statistical confidence", "")


def test_reliability_indicator_per_module_has_periods_completeness_and_basis_shares(client):
    load_all(client)
    for q in adv(client)["dataQuality"]:
        r = q["reliability"]
        assert r["level"] in ("low", "fair", "good") and r["periods"] == len(q["periods"]) and "completenessPct" in r
        if q["shares"]:
            assert abs(sum(q["shares"].values()) - 100) < 0.3 and set(q["shares"]) == BASES
    ue = next(q for q in adv(client)["dataQuality"] if q["module"] == "unit_economics")
    assert ue["shares"]["estimated"] > 0                                                      # LTV and payback rest on assumptions


def test_missing_data_is_cannot_assess_never_zero_risk():
    a = advisor.analyze({"voc": ds([{"theme": "Price", "score": 3.0}])})
    rel = {r["id"]: r for r in a["relationships"]}
    for rid in ("revenue_profitability", "liquidity_risk", "advertising_cac", "retention_ltv", "pricing_margins", "objectives_actual"):
        assert rel[rid]["status"] == "cannot_assess" and rel[rid]["assessment"] is None and "Cannot assess" in rel[rid]["statement"] and rel[rid]["evidence"] == []
        assert rel[rid]["missing"] and rel[rid]["basis"] == "unavailable"          # a relationship without its variables is never labelled "calculated"
    assert len(a["riskAlerts"]["cannotAssess"]) == 13 and a["riskAlerts"]["financial"] == []
    assert not any(f["modules"][0] in ("risk", "kpi") for f in a["findings"])                # no liquidity finding is invented
    assert "Cannot assess" in a["executiveSummary"]["text"]
    assert any(m["kind"] == "relationship" for m in a["missingInformation"])
    assert a["scenarios"] == []                                                              # no KPI, pricing or campaign inputs: nothing simulated


def test_scenarios_only_when_inputs_exist_labelled_simulation_and_nothing_saved():
    kpi = ds([{"period": "2026-01", "revenue": 100000.0, "costs": 80000.0}, {"period": "2026-02", "revenue": 110000.0, "costs": 85000.0}])
    camp = ds([{"channel": "Ads", "spend": 1000.0, "revenue": 4000.0}])
    only_kpi = advisor.analyze({"kpi": kpi})
    assert [s["id"] for s in only_kpi["scenarios"]] == ["price_up_5", "price_down_5", "cost_down_5"]
    only_camp = advisor.analyze({"campaign": camp})
    assert [s["id"] for s in only_camp["scenarios"]] == ["ads_up_10", "ads_down_10"]
    both_data = {"kpi": kpi, "campaign": camp}
    before = copy.deepcopy(both_data)
    both = advisor.analyze(both_data)
    assert both_data == before                                                               # copies only
    assert {s["id"] for s in both["scenarios"]} == {"price_up_5", "price_down_5", "cost_down_5", "ads_up_10", "ads_down_10"}
    p = next(s for s in both["scenarios"] if s["id"] == "price_up_5")
    assert p["label"].startswith("Simulation") and p["saved"] is False and p["basis"] == "assumption" and p["evidence"] and all(e["basis"] == "assumption" for e in p["evidence"])
    # 110000 * 1.05 = 115500; costs unchanged 85000 -> 30500 (hand arithmetic)
    d = next(x for x in p["delta"] if x["metric"] == "Revenue minus entered costs")
    assert d["baseline"] == 25000 and abs(d["scenario"] - 30500) < 1e-6
    assert all("Simulation" in s["label"] for s in both["scenarios"])
    # a medium-term recommendation can cite a profit scenario; it is an assumption based statement
    rec = [r for r in both["recommendations"] if r["basedOn"].startswith("scenario_")]
    assert all(r["basis"] == "assumption" and r["horizon"] == "medium" and r["evidence"] for r in rec)


def test_basis_labels_calculated_estimated_and_assumption_all_occur(client):
    load_all(client)
    a = adv(client)
    seen = {e["basis"] for f in a["findings"] for e in f["evidence"]} | {e["basis"] for s in a["scenarios"] for e in s["evidence"]}
    assert seen == BASES
    ltv = next(f for f in a["findings"] if f["id"] == "ltv_cac_low") if any(f["id"] == "ltv_cac_low" for f in a["findings"]) else None
    if ltv:
        assert ltv["basis"] == "estimated" and ltv["horizon"] == "medium"
    forecast_a = a["forecasts"]["assumptions"]
    assert forecast_a == [] or all(isinstance(x, str) for x in forecast_a)


def test_forecast_with_enough_months_has_assumptions_and_limitations():
    rows = [{"period": f"2026-{m:02d}", "revenue": 100 + 10 * (m - 1), "costs": 60 + 4 * (m - 1)} for m in range(1, 9)]
    a = advisor.analyze({"kpi": ds(rows)})
    f = a["forecasts"]
    assert f["revenueProfit"]["available"] and f["assumptions"] and f["limitations"] and f["cashFlow"]["available"] is False
    assert any("confidence" in x for x in f["limitations"])


def test_demo_data_stays_labelled_in_evidence_and_summary():
    a = advisor.analyze({"kpi": ds([{"period": "2026-01", "revenue": 1000.0, "costs": 900.0}, {"period": "2026-02", "revenue": 1100.0, "costs": 1000.0}], "demo")})
    assert a["sample"] and a["executiveSummary"]["headline"].startswith("SAMPLE DATA")
    assert all(e["source"] == "demo" for r in a["relationships"] for e in r["evidence"]) and all(s["sample"] for s in a["scenarios"])
    assert all(e["source"] == "demo" for s in a["scenarios"] for e in s["evidence"])


def test_revenue_growth_without_profit_is_a_revenue_profitability_concern():
    rows = [{"period": "2026-01", "revenue": 100.0, "costs": 70.0}, {"period": "2026-02", "revenue": 120.0, "costs": 100.0}]
    rel = next(r for r in advisor.analyze({"kpi": ds(rows)})["relationships"] if r["id"] == "revenue_profitability")
    assert rel["assessment"] == "concern" and "not turning into profit" in rel["statement"]
    assert [e["value"] for e in rel["evidence"]] == [20.0, round(100 * 20 / 120, 1)] or rel["evidence"][0]["value"] == 20.0
