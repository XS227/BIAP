"""Forecast V2: independent hand calculations, backtest behaviour on series with known answers, withholding rules, break-even, sensitivity, scoped routes."""
import copy
import glob
import hashlib
import math
import os

from global_markets.smb import forecast as fc, scenario as scn
from test_smb_e2e_fixtures import A, B, C, client, near  # noqa: F401


def months(n, start=(2024, 1)):
    y, m = start
    out = []
    for _ in range(n):
        out.append(f"{y}-{m:02d}")
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def kpi_ds(rev, costs=None, customers=None, start=(2024, 1)):
    rows = []
    for i, p in enumerate(months(len(rev), start)):
        r = {"period": p, "revenue": rev[i]}
        if costs is not None:
            r["costs"] = costs[i]
        if customers is not None:
            r["customers"] = customers[i]
        rows.append(r)
    return {"kpi": {"confirmed": True, "rows": rows, "source": "manual"}}


def S(ds, h=12, **kw):
    return fc.forecast(ds, {"currency": "NOK"}, h, **kw)["series"]


# ---------------------------------------------------------------- formulas by hand
def test_linear_fit_matches_hand_calculation():
    ys = [10, 12, 11, 14, 15, 17, 16, 19]
    n = len(ys)
    sx, sy = sum(range(n)), sum(ys)                                            # 28, 114
    sxy, sxx = sum(i * y for i, y in enumerate(ys)), sum(i * i for i in range(n))
    slope = (n * sxy - sx * sy) / (n * sxx - sx ** 2)
    icpt = (sy - slope * sx) / n
    got = fc.predict("linear", ys, 3)
    for h in (1, 2, 3):
        near(got[h - 1], icpt + slope * (n - 1 + h), 1e-9)
    near(slope, 17 / 14, 1e-9)                                                 # hand: Sxy=450, Sxx=140 -> (8*450-28*114)/(8*140-28^2) = 408/336


def test_naive_and_damped_by_hand():
    assert fc.predict("naive", [5, 6, 9], 2) == [9, 9]
    # damped: lvl0=10, trend0=2; y=14: lvl=.5*14+.5*(10+.9*2)=12.9, trend=.3*(2.9)+.7*.9*2=2.13 ; h1=12.9+.9*2.13, h2=12.9+(.9+.81)*2.13
    got = fc.predict("damped", [10, 12, 14], 2)
    lvl1, tr1 = .5 * 12 + .5 * (10 + .9 * 2), .3 * (.5 * 12 + .5 * (10 + .9 * 2) - 10) + .7 * .9 * 2
    lvl2, tr2 = .5 * 14 + .5 * (lvl1 + .9 * tr1), .3 * (.5 * 14 + .5 * (lvl1 + .9 * tr1) - lvl1) + .7 * .9 * tr1
    near(got[0], lvl2 + .9 * tr2, 1e-9)
    near(got[1], lvl2 + 1.71 * tr2, 1e-9)


def test_perfect_linear_series_has_tiny_error_and_zero_width_interval():
    ds = kpi_ds([1000 + 50 * i for i in range(12)])
    r = S(ds, 6)["revenue"]
    assert r["status"] == "available" and r["method"] == "linear"
    assert r["backtest"]["wape"] < 1e-6 and r["backtest"]["naiveWape"] > 1
    for k, p in enumerate(r["points"], 1):
        near(p["base"], 1000 + 50 * (11 + k), 1e-6)
        assert p["low"] == p["base"] == p["high"]
    assert r["reliability"] == "moderate" and len(r["points"]) == 6                 # 12 months: moderate at best, 6 months ahead


def test_noisy_series_gets_wider_intervals_than_clean_series():
    clean = S(kpi_ds([1000 + 50 * i for i in range(12)]), 3)["revenue"]
    noise = [0, 90, -60, 70, -80, 40, -90, 60, -50, 80, -70, 30]
    noisy = S(kpi_ds([1000 + 50 * i + noise[i] for i in range(12)]), 3)["revenue"]
    w = lambda s: s["points"][0]["high"] - s["points"][0]["low"]
    assert w(noisy) > w(clean) + 50
    assert "not a confidence level" in noisy["intervalNote"]


def test_constant_series_falls_back_to_naive_indicative():
    r = S(kpi_ds([500] * 14), 6)["revenue"]
    assert r["method"] == "naive" and r["reliability"] == "indicative" and len(r["points"]) == 3
    assert any("naive" in x for x in r["limitations"])


# ---------------------------------------------------------------- reliability rules
def test_six_months_is_never_reliable_and_only_three_months_ahead():
    r = S(kpi_ds([100, 110, 120, 130, 140, 150]), 12)["revenue"]
    assert r["status"] == "available" and r["reliability"] == "indicative" and len(r["points"]) <= 3
    assert any("Only 6 months" in x for x in r["limitations"])
    assert S(kpi_ds([100, 110, 120, 130, 140]), 3)["revenue"]["status"] == "withheld"


def test_eleven_months_indicative_twelve_moderate_and_24_good_with_seasonality():
    assert S(kpi_ds([100 + 7 * i for i in range(11)]), 12)["revenue"]["reliability"] == "indicative"
    assert S(kpi_ds([100 + 7 * i for i in range(12)]), 12)["revenue"]["reliability"] == "moderate"
    pat = [0, -200, -300, -100, 100, 300, 400, 300, 100, -100, -300, -200]
    ds = kpi_ds([2000 + 20 * i + pat[i % 12] for i in range(24)])
    r = S(ds, 12)["revenue"]
    assert r["method"] == "seasonal" and r["reliability"] == "good" and len(r["points"]) == 12
    # the seasonal forecast reproduces the (noise free) pattern: month 25 = January again
    near(r["points"][0]["base"], 2000 + 20 * 24 + pat[0], 1.0)
    near(r["points"][6]["base"], 2000 + 20 * 30 + pat[6], 1.0)
    assert r["backtest"]["wape"] < 5 and r["backtest"]["wape"] < r["backtest"]["naiveWape"]


def test_seasonal_not_considered_below_24_months():
    r = S(kpi_ds([2000 + 20 * i + [0, 300, -300][i % 3] for i in range(18)]), 12)["revenue"]
    assert "seasonal" not in [c["method"] for c in r["backtest"]["candidates"]] if r["status"] == "available" else True


def test_high_backtest_error_withholds():
    r = S(kpi_ds([1000, 10, 1000, 10, 1000, 10, 1000, 10, 1000, 10, 1000, 10]), 3)["revenue"]
    assert r["status"] == "withheld" and "above the 50 %" in r["reason"] and r["points"] == []


def test_gaps_and_bad_periods_withhold_with_reason():
    ds = kpi_ds([100 + i for i in range(10)])
    del ds["kpi"]["rows"][4]
    r = S(ds)["revenue"]
    assert r["status"] == "withheld" and "not consecutive" in r["reason"] and "2024-05" in r["reason"]
    ds = kpi_ds([100 + i for i in range(10)])
    ds["kpi"]["rows"][3]["period"] = "2024"
    assert "not a month" in S(ds)["revenue"]["reason"]
    ds = kpi_ds([100 + i for i in range(10)], costs=[50 + i for i in range(10)])
    ds["kpi"]["rows"][5]["costs"] = None
    s = S(ds)
    assert s["costs"]["status"] == "withheld" and "never treated as zero" in s["costs"]["reason"] and s["profit"]["status"] == "withheld" and s["revenue"]["status"] == "available"
    dup = kpi_ds([100 + i for i in range(8)])
    dup["kpi"]["rows"].append(dict(dup["kpi"]["rows"][0]))
    assert "more than once" in S(dup)["revenue"]["reason"]


def test_no_data_everything_withheld_and_cashflow_says_no_monthly_cash_data():
    f = fc.forecast({}, None, 6)
    assert all(s["status"] == "withheld" for s in f["series"].values())
    assert "no monthly cash data" in f["series"]["cashflow"]["reason"]
    assert f["breakEven"]["unavailable"] is True and all(x["effect"] is None for x in f["sensitivity"])


# ---------------------------------------------------------------- bands, profit label, customers, cash flow
def test_interval_and_scenario_ordering():
    noise = [0, 90, -60, 70, -80, 40, -90, 60, -50, 80, -70, 30]
    rev = [1000 + 50 * i + noise[i] for i in range(12)]
    ds = kpi_ds(rev, costs=[600 + 20 * i - noise[i] // 2 for i in range(12)], customers=[100 + 3 * i for i in range(12)])
    for sid, s in S(ds, 6).items():
        if s["status"] != "available":
            continue
        for p, b, w, base in zip(s["points"], s["scenarios"]["best"], s["scenarios"]["worst"], s["scenarios"]["base"]):
            assert p["low"] <= p["base"] <= p["high"] and p["base"] == base["value"]
            if sid == "costs":                                       # lower costs are the best case
                assert b["value"] <= base["value"] <= w["value"]
            else:
                assert w["value"] <= base["value"] <= b["value"]
        widths = [p["high"] - p["low"] for p in s["points"]]
        assert widths == sorted(widths)                                # the range never narrows further out


def test_profit_is_revenue_minus_entered_costs_and_labelled():
    rev = [1000 + 50 * i for i in range(12)]
    cost = [600 + 10 * i for i in range(12)]
    s = S(kpi_ds(rev, cost), 3)
    assert s["profit"]["label"] == "Revenue minus entered costs"
    near(s["profit"]["history"][3]["value"], rev[3] - cost[3], 1e-9)
    near(s["profit"]["points"][0]["base"], (1000 + 50 * 12) - (600 + 10 * 12), 1e-6)     # linear: difference of two lines


def test_customers_from_kpi_and_floor_at_zero():
    s = S(kpi_ds([100] * 12, customers=[120 - 10 * i for i in range(12)]), 12)["customers"]
    assert s["status"] == "available" and all(p["low"] >= 0 and p["base"] >= 0 for p in s["points"])
    assert s["points"][-1]["base"] == 0 or s["points"][0]["base"] <= 10


def test_cashflow_from_cashflow_module_only_and_closing_projection():
    rows = []
    close = 50000.0
    for i, p in enumerate(months(12)):
        net = 2000 + 300 * i
        rows.append({"period": p, "opening_cash": close, "closing_cash": close + net})
        close += net
    ds = kpi_ds([1] * 12)
    ds["cashflow"] = {"confirmed": True, "rows": rows, "source": "manual"}
    s = S(ds, 3)["cashflow"]
    assert s["status"] == "available" and s["derivedFrom"] == ["closing - opening"]
    near(s["points"][0]["base"], 2000 + 300 * 12, 1e-6)
    near(s["projectedClosingCash"]["points"][0]["value"], close + 2000 + 300 * 12, 1e-6)
    ds["cashflow"]["rows"].pop(3)
    assert S(ds, 3)["cashflow"]["status"] == "withheld"


# ---------------------------------------------------------------- break-even and sensitivity by hand
def test_break_even_by_hand_and_missing_inputs():
    used = {"pricing": {"confirmed": True, "rows": [{"product": "A", "price": 100, "quantity": 10, "unit_cost": 40}, {"product": "B", "price": 200, "quantity": 10, "unit_cost": 120}], "source": "manual"}}
    f = fc.forecast(used, {"currency": "NOK"}, 3, fixed_costs=6000)["breakEven"]
    # weighted price 150, weighted unit cost 80, contribution 70 -> 6000/70 units, revenue x 150
    near(f["price"], 150, 1e-9); near(f["unitCost"], 80, 1e-9); near(f["contributionPerUnit"], 70, 1e-9)
    near(f["breakEvenUnits"], 6000 / 70, 0.06); near(f["breakEvenRevenue"], 6000 / 70 * 150, 0.01)
    assert f["fixedCostsBasis"] == "assumption"
    no_fixed = fc.forecast(used, None, 3)["breakEven"]
    assert no_fixed["unavailable"] and "fixed costs" in no_fixed["reason"] and "price" not in no_fixed["reason"].split("needs")[1].split(";")[0]
    no_price = fc.forecast({}, None, 3, fixed_costs=100)["breakEven"]
    assert no_price["unavailable"] and "unit cost" in no_price["reason"]
    loss = {"pricing": {"confirmed": True, "rows": [{"product": "A", "price": 10, "quantity": 1, "unit_cost": 12}], "source": "manual"}}
    assert "no break-even" in fc.forecast(loss, None, 3, fixed_costs=50)["breakEven"]["reason"]


def test_break_even_fixed_cost_estimate_from_kpi_and_variable_costs():
    ds = kpi_ds([1000] * 6, costs=[800] * 6)
    ds["unit_economics"] = {"confirmed": True, "source": "manual", "rows": [{"period": p, "revenue": 1000, "active_customers": 10, "variable_cost": 500} for p in months(6)]}
    ds["pricing"] = {"confirmed": True, "source": "manual", "rows": [{"product": "A", "price": 50, "quantity": 20, "unit_cost": 30}]}
    b = fc.forecast(ds, None, 3)["breakEven"]
    assert b["fixedCostsBasis"] == "estimated" and b["fixedCosts"] == 300 and b["breakEvenUnits"] == 15 and b["breakEvenRevenue"] == 750
    assert b["marginOfSafetyPct"] == 25.0                                       # (1000-750)/1000


def test_sensitivity_by_hand():
    ds = kpi_ds([1000, 1000, 1000, 1000, 1000, 1200, 1200, 1200], costs=[700] * 5 + [900] * 3)
    ds["unit_economics"] = {"confirmed": True, "source": "manual", "rows": [{"period": p, "revenue": 1000, "active_customers": 100, "churned_customers": 5, "variable_cost": 400} for p in months(8)]}
    ds["campaign"] = {"confirmed": True, "source": "manual", "rows": [{"period": p, "channel": "G", "spend": 50} for p in months(4)]}
    sens = {(x["driver"], x["deltaPct"]): x for x in fc.forecast(ds, {"currency": "NOK"}, 3)["sensitivity"]}
    assert sens[("price", 10)]["effect"] == 120 and sens[("price", -10)]["effect"] == -120                  # 10 % of 1200 (last 3 months)
    assert sens[("cost", 10)]["effect"] == -90 and sens[("cost", -10)]["effect"] == 90                       # 10 % of 900
    # volume: variable cost share 400/1000 -> 1200*10%*(1-0.4) = 72
    near(sens[("volume", 10)]["effect"], 72, 1e-6)
    assert sens[("ad budget", 10)]["effect"] == -5 and sens[("ad budget", -10)]["effect"] == 5
    # churn: 5 lost a month, revenue per active customer 10 -> 10 % more churn = 0.5 customers = -5 revenue, x(1-0.4) = -3 profit
    near(sens[("churn", 10)]["effect"], -3, 1e-6)
    assert sens[("price", 10)]["unit"] == "NOK per month"
    miss = {(x["driver"]): x for x in fc.forecast(kpi_ds([100] * 6, [80] * 6), None, 3)["sensitivity"]}
    assert miss["volume"]["effect"] is None and miss["churn"]["effect"] is None and miss["ad budget"]["effect"] is None


# ---------------------------------------------------------------- no mutation, forecast_all, scenario comparison
def test_no_mutation_of_the_datasets():
    ds = kpi_ds([1000 + 50 * i for i in range(14)], [600 + 5 * i for i in range(14)], [100 + i for i in range(14)])
    ds["pricing"] = {"confirmed": True, "source": "manual", "rows": [{"product": "A", "price": 5, "quantity": 2, "unit_cost": 3}]}
    before = copy.deepcopy(ds)
    fc.forecast_all(ds, {"currency": "NOK"})
    scn.simulate_with_forecast(ds, {"currency": "NOK"}, {"priceChangePct": 5, "costChangePct": 2}, 6)
    assert ds == before


def test_forecast_all_has_route_shape_and_each_horizon():
    ds = kpi_ds([1000 + 50 * i for i in range(30)], [600 + 5 * i for i in range(30)], [100 + i for i in range(30)])
    a = fc.forecast_all(ds, {"currency": "NOK"})
    assert a["horizon"] == 12 and set(a["byHorizon"]) == {"3", "6", "12"} and len(a["series"]["revenue"]["points"]) == 12
    assert len(a["byHorizon"]["3"]["series"]["revenue"]["points"]) == 3
    for k in ("series", "breakEven", "sensitivity", "notes"):
        assert k in a
    assert set(a["series"]) == {"revenue", "costs", "profit", "cashflow", "customers"}


def test_scenario_forecast_comparison_by_hand():
    ds = kpi_ds([1000 + 50 * i for i in range(12)], [600 + 10 * i for i in range(12)])
    r = scn.simulate_with_forecast(ds, {"currency": "NOK"}, {"priceChangePct": 10, "costChangePct": 5}, 3)
    cmp_ = r["forecastComparison"]
    p0 = cmp_["points"][0]
    near(p0["baselineRevenue"], 1600, 1e-6); near(p0["scenarioRevenue"], 1760, 1e-6)
    near(p0["baselineCosts"], 720, 1e-6); near(p0["scenarioCosts"], 756, 1e-6)
    near(p0["scenarioProfit"], 1760 - 756, 1e-6)
    assert "Simulation" in cmp_["label"] and "simulation" in r and r["simulation"] is True
    assert "forecastComparison" not in scn.simulate_with_forecast(ds, None, {"priceChangePct": 5})


# ---------------------------------------------------------------- routes: scoped, validated, read-only
def put_rows(client, module, rows, headers=A):
    r = client.put(f"{B}/datasets/{module}", headers=headers, json={"rows": rows, "source": "manual"})
    assert r.status_code == 200 and r.json()["saved"], r.text


def fingerprint():
    root = os.environ["BIAP_GLOBAL_DATA_DIR"]
    return {p: hashlib.sha256(open(p, "rb").read()).hexdigest() for p in sorted(glob.glob(root + "/**/*", recursive=True)) if os.path.isfile(p)}


def test_routes_shape_validation_isolation_and_read_only(client):
    put_rows(client, "kpi", [{"period": p, "revenue": 1000 + 50 * i, "costs": 600 + 10 * i, "customers": 100 + i} for i, p in enumerate(months(12))])
    before = fingerprint()
    r = client.get(f"{B}/forecast?horizon=6", headers=A)
    assert r.status_code == 200
    j = r.json()
    assert j["horizon"] == 6 and j["series"]["revenue"]["status"] == "available" and len(j["series"]["revenue"]["points"]) == 6
    assert j["series"]["cashflow"]["status"] == "withheld" and "no monthly cash data" in j["series"]["cashflow"]["reason"]
    assert client.get(f"{B}/forecast?horizon=5", headers=A).status_code == 422
    assert client.get(f"{B}/forecast", headers={}).status_code == 401
    other = client.get(f"{B}/forecast?horizon=12", headers=C).json()                 # another account sees none of it
    assert all(s["status"] == "withheld" for s in other["series"].values()) and other["series"]["revenue"]["months"] == 0
    s = client.post(f"{B}/scenario/forecast", headers=A, json={"changes": {"priceChangePct": 10}, "horizon": 3})
    assert s.status_code == 200 and s.json()["forecastComparison"]["available"] is True and s.json()["simulation"] is True
    assert client.post(f"{B}/scenario/forecast", headers=A, json={"changes": {"priceChangePct": 10}, "horizon": 4}).status_code == 422
    assert client.post(f"{B}/scenario/forecast", headers=C, json={"changes": {"priceChangePct": 10}, "horizon": 3}).json()["forecastComparison"]["available"] is False
    assert fingerprint() == before                                                    # saved datasets byte-identical after forecasts and simulations
