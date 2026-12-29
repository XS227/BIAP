"""BIAP Business Advisor: one integrated reading of the nine My Company modules.

Rule based and deterministic. No AI service, no network call, no fitted model beyond a straight-line trend. Every number comes from the user's saved rows or
from the module calculators (formulas unchanged). The advisor never changes a formula or threshold of those calculators.

Principles
* Calculated vs estimated: a metric is ``calculated`` when it is a direct formula on the user's figures, ``estimated`` when it rests on an assumption
  (LTV, LTV:CAC, payback, forecasts, implied churn).
* No made-up confidence: estimates carry a data-adequacy level (very limited / limited / fair / good, from the number of periods) and the assumptions;
  forecasts carry a range from the past variation and are withheld when the data is too thin.
* Missing is never zero. A rule that lacks an input is skipped and reported under data gaps.
* Cross-module checks use management rules of thumb (listed in the finding as ``rule``); they are prompts for a closer look, not conclusions.
* Sample (demo) data is never mixed with real data.
"""
from __future__ import annotations

import math
import re
from typing import Optional

from . import modules
from .fields import MODULES, ORDER

NOTICE = ("Decision support from the figures you entered. Rule based, no AI service. Estimates are marked and rest on stated assumptions. "
          "Not investment, tax, legal or credit advice; the decision stays with you.")
SEV = {"high": 3, "medium": 2, "low": 1, "info": 0}
ADDS = {"kpi": "growth, margin and target attainment over time and the profit forecast", "risk": "financial health (Altman Z″) and liquidity, margin and debt ratios",
        "campaign": "return on ad spend checked against your margin", "pricing": "unit margin and price against competitors",
        "unit_economics": "customer acquisition cost, lifetime value and payback", "journey": "where customers drop out", "behavior": "retention by cohort",
        "voc": "what customers rate lowest", "governance": "whether your targets are on track"}
_PERIOD_M = re.compile(r"^\d{4}-\d{2}$")


def _f(x) -> Optional[float]:
    try:
        return None if x is None else float(x)
    except (TypeError, ValueError):
        return None


def _adequacy(periods: int) -> dict:
    level = "very limited" if periods < 3 else "limited" if periods < 6 else "fair" if periods < 12 else "good"
    return {"level": level, "periods": periods, "basis": "number of periods in your data (not a statistical confidence)"}


def _metric(mid, module, name, value, unit, basis, **extra) -> dict:
    return {"id": mid, "module": module, "name": name, "value": None if value is None else round(float(value), 4), "unit": unit, "basis": basis, **extra}


def _months(periods: list) -> Optional[list]:
    """Consecutive monthly periods or None."""
    if not periods or not all(_PERIOD_M.match(str(p)) for p in periods):
        return None
    idx = [int(p[:4]) * 12 + int(p[5:7]) - 1 for p in periods]
    return idx if all(b - a == 1 for a, b in zip(idx, idx[1:])) else None


def _label(idx: int) -> str:
    return f"{idx // 12}-{idx % 12 + 1:02d}"


def forecast(kpi_rows: list) -> dict:
    """Straight-line trend of monthly revenue (and revenue minus costs) for 3 months, only with at least 6 consecutive months. The range is the typical
    deviation of the past months around the line: it is not a confidence level. Withheld otherwise."""
    rows = sorted([r for r in kpi_rows if r.get("period") is not None], key=lambda r: str(r["period"]))
    why = None
    idx = _months([str(r["period"]) for r in rows])
    if len(rows) < 6:
        why = f"A forecast needs at least 6 consecutive months of KPI data; you have {len(rows)}."
    elif idx is None:
        why = "A forecast needs consecutive monthly periods (YYYY-MM) without gaps."
    elif any(_f(r.get("revenue")) is None for r in rows):
        why = "A forecast needs revenue in every month."
    if why:
        return {"available": False, "reason": why}

    def fit(ys):
        n = len(ys)
        xs = list(range(n))
        mx, my = sum(xs) / n, sum(ys) / n
        sxx = sum((x - mx) ** 2 for x in xs)
        slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
        icpt = my - slope * mx
        sse = sum((y - (icpt + slope * x)) ** 2 for x, y in zip(xs, ys))
        sd = math.sqrt(sse / (n - 2)) if n > 2 else 0.0
        sst = sum((y - my) ** 2 for y in ys)
        out = []
        for h in (1, 2, 3):
            v = icpt + slope * (n - 1 + h)
            out.append({"period": _label(idx[-1] + h), "value": round(v, 2), "low": round(v - sd, 2), "high": round(v + sd, 2)})
        return {"slope": round(slope, 2), "spread": round(sd, 2), "r2": round(1 - sse / sst, 3) if sst > 0 else None, "points": out}

    rev = [float(r["revenue"]) for r in rows]
    res = {"available": True, "method": "straight-line trend over your monthly figures", "months": len(rows), "history": [{"period": str(r["period"]), "revenue": float(r["revenue"]),
           "profit": None if _f(r.get("costs")) is None else float(r["revenue"]) - float(r["costs"])} for r in rows],
           "revenue": fit(rev), "adequacy": _adequacy(len(rows)), "basis": "estimated",
           "limits": ["Assumes the recent trend continues; seasonality, prices, campaigns and one-off events are not modelled.",
                      "The range is the typical deviation of past months around the line, not a confidence level."]}
    if all(_f(r.get("costs")) is not None for r in rows):
        res["profit"] = fit([float(r["revenue"]) - float(r["costs"]) for r in rows])
    return res


def analyze(datasets: dict, profile: Optional[dict] = None) -> dict:
    usable = {m: d for m, d in (datasets or {}).items() if m in MODULES and d.get("confirmed") and d.get("rows")}
    real = {m: d for m, d in usable.items() if d.get("source") != "demo"}
    sample = bool(usable) and not real
    used = usable if sample else real
    excluded = [m for m in usable if m not in used]
    cur = (profile or {}).get("currency")
    out: dict = {"available": bool(used), "sample": sample, "notice": NOTICE, "currency": cur, "modulesUsed": [m for m in ORDER if m in used],
                 "modulesExcluded": [{"module": m, "reason": "sample data is never mixed with real data"} for m in excluded],
                 "modulesMissing": [{"module": m, "adds": ADDS[m]} for m in ORDER if m not in used]}
    if not used:
        out["reason"] = "needs_data"
        return out
    res = {m: modules.compute(m, d["rows"]) for m, d in used.items()}
    res = {m: r for m, r in res.items() if r.get("available") is not False}
    rows = {m: d["rows"] for m, d in used.items()}
    metrics: list = []
    findings: list = []

    def add(fid, sev, kind, title, detail, evidence, mods, action, horizon, rule=None, basis="calculated"):
        findings.append({"id": fid, "severity": sev, "kind": kind, "title": title, "detail": detail, "evidence": evidence, "modules": mods, "action": action,
                         "horizon": horizon, "basis": basis, **({"rule": rule} if rule else {})})

    # ---------------------------------------------------------------- facts
    kpi_p = (res.get("kpi") or {}).get("periods") or []
    last_kpi = kpi_p[-1] if kpi_p else None
    if last_kpi:
        for key, nm, unit in (("marginPct", "Profit margin (latest period)", "%"), ("growthPct", "Revenue growth (latest period)", "%"), ("targetAttainmentPct", "Target attainment (latest period)", "%")):
            if last_kpi.get(key) is not None:
                metrics.append(_metric(f"kpi_{key}", "kpi", nm, last_kpi[key], unit, "calculated", period=last_kpi["period"]))
    risk_years = (res.get("risk") or {}).get("years") or []
    ry = risk_years[-1] if risk_years else None
    zone = z = None
    ratios: dict = {}
    if ry:
        zone, z = (ry.get("altman") or {}).get("zone"), (ry.get("altman") or {}).get("value")
        ratios = {r["id"]: r["value"] for r in ry.get("ratios", []) if r.get("available")}
        if z is not None:
            metrics.append(_metric("altman_z2", "risk", f"Altman Z″ {ry['period']} (screening signal)", z, "", "calculated", zone=zone))
        for rid, nm, unit in (("current_ratio", "Current ratio", "x"), ("cash_ratio", "Cash ratio", "x"), ("equity_ratio", "Equity ratio", "ratio"), ("interest_coverage", "Interest coverage", "x")):
            if rid in ratios:
                metrics.append(_metric(rid, "risk", f"{nm} {ry['period']}", ratios[rid], unit, "calculated"))
    ue = {m_["id"]: m_["value"] for m_ in (res.get("unit_economics") or {}).get("metrics", [])}
    ue_periods = (res.get("unit_economics") or {}).get("periodsUsed", 0)
    adq = _adequacy(ue_periods)
    if ue:
        for mid, nm, unit, basis in (("cac", "Customer acquisition cost (CAC)", "money", "calculated"), ("arpu", "Revenue per active customer per period (ARPU)", "money", "calculated"),
                                     ("churn_rate", "Churn rate per period", "ratio", "calculated"), ("contribution_margin", "Contribution margin", "ratio", "calculated"),
                                     ("ltv", "Lifetime value (LTV)", "money", "estimated"), ("ltv_to_cac", "LTV : CAC", "x", "estimated"), ("payback_periods", "CAC payback (periods)", "periods", "estimated")):
            if ue.get(mid) is not None:
                extra = {"adequacy": adq, "assumptions": ["Churn and margin stay at the average of your periods.", "Revenue per customer stays constant."]} if basis == "estimated" else {}
                metrics.append(_metric(mid, "unit_economics", nm, ue[mid], unit, basis, **extra))
    channels = (res.get("campaign") or {}).get("channels") or []
    products = (res.get("pricing") or {}).get("products") or []
    # contribution margin for break-even ROAS: unit economics first, then pricing (revenue weighted); the KPI margin includes all costs and is not used
    cm, cm_src = ue.get("contribution_margin"), "Unit economics"
    if cm is None:
        costed = [p for p in products if p.get("marginPct") is not None and p.get("revenue")]
        if costed:
            cm, cm_src = sum(p["marginPct"] / 100 * p["revenue"] for p in costed) / sum(p["revenue"] for p in costed), "Pricing"
    breakeven = (1 / cm) if cm and cm > 0 else None
    if breakeven:
        metrics.append(_metric("breakeven_roas", "campaign", "Break-even ROAS (1 / contribution margin)", breakeven, "x", "calculated", source=cm_src))
    for c in channels:
        if c.get("roas") is not None:
            metrics.append(_metric(f"roas_{c['channel']}", "campaign", f"ROAS {c['channel']} (attributed revenue / spend)", c["roas"], "x", "calculated"))

    # ---------------------------------------------------------------- findings
    # 1 growth vs financial health
    if last_kpi and (last_kpi.get("growthPct") or 0) > 0 and ry:
        trend = (res["risk"].get("trend") or {}).get("zChange")
        if zone in ("grey", "distress") or (trend is not None and trend < 0):
            add("growth_vs_health", "high" if zone == "distress" else "medium", "conflict", "Revenue is growing while financial health is weak or weakening",
                "Growth that is not matched by financial strength can raise risk (more stock, receivables and spending before cash arrives).",
                [{"module": "kpi", "metric": "growth %", "value": last_kpi["growthPct"]}, {"module": "risk", "metric": "Altman Z″ zone", "value": zone}, {"module": "risk", "metric": "Z″ change", "value": trend}],
                ["kpi", "risk"], "Check how growth is financed and whether margins and payment terms support it before pushing growth further.", "short",
                "Growth above 0 together with a grey or distress zone or a falling Z″ (screening signal, not a verdict).")
    # 2 liquidity / leverage
    if ry:
        weak = []
        if ratios.get("current_ratio") is not None and ratios["current_ratio"] < 1:
            weak.append(("current_ratio", ratios["current_ratio"], "below 1: short-term debts exceed short-term assets", "high"))
        if ratios.get("cash_ratio") is not None and ratios["cash_ratio"] < 0.2:
            weak.append(("cash_ratio", ratios["cash_ratio"], "below 0.2: little cash against short-term debts", "medium"))
        if ratios.get("interest_coverage") is not None and ratios["interest_coverage"] < 2:
            weak.append(("interest_coverage", ratios["interest_coverage"], "below 2: operating profit covers interest thinly", "medium"))
        if ratios.get("equity_ratio") is not None and ratios["equity_ratio"] < 0.2:
            weak.append(("equity_ratio", ratios["equity_ratio"], "below 20%: little equity buffer", "medium"))
        for rid, v, why, sev in weak:
            add(f"liquidity_{rid}", sev, "risk", f"{rid.replace('_', ' ').capitalize()} is low ({round(v, 2)})", why.capitalize() + ".",
                [{"module": "risk", "metric": rid, "value": v}], ["risk"], "Review payment terms, short-term financing and cash planning with your accountant or bank.", "short",
                "Common management thresholds: current ratio 1, cash ratio 0.2, interest cover 2, equity ratio 20%.")
    # 3 ads vs margin
    if breakeven:
        for c in channels:
            r = c.get("roas")
            if r is None:
                continue
            if r < breakeven:
                add(f"roas_below_{c['channel']}", "high", "conflict", f"{c['channel']}: ROAS {round(r, 2)}× is below break-even {round(breakeven, 2)}×",
                    "Attributed revenue does not cover the variable costs of what the ads sold (spend is not covered by the contribution margin).",
                    [{"module": "campaign", "metric": "ROAS", "value": r}, {"module": "campaign", "metric": "break-even ROAS", "value": round(breakeven, 4)}, {"module": cm_src.lower().replace(" ", "_"), "metric": "contribution margin", "value": round(cm, 4)}],
                    ["campaign", "unit_economics" if cm_src == "Unit economics" else "pricing"], f"Review or pause {c['channel']} spend, or improve targeting and the offer.", "short",
                    "Break-even ROAS = 1 / contribution margin; attributed revenue is taken as reported.")
            elif r < breakeven * 1.25:
                add(f"roas_thin_{c['channel']}", "low", "risk", f"{c['channel']}: thin cushion over break-even ROAS ({round(r, 2)}× vs {round(breakeven, 2)}×)", "A small fall in results would make this channel unprofitable.",
                    [{"module": "campaign", "metric": "ROAS", "value": r}, {"module": "campaign", "metric": "break-even ROAS", "value": round(breakeven, 4)}], ["campaign"], "Watch this channel monthly before raising its budget.", "short",
                    "ROAS less than 25% above break-even.")
    # 4 LTV / CAC / payback
    if ue.get("ltv_to_cac") is not None and ue["ltv_to_cac"] < 3:
        add("ltv_cac_low", "high" if ue["ltv_to_cac"] < 1 else "medium", "risk", f"LTV : CAC is {round(ue['ltv_to_cac'], 2)} (estimate)", "Each new customer is expected to return little more than it costs to win.",
            [{"module": "unit_economics", "metric": "LTV : CAC", "value": ue["ltv_to_cac"]}], ["unit_economics"], "Work on retention or margin, or lower acquisition cost, then re-measure with more periods.", "long",
            "A ratio under 3 is a common warning level for small businesses; the estimate itself rests on average churn and margin.", "estimated")
    if ue.get("payback_periods") is not None and ue["payback_periods"] > 12:
        add("payback_long", "medium", "risk", f"CAC payback is {round(ue['payback_periods'], 1)} periods (estimate)", "A long payback ties up cash.", [{"module": "unit_economics", "metric": "payback periods", "value": ue["payback_periods"]}],
            ["unit_economics"], "Test cheaper acquisition channels or faster payment.", "long", "More than 12 periods.", "estimated")
    # 5 pricing
    for p in products:
        mp = p.get("marginPct")
        if mp is not None and mp < 20:
            add(f"thin_margin_{p['product']}", "high" if mp < 0 else "medium", "risk", f"{p['product']}: unit margin is {mp}%", "A thin margin leaves little room for discounts, ads or cost increases.",
                [{"module": "pricing", "metric": "margin %", "value": mp}], ["pricing"], f"Review the price or the unit cost of {p['product']}.", "short", "Unit margin under 20%.")
    voc_t = (res.get("voc") or {}).get("themes") or []
    price_theme = next((t for t in voc_t if re.search(r"pric|pris|hinta|hind", str(t["theme"]), re.I)), None)
    for p in products:
        pv = p.get("priceVsCompetitorPct")
        if pv is None:
            continue
        if pv > 5 and price_theme and price_theme["scorePct"] < 70:
            add(f"price_vs_voc_{p['product']}", "medium", "conflict", f"{p['product']} is priced {pv}% above competitors and customers rate price low ({price_theme['scorePct']}%)",
                "Price position and customer feedback point the same way: price may be a barrier.", [{"module": "pricing", "metric": "price vs competitor %", "value": pv}, {"module": "voc", "metric": "price score %", "value": price_theme["scorePct"]}],
                ["pricing", "voc"], "Check whether the price premium is justified by value customers see.", "long", "More than 5% above competitors and a price score under 70%.")
        elif pv < -5 and (not price_theme or price_theme["scorePct"] >= 70) and (p.get("marginPct") or 0) >= 20:
            add(f"price_room_{p['product']}", "low", "opportunity", f"{p['product']} is priced {abs(pv)}% below competitors",
                "There may be room to test a small price rise" + (f"; customers rate price {price_theme['scorePct']}%." if price_theme else ".") + " Elasticity is not known from this data.",
                [{"module": "pricing", "metric": "price vs competitor %", "value": pv}] + ([{"module": "voc", "metric": "price score %", "value": price_theme["scorePct"]}] if price_theme else []),
                ["pricing"] + (["voc"] if price_theme else []), "Test a small price rise on part of your sales and watch volume.", "long", "More than 5% below competitors with a margin of at least 20%.")
    # 6 retention vs churn
    coh = (res.get("behavior") or {}).get("cohorts") or []
    r1 = [c["retentionPct"].get("1") for c in coh if c.get("retentionPct") and c["retentionPct"].get("1") is not None]
    if r1 and ue.get("churn_rate") is not None:
        implied = 1 - (sum(r1) / len(r1)) / 100
        metrics.append(_metric("implied_month1_churn", "behavior", "Churn implied by cohorts after one period", implied, "ratio", "estimated", adequacy=_adequacy(len(r1)),
                               assumptions=["Cohort offsets and unit-economics periods are both months."]))
        if abs(implied - ue["churn_rate"]) > 0.10:
            add("retention_vs_churn", "medium", "conflict", f"Cohorts lose {round(implied * 100)}% after one period, but unit economics shows {round(ue['churn_rate'] * 100, 1)}% churn",
                "The two measures disagree. They may measure different things (new customers vs all active customers) or one dataset may be incomplete. LTV depends on the churn figure.",
                [{"module": "behavior", "metric": "implied churn after 1 period", "value": round(implied, 4)}, {"module": "unit_economics", "metric": "churn rate", "value": ue["churn_rate"]}],
                ["behavior", "unit_economics"], "Align the definitions and check both datasets; treat LTV as unreliable until they agree.", "short", "Difference above 10 percentage points.", "estimated")
    # 7 journey
    j = res.get("journey") or {}
    if j.get("stages"):
        drops = [s for s in j["stages"][1:] if s.get("dropOffPct") is not None]
        worst = max(drops, key=lambda s: s["dropOffPct"], default=None)
        spend = sum(c.get("spend") or 0 for c in channels)
        if worst and worst["dropOffPct"] > 50 and spend > 0:
            add("journey_dropoff", "medium", "risk", f"{worst['dropOffPct']}% of customers are lost at \"{worst['stage']}\" while you spend on ads",
                "Money spent bringing people in is partly lost at this step.", [{"module": "journey", "metric": f"drop-off at {worst['stage']} %", "value": worst["dropOffPct"]}, {"module": "campaign", "metric": "spend", "value": spend}],
                ["journey", "campaign"], f"Look at why people leave at \"{worst['stage']}\" before raising ad spend.", "short", "Largest step drop-off above 50% and ad spend present.")
    # 8 governance
    g = res.get("governance") or {}
    bad = [i for i in g.get("items", []) if i["status"] == "off_track"]
    if bad:
        add("governance_off", "high" if len(bad) * 2 >= len(g["items"]) else "medium", "risk", f"{len(bad)} of {len(g['items'])} tracked KPIs are off track",
            ", ".join(i["kpi"] for i in bad) + ".", [{"module": "governance", "metric": i["kpi"], "value": i["current"]} for i in bad], ["governance"], "Agree owners and a recovery step for each off-track KPI.", "short",
            "Status comes from the module (target vs current value).")
    # 9 target attainment / margin trend
    if last_kpi and last_kpi.get("targetAttainmentPct") is not None and last_kpi["targetAttainmentPct"] < 100:
        add("kpi_below_target", "medium", "risk", f"Revenue is {last_kpi['targetAttainmentPct']}% of target in {last_kpi['period']}", "The latest period is below its revenue target.",
            [{"module": "kpi", "metric": "target attainment %", "value": last_kpi["targetAttainmentPct"]}], ["kpi"], "Find the main gap to target and decide whether to act on sales or revise the target.", "short")
    mgs = [p["marginPct"] for p in kpi_p if p.get("marginPct") is not None]
    if len(mgs) >= 3 and mgs[-1] < mgs[-2] < mgs[-3]:
        add("margin_falling", "medium", "risk", "Profit margin fell in each of the last 3 periods", f"{mgs[-3]}% → {mgs[-2]}% → {mgs[-1]}%.", [{"module": "kpi", "metric": "margin %", "value": mgs[-1]}],
            ["kpi"], "Check which costs grew faster than revenue.", "short", "Three consecutive falls.")
    # 10 VOC
    if voc_t and voc_t[0]["scorePct"] < 70:
        add("voc_low", "medium", "risk", f"Customers rate \"{voc_t[0]['theme']}\" lowest ({voc_t[0]['scorePct']}%)", "The lowest rated theme is the most visible weakness in customer feedback.",
            [{"module": "voc", "metric": f"{voc_t[0]['theme']} score %", "value": voc_t[0]["scorePct"]}], ["voc"], f"Pick one concrete improvement for \"{voc_t[0]['theme']}\".", "short", "Score under 70% of the scale.")
    # 11 data consistency between modules (same period)
    if "kpi" in rows and "unit_economics" in rows:
        kr = {str(r["period"]): r for r in rows["kpi"]}
        for r in rows["unit_economics"]:
            k = kr.get(str(r["period"]))
            if not k:
                continue
            a, b = _f(k.get("revenue")), _f(r.get("revenue"))
            if a and b is not None and abs(a - b) / a > 0.01:
                add(f"revenue_mismatch_{r['period']}", "high", "data", f"Revenue for {r['period']} differs between KPI ({a:,.0f}) and unit economics ({b:,.0f})".replace(",", " "),
                    "The same period should carry the same revenue (same definition). Results that use revenue may be inconsistent.", [{"module": "kpi", "metric": "revenue", "value": a}, {"module": "unit_economics", "metric": "revenue", "value": b}],
                    ["kpi", "unit_economics"], "Correct the figure or note why the definitions differ.", "short", "Difference above 1% in the same period.")
            ca, cb = _f(k.get("customers")), _f(r.get("active_customers"))
            if ca and cb is not None and abs(ca - cb) / ca > 0.05:
                add(f"customers_mismatch_{r['period']}", "low", "data", f"Customers for {r['period']}: KPI {ca:g} vs unit economics {cb:g}", "Different definitions of a customer may explain this.",
                    [{"module": "kpi", "metric": "customers", "value": ca}, {"module": "unit_economics", "metric": "active customers", "value": cb}], ["kpi", "unit_economics"], "Use one definition of an active customer.", "short", "Difference above 5%.")
    # 12 sparse data
    if len(used) < 5:
        add("few_modules", "info", "data", f"Only {len(used)} of 9 modules have data", "Connections between areas can only be checked where both sides have data.", [], list(used), "Add the modules listed under data gaps.", "long")

    findings.sort(key=lambda f: (-SEV[f["severity"]], f["id"]))
    recs = [{"priority": i + 1, "horizon": f["horizon"], "action": f["action"], "because": f["title"], "severity": f["severity"], "basedOn": f["id"], "modules": f["modules"], "basis": f["basis"]}
            for i, f in enumerate(f_ for f_ in findings if f_["severity"] != "info" or f_["id"] == "few_modules")]
    plan = {"shortTerm": [r for r in recs if r["horizon"] == "short"], "longTerm": [r for r in recs if r["horizon"] == "long"]}

    # ---------------------------------------------------------------- forecast, data quality, visuals
    fc = forecast(rows["kpi"]) if "kpi" in rows else {"available": False, "reason": "Needs KPI data (at least 6 consecutive months)."}
    cash = {"available": False, "reason": "A cash-flow forecast needs monthly cash in and out, which My Company does not collect. A revenue and profit forecast is given instead when the KPI data allows it."}
    quality = []
    for m in ORDER:
        if m not in used:
            continue
        d, cols = used[m], [c.name for c in MODULES[m].columns]
        cells = len(d["rows"]) * len(cols)
        filled = sum(1 for r in d["rows"] for c in cols if r.get(c) not in (None, ""))
        lim = []
        if len(d["rows"]) < MODULES[m].min_rows:
            lim.append("fewer rows than the minimum")
        periods = sorted({str(r["period"]) for r in d["rows"] if r.get("period")})
        if m in ("kpi", "unit_economics", "risk") and len(periods) < 3:
            lim.append(f"only {len(periods)} period(s): trends are weak")
        missing_opt = [c.name for c in MODULES[m].columns if not c.required and not any(r.get(c.name) not in (None, "") for r in d["rows"])]
        if missing_opt:
            lim.append("no values for: " + ", ".join(missing_opt))
        quality.append({"module": m, "rows": len(d["rows"]), "periods": periods, "completenessPct": round(100 * filled / cells, 1) if cells else None, "source": d.get("source"),
                        "savedAt": d.get("savedAt"), "limitations": lim})
    vis = []
    pick = {"kpi": ("kpi-rcp", "Revenue, costs and profit are compared side by side in each period: grouped bars."), "risk": ("risk-zyear", "One score per year against fixed zone thresholds: bars with the zone."),
            "campaign": ("camp-roas", "One ratio compared across channels: horizontal bars."), "pricing": ("price-margin", "One percentage compared across products: horizontal bars."),
            "unit_economics": ("ue-rev", "Revenue against marketing spend per period: grouped bars."), "journey": ("journey-funnel", "Sequential steps where each is part of the one before: funnel."),
            "behavior": ("beh-heat", "Cohort by period matrix of percentages: heat map."), "voc": ("voc-score", "Scores compared across themes: horizontal bars."), "governance": ("gov-att", "Progress to target per KPI: horizontal bars.")}
    for m in ORDER:
        if m in res and m in pick:
            vis.append({"module": m, "chartId": pick[m][0], "why": pick[m][1]})
    if fc.get("available"):
        vis.append({"module": "kpi", "chartId": "advisor-forecast", "why": "A trend over time with a projected stretch and its range: line chart (history, forecast, range)."})
    elif "kpi" in rows and len(rows["kpi"]) >= 2:
        vis.append({"module": "kpi", "chartId": "kpi-growth", "why": "Change over time between periods: line chart."})
    # ranking summary
    counts = {k: sum(1 for f in findings if f["severity"] == k) for k in ("high", "medium", "low", "info")}
    out.update({"metrics": metrics, "findings": findings, "recommendations": recs, "plan": plan, "forecast": fc, "cashFlow": cash, "dataQuality": quality, "visuals": vis, "counts": counts,
                "overall": {"modules": len(used), "of": 9, "level": "good" if len(used) >= 7 else "fair" if len(used) >= 4 else "limited"},
                "withheld": [x for x in [({"what": "forecast", "why": fc.get("reason")} if not fc.get("available") else None), {"what": "cash-flow forecast", "why": cash["reason"]}] if x]})
    return out
