"""Calculators for the other SMB modules, on the user's own rows. Pure functions; missing inputs switch off only what needs them.

Logic follows the Iranian BIAP private-data modules (campaign, pricing, unit economics, funnel, VOC, governance) without any Persian or
Iran-specific part; all text is returned as ids with English and Persian names.
"""
from __future__ import annotations

import math
from collections import defaultdict
from typing import Optional

from . import cohort as _cohort, ratios


def _m(mid: str, en: str, fa: str, value, unit: str = "", **extra) -> dict:
    return {"id": mid, "name": {"en": en, "fa": fa}, "value": None if value is None else round(float(value), 8), "unit": unit, **extra}


def _div(a, b) -> Optional[float]:
    return None if a is None or b in (None, 0) else a / b


def _need(module: str, have: int, minimum: int) -> Optional[dict]:
    if have < minimum:
        return {"module": module, "available": False, "reason": "needs_more_rows", "have": have, "need": minimum}
    return None


def kpi(rows: list[dict]) -> dict:
    short = _need("kpi", len(rows), 2)
    ordered = sorted(rows, key=lambda r: r["period"])
    out = []
    for i, r in enumerate(ordered):
        prev = ordered[i - 1] if i else None
        out.append({"period": r["period"], "revenue": r.get("revenue"),
                    "growthPct": None if not prev else _pct(_div(r["revenue"] - prev["revenue"], prev["revenue"]) if prev.get("revenue") else None),
                    "marginPct": _pct(_div(r["revenue"] - r["costs"], r["revenue"]) if r.get("costs") is not None else None),
                    "revenuePerCustomer": _div(r.get("revenue"), r.get("customers")),
                    "targetAttainmentPct": _pct(_div(r["revenue"], r.get("target_revenue")))})
    res = {"module": "kpi", "available": True, "periods": out}
    if short:
        res["note"] = "Growth needs at least 2 periods."
    return res


def _pct(x: Optional[float]) -> Optional[float]:
    return None if x is None else round(x * 100, 8)


def pricing(rows: list[dict]) -> dict:
    by_product: dict = defaultdict(list)
    for r in rows:
        by_product[r["product"]].append(r)
    products = []
    for name, rs in by_product.items():
        # Quantity is optional: without it for every observation of this product, prices and margins are simple averages of the entered rows and
        # nothing that needs units (revenue, contribution, elasticity) is calculated. Mixed rows are not blended: either all have a quantity or none is used.
        weighted = all(r.get("quantity") is not None for r in rs)
        w = (lambda r: r["quantity"]) if weighted else (lambda r: 1.0)
        qty = sum(w(r) for r in rs)
        revenue = sum(r["price"] * w(r) for r in rs)
        avg_price = _div(revenue, qty)
        costed = [r for r in rs if r.get("unit_cost") is not None]
        cost_qty = sum(w(r) for r in costed)
        avg_cost = _div(sum(r["unit_cost"] * w(r) for r in costed), cost_qty)
        unit_margin = None if avg_price is None or avg_cost is None else avg_price - avg_cost
        comp = [r["competitor_price"] for r in rs if r.get("competitor_price") is not None]
        item = {"product": name, "observations": len(rs), "unitsSold": qty if weighted else None, "revenue": round(revenue, 2) if weighted else None, "averagePrice": _r(avg_price),
                "averageUnitCost": _r(avg_cost), "unitMargin": _r(unit_margin), "marginPct": _pct(_div(unit_margin, avg_price)),
                "contribution": _r(None if unit_margin is None or not weighted else unit_margin * cost_qty),
                "priceVsCompetitorPct": _pct(None if not comp or avg_price is None else avg_price / (sum(comp) / len(comp)) - 1),
                "elasticity": None, "elasticityNote": None,
                "quantityNote": None if weighted else "No quantity entered for this product: prices and margins are simple averages of your rows; revenue, units, contribution and elasticity are not calculated."}
        distinct = {r["price"] for r in rs}
        if weighted and len(rs) >= 6 and len(distinct) >= 4 and all(r["price"] > 0 and r["quantity"] > 0 for r in rs):
            xs, ys = [math.log(r["price"]) for r in rs], [math.log(r["quantity"]) for r in rs]
            mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
            sxx = sum((x - mx) ** 2 for x in xs)
            if sxx > 0:
                slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
                ss_tot = sum((y - my) ** 2 for y in ys)
                ss_res = sum((y - (my + slope * (x - mx))) ** 2 for x, y in zip(xs, ys))
                item["elasticity"] = round(slope, 3)
                item["elasticityR2"] = round(1 - ss_res / ss_tot, 3) if ss_tot > 0 else None
                item["elasticityNote"] = "Log-log fit on your own price changes; other things that changed at the same time are not controlled for."
        elif not weighted:
            item["elasticityNote"] = "Needs the quantity sold at each price."
        else:
            item["elasticityNote"] = "Needs at least 6 observations with at least 4 different prices for this product."
        products.append(item)
    return {"module": "pricing", "available": True, "products": products}


def _r(x: Optional[float]) -> Optional[float]:
    return None if x is None else round(x, 8)


def unit_economics(rows: list[dict]) -> dict:
    ordered = sorted(rows, key=lambda r: r["period"])
    # CAC needs spend AND new customers in the same row; a missing value is never read as zero.
    cac_rows = [r for r in ordered if r.get("marketing_spend") is not None and r.get("new_customers") is not None]
    spend, new = sum(r["marketing_spend"] for r in cac_rows), sum(r["new_customers"] for r in cac_rows)
    revenue = sum(r["revenue"] for r in ordered)
    cust_months = sum(r["active_customers"] for r in ordered)
    cac = _div(spend, new) if cac_rows else None
    arpu = _div(revenue, cust_months)                                    # revenue per active customer per period
    with_churn = [r for r in ordered if r.get("churned_customers") is not None]
    churn = _div(sum(r["churned_customers"] for r in with_churn), sum(r["active_customers"] for r in with_churn))
    with_var = [r for r in ordered if r.get("variable_cost") is not None]
    margin = _div(sum(r["revenue"] - r["variable_cost"] for r in with_var), sum(r["revenue"] for r in with_var)) if with_var else None
    ltv = _div(None if arpu is None or margin is None else arpu * margin, churn)
    notes = []
    if cac is None:
        notes.append("CAC needs marketing_spend and new_customers.")
    if churn is None:
        notes.append("LTV needs churned_customers.")
    elif churn == 0:
        notes.append("Churn is zero in the data, so LTV is not defined.")
        ltv = None
    if margin is None:
        notes.append("LTV needs variable_cost (margin based).")
    return {"module": "unit_economics", "available": True, "periodsUsed": len(ordered), "metrics": [
        _m("cac", "Customer acquisition cost", "هزینهٔ جذب مشتری", cac), _m("arpu", "Revenue per active customer per period", "درآمد هر مشتری فعال در دوره", arpu),
        _m("churn_rate", "Churn rate per period", "نرخ ریزش در دوره", churn), _m("contribution_margin", "Contribution margin", "حاشیهٔ مشارکت", margin),
        _m("ltv", "Lifetime value (margin based)", "ارزش طول عمر مشتری", ltv), _m("ltv_to_cac", "LTV : CAC", "نسبت LTV به CAC", _div(ltv, cac), "x"),
        _m("payback_periods", "CAC payback (periods)", "دورهٔ بازگشت CAC", _div(cac, None if arpu is None or margin is None else arpu * margin))], "notes": notes}


def campaign(rows: list[dict]) -> dict:
    by: dict = defaultdict(lambda: defaultdict(float))
    have: dict = defaultdict(set)
    for r in rows:
        for k in ("spend", "impressions", "clicks", "conversions", "revenue"):
            if r.get(k) is not None:
                by[r["channel"]][k] += r[k]
                have[r["channel"]].add(k)
    channels = []
    for ch, t in by.items():
        h = have[ch]
        channels.append({"channel": ch, "spend": t["spend"], "ctrPct": _pct(_div(t["clicks"], t["impressions"])) if {"clicks", "impressions"} <= h else None,
                         "cpc": _r(_div(t["spend"], t["clicks"])) if "clicks" in h else None,
                         "cpm": _r(None if not t["impressions"] else t["spend"] / t["impressions"] * 1000) if "impressions" in h else None,
                         "conversionRatePct": _pct(_div(t["conversions"], t["clicks"])) if {"conversions", "clicks"} <= h else None,
                         "cpa": _r(_div(t["spend"], t["conversions"])) if "conversions" in h else None,
                         "roas": _r(_div(t["revenue"], t["spend"])) if "revenue" in h else None})
    return {"module": "campaign", "available": True, "channels": channels}


def governance(rows: list[dict]) -> dict:
    items = []
    for r in rows:
        lower = str(r.get("direction") or "higher_better").lower() == "lower_better"
        cur, tgt = r.get("current_value"), r["target"]
        if cur is None:
            status = "no_value"
        else:
            ok = cur <= tgt if lower else cur >= tgt
            gap = abs(cur - tgt) / abs(tgt) if tgt else abs(cur - tgt)
            status = "on_track" if ok else "at_risk" if gap <= 0.1 else "off_track"
        items.append({"kpi": r["kpi_name"], "owner": r.get("owner"), "target": tgt, "current": cur, "unit": r.get("unit"), "cadence": r.get("cadence"), "status": status})
    counts: dict = defaultdict(int)
    for i in items:
        counts[i["status"]] += 1
    return {"module": "governance", "available": True, "items": items, "counts": dict(counts)}


def journey(rows: list[dict]) -> dict:
    short = _need("journey", len(rows), 2)
    if short:
        return short
    ordered = sorted(enumerate(rows), key=lambda t: (t[1].get("stage_order") if t[1].get("stage_order") is not None else t[0]))
    stages, first, prev = [], ordered[0][1]["users"], None
    for _, r in ordered:
        stages.append({"stage": r["stage"], "users": r["users"], "stepConversionPct": None if prev is None else _pct(_div(r["users"], prev)),
                       "dropOffPct": None if prev is None else _pct(_div(prev - r["users"], prev)), "fromFirstPct": _pct(_div(r["users"], first))})
        prev = r["users"]
    worst = max((s for s in stages[1:] if s["dropOffPct"] is not None), key=lambda s: s["dropOffPct"], default=None)
    return {"module": "journey", "available": True, "stages": stages, "largestDropOff": worst["stage"] if worst else None}


def voc(rows: list[dict]) -> dict:
    by: dict = defaultdict(list)
    for r in rows:
        by[r["theme"]].append(r)
    themes = []
    for name, rs in by.items():
        weights = [r.get("responses") or 1 for r in rs]
        avg = sum(r["score"] * w for r, w in zip(rs, weights)) / sum(weights)
        top = max(r.get("scale_max") or 5 for r in rs)
        themes.append({"theme": name, "averageScore": round(avg, 8), "scaleMax": top, "scorePct": _pct(avg / top), "responses": sum(r.get("responses") or 0 for r in rs) or None})
    return {"module": "voc", "available": True, "themes": sorted(themes, key=lambda t: t["scorePct"]), "lowestTheme": min(themes, key=lambda t: t["scorePct"])["theme"],
            "note": "Scores are aggregated only; no text is analysed."}


def behavior(rows: list[dict]) -> dict:
    cohorts: dict = defaultdict(dict)
    for r in rows:
        cohorts[r["cohort"]][r["period_offset"]] = r["active_users"]
    out = []
    for name, series in sorted(cohorts.items()):
        base = series.get(0)
        out.append({"cohort": name, "size": base, "retentionPct": {str(k): _pct(_div(v, base)) for k, v in sorted(series.items())} if base else None,
                    "note": None if base else "no period_offset 0 row, so retention cannot be computed"})
    # weighted and unweighted averages, like-for-like changes and eligible-cohort counts come from the ONE cohort engine; the app only displays them
    return {"module": "behavior", "available": True, "cohorts": out, "analysis": _cohort.analyse(rows)}


def compute(module: str, rows: list[dict]) -> dict:
    from .fields import MODULES
    short = _need(module, len(rows), MODULES[module].min_rows)
    if short:
        return short
    if module == "risk":
        return ratios.assess(rows)
    if module == "cashflow":                          # V2 tenth module: its calculations live in their own file (cashflow.py)
        from . import cashflow as _cashflow
        return _cashflow.compute(rows)
    return {"kpi": kpi, "pricing": pricing, "unit_economics": unit_economics, "campaign": campaign, "governance": governance, "journey": journey,
            "voc": voc, "behavior": behavior}[module](rows)
