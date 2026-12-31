"""QA round 1 (#187): "no risk found" must mean the rules ran; two periods cannot run the trend rules, so that is insufficient data."""
from global_markets.smb import insights as I


def kpi(rows):
    return I.insight("kpi", {"confirmed": True, "source": "csv", "rows": rows}, {"currency": "NOK"})


def row(i, rev, cost, cust=None):
    r = {"period": f"2026-{i:02d}", "revenue": rev, "costs": cost}
    if cust is not None:
        r["customers"] = cust
    return r


def test_two_periods_do_not_claim_a_clean_risk_result():
    i = kpi([row(1, 186500, 136000, 431), row(2, 197200, 140500, 455)])
    assert i["sectionStatus"]["riskIndicators"] == "not_enough_data"
    assert i["ruleCoverage"]["checked"] == 0 and i["ruleCoverage"]["rules"] >= 1
    assert i["riskIndicators"] == []


def test_screenshot_values_margin_in_percentage_points_and_per_customer_precision():
    i = kpi([row(1, 186500, 136000, 431), row(2, 197200, 140500, 455)])
    rows = {r["label"]: r for r in i["periodComparison"]["rows"]}
    m = rows["Profit margin"]
    from global_markets.smb.rounding import half_up
    assert (half_up(m["previous"], 2), half_up(m["current"], 2), m["changeUnit"]) == (27.08, 28.75, "pp") and abs(m["change"] - 1.67) < 0.01       # stored at full precision, rounded once for display
    pc = rows["Revenue per customer"]
    assert round(pc["previous"], 2) == 432.71 and round(pc["current"], 2) == 433.41      # two decimals survive, not 433 -> 433
    assert rows["Customers"]["previous"] == 431 and rows["Customers"]["current"] == 455
    assert rows["Costs"]["previous"] == 136000 and rows["Costs"]["current"] == 140500


def test_margin_is_labelled_as_result_on_entered_costs_not_accounting_profit():
    i = kpi([row(1, 186500, 136000), row(2, 197200, 140500)])
    text = " ".join(x["text"] for x in i["keyFindings"])
    assert "not an accounting profit" in text


def test_a_long_series_where_rules_ran_and_nothing_triggered_is_none_found():
    rows = [row(m, round(100000 * 1.03 ** m), round(70000 * 1.02 ** m)) for m in range(1, 13)]      # steady growth, costs slower than revenue
    i = kpi(rows)
    assert i["ruleCoverage"]["checked"] >= 1
    assert i["riskIndicators"] == [] and i["sectionStatus"]["riskIndicators"] == "none_found"


def test_single_period_names_what_is_missing():
    i = kpi([row(1, 186500, 136000, 431)])
    assert i["sectionStatus"]["periodComparison"] == "not_enough_data"
    assert any("second period" in m["field"] for m in i["missingInformation"])
