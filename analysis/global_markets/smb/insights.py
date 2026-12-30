"""Management Intelligence layer: one deterministic management reading per My Company module.

Every sentence is produced by a fixed rule from (a) the user's saved rows and (b) the existing module calculators (their formulas and thresholds are not
changed here). No AI service, no network call, no fitted model. Rules:

* Nothing without data behind it: a text exists only when the figure it states exists. Missing is never zero and never estimated; it is listed under
  ``missingInformation`` (inputs a computed figure is blocked on) or ``improve`` (optional columns no saved row has).
* ``basis`` is ``calculated`` (direct formula on the entered figures) or ``estimated`` (rests on assumptions: LTV, LTV:CAC, payback, elasticity).
* Thresholds below are management rules of thumb, always named as such in the text. They are prompts for a closer look, not findings of fact.
* Direction follows the real meaning of each metric: costs, churn, CAC and debt going up is ``worse``; revenue, margin and retention going up is ``better``.
* Altman Z'' safe zone is a screening signal and never a guarantee against bankruptcy. ROAS above 1 is never a guarantee of profit, and revenue minus ad
  spend is never called profit.
* Sample (``source == "demo"``) data is labelled and never mixed with real data.
"""
from __future__ import annotations

import re
from typing import Optional

from . import modules, ratios, shared
from .advisor import _adequacy
from .fields import MODULES, ORDER

_MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
SEV = {"high": 3, "medium": 2, "low": 1}
ZONE_NOTE = "a screening signal from the figures you entered, not a guarantee against bankruptcy; the model was not calibrated on small Nordic companies"
ROAS_NOTE = "ROAS above 1 means attributed revenue exceeds ad spend; it is not a profit figure and not a guarantee of profit, because product costs and other expenses are not included"
RULE = "a management rule of thumb, not a legal or accounting standard"


# ------------------------------------------------------------------ small helpers
def _f(v) -> Optional[float]:
    return None if v is None else float(v)


def _money(v, cur) -> str:
    return f"{v:,.0f}{(' ' + cur) if cur else ''}"


def _p(v, signed=False) -> str:
    return f"{v:+.1f}%" if signed else f"{v:.1f}%"


def _ev(metric: str, value, unit: str) -> dict:
    return {"metric": metric, "value": None if value is None else round(float(value), 4), "unit": unit}


def _row(label, prev, cur, unit, polarity=0, pct_unit=False) -> dict:
    """One period-comparison row. polarity +1: up is better; -1: up is worse; 0: no judgement. Unknown when either side is missing."""
    prev, cur = _f(prev), _f(cur)
    if prev is None or cur is None:
        return {"label": label, "previous": prev, "current": cur, "change": None, "changePct": None, "unit": unit, "direction": "unknown"}
    ch = cur - prev
    pct = None if pct_unit or prev == 0 else ch / abs(prev) * 100
    direction = "neutral" if ch == 0 or polarity == 0 else ("better" if ch * polarity > 0 else "worse")
    out = {"label": label, "previous": round(prev, 4), "current": round(cur, 4), "change": round(ch, 4), "changePct": None if pct is None else round(pct, 2),
           "unit": unit, "direction": direction}
    if pct_unit:                                                  # a change of a percentage is shown in percentage points, plus the relative change
        out["changeUnit"] = "pp"
        out["relativeChangePct"] = None if prev == 0 else round(ch / abs(prev) * 100, 2)
    return out


def _gaps(rows: list, fields: dict) -> list:
    """Fields present in some saved rows but not in all: ``{field: needed_for}`` -> missingInformation entries."""
    out = []
    for fld, needed in fields.items():
        n = sum(1 for r in rows if r.get(fld) in (None, ""))
        if 0 < n < len(rows):
            out.append({"field": fld, "neededFor": f"{needed} (missing in {n} of {len(rows)} rows)"})
    return out


class _B:
    """Collects the sections of one insight."""

    def __init__(self) -> None:
        self.findings, self.positive, self.risks, self.actions, self.missing, self.limits = [], [], [], [], [], []
        self.early, self.rules, self.poss, self.extra = [], [], [], {}

    def find(self, text: str, basis: str = "calculated", *ev) -> None:
        self.findings.append({"text": text, "basis": basis, "kind": "confirmed" if basis == "calculated" else "estimated", "evidence": list(ev)})

    def pos(self, text: str, *ev) -> None:
        self.positive.append({"text": text, "kind": "confirmed", "evidence": list(ev)})

    def risk(self, text: str, sev: str, *ev) -> None:
        self.risks.append({"text": text, "kind": "confirmed", "severity": sev, "evidence": list(ev)})

    def act(self, text: str, horizon: str = "short", why: Optional[str] = None) -> None:
        if all(a["text"] != text for a in self.actions):
            self.actions.append({"text": text, "horizon": horizon, **({"why": why} if why else {})})

    def miss(self, field: str, needed: str) -> None:
        if all(m["field"] != field for m in self.missing):
            self.missing.append({"field": field, "neededFor": needed})

    def ew(self, rid: str, rule: str, status: str, text: Optional[str] = None, *ev, sev: str = "medium") -> None:
        """One early-warning rule. ``status``: triggered | not_triggered | not_enough_data. Only triggered rules create a warning; every rule is listed."""
        self.rules.append({"id": rid, "rule": rule, "status": status})
        if status == "triggered":
            self.early.append({"id": rid, "text": text, "rule": rule, "severity": sev, "kind": "rule", "evidence": list(ev)})

    def possible(self, text: str, confirm: str, refute: str, *ev) -> None:
        """A hypothesis, never a finding: what would confirm it and what would refute it. Wording never states a cause."""
        self.poss.append({"text": text, "kind": "possible", "basis": "hypothesis", "wouldConfirm": confirm, "wouldRefute": refute, "evidence": list(ev)})


def _g(a, b) -> Optional[float]:
    """Growth in percent from a to b; None when a is missing or zero."""
    return None if a is None or b is None or a == 0 else (b - a) / abs(a) * 100


SECTIONS = ("executiveSummary", "keyFindings", "positiveIndicators", "riskIndicators", "earlyWarnings", "possibleExplanations", "periodComparison",
            "recommendedActions", "missingInformation", "dataQuality", "limitations")
CAUSAL = ("caused by", "because", "due to", "led to", "result of", "resulted in", "driven by", "thanks to", "is the reason", "as a consequence", "owing to")
NOTICE = "Rule based reading of the figures you entered. No AI service; thresholds are management rules of thumb. Not investment, tax, legal or credit advice."
POSSIBLE_NOTE = "Possible explanations are hypotheses suggested by a pattern in the data. Correlation is not causation: none of them is a finding, and each lists the data that would confirm or refute it."


def _dq(module: str, rows: list, b: "_B", n_obs: int, snapshot: bool, sample: bool, periods: Optional[list]) -> dict:
    """Data quality: level and a descriptive confidence label with the factors behind it. Not a statistical probability."""
    opt = [c.name for c in MODULES[module].columns if not c.required] if module in MODULES else []
    fill = None
    if opt and rows:
        fill = sum(1 for r in rows for c in opt if r.get(c) not in (None, "")) / (len(opt) * len(rows))
    est = sum(1 for f in b.findings if f["basis"] == "estimated")
    tot = len(b.findings)
    est_share = est / tot if tot else None
    if snapshot:
        lvl_n = "good" if n_obs >= 8 else "fair" if n_obs >= 4 else "limited" if n_obs >= 2 else "very limited"
    else:
        lvl_n = "good" if n_obs >= 12 else "fair" if n_obs >= 6 else "limited" if n_obs >= 3 else "very limited"
    comp = 1.0 if fill is None else fill
    if lvl_n == "good" and comp >= 0.8 and (est_share or 0) <= 0.5:
        level = "good"
    elif lvl_n in ("good", "fair") and comp >= 0.5:
        level = "fair"
    elif lvl_n in ("good", "fair", "limited") or comp >= 0.5:
        level = "limited"
    else:
        level = "insufficient"
    factors = [{"factor": "observations" if snapshot else "periods", "value": n_obs, "assessment": lvl_n,
                "note": f"{n_obs} {'observation(s)' if snapshot else 'period(s)'} saved; at least 12 periods (8 observations) rate 'good', 6 (4) 'fair', 3 (2) 'limited'."}]
    if fill is not None:
        factors.append({"factor": "completeness", "value": round(fill * 100, 1), "unit": "%", "assessment": "good" if fill >= 0.8 else "fair" if fill >= 0.5 else "limited",
                        "note": f"{fill * 100:.0f}% of the optional fields are filled across the saved rows; empty fields switch off the calculations that need them and are never read as zero."})
    if est_share is not None:
        factors.append({"factor": "calculated_vs_estimated", "value": round(est_share * 100, 1), "unit": "%", "assessment": "good" if est_share <= 0.5 else "limited",
                        "note": f"{tot - est} of {tot} findings are direct calculations on entered figures, {est} rest on assumptions (estimates)."})
    factors.append({"factor": "missing_information", "value": len(b.missing), "assessment": "good" if not b.missing else "limited",
                    "note": f"{len(b.missing)} item(s) listed under missing information."})
    if periods and all(_MONTH.match(str(p)) for p in periods) and len(periods) > 1:
        ps = sorted(str(p) for p in periods)
        idx = [int(p[:4]) * 12 + int(p[5:7]) for p in ps]
        gaps = sum(1 for x, y in zip(idx, idx[1:]) if y - x != 1)
        factors.append({"factor": "period_continuity", "value": gaps, "assessment": "good" if not gaps else "limited",
                        "note": "Saved months are consecutive." if not gaps else f"{gaps} gap(s) between saved months: comparisons use the previous saved period, not necessarily the previous month."})
    if sample:
        factors.append({"factor": "sample_data", "value": True, "assessment": "limited", "note": "Sample data: figures are illustrative, not the company's own."})
    confidence = {"good": "high", "fair": "moderate"}.get(level, "low")
    return {"level": level, "confidence": confidence, "confidenceNote": "A descriptive label from the factors below, not a statistical probability.", "factors": factors}


def _no_rule_could_run(rules: list) -> bool:
    """True when the module has rules and every one of them lacked the data to run: then "no risk found" would be a false comfort (insufficient data, not a clean result)."""
    return bool(rules) and not any(r.get("status") in ("not_triggered", "triggered") for r in rules)


def _rule_counts(rules: list) -> dict:
    st = [r.get("status") for r in rules]
    return {"rules": len(st), "checked": sum(1 for x in st if x in ("not_triggered", "triggered")), "triggered": st.count("triggered"), "notEnoughData": st.count("not_enough_data")}


def _shape(module: str, ds: Optional[dict], profile: Optional[dict], *, available: bool, reason: Optional[str] = None, b: Optional[_B] = None, summary: str = "",
           period: Optional[dict] = None, comparison: Optional[dict] = None, currency: Optional[str] = None, improve: Optional[list] = None, headline: Optional[str] = None,
           rows: Optional[list] = None, n_obs: int = 0, snapshot: bool = False, periods: Optional[list] = None) -> dict:
    b = b or _B()
    ordered = sorted(b.risks, key=lambda r: -SEV[r["severity"]])
    acts = sorted(b.actions, key=lambda a: a["horizon"] != "short")
    label = (period or {}).get("label") or "as entered (snapshot, no dates in the data)"
    sample = bool(ds) and ds.get("source") == "demo"
    cmp_ = comparison or {"available": False, "reason": "No comparison is possible without saved data."}

    def stamp(items):
        return [{**i, "period": i.get("period") or label} for i in items]

    findings, positive, risks, early, poss = stamp(b.findings), stamp(b.positive), stamp(ordered), stamp(b.early), stamp(b.poss)
    actions = [{"priority": i + 1, **a} for i, a in enumerate(acts)]
    dq = _dq(module, rows or [], b, n_obs, snapshot, sample, periods) if available else {
        "level": "insufficient", "confidence": "low", "confidenceNote": "A descriptive label from the factors below, not a statistical probability.",
        "factors": [{"factor": "rows", "value": 0, "assessment": "insufficient", "note": reason or "no_data"}]}
    limits = list(b.limits) or ["No analysis is possible without confirmed saved data for this module."]
    limits.append("A cost increase, a score or a ratio is judged against the related figures of the same period, never on its own; thresholds are management rules of thumb.")
    if not available:
        state = {s: "not_enough_data" for s in SECTIONS if s not in ("dataQuality", "limitations")}
    else:
        # "nothing found" is only said when at least one rule could actually be assessed; with too little history the honest status is "not enough data"
        assessable = any(r["status"] in ("triggered", "not_triggered") for r in b.rules)
        state = {"executiveSummary": "populated" if summary else "not_enough_data", "keyFindings": "populated" if findings else "not_enough_data",
                 "positiveIndicators": "populated" if positive else ("none_found" if assessable else "not_enough_data"),
                 "riskIndicators": "populated" if risks else ("none_found" if assessable else "not_enough_data"),
                 "earlyWarnings": "populated" if early else ("none_triggered" if any(r["status"] == "not_triggered" for r in b.rules) else "not_enough_data"),
                 "possibleExplanations": "populated" if poss else "none_suggested", "periodComparison": "populated" if cmp_.get("available") else "not_enough_data",
                 "recommendedActions": "populated" if actions else "none", "missingInformation": "populated" if b.missing else "none"}
    return {"module": module, "title": MODULES[module].en, "available": available, **({"reason": reason} if reason else {}), "version": "insights-v2",
            "sample": sample, "currency": currency or (ds or {}).get("currency") or (profile or {}).get("currency"),
            "period": period, "source": (ds or {}).get("source"), "executiveSummary": summary, "headline": headline or (summary.split(". ")[0].rstrip(".") if summary else None),
            "keyFindings": findings, "positiveIndicators": positive, "riskIndicators": risks, "earlyWarnings": early, "possibleExplanations": poss,
            "periodComparison": cmp_, "recommendedActions": actions, "missingInformation": b.missing, "dataQuality": dq, "limitations": limits,
            "earlyWarningRules": b.rules, "ruleCoverage": _rule_counts(b.rules), "sectionStatus": state, "improve": improve or [], "context": b.extra,
            "confirmed": {"basis": "Calculations and rules applied to the figures entered; each item states its figures and period.", "keyFindings": findings,
                          "positiveIndicators": positive, "riskIndicators": risks, "earlyWarnings": early, "periodComparison": cmp_},
            "possible": {"basis": POSSIBLE_NOTE, "explanations": poss},
            # 0.3.35 keys, kept so existing clients keep working (same content as the v2 names above)
            "positive": positive, "risks": risks, "actions": actions, "limits": limits, "notice": NOTICE}


def _no(comparison_reason: str) -> dict:
    return {"available": False, "reason": comparison_reason}


def _span(periods: list) -> Optional[dict]:
    ps = sorted(str(p) for p in periods if p not in (None, ""))
    if not ps:
        return None
    return {"from": ps[0], "to": ps[-1], "label": ps[0] if ps[0] == ps[-1] else f"{ps[0]} to {ps[-1]}"}


# ------------------------------------------------------------------ modules

TOL = 0.5          # percentage points within which two growth rates count as "about the same pace"


def _mg(r) -> Optional[float]:
    return None if r.get("costs") is None or not r.get("revenue") else (r["revenue"] - r["costs"]) / r["revenue"] * 100


def _kpi_context(b: _B, rows: list, cur: Optional[str]) -> None:
    """Cross-metric reading of revenue, entered costs, revenue minus entered costs, customers and target between the two latest saved periods."""
    if len(rows) < 2:
        for rid, rule in (("kpi_cost_outpacing_revenue", "costs grew faster than revenue in each of the last 2 period pairs"), ("kpi_margin_decline", "margin fell in each of the last 2 period pairs"),
                          ("kpi_growth_slowing", "revenue growth slowed in each of the last 2 comparisons"), ("kpi_below_target", "revenue below 95% of target in the last 2 periods")):
            b.ew(rid, rule, "not_enough_data")
        return
    a, c = rows[-2], rows[-1]
    lab = f"{a['period']} to {c['period']}"
    rg = _g(a["revenue"], c["revenue"])
    if a.get("costs") is not None and c.get("costs") is not None and rg is not None:
        cg = _g(a["costs"], c["costs"])
        pa, pc = a["revenue"] - a["costs"], c["revenue"] - c["costs"]
        pg = _g(pa, pc) if pa > 0 else None
        ma, mc = _mg(a), _mg(c)
        ev = [_ev("Revenue growth", rg, "%"), _ev("Cost growth", cg, "%")] + ([_ev("Growth of revenue minus entered costs", pg, "%")] if pg is not None else [])
        pg_txt = f", and revenue minus entered costs {_p(pg, True)} ({_money(pa, cur)} to {_money(pc, cur)})" if pg is not None else f"; revenue minus entered costs moved from {_money(pa, cur)} to {_money(pc, cur)}"
        b.find(f"{lab}: revenue {_p(rg, True)}, costs entered {_p(cg, True)}{pg_txt}.", "calculated", *ev)
        mtxt = f"margin on entered costs moved from {_p(ma)} to {_p(mc)}" if ma is not None and mc is not None else ""
        if cg < rg - TOL:
            if mc is not None and ma is not None and mc > ma:
                b.pos(f"Cost growth ({_p(cg, True)}) was below revenue growth ({_p(rg, True)}) in {lab}: this pattern can indicate improved operating efficiency, as {mtxt}. "
                      f"Only the costs you entered are compared; if some cost lines are missing the conclusion may not hold.", *ev)
            if rg > 0:
                b.possible(f"A possible explanation for revenue growing faster than entered costs ({lab}) is operating leverage: part of the costs may be fixed and did not grow with revenue.",
                           "A split of the entered costs into fixed and variable lines for both periods, showing the fixed part unchanged.",
                           f"Cost lines missing in {c['period']}, or costs postponed into a later period.", *ev)
            else:
                b.find(f"Revenue fell ({_p(rg, True)}) while costs fell faster ({_p(cg, True)}): costs are better controlled than revenue, but the revenue decline itself remains to be understood.", "calculated", *ev)
        elif abs(cg - rg) <= TOL:
            b.find(f"Costs ({_p(cg, True)}) and revenue ({_p(rg, True)}) moved at about the same pace in {lab}; the cost movement is neither classified as better nor worse.", "calculated", *ev)
        else:
            sev = "medium" if (ma is not None and mc is not None and mc < ma) else "low"
            word = "grew faster than revenue" if cg > 0 else "fell less than revenue"
            b.risk(f"Costs {word} in {lab}: costs {_p(cg, True)}, revenue {_p(rg, True)}" + (f"; {mtxt}" if mtxt else "") + f" (costs rose faster than revenue is flagged; {RULE}).", sev, *ev)
            b.act("Check which entered cost lines grew faster than revenue since the previous period.", "short",
                  f"Costs {_p(cg, True)} against revenue {_p(rg, True)} in {lab}.")
            b.possible(f"A possible explanation for costs outpacing revenue in {lab} is supplier price increases, one-off items or capacity added ahead of demand.",
                       "Cost-line detail for both periods showing which lines grew and whether they repeat.", "The growth sitting in a single one-off item that does not recur.", *ev)
    elif a.get("costs") is None or c.get("costs") is None:
        b.miss("costs (both latest periods)", "comparing cost growth with revenue growth")
    if a.get("customers") and c.get("customers") and rg is not None:
        cug = _g(a["customers"], c["customers"])
        rpa, rpc = a["revenue"] / a["customers"], c["revenue"] / c["customers"]
        rpg = _g(rpa, rpc)
        ev = [_ev("Customer growth", cug, "%"), _ev("Revenue per customer growth", rpg, "%")]
        b.find(f"{lab}: customers {_p(cug, True)} and revenue per customer {_p(rpg, True)} ({rpa:,.2f} to {rpc:,.2f}{(' ' + cur) if cur else ''}) alongside revenue {_p(rg, True)}.", "calculated", *ev)
        if rg > 0 and cug is not None and cug < rg - TOL:
            b.possible(f"Revenue growing faster than the customer count ({lab}) could be consistent with a higher average spend per customer or price changes.",
                       "Price history in the Pricing module and the order value per customer.", "A change in how customers are counted, or a few large orders.", *ev)
        elif rg > 0 and cug is not None and cug > rg + TOL:
            b.possible(f"Customers growing faster than revenue ({lab}) could be consistent with discounts, a lower-spending customer mix or part-period customers.",
                       "Revenue per customer by customer group and discount data.", "Customers being counted at period end while their revenue is booked later.", *ev)
    # early-warning rules on consecutive period pairs
    withc = [r for r in rows if r.get("costs") is not None]
    if len(withc) >= 3:
        t = withc[-3:]
        g1, g2 = _g(t[0]["revenue"], t[1]["revenue"]), _g(t[1]["revenue"], t[2]["revenue"])
        c1, c2 = _g(t[0]["costs"], t[1]["costs"]), _g(t[1]["costs"], t[2]["costs"])
        trig = None not in (g1, g2, c1, c2) and c1 > g1 + TOL and c2 > g2 + TOL
        b.ew("kpi_cost_outpacing_revenue", "costs grew faster than revenue in each of the last 2 period pairs", "triggered" if trig else "not_triggered",
             f"Costs grew faster than revenue two periods in a row ({t[0]['period']} to {t[2]['period']}: costs {_p(c1, True)} and {_p(c2, True)}, revenue {_p(g1, True)} and {_p(g2, True)}). If it continues, the margin on entered costs narrows." if trig else None,
             _ev("Cost growth, first pair", c1, "%"), _ev("Cost growth, second pair", c2, "%"), sev="medium")
        m0, m1, m2 = _mg(t[0]), _mg(t[1]), _mg(t[2])
        trig = None not in (m0, m1, m2) and m1 < m0 and m2 < m1
        b.ew("kpi_margin_decline", "margin on entered costs fell in each of the last 2 period pairs", "triggered" if trig else "not_triggered",
             f"The margin on entered costs fell two periods in a row: {_p(m0)} ({t[0]['period']}), {_p(m1)} ({t[1]['period']}), {_p(m2)} ({t[2]['period']})." if trig else None,
             _ev("Margin", m2, "%"), sev="medium")
    else:
        b.ew("kpi_cost_outpacing_revenue", "costs grew faster than revenue in each of the last 2 period pairs", "not_enough_data")
        b.ew("kpi_margin_decline", "margin on entered costs fell in each of the last 2 period pairs", "not_enough_data")
    if len(rows) >= 4:
        t = rows[-4:]
        g = [_g(t[i]["revenue"], t[i + 1]["revenue"]) for i in range(3)]
        trig = None not in g and g[0] > g[1] > g[2] and g[2] >= 0
        b.ew("kpi_growth_slowing", "revenue growth stayed positive but slowed in each of the last 2 comparisons", "triggered" if trig else "not_triggered",
             f"Revenue growth is slowing: {_p(g[0], True)}, {_p(g[1], True)}, {_p(g[2], True)} over {t[0]['period']} to {t[3]['period']}. Growth is still positive; the trend is the signal." if trig else None,
             _ev("Latest growth", g[2], "%"), sev="low")
    else:
        b.ew("kpi_growth_slowing", "revenue growth stayed positive but slowed in each of the last 2 comparisons", "not_enough_data")
    wt = [r for r in rows if r.get("target_revenue")]
    if len(wt) >= 2:
        t = wt[-2:]
        att = [r["revenue"] / r["target_revenue"] * 100 for r in t]
        trig = all(x < 95 for x in att)
        b.ew("kpi_below_target", "revenue below 95% of target in each of the last 2 periods", "triggered" if trig else "not_triggered",
             f"Revenue was below 95% of target two periods in a row: {_p(att[0])} ({t[0]['period']}) and {_p(att[1])} ({t[1]['period']})." if trig else None,
             _ev("Target attainment", att[1], "%"), sev="medium")
    else:
        b.ew("kpi_below_target", "revenue below 95% of target in each of the last 2 periods", "not_enough_data")

def _kpi(rows, res, cur, ds, profile):
    b = _B()
    rows = sorted(rows, key=lambda r: r["period"])
    P = res["periods"]
    last, lr = P[-1], rows[-1]
    prev_r = rows[-2] if len(rows) > 1 else None
    b.find(f"Revenue in {last['period']} was {_money(lr['revenue'], cur)}.")
    parts = [f"Revenue in {last['period']}: {_money(lr['revenue'], cur)}"]
    if last["growthPct"] is not None:
        b.find(f"Revenue changed {_p(last['growthPct'], True)} compared with {rows[-2]['period']}.")
        parts.append(f"{_p(last['growthPct'], True)} versus {rows[-2]['period']}")
        if last["growthPct"] > 0:
            b.pos(f"Revenue grew {_p(last['growthPct'])} versus {rows[-2]['period']}.", _ev("Revenue growth", last["growthPct"], "%"))
        elif last["growthPct"] < 0:
            b.risk(f"Revenue fell {_p(abs(last['growthPct']))} versus {rows[-2]['period']}. Falls of 10% or more are flagged high ({RULE}).",
                   "high" if last["growthPct"] <= -10 else "medium", _ev("Revenue growth", last["growthPct"], "%"))
            b.act(f"Find out what changed between {rows[-2]['period']} and {last['period']} (customers, prices, opening days) before the next period closes.")
    else:
        b.miss("period (a second period)", "revenue growth needs at least 2 periods")
    if len(rows) >= 3:
        b.find(f"Over {len(rows)} periods revenue moved from {_money(rows[0]['revenue'], cur)} ({rows[0]['period']}) to {_money(lr['revenue'], cur)} ({last['period']}).")
    if lr.get("costs") is not None:
        profit = lr["revenue"] - lr["costs"]
        m = last["marginPct"]
        txt = f"Revenue minus the costs you entered was {_money(profit, cur)}" + (f" ({_p(m)} of revenue)" if m is not None else "") + f" in {last['period']}. This is a result on the figures entered, not an accounting profit statement."
        b.find(txt)
        parts.append(f"revenue minus entered costs {_money(profit, cur)}" + (f" ({_p(m)})" if m is not None else ""))
        if m is not None:
            if m < 0:
                b.risk(f"Costs exceed revenue in {last['period']} (margin {_p(m)}).", "high", _ev("Profit margin", m, "%"))
                b.act("List the largest cost lines and check which can be reduced or postponed; costs are higher than revenue in the latest period.")
            elif m < 10:
                b.risk(f"Margin is {_p(m)}, below 10% ({RULE}; normal levels differ by trade).", "medium", _ev("Profit margin", m, "%"))
                b.act("Compare the margin with your own target and check price and cost per customer.")
            if prev_r and prev_r.get("costs") is not None and P[-2]["marginPct"] is not None and m > P[-2]["marginPct"]:
                b.pos(f"Margin improved from {_p(P[-2]['marginPct'])} to {_p(m)}.", _ev("Profit margin", m, "%"), _ev("Previous margin", P[-2]["marginPct"], "%"))
    else:
        b.miss("costs", "profit and margin")
    if last["targetAttainmentPct"] is not None:
        t = last["targetAttainmentPct"]
        b.find(f"Revenue reached {_p(t)} of the target for {last['period']}.")
        if t >= 100:
            b.pos(f"The revenue target for {last['period']} was met ({_p(t)}).", _ev("Target attainment", t, "%"))
        elif t < 90:
            b.risk(f"Revenue is {_p(100 - t)} below the target ({RULE}: below 90% of target is flagged).", "medium", _ev("Target attainment", t, "%"))
            b.act("Decide whether the target or the plan needs to change, and what closes the gap in the coming period.", "long")
        parts.append(f"{_p(t)} of target")
    _kpi_context(b, rows, cur)
    b.missing += _gaps(rows, {"costs": "profit and margin", "customers": "revenue per customer", "target_revenue": "target attainment"})
    if len(rows) < 6:
        b.limits.append(f"Only {len(rows)} period(s) saved (data adequacy: {_adequacy(len(rows))['level']}); trends over so few periods can be coincidence.")
    b.limits.append("Costs are as entered; whether they include all expenses depends on what you entered. Only the costs entered are compared with revenue.")
    cmp_ = _no("A comparison needs at least 2 saved periods.")
    if len(rows) >= 2:
        pa, pb, ra, rb = P[-2], P[-1], rows[-2], rows[-1]
        profit = lambda r: None if r.get("costs") is None else r["revenue"] - r["costs"]       # noqa: E731
        cmp_ = {"available": True, "previousLabel": str(ra["period"]), "currentLabel": str(rb["period"]), "rows": [
            _row("Revenue", ra["revenue"], rb["revenue"], cur or "currency", 1), _row("Costs", ra.get("costs"), rb.get("costs"), cur or "currency", -1),
            _row("Revenue minus entered costs", profit(ra), profit(rb), cur or "currency", 1), _row("Profit margin", pa["marginPct"], pb["marginPct"], "%", 1, True),
            _row("Customers", ra.get("customers"), rb.get("customers"), "customers", 1), _row("Revenue per customer", pa["revenuePerCustomer"], pb["revenuePerCustomer"], cur or "currency", 1),
            _row("Target attainment", pa["targetAttainmentPct"], pb["targetAttainmentPct"], "%", 1, True)]}
    return b, "; ".join(parts) + ".", _span([r["period"] for r in rows]), cmp_


def _risk(rows, res, cur, ds, profile):
    b = _B()
    years = res["years"]
    L = years[0]
    a = L["altman"]
    rid = {m["id"]: m for m in L["ratios"]}
    val = lambda i: rid[i]["value"] if rid[i]["available"] else None                                # noqa: E731
    parts = []
    per = L["period"]
    if a["available"]:
        z = a["value"]
        zname = {"safe": "the safe zone (above 2.6)", "grey": "the grey zone (1.1 to 2.6)", "distress": "the distress zone (below 1.1)"}[a["zone"]]
        b.find(f"Altman Z'' for {per} is {z:.2f}, in {zname}. This is {ZONE_NOTE}.")
        parts.append(f"Altman Z'' {z:.2f} for {per} ({a['zone']} zone, a screening signal)")
        if a["zone"] == "safe":
            b.pos(f"Z'' is in the safe zone ({z:.2f}). This is a screening signal, not a guarantee against bankruptcy.", _ev("Altman Z''", z, "score"))
        elif a["zone"] == "grey":
            b.risk(f"Z'' is in the grey zone ({z:.2f}): the screening signal is inconclusive, read it together with the ratios.", "medium", _ev("Altman Z''", z, "score"))
            b.act("Review working capital, retained earnings and operating result: these three drive the Z'' score most.")
        else:
            b.risk(f"Z'' is in the distress zone ({z:.2f}). The figures resemble companies that later failed; this is a screening signal, not a prediction for your company.", "high", _ev("Altman Z''", z, "score"))
            b.act("Talk to your accountant or bank early about liquidity and debt; the screening signal is weak.")
        if res.get("trend"):
            zc = res["trend"]["zChange"]
            b.find(f"Z'' changed {zc:+.2f} from {res['trend']['from']} to {res['trend']['to']}.")
            if zc < 0:
                b.risk(f"Z'' fell by {abs(zc):.2f} from {res['trend']['from']} to {res['trend']['to']}.", "low", _ev("Z'' change", zc, "score"))
    else:
        b.miss(", ".join(a.get("missing") or []) or "figures", "Altman Z'' (financial health screening)")
    cr, qr, cashr = val("current_ratio"), val("quick_ratio"), val("cash_ratio")
    if cr is not None:
        b.find(f"Current ratio {cr:.2f} (current assets / current liabilities).")
        parts.append(f"current ratio {cr:.2f}")
        if cr < 1:
            b.risk(f"Current ratio {cr:.2f} is below 1.0: current liabilities exceed current assets ({RULE}).", "high" if cr < 0.8 else "medium", _ev("Current ratio", cr, "x"))
            b.act("Plan short-term cash: check due dates of liabilities against expected receipts and consider payment terms.")
        elif cr >= 1.5:
            b.pos(f"Current ratio {cr:.2f} is at or above 1.5 ({RULE}).", _ev("Current ratio", cr, "x"))
    if cashr is not None:
        b.find(f"Cash ratio {cashr:.2f} (cash / current liabilities).")
        if cashr < 0.2:
            b.risk(f"Cash covers only {cashr * 100:.0f}% of current liabilities (flagged below 20%; {RULE}).", "low", _ev("Cash ratio", cashr, "x"))
    elif rid["cash_ratio"]["missing"]:
        b.miss("cash", "cash ratio")
    if qr is not None:
        b.find(f"Quick ratio {qr:.2f}.")
    er = val("equity_ratio")
    if er is not None:
        b.find(f"Equity ratio {er * 100:.1f}% (equity / total assets).")
        if er < 0:
            b.risk("Equity is negative: liabilities exceed assets on the entered figures.", "high", _ev("Equity ratio", er * 100, "%"))
            b.act("Discuss the negative equity with your accountant; it can have legal consequences in some countries.")
        elif er < 0.2:
            b.risk(f"Equity ratio {er * 100:.1f}% is below 20% ({RULE}; level varies by trade).", "medium", _ev("Equity ratio", er * 100, "%"))
        elif er >= 0.4:
            b.pos(f"Equity ratio {er * 100:.1f}% is at or above 40% ({RULE}).", _ev("Equity ratio", er * 100, "%"))
    ic = val("interest_coverage")
    if ic is not None:
        b.find(f"Interest coverage {ic:.1f}x (operating income / interest expense).")
        if ic < 1.5:
            b.risk(f"Operating income covers interest only {ic:.1f} times (flagged below 1.5; {RULE}).", "high" if ic < 1 else "medium", _ev("Interest coverage", ic, "x"))
        elif ic >= 3:
            b.pos(f"Operating income covers interest {ic:.1f} times (3 or more is often seen as comfortable; {RULE}).", _ev("Interest coverage", ic, "x"))
    else:
        b.miss("interest_expense", "interest coverage") if rid["interest_coverage"]["missing"] else None
    ds_ = val("ebit_to_debt_service")
    if ds_ is not None and ds_ < 1:
        b.risk(f"Operating income ({ds_:.2f}x) does not cover yearly debt service; EBIT is only a proxy for cash available.", "medium", _ev("EBIT / debt service", ds_, "x"))
    nm = val("net_margin")
    if nm is not None:
        b.find(f"Net margin {nm * 100:.1f}%.")
        if nm < 0:
            b.risk(f"Net result is negative in {per} (net margin {nm * 100:.1f}%).", "medium", _ev("Net margin", nm * 100, "%"))
        elif nm > 0:
            b.pos(f"Net result is positive in {per} (net margin {nm * 100:.1f}%).", _ev("Net margin", nm * 100, "%"))
    de = val("debt_to_equity")
    if de is not None and de > 3:
        b.risk(f"Liabilities are {de:.1f} times equity (flagged above 3; {RULE}).", "medium", _ev("Liabilities / equity", de, "x"))
    b.missing += [{"field": ", ".join(m["missing"]), "neededFor": m["name"]["en"]} for m in L["ratios"] if not m["available"] and m["missing"] and m["id"] not in ("cash_ratio", "interest_coverage")]
    b.limits += ["The Altman Z'' model uses book equity and was not calibrated on small Nordic companies: a screening signal about the entered figures, not a prediction.",
                 "Ratio thresholds in the text are management rules of thumb; accepted levels differ by trade and size."]
    if len(years) < 2:
        b.limits.append("Only one year saved: no trend can be shown.")
    cmp_ = _no("A comparison needs at least 2 saved years.")
    if len(years) >= 2:
        Y, P_ = years[0], years[1]
        g = lambda y, i, k=100: (None if not next(m for m in y["ratios"] if m["id"] == i)["available"] else next(m for m in y["ratios"] if m["id"] == i)["value"] * k)   # noqa: E731
        by = {str(r["period"]): r for r in rows}
        yr, pr = by.get(str(Y["period"]), {}), by.get(str(P_["period"]), {})
        cmp_ = {"available": True, "previousLabel": str(P_["period"]), "currentLabel": str(Y["period"]), "rows": [
            _row("Altman Z'' (screening signal)", P_["altman"]["value"], Y["altman"]["value"], "score", 1), _row("Current ratio", g(P_, "current_ratio", 1), g(Y, "current_ratio", 1), "x", 1),
            _row("Cash ratio", g(P_, "cash_ratio", 1), g(Y, "cash_ratio", 1), "x", 1), _row("Equity ratio", g(P_, "equity_ratio"), g(Y, "equity_ratio"), "%", 1, True),
            _row("Liabilities / total assets", g(P_, "liabilities_to_assets"), g(Y, "liabilities_to_assets"), "%", -1, True),
            _row("Liabilities / equity", g(P_, "debt_to_equity", 1), g(Y, "debt_to_equity", 1), "x", -1), _row("Operating margin", g(P_, "operating_margin"), g(Y, "operating_margin"), "%", 1, True),
            _row("Net margin", g(P_, "net_margin"), g(Y, "net_margin"), "%", 1, True), _row("Interest coverage", g(P_, "interest_coverage", 1), g(Y, "interest_coverage", 1), "x", 1),
            _row("Revenue", pr.get("revenue"), yr.get("revenue"), cur or "currency", 1), _row("Net income", pr.get("net_income"), yr.get("net_income"), cur or "currency", 1),
            _row("Cash", pr.get("cash"), yr.get("cash"), cur or "currency", 1)]}
    return b, ("; ".join(parts) + "." if parts else f"Financial health figures for {per} are incomplete: see missing information."), _span([y["period"] for y in years]), cmp_


def _pricing(rows, res, cur, ds, profile):
    b = _B()
    P = res["products"]
    tot = sum(p["revenue"] for p in P)
    b.find(f"{len(P)} product(s) with {len(rows)} price observation(s); revenue at the entered prices and quantities is {_money(tot, cur)}.")
    parts = [f"{len(P)} product(s), revenue at entered prices {_money(tot, cur)}"]
    costed = [p for p in P if p["marginPct"] is not None]
    for p in P:
        if p["marginPct"] is not None:
            b.find(f"{p['product']}: average price {p['averagePrice']:.2f}, unit cost {p['averageUnitCost']:.2f}, unit margin {p['unitMargin']:.2f} ({_p(p['marginPct'])}).")
            if p["marginPct"] < 0:
                b.risk(f"{p['product']} is priced below its entered unit cost (margin {_p(p['marginPct'])}).", "high", _ev(f"{p['product']} margin", p["marginPct"], "%"))
                b.act(f"Check the price or the unit cost for {p['product']}: every sale loses money on the entered figures.")
            elif p["marginPct"] < 10:
                b.risk(f"{p['product']} margin is {_p(p['marginPct'])}, below 10% ({RULE}).", "medium", _ev(f"{p['product']} margin", p["marginPct"], "%"))
                b.act(f"Review price and unit cost for {p['product']}.")
            elif p["marginPct"] >= 30:
                b.pos(f"{p['product']} margin is {_p(p['marginPct'])} (30% or more; {RULE}).", _ev(f"{p['product']} margin", p["marginPct"], "%"))
        else:
            b.miss(f"unit_cost ({p['product']})", "unit margin, margin % and contribution")
        if p["priceVsCompetitorPct"] is not None:
            v = p["priceVsCompetitorPct"]
            b.find(f"{p['product']} is priced {_p(abs(v))} {'above' if v > 0 else 'below' if v < 0 else 'level with'} the competitor prices you entered.")
            if v >= 10:
                b.risk(f"{p['product']} is {_p(v)} above the competitor price you entered; the data does not show whether customers accept this.", "low", _ev(f"{p['product']} vs competitor", v, "%"))
        if p.get("elasticity") is not None:
            b.find(f"{p['product']}: estimated price elasticity {p['elasticity']:.2f} (fit R-squared {p.get('elasticityR2')}). {p['elasticityNote']}", "estimated")
    if costed:
        low = min(costed, key=lambda p: p["marginPct"])
        parts.append(f"lowest margin: {low['product']} at {_p(low['marginPct'])}")
    b.limits += ["Rows are price observations per product, not a time series.", "Margin uses the unit cost you entered; overheads are not included.",
                 "Elasticity needs at least 6 observations with 4 different prices and does not control for other changes."]
    return b, "; ".join(parts) + ".", None, _no("Pricing rows are observations per product, not periods; a before/after comparison is not available.")


def _unit_economics(rows, res, cur, ds, profile):
    b = _B()
    rows = sorted(rows, key=lambda r: r["period"])
    M = {m["id"]: m["value"] for m in res["metrics"]}
    adq = _adequacy(res["periodsUsed"])
    parts = []
    spec = (("cac", "Customer acquisition cost (CAC)", "{:,.0f}", "calculated"), ("arpu", "Revenue per active customer per period", "{:,.0f}", "calculated"),
            ("churn_rate", "Churn rate per period", "pct", "calculated"), ("contribution_margin", "Contribution margin", "pct", "calculated"),
            ("ltv", "Lifetime value (LTV, margin based)", "{:,.0f}", "estimated"), ("ltv_to_cac", "LTV : CAC", "{:.2f}x", "estimated"), ("payback_periods", "CAC payback", "{:.1f} periods", "estimated"))
    for mid, name, fmt, basis in spec:
        v = M.get(mid)
        if v is None:
            continue
        s = _p(v * 100) if fmt == "pct" else fmt.format(v) + (f" {cur}" if cur and fmt.startswith("{:,") else "")
        b.find(f"{name}: {s}." + (f" Estimate: rests on constant churn and margin; data adequacy {adq['level']} ({adq['periods']} periods)." if basis == "estimated" else ""), basis)
    if M.get("cac") is not None:
        parts.append(f"CAC {_money(M['cac'], cur)}")
    if M.get("ltv_to_cac") is not None:
        r = M["ltv_to_cac"]
        parts.append(f"LTV:CAC {r:.2f}x (estimate)")
        if r < 1:
            b.risk(f"Estimated LTV:CAC is {r:.2f}x: below 1 means estimated lifetime margin per customer is less than the cost of acquiring them ({RULE}).", "high", _ev("LTV:CAC", r, "x"))
            b.act("Lower acquisition cost or raise margin and retention before increasing marketing spend.")
        elif r < 3:
            b.risk(f"Estimated LTV:CAC is {r:.2f}x, below 3 (3x is often quoted as healthy; {RULE}).", "medium", _ev("LTV:CAC", r, "x"))
        else:
            b.pos(f"Estimated LTV:CAC is {r:.2f}x, at or above 3 ({RULE}).", _ev("LTV:CAC", r, "x"))
    if M.get("payback_periods") is not None and M["payback_periods"] > 12:
        b.risk(f"Estimated CAC payback is {M['payback_periods']:.1f} periods, over 12 ({RULE}).", "medium", _ev("CAC payback", M["payback_periods"], "periods"))
        b.act("Shorten payback: raise revenue per customer, reduce acquisition cost or improve retention.", "long")
    if M.get("churn_rate") is not None and M["churn_rate"] >= 0.10:
        b.risk(f"Churn is {_p(M['churn_rate'] * 100)} per period, 10% or more ({RULE}).", "medium", _ev("Churn rate", M["churn_rate"] * 100, "%"))
        b.act("Ask churned customers why they left and check retention in the Customer behaviour module.")
    for n in res.get("notes") or []:
        b.miss("see note", n)
    b.missing += _gaps(rows, {"marketing_spend": "CAC", "new_customers": "CAC", "churned_customers": "churn and LTV", "variable_cost": "contribution margin and LTV"})
    b.limits += ["LTV, LTV:CAC and payback are estimates: they assume churn, margin and revenue per customer stay at the average of your periods.",
                 f"Data adequacy: {adq['level']} ({adq['periods']} periods); this is the number of periods, not a statistical measure."]
    cmp_ = _no("A comparison needs at least 2 saved periods.")
    if len(rows) >= 2:
        a, c = rows[-2], rows[-1]
        cac = lambda r: None if r.get("marketing_spend") is None or not r.get("new_customers") else r["marketing_spend"] / r["new_customers"]                 # noqa: E731
        ch = lambda r: None if r.get("churned_customers") is None or not r["active_customers"] else r["churned_customers"] / r["active_customers"] * 100       # noqa: E731
        cm = lambda r: None if r.get("variable_cost") is None or not r["revenue"] else (r["revenue"] - r["variable_cost"]) / r["revenue"] * 100                  # noqa: E731
        cmp_ = {"available": True, "previousLabel": str(a["period"]), "currentLabel": str(c["period"]), "rows": [
            _row("Revenue", a["revenue"], c["revenue"], cur or "currency", 1), _row("Active customers", a["active_customers"], c["active_customers"], "customers", 1),
            _row("Marketing spend", a.get("marketing_spend"), c.get("marketing_spend"), cur or "currency", 0), _row("New customers", a.get("new_customers"), c.get("new_customers"), "customers", 1),
            _row("CAC (spend / new customers)", cac(a), cac(c), cur or "currency", -1), _row("Churn rate", ch(a), ch(c), "%", -1, True), _row("Contribution margin", cm(a), cm(c), "%", 1, True)]}
    summary = ("; ".join(parts) + ".") if parts else "Unit economics could not be calculated from the saved rows: see missing information."
    return b, summary, _span([r["period"] for r in rows]), cmp_


def _campaign(rows, res, cur, ds, profile):
    b = _B()
    C = res["channels"]
    spend = sum(c["spend"] for c in C)
    withroas = [c for c in C if c["roas"] is not None]
    b.find(f"Total ad spend across {len(C)} channel(s) is {_money(spend, cur)}.")
    parts = [f"ad spend {_money(spend, cur)} across {len(C)} channel(s)"]
    for c in C:
        if c["roas"] is not None:
            b.find(f"{c['channel']}: ROAS {c['roas']:.2f} (attributed revenue per 1 spent). {ROAS_NOTE}.")
            if c["roas"] < 1:
                b.risk(f"{c['channel']} attributed revenue is below its ad spend (ROAS {c['roas']:.2f}).", "high" if c["roas"] < 0.5 else "medium", _ev(f"{c['channel']} ROAS", c["roas"], "x"))
                b.act(f"Review targeting, creative and budget for {c['channel']}; attributed revenue does not cover its ad spend.")
            else:
                b.pos(f"{c['channel']} attributed revenue exceeds its ad spend (ROAS {c['roas']:.2f}). This is not profit: product costs and other expenses are not included.", _ev(f"{c['channel']} ROAS", c["roas"], "x"))
        else:
            b.miss(f"revenue ({c['channel']})", "ROAS")
        if c["cpa"] is not None:
            b.find(f"{c['channel']}: cost per acquisition {c['cpa']:.2f}{(' ' + cur) if cur else ''}.")
    if len(withroas) >= 2:
        best, worst = max(withroas, key=lambda c: c["roas"]), min(withroas, key=lambda c: c["roas"])
        if best["channel"] != worst["channel"]:
            parts.append(f"highest ROAS {best['channel']} ({best['roas']:.2f}), lowest {worst['channel']} ({worst['roas']:.2f})")
            b.act(f"Compare {worst['channel']} (ROAS {worst['roas']:.2f}) with {best['channel']} ({best['roas']:.2f}) before moving budget; ROAS differences do not prove that more spend would give the same return.", "long")
    elif len(withroas) == 1:
        parts.append(f"{withroas[0]['channel']} ROAS {withroas[0]['roas']:.2f} (not a profit figure)")
    b.missing += _gaps(rows, {"revenue": "ROAS", "clicks": "CPC and conversion rate", "conversions": "CPA", "impressions": "CTR and CPM"})
    b.limits += [ROAS_NOTE[0].upper() + ROAS_NOTE[1:] + ".", "Revenue is the attributed revenue you entered per channel; attribution rules differ between platforms."]
    cmp_ = _no("A comparison needs campaign rows with at least 2 different periods.")
    periods = sorted({str(r["period"]) for r in rows if r.get("period")})
    if len(periods) >= 2:
        def tot(p):
            rs = [r for r in rows if str(r.get("period")) == p]
            sp = sum(r["spend"] for r in rs)
            rv = [r for r in rs if r.get("revenue") is not None]
            cv = [r for r in rs if r.get("conversions") is not None]
            roas = (sum(r["revenue"] for r in rv) / sum(r["spend"] for r in rv)) if rv and sum(r["spend"] for r in rv) else None
            conv = sum(r["conversions"] for r in cv) if cv else None
            cpa = (sum(r["spend"] for r in cv) / conv) if cv and conv else None
            return sp, (sum(r["revenue"] for r in rv) if rv else None), roas, conv, cpa
        a, c = tot(periods[-2]), tot(periods[-1])
        cmp_ = {"available": True, "previousLabel": periods[-2], "currentLabel": periods[-1], "rows": [
            _row("Ad spend", a[0], c[0], cur or "currency", 0), _row("Attributed revenue", a[1], c[1], cur or "currency", 1), _row("ROAS (not a profit figure)", a[2], c[2], "x", 1),
            _row("Conversions", a[3], c[3], "conversions", 1), _row("Cost per acquisition", a[4], c[4], cur or "currency", -1)]}
    return b, "; ".join(parts) + ".", _span([r.get("period") for r in rows]), cmp_


def _governance(rows, res, cur, ds, profile):
    b = _B()
    items, counts = res["items"], res["counts"]
    n = len(items)
    on = counts.get("on_track", 0)
    b.find(f"{on} of {n} KPIs are on track; {counts.get('at_risk', 0)} at risk (within 10% of target), {counts.get('off_track', 0)} off track, {counts.get('no_value', 0)} without a current value.")
    for i in items:
        u = f" {i['unit']}" if i.get("unit") else ""
        if i["status"] == "on_track":
            b.pos(f"{i['kpi']} is on track ({i['current']}{u} against a target of {i['target']}{u}).", _ev(i["kpi"], i["current"], i.get("unit") or ""))
        elif i["status"] in ("off_track", "at_risk"):
            b.risk(f"{i['kpi']} is {'off track' if i['status'] == 'off_track' else 'at risk'}: {i['current']}{u} against a target of {i['target']}{u}" + (f" (owner {i['owner']})" if i.get("owner") else "") + ".",
                   "medium" if i["status"] == "off_track" else "low", _ev(i["kpi"], i["current"], i.get("unit") or ""))
            b.act(f"Agree a recovery step for '{i['kpi']}'" + (f" with {i['owner']}" if i.get("owner") else " and name an owner") + ".")
        else:
            b.miss(f"current_value ({i['kpi']})", "status against target")
    b.limits += ["Status uses the direction you set per KPI (higher is assumed better when none is set); 'at risk' means within 10% of target (module rule).",
                 "The register holds one current value per KPI; there is no history to compare."]
    return b, f"{on} of {n} KPIs are on track; {counts.get('off_track', 0)} off track, {counts.get('at_risk', 0)} at risk.", None, _no("The KPI register holds one current value per KPI and no earlier values, so a period comparison is not available.")


def _journey(rows, res, cur, ds, profile):
    b = _B()
    S = res["stages"]
    first, last = S[0], S[-1]
    b.find(f"{first['users']:,} people entered at '{first['stage']}' and {last['users']:,} reached '{last['stage']}' ({_p(last['fromFirstPct'])} of the first stage).")
    for s in S[1:]:
        b.find(f"{s['stage']}: {_p(s['stepConversionPct'])} continued from the previous stage ({_p(s['dropOffPct'])} dropped out).")
    parts = [f"{_p(last['fromFirstPct'])} of those at '{first['stage']}' reach '{last['stage']}'"]
    w = next((s for s in S if s["stage"] == res.get("largestDropOff")), None)
    if w:
        parts.append(f"largest drop-off at '{w['stage']}' ({_p(w['dropOffPct'])})")
        sev = "high" if w["dropOffPct"] >= 75 else "medium" if w["dropOffPct"] >= 50 else None
        if sev:
            b.risk(f"Largest drop-off at '{w['stage']}': {_p(w['dropOffPct'])} of the previous stage did not continue (flagged from 50%; {RULE}).", sev, _ev("Drop-off", w["dropOffPct"], "%"))
        b.act(f"Look at what happens at '{w['stage']}' (wait time, price shown, form length); it is the stage where the most people leave.")
    best = max(S[1:], key=lambda s: s["stepConversionPct"]) if len(S) > 1 else None
    if best and best["stepConversionPct"] >= 70:
        b.pos(f"'{best['stage']}' keeps {_p(best['stepConversionPct'])} of the previous stage ({RULE}: 70% or more).", _ev("Step conversion", best["stepConversionPct"], "%"))
    b.limits += ["Counts are the numbers you entered per stage; the same people are assumed to be followed through the stages.", "Why people drop out is not in the data."]
    return b, "; ".join(parts) + ".", None, _no("The funnel is a single snapshot of stages, not periods; a period comparison is not available.")


def _voc(rows, res, cur, ds, profile):
    b = _B()
    T = res["themes"]
    low, high = T[0], T[-1]
    b.find(f"{len(T)} theme(s). Lowest: {low['theme']} at {_p(low['scorePct'])} of the scale; highest: {high['theme']} at {_p(high['scorePct'])}.")
    for t in T:
        r = f" ({t['responses']:,} responses)" if t.get("responses") else ""
        b.find(f"{t['theme']}: {t['averageScore']:.2f} of {t['scaleMax']:g}{r}.")
        if t["scorePct"] < 60:
            b.risk(f"{t['theme']} scores {_p(t['scorePct'])} of the scale, below 60% ({RULE}).", "high" if t["scorePct"] < 50 else "medium", _ev(t["theme"], t["scorePct"], "% of scale"))
            b.act(f"Collect specific examples for '{t['theme']}' (the scores do not say why it is low) and name an owner.")
        elif t["scorePct"] >= 80:
            b.pos(f"{t['theme']} scores {_p(t['scorePct'])} of the scale (80% or more; {RULE}).", _ev(t["theme"], t["scorePct"], "% of scale"))
    if not any(r.get("scale_max") for r in rows):
        b.limits.append("No scale_max was entered, so a 1-5 scale is assumed.")
    b.limits += ["Only aggregated scores are analysed; no free text is read.", "Scores of themes with few responses can swing; response counts are shown where entered."]
    b.missing += _gaps(rows, {"responses": "weighting by number of responses", "scale_max": "percent of scale"})
    return b, f"Lowest theme: {low['theme']} ({_p(low['scorePct'])} of scale); highest: {high['theme']} ({_p(high['scorePct'])} of scale).", None, _no("Scores are a single snapshot per theme; a period comparison is not available.")


def _behavior(rows, res, cur, ds, profile):
    from . import cohort as co
    b = _B()
    an = co.analyse(rows)
    C = an["cohorts"]
    b.extra["cohortAnalysis"] = an
    for sk in an["skipped"]:
        b.miss(f"period_offset 0 ({sk['cohort']})", "retention for this cohort")
    for c in C:
        k = c["lastOffset"]
        if k:
            b.find(f"Cohort {c['cohort']} (n = {c['size']:,.0f}): {_p(c['retentionPct'][k])} still active at period {k}.", "calculated", _ev(f"{c['cohort']} retention at period {k}", c["retentionPct"][k], "%"))
        else:
            b.find(f"Cohort {c['cohort']} (n = {c['size']:,.0f}) has only its starting period.")
        if c["missingOffsets"]:
            b.limits.append(f"Cohort {c['cohort']} has no observation for period(s) {', '.join(map(str, c['missingOffsets']))}; these are treated as not observed, never as zero.")
        r1 = c["retentionPct"].get(1)
        if r1 is not None:
            if r1 < 50:
                b.risk(f"Cohort {c['cohort']} keeps {_p(r1)} after one period, below 50% ({RULE}); the cohort has {c['size']:,.0f} customers, so one customer is {c['onePersonPp']:.1f} pp.", "medium", _ev(f"{c['cohort']} retention at period 1", r1, "%"))
                b.act(f"Look at what the cohort {c['cohort']} experienced in its first period (onboarding, first visit follow-up).")
            elif r1 >= 70:
                b.pos(f"Cohort {c['cohort']} keeps {_p(r1)} after one period (70% or more; {RULE}).", _ev(f"{c['cohort']} retention at period 1", r1, "%"))
    P = {p["offset"]: p for p in an["periods"]}
    for k, p in sorted(P.items()):
        if p["eligibleCohorts"] and k <= 3:               # periods 1-3 are shown; all periods are in context.cohortAnalysis
            note = "" if p["eligibleCohorts"] > 1 else " (a single cohort: no average across cohorts is possible)"
            b.find(f"Period {k}: {p['eligibleCohorts']} eligible cohort(s) ({', '.join(p['cohorts'])}); average retention {_p(p['unweightedAvgPct'])} unweighted and {_p(p['weightedAvgPct'])} size-weighted "
                   f"({p['totalActive']:,.0f} of {p['totalStart']:,.0f} customers){note}. Cohorts not yet observed at this period are not eligible and are not counted as zero.", "calculated",
                   _ev(f"Unweighted retention, period {k}", p["unweightedAvgPct"], "%"), _ev(f"Weighted retention, period {k}", p["weightedAvgPct"], "%"))
    for cc in an["cohortChanges"][-1:]:                 # the latest pair of consecutive cohorts; earlier pairs stay in context.cohortAnalysis
        sz = f"{cc['sizeFrom']:,.0f} to {cc['sizeTo']:,.0f} ({cc['sizeChange']:+,.0f}, {_p(cc['sizeRelPct'], True)})" if cc["sizeRelPct"] is not None else f"{cc['sizeFrom']:,.0f} to {cc['sizeTo']:,.0f}"
        b.find(f"Cohort size {cc['from']} to {cc['to']}: {sz}. This is the number of customers that started in each cohort.", "calculated", _ev("Cohort size change", cc["sizeChange"], "customers"))
        if cc["sizeChange"] < 0:
            b.possible(f"A smaller {cc['to']} cohort ({cc['sizeTo']:,.0f} against {cc['sizeFrom']:,.0f}) could be consistent with fewer customers being acquired in that period, or with a change in how customers are assigned to cohorts.",
                       "New-customer counts and marketing spend per period in the Unit economics and Campaign modules.", "Cohort sizes that match earlier periods once cohort assignment is checked.",
                       _ev("Cohort size change", cc["sizeChange"], "customers"))
        for o in cc["byOffset"]:
            nmin = min(cc["sizeFrom"], cc["sizeTo"])
            one = 100 / nmin
            ev = [_ev(f"Retention {cc['from']}, period {o['offset']}", o["from"], "%"), _ev(f"Retention {cc['to']}, period {o['offset']}", o["to"], "%"), _ev("Change", o["pp"], "pp")]
            b.find(f"Retention after {o['offset']} period(s), {cc['from']} to {cc['to']}: {_p(o['from'])} to {_p(o['to'])}, {o['pp']:+.1f} pp absolute and {_p(o['relPct'], True)} relative "
                   f"(cohort sizes {cc['sizeFrom']:,.0f} and {cc['sizeTo']:,.0f}; one customer is about {one:.1f} pp, so {abs(o['pp']):.1f} pp is roughly {abs(o['pp']) / one:.1f} customer(s) of the smaller cohort).", "calculated", *ev)
            if o["pp"] > 0:
                b.pos(f"Retention after {o['offset']} period(s) rose from {_p(o['from'])} to {_p(o['to'])} ({o['pp']:+.1f} pp, {_p(o['relPct'], True)} relative) between cohorts {cc['from']} and {cc['to']}. "
                      f"With cohorts of {cc['sizeFrom']:,.0f} and {cc['sizeTo']:,.0f} customers this is a tentative improvement, not proof of a lasting trend.", *ev)
            elif o["pp"] < 0:
                b.find(f"Retention after {o['offset']} period(s) fell {abs(o['pp']):.1f} pp between cohorts {cc['from']} and {cc['to']}; with two cohorts this is an observation to monitor.", "calculated", *ev)
    for t in [t for t in an["retentionTrends"] if t["offset"] <= 3]:
        b.find(f"Retention after {t['offset']} period(s) across {len(t['cohorts'])} cohorts ({', '.join(t['cohorts'])}): {' -> '.join(_p(v) for v in t['values'])}; "
               f"first to last {t['firstToLastPp']:+.1f} pp ({t['direction']}).", "calculated", _ev("First to last change", t["firstToLastPp"], "pp"))
    # a cohort that has been followed over several periods: cumulative decline, per-period churn and where the loss happened
    deep = sorted([c for c in C if len([k for k in c["retentionPct"] if k > 0]) >= 2], key=lambda c: (c["lastOffset"], c["cohort"]))[-2:]    # the 2 longest-observed cohorts
    for c in sorted(deep, key=lambda c: c["cohort"]):
        ks = sorted(k for k in c["retentionPct"] if k > 0)
        if len(ks) >= 2:
            last_k = ks[-1]
            lost_total = c["size"] - c["observed"][last_k]
            lost_first = c["size"] - c["observed"][ks[0]] if ks[0] == 1 else None
            parts = [f"period {k}: {_p(c['stepChurnPct'][k])}" for k in ks if k in c["stepChurnPct"]]
            b.find(f"Cohort {c['cohort']} (n = {c['size']:,.0f}) fell from {_p(c['retentionPct'][ks[0]])} at period {ks[0]} to {_p(c['retentionPct'][last_k])} at period {last_k} "
                   f"({c['retentionPct'][last_k] - c['retentionPct'][ks[0]]:+.1f} pp, {_p(co.rel(c['retentionPct'][ks[0]], c['retentionPct'][last_k]), True)} relative). "
                   f"Churn per period (share of the previous period's active customers no longer active): {'; '.join(parts)}. Cumulative retention can only stay level or fall, so a decline over time is expected; the question is how fast.",
                   "calculated", _ev(f"{c['cohort']} retention at period {last_k}", c["retentionPct"][last_k], "%"))
            if lost_first is not None and lost_total > 0:
                share = lost_first / lost_total * 100
                b.find(f"For cohort {c['cohort']}, {lost_first:,.0f} of the {lost_total:,.0f} customers lost by period {last_k} ({_p(share)}) were lost in the first period.", "calculated", _ev("Share of loss in first period", share, "%"))
                if share >= 50:
                    b.act(f"Check onboarding and the first period of the customer relationship: most of the customers lost from cohort {c['cohort']} left in period 1.", "short",
                          f"{_p(share)} of the loss by period {last_k} happened in period 1.")
            others_ = [x for x in C if x["cohort"] != c["cohort"] and last_k not in x["retentionPct"]]
            b.find(f"Cohort {c['cohort']} retention is {_p(c['retentionPct'][last_k])} after {last_k} periods (n = {c['size']:,.0f}). This is an observation to monitor, not a risk finding: it is a single cohort, "
                   + (f"no other cohort has been observed at period {last_k} for comparison, " if others_ else "") + "and a decline over time is expected, so no deterioration is declared.",
                   "calculated", _ev(f"{c['cohort']} retention at period {last_k}", c["retentionPct"][last_k], "%"))
            if others_:
                b.act(f"Track {', '.join(x['cohort'] for x in others_)} at period {last_k} when it is observed, and compare with {c['cohort']} before drawing a conclusion.", "long",
                      f"Only {c['cohort']} has been observed at period {last_k}.")
            if others_:
                b.limits.append(f"Period {last_k} is observed only for cohort {c['cohort']}; {', '.join(x['cohort'] for x in others_)} not yet observed there (not eligible, not zero).")
            b.possible(f"The cohort {c['cohort']} reaching {_p(c['retentionPct'][last_k])} at period {last_k} could be consistent with weak onboarding or with an acquisition mix that includes low-intent customers.",
                       "Retention by acquisition channel or first-product within the cohort, and activity in the first period.", f"Other cohorts showing the same shape at period {last_k}, which would point to a normal retention curve.",
                       _ev(f"{c['cohort']} retention at period {last_k}", c["retentionPct"][last_k], "%"))
            small = " Small cohorts make percentages volatile: n is stated for every cohort." if c["size"] < 200 else ""
            b.limits.append(f"Cohort {c['cohort']} has n = {c['size']:,.0f}: one customer equals {c['onePersonPp']:.1f} pp.{small}")
    # early-warning rules (leading indicators)
    tr1 = next((t for t in an["retentionTrends"] if t["offset"] == 1), None)
    if tr1 and len(tr1["cohorts"]) >= 3:
        b.ew("behavior_consecutive_decline", "period-1 retention lower in each of the last 3 consecutive cohorts", "triggered" if tr1["consecutiveDecline"] else "not_triggered",
             f"Period-1 retention fell cohort after cohort: {' -> '.join(_p(v) for v in tr1['values'])} ({', '.join(tr1['cohorts'])})." if tr1["consecutiveDecline"] else None,
             _ev("First to last", tr1["firstToLastPp"], "pp"))
    else:
        b.ew("behavior_consecutive_decline", "period-1 retention lower in each of the last 3 consecutive cohorts", "not_enough_data")
    sm = [c for c in C if c["small"]]
    b.ew("behavior_small_cohorts", "a cohort has fewer than 30 customers (percentages are volatile)", "triggered" if sm else "not_triggered",
         f"Cohort(s) {', '.join(c['cohort'] for c in sm)} have fewer than 30 customers; their percentages can swing by several pp from one customer." if sm else None, sev="low")
    sizes = [(c["cohort"], c["size"]) for c in C]
    if len(sizes) >= 3:
        trig = sizes[-1][1] < sizes[-2][1] < sizes[-3][1]
        b.ew("behavior_shrinking_cohorts", "cohort size lower in each of the last 2 comparisons", "triggered" if trig else "not_triggered",
             f"Cohort size fell two cohorts in a row ({', '.join(f'{n}: {x:,.0f}' for n, x in sizes[-3:])}): fewer customers are entering." if trig else None, sev="low")
    else:
        b.ew("behavior_shrinking_cohorts", "cohort size lower in each of the last 2 comparisons", "not_enough_data")
    ok = [c for c in C if c["retentionPct"].get(1) is not None]
    if ok:
        p1 = P[1]
        summ = (f"{len(C)} cohort(s) with retention; after one period {_p(p1['unweightedAvgPct'])} unweighted and {_p(p1['weightedAvgPct'])} size-weighted average over {p1['eligibleCohorts']} eligible cohort(s)")
        if an["cohortChanges"]:
            cc = [x for x in an["cohortChanges"] if any(o["offset"] == 1 for o in x["byOffset"])]
            if cc:
                cc = cc[-1]
                o = next(o for o in cc["byOffset"] if o["offset"] == 1)
                summ += f"; period-one retention {cc['from']} to {cc['to']} {_p(o['from'])} to {_p(o['to'])} ({o['pp']:+.1f} pp, {_p(o['relPct'], True)} relative), cohort size {cc['sizeFrom']:,.0f} to {cc['sizeTo']:,.0f}"
    else:
        summ = f"{len(C)} cohort(s) with retention data; no cohort has a period-1 observation yet."
    b.limits += ["Retention is active users divided by the cohort's starting users; why users leave is not in the data.", "Small cohorts give unstable percentages.",
                 "Averages over cohorts use only the cohorts observed in that period; later periods rest on fewer, older cohorts, so averages at different periods are not directly comparable (changes between periods are computed on the same cohorts)."]
    cmp_ = _no("A comparison needs at least 2 cohorts with a shared period offset.")
    comparable = [x for x in an["cohortChanges"] if x["byOffset"]]
    if comparable:
        x = comparable[-1]
        cmp_ = {"available": True, "previousLabel": str(x["from"]), "currentLabel": str(x["to"]), "rows": [_row("Cohort size", x["sizeFrom"], x["sizeTo"], "users", 1)] +
                [_row(f"Retention at period {o['offset']}", o["from"], o["to"], "%", 1, True) for o in x["byOffset"]]}
        if an["periodChanges"]:
            cmp_["betweenPeriods"] = an["periodChanges"]
    return b, summ + ".", None, cmp_


# ------------------------------------------------------------------ contextual (cross-metric) layers, one per module
def _ctx_risk(b, rows, res, cur):
    years = res["years"]

    def v(y, i):
        m = next((m for m in y["ratios"] if m["id"] == i), None)
        return m["value"] if m and m["available"] else None
    L = years[0]
    per = L["period"]
    cr, er, de, nm, om, ic = (v(L, i) for i in ("current_ratio", "equity_ratio", "debt_to_equity", "net_margin", "operating_margin", "interest_coverage"))
    prof = nm if nm is not None else om
    if cr is not None and er is not None and prof is not None:
        liq_ok, lev_ok, prof_ok = cr >= 1.0, er >= 0.2, prof > 0
        ev = [_ev("Current ratio", cr, "x"), _ev("Equity ratio", er * 100, "%"), _ev("Net margin" if nm is not None else "Operating margin", prof * 100, "%")]
        head = f"{per}: current ratio {cr:.2f}, equity ratio {er * 100:.1f}%, {'net' if nm is not None else 'operating'} margin {prof * 100:.1f}%."
        if liq_ok and lev_ok and prof_ok:
            b.pos(f"{head} Liquidity, leverage and profitability point in the same direction (all above the rule-of-thumb levels; {RULE}).", *ev)
        elif not liq_ok and lev_ok and prof_ok:
            b.find(f"{head} Short-term liquidity is below 1.0 while equity is solid and the result is positive: the tension is about the timing of short-term liabilities against receipts rather than about overall solvency on these figures. "
                   "A weak current ratio is therefore read together with the buffers, not on its own.", "calculated", *ev)
        elif liq_ok and not lev_ok:
            b.find(f"{head} Liquidity is adequate but the equity ratio is below 20%: the buffer against a weaker result is thin.", "calculated", *ev)
        elif prof_ok and (not liq_ok or not lev_ok):
            b.find(f"{head} Profitability is positive but liquidity or leverage is outside the rule-of-thumb range; profit does not by itself cover short-term obligations.", "calculated", *ev)
        elif not prof_ok and (not liq_ok or not lev_ok):
            b.risk(f"{head} A negative result combined with weak liquidity or leverage: the weaknesses compound each other, so this combination is rated higher than each ratio alone.", "high", *ev)
            b.act("Prepare a cash and financing plan with your accountant or bank before the next closing; loss, liquidity and leverage are all weak in the latest year.", "short", head)
        else:
            b.find(f"{head} Liquidity and leverage are within the rule-of-thumb range, while the result is not positive.", "calculated", *ev)
    else:
        b.miss("current assets/liabilities, equity and a result figure", "the combined liquidity, leverage and profitability reading")
    if len(years) >= 2:
        Y, Pv = years[0], years[1]
        d = {i: (v(Pv, i), v(Y, i)) for i in ("current_ratio", "liabilities_to_assets", "net_margin", "equity_ratio", "interest_coverage")}
        worse = []
        if None not in d["current_ratio"] and d["current_ratio"][1] < d["current_ratio"][0]:
            worse.append(f"current ratio {d['current_ratio'][0]:.2f} to {d['current_ratio'][1]:.2f}")
        if None not in d["liabilities_to_assets"] and d["liabilities_to_assets"][1] > d["liabilities_to_assets"][0]:
            worse.append(f"liabilities/assets {d['liabilities_to_assets'][0] * 100:.1f}% to {d['liabilities_to_assets'][1] * 100:.1f}%")
        if None not in d["net_margin"] and d["net_margin"][1] < d["net_margin"][0]:
            worse.append(f"net margin {d['net_margin'][0] * 100:.1f}% to {d['net_margin'][1] * 100:.1f}%")
        known = sum(1 for x in d.values() if None not in x) >= 3
        trig = len(worse) >= 2
        b.ew("risk_multi_ratio_deterioration", "at least 2 of liquidity, leverage and net margin moved the wrong way between the two latest years", "triggered" if trig else ("not_triggered" if known else "not_enough_data"),
             f"Between {Pv['period']} and {Y['period']}: {'; '.join(worse)}. Several dimensions worsened together." if trig else None, sev="medium")
        zc, z0 = Y["altman"], Pv["altman"]
        if zc["available"] and z0["available"]:
            trig = zc["zone"] != z0["zone"] and ["safe", "grey", "distress"].index(zc["zone"]) > ["safe", "grey", "distress"].index(z0["zone"])
            b.ew("risk_zone_downgrade", "Altman Z'' moved to a weaker zone between the two latest years", "triggered" if trig else "not_triggered",
                 f"Z'' moved from the {z0['zone']} zone ({z0['value']:.2f}, {Pv['period']}) to the {zc['zone']} zone ({zc['value']:.2f}, {Y['period']}); a screening signal, not a prediction." if trig else None,
                 _ev("Z'' now", zc["value"], "score"), sev="medium")
        else:
            b.ew("risk_zone_downgrade", "Altman Z'' moved to a weaker zone between the two latest years", "not_enough_data")
        ci = d["interest_coverage"]
        if None not in ci:
            trig = ci[1] < 2 and ci[1] < ci[0]
            b.ew("risk_interest_coverage_falling", "interest coverage below 2.0x and lower than the year before", "triggered" if trig else "not_triggered",
                 f"Interest coverage fell from {ci[0]:.1f}x to {ci[1]:.1f}x and is below 2.0x ({RULE})." if trig else None, _ev("Interest coverage", ci[1], "x"), sev="medium")
        else:
            b.ew("risk_interest_coverage_falling", "interest coverage below 2.0x and lower than the year before", "not_enough_data")
        by = {str(r["period"]): r for r in rows}
        r0, r1 = by.get(str(Pv["period"]), {}), by.get(str(Y["period"]), {})
        rg, ng = _g(r0.get("revenue"), r1.get("revenue")), _g(r0.get("net_income"), r1.get("net_income")) if (r0.get("net_income") or 0) > 0 else None
        if rg is not None and ng is not None:
            b.find(f"{Pv['period']} to {Y['period']}: revenue {_p(rg, True)} and net income {_p(ng, True)}" + (" - earnings grew faster than revenue (better margin)." if ng > rg + TOL else " - earnings grew more slowly than revenue (margin narrowed)." if ng < rg - TOL else "."),
                   "calculated", _ev("Revenue growth", rg, "%"), _ev("Net income growth", ng, "%"))
        if d["current_ratio"][0] is not None and d["current_ratio"][1] is not None and d["current_ratio"][1] < d["current_ratio"][0] and rg is not None and rg > 0:
            b.possible(f"A lower current ratio ({d['current_ratio'][0]:.2f} to {d['current_ratio'][1]:.2f}) in a year of revenue growth ({_p(rg, True)}) could be consistent with growth financed by short-term liabilities or an inventory build-up.",
                       "Balance-sheet detail: payables, short-term borrowing and inventory in both years.", "Current assets growing in line with liabilities, or a one-off payment before year end.")
    else:
        for rid, rule in (("risk_multi_ratio_deterioration", "at least 2 of liquidity, leverage and net margin moved the wrong way between the two latest years"),
                          ("risk_zone_downgrade", "Altman Z'' moved to a weaker zone between the two latest years"), ("risk_interest_coverage_falling", "interest coverage below 2.0x and lower than the year before")):
            b.ew(rid, rule, "not_enough_data")
    if cr is not None and cr < 1 and prof is not None and prof > 0:
        b.possible(f"A current ratio below 1.0 together with a positive result in {per} could be consistent with profits being tied up in non-current assets or paid out, rather than held as liquid assets.",
                   "Cash-flow statement and the split of assets between current and non-current items.", "Large receipts due shortly after year end.")


def _ctx_pricing(b, rows, res, cur):
    P = res["products"]
    tot = sum(p["revenue"] for p in P) or 0
    byp: dict = {}
    for r in rows:
        byp.setdefault(r["product"], []).append(r)
    for name, rs in byp.items():
        if len(rs) < 2:
            continue
        a, c = rs[0], rs[-1]
        dp, dq = _g(a["price"], c["price"]), _g(a["quantity"], c["quantity"])
        ra, rc = a["price"] * a["quantity"], c["price"] * c["quantity"]
        drv = _g(ra, rc)
        if None in (dp, dq, drv):
            continue
        ev = [_ev(f"{name} price change", dp, "%"), _ev(f"{name} volume change", dq, "%"), _ev(f"{name} revenue change", drv, "%")]
        head = f"{name}, first to last of {len(rs)} observations (as entered): price {_p(dp, True)} ({a['price']:g} to {c['price']:g}), volume {_p(dq, True)} ({a['quantity']:g} to {c['quantity']:g}), revenue at those figures {_p(drv, True)}"
        marg = None
        if a.get("unit_cost") is not None and c.get("unit_cost") is not None:
            ma, mc = (a["price"] - a["unit_cost"]), (c["price"] - c["unit_cost"])
            mpa, mpc = ma / a["price"] * 100, mc / c["price"] * 100
            tca, tcc = ma * a["quantity"], mc * c["quantity"]
            marg = (mpa, mpc, tca, tcc)
            head += f"; unit margin {_p(mpa)} to {_p(mpc)}, total contribution {_money(tca, cur)} to {_money(tcc, cur)}"
            ev.append(_ev(f"{name} unit margin change", mpc - mpa, "pp"))
        b.find(head + ".", "calculated", *ev)
        if dp > TOL and dq < -TOL:
            if drv > 0:
                b.pos(f"{name}: the price rise ({_p(dp, True)}) outweighed the volume decline ({_p(dq, True)}), so revenue at the entered figures rose {_p(drv, True)}. "
                      f"Revenue alone does not show whether customers are being lost: watch volume.", *ev)
            else:
                b.risk(f"{name}: volume fell ({_p(dq, True)}) by more than the price rose ({_p(dp, True)}), so revenue at the entered figures fell {_p(drv, True)}.", "medium", *ev)
                b.act(f"Review the latest price step for {name}: volume fell by more than the price rose.", "short", f"Volume {_p(dq, True)} against price {_p(dp, True)}.")
            b.possible(f"{name}: volume falling after price rises could be consistent with customers responding to price; it could equally reflect seasonality or other changes in the same period.",
                       "Competitor prices and sales by period around each price change; the elasticity estimate when at least 6 observations with 4 different prices exist.", "Volume falling by the same amount in products whose price did not change.", *ev)
        elif dp > TOL and dq >= -TOL:
            b.pos(f"{name}: price {_p(dp, True)} with volume {_p(dq, True)}: the price rise did not coincide with a volume loss in these observations.", *ev)
        if marg and a.get("unit_cost") and c.get("unit_cost"):
            dc = _g(a["unit_cost"], c["unit_cost"])
            if dc is not None and dc > dp + TOL:
                b.risk(f"{name}: unit cost rose {_p(dc, True)} against price {_p(dp, True)}; the unit margin narrowed from {_p(marg[0])} to {_p(marg[1])}.", "medium", _ev(f"{name} unit cost change", dc, "%"), _ev(f"{name} price change", dp, "%"))
        if len(rs) >= 3:
            r3 = rs[-3:]
            up = r3[1]["price"] > r3[0]["price"] and r3[2]["price"] > r3[1]["price"]
            down = r3[1]["quantity"] < r3[0]["quantity"] and r3[2]["quantity"] < r3[1]["quantity"]
            b.ew(f"pricing_price_up_volume_down:{name}", f"{name}: price raised and volume lower in each of the last 2 observations", "triggered" if up and down else "not_triggered",
                 f"{name}: price rose twice in a row ({r3[0]['price']:g}, {r3[1]['price']:g}, {r3[2]['price']:g}) while volume fell each time ({r3[0]['quantity']:g}, {r3[1]['quantity']:g}, {r3[2]['quantity']:g}). "
                 "Further increases may reduce revenue if the pattern continues; observations are in the order entered." if up and down else None, *ev, sev="medium")
        else:
            b.ew(f"pricing_price_up_volume_down:{name}", f"{name}: price raised and volume lower in each of the last 2 observations", "not_enough_data")
    if tot > 0 and len(P) >= 2:
        top = max(P, key=lambda p: p["revenue"])
        share = top["revenue"] / tot * 100
        b.find(f"{top['product']} accounts for {_p(share)} of revenue at the entered prices and quantities ({_money(top['revenue'], cur)} of {_money(tot, cur)}).", "calculated", _ev("Top product share", share, "%"))
        b.ew("pricing_concentration", "one product accounts for at least 50% of revenue at the entered prices", "triggered" if share >= 50 else "not_triggered",
             f"{top['product']} is {_p(share)} of revenue at the entered figures: results depend heavily on one price/volume pair." if share >= 50 else None, _ev("Top product share", share, "%"), sev="low")
        costed = [p for p in P if p["marginPct"] is not None and p["contribution"] is not None]
        if len(costed) >= 2:
            tc = sum(p["contribution"] for p in costed)
            bestc = max(costed, key=lambda p: p["contribution"])
            if tc > 0:
                b.find(f"By total contribution (unit margin x units), {bestc['product']} leads with {_p(bestc['contribution'] / tc * 100)} of the {_money(tc, cur)} contribution of costed products, "
                       f"while its unit margin is {_p(bestc['marginPct'])}: unit margin and total contribution can rank products differently.", "calculated", _ev("Top contribution share", bestc["contribution"] / tc * 100, "%"))
    else:
        b.ew("pricing_concentration", "one product accounts for at least 50% of revenue at the entered prices", "not_enough_data")
    b.limits.append("Observations are read in the order entered (no dates); a rising or falling price in that order is not a time series.")


def _ctx_ue(b, rows, res, cur):
    rows = sorted(rows, key=lambda r: r["period"])
    M = {m["id"]: m["value"] for m in res["metrics"]}

    def cac(r): return None if r.get("marketing_spend") is None or not r.get("new_customers") else r["marketing_spend"] / r["new_customers"]
    def arpu(r): return r["revenue"] / r["active_customers"] if r.get("active_customers") else None
    def churn(r): return None if r.get("churned_customers") is None or not r.get("active_customers") else r["churned_customers"] / r["active_customers"] * 100
    cm = M.get("contribution_margin")
    if len(rows) >= 2:
        a, c = rows[-2], rows[-1]
        lab = f"{a['period']} to {c['period']}"
        ca, cc_, aa, ac = cac(a), cac(c), arpu(a), arpu(c)
        dcac, darpu = _g(ca, cc_), _g(aa, ac)
        if dcac is not None and darpu is not None:
            ev = [_ev("CAC change", dcac, "%"), _ev("Revenue per active customer change", darpu, "%")]
            txt = f"{lab}: CAC {_p(dcac, True)} ({ca:,.0f} to {cc_:,.0f}{(' ' + cur) if cur else ''}) and revenue per active customer {_p(darpu, True)} ({aa:,.0f} to {ac:,.0f})"
            if cm:
                pa, pc = ca / (aa * cm), cc_ / (ac * cm)
                txt += f"; the CAC payback proxy (CAC / (revenue per customer x average contribution margin)) moved from {pa:.1f} to {pc:.1f} periods (estimate)"
                ev.append(_ev("Payback proxy", pc, "periods"))
            b.find(txt + (". Estimate: rests on average margin and constant behaviour." if cm else "."), "estimated" if cm else "calculated", *ev)
            if dcac > TOL and darpu > dcac + TOL:
                b.pos(f"Acquisition became costlier ({_p(dcac, True)}) but each customer yields more ({_p(darpu, True)}): the rise in CAC is outweighed, so a CAC increase is not read as negative on its own.", *ev)
            elif dcac > TOL and darpu < dcac - TOL:
                b.risk(f"CAC rose {_p(dcac, True)} while revenue per active customer moved {_p(darpu, True)}: acquisition is getting costlier without a matching rise in what customers yield.", "medium", *ev)
            elif dcac < -TOL and darpu >= 0:
                b.pos(f"CAC fell {_p(abs(dcac))} while revenue per active customer moved {_p(darpu, True)}: acquisition is more efficient and customers are not yielding less.", *ev)
            if dcac > TOL:
                sp, nw = _g(a.get("marketing_spend"), c.get("marketing_spend")), _g(a.get("new_customers"), c.get("new_customers"))
                if sp is not None and nw is not None and sp > nw:
                    b.possible(f"CAC rising because spend grew ({_p(sp, True)}) faster than new customers ({_p(nw, True)}) could be consistent with diminishing returns on additional marketing spend.",
                               "Spend and conversions per channel over time (Campaign module) and an incremental test of added budget.", "New customers lagging spend by one period only (timing).")
        da, dc_ = churn(a), churn(c)
        if da is not None and dc_ is not None:
            b.find(f"{lab}: churn {_p(da)} to {_p(dc_)} ({dc_ - da:+.1f} pp).", "calculated", _ev("Churn change", dc_ - da, "pp"))
        if c.get("new_customers") is not None and c.get("churned_customers") is not None:
            net = c["new_customers"] - c["churned_customers"]
            b.find(f"In {c['period']}: {c['new_customers']:,.0f} new customers against {c['churned_customers']:,.0f} lost (net {net:+,.0f}).", "calculated", _ev("Net customer change", net, "customers"))
            b.ew("ue_net_customer_loss", "more customers lost than won in the latest period", "triggered" if net < 0 else "not_triggered",
                 f"More customers were lost ({c['churned_customers']:,.0f}) than won ({c['new_customers']:,.0f}) in {c['period']}: the customer base is shrinking." if net < 0 else None, _ev("Net customer change", net, "customers"), sev="high")
        else:
            b.ew("ue_net_customer_loss", "more customers lost than won in the latest period", "not_enough_data")
    else:
        b.ew("ue_net_customer_loss", "more customers lost than won in the latest period", "not_enough_data")
    if len(rows) >= 3:
        t = rows[-3:]
        cs = [cac(r) for r in t]
        trig = None not in cs and cs[0] < cs[1] < cs[2]
        b.ew("ue_cac_rising", "CAC higher in each of the last 2 comparisons", "triggered" if trig else "not_triggered",
             f"CAC rose two periods in a row: {cs[0]:,.0f}, {cs[1]:,.0f}, {cs[2]:,.0f} ({t[0]['period']} to {t[2]['period']})." if trig else None, _ev("Latest CAC", cs[2], cur or "currency"), sev="medium")
        ch = [churn(r) for r in t]
        trig = None not in ch and ch[0] < ch[1] < ch[2]
        b.ew("ue_churn_rising", "churn higher in each of the last 2 comparisons", "triggered" if trig else "not_triggered",
             f"Churn rose two periods in a row: {_p(ch[0])}, {_p(ch[1])}, {_p(ch[2])} ({t[0]['period']} to {t[2]['period']})." if trig else None, _ev("Latest churn", ch[2], "%"), sev="medium")
    else:
        b.ew("ue_cac_rising", "CAC higher in each of the last 2 comparisons", "not_enough_data")
        b.ew("ue_churn_rising", "churn higher in each of the last 2 comparisons", "not_enough_data")
    if M.get("ltv_to_cac") is not None and M.get("payback_periods") is not None:
        b.find(f"Estimate. Read together: estimated LTV:CAC {M['ltv_to_cac']:.2f}x and CAC payback {M['payback_periods']:.1f} periods describe the same economics; if one is weak and the other strong, check the churn and margin inputs behind them.", "estimated",
               _ev("LTV:CAC", M["ltv_to_cac"], "x"), _ev("Payback", M["payback_periods"], "periods"))


def _ctx_campaign(b, rows, res, cur):
    C = res["channels"]
    spend = sum(c["spend"] for c in C)
    if spend:
        low = [c for c in C if c["roas"] is not None and c["roas"] < 1]
        if low:
            share = sum(c["spend"] for c in low) / spend * 100
            b.find(f"{_p(share)} of ad spend ({_money(sum(c['spend'] for c in low), cur)} of {_money(spend, cur)}) sits in channel(s) whose attributed revenue is below their spend: {', '.join(c['channel'] for c in low)}. "
                   "ROAS below 1 is not a loss figure by itself, because attribution and later purchases are not captured.", "calculated", _ev("Spend share with ROAS below 1", share, "%"))
            b.ew("campaign_spend_in_low_roas", "25% or more of spend in channels with ROAS below 1", "triggered" if share >= 25 else "not_triggered",
                 f"{_p(share)} of ad spend is in channels with ROAS below 1 ({', '.join(c['channel'] for c in low)})." if share >= 25 else None, _ev("Spend share", share, "%"), sev="medium")
        elif any(c["roas"] is not None for c in C):
            b.ew("campaign_spend_in_low_roas", "25% or more of spend in channels with ROAS below 1", "not_triggered")
        else:
            b.ew("campaign_spend_in_low_roas", "25% or more of spend in channels with ROAS below 1", "not_enough_data")
        wr = [c for c in C if c["roas"] is not None]
        if len(wr) >= 2:
            best = max(wr, key=lambda c: c["roas"])
            bs = best["spend"] / spend * 100
            b.find(f"{best['channel']} has the highest ROAS ({best['roas']:.2f}) and receives {_p(bs)} of spend.", "calculated", _ev("Best channel spend share", bs, "%"))
        wc = [c for c in C if c["cpa"] is not None]
        if len(wc) >= 2 and len(wr) >= 2:
            lc, hr = min(wc, key=lambda c: c["cpa"]), max(wr, key=lambda c: c["roas"])
            if lc["channel"] != hr["channel"]:
                b.find(f"The channel with the lowest cost per acquisition ({lc['channel']}, {lc['cpa']:.2f}) differs from the channel with the highest ROAS ({hr['channel']}, {hr['roas']:.2f}): CPA reflects the cost per conversion, ROAS also reflects order value, so the two rankings answer different questions.", "calculated")
    periods = sorted({str(r["period"]) for r in rows if r.get("period")})
    if len(periods) >= 3:
        def tot(pn):
            rs = [r for r in rows if str(r.get("period")) == pn and r.get("revenue") is not None]
            sp = sum(r["spend"] for r in rs)
            return (sum(r["revenue"] for r in rs) / sp) if rs and sp else None, sum(r["spend"] for r in rows if str(r.get("period")) == pn)
        t = periods[-3:]
        (r0, s0), (r1, s1), (r2, s2) = [tot(x) for x in t]
        trig = None not in (r0, r1, r2) and r0 > r1 > r2
        b.ew("campaign_roas_falling", "total ROAS lower in each of the last 2 comparisons", "triggered" if trig else "not_triggered",
             f"ROAS fell two periods in a row: {r0:.2f}, {r1:.2f}, {r2:.2f} ({t[0]} to {t[2]}) while spend moved {s0:,.0f}, {s1:,.0f}, {s2:,.0f}." if trig else None, _ev("Latest ROAS", r2, "x"), sev="medium")
        if trig and s2 > s0:
            b.possible("ROAS falling while spend rises could be consistent with diminishing returns as budgets grow, or with a shift of budget towards weaker channels.",
                       "ROAS by channel and period, and an incremental test of the added budget.", "ROAS falling in a period where spend was unchanged, which would point away from budget size.")
    else:
        b.ew("campaign_roas_falling", "total ROAS lower in each of the last 2 comparisons", "not_enough_data")


def _ctx_governance(b, rows, res, cur):
    items = res["items"]
    gaps = []
    for i in items:
        if i["current"] is None or not i["target"]:
            continue
        gap = (i["current"] - i["target"]) / abs(i["target"]) * 100
        gaps.append((i, gap))
        if i["status"] != "on_track":
            b.find(f"{i['kpi']}: actual {i['current']} against target {i['target']} ({gap:+.1f}% versus target; status {i['status'].replace('_', ' ')}" + (f", owner {i['owner']}" if i.get("owner") else ", no owner named") + ").", "calculated",
                   _ev(i["kpi"], gap, "% vs target"))
    n = len(items)
    noown = [i for i in items if not i.get("owner")]
    b.ew("governance_no_owner", "KPIs without a named owner", "triggered" if noown else "not_triggered",
         f"{len(noown)} of {n} KPIs have no owner ({', '.join(i['kpi'] for i in noown[:5])}): nobody is accountable for closing a gap." if noown else None, _ev("KPIs without owner", len(noown), "KPIs"), sev="low")
    nov = [i for i in items if i["current"] is None]
    b.ew("governance_no_value", "KPIs without a current value", "triggered" if nov else "not_triggered",
         f"{len(nov)} of {n} KPIs have no current value, so their status is unknown (not on track)." if nov else None, _ev("KPIs without value", len(nov), "KPIs"), sev="low")
    known = [i for i in items if i["status"] != "no_value"]
    if len(known) >= 3:
        bad = sum(1 for i in known if i["status"] != "on_track")
        trig = bad / len(known) >= 0.5
        b.ew("governance_half_off_target", "half or more of the KPIs with a value are not on track", "triggered" if trig else "not_triggered",
             f"{bad} of {len(known)} KPIs with a value are at risk or off track ({_p(bad / len(known) * 100)})." if trig else None, _ev("Share not on track", bad / len(known) * 100, "%"), sev="medium")
    else:
        b.ew("governance_half_off_target", "half or more of the KPIs with a value are not on track", "not_enough_data")
    off = [i for i in items if i["status"] in ("off_track", "at_risk") and i.get("owner")]
    owners: dict = {}
    for i in off:
        owners.setdefault(i["owner"], []).append(i["kpi"])
    big = [(o, k) for o, k in owners.items() if len(k) >= 2 and len(k) / len(off) >= 0.5]
    if big:
        o, k = big[0]
        b.find(f"{o} owns {len(k)} of the {len(off)} KPIs that are not on track ({', '.join(k)}): the gaps are concentrated with one owner.", "calculated", _ev("KPIs not on track with one owner", len(k), "KPIs"))
        b.possible(f"The concentration of gaps with {o} could be consistent with capacity limits or an unclear scope for that owner; it could equally reflect that this owner holds the hardest targets.",
                   "Workload and target difficulty per owner, and past values of the KPIs.", "Gaps spread across owners once targets are compared with history.")
    if gaps:
        b.possible("The register holds one current value per KPI, so it cannot show whether a gap reflects performance falling or a target set above past results.",
                   "Past values of each KPI (at least 3 periods) compared with the target.", "Past values already close to the target, which would point to a performance change.")
    cad = [i for i in items if not i.get("cadence")]
    if cad:
        b.miss("cadence", f"review rhythm for {len(cad)} of {n} KPIs")


def _ctx_journey(b, rows, res, cur):
    S = res["stages"]
    first, last = S[0], S[-1]
    lost = first["users"] - last["users"]
    inc = [s for s in S[1:] if s["dropOffPct"] is not None and s["dropOffPct"] < 0]
    if inc:
        b.miss("users (consistent funnel)", f"stage(s) {', '.join(s['stage'] for s in inc)} have more users than the previous stage: check whether stages are cumulative and in the right order")
    if lost > 0:
        prev = first
        for s in S[1:]:
            loss = max(prev["users"] - s["users"], 0)
            share = loss / lost * 100
            if share >= 40:
                b.find(f"'{s['stage']}' accounts for {_p(share)} of all people lost between '{first['stage']}' and '{last['stage']}' ({loss:,} of {lost:,}); its step conversion is {_p(s['stepConversionPct'])}. "
                       "A step with a modest drop-off rate can still matter most when it sits where the numbers are largest, and the reverse.", "calculated", _ev(f"{s['stage']} share of loss", share, "%"))
            prev = s
        worst = max(S[1:], key=lambda s: s["dropOffPct"] if s["dropOffPct"] is not None else -1)
        late = S[-1]
        b.find(f"Overall conversion from '{first['stage']}' to '{last['stage']}' is {_p(last['fromFirstPct'])}; the last step ('{late['stage']}') converts {_p(late['stepConversionPct'])} of the previous stage. "
               "A strong last step does not offset a weak first step: overall conversion is the product of all step conversions.", "calculated", _ev("Overall conversion", last["fromFirstPct"], "%"))
        b.possible(f"The large drop-off at '{worst['stage']}' ({_p(worst['dropOffPct'])}) could be consistent with friction at that step (wait time, price shown, form length) or with a mismatch between the audience arriving and the offer.",
                   "Drop-off at that stage split by traffic source or segment, and session recordings or form analytics.", "The same drop-off in every segment, which would point to a structural step rather than an audience mix.", _ev("Drop-off", worst["dropOffPct"], "%"))
        steps = [s for s in S[1:] if s["stepConversionPct"] is not None]
        low = [s for s in steps if s["dropOffPct"] is not None and s["dropOffPct"] >= 50]
        b.ew("journey_heavy_dropoff", "a stage loses 50% or more of the previous stage", "triggered" if low else "not_triggered",
             f"{', '.join(repr(s['stage']) + ' (' + _p(s['dropOffPct']) + ')' for s in low)} lose half or more of the previous stage." if low else None, sev="medium")
    else:
        b.ew("journey_heavy_dropoff", "a stage loses 50% or more of the previous stage", "not_enough_data")
    small = [s for s in S if s["users"] < 30]
    b.ew("journey_small_counts", "a stage has fewer than 30 people (step percentages are volatile)", "triggered" if small else "not_triggered",
         f"{', '.join(repr(s['stage']) + ' (n = ' + str(s['users']) + ')' for s in small)}: percentages at or after these stages can swing by several points from a few people." if small else None, sev="low")
    b.ew("journey_over_time", "conversion falling between two saved snapshots", "not_enough_data")


def _ctx_voc(b, rows, res, cur):
    T = res["themes"]
    wr = [t for t in T if t.get("responses")]
    if wr:
        tot = sum(t["responses"] for t in wr)
        overall = sum(t["scorePct"] * t["responses"] for t in wr) / tot
        b.find(f"Response-weighted overall score is {_p(overall)} of the scale across {len(wr)} theme(s) with response counts ({tot:,} responses); the unweighted mean of the themes is {_p(sum(t['scorePct'] for t in T) / len(T))}.", "calculated", _ev("Weighted overall score", overall, "% of scale"))
    low, high = T[0], T[-1]
    if len(T) >= 2:
        sp = high["scorePct"] - low["scorePct"]
        b.find(f"The gap between the highest ({high['theme']}, {_p(high['scorePct'])}) and lowest theme ({low['theme']}, {_p(low['scorePct'])}) is {sp:.1f} pp: "
               + ("satisfaction is uneven, so an average score would hide the weakest theme." if sp >= 15 else "satisfaction is fairly even across themes."), "calculated", _ev("Spread", sp, "pp"))
    stable = [t for t in T if t["scorePct"] < 60 and (t.get("responses") or 0) >= 30]
    unsure = [t for t in T if t["scorePct"] < 60 and (t.get("responses") or 0) < 30]
    b.ew("voc_low_theme_many_responses", "a theme scores below 60% of the scale with 30 or more responses", "triggered" if stable else ("not_enough_data" if unsure and not stable else "not_triggered"),
         "; ".join(f"{t['theme']} scores {_p(t['scorePct'])} on {t['responses']:,} responses" for t in stable) + ": a low score on a sizeable sample is less likely to be noise." if stable else None, sev="medium")
    if unsure:
        b.find(f"{', '.join(t['theme'] for t in unsure)} score below 60% but with " + ("fewer than 30 or unknown response counts" ) + ": treat as an indication to collect more answers, not as a settled finding.", "calculated")
    spread = [t for t in T if t.get("responses") and t["responses"] < 30]
    b.ew("voc_few_responses", "a theme rests on fewer than 30 responses", "triggered" if spread else "not_triggered",
         f"{', '.join(t['theme'] + ' (n = ' + str(t['responses']) + ')' for t in spread)} rest on fewer than 30 responses." if spread else None, sev="low")
    if low["scorePct"] < 70:
        b.possible(f"A low score for '{low['theme']}' ({_p(low['scorePct'])}) could be consistent with an operational constraint (capacity, peak times) rather than a service-quality issue, particularly when the staff or product themes score high.",
                   "Time-stamped feedback, wait-time measurements and the Customer journey stage where customers wait.", "Low scores spread across all themes, which would point to a broader experience issue.", _ev(low["theme"], low["scorePct"], "% of scale"))
    b.ew("voc_trend", "theme scores falling between two saved survey rounds", "not_enough_data")


_CTX = {"risk": _ctx_risk, "pricing": _ctx_pricing, "unit_economics": _ctx_ue, "campaign": _ctx_campaign, "governance": _ctx_governance, "journey": _ctx_journey, "voc": _ctx_voc}


# ------------------------------------------------------------------ generic builders for modules without specific rules (cash flow and any later module)
_CF_NUM = ("opening_cash", "cash_inflows", "cash_outflows", "operating_cf", "investing_cf", "financing_cf", "closing_cash")


def _cashflow(rows, res, cur, ds, profile):
    b = _B()
    rows = sorted(rows, key=lambda r: str(r.get("period")))
    last = rows[-1]
    lp = str(last.get("period"))

    def net(r):
        if r.get("cash_inflows") is not None and r.get("cash_outflows") is not None:
            return r["cash_inflows"] - r["cash_outflows"]
        if r.get("operating_cf") is not None and r.get("investing_cf") is not None and r.get("financing_cf") is not None:
            return r["operating_cf"] + r["investing_cf"] + r["financing_cf"]
        if r.get("opening_cash") is not None and r.get("closing_cash") is not None:
            return r["closing_cash"] - r["opening_cash"]
        return None
    nets = [(str(r.get("period")), net(r)) for r in rows]
    known = [(p, n) for p, n in nets if n is not None]
    parts = []
    if last.get("closing_cash") is not None:
        b.find(f"Closing cash in {lp} was {_money(last['closing_cash'], cur)}.", "calculated", _ev("Closing cash", last["closing_cash"], cur or "currency"))
        parts.append(f"closing cash {_money(last['closing_cash'], cur)} in {lp}")
    if nets[-1][1] is not None:
        b.find(f"Net cash change in {lp}: {_money(nets[-1][1], cur)} ({'inflows minus outflows' if last.get('cash_inflows') is not None else 'from the cash-flow lines or opening/closing cash'}). Accounting profit is never used as a cash flow.", "calculated", _ev("Net cash change", nets[-1][1], cur or "currency"))
        parts.append(f"net cash change {_money(nets[-1][1], cur)}")
        if nets[-1][1] < 0:
            b.find(f"Cash decreased in {lp}; a single month's decrease is not a risk by itself (seasonality, investments, debt repayments).", "calculated")
    else:
        b.miss("cash flow lines or opening and closing cash", "net cash change")
    for k, lab in (("operating_cf", "Operating"), ("investing_cf", "Investing"), ("financing_cf", "Financing")):
        if last.get(k) is not None:
            b.find(f"{lab} cash flow in {lp}: {_money(last[k], cur)}.", "calculated", _ev(f"{lab} cash flow", last[k], cur or "currency"))
    if last.get("operating_cf") is not None and last["operating_cf"] > 0 and last.get("investing_cf") is not None and last["investing_cf"] < 0 and last.get("financing_cf") is not None and last["financing_cf"] > 0:
        b.possible(f"Positive operating and financing cash flow with negative investing cash flow in {lp} could be consistent with investment being funded partly by new financing.",
                   "Loan and equity movements and the investment list for the period.", "Financing inflows being a refinancing or timing item.")
    # runway: only when the average net change is negative and closing cash is known
    if len(known) >= 3 and last.get("closing_cash") is not None:
        avg = sum(n for _, n in known[-3:]) / 3
        if avg < 0 and last["closing_cash"] > 0:
            rw = last["closing_cash"] / abs(avg)
            b.find(f"At the average net cash change of the last 3 periods ({_money(avg, cur)}), closing cash of {_money(last['closing_cash'], cur)} would last about {rw:.1f} periods if nothing changed (Estimate: an illustration, not a forecast).", "estimated",
                   _ev("Runway", rw, "periods"))
            b.ew("cashflow_runway_short", "runway under 6 periods at the average net cash change of the last 3 periods", "triggered" if rw < 6 else "not_triggered",
                 f"Runway is about {rw:.1f} periods at the recent average ({_money(avg, cur)} per period)." if rw < 6 else None, _ev("Runway", rw, "periods"), sev="high")
            b.risk(f"Cash is falling on average ({_money(avg, cur)} per period over the last 3 periods).", "medium" if rw >= 6 else "high", _ev("Average net cash change", avg, cur or "currency"))
        else:
            b.ew("cashflow_runway_short", "runway under 6 periods at the average net cash change of the last 3 periods", "not_triggered")
    else:
        b.ew("cashflow_runway_short", "runway under 6 periods at the average net cash change of the last 3 periods", "not_enough_data")
    ops = [r["operating_cf"] for r in rows if r.get("operating_cf") is not None]
    if len(ops) >= 2:
        trig = ops[-1] < 0 and ops[-2] < 0
        b.ew("cashflow_negative_operating", "operating cash flow negative in each of the last 2 periods", "triggered" if trig else "not_triggered",
             f"Operating cash flow was negative two periods in a row ({_money(ops[-2], cur)}, {_money(ops[-1], cur)})." if trig else None, _ev("Operating cash flow", ops[-1], cur or "currency"), sev="high")
    else:
        b.ew("cashflow_negative_operating", "operating cash flow negative in each of the last 2 periods", "not_enough_data")
    cl = [r for r in rows if r.get("closing_cash") is not None]
    if len(cl) >= 3:
        trig = cl[-1]["closing_cash"] < cl[-2]["closing_cash"] < cl[-3]["closing_cash"]
        b.ew("cashflow_closing_declining", "closing cash lower in each of the last 2 comparisons", "triggered" if trig else "not_triggered",
             f"Closing cash fell two periods in a row ({_money(cl[-3]['closing_cash'], cur)}, {_money(cl[-2]['closing_cash'], cur)}, {_money(cl[-1]['closing_cash'], cur)})." if trig else None, sev="medium")
    else:
        b.ew("cashflow_closing_declining", "closing cash lower in each of the last 2 comparisons", "not_enough_data")
    b.missing += _gaps(rows, {k: "the full cash-flow picture" for k in _CF_NUM})
    b.limits += ["Cash flow is analysed from the lines entered; reconciliation of opening cash, flows and closing cash is reported by the cash-flow calculator and is never corrected here.", "Runway is an illustration at a recent average, not a forecast."]
    cmp_ = _no("A comparison needs at least 2 saved periods.")
    if len(rows) >= 2:
        a, c = rows[-2], rows[-1]
        cmp_ = {"available": True, "previousLabel": str(a.get("period")), "currentLabel": lp, "rows": [_row("Closing cash", a.get("closing_cash"), c.get("closing_cash"), cur or "currency", 1),
                _row("Net cash change", net(a), net(c), cur or "currency", 1), _row("Operating cash flow", a.get("operating_cf"), c.get("operating_cf"), cur or "currency", 1),
                _row("Investing cash flow", a.get("investing_cf"), c.get("investing_cf"), cur or "currency", 0), _row("Financing cash flow", a.get("financing_cf"), c.get("financing_cf"), cur or "currency", 0)]}
    return b, ("; ".join(parts) + ".") if parts else f"Cash flow figures for {lp} are incomplete: see missing information.", _span([r.get("period") for r in rows]), cmp_


def _generic(module):
    def build(rows, res, cur, ds, profile):
        b = _B()
        cols = [c.name for c in MODULES[module].columns if c.kind in ("number", "int")]
        ordered = sorted(rows, key=lambda r: str(r.get("period", "")))
        parts = []
        for k in cols:
            vals = [(str(r.get("period", i + 1)), r[k]) for i, r in enumerate(ordered) if r.get(k) is not None]
            if not vals:
                continue
            if len(vals) >= 2 and vals[0][1]:
                ch = _g(vals[0][1], vals[-1][1])
                b.find(f"{k}: {vals[0][1]:,.2f} ({vals[0][0]}) to {vals[-1][1]:,.2f} ({vals[-1][0]})" + (f", {_p(ch, True)}" if ch is not None else "") + ".", "calculated", _ev(k, vals[-1][1], "value"))
            else:
                b.find(f"{k}: {vals[-1][1]:,.2f} ({vals[-1][0]}).", "calculated", _ev(k, vals[-1][1], "value"))
            parts.append(f"{k} {vals[-1][1]:,.2f}")
        b.ew("generic_rules", "module-specific early-warning rules are not defined for this module yet", "not_enough_data")
        b.limits.append("This module has no module-specific interpretation rules yet; only the entered figures and their change are shown.")
        return b, ("; ".join(parts[:4]) + ".") if parts else "No numeric figures could be summarised.", _span([r.get("period") for r in rows]), _no("A comparison needs module-specific rules.")
    return build


_BUILD = {"kpi": _kpi, "risk": _risk, "pricing": _pricing, "unit_economics": _unit_economics, "campaign": _campaign, "governance": _governance, "journey": _journey,
          "voc": _voc, "behavior": _behavior, "cashflow": _cashflow}
_SNAPSHOT = ("pricing", "governance", "journey", "voc")


# ------------------------------------------------------------------ public API
def usable(datasets: dict) -> dict:
    return {m: d for m, d in (datasets or {}).items() if m in MODULES and d.get("confirmed") and d.get("rows")}


def select(datasets: dict) -> tuple:
    """(datasets used, sample flag). Real data wins: sample datasets are used only when no real dataset exists, and are never mixed with real ones."""
    u = usable(datasets)
    real = {m: d for m, d in u.items() if d.get("source") != "demo"}
    if real:
        return real, False
    return u, bool(u)


def insight(module: str, ds: Optional[dict], profile: Optional[dict] = None) -> dict:
    if module not in MODULES:
        raise KeyError(module)
    if not ds or not ds.get("confirmed") or not ds.get("rows"):
        return _shape(module, None, profile, available=False, reason="no_data", improve=[])
    rows = ds["rows"]
    try:
        res = modules.compute(module, rows)
    except KeyError:                                   # a module whose calculator is not in modules.compute (for example cashflow): rule-based reading of the rows
        res = {"module": module, "available": True}
    if res.get("available") is False:
        b = _B()
        b.miss("rows", f"at least {res.get('need')} rows are needed, {res.get('have')} saved")
        return _shape(module, ds, profile, available=False, reason=res.get("reason", "not_computable"), b=b, improve=shared.improve(module, rows))
    cur = None
    if module == "risk":
        cur = max(res["years"], key=lambda y: str(y["period"])).get("currency")
    cur = cur or ds.get("currency") or (profile or {}).get("currency")
    b, summary, period, cmp_ = _BUILD.get(module, _generic(module))(rows, res, cur, ds, profile)
    if module in _CTX:
        _CTX[module](b, rows, res, cur)
    if not b.actions:
        b.act("Save new figures regularly to see whether this picture changes.", "long")
    if module == "risk":
        n_obs, periods = len(res["years"]), None
    elif module == "behavior":
        n_obs, periods = len(res["cohorts"]), None
    elif module in _SNAPSHOT:
        n_obs, periods = len(rows), None
    else:
        ps = [r.get("period") for r in rows if r.get("period")]
        n_obs, periods = (len(set(map(str, ps))) if ps else len(rows)), ps
    return _shape(module, ds, profile, available=True, b=b, summary=summary, period=period, comparison=cmp_, currency=cur, improve=shared.improve(module, rows),
                  rows=rows, n_obs=n_obs, snapshot=module in _SNAPSHOT, periods=periods)


def all_insights(datasets: dict, profile: Optional[dict] = None) -> dict:
    used, sample = select(datasets)
    out = {m: insight(m, used[m], profile) for m in ORDER if m in used}
    return {"insights": out, "available": [m for m in ORDER if m in out and out[m]["available"]], "sample": sample}
