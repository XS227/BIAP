"""Synthetic company profiles A-F for the My Company V2 management tests (deterministic, no randomness, no clock). Not real data.

A healthy small business · B rapidly growing company · C loss-making company · D liquidity problems · E conflicting financial and customer indicators ·
F incomplete / invalid data. Each profile has 12 consecutive months of KPI data (2025-01..2025-12) and three annual Financial Health statements
(2023, 2024, 2025), plus the other modules. ``rows(kind)`` returns {module: [row dict ...]} in the field names of ``global_markets.smb.fields``.
Row values are numbers except in profile F, which contains deliberate defects (listed in ``F_DEFECTS``).
"""
from __future__ import annotations

MONTHS = [f"2025-{m:02d}" for m in range(1, 13)]
KINDS = ("A", "B", "C", "D", "E", "F")
NAMES = {"A": "Healthy small business", "B": "Rapidly growing company", "C": "Loss-making company", "D": "Liquidity problems",
         "E": "Conflicting indicators", "F": "Incomplete or invalid data"}

# per profile: monthly revenue start / growth per month, cost ratio start / drift per month, customers start / growth, marketing share of revenue,
# annual statements (current_assets, current_liabilities, retained_earnings, operating_income, total_assets, total_liabilities, total_equity, revenue, gross_profit,
# net_income, interest_expense, cash, inventory, debt_service) for 2023, 2024, 2025
P = {
    "A": dict(rev=100_000, g=0.006, cr=0.84, cd=-0.0003, cust=400, cg=0.004, mk=0.06, churn=0.020, roas=4.2, cac=240, nps=4.4, cash=0.20,
              fs=[(420e3, 220e3, 380e3, 150e3, 1_100e3, 520e3, 580e3, 1_150e3, 520e3, 110e3, 14e3, 210e3, 90e3, 60e3),
                  (450e3, 230e3, 470e3, 165e3, 1_160e3, 520e3, 640e3, 1_190e3, 540e3, 125e3, 13e3, 240e3, 92e3, 60e3),
                  (490e3, 240e3, 575e3, 185e3, 1_230e3, 525e3, 705e3, 1_250e3, 575e3, 140e3, 12e3, 275e3, 95e3, 60e3)]),
    "B": dict(rev=60_000, g=0.060, cr=0.92, cd=-0.0010, cust=250, cg=0.075, mk=0.22, churn=0.045, roas=2.1, cac=520, nps=4.0, cash=0.05,
              fs=[(210e3, 180e3, 20e3, 30e3, 520e3, 300e3, 220e3, 480e3, 190e3, 22e3, 9e3, 70e3, 60e3, 30e3),
                  (330e3, 260e3, 60e3, 55e3, 760e3, 430e3, 330e3, 780e3, 320e3, 38e3, 16e3, 85e3, 90e3, 42e3),
                  (610e3, 470e3, 120e3, 80e3, 1_250e3, 760e3, 490e3, 1_320e3, 540e3, 55e3, 31e3, 95e3, 150e3, 70e3)]),
    "C": dict(rev=90_000, g=-0.012, cr=1.08, cd=0.0010, cust=420, cg=-0.010, mk=0.09, churn=0.060, roas=1.1, cac=700, nps=3.1, cash=-0.05,
              fs=[(360e3, 250e3, 140e3, 25e3, 900e3, 520e3, 380e3, 1_180e3, 430e3, 8e3, 20e3, 120e3, 110e3, 55e3),
                  (330e3, 280e3, 60e3, -45e3, 860e3, 560e3, 300e3, 1_090e3, 380e3, -60e3, 24e3, 80e3, 120e3, 55e3),
                  (290e3, 330e3, -60e3, -120e3, 800e3, 650e3, 150e3, 1_000e3, 330e3, -135e3, 30e3, 40e3, 125e3, 55e3)]),
    "D": dict(rev=120_000, g=0.010, cr=0.90, cd=0.0000, cust=500, cg=0.006, mk=0.07, churn=0.030, roas=3.0, cac=400, nps=4.0, cash=-0.02,
              fs=[(300e3, 330e3, 200e3, 90e3, 800e3, 560e3, 240e3, 1_300e3, 480e3, 60e3, 25e3, 60e3, 140e3, 90e3),
                  (290e3, 360e3, 240e3, 95e3, 820e3, 590e3, 230e3, 1_380e3, 500e3, 65e3, 29e3, 40e3, 150e3, 95e3),
                  (280e3, 400e3, 285e3, 100e3, 850e3, 640e3, 210e3, 1_450e3, 515e3, 68e3, 34e3, 22e3, 160e3, 100e3)]),
    "E": dict(rev=110_000, g=0.025, cr=0.86, cd=-0.0004, cust=450, cg=-0.012, mk=0.14, churn=0.075, roas=1.6, cac=900, nps=2.9, cash=0.04,
              fs=[(380e3, 240e3, 210e3, 70e3, 980e3, 540e3, 440e3, 1_240e3, 500e3, 55e3, 15e3, 110e3, 100e3, 50e3),
                  (400e3, 260e3, 250e3, 80e3, 1_020e3, 560e3, 460e3, 1_330e3, 530e3, 62e3, 16e3, 105e3, 104e3, 50e3),
                  (430e3, 300e3, 300e3, 90e3, 1_080e3, 620e3, 460e3, 1_450e3, 560e3, 66e3, 19e3, 85e3, 110e3, 52e3)]),
}
P["F"] = P["A"]
FS_COLS = ["current_assets", "current_liabilities", "retained_earnings", "operating_income", "total_assets", "total_liabilities", "total_equity",
           "revenue", "gross_profit", "net_income", "interest_expense", "cash", "inventory", "debt_service"]
F_DEFECTS = ["kpi: 2025-05 missing (gap), 2025-08 duplicated, revenue 'abc' in 2025-10",
             "risk: 2025 current_liabilities blank, total_assets negative, 2024 missing",
             "pricing: negative quantity, unit_cost text", "campaign: spend blank, conversions larger than clicks",
             "journey: users increase between stages", "voc: score above scale_max", "behavior: retention above 100 %"]


def _kpi(p: dict) -> list:
    rows, rev, cr, cust = [], float(p["rev"]), p["cr"], float(p["cust"])
    for i, m in enumerate(MONTHS):
        season = 1.0 + (0.12 if i == 11 else 0.0)
        r = rev * season
        rows.append({"period": m, "revenue": round(r, 2), "costs": round(r * cr, 2), "customers": round(cust), "target_revenue": round(p["rev"] * (1.0 + p["g"]) ** i * 1.02, 2)})
        rev *= 1 + p["g"]; cr += p["cd"]; cust *= 1 + p["cg"]
    return rows


NET = {"A": 3_000, "B": -6_000, "C": -8_000, "D": -9_000, "E": -2_000, "F": 3_000}      # average monthly net cash change


def _cashflow(kind: str, kpi: list, risk: list) -> list:
    """12 chained months starting from the 2025 balance-sheet cash; net = inflows - outflows = operating + investing + financing."""
    cash, out = float(risk[-1]["cash"]), []
    for i, k in enumerate(kpi):
        net = NET[kind] + (i - 5.5) * 200
        inflow = round(k["revenue"] * 0.98)
        outflow = round(inflow - net)
        opening, cash = cash, cash + (inflow - outflow)
        out.append({"period": k["period"], "currency": "NOK", "opening_cash": round(opening), "cash_inflows": inflow, "cash_outflows": outflow,
                    "operating_cf": round(net * 1.1), "investing_cf": round(-net * 0.2), "financing_cf": round(net * 0.1) if False else round(inflow - outflow) - round(net * 1.1) + round(net * 0.2),
                    "closing_cash": round(cash)})
    return out


def rows(kind: str) -> dict:
    p = P[kind]
    kpi = _kpi(p)
    risk = [dict(zip(["period", "currency"] + FS_COLS, [str(2023 + i), "NOK", *[round(v) for v in fs]])) for i, fs in enumerate(p["fs"])]
    camp, ue, spend_total = [], [], 0.0
    ch = [("Google Ads", 0.5, 1.0), ("Instagram", 0.3, 0.8), ("Facebook", 0.2, 0.55)]
    for i, k in enumerate(kpi):
        spend = k["revenue"] * p["mk"]
        spend_total += spend
        new = max(1, round(spend / p["cac"]))
        for name, share, eff in ch:
            s = spend * share
            rev_c = s * p["roas"] * eff
            clicks = round(s / 6.0)
            camp.append({"period": k["period"], "channel": name, "spend": round(s, 2), "impressions": round(clicks * 40), "clicks": clicks,
                         "conversions": max(1, round(rev_c / 520)), "revenue": round(rev_c, 2)})
        ue.append({"period": k["period"], "marketing_spend": round(spend, 2), "new_customers": new, "revenue": k["revenue"],
                   "active_customers": k["customers"], "churned_customers": round(k["customers"] * p["churn"]), "variable_cost": round(k["revenue"] * 0.45, 2)})
    pricing = [{"product": n, "price": pr, "quantity": q, "unit_cost": uc, "competitor_price": cp} for n, pr, q, uc, cp in
               [("Standard", 120, 1800, 70 if kind != "C" else 118, 118), ("Premium", 220, 600, 120 if kind != "C" else 210, 230), ("Subscription", 60, 900, 28 if kind != "C" else 58, 55)]]
    gov = [{"kpi_name": "Revenue growth", "owner": "CEO", "target": 8, "current_value": round(((kpi[-1]["revenue"] / kpi[0]["revenue"]) - 1) * 100, 1), "unit": "%", "cadence": "monthly", "direction": "higher_better"},
           {"kpi_name": "Customer churn", "owner": "COO", "target": 3, "current_value": round(p["churn"] * 100, 1), "unit": "%", "cadence": "monthly", "direction": "lower_better"},
           {"kpi_name": "Cash buffer (months of costs)", "owner": "CFO", "target": 2, "current_value": 2.4 if kind == "A" else 0.8 if kind in ("D", "C") else 1.6, "unit": "months", "cadence": "monthly", "direction": "higher_better"}]
    journey = [{"stage_order": i + 1, "stage": s, "users": u} for i, (s, u) in enumerate(zip(["Visit", "Product view", "Basket", "Checkout", "Purchase"], [10000, 5200, 1900, 1200, 900] if kind != "E" else [10000, 6200, 2600, 900, 520]))]
    voc = [{"theme": t, "score": s, "responses": n, "scale_max": 5} for t, s, n in
           [("Product quality", round(p["nps"], 1), 120), ("Price / value", round(max(1.0, p["nps"] - 0.6), 1), 120), ("Delivery", round(min(5.0, p["nps"] + 0.1), 1), 95)]]
    cohorts = []
    for c in range(6):
        size = round(100 - 2 * c) if kind != "B" else round(100 + 12 * c)
        for off in range(0, 6 - c):
            ret = (1 - p["churn"] * 6) ** off if off else 1.0
            cohorts.append({"cohort": MONTHS[c], "period_offset": off, "active_users": round(size * max(0.05, min(1.0, ret)))})
    out = {"kpi": kpi, "risk": risk, "pricing": pricing, "unit_economics": ue, "campaign": camp, "governance": gov, "journey": journey, "voc": voc, "behavior": cohorts}
    out["cashflow"] = _cashflow(kind, kpi, risk)
    if kind == "F":
        k = [dict(r) for r in kpi]
        del k[4]; k.append(dict(k[7])); k[-2] = {**k[-2], "revenue": "abc"}
        rk = [dict(r) for r in risk if r["period"] != "2024"]
        rk[-1] = {**rk[-1], "current_liabilities": None, "total_assets": -5000}
        pr = [{**pricing[0], "quantity": -5}, {**pricing[1], "unit_cost": "n/a"}, pricing[2]]
        cp = [dict(r) for r in camp]; cp[0] = {**cp[0], "spend": None}; cp[1] = {**cp[1], "conversions": cp[1]["clicks"] + 10}
        jr = [{**j} for j in journey]; jr[3]["users"] = jr[2]["users"] + 400
        vc = [{**voc[0], "score": 7.5}, *voc[1:]]
        bh = [{**b} for b in cohorts]; bh[0] = {**bh[0], "active_users": 150}
        out.update({"kpi": k, "risk": rk, "pricing": pr, "campaign": cp, "journey": jr, "voc": vc, "behavior": bh})
    return out
