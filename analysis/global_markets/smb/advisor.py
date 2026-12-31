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
from . import confidence as _confidence
from . import crossvar as _crossvar
from . import ratios as ratios_mod
from . import advisor_components as _components
from .fields import MODULES, ORDER

NOTICE = ("Decision support from the figures you entered. Rule based, no AI service. Estimates are marked and rest on stated assumptions. "
          "Not investment, tax, legal or credit advice; the decision stays with you.")
SEV = {"high": 3, "medium": 2, "low": 1, "info": 0}
ADDS = {"kpi": "growth, margin and target attainment over time and the profit forecast", "risk": "financial health (Altman Z″) and liquidity, margin and debt ratios",
        "campaign": "return on ad spend checked against your margin", "pricing": "unit margin and price against competitors",
        "unit_economics": "customer acquisition cost, lifetime value and payback", "journey": "where customers drop out", "behavior": "retention by cohort",
        "voc": "what customers rate lowest", "governance": "whether your targets are on track",
        "cashflow": "cash position, net cash change, runway and liquidity warnings from real cash flows"}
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


def analyze(datasets: dict, profile: Optional[dict] = None, public: Optional[dict] = None) -> dict:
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
    ry = ratios_mod.latest_year(res.get("risk"))              # newest year (years are newest first)
    zone = z = None
    ratios: dict = {}
    if ry:
        zone, z = (ry.get("altman") or {}).get("zone"), (ry.get("altman") or {}).get("value")
        if _components.Ctx(used, res, profile, None, "smb").sector_text() and _components._FIN_INST.search(_components.Ctx(used, res, profile, None, "smb").sector_text()):
            zone = z = None                                           # distress score models are not applied to banks, insurers and other financial institutions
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
            [{"module": "unit_economics", "metric": "LTV : CAC", "value": ue["ltv_to_cac"]}], ["unit_economics"], "Work on retention or margin, or lower acquisition cost, then re-measure with more periods.", "medium",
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
                ["pricing", "voc"], "Check whether the price premium is justified by value customers see.", "medium", "More than 5% above competitors and a price score under 70%.")
        elif pv < -5 and (not price_theme or price_theme["scorePct"] >= 70) and (p.get("marginPct") or 0) >= 20:
            add(f"price_room_{p['product']}", "low", "opportunity", f"{p['product']} is priced {abs(pv)}% below competitors",
                "There may be room to test a small price rise" + (f"; customers rate price {price_theme['scorePct']}%." if price_theme else ".") + " Elasticity is not known from this data.",
                [{"module": "pricing", "metric": "price vs competitor %", "value": pv}] + ([{"module": "voc", "metric": "price score %", "value": price_theme["scorePct"]}] if price_theme else []),
                ["pricing"] + (["voc"] if price_theme else []), "Test a small price rise on part of your sales and watch volume.", "medium", "More than 5% below competitors with a margin of at least 20%.")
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
                ["journey", "campaign"], f"Look at why people leave at \"{worst['stage']}\" before raising ad spend.", "medium", "Largest step drop-off above 50% and ad spend present.")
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
            [{"module": "voc", "metric": f"{voc_t[0]['theme']} score %", "value": voc_t[0]["scorePct"]}], ["voc"], f"Pick one concrete improvement for \"{voc_t[0]['theme']}\".", "medium", "Score under 70% of the scale.")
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
        add("few_modules", "info", "data", f"Only {len(used)} of {len(ORDER)} modules have data", "Connections between areas can only be checked where both sides have data.", [], list(used), "Add the modules listed under data gaps.", "long")

    findings.sort(key=lambda f: (-SEV[f["severity"]], f["id"]))
    ctx = _Ctx(used, res)
    for f in findings:
        f["evidence"] = [_evidence(e, f["basis"], f.get("rule"), ctx) for e in f["evidence"]]
        f["domain"] = "financial" if f["modules"][0] in FINANCIAL else "operational"
    recs = [{"priority": i + 1, "horizon": f["horizon"], "action": f["action"], "because": f["title"], "severity": f["severity"], "basedOn": f["id"], "modules": f["modules"], "basis": f["basis"],
             "evidence": f["evidence"]} for i, f in enumerate(f_ for f_ in findings if f_["severity"] != "info" or f_["id"] == "few_modules")]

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
    # ---------------------------------------------------------------- scenarios, relationships, summary, plans
    scen = scenarios(datasets, profile, used)
    rels = relationships(res, rows, ctx, metrics, ue, cm, cm_src, breakeven, channels, products)
    fc["assumptions"] = FORECAST_ASSUMPTIONS if fc.get("available") else []
    fc["limitations"] = fc.get("limits") or [fc.get("reason")]
    if len(used) < len(ORDER):                                              # a concrete medium-term step: close the data gaps that block cross-module checks
        for mm in out["modulesMissing"][:3]:
            recs.append({"priority": 0, "horizon": "medium", "action": f"Add {MODULES[mm['module']].en} data: it adds {mm['adds']}.", "because": f"{MODULES[mm['module']].en} has no saved data, so related checks cannot be made",
                         "severity": "info", "basedOn": f"gap_{mm['module']}", "modules": [mm["module"]], "basis": "calculated",
                         "evidence": [_ev(mm["module"], "saved rows", 0, "rows", None, "calculated", "count of saved confirmed rows", "saved data")]})
    best = next((x for x in scen if x["id"] in ("cost_down_5", "price_up_5") and x["headline"]["direction"] == "better"), None)       # ad scenarios show revenue only, never a profit effect
    if best:
        recs.append({"priority": 0, "horizon": "medium", "action": f"Consider testing: {best['title'].lower()}. Simulation only; confirm with a small real test first.", "because": best["headline"]["text"], "severity": "info",
                     "basedOn": f"scenario_{best['id']}", "modules": best["modules"], "basis": "assumption", "evidence": best["evidence"]})
    for i, r in enumerate(recs):
        r["priority"] = i + 1
    plan = {"shortTerm": [r for r in recs if r["horizon"] == "short"], "mediumTerm": [r for r in recs if r["horizon"] == "medium"], "longTerm": [r for r in recs if r["horizon"] == "long"]}
    counts = {k: sum(1 for f in findings if f["severity"] == k) for k in ("high", "medium", "low", "info")}
    quality = _reliability(quality, metrics, findings, used)
    missing_info = [{"module": m["module"], "field": None, "neededFor": m["adds"], "kind": "module"} for m in out["modulesMissing"]]
    for q in quality:
        for lim in q["limitations"]:
            if lim.startswith("no values for: "):
                missing_info.append({"module": q["module"], "field": lim[15:], "neededFor": "fuller analysis of this module", "kind": "field"})
    missing_info += [{"module": None, "field": r["title"], "neededFor": r["statement"], "kind": "relationship"} for r in rels if r["status"] == "cannot_assess"]
    risk_alerts = {"financial": [_alert(f) for f in findings if f["domain"] == "financial" and f["kind"] in ("risk", "conflict") and f["severity"] != "info"],
                   "operational": [_alert(f) for f in findings if f["domain"] == "operational" and f["kind"] in ("risk", "conflict") and f["severity"] != "info"],
                   "cannotAssess": [{"area": r["title"], "text": r["statement"]} for r in rels if r["status"] == "cannot_assess"]}
    out.update({"metrics": metrics, "findings": findings, "recommendations": recs, "plan": plan, "planShortTerm": plan["shortTerm"], "planMedium": plan["mediumTerm"], "planLong": plan["longTerm"],
                "forecast": fc, "cashFlow": cash, "dataQuality": quality, "visuals": vis, "counts": counts, "relationships": rels, "scenarios": scen, "missingInformation": missing_info,
                "keyFindings": [{"id": f["id"], "severity": f["severity"], "text": f["title"], "detail": f["detail"], "basis": f["basis"], "evidence": f["evidence"]} for f in findings if f["severity"] in ("high", "medium")][:8],
                "riskAlerts": risk_alerts, "conflicts": [_alert(f) for f in findings if f["kind"] in ("conflict", "data")],
                "forecasts": {"revenueProfit": fc, "cashFlow": cash, "assumptions": fc["assumptions"], "limitations": fc["limitations"]},
                "overall": {"modules": len(used), "of": len(ORDER), "level": "good" if len(used) >= 7 else "fair" if len(used) >= 4 else "limited"},
                "withheld": [x for x in [({"what": "forecast", "why": fc.get("reason")} if not fc.get("available") else None), {"what": "cash-flow forecast", "why": cash["reason"]}] if x]})
    out["executiveSummary"] = _exec_summary(out, findings, rels, scen)
    v2 = _components.coordinate(used, res, profile, public if public is not None else (profile or {}).get("public"))
    out.update(v2)
    out["relationships"] = rels                                    # old six relationships stay as the coordination relationship list
    out["coordination"]["relationships"] = rels
    out["forecastV2"] = _forecast_v2(datasets, profile)
    es = out["executiveSummary"]
    pr = out["coordination"]["priorities"]
    es["components"] = [{"id": x["id"], "title": x["title"], "status": x["status"], "findings": len(x["findings"])} for x in out["components"]]
    es["topPriorities"] = [{"rank": p["rank"], "title": p["title"], "severity": p["severity"], "why": p["why"]} for p in pr[:3]]
    es["conflictsDetected"] = out["coordination"]["conflictsDetected"]
    es["companyType"] = v2["companyType"]
    es["text"] = es["text"] + f" {sum(1 for x in out['components'] if x['status'] == 'assessed')} of 9 analytical components assessed; {es['conflictsDetected']} conflicting signal pair(s) detected."
    return out


def _forecast_v2(datasets: dict, profile: Optional[dict]):
    """Delegates to forecast.py (agent C2) when it exists; otherwise the 0.3.35 forecast above stays the only one. Never raises."""
    try:
        from . import forecast as _fc
        return _fc.forecast_all({m: d for m, d in (datasets or {}).items() if m in MODULES}, profile or {}, (3, 6, 12))
    except Exception:
        return None


# ------------------------------------------------------------------ evidence, relationships, scenarios, summary (all deterministic, no external call)
FINANCIAL = ("risk", "kpi", "pricing", "unit_economics")
FORECAST_ASSUMPTIONS = ["Monthly revenue follows a straight line fitted to your past months.", "Seasonality, price changes, campaigns and one-off events are not modelled.",
                        "The range is the typical deviation of past months around the line, not a confidence level."]
_UNITS = (("ltv : cac", "x"), ("roas", "x"), ("payback", "periods"), ("zone", ""), ("z″ change", "score"), ("%", "%"), ("ratio", "x"), ("interest_coverage", "x"), ("churn", "ratio"),
          ("contribution margin", "ratio"), ("customers", "count"), ("spend", "money"), ("revenue", "money"), ("costs", "money"), ("cac", "money"))
_CALCS = (("break-even roas", "1 / contribution margin"), ("roas", "attributed revenue / ad spend"), ("ltv : cac", "LTV / CAC; LTV = ARPU x contribution margin / churn"), ("payback", "CAC / (ARPU x contribution margin)"),
          ("implied churn", "1 - average share still active after one period (cohorts)"), ("churn", "customers lost / customers at start, averaged over periods"), ("contribution margin", "(revenue - variable cost) / revenue"),
          ("growth", "(revenue - previous revenue) / previous revenue"), ("margin %", "(revenue - costs) / revenue"), ("target attainment", "revenue / revenue target"), ("altman", "Altman Z″ (screening signal) from balance sheet ratios"),
          ("z″ change", "Z″ latest year - Z″ previous year"), ("current_ratio", "current assets / current liabilities"), ("cash_ratio", "cash / current liabilities"), ("interest_coverage", "operating profit / interest expense"),
          ("equity_ratio", "equity / total assets"), ("price vs competitor", "(own average price - competitor price) / competitor price"), ("score", "average rating / top of scale"), ("drop-off", "1 - users at stage / users at previous stage"),
          ("spend", "sum of saved ad spend"), ("revenue", "as entered"), ("customers", "as entered"))


class _Ctx:
    def __init__(self, used: dict, res: dict):
        self.used, self.res = used, res

    def period(self, mod: str) -> Optional[str]:
        r = self.res.get(mod) or {}
        if r.get("years"):                                            # newest first: the latest is the maximum period, not the last element
            return str(max(r["years"], key=lambda y: str(y.get("period"))).get("period"))
        if r.get("periods"):                                          # oldest first
            return str(r["periods"][-1].get("period"))
        ps = sorted({str(x["period"]) for x in (self.used.get(mod) or {}).get("rows", []) if x.get("period")})
        return ps[-1] if ps else None

    def source(self, mod: str) -> str:
        return "demo" if (self.used.get(mod) or {}).get("source") == "demo" else "saved data"


def _ev(module, metric, value, unit, period, basis, calculation, source) -> dict:
    return {"module": module, "metric": metric, "value": value, "unit": unit, "period": period, "basis": basis, "calculation": calculation, "source": source}


def _evidence(e: dict, basis: str, rule: Optional[str], ctx: _Ctx) -> dict:
    name = str(e["metric"]).lower()
    unit = e.get("unit") or next((u for k, u in _UNITS if k in name), "")
    calc = e.get("calculation") or next((c for k, c in _CALCS if k in name), rule or "as saved")
    b = e.get("basis") or ("estimated" if any(k in name for k in ("ltv", "payback", "implied")) else basis)
    return _ev(e["module"], e["metric"], e["value"], unit, e.get("period") or ctx.period(e["module"]), b, calc, ctx.source(e["module"]) if e["module"] in ctx.used else "saved data")


def _alert(f: dict) -> dict:
    return {"id": f["id"], "severity": f["severity"], "kind": f["kind"], "title": f["title"], "detail": f["detail"], "modules": f["modules"], "basis": f["basis"], "evidence": f["evidence"], "domain": f["domain"]}


def _rel(rid, title, status, assessment, statement, evidence, basis, missing=None) -> dict:
    return {"id": rid, "title": title, "status": status, "assessment": assessment, "statement": statement, "evidence": evidence, "basis": basis, "missing": missing or []}


def _cannot(rid, title, why, missing) -> dict:
    # basis "unavailable": a relationship whose variables are missing is never labelled "calculated"
    return _rel(rid, title, "cannot_assess", None, f"Cannot assess: {why}. This is not a sign of low risk; the data to judge it is missing.", [], "unavailable", missing)


def relationships(res, rows, ctx, metrics, ue, cm, cm_src, breakeven, channels, products) -> list:
    """The six management relationships. Each is either assessed with evidence or reported as 'cannot assess' (never read as zero risk)."""
    out = []
    kp = (res.get("kpi") or {}).get("periods") or []
    k = kp[-1] if kp else None
    S = ctx.source
    # revenue vs profitability
    if k and k.get("marginPct") is not None and k.get("growthPct") is not None:
        mg = [p["marginPct"] for p in kp if p.get("marginPct") is not None]
        prev = mg[-2] if len(mg) >= 2 else None
        squeeze = (k["growthPct"] > 0 and prev is not None and k["marginPct"] < prev)
        txt = f"Revenue changed {k['growthPct']}% in {k['period']} and the profit margin is {k['marginPct']}%" + (f" ({round(k['marginPct'] - prev, 1)} points vs the previous period)" if prev is not None else "") + "."
        out.append(_rel("revenue_profitability", "Revenue and profitability", "assessed", "concern" if squeeze else "ok", txt + (" Growth is not turning into profit." if squeeze else ""),
                        [_ev("kpi", "revenue growth %", k["growthPct"], "%", k["period"], "calculated", "(revenue - previous revenue) / previous revenue", S("kpi")),
                         _ev("kpi", "profit margin %", k["marginPct"], "%", k["period"], "calculated", "(revenue - costs) / revenue", S("kpi"))], "calculated"))
    else:
        out.append(_cannot("revenue_profitability", "Revenue and profitability", "needs KPI data with revenue, costs and at least two periods", ["kpi: revenue, costs, two periods"]))
    # pricing vs margins
    costed = [p for p in products if p.get("marginPct") is not None]
    if costed:
        low = min(costed, key=lambda p: p["marginPct"])
        out.append(_rel("pricing_margins", "Pricing and margins", "assessed", "concern" if low["marginPct"] < 20 else "ok",
                        f"Lowest unit margin: {low['product']} at {low['marginPct']}%" + (f"; company profit margin {k['marginPct']}%" if k and k.get("marginPct") is not None else "") + ".",
                        [_ev("pricing", f"margin % ({low['product']})", low["marginPct"], "%", ctx.period("pricing"), "calculated", "(price - unit cost) / price", S("pricing"))] +
                        ([_ev("kpi", "profit margin %", k["marginPct"], "%", k["period"], "calculated", "(revenue - costs) / revenue", S("kpi"))] if k and k.get("marginPct") is not None else []), "calculated"))
    else:
        out.append(_cannot("pricing_margins", "Pricing and margins", "needs Pricing data with unit costs", ["pricing: unit_cost"]))
    # advertising vs CAC
    rch = [c for c in channels if c.get("roas") is not None]
    if rch and breakeven:
        below = [c for c in rch if c["roas"] < breakeven]
        ev = [_ev("campaign", f"ROAS {c['channel']}", c["roas"], "x", ctx.period("campaign"), "calculated", "attributed revenue / ad spend", S("campaign")) for c in rch]
        ev.append(_ev("campaign", "break-even ROAS", round(breakeven, 4), "x", None, "calculated", f"1 / contribution margin ({cm_src})", S("campaign")))
        if ue.get("cac") is not None:
            ev.append(_ev("unit_economics", "CAC", ue["cac"], "money", None, "calculated", "marketing spend / new customers", S("unit_economics")))
        out.append(_rel("advertising_cac", "Advertising performance and customer acquisition cost", "assessed", "concern" if below else "ok",
                        (f"{len(below)} of {len(rch)} channels are below break-even ROAS {round(breakeven, 2)}x." if below else f"All {len(rch)} channels with revenue are above break-even ROAS {round(breakeven, 2)}x.") +
                        (f" Customer acquisition cost is {round(ue['cac'], 2)}." if ue.get("cac") is not None else " CAC is not available (no unit economics)."), ev, "calculated"))
    else:
        out.append(_cannot("advertising_cac", "Advertising performance and customer acquisition cost", "needs Campaign data with attributed revenue and a contribution margin (Unit economics or Pricing)", ["campaign: revenue per channel", "unit_economics or pricing: costs"]))
    # retention vs LTV
    imp = next((m for m in metrics if m["id"] == "implied_month1_churn"), None)
    if ue.get("ltv") is not None or ue.get("churn_rate") is not None:
        ev = [_ev("unit_economics", n, ue[i], u, None, b, c, S("unit_economics")) for i, n, u, b, c in (("churn_rate", "churn rate", "ratio", "calculated", "customers lost / customers at start"), ("ltv", "LTV", "money", "estimated", "ARPU x contribution margin / churn"), ("ltv_to_cac", "LTV : CAC", "x", "estimated", "LTV / CAC")) if ue.get(i) is not None]
        if imp:
            ev.append(_ev("behavior", "implied churn after 1 period", imp["value"], "ratio", None, "estimated", "1 - average cohort retention after one period", S("behavior")))
        lc = ue.get("ltv_to_cac")
        out.append(_rel("retention_ltv", "Customer retention and lifetime value", "assessed", None if lc is None else "concern" if lc < 3 else "ok",
                        (f"Churn is {round(ue['churn_rate'] * 100, 1)}% per period" if ue.get("churn_rate") is not None else "Churn is not available") + (f"; LTV : CAC is {round(lc, 2)} (estimate)." if lc is not None else "; LTV : CAC cannot be calculated.") +
                        ("" if imp else " Cohort data (Customer Behaviour) is missing, so churn is not cross-checked."), ev, "estimated"))
    else:
        out.append(_cannot("retention_ltv", "Customer retention and lifetime value", "needs Unit economics with customers lost and revenue", ["unit_economics: customers, churn inputs"]))
    # liquidity vs financial risk
    ry = ratios_mod.latest_year(res.get("risk"))
    if ry:
        rr = {r["id"]: r["value"] for r in ry.get("ratios", []) if r.get("available")}
        z = ry.get("altman") or {}
        ev = [_ev("risk", rid, rr[rid], "x", str(ry["period"]), "calculated", dict(_CALCS)[rid], S("risk")) for rid in ("current_ratio", "cash_ratio") if rid in rr]
        if z.get("value") is not None:
            ev.append(_ev("risk", "Altman Z″ zone: " + str(z.get("zone")), z["value"], "score", str(ry["period"]), "calculated", "Altman Z″ (screening signal)", S("risk")))
        if ev:
            weak = rr.get("current_ratio", 9) < 1 or rr.get("cash_ratio", 9) < 0.2 or z.get("zone") in ("grey", "distress")
            out.append(_rel("liquidity_risk", "Liquidity and financial risk", "assessed", "concern" if weak else "ok",
                            (f"Current ratio {round(rr['current_ratio'], 2)}" if "current_ratio" in rr else "Current ratio not available") + (f", cash ratio {round(rr['cash_ratio'], 2)}" if "cash_ratio" in rr else "") +
                            (f"; Altman Z″ zone {z.get('zone')} (screening signal)." if z.get("zone") else "."), ev, "calculated"))
        else:
            out.append(_cannot("liquidity_risk", "Liquidity and financial risk", "the Financial Health rows lack the figures for liquidity ratios", ["risk: current assets, current liabilities, cash"]))
    else:
        out.append(_cannot("liquidity_risk", "Liquidity and financial risk", "needs Financial Health data", ["risk: balance sheet figures"]))
    # objectives vs actual
    g = res.get("governance") or {}
    items = g.get("items") or []
    ev = [_ev("governance", f"{i['kpi']} ({i['status'].replace('_', ' ')})", i["current"], i.get("unit") or "", ctx.period("governance"), "calculated", "current value vs target", S("governance")) for i in items if i.get("current") is not None]
    if k and k.get("targetAttainmentPct") is not None:
        ev.append(_ev("kpi", "target attainment %", k["targetAttainmentPct"], "%", k["period"], "calculated", "revenue / revenue target", S("kpi")))
    if ev:
        bad = [i for i in items if i["status"] == "off_track"]
        under = k is not None and k.get("targetAttainmentPct") is not None and k["targetAttainmentPct"] < 100
        out.append(_rel("objectives_actual", "Management objectives and actual performance", "assessed", "concern" if bad or under else "ok",
                        (f"{len(bad)} of {len(items)} governance KPIs are off track." if items else "No governance KPIs saved.") + (f" Revenue is {k['targetAttainmentPct']}% of target in {k['period']}." if k and k.get("targetAttainmentPct") is not None else ""), ev, "calculated"))
    else:
        out.append(_cannot("objectives_actual", "Management objectives and actual performance", "needs Governance KPIs with targets or a KPI revenue target", ["governance: target and current values", "kpi: revenue_target"]))
    # relationships BETWEEN variables (revenue vs cost growth, profit vs cash flow, debt vs investment, liquidity vs capex, retention vs acquisition, retained earnings, short vs long term)
    used = ctx.used
    out.extend(_crossvar.relationships(_crossvar.from_internal((used.get("risk") or {}).get("rows") or [], (used.get("cashflow") or {}).get("rows") or []),
                                       unit_economics=(used.get("unit_economics") or {}).get("rows"), cohort=(res.get("behavior") or {}).get("analysis"), source=S("risk")))
    return out


_SCEN = (("price_up_5", "Price +5%", {"priceChangePct": 5.0}), ("price_down_5", "Price -5%", {"priceChangePct": -5.0}), ("cost_down_5", "Costs -5%", {"costChangePct": -5.0}),
         ("ads_up_10", "Ad budget +10%", {"adBudgetChangePct": 10.0}), ("ads_down_10", "Ad budget -10%", {"adBudgetChangePct": -10.0}))
_HEAD_METRIC = {"price_up_5": "Revenue minus entered costs", "price_down_5": "Revenue minus entered costs", "cost_down_5": "Revenue minus entered costs"}


def scenarios(datasets: dict, profile: Optional[dict], used: dict) -> list:
    """A few evidence based what-ifs from the existing scenario engine (copies only, nothing saved). Only those whose inputs exist."""
    from . import scenario as _sc
    out = []
    for sid, title, ch in _SCEN:
        need = "campaign" if "adBudgetChangePct" in ch else ("kpi" if "costChangePct" in ch else None)
        if need and need not in used:
            continue
        if not need and not ({"kpi", "pricing"} & set(used)):
            continue
        try:
            r = _sc.simulate(datasets, profile, ch)
        except _sc.ScenarioRefused:
            continue
        delta = [d for d in r["delta"] if d["change"] is not None]
        if not delta:
            continue
        pick = next((d for d in delta if d["metric"] == _HEAD_METRIC.get(sid)), None) or next((d for d in delta if d["direction"] in ("better", "worse")), delta[0])
        cur = r.get("currency") or ""
        src = "demo" if r["sample"] else "saved data"
        txt = f"{pick['metric']}: {pick['baseline']:,.0f} -> {pick['scenario']:,.0f} {pick['unit'] if pick['unit'] != 'currency' else cur}".replace(",", " ").strip()
        ev = [_ev(d["module"], d["metric"], d["scenario"], "money" if d["unit"] in ("currency", cur) else d["unit"], None, "assumption", f"saved value {d['baseline']} with the stated change applied", src) for d in delta[:4]]
        out.append({"id": sid, "title": title, "label": _sc.LABEL, "simulation": True, "saved": False, "basis": "assumption", "changes": r["changes"], "modules": sorted({d["module"] for d in delta}),
                    "headline": {"text": txt, "metric": pick["metric"], "direction": pick["direction"], "change": pick["change"]}, "delta": delta, "assumptions": r["assumptions"],
                    "unavailable": r["unavailable"], "evidence": ev, "sample": r["sample"], "unchanged": r["unchanged"]})
    return out


def _reliability(quality: list, metrics: list, findings: list, used: dict) -> list:
    """Per module reliability: the SAME three labels and the SAME rule as the module insight (``confidence.assess``): input completeness, source reliability and
    analytical confidence, plus the share of calculated, estimated and assumption based statements. No confidence percentage."""
    snapshot_modules = ("pricing", "governance", "journey", "voc")
    for q in quality:
        m = q["module"]
        d = used.get(m) or {}
        rows = d.get("rows") or []
        st = [x["basis"] for x in metrics if x["module"] == m] + [e["basis"] for f in findings for e in f["evidence"] if e["module"] == m]
        n = len(st)
        q["shares"] = {b: round(100 * st.count(b) / n, 1) for b in ("calculated", "estimated", "assumption")} if n else None
        opt = [c.name for c in MODULES[m].columns if not c.required]
        fill = (sum(1 for r in rows for c in opt if r.get(c) not in (None, "")) / (len(opt) * len(rows))) if opt and rows else None
        n_obs = len(rows) if m in snapshot_modules else len({str(r.get("cohort")) for r in rows}) if m == "behavior" else len(q["periods"]) or len(rows)
        est_share = (st.count("estimated") + st.count("assumption")) / n if n else None
        a = _confidence.assess(n_obs=n_obs, snapshot=m in snapshot_modules, fill=fill, est_share=est_share, missing_items=sum(1 for c in opt if not any(r.get(c) not in (None, "") for r in rows)),
                               source=d.get("source"), sample=d.get("source") == "demo")
        q["reliability"] = {"level": {"high": "good", "moderate": "fair"}.get(a["confidence"], "low"), "dimensions": a["dimensions"],
                            "periods": len(q["periods"]), "completenessPct": q["completenessPct"], "statements": n,
                            "basis": "three separate labels (input completeness, source reliability, analytical support); not a statistical confidence"}
    return quality


def _exec_summary(out: dict, findings: list, rels: list, scen: list) -> dict:
    hi = [f for f in findings if f["severity"] == "high"]
    me = [f for f in findings if f["severity"] == "medium"]
    pts = [{"text": f["title"], "severity": f["severity"], "basis": f["basis"], "evidence": f["evidence"]} for f in (hi + me)[:4]]
    ok = [r for r in rels if r["status"] == "assessed" and r["assessment"] == "ok"]
    pos = [{"text": r["statement"], "basis": r["basis"], "evidence": r["evidence"]} for r in ok[:2]]
    na = [r["title"] for r in rels if r["status"] == "cannot_assess"]
    level = "attention needed" if hi else "some points to watch" if me else "no high or medium flags from the rules"
    head = f"{out['overall']['modules']} of {len(ORDER)} modules analysed: {level} ({len(hi)} high, {len(me)} medium)."
    if out.get("sample"):
        head = "SAMPLE DATA (fictional). " + head
    return {"headline": head, "basis": "calculated", "attention": pts, "positive": pos, "cannotAssess": na,
            "scenarioNote": f"{len(scen)} simulation(s) available; they are not forecasts and nothing is saved." if scen else "No simulation is possible with the saved inputs.",
            "text": head + (" Cannot assess: " + ", ".join(na) + "." if na else "")}
