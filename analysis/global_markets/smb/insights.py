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

from typing import Optional

from . import modules, ratios, shared
from .advisor import _adequacy
from .fields import MODULES, ORDER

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
    return {"label": label, "previous": round(prev, 4), "current": round(cur, 4), "change": round(ch, 4), "changePct": None if pct is None else round(pct, 2),
            "unit": unit, "direction": direction}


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

    def find(self, text: str, basis: str = "calculated") -> None:
        self.findings.append({"text": text, "basis": basis})

    def pos(self, text: str, *ev) -> None:
        self.positive.append({"text": text, "evidence": list(ev)})

    def risk(self, text: str, sev: str, *ev) -> None:
        self.risks.append({"text": text, "severity": sev, "evidence": list(ev)})

    def act(self, text: str, horizon: str = "short") -> None:
        if all(a["text"] != text for a in self.actions):
            self.actions.append({"text": text, "horizon": horizon})

    def miss(self, field: str, needed: str) -> None:
        if all(m["field"] != field for m in self.missing):
            self.missing.append({"field": field, "neededFor": needed})


def _shape(module: str, ds: Optional[dict], profile: Optional[dict], *, available: bool, reason: Optional[str] = None, b: Optional[_B] = None, summary: str = "",
           period: Optional[dict] = None, comparison: Optional[dict] = None, currency: Optional[str] = None, improve: Optional[list] = None, headline: Optional[str] = None) -> dict:
    b = b or _B()
    ordered = sorted(b.risks, key=lambda r: -SEV[r["severity"]])
    acts = sorted(b.actions, key=lambda a: a["horizon"] != "short")
    return {"module": module, "title": MODULES[module].en, "available": available, **({"reason": reason} if reason else {}),
            "sample": bool(ds) and ds.get("source") == "demo", "currency": currency or (ds or {}).get("currency") or (profile or {}).get("currency"),
            "period": period, "source": (ds or {}).get("source"), "executiveSummary": summary, "headline": headline or (summary.split(". ")[0].rstrip(".") if summary else None),
            "keyFindings": b.findings, "positive": b.positive, "risks": ordered,
            "periodComparison": comparison or {"available": False, "reason": "No comparison is possible without saved data."},
            "actions": [{"priority": i + 1, **a} for i, a in enumerate(acts)], "missingInformation": b.missing, "improve": improve or [], "limits": b.limits,
            "notice": "Rule based reading of the figures you entered. No AI service; thresholds are management rules of thumb. Not investment, tax, legal or credit advice."}


def _no(comparison_reason: str) -> dict:
    return {"available": False, "reason": comparison_reason}


def _span(periods: list) -> Optional[dict]:
    ps = sorted(str(p) for p in periods if p not in (None, ""))
    if not ps:
        return None
    return {"from": ps[0], "to": ps[-1], "label": ps[0] if ps[0] == ps[-1] else f"{ps[0]} to {ps[-1]}"}


# ------------------------------------------------------------------ modules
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
        if prev_r and prev_r.get("costs") is not None and last["growthPct"] is not None and prev_r["costs"]:
            cg = (lr["costs"] - prev_r["costs"]) / prev_r["costs"] * 100
            if cg > last["growthPct"] and cg > 0:
                b.risk(f"Costs grew {_p(cg)} while revenue grew {_p(last['growthPct'])}: costs rose faster than revenue.", "medium", _ev("Cost growth", cg, "%"), _ev("Revenue growth", last["growthPct"], "%"))
                b.act("Check which cost lines grew faster than revenue since the previous period.")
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
    b.missing += _gaps(rows, {"costs": "profit and margin", "customers": "revenue per customer", "target_revenue": "target attainment"})
    if len(rows) < 6:
        b.limits.append(f"Only {len(rows)} period(s) saved (data adequacy: {_adequacy(len(rows))['level']}); trends over so few periods can be coincidence.")
    b.limits.append("Costs are as entered; whether they include all expenses depends on what you entered.")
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
    b = _B()
    C = res["cohorts"]
    ok = [c for c in C if c["retentionPct"]]
    for c in C:
        if not c["retentionPct"]:
            b.miss(f"period_offset 0 ({c['cohort']})", "retention for this cohort")
            continue
        series = c["retentionPct"]
        last_k = max(int(k) for k in series)
        b.find(f"Cohort {c['cohort']} (size {c['size']:,.0f}): {_p(series[str(last_k)])} still active at period {last_k}." if last_k else f"Cohort {c['cohort']} has only its starting period.")
        r1 = series.get("1")
        if r1 is not None:
            if r1 < 50:
                b.risk(f"Cohort {c['cohort']} keeps {_p(r1)} after one period, below 50% ({RULE}).", "medium", _ev(f"{c['cohort']} retention at period 1", r1, "%"))
                b.act(f"Look at what the cohort {c['cohort']} experienced in its first period (onboarding, first visit follow-up).")
            elif r1 >= 70:
                b.pos(f"Cohort {c['cohort']} keeps {_p(r1)} after one period (70% or more; {RULE}).", _ev(f"{c['cohort']} retention at period 1", r1, "%"))
    cmp_ = _no("A comparison needs at least 2 cohorts with a shared period offset.")
    if len(ok) >= 2:
        a, c = ok[-2], ok[-1]
        common = sorted(set(a["retentionPct"]) & set(c["retentionPct"]), key=int)
        common = [k for k in common if k != "0"]
        if common:
            cmp_ = {"available": True, "previousLabel": str(a["cohort"]), "currentLabel": str(c["cohort"]), "rows": [_row("Cohort size", a["size"], c["size"], "users", 1)] +
                    [_row(f"Retention at period {k}", a["retentionPct"][k], c["retentionPct"][k], "%", 1, True) for k in common]}
    parts = [f"{len(ok)} cohort(s) with retention"]
    shown = [c for c in ok if c["retentionPct"].get("1") is not None]
    if shown:
        avg = sum(c["retentionPct"]["1"] for c in shown) / len(shown)
        parts.append(f"average retention after one period {_p(avg)}")
    b.limits += ["Retention is active users divided by the cohort's starting users; why users leave is not in the data.", "Small cohorts give unstable percentages."]
    return b, "; ".join(parts) + ".", None, cmp_


_BUILD = {"kpi": _kpi, "risk": _risk, "pricing": _pricing, "unit_economics": _unit_economics, "campaign": _campaign, "governance": _governance, "journey": _journey,
          "voc": _voc, "behavior": _behavior}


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
    res = modules.compute(module, rows)
    if res.get("available") is False:
        b = _B()
        b.miss("rows", f"at least {res.get('need')} rows are needed, {res.get('have')} saved")
        return _shape(module, ds, profile, available=False, reason=res.get("reason", "not_computable"), b=b, improve=shared.improve(module, rows))
    cur = None
    if module == "risk":
        cur = max(res["years"], key=lambda y: str(y["period"])).get("currency")
    cur = cur or ds.get("currency") or (profile or {}).get("currency")
    b, summary, period, cmp_ = _BUILD[module](rows, res, cur, ds, profile)
    if not b.actions:
        b.act("Save new figures regularly to see whether this picture changes.", "long")
    return _shape(module, ds, profile, available=True, b=b, summary=summary, period=period, comparison=cmp_, currency=cur, improve=shared.improve(module, rows))


def all_insights(datasets: dict, profile: Optional[dict] = None) -> dict:
    used, sample = select(datasets)
    out = {m: insight(m, used[m], profile) for m in ORDER if m in used}
    return {"insights": out, "available": [m for m in ORDER if m in out and out[m]["available"]], "sample": sample}
