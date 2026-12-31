"""Final QA (31 Dec 2026): report defects and the cross-variable management reading. Each test names the defect it guards."""
import pytest

from global_markets.smb import advisor, confidence, crossvar, demo_company, financial_intel, insights, modules, ratios
from global_markets.smb.rounding import half_up, pp


def ds(rows, source="manual"):
    return {"rows": rows, "source": source, "confirmed": True, "savedAt": "t"}


RISK_25 = {"period": "2025", "currency": "NOK", "current_assets": 900, "current_liabilities": 600, "retained_earnings": 400, "operating_income": 260, "total_assets": 2000,
           "total_liabilities": 1100, "total_equity": 900, "revenue": 3400, "net_income": 200, "cash": 300, "total_debt": 500, "depreciation_amortization": 80}
RISK_24 = {"period": "2024", "currency": "NOK", "current_assets": 800, "current_liabilities": 400, "retained_earnings": 300, "operating_income": 210, "total_assets": 1800,
           "total_liabilities": 900, "total_equity": 900, "revenue": 3050, "net_income": 150, "cash": 350, "total_debt": 400, "depreciation_amortization": 70}


# ------------------------------------------------------------------------------------------------ defect: 2024 chosen instead of 2025
@pytest.mark.parametrize("order", [(RISK_25, RISK_24), (RISK_24, RISK_25)])
def test_latest_risk_year_is_2025_whatever_the_row_order(order):
    a = advisor.analyze({"risk": ds([dict(r) for r in order])})
    rel = {r["id"]: r for r in a["relationships"]}
    assert rel["liquidity_risk"]["status"] == "assessed"
    assert {e["period"] for e in rel["liquidity_risk"]["evidence"]} == {"2025"}
    risk_metrics = [m for m in a["metrics"] if m["module"] == "risk"]
    assert risk_metrics and all("2025" in m["name"] or m.get("period") in (None, "2025") for m in risk_metrics)
    assert ratios.latest_year(modules.compute("risk", [dict(r) for r in order]))["period"] == "2025"


def test_every_consumer_of_the_risk_result_agrees_on_the_latest_year():
    rows = [dict(RISK_24), dict(RISK_25)]
    res = modules.compute("risk", rows)
    assert res["years"][0]["period"] == "2025"                                   # newest first, documented
    fi = financial_intel.compute({"risk": ds(rows)}, {"companyType": "smb", "currency": "NOK"}, None)
    assert fi["period"] == "2025" and fi["previousPeriod"] == "2024"
    ins = insights.insight("risk", ds(rows), {"currency": "NOK"})
    text = " ".join(str(v) for v in ins.values() if isinstance(v, (str, list, dict)))
    assert "2025" in text


# ------------------------------------------------------------------------------------------------ defect: operating margin 7.6 % versus 7.7 %
def test_operating_margin_is_one_number_on_every_surface():
    """Demo company 2025: 260000 / 3400000 = 7.647 %. It used to be stored as 0.0765 and shown as 7.7 % in one place and 7.6 % in another."""
    exact = 260000 / 3400000 * 100
    assert half_up(exact, 1) == 7.6
    row = {**RISK_25, "revenue": 3400000.0, "operating_income": 260000.0}
    om = {m["id"]: m for m in modules.compute("risk", [row])["years"][0]["ratios"]}["operating_margin"]["value"]
    assert half_up(om * 100, 1) == 7.6 and om * 100 == pytest.approx(exact, abs=1e-6)         # not 7.65
    fi = financial_intel.compute({"risk": ds([row])}, {"companyType": "smb", "currency": "NOK"}, None)
    fim = next(m for g in fi["metrics"].values() for m in g if m["id"] == "operating_margin")["value"]
    assert fim == om                                                              # one stored value, no second rounding
    assert half_up(fim * 100, 1) == 7.6


@pytest.mark.parametrize("v,nd,expected", [(7.65, 1, 7.7), (-7.65, 1, -7.7), (7.6499999999999995, 1, 7.7), (7.644999, 1, 7.6), (0.5, 0, 1.0), (2.675, 2, 2.68), (1.005, 2, 1.01), (None, 1, None)])
def test_display_rounding_is_half_up_from_the_stored_value(v, nd, expected):
    assert half_up(v, nd) == expected


def test_percentage_points_are_a_difference_of_unrounded_percentages():
    assert pp(27.083, 28.7525) == pytest.approx(1.6695, abs=1e-6)
    assert pp(None, 3.0) is None


# ------------------------------------------------------------------------------------------------ defect: confidence contradictions, "Complete", "Calculated"
def test_three_separate_dimensions_and_one_rule_for_insights_and_advisor():
    rows = [{"period": f"2026-{m:02d}", "revenue": 100000 + m * 1000, "costs": 70000, "customers": 400 + m} for m in range(1, 5)]       # 4 months: few periods
    ins = insights.insight("kpi", ds(rows), {"currency": "NOK"})
    dims = ins["dataQuality"]["dimensions"] if "dataQuality" in ins else ins["quality"]["dimensions"]
    assert set(dims) == {"inputCompleteness", "sourceReliability", "analyticalSupport"}
    adv = advisor.analyze({"kpi": ds(rows)})
    q = next(x for x in adv["dataQuality"] if x["module"] == "kpi")
    assert q["reliability"]["dimensions"]["analyticalSupport"]["label"] == dims["analyticalSupport"]["label"]
    assert q["reliability"]["dimensions"]["inputCompleteness"]["label"] == dims["inputCompleteness"]["label"]
    assert q["reliability"]["dimensions"]["sourceReliability"]["label"] == dims["sourceReliability"]["label"]
    assert ins["dataQuality"]["confidence"] == dims["analyticalSupport"]["label"] if "dataQuality" in ins else True


def test_input_completeness_is_not_complete_when_fields_or_items_are_missing():
    assert confidence.completeness(1.0, 0)["label"] == "complete"
    assert confidence.completeness(1.0, 2)["label"] == "partial"                   # an empty missing-list is the condition, not the proof
    assert confidence.completeness(0.6, 0)["label"] == "partial"
    assert confidence.completeness(0.2, 0)["label"] == "incomplete"
    rows = [{"period": "2026-01", "revenue": 100.0}, {"period": "2026-02", "revenue": 110.0}]   # costs, customers, target never entered
    d = insights.insight("kpi", ds(rows), {"currency": "NOK"})["quality"]["dimensions"] if "quality" in insights.insight("kpi", ds(rows), {"currency": "NOK"}) else insights.insight("kpi", ds(rows), {"currency": "NOK"})["dataQuality"]["dimensions"]
    assert d["inputCompleteness"]["label"] == "incomplete"


def test_source_reliability_does_not_depend_on_the_analysis():
    assert confidence.source_reliability("pdf")["label"] == "low"
    assert confidence.source_reliability("accounting")["label"] == "high"
    assert confidence.source_reliability("demo")["label"] == "sample"


def test_a_relationship_without_its_variables_is_never_labelled_calculated():
    a = advisor.analyze({"voc": ds([{"theme": "Price", "score": 3.0}])})
    for r in a["relationships"]:
        if r["status"] == "cannot_assess":
            assert r["basis"] == "unavailable" and r["evidence"] == [] and r["assessment"] is None


def test_conflicts_are_only_reported_when_every_evidence_figure_was_calculated():
    full = {m: ds(rows) for m, rows in demo_company.validated_rows().items()}
    a = advisor.analyze(full, {"currency": "NOK"})
    for c in a["conflicts"]:
        assert c["evidence"], c["title"]
        assert all(e["value"] is not None and e["basis"] in ("calculated", "estimated", "official", "market", "assumption") for e in c["evidence"])


# ------------------------------------------------------------------------------------------------ retention: weighted and unweighted separately
def test_weighted_and_unweighted_retention_are_separate_numbers_from_the_engine():
    rows = []
    for c, size, ret in (("big", 200, 150), ("small", 10, 2)):
        rows += [{"cohort": c, "period_offset": 0, "active_users": size}, {"cohort": c, "period_offset": 1, "active_users": ret}]
    p = modules.compute("behavior", rows)["analysis"]["periods"][0]
    assert p["unweightedAvgPct"] == pytest.approx((75 + 20) / 2)
    assert p["weightedAvgPct"] == pytest.approx(152 / 210 * 100)
    assert p["weightedAvgPct"] != p["unweightedAvgPct"]


# ------------------------------------------------------------------------------------------------ cross-variable relationships
def P(period, **kw):
    return {"period": period, **kw}


def rel(rels, rid):
    return next(r for r in rels if r["id"] == rid)


# 2025: revenue +20 %, operating costs +25 % -> margin falls; hand check below
GROWTH = [P("2025", revenue=1200, operating_income=120), P("2024", revenue=1000, operating_income=100)]


def test_revenue_versus_cost_growth_hand_calculation():
    r = rel(crossvar.relationships(GROWTH), "revenue_vs_cost_growth")
    # costs: 1000-100=900 -> 1200-120=1080 : +20 %; revenue +20 %; margin 10 % -> 10 %
    assert r["status"] == "assessed" and r["assessment"] == "ok"
    ev = {e["metric"]: e["value"] for e in r["evidence"]}
    assert ev["revenue growth %"] == pytest.approx(20.0) and ev["operating cost growth %"] == pytest.approx(20.0)
    sq = [P("2025", revenue=1200, operating_income=60), P("2024", revenue=1000, operating_income=100)]       # costs 900 -> 1140: +26.7 %, margin 10 -> 5 %
    r2 = rel(crossvar.relationships(sq), "revenue_vs_cost_growth")
    assert r2["assessment"] == "concern"
    assert {e["metric"]: e["value"] for e in r2["evidence"]}["operating cost growth %"] == pytest.approx(1140 / 900 * 100 - 100)
    assert r2["layers"]["hypotheses"] and r2["layers"]["missing"]                  # the cause is a hypothesis, the cost breakdown is missing


INVEST = [P("2025", revenue=1200, operating_income=150, net_income=120, cash=200, total_debt=700, current_assets=500, current_liabilities=400, operating_cf=300, investing_cf=-420, financing_cf=20, depreciation_amortization=100, retained_earnings=500, total_equity=900),
          P("2024", revenue=1000, operating_income=120, net_income=100, cash=300, total_debt=600, current_assets=600, current_liabilities=400, operating_cf=260, investing_cf=-200, financing_cf=-30, depreciation_amortization=90, retained_earnings=400, total_equity=800)]
DETERIORATION = [P("2025", revenue=800, operating_income=-60, net_income=-90, cash=200, total_debt=700, current_assets=400, current_liabilities=450, operating_cf=-150, investing_cf=-20, financing_cf=70, depreciation_amortization=40, retained_earnings=100, total_equity=500),
                 P("2024", revenue=1000, operating_income=50, net_income=30, cash=300, total_debt=600, current_assets=600, current_liabilities=400, operating_cf=40, investing_cf=-30, financing_cf=-20, depreciation_amortization=40, retained_earnings=190, total_equity=590)]


def test_cash_decrease_driven_by_investment_is_not_called_a_deterioration():
    r = rel(crossvar.relationships(INVEST), "liquidity_vs_capex")
    text = r["statement"]
    # cash 300 -> 200 (-100); operating +300, investing -420, financing +20 (sum -100): investment-driven
    assert "investment-driven" in text and "not an operating deterioration" in text
    assert r["assessment"] is None                                                  # context, not a flag (current ratio 1.25 >= 1)
    assert any("sum -100" in c or "sum -100.0" in c or "-100" in c for c in r["layers"]["confirmed"])
    s = rel(crossvar.relationships(INVEST), "short_term_vs_long_term_investment")
    assert s["assessment"] is None and "long-term investment phase" in s["statement"]
    assert s["layers"]["hypotheses"], "whether the investment pays back is stated as a hypothesis, never as a finding"


def test_cash_decrease_from_falling_sales_and_operating_losses_is_a_deterioration():
    rels = crossvar.relationships(DETERIORATION)
    r = rel(rels, "liquidity_vs_capex")
    assert r["assessment"] == "concern" and "operating deterioration" in r["statement"] and "Falling sales" in r["statement"]
    s = rel(rels, "short_term_vs_long_term_investment")
    assert s["assessment"] == "concern" and "not a strategic choice" in s["statement"]
    p = rel(rels, "profit_vs_cash_flow")
    assert p["assessment"] == "concern"
    d = rel(rels, "debt_vs_investment")
    assert d["assessment"] == "concern" and "operating cash needs" in d["statement"]


def test_rising_debt_is_not_automatically_negative():
    r = rel(crossvar.relationships(INVEST), "debt_vs_investment")
    # debt 600 -> 700 (+100), investment outflow 420 > operating cash flow 300: partly debt-funded; revenue +20 %
    assert r["assessment"] is None
    assert "not negative by itself" in r["statement"]
    assert any("productive capacity" in m for m in r["layers"]["missing"])
    covered = [dict(INVEST[0], operating_cf=500), INVEST[1]]
    r2 = rel(crossvar.relationships(covered), "debt_vs_investment")
    assert r2["assessment"] is None and "not needed to fund investment from operations" in r2["statement"]
    assert r2["layers"]["hypotheses"]


def test_profit_versus_cash_flow_hand_calculation():
    r = rel(crossvar.relationships(INVEST), "profit_vs_cash_flow")
    conv = {e["metric"]: e["value"] for e in r["evidence"]}["cash conversion (OCF / net income)"]
    assert conv == pytest.approx(300 / 120) and r["assessment"] == "ok"
    low = [dict(INVEST[0], operating_cf=60), INVEST[1]]
    r2 = rel(crossvar.relationships(low), "profit_vs_cash_flow")
    assert r2["assessment"] == "concern" and r2["layers"]["hypotheses"]            # 60/120 = 50 %: possible reasons are hypotheses


def test_retained_earnings_identity():
    r = rel(crossvar.relationships(INVEST), "retained_earnings_vs_equity_debt")
    ev = {e["metric"]: e["value"] for e in r["evidence"]}
    assert ev["change in retained earnings"] == 100 and ev["net income not retained"] == pytest.approx(20)       # 120 - (500-400)
    assert "not negative by itself" in " ".join(r["layers"]["hypotheses"]) or r["layers"]["hypotheses"]
    assert r["assessment"] is None


def test_missing_data_is_cannot_assess_and_never_zero():
    sparse = [P("2025", revenue=1200), P("2024", revenue=1000)]
    for r in crossvar.relationships(sparse):
        assert r["status"] == "cannot_assess" and r["assessment"] is None and r["basis"] == "unavailable" and r["evidence"] == [] and r["missing"]
    # cash-flow lines missing: the cash fall is reported but not attributed
    partial = [dict(INVEST[0]), dict(INVEST[1])]
    for p in partial:
        for k in ("operating_cf", "investing_cf", "financing_cf"):
            p.pop(k)
    r = rel(crossvar.relationships(partial), "liquidity_vs_capex")
    assert r["assessment"] is None and "cannot show whether investment, operations or financing caused it" in r["statement"] and r["layers"]["missing"]
    assert "investment-driven" not in r["statement"]


def test_no_causal_claims_without_support():
    for scenario in (INVEST, DETERIORATION, GROWTH):
        for r in crossvar.relationships(scenario):
            for c in r["layers"]["confirmed"] + r["layers"]["supported"]:
                assert " because " not in c and " caused by " not in c.replace("what caused", ""), c


UE = [{"period": "2025-01", "active_customers": 1000, "churned_customers": 30, "new_customers": 50, "marketing_spend": 5000},
      {"period": "2025-02", "active_customers": 1020, "churned_customers": 60, "new_customers": 40, "marketing_spend": 8000}]


def test_retention_versus_acquisition_and_marketing_cost():
    cohort = modules.compute("behavior", [{"cohort": "A", "period_offset": 0, "active_users": 100}, {"cohort": "A", "period_offset": 1, "active_users": 80},
                                          {"cohort": "B", "period_offset": 0, "active_users": 10}, {"cohort": "B", "period_offset": 1, "active_users": 2}])["analysis"]
    r = rel(crossvar.relationships(INVEST, unit_economics=UE, cohort=cohort), "retention_vs_acquisition")
    # churn 3 % -> 5.88 %; net customers -20 while spend +60 % -> concern
    assert r["assessment"] == "concern" and "not growing the customer base" in r["statement"]
    ev = {e["metric"]: e["value"] for e in r["evidence"]}
    assert ev["retention after 1 period (weighted)"] == pytest.approx(82 / 110 * 100) and ev["retention after 1 period (unweighted)"] == pytest.approx(50.0)
    assert r["layers"]["hypotheses"]


def test_listed_company_statements_feed_the_same_engine():
    annual = [{"period": "2025-12-31", "items": {"revenue": 1200.0, "operating_income": 150.0, "net_income": 120.0, "cash_and_equivalents": 200.0, "total_debt": 700.0, "current_assets": 500.0,
                                                  "current_liabilities": 400.0, "operating_cash_flow": 300.0, "investing_cash_flow": -420.0, "financing_cash_flow": 20.0, "depreciation_amortization": 100.0,
                                                  "retained_earnings": 500.0, "total_equity": 900.0}},
              {"period": "2024-12-31", "items": {"revenue": 1000.0, "operating_income": 120.0, "net_income": 100.0, "cash_and_equivalents": 300.0, "total_debt": 600.0, "current_assets": 600.0,
                                                  "current_liabilities": 400.0, "operating_cash_flow": 260.0, "investing_cash_flow": -200.0, "financing_cash_flow": -30.0, "depreciation_amortization": 90.0,
                                                  "retained_earnings": 400.0, "total_equity": 800.0}}]
    r = rel(crossvar.relationships(crossvar.from_statements(annual), source="official annual statements"), "liquidity_vs_capex")
    assert "investment-driven" in r["statement"] and r["evidence"][0]["source"] == "official annual statements"


# ------------------------------------------------------------------------------------------------ one number across the engine, the Excel export and the app
def test_demo_operating_margin_reads_7_6_on_every_excel_sheet():
    """Exact 260000 / 3400000 = 7.647 %. Excel used to show 7.65 (two sheets) and 0.0765 (another); the app showed 7.6 or 7.7."""
    import io
    import openpyxl
    from global_markets.smb import export
    datasets = {m: ds(rows) | {"currency": "NOK"} for m, rows in demo_company.validated_rows().items()}
    wb = openpyxl.load_workbook(io.BytesIO(export.build_workbook(datasets, profile={"currency": "NOK", "companyType": "smb", "name": "Demo"})))
    shown = []
    for ws in wb:
        for row in ws.iter_rows():
            if any(isinstance(c.value, str) and c.value.strip().lower() == "operating margin" for c in row):
                for c in row:
                    if isinstance(c.value, (int, float)) and not isinstance(c.value, bool) and c.column > 2 and abs(c.value) < 1000:
                        fmt = c.number_format
                        v = c.value * 100 if fmt.endswith("%") else c.value
                        shown.append((ws.title, c.coordinate, half_up(v, 1), fmt))
    cur = [s for s in shown if abs(s[2] - 7.6) < 0.05 or abs(s[2] - 7.7) < 0.05 or abs(s[2] - 7.65) < 0.05]
    assert cur, shown
    assert {s[2] for s in cur} == {7.6}, shown                                      # every sheet: 7.6 (2025); 2024 is 6.9
    assert all(s[3] in ("0.0", "0.0%") for s in cur), cur                           # one display precision for percentages


def test_a_tiny_change_is_not_called_a_deterioration():
    near = [dict(INVEST[0], current_assets=500, current_liabilities=400, cash=298), dict(INVEST[1], current_assets=505, current_liabilities=400, cash=300)]     # ratio 1.25 vs 1.2625, cash -0.7 %
    rels = crossvar.relationships(near)
    assert "No material short-term deterioration" in rel(rels, "short_term_vs_long_term_investment")["statement"]
    assert "not treated as a deterioration" in rel(rels, "liquidity_vs_capex")["statement"]
    assert rel(rels, "liquidity_vs_capex")["assessment"] == "ok"
