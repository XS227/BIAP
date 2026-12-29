"""What-if scenario analysis ("Simulation"): the saved real figures with a stated change applied, never stored and never mixed with real results.

Pure function of the saved datasets: it works on copies, saves nothing and changes nothing. Existing formulas only (module calculators and the financial
health ratios in ``ratios``). Every assumption is listed in the answer; what cannot be computed from the saved data goes to ``unavailable`` with the reason.
Sample (demo) data is used only when no real data exists and the answer says so.
"""
from __future__ import annotations

import copy
import math
from typing import Optional

from . import insights, modules, ratios

LABEL = "Simulation: not your real data"
UNCHANGED = "saved data was not modified"
PCT_KEYS = ("priceChangePct", "volumeChangePct", "costChangePct", "adBudgetChangePct", "marginChangePct")
ABS_KEYS = ("cashChange", "debtChange")
MAX_PCT, MAX_ABS = 1000.0, 1e12


class ScenarioRefused(ValueError):
    """The requested change is not a meaningful scenario."""


def validate(changes: dict) -> dict:
    """Returns the given changes as floats; raises ScenarioRefused for nonsense."""
    out = {}
    for k in PCT_KEYS + ABS_KEYS:
        v = (changes or {}).get(k)
        if v is None:
            continue
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ScenarioRefused(f"{k} must be a finite number")
        v = float(v)
        if k in ("priceChangePct", "volumeChangePct", "costChangePct") and v <= -100:
            raise ScenarioRefused(f"{k} cannot be -100% or lower: that would remove the price, volume or cost completely")
        if k == "adBudgetChangePct" and v < -100:
            raise ScenarioRefused("adBudgetChangePct cannot be below -100%")
        if k == "marginChangePct" and not -100 <= v <= 100:
            raise ScenarioRefused("marginChangePct is a change in percentage points and must be between -100 and 100")
        if k in PCT_KEYS and v > MAX_PCT:
            raise ScenarioRefused(f"{k} above {MAX_PCT:.0f}% is not a realistic scenario")
        if k in ABS_KEYS and abs(v) > MAX_ABS:
            raise ScenarioRefused(f"{k} is out of range")
        out[k] = v
    if not any(v != 0 for v in out.values()):
        raise ScenarioRefused("give at least one change that is not zero")
    if out.get("costChangePct") and out.get("marginChangePct"):
        raise ScenarioRefused("give either a cost change or a margin change, not both: the margin change decides the costs")
    return out


def _d(metric, base, scen, unit, polarity=0) -> dict:
    ch = None if base is None or scen is None else round(scen - base, 4)
    direction = "unknown" if ch is None else "neutral" if ch == 0 or polarity == 0 else ("better" if ch * polarity > 0 else "worse")
    return {"metric": metric, "baseline": None if base is None else round(base, 4), "scenario": None if scen is None else round(scen, 4), "change": ch, "unit": unit, "direction": direction}


def _kpi(ds, ch, cur, A, U):
    rows = sorted(ds["rows"], key=lambda r: r["period"])
    r = rows[-1]
    p, v, c, m = (1 + ch.get("priceChangePct", 0) / 100), (1 + ch.get("volumeChangePct", 0) / 100), (1 + ch.get("costChangePct", 0) / 100), ch.get("marginChangePct")
    rev0, rev1 = float(r["revenue"]), float(r["revenue"]) * p * v
    base, scen, delta = {"period": str(r["period"]), "revenue": round(rev0, 2)}, {"period": str(r["period"]), "revenue": round(rev1, 2)}, [_d("Revenue", rev0, rev1, cur, 1)]
    A.append(f"KPI: revenue of the latest saved period ({r['period']}) is multiplied by price and volume change; the product of the two applies to all revenue in that period.")
    if r.get("costs") is None:
        U.append({"what": "KPI costs, margin and result", "why": "Costs are not entered in the KPI data."})
        return base, scen, delta
    c0 = float(r["costs"])
    if m is not None:
        if rev0 == 0:
            U.append({"what": "KPI margin change", "why": "Revenue of the latest period is zero, so a margin cannot be defined."})
            return base, scen, delta
        m0 = (rev0 - c0) / rev0 * 100
        m1 = m0 + m
        c1 = rev1 * (1 - m1 / 100)
        A.append("KPI: the margin change is applied as percentage points on the scenario revenue, and the costs are whatever follows from that margin.")
    else:
        c1 = c0 * c
        A.append("KPI: costs stay at the entered level except for the cost change you give; the data does not split fixed and variable costs, so a volume change does not change costs by itself.")
    base.update(costs=round(c0, 2), resultAfterEnteredCosts=round(rev0 - c0, 2), marginPct=None if rev0 == 0 else round((rev0 - c0) / rev0 * 100, 2))
    scen.update(costs=round(c1, 2), resultAfterEnteredCosts=round(rev1 - c1, 2), marginPct=None if rev1 == 0 else round((rev1 - c1) / rev1 * 100, 2))
    delta += [_d("Costs", c0, c1, cur, -1), _d("Revenue minus entered costs", rev0 - c0, rev1 - c1, cur, 1), _d("Margin", base["marginPct"], scen["marginPct"], "%", 1)]
    return base, scen, delta


def _pricing(ds, ch, cur, A, U):
    rows = ds["rows"]
    res = modules.pricing(rows)["products"]
    p, v, c, m = (1 + ch.get("priceChangePct", 0) / 100), (1 + ch.get("volumeChangePct", 0) / 100), (1 + ch.get("costChangePct", 0) / 100), ch.get("marginChangePct")
    rev0 = rev1 = con0 = con1 = 0.0
    uncosted = []
    for pr in res:
        rev0 += pr["revenue"]
        rev1 += pr["revenue"] * p * v
        if pr["averageUnitCost"] is None:
            uncosted.append(pr["product"])
            continue
        cq = sum(r["quantity"] for r in rows if r["product"] == pr["product"] and r.get("unit_cost") is not None)
        price1 = pr["averagePrice"] * p
        cost1 = price1 * (1 - ((pr["averagePrice"] - pr["averageUnitCost"]) / pr["averagePrice"] * 100 + m) / 100) if m is not None else pr["averageUnitCost"] * c
        con0 += (pr["averagePrice"] - pr["averageUnitCost"]) * cq
        con1 += (price1 - cost1) * cq * v
    A.append("Pricing: the price change applies to the average entered price of every product and the volume change to the entered quantities; no price elasticity is applied (demand does not react to the new price unless you set a volume change).")
    A.append("Pricing: contribution is unit margin times the quantity that has a unit cost; overheads are not included." + (" The margin change is applied as percentage points on the new price." if m is not None else ""))
    base, scen = {"revenue": round(rev0, 2)}, {"revenue": round(rev1, 2)}
    delta = [_d("Pricing revenue", rev0, rev1, cur, 1)]
    if len(uncosted) < len(res):
        base["contribution"], scen["contribution"] = round(con0, 2), round(con1, 2)
        delta.append(_d("Pricing contribution", con0, con1, cur, 1))
    if uncosted:
        U.append({"what": "Pricing contribution for " + ", ".join(uncosted), "why": "No unit cost entered for these products; they are left out of the contribution."})
    return base, scen, delta


def _campaign(ds, ch, cur, A, U):
    a = ch["adBudgetChangePct"]
    chans = modules.campaign(ds["rows"])["channels"]
    rows = ds["rows"]
    sp0 = sum(c["spend"] for c in chans)
    with_roas = [c for c in chans if c["roas"] is not None]
    A.append("Campaign: ROAS of each channel stays constant when the budget changes (a simplification: returns usually fall as spend grows); spend is the total over the saved rows.")
    base, scen = {"adSpend": round(sp0, 2)}, {"adSpend": round(sp0 * (1 + a / 100), 2)}
    delta = [_d("Ad spend", sp0, sp0 * (1 + a / 100), cur, 0)]
    if with_roas:
        sp_r = sum(c["spend"] for c in with_roas)
        rv0 = sum(c["roas"] * c["spend"] for c in with_roas)
        rv1 = rv0 * (1 + a / 100)
        base["attributedRevenue"], scen["attributedRevenue"] = round(rv0, 2), round(rv1, 2)
        base["roas"] = scen["roas"] = round(rv0 / sp_r, 4)
        delta += [_d("Attributed revenue (channels with revenue)", rv0, rv1, cur, 1), _d("ROAS (constant by assumption; not a profit figure)", rv0 / sp_r, rv0 / sp_r, "x", 1)]
        if len(with_roas) < len(chans):
            U.append({"what": "Attributed revenue of " + ", ".join(c["channel"] for c in chans if c["roas"] is None), "why": "No revenue entered for these channels."})
    else:
        U.append({"what": "Attributed revenue after the budget change", "why": "No campaign revenue is entered, so ROAS is not known."})
    U.append({"what": "Profit effect of the ad budget change", "why": "Costs in the KPI data are not split by ad spend and product costs are not in the campaign data; revenue minus ad spend is not profit."})
    return base, scen, delta


def _risk(ds, ch, cur, A, U):
    rows = sorted(ds["rows"], key=lambda r: str(r.get("period")), reverse=True)
    row = copy.deepcopy(rows[0])
    cash_d, debt_d = ch.get("cashChange", 0.0), ch.get("debtChange", 0.0)
    base_res = ratios.assess([copy.deepcopy(rows[0])])["years"][0]
    new = copy.deepcopy(row)
    if cash_d:
        for k in ("current_assets", "total_assets", "cash"):
            if new.get(k) is not None:
                new[k] = float(new[k]) + cash_d
        if row.get("cash") is None:
            U.append({"what": "Cash ratio after the cash change", "why": "Cash is not entered in the financial health data (current assets and total assets are adjusted)."})
        if any(new.get(k) is not None and new[k] < 0 for k in ("current_assets", "total_assets", "cash")):
            U.append({"what": "Financial health after the cash change", "why": "The cash change would make cash, current assets or total assets negative."})
            return None
    if debt_d:
        for k in ("total_liabilities",):
            if new.get(k) is not None:
                new[k] = float(new[k]) + debt_d
        if new.get("total_liabilities") is not None and new["total_liabilities"] <= 0:
            U.append({"what": "Financial health after the debt change", "why": "The debt change would remove all liabilities; ratios against liabilities are not defined."})
            return None
        if row.get("total_liabilities") is None:
            U.append({"what": "Debt change", "why": "Total liabilities are not entered."})
    A.append(f"Financial health ({row.get('period')}): the cash change is added to cash, current assets and total assets; the debt change is added to total liabilities only (treated as long-term, so current liabilities are unchanged). "
             "Equity and retained earnings are held fixed, so the balance sheet is not rebalanced. Price, volume and cost changes are not carried into the balance sheet.")
    scen_res = ratios.assess([new])["years"][0]
    bm, sm = {m["id"]: m for m in base_res["ratios"]}, {m["id"]: m for m in scen_res["ratios"]}
    base, scen, delta = {"period": str(row.get("period"))}, {"period": str(row.get("period"))}, []
    for mid, label, unit, pol, k in (("current_ratio", "Current ratio", "x", 1, 1), ("quick_ratio", "Quick ratio", "x", 1, 1), ("cash_ratio", "Cash ratio", "x", 1, 1),
                                      ("liabilities_to_assets", "Liabilities / total assets", "%", -1, 100), ("debt_to_equity", "Liabilities / equity", "x", -1, 1)):
        b_, s_ = (bm[mid]["value"] if bm[mid]["available"] else None), (sm[mid]["value"] if sm[mid]["available"] else None)
        b_, s_ = (None if b_ is None else b_ * k), (None if s_ is None else s_ * k)
        base[mid], scen[mid] = b_, s_
        if b_ is not None or s_ is not None:
            delta.append(_d(label, b_, s_, unit, pol))
    za, zb = base_res["altman"], scen_res["altman"]
    base["altmanZ"], scen["altmanZ"] = za.get("value"), zb.get("value")
    base["zone"], scen["zone"] = za.get("zone"), zb.get("zone")
    if za["available"] and zb["available"]:
        delta.append(_d("Altman Z'' (screening signal, not a guarantee against bankruptcy)", za["value"], zb["value"], "score", 1))
    else:
        U.append({"what": "Altman Z'' in the scenario", "why": "Needs: " + ", ".join(za.get("missing") or zb.get("missing") or ["more inputs"])})
    return base, scen, delta


def simulate(datasets: dict, profile: Optional[dict], changes: dict) -> dict:
    """Raises ScenarioRefused for a nonsense change. Reads ``datasets``; never writes."""
    ch = validate(changes)
    used, sample = insights.select(datasets)
    cur = (profile or {}).get("currency") or next((d.get("currency") for d in used.values() if d.get("currency")), None) or "currency"
    A = ["This is a simulation: the figures below are what the entered numbers would give if the stated change happened. They are not forecasts and are not saved.",
         "Only KPI, Pricing, Campaign and Financial health are simulated; other modules are not part of the what-if."]
    if sample:
        A.append("The saved data is SAMPLE data (fictional example figures), so this simulation is about an example company.")
    U: list = []
    baseline, scenario, delta = {}, {}, []
    price_vol_cost = any(k in ch for k in ("priceChangePct", "volumeChangePct", "costChangePct", "marginChangePct"))
    for mod, fn, wanted, why in (("kpi", _kpi, price_vol_cost, "No KPI data saved."), ("pricing", _pricing, price_vol_cost, "No pricing data saved."),
                                 ("campaign", _campaign, "adBudgetChangePct" in ch, "No campaign data saved."),
                                 ("risk", _risk, "cashChange" in ch or "debtChange" in ch, "No financial health data saved.")):
        if not wanted:
            continue
        if mod not in used:
            if mod in ("kpi", "pricing") and ("kpi" in used or "pricing" in used):
                continue                                                                   # the other of the two covers the change
            if mod == "pricing":
                continue                                                                   # reported once, under KPI
            if mod == "kpi":
                why = "No KPI or pricing data saved."
            U.append({"what": {"kpi": "Price, volume, cost or margin change", "pricing": "Price, volume, cost or margin change", "campaign": "Ad budget change", "risk": "Cash or debt change"}[mod], "why": why})
            continue
        out = fn(used[mod], ch, cur, A, U)
        if out is None:
            continue
        b, s, d = out
        baseline[mod], scenario[mod] = b, s
        delta += [{**x, "module": mod} for x in d]
    U[:] = [u for i, u in enumerate(U) if u not in U[:i]]
    if not delta and not U:
        U.append({"what": "Scenario", "why": "None of the given changes applies to the saved modules."})
    return {"simulation": True, "label": LABEL, "sample": sample, "currency": None if cur == "currency" else cur, "changes": ch, "assumptions": A, "baseline": baseline, "scenario": scenario,
            "delta": delta, "unavailable": U, "unchanged": UNCHANGED}


def simulate_with_forecast(datasets: dict, profile: Optional[dict], changes: dict, horizon: Optional[int] = None) -> dict:
    """``simulate`` plus, when ``horizon`` (3, 6 or 12) is given, a ``forecastComparison``: the base revenue and entered-cost forecast with and without the
    same changes. Price and volume multiply the forecast revenue, a cost change multiplies the forecast costs, a margin change sets the costs from the
    forecast revenue. Ad budget, cash and debt changes are not carried into the forecast. Works on copies; nothing is saved."""
    from . import forecast as fc
    out = simulate(datasets, profile, changes)
    if horizon is None:
        return out
    if horizon not in (3, 6, 12):
        raise ScenarioRefused("horizon must be 3, 6 or 12")
    ch = out["changes"]
    f = fc.forecast(datasets, profile, horizon)
    rev, cost = f["series"]["revenue"], f["series"]["costs"]
    cmp_ = {"horizon": horizon, "label": "Simulation on a forecast: not actual data", "forecastLabel": fc.LABEL}
    if rev["status"] != "available":
        cmp_.update(available=False, reason="Revenue forecast withheld: " + str(rev.get("reason")))
    else:
        p, v, c, m = (1 + ch.get("priceChangePct", 0) / 100), (1 + ch.get("volumeChangePct", 0) / 100), (1 + ch.get("costChangePct", 0) / 100), ch.get("marginChangePct")
        cb = {x["period"]: x["base"] for x in cost["points"]} if cost["status"] == "available" else {}
        rows = []
        for pt in rev["points"]:
            r0, r1 = pt["base"], pt["base"] * p * v
            c0 = cb.get(pt["period"])
            row = {"period": pt["period"], "baselineRevenue": r0, "scenarioRevenue": round(r1, 2)}
            if c0 is not None:
                if m is not None:
                    c1 = r1 * (1 - ((r0 - c0) / r0 * 100 + m) / 100) if r0 else None
                else:
                    c1 = c0 * c
                if c1 is not None:
                    row.update(baselineCosts=c0, scenarioCosts=round(c1, 2), baselineProfit=round(r0 - c0, 2), scenarioProfit=round(r1 - c1, 2))
            rows.append(row)
        cmp_.update(available=True, method=rev["method"], reliability=rev["reliability"], points=rows,
                    notes=["Baseline = the base forecast (estimated); scenario = the same forecast with your changes. Profit means revenue minus entered costs.",
                           "Ad budget, cash and debt changes are not carried into the forecast." if any(k in ch for k in ("adBudgetChangePct", "cashChange", "debtChange")) else "",
                           "" if cost["status"] == "available" else "Costs forecast withheld: " + str(cost.get("reason"))])
        cmp_["notes"] = [n for n in cmp_["notes"] if n]
    out["forecastComparison"] = cmp_
    return out
