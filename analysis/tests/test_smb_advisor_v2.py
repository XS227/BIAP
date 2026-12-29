"""Advisor v2 (0.3.36): nine analytical components, coordination (conflicts, ranked priorities), four action horizons, origin labels, listed vs smb.
Synthetic rows only; expected values are plain arithmetic."""
import copy
import json
import re

from global_markets.smb import advisor
from global_markets.smb.advisor_components import COMPONENTS, HORIZONS
from test_smb_advisor import adv, load_all
from test_smb_e2e_fixtures import A, B, C, client  # noqa: F401

EV = {"module", "metric", "value", "unit", "period", "basis", "calculation", "origin", "source"}
BASIS = {"calculated", "estimated", "assumption", "official", "market"}
BUY_SELL = re.compile(r"\b(buy|sell|hold|outperform|underperform|target price|price target)\b", re.I)


def ds(rows, **kw):
    return {"rows": rows, "confirmed": True, "source": kw.pop("source", "manual"), **kw}


def conflicting():
    """Growing, target-beating company that burns cash, with strong satisfaction but weak retention and a price premium that customers dislike."""
    kp = [{"period": f"2026-{m:02d}", "revenue": 100000 + 8000 * m, "costs": 80000 + 3000 * m, "customers": 100 - m, "target_revenue": 105000 + 7000 * m} for m in range(1, 13)]
    cf = [{"period": f"2026-{m:02d}", "opening_cash": 200000 - 15000 * (m - 1), "cash_inflows": 90000, "cash_outflows": 105000, "closing_cash": 200000 - 15000 * m} for m in range(1, 13)]
    return {"kpi": ds(kp), "cashflow": ds(cf),
            "risk": ds([{"period": "2025", "currency": "NOK", "current_assets": 100.0, "current_liabilities": 300.0, "retained_earnings": -50.0, "operating_income": -10.0, "total_assets": 500.0, "total_liabilities": 450.0, "total_equity": 50.0}]),
            "campaign": ds([{"channel": "Ads", "spend": 1000.0, "revenue": 3000.0}]),
            "unit_economics": ds([{"period": "2026-01", "marketing_spend": 1000, "new_customers": 10, "revenue": 9000, "active_customers": 100, "churned_customers": 15, "variable_cost": 4000},
                                  {"period": "2026-02", "marketing_spend": 1000, "new_customers": 9, "revenue": 9000, "active_customers": 95, "churned_customers": 14, "variable_cost": 4000}]),
            "pricing": ds([{"product": "Cut", "price": 800.0, "quantity": 10, "unit_cost": 100.0, "competitor_price": 700.0}]),
            "voc": ds([{"theme": "Price", "score": 2.5, "responses": 10, "scale_max": 5}, {"theme": "Staff", "score": 4.8, "responses": 10, "scale_max": 5}])}


def comp(a, cid):
    return next(c for c in a["components"] if c["id"] == cid)


def check_ev(e):
    assert EV <= set(e) and e["basis"] in BASIS and e["origin"] in ("internal", "official", "public") and e["calculation"], e


def test_nine_components_with_status_findings_evidence():
    a = advisor.analyze(conflicting(), {"currency": "NOK"})
    assert [c["id"] for c in a["components"]] == [c for c, _ in COMPONENTS] and len(a["components"]) == 9
    for c in a["components"]:
        assert c["status"] in ("assessed", "cannot_assess") and {"title", "findings", "evidence"} <= set(c)
        for f in c["findings"]:
            assert (EV - {"source"}) <= set(f) and f["basis"] in BASIS and f["origin"] in ("internal", "official", "public") and f["evidence"], f["id"]
            [check_ev(e) for e in f["evidence"]]
    assert comp(a, "cash_flow_liquidity")["status"] == "assessed" and comp(a, "market_competitor")["status"] == "assessed"
    assert a["externalAi"]["available"] is False and a["externalAi"]["requiresConsent"] is True and "not enabled" in a["externalAi"]["note"]


def test_every_action_has_evidence_and_four_horizons_present():
    a = advisor.analyze(conflicting(), {"currency": "NOK"})
    assert list(a["actions"]) == [h for h, _ in HORIZONS]
    assert all(a["actions"][h] for h in a["actions"]), {h: len(v) for h, v in a["actions"].items()}
    for h, lst in a["actions"].items():
        for x in lst:
            assert x["action"] and x["rationale"] and x["kpi"] and x["limitations"] and x["expectedDirection"] in ("improve", "reduce", "stabilise") and x["evidence"], x["id"]
            [check_ev(e) for e in x["evidence"]]
    rows = a["actionPlanRows"]
    assert len(rows) == sum(len(v) for v in a["actions"].values()) and {"horizon", "action", "rationale", "kpi", "expectedDirection", "limitations", "evidence"} <= set(rows[0])
    assert {r["horizon"] for r in rows} == {l for _, l in HORIZONS}
    assert not any("generic" in x["action"].lower() for v in a["actions"].values() for x in v)


def test_conflicts_between_financial_and_customer_indicators_detected_with_evidence_and_ranked():
    a = advisor.analyze(conflicting(), {"currency": "NOK"})
    st = {x["id"]: x for x in a["coordination"]["conflicts"]}
    for cid in ("growth_vs_liquidity", "target_vs_cash_burn", "profit_vs_cash", "price_vs_voc", "revenue_vs_customers"):
        assert st[cid]["status"] == "detected" and len(st[cid]["pair"]) == 2 and st[cid]["evidence"], cid
    assert st["roas_vs_ltv_cac"]["status"] == "not_detected"                       # ROAS 3x is above break-even, but LTV:CAC here is fine: not claimed
    pr = a["coordination"]["priorities"]
    assert [p["rank"] for p in pr] == list(range(1, len(pr) + 1)) and [p["score"] for p in pr] == sorted((p["score"] for p in pr), reverse=True)
    top = pr[0]
    assert top["why"].startswith("Rank 1: severity") and "breadth" in top["why"] and "evidence quality" in top["why"]
    near = round({"high": 3, "medium": 2, "low": 1}[top["severity"]] * top["breadth"] * top["evidenceQuality"], 1)
    assert abs(top["score"] - near) < 0.06
    assert "severity" in a["coordination"]["rankFormula"] and a["coordination"]["conflictsDetected"] == sum(1 for x in st.values() if x["status"] == "detected")


def test_roas_above_break_even_but_ltv_cac_low_is_a_conflict():
    d = {"campaign": ds([{"channel": "Ads", "spend": 1000.0, "revenue": 5000.0}]),
         "unit_economics": ds([{"period": "2026-01", "marketing_spend": 3000, "new_customers": 3, "revenue": 4000, "active_customers": 20, "churned_customers": 8, "variable_cost": 2000},
                               {"period": "2026-02", "marketing_spend": 3000, "new_customers": 3, "revenue": 4000, "active_customers": 15, "churned_customers": 6, "variable_cost": 2000}])}
    a = advisor.analyze(d)
    x = next(x for x in a["coordination"]["conflicts"] if x["id"] == "roas_vs_ltv_cac")
    assert x["status"] == "detected" and {e["module"] for e in x["evidence"]} == {"campaign", "unit_economics"}


def test_cost_growth_below_revenue_growth_is_efficiency_not_a_risk():
    rows = [{"period": "2026-01", "revenue": 3000.0, "costs": 2200.0}, {"period": "2026-02", "revenue": 3171.0, "costs": 2272.6}]        # +5.7%, +3.3%, profit +12.3%
    a = advisor.analyze({"kpi": ds(rows)})
    f = next(x for x in comp(a, "financial_management")["findings"] if x["id"] == "efficiency_improved")
    assert f["kind"] == "strength" and f["severity"] == "info" and "5.7%" in f["detail"] and "3.3%" in f["detail"] and "12.3%" in f["detail"]
    assert not any(x["id"] == "costs_outgrow_revenue" for x in comp(a, "financial_management")["findings"])
    assert any(x["id"] == "efficiency_improved" for x in a["actions"]["longTerm"])                                                 # kept as a sustain action
    worse = advisor.analyze({"kpi": ds([{"period": "2026-01", "revenue": 1000.0, "costs": 700.0}, {"period": "2026-02", "revenue": 1050.0, "costs": 800.0}])})
    assert any(x["id"] == "costs_outgrow_revenue" for x in comp(worse, "financial_management")["findings"])


def test_cannot_assess_paths_name_what_is_needed_and_never_zero_risk():
    a = advisor.analyze({"voc": ds([{"theme": "Price", "score": 3.0, "responses": 5, "scale_max": 5}])})
    na = [c for c in a["components"] if c["status"] == "cannot_assess"]
    assert {c["id"] for c in na} >= {"financial_management", "risk_management", "marketing_performance", "cash_flow_liquidity", "market_competitor", "sales_performance"}
    for c in na:
        assert c["findings"] == [] and c["evidence"] == [] and c["reason"] and c["needs"]
    cf = comp(a, "cash_flow_liquidity")
    assert "profit is never used as a substitute" in cf["reason"]
    assert all(x["status"] in ("cannot_assess", "not_detected") for x in a["coordination"]["conflicts"])
    assert "Cannot assess" in next(x for x in a["coordination"]["conflicts"] if x["id"] == "growth_vs_liquidity")["statement"]
    # runway only when burning and closing cash known
    ok = advisor.analyze({"cashflow": ds([{"period": "2026-01", "opening_cash": 100.0, "cash_inflows": 60.0, "cash_outflows": 40.0, "closing_cash": 120.0}])})
    assert not any(f["id"] == "cash_runway" for f in comp(ok, "cash_flow_liquidity")["findings"])


def test_cash_runway_by_hand():
    rows = [{"period": f"2026-0{m}", "opening_cash": 1000.0 - 100 * (m - 1), "cash_inflows": 400.0, "cash_outflows": 500.0, "closing_cash": 1000.0 - 100 * m} for m in range(1, 4)]
    f = next(x for x in comp(advisor.analyze({"cashflow": ds(rows)}), "cash_flow_liquidity")["findings"] if x["id"] == "cash_runway")
    assert f["value"] == 7.0 and f["unit"] == "months" and f["basis"] == "estimated"                     # 700 / 100 per month


def test_no_investment_wording_and_public_signals_are_labelled_context():
    pub = {"market": {"price": {"value": 10, "asOf": "2026-12-01", "currency": "EUR"}, "performance": {"1y": 12.5, "3y": None}}, "sector": {"name": "Software", "comparison": {"revenueGrowthPctile": 61.0}},
           "signals": {"agentConsensus": {"label": "strong buy", "score": 0.8}, "risk": {"band": "low risk"}}}
    prof = {"companyType": "listed", "currency": "EUR", "sector": "Software", "listing": {"ticker": "X"}}
    a = advisor.analyze(conflicting(), prof, pub)
    text = json.dumps({k: v for k, v in a.items() if k not in ("notice",)})
    assert not BUY_SELL.search(text.replace("investment-style wording withheld", "")), BUY_SELL.search(text)
    pc = a["publicContext"]
    assert "not an investment recommendation" in pc["label"] and pc["signals"]["agentConsensus"]["label"] == "[investment-style wording withheld]" and pc["signals"]["risk"]["band"] == "low risk"
    m = comp(a, "market_competitor")
    pub_f = [f for f in m["findings"] if f["origin"] == "public"]
    assert pub_f and all(f["basis"] == "market" and "not advice" in f["title"] or f["id"].startswith("sector_") for f in pub_f)
    assert a["investmentAdvice"] is False and a["mode"] == "management_analysis"


def test_listed_vs_smb_differences():
    d = {"kpi": ds([{"period": "2025", "revenue": 1000.0, "costs": 900.0}, {"period": "2026", "revenue": 1100.0, "costs": 950.0}], origin="official"), "risk": ds([{"period": "2025", "currency": "EUR", "current_assets": 500.0, "current_liabilities": 300.0, "retained_earnings": 100.0, "operating_income": 80.0, "total_assets": 1000.0, "total_liabilities": 500.0, "total_equity": 500.0}], origin="official")}
    pub = {"market": {"price": {"asOf": "2026-12-01"}, "performance": {"1y": 5.0}}}
    smb = advisor.analyze(d, {"companyType": "smb"}, pub)
    lst = advisor.analyze(d, {"companyType": "listed"}, pub)
    assert comp(smb, "market_competitor")["status"] == "cannot_assess" and comp(lst, "market_competitor")["status"] == "assessed"
    assert smb["publicContext"] is None and lst["publicContext"]["available"] is True
    assert comp(lst, "marketing_performance")["status"] == "cannot_assess" and "not publicly disclosed" in comp(lst, "marketing_performance")["reason"]
    assert comp(lst, "customer_behaviour")["status"] == "cannot_assess" and "not publicly disclosed" in comp(lst, "customer_behaviour")["reason"]
    assert not any(x["id"].startswith("gap_marketing") or x["id"].startswith("gap_customer") for h in lst["actions"].values() for x in h)   # no demand to invent internal metrics
    assert lst["companyType"] == "listed" and smb["companyType"] == "smb"
    # nothing public leaks into internal evidence and nothing internal into the public context
    assert all(e["origin"] != "public" for c in lst["components"] if c["id"] != "market_competitor" for e in c["evidence"])
    assert "revenue" not in json.dumps(lst["publicContext"])


def test_origin_labels_internal_vs_official():
    d = {"kpi": ds([{"period": "2025", "revenue": 1000.0, "costs": 900.0}, {"period": "2026", "revenue": 1100.0, "costs": 950.0}], origin="official"),
         "risk": ds([{"period": "2025", "currency": "EUR", "current_assets": 100.0, "current_liabilities": 300.0, "retained_earnings": 10.0, "operating_income": 8.0, "total_assets": 1000.0, "total_liabilities": 500.0, "total_equity": 500.0}])}
    a = advisor.analyze(d, {"companyType": "listed"})
    assert {e["origin"] for f in comp(a, "financial_management")["findings"] for e in f["evidence"] if e["module"] == "kpi"} == {"official"}
    assert {e["origin"] for f in comp(a, "risk_management")["findings"] for e in f["evidence"]} == {"internal"}
    assert {e["source"] for f in comp(a, "financial_management")["findings"] for e in f["evidence"] if e["module"] == "kpi"} == {"official statement"}


def test_bank_gets_no_distress_score():
    d = {"risk": ds([{"period": "2025", "currency": "EUR", "current_assets": 100.0, "current_liabilities": 300.0, "retained_earnings": 10.0, "operating_income": 8.0, "total_assets": 1000.0, "total_liabilities": 900.0, "total_equity": 100.0}])}
    a = advisor.analyze(d, {"companyType": "listed", "sector": "Banks"})
    ids = {f["id"] for f in comp(a, "risk_management")["findings"]}
    assert "distress_model_not_applicable" in ids and "altman_zone" not in ids and not any(f["id"] == "growth_vs_health" for f in a["findings"])


def test_no_mutation_and_deterministic():
    d = conflicting()
    prof = {"companyType": "listed", "currency": "NOK", "sector": "Retail"}
    pub = {"market": {"performance": {"1y": 3.0}}, "signals": {"risk": {"band": "x"}}}
    before = (copy.deepcopy(d), copy.deepcopy(prof), copy.deepcopy(pub))
    a1 = advisor.analyze(d, prof, pub)
    a2 = advisor.analyze(d, prof, pub)
    assert (d, prof, pub) == before
    assert json.dumps(a1, sort_keys=True, default=str) == json.dumps(a2, sort_keys=True, default=str)


def test_sample_data_stays_out_and_empty_is_unavailable():
    a = advisor.analyze({"kpi": ds([{"period": "2026-01", "revenue": 1.0, "costs": 2.0}], source="demo")})
    assert a["sample"] and "components" in a and all(e["source"] == "demo" for e in comp(a, "financial_management")["evidence"])
    assert advisor.analyze({})["available"] is False and "components" not in advisor.analyze({})


def test_route_returns_v2_and_tenant_isolation(client):
    load_all(client)
    a = adv(client)
    assert len(a["components"]) == 9 and a["externalAi"]["available"] is False and a["actionPlanRows"] is not None
    assert adv(client, C)["available"] is False and "components" not in adv(client, C)
