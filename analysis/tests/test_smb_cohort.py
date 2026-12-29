"""Cohort retention helpers (global_markets.smb.cohort). Every expected value is a hand calculation on the raw counts."""
from global_markets.smb import cohort as co

FJORD = [{"cohort": "2026-01", "period_offset": 0, "active_users": 100}, {"cohort": "2026-01", "period_offset": 1, "active_users": 62},
         {"cohort": "2026-01", "period_offset": 2, "active_users": 48}, {"cohort": "2026-02", "period_offset": 0, "active_users": 90},
         {"cohort": "2026-02", "period_offset": 1, "active_users": 58}]


def near(a, b, tol=1e-3):
    assert a is not None and abs(a - b) <= tol, (a, b)


def test_fjordbakeri_retention_eligibility_and_averages():
    a = co.analyse(FJORD)
    jan, feb = a["cohorts"]
    assert (jan["size"], feb["size"]) == (100, 90)
    near(jan["retentionPct"][1], 62.0), near(jan["retentionPct"][2], 48.0)
    near(feb["retentionPct"][1], 58 / 90 * 100)                                      # 64.444...
    p1, p2 = a["periods"]
    assert p1["eligibleCohorts"] == 2 and p2["eligibleCohorts"] == 1 and p2["cohorts"] == ["2026-01"]      # Feb has no period-2 observation: not eligible, not zero
    near(p1["unweightedAvgPct"], (62 + 58 / 90 * 100) / 2)                           # 63.222
    near(p1["weightedAvgPct"], (62 + 58) / (100 + 90) * 100)                         # 63.158
    near(p2["unweightedAvgPct"], 48.0), near(p2["weightedAvgPct"], 48.0)
    assert feb["lastOffset"] == 1 and feb["missingOffsets"] == []


def test_pp_and_relative_changes_between_cohorts_and_periods():
    a = co.analyse(FJORD)
    cc = a["cohortChanges"][0]
    assert cc["sizeChange"] == -10 and abs(cc["sizeRelPct"] - (-10.0)) < 1e-9
    o = cc["byOffset"][0]
    assert o["offset"] == 1
    near(o["pp"], 58 / 90 * 100 - 62.0)                                              # +2.444 pp
    near(o["relPct"], (58 / 90 * 100 - 62.0) / 62.0 * 100)                           # +3.94 % relative
    assert round(o["pp"], 1) == 2.4 and round(o["relPct"], 1) == 3.9
    assert cc["notComparable"] == [2]                                                 # period 2 exists for one cohort only
    pc = a["periodChanges"][0]                                                        # like for like: only the cohort observed in both periods
    assert pc["cohorts"] == ["2026-01"] and pc["eligibleCohorts"] == 1
    near(pc["unweighted"]["pp"], 48 - 62), near(pc["unweighted"]["relPct"], (48 - 62) / 62 * 100)       # -14 pp, -22.58 %


def test_churn_per_step_and_cumulative():
    jan = co.analyse(FJORD)["cohorts"][0]
    near(jan["stepChurnPct"][1], 38.0)                                               # 38 of 100 left in period 1
    near(jan["stepChurnPct"][2], (62 - 48) / 62 * 100)                               # 22.58 % of those active at period 1
    near(jan["cumulativeChurnPct"][2], 52.0)
    assert jan["small"] is False and abs(jan["onePersonPp"] - 1.0) < 1e-9
    t = co.analyse(FJORD)["churnTrends"][0]
    assert t["cohort"] == "2026-01" and t["direction"] == "down" and abs(t["firstToLastPp"] - ((62 - 48) / 62 * 100 - 38)) < 1e-3


def test_missing_period_is_not_zero_and_weighted_differs_from_unweighted():
    rows = [{"cohort": "a", "period_offset": 0, "active_users": 50}, {"cohort": "a", "period_offset": 1, "active_users": 40},
            {"cohort": "b", "period_offset": 0, "active_users": 150}, {"cohort": "b", "period_offset": 1, "active_users": 60}, {"cohort": "b", "period_offset": 3, "active_users": 30},
            {"cohort": "c", "period_offset": 0, "active_users": 10}]
    a = co.analyse(rows)
    c = {x["cohort"]: x for x in a["cohorts"]}
    assert c["b"]["missingOffsets"] == [2] and 2 not in c["b"]["retentionPct"]
    p = {x["offset"]: x for x in a["periods"]}
    assert p[1]["eligibleCohorts"] == 2 and p[2]["eligibleCohorts"] == 0 and p[2]["unweightedAvgPct"] is None and p[3]["cohorts"] == ["b"]      # c has no later observation: not in any average
    near(p[1]["unweightedAvgPct"], (80 + 40) / 2)                                    # 60.0
    near(p[1]["weightedAvgPct"], (40 + 60) / (50 + 150) * 100)                       # 50.0
    assert c["c"]["small"] is True and abs(c["c"]["onePersonPp"] - 10.0) < 1e-9
    assert c["b"]["stepChurnPct"].get(3) is None                                      # no period-2 count, so no step churn for 2 -> 3 (not computed from zero)


def test_cohort_without_size_is_skipped_and_trends_need_three_cohorts_for_consecutive_decline():
    rows = [{"cohort": "x", "period_offset": 1, "active_users": 5}]
    a = co.analyse(rows)
    assert a["cohorts"] == [] and a["skipped"][0]["cohort"] == "x"
    rows = []
    for n, (s, r1) in zip("abc", ((100, 70), (100, 65), (100, 60))):
        rows += [{"cohort": n, "period_offset": 0, "active_users": s}, {"cohort": n, "period_offset": 1, "active_users": r1}]
    t = co.analyse(rows)["retentionTrends"][0]
    assert t["values"] == [70.0, 65.0, 60.0] and t["consecutiveDecline"] is True and t["direction"] == "down" and abs(t["firstToLastPp"] + 10) < 1e-9
    two = co.analyse(rows[:4])["retentionTrends"][0]
    assert two["consecutiveDecline"] is False                                         # two cohorts are not a run of three
