"""Issue #187 (P2): the owner's screenshot values, recomputed independently, and 'no risk found' vs 'not enough data'."""
import pytest

from global_markets.smb import insights, modules

TWO = [{"period": "2026-10", "currency": "NOK", "revenue": 186500, "costs": 136000, "customers": 431},
       {"period": "2026-11", "currency": "NOK", "revenue": 197200, "costs": 140500, "customers": 455}]


def _ins(rows):
    return insights.insight("kpi", {"rows": rows, "source": "manual", "confirmed": True}, {"currency": "NOK"})


def test_screenshot_values_are_reproduced_by_hand_calculation():
    per = modules.compute("kpi", TWO)["periods"]
    assert per[1]["growthPct"] == pytest.approx((197200 / 186500 - 1) * 100, abs=0.01)                  # +5.74 %
    assert per[0]["marginPct"] == pytest.approx((186500 - 136000) / 186500 * 100, abs=0.01)             # 27.08 -> shown 27.1
    assert per[1]["marginPct"] == pytest.approx((197200 - 140500) / 197200 * 100, abs=0.01)             # 28.75 -> shown 28.8
    assert per[1]["revenuePerCustomer"] == pytest.approx(197200 / 455, abs=1e-6)                        # not rounded away
    cmp_ = {r["label"]: r for r in _ins(TWO)["periodComparison"]["rows"]}
    assert cmp_["Revenue"]["previous"] == 186500 and cmp_["Revenue"]["current"] == 197200
    assert cmp_["Costs"]["previous"] == 136000 and cmp_["Costs"]["current"] == 140500
    margin = cmp_["Profit margin"]
    assert round(margin["current"] - margin["previous"], 1) == 1.7                                      # percentage points, not percent
    assert "Revenue minus entered costs" in cmp_                                                         # labelled as entered costs, not accounting profit


def test_the_margin_text_names_entered_costs_not_accounting_profit():
    txt = " ".join(i["text"] for i in _ins(TWO)["keyFindings"])
    assert "costs you entered" in txt and "not an accounting profit" in txt


def test_cost_growth_below_revenue_growth_is_not_a_risk():
    i = _ins(TWO)
    assert i["riskIndicators"] == [] and any("operating efficiency" in p["text"] for p in i["positiveIndicators"])


def test_single_period_says_not_enough_data_never_no_risk_found():
    i = _ins(TWO[1:])
    st = i["sectionStatus"]
    assert st["riskIndicators"] == "not_enough_data" and st["positiveIndicators"] == "not_enough_data" and st["earlyWarnings"] == "not_enough_data"
    assert st["periodComparison"] == "not_enough_data"
    assert any("single" in l.lower() or "1 period" in l or "period(s)" in l for l in i["limitations"])


def test_enough_history_can_say_none_found():
    rows = [{"period": f"2026-{m:02d}", "currency": "NOK", "revenue": 100000 + m * 1000, "costs": 70000 + m * 500, "customers": 400 + m} for m in range(1, 9)]
    st = _ins(rows)["sectionStatus"]
    assert st["riskIndicators"] == "none_found"
