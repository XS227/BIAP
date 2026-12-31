"""Independent reference validation of the SMB calculation engine (final QA, 31 Dec 2026).

The EXPECTED values below are NOT produced by the engine. Each one is either a hand-calculated constant (the arithmetic is written next to it) or comes from a
tiny reference function in this file that uses ``decimal.Decimal`` and does not import the engine. The ACTUAL values come from the engine's public entry
points (``modules.compute`` and ``financial_intel.compute``). Cases cover positive, negative, zero, missing and extreme inputs.

Set QA_TABLE_OUT=<path.md> to also write an "expected versus actual" table.
"""
import json
import math
import os
from decimal import Decimal as D, ROUND_HALF_UP, getcontext

import pytest

from global_markets.smb import financial_intel, modules

getcontext().prec = 50
ROWS = []          # (module, case, metric, expected, actual, ok)


def _record(module, case, metric, expected, actual, ok):
    ROWS.append((module, case, metric, expected, actual, ok))


def check(module, case, metric, expected, actual, tol=1e-9):
    """Compare and record. expected None means 'must be not available' (never zero)."""
    if expected is None:
        ok = actual is None
    elif actual is None:
        ok = False
    else:
        ok = math.isclose(float(actual), float(expected), rel_tol=1e-9, abs_tol=tol)
    _record(module, case, metric, expected, actual, ok)
    assert ok, f"{module}/{case}/{metric}: expected {expected!r}, engine gave {actual!r}"


@pytest.fixture(scope="module", autouse=True)
def _write_table():
    yield
    out = os.environ.get("QA_TABLE_OUT")
    if not out:
        return
    lines = ["| Module | Case | Metric | Expected (reference) | Actual (engine) | Result |", "|---|---|---|---|---|---|"]
    for m, c, k, e, a, ok in ROWS:
        f = lambda v: "not available" if v is None else (f"{v:.6g}" if isinstance(v, (int, float)) else str(v))   # noqa: E731
        lines.append(f"| {m} | {c} | {k} | {f(e)} | {f(a)} | {'PASS' if ok else 'FAIL'} |")
    open(out, "w").write("\n".join(lines) + "\n")


def q(x):
    return D(str(x))


# ---------------------------------------------------------------------------------------------------------------- reference formulas (no engine import)
def ref_altman_z2(ca, cl, re_, ebit, ta, tl, eq):
    ca, cl, re_, ebit, ta, tl, eq = map(q, (ca, cl, re_, ebit, ta, tl, eq))
    return D("6.56") * (ca - cl) / ta + D("3.26") * re_ / ta + D("6.72") * ebit / ta + D("1.05") * eq / tl


def ref_zmijewski_index(ni, ta, tl, ca, cl):
    ni, ta, tl, ca, cl = map(q, (ni, ta, tl, ca, cl))
    return D("-4.3") - D("4.5") * ni / ta + D("5.7") * tl / ta - D("0.004") * ca / cl


def ref_phi(x):
    return 0.5 * (1.0 + math.erf(float(x) / math.sqrt(2.0)))


RISK = {"period": "2025", "currency": "NOK", "current_assets": 500, "current_liabilities": 250, "retained_earnings": 300, "operating_income": 120,
        "total_assets": 1000, "total_liabilities": 400, "total_equity": 600, "revenue": 1200, "gross_profit": 600, "net_income": 90, "interest_expense": 10,
        "cash": 100, "inventory": 50, "debt_service": 60}


def ratios_of(row):
    return {m["id"]: m for m in modules.compute("risk", [row])["years"][0]["ratios"]}


# ---------------------------------------------------------------------------------------------------------------- risk: ratios, Altman Z'', Zmijewski
def test_risk_positive_case_matches_hand_calculation():
    r = ratios_of(RISK)
    hand = {"current_ratio": 500 / 250, "quick_ratio": (500 - 50) / 250, "cash_ratio": 100 / 250, "gross_margin": 600 / 1200, "operating_margin": 120 / 1200,
            "net_margin": 90 / 1200, "equity_ratio": 600 / 1000, "liabilities_to_assets": 400 / 1000, "debt_to_equity": 400 / 600, "interest_coverage": 120 / 10,
            "ebit_to_debt_service": 120 / 60}
    for k, v in hand.items():
        check("risk", "positive", k, v, r[k]["value"], tol=1e-5)
    z = modules.compute("risk", [RISK])["years"][0]["altman"]
    check("risk", "positive", "Altman Z''", float(ref_altman_z2(500, 250, 300, 120, 1000, 400, 600)), z["value"], tol=1e-4)
    assert z["zone"] == "safe"            # 4.9994 > 2.6


@pytest.mark.parametrize("name,row,zone", [
    ("grey", {**RISK, "current_assets": 450, "retained_earnings": 100, "operating_income": 50, "total_equity": 300, "total_liabilities": 700}, "grey"),
    ("distress", {**RISK, "current_assets": 100, "current_liabilities": 400, "retained_earnings": -300, "operating_income": -80, "total_equity": -300, "total_liabilities": 1300}, "distress"),
])
def test_altman_zones_and_negative_values(name, row, zone):
    z = modules.compute("risk", [row])["years"][0]["altman"]
    exp = float(ref_altman_z2(row["current_assets"], row["current_liabilities"], row["retained_earnings"], row["operating_income"], row["total_assets"], row["total_liabilities"], row["total_equity"]))
    check("risk", name, "Altman Z''", exp, z["value"], tol=1e-4)
    assert z["zone"] == zone


def test_altman_zone_boundaries_are_strict_as_documented():
    # documented: above 2.6 safe, 1.1 to 2.6 grey, below 1.1 distress
    from global_markets.smb import ratios
    assert ratios.SAFE_ABOVE == 2.6 and ratios.DISTRESS_BELOW == 1.1


def test_negative_equity_blocks_debt_to_equity_but_keeps_other_ratios():
    r = ratios_of({**RISK, "total_equity": -100})
    check("risk", "negative equity", "debt_to_equity", None, r["debt_to_equity"]["value"])
    assert r["debt_to_equity"]["available"] is False
    check("risk", "negative equity", "equity_ratio", -0.1, r["equity_ratio"]["value"], tol=1e-5)


def test_zero_denominators_are_not_available_and_never_zero():
    r = ratios_of({**RISK, "revenue": 0, "current_liabilities": 0, "interest_expense": 0, "total_assets": 0})
    for k in ("gross_margin", "operating_margin", "net_margin", "current_ratio", "cash_ratio", "interest_coverage", "equity_ratio", "liabilities_to_assets"):
        check("risk", "zero denominator", k, None, r[k]["value"])
    z = modules.compute("risk", [{**RISK, "total_assets": 0}])["years"][0]["altman"]
    assert z["available"] is False and z["value"] is None


def test_missing_optional_input_switches_off_only_what_needs_it():
    row = {k: v for k, v in RISK.items() if k not in ("inventory", "interest_expense")}
    r = ratios_of(row)
    check("risk", "missing inventory", "quick_ratio", None, r["quick_ratio"]["value"])
    check("risk", "missing interest", "interest_coverage", None, r["interest_coverage"]["value"])
    assert "inventory" in r["quick_ratio"]["missing"]
    check("risk", "missing inventory", "current_ratio", 2.0, r["current_ratio"]["value"])        # unaffected


def test_missing_required_altman_input_gives_unavailable_never_a_score():
    row = {k: v for k, v in RISK.items() if k != "retained_earnings"}
    z = modules.compute("risk", [row])["years"][0]["altman"]
    assert z["available"] is False and z["value"] is None and "retained_earnings" in z["missing"]


def test_extreme_values_keep_exact_ratios():
    big = {**RISK, **{k: v * 10**12 for k, v in RISK.items() if isinstance(v, (int, float))}}
    r = ratios_of(big)
    check("risk", "x1e12 scale", "current_ratio", 2.0, r["current_ratio"]["value"])
    check("risk", "x1e12 scale", "operating_margin", 0.1, r["operating_margin"]["value"])
    z = modules.compute("risk", [big])["years"][0]["altman"]
    check("risk", "x1e12 scale", "Altman Z'' (scale free)", float(ref_altman_z2(500, 250, 300, 120, 1000, 400, 600)), z["value"], tol=1e-4)
    tiny = ratios_of({**RISK, "revenue": 1e-9, "operating_income": 1e-10})
    check("risk", "tiny revenue", "operating_margin", 0.1, tiny["operating_margin"]["value"], tol=1e-5)


def fi_models(row, ctype="smb"):
    ds = {"risk": {"rows": [row], "source": "manual", "confirmed": True, "savedAt": "t"}}
    return financial_intel.compute(ds, {"companyType": ctype, "currency": "NOK"}, None)["models"]


def test_zmijewski_matches_reference_index_and_probability():
    idx = float(ref_zmijewski_index(90, 1000, 400, 500, 250))
    m = fi_models(RISK)["zmijewski"]
    check("risk", "positive", "Zmijewski index", idx, m["index"], tol=1e-4)
    # the engine uses the model's own link (probit in v2, logistic in frozen v1); the probability must be one of the two, never something else
    from global_markets import decision_logic
    exp_p = ref_phi(idx) if decision_logic.is_v2() else 1 / (1 + math.exp(-idx))
    check("risk", "positive", "Zmijewski P(distress)", exp_p, m["probability"], tol=1e-4)


def test_zmijewski_negative_income_and_missing_input():
    row = {**RISK, "net_income": -200}
    idx = float(ref_zmijewski_index(-200, 1000, 400, 500, 250))
    check("risk", "net loss", "Zmijewski index", idx, fi_models(row)["zmijewski"]["index"], tol=1e-4)
    miss = fi_models({k: v for k, v in RISK.items() if k != "net_income"})["zmijewski"]
    assert miss["available"] is False and miss["value"] is None


# ---------------------------------------------------------------------------------------------------------------- KPI
KPI = [{"period": "2025-01", "revenue": 200000, "costs": 150000, "customers": 400, "target_revenue": 210000},
       {"period": "2025-02", "revenue": 230000, "costs": 160000, "customers": 440, "target_revenue": 220000}]


def test_kpi_growth_margin_per_customer_target():
    p = modules.compute("kpi", KPI)["periods"]
    check("kpi", "positive", "growth %", (230000 / 200000 - 1) * 100, p[1]["growthPct"], tol=0.005)               # 15
    check("kpi", "positive", "margin % Jan", (200000 - 150000) / 200000 * 100, p[0]["marginPct"], tol=0.005)        # 25
    check("kpi", "positive", "margin % Feb", (230000 - 160000) / 230000 * 100, p[1]["marginPct"], tol=0.005)       # 30.4348
    check("kpi", "positive", "revenue per customer Feb", 230000 / 440, p[1]["revenuePerCustomer"], tol=1e-3)
    check("kpi", "positive", "target attainment % Feb", 230000 / 220000 * 100, p[1]["targetAttainmentPct"], tol=0.005)


def test_kpi_zero_negative_missing_extreme():
    z = modules.compute("kpi", [{"period": "2025-01", "revenue": 0, "costs": 10}, {"period": "2025-02", "revenue": 100, "costs": 50}])["periods"]
    check("kpi", "zero revenue prior", "growth %", None, z[1]["growthPct"])
    check("kpi", "zero revenue", "margin %", None, z[0]["marginPct"])
    n = modules.compute("kpi", [{"period": "2025-01", "revenue": 100, "costs": 150}, {"period": "2025-02", "revenue": 50, "costs": 20}])["periods"]
    check("kpi", "loss", "margin %", -50.0, n[0]["marginPct"], tol=0.005)
    check("kpi", "decline", "growth %", -50.0, n[1]["growthPct"], tol=0.005)
    m = modules.compute("kpi", [{"period": "2025-01", "revenue": 100}, {"period": "2025-02", "revenue": 120}])["periods"]
    check("kpi", "missing costs", "margin %", None, m[1]["marginPct"])
    check("kpi", "missing customers", "revenue per customer", None, m[1]["revenuePerCustomer"])
    e = modules.compute("kpi", [{"period": "a", "revenue": 1e12, "costs": 9e11}, {"period": "b", "revenue": 2e12, "costs": 1e12}])["periods"]
    check("kpi", "extreme", "growth %", 100.0, e[1]["growthPct"], tol=0.005)


# ---------------------------------------------------------------------------------------------------------------- unit economics
UE = [{"period": "2025-01", "marketing_spend": 1000, "new_customers": 10, "revenue": 50000, "active_customers": 100, "churned_customers": 5, "variable_cost": 20000},
      {"period": "2025-02", "marketing_spend": 1500, "new_customers": 20, "revenue": 60000, "active_customers": 120, "churned_customers": 6, "variable_cost": 30000}]


def test_unit_economics_reference():
    m = {x["id"]: x["value"] for x in modules.compute("unit_economics", UE)["metrics"]}
    cac = (1000 + 1500) / (10 + 20)                                   # 83.3333
    arpu = (50000 + 60000) / (100 + 120)                              # 500
    churn = (5 + 6) / (100 + 120)                                     # 0.05
    margin = ((50000 - 20000) + (60000 - 30000)) / (50000 + 60000)    # 60000/110000 = 0.545454
    ltv = arpu * margin / churn                                       # 5454.5454
    for k, v, t in (("cac", cac, 1e-3), ("arpu", arpu, 1e-3), ("churn_rate", churn, 1e-4), ("contribution_margin", margin, 1e-4), ("ltv", ltv, 1e-2),
                    ("ltv_to_cac", ltv / cac, 1e-2), ("payback_periods", cac / (arpu * margin), 1e-3)):
        check("unit_economics", "positive", k, v, m[k], tol=t)


def test_unit_economics_missing_and_zero_cases():
    nochurn = {x["id"]: x["value"] for x in modules.compute("unit_economics", [{k: v for k, v in r.items() if k != "churned_customers"} for r in UE])["metrics"]}
    for k in ("churn_rate", "ltv", "ltv_to_cac"):
        check("unit_economics", "missing churn", k, None, nochurn[k])
    check("unit_economics", "missing churn", "cac (unaffected)", 2500 / 30, nochurn["cac"], tol=1e-3)
    nospend = {x["id"]: x["value"] for x in modules.compute("unit_economics", [{k: v for k, v in r.items() if k not in ("marketing_spend",)} for r in UE])["metrics"]}
    check("unit_economics", "missing spend", "cac", None, nospend["cac"])
    zero = {x["id"]: x["value"] for x in modules.compute("unit_economics", [{**r, "churned_customers": 0} for r in UE])["metrics"]}
    check("unit_economics", "zero churn", "ltv", None, zero["ltv"])
    nonew = {x["id"]: x["value"] for x in modules.compute("unit_economics", [{**r, "new_customers": 0} for r in UE])["metrics"]}
    check("unit_economics", "zero new customers", "cac", None, nonew["cac"])
    # a month with spend but new_customers missing must not be paired with another month's customers
    half = [UE[0], {k: v for k, v in UE[1].items() if k != "new_customers"}]
    check("unit_economics", "partial rows", "cac uses only complete rows", 1000 / 10, {x["id"]: x["value"] for x in modules.compute("unit_economics", half)["metrics"]}["cac"], tol=1e-3)


# ---------------------------------------------------------------------------------------------------------------- pricing
def test_pricing_weighted_averages_and_elasticity_recovered():
    rows = [{"product": "A", "price": 10, "quantity": 100, "unit_cost": 6, "competitor_price": 11}, {"product": "A", "price": 12, "quantity": 300, "unit_cost": 7, "competitor_price": 11}]
    p = modules.compute("pricing", rows)["products"][0]
    avg_price = (10 * 100 + 12 * 300) / 400                                   # 11.5
    avg_cost = (6 * 100 + 7 * 300) / 400                                      # 6.75
    check("pricing", "quantity weighted", "average price", avg_price, p["averagePrice"], tol=1e-4)
    check("pricing", "quantity weighted", "unit cost", avg_cost, p["averageUnitCost"], tol=1e-4)
    check("pricing", "quantity weighted", "margin %", (avg_price - avg_cost) / avg_price * 100, p["marginPct"], tol=0.005)
    check("pricing", "quantity weighted", "contribution", (avg_price - avg_cost) * 400, p["contribution"], tol=0.01)
    check("pricing", "quantity weighted", "price vs competitor %", (avg_price / 11 - 1) * 100, p["priceVsCompetitorPct"], tol=0.005)
    syn = [{"product": "B", "price": pr, "quantity": 100000 * pr ** -2} for pr in (5, 6, 7, 8, 9, 10)]       # exact constant elasticity -2
    check("pricing", "exact power law", "elasticity", -2.0, modules.compute("pricing", syn)["products"][0]["elasticity"], tol=1e-3)


def test_pricing_without_quantity_never_invents_units():
    p = modules.compute("pricing", [{"product": "C", "price": 10, "unit_cost": 4}, {"product": "C", "price": 14, "unit_cost": 6}])["products"][0]
    check("pricing", "no quantity", "simple average price", 12.0, p["averagePrice"])
    check("pricing", "no quantity", "revenue", None, p["revenue"])
    check("pricing", "no quantity", "contribution", None, p["contribution"])
    check("pricing", "no quantity", "elasticity", None, p["elasticity"])


# ---------------------------------------------------------------------------------------------------------------- campaign, journey, voc, governance, behaviour
def test_campaign_rates():
    ch = modules.compute("campaign", [{"channel": "S", "spend": 1000, "impressions": 100000, "clicks": 2000, "conversions": 100, "revenue": 5000},
                                      {"channel": "S", "spend": 500, "impressions": 50000, "clicks": 1000, "conversions": 40, "revenue": 3000}])["channels"][0]
    check("campaign", "sum then divide", "CTR %", 3000 / 150000 * 100, ch["ctrPct"], tol=0.005)
    check("campaign", "sum then divide", "CPC", 1500 / 3000, ch["cpc"], tol=1e-4)
    check("campaign", "sum then divide", "CPM", 1500 / 150000 * 1000, ch["cpm"], tol=1e-4)
    check("campaign", "sum then divide", "conversion rate %", 140 / 3000 * 100, ch["conversionRatePct"], tol=0.005)
    check("campaign", "sum then divide", "CPA", 1500 / 140, ch["cpa"], tol=1e-3)
    check("campaign", "sum then divide", "ROAS", 8000 / 1500, ch["roas"], tol=1e-3)
    miss = modules.compute("campaign", [{"channel": "M", "spend": 100}])["channels"][0]
    for k in ("ctrPct", "cpc", "cpm", "conversionRatePct", "cpa", "roas"):
        check("campaign", "spend only", k, None, miss[k])
    zero_clicks = modules.compute("campaign", [{"channel": "Z", "spend": 100, "clicks": 0, "impressions": 1000}])["channels"][0]
    check("campaign", "zero clicks", "cpc", None, zero_clicks["cpc"])


def test_journey_voc_governance():
    j = modules.compute("journey", [{"stage": "visit", "users": 1000, "stage_order": 1}, {"stage": "cart", "users": 200, "stage_order": 2}, {"stage": "buy", "users": 50, "stage_order": 3}])
    check("journey", "funnel", "visit->cart %", 20.0, j["stages"][1]["stepConversionPct"], tol=0.005)
    check("journey", "funnel", "cart->buy drop-off %", 75.0, j["stages"][2]["dropOffPct"], tol=0.005)
    check("journey", "funnel", "buy from first %", 5.0, j["stages"][2]["fromFirstPct"], tol=0.005)
    assert j["largestDropOff"] == "cart"                                  # visit->cart loses 80 %, cart->buy loses 75 %
    v = modules.compute("voc", [{"theme": "price", "score": 3, "responses": 10, "scale_max": 5}, {"theme": "price", "score": 4, "responses": 30, "scale_max": 5}])["themes"][0]
    check("voc", "weighted by responses", "average score", (3 * 10 + 4 * 30) / 40, v["averageScore"], tol=1e-3)
    check("voc", "weighted by responses", "score %", 3.75 / 5 * 100, v["scorePct"], tol=0.005)
    g = modules.compute("governance", [{"kpi_name": "a", "target": 100, "current_value": 95, "direction": "higher_better"},
                                       {"kpi_name": "b", "target": 100, "current_value": 80, "direction": "higher_better"},
                                       {"kpi_name": "c", "target": 5, "current_value": 4, "direction": "lower_better"},
                                       {"kpi_name": "d", "target": 5}])
    assert [i["status"] for i in g["items"]] == ["at_risk", "off_track", "on_track", "no_value"]       # 5% short, 20% short, below a ceiling, no value


def test_behaviour_retention_weighted_and_unweighted_are_both_reported_and_correct():
    rows = []
    for c, size, ret in (("A", 100, 80), ("B", 10, 2)):                 # a big healthy cohort and a tiny poor one
        rows += [{"cohort": c, "period_offset": 0, "active_users": size}, {"cohort": c, "period_offset": 1, "active_users": ret}]
    res = modules.compute("behavior", rows)
    assert "analysis" in res, "retention averages (weighted and unweighted) must come from the shared engine, not be re-derived by the app"
    p1 = res["analysis"]["periods"][0]
    check("behavior", "two cohorts", "unweighted avg % (mean of 80 and 20)", 50.0, p1["unweightedAvgPct"], tol=1e-6)
    check("behavior", "two cohorts", "weighted avg % (82/110)", 82 / 110 * 100, p1["weightedAvgPct"], tol=1e-6)
    assert p1["eligibleCohorts"] == 2


def test_behaviour_missing_period_is_not_zero():
    rows = [{"cohort": "A", "period_offset": 0, "active_users": 100}, {"cohort": "A", "period_offset": 2, "active_users": 70},
            {"cohort": "B", "period_offset": 0, "active_users": 50}, {"cohort": "B", "period_offset": 1, "active_users": 40}]
    res = modules.compute("behavior", rows)["analysis"]
    p1 = next(p for p in res["periods"] if p["offset"] == 1)
    assert p1["eligibleCohorts"] == 1 and p1["cohorts"] == ["B"]        # A has no offset-1 observation: not zero, not eligible
    check("behavior", "gap", "offset-1 weighted % (only B)", 80.0, p1["weightedAvgPct"], tol=1e-6)


# ---------------------------------------------------------------------------------------------------------------- cash flow
def test_cashflow_identity_and_reconciliation():
    r = modules.compute("cashflow", [{"period": "2025-01", "opening_cash": 100, "operating_cf": 50, "investing_cf": -30, "financing_cf": 10, "closing_cash": 130},
                                     {"period": "2025-02", "opening_cash": 130, "operating_cf": -20, "investing_cf": -10, "financing_cf": 0, "closing_cash": 100}])
    p = r["periods"]
    check("cashflow", "identity", "net change Jan (50-30+10)", 30.0, p[0]["netChange"])
    check("cashflow", "identity", "net change Feb (-20-10+0)", -30.0, p[1]["netChange"])
    assert p[0]["reconciliation"]["status"] == "ok" and p[1]["reconciliation"]["status"] == "ok"
    bad = modules.compute("cashflow", [{"period": "2025-01", "opening_cash": 100, "operating_cf": 50, "investing_cf": -30, "financing_cf": 10, "closing_cash": 200}])["periods"][0]
    assert bad["reconciliation"]["status"] == "mismatch"                 # reported, entered figures are not changed
    check("cashflow", "mismatch", "closing cash stays as entered", 200.0, bad["closing_cash"])


def test_cashflow_missing_flows_are_not_zero():
    r = modules.compute("cashflow", [{"period": "2025-01", "closing_cash": 500}])["periods"][0]
    check("cashflow", "closing only", "net change", None, r["netChange"])
    check("cashflow", "closing only", "operating cf", None, r["operating_cf"])


def test_module_compute_never_raises_for_any_module_with_too_few_rows():
    from global_markets.smb.fields import MODULES
    for mod in MODULES:
        res = modules.compute(mod, [])
        assert res["available"] is False
        json.dumps(res)
