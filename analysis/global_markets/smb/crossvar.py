"""Cross-variable management reading: relationships BETWEEN figures instead of one ratio at a time.

Pure functions, no I/O, no AI, nothing is estimated and a missing figure is never read as zero. Every relationship returns the same shape the advisor already
shows (``id, title, status, assessment, statement, evidence, basis, missing``) plus ``layers`` that keep four kinds of statement apart:

* ``confirmed``   - arithmetic on the entered figures (formula and inputs are in ``evidence``);
* ``supported``   - an interpretation whose stated conditions are all met by those calculations;
* ``hypotheses``  - possible explanations that the figures cannot confirm; each names the data that would confirm or refute it;
* ``missing``     - what is needed and not available.

A rising debt, a falling cash balance or a rising investment is NOT negative by itself: ``assessment`` is ``concern`` only when a calculated condition in the
text is met, ``ok`` when the figures show the opposite, and ``None`` (context, no flag either way) otherwise. No causal explanation is stated as fact.

Input: ``periods`` = list of dicts, NEWEST FIRST, with any of: period, revenue, operating_income, net_income, cash, total_debt, total_equity, retained_earnings,
total_assets, total_liabilities, current_assets, current_liabilities, operating_cf, investing_cf, financing_cf, depreciation_amortization.
Investing cash flow is used as a proxy for capital spending (it also contains acquisitions and securities); the text says so.
"""
from __future__ import annotations

from typing import Optional

from .rounding import half_up

CURRENT_RATIO_FLOOR = 1.0
MATERIAL = 0.05          # a change smaller than 5 % (relative) of the earlier value is not read as a deterioration or an improvement


def _v(p: Optional[dict], k: str) -> Optional[float]:
    if not p or p.get(k) is None:
        return None
    try:
        return float(p[k])
    except (TypeError, ValueError):
        return None


def _g(a: Optional[float], b: Optional[float]) -> Optional[float]:
    """Growth of b relative to a in percent; None when a is missing or zero (never zero-filled)."""
    return None if a is None or b is None or a == 0 else (b - a) / abs(a) * 100


def _ev(metric, value, unit, period, calculation, source, module="risk") -> dict:
    return {"module": module, "metric": metric, "value": None if value is None else round(float(value), 8), "unit": unit, "period": period, "basis": "calculated", "calculation": calculation, "source": source}


def _money(x: Optional[float]) -> str:
    if x is None:
        return "n/a"
    a = abs(x)
    s = f"{a / 1e9:.1f}B" if a >= 1e9 else f"{a / 1e6:.1f}M" if a >= 1e6 else f"{a / 1e3:.1f}k" if a >= 1e4 else f"{half_up(a, 0):.0f}"
    return ("-" if x < 0 else "") + s


def _pc(x: Optional[float]) -> str:
    return "n/a" if x is None else f"{half_up(x, 1):.1f}%"


def _rel(rid, title, assessment, statement, evidence, layers, missing=None) -> dict:
    return {"id": rid, "title": title, "status": "assessed", "assessment": assessment, "statement": statement, "evidence": evidence, "basis": "calculated",
            "missing": missing or [], "layers": layers, "kind": "cross_variable"}


def _cannot(rid, title, why, missing) -> dict:
    return {"id": rid, "title": title, "status": "cannot_assess", "assessment": None, "statement": f"Cannot assess: {why}. This is not a sign of low risk; the data to judge it is missing.",
            "evidence": [], "basis": "unavailable", "missing": missing, "layers": {"confirmed": [], "supported": [], "hypotheses": [], "missing": missing}, "kind": "cross_variable"}


def _layers() -> dict:
    return {"confirmed": [], "supported": [], "hypotheses": [], "missing": []}


# ---------------------------------------------------------------------------------------------------------------- adapters
def from_statements(annual: list) -> list:
    """Listed-company annual statements (``public.statements.annual``) -> periods, newest first."""
    out = []
    for a in sorted([x for x in annual or [] if isinstance(x, dict) and x.get("items")], key=lambda x: str(x.get("period")), reverse=True):
        it = a["items"]
        out.append({"period": str(a.get("period")), "revenue": it.get("revenue"), "operating_income": it.get("operating_income"), "net_income": it.get("net_income"),
                    "cash": it.get("cash_and_equivalents", it.get("cash")), "total_debt": it.get("total_debt"), "total_equity": it.get("total_equity"),
                    "retained_earnings": it.get("retained_earnings"), "total_assets": it.get("total_assets"), "total_liabilities": it.get("total_liabilities"),
                    "current_assets": it.get("current_assets"), "current_liabilities": it.get("current_liabilities"), "operating_cf": it.get("operating_cash_flow"),
                    "investing_cf": it.get("investing_cash_flow"), "financing_cf": it.get("financing_cash_flow"), "depreciation_amortization": it.get("depreciation_amortization")})
    return out


def from_internal(risk_rows: list, cashflow_rows: list) -> list:
    """Own annual rows (risk module) joined to own yearly cash-flow rows (same year only; twelve consecutive months are summed, anything less is not)."""
    cf_by_year: dict = {}
    months: dict = {}
    for r in cashflow_rows or []:
        p = str(r.get("period") or "")
        if len(p) == 4 and p.isdigit():
            cf_by_year[p] = r
        elif len(p) == 7 and p[4] == "-":
            months.setdefault(p[:4], {})[p[5:7]] = r
    for y, mm in months.items():
        if y not in cf_by_year and len(mm) == 12 and all(all(r.get(k) is not None for k in ("operating_cf", "investing_cf", "financing_cf")) for r in mm.values()):
            cf_by_year[y] = {k: sum(float(r[k]) for r in mm.values()) for k in ("operating_cf", "investing_cf", "financing_cf")}
    out = []
    for r in sorted(risk_rows or [], key=lambda x: str(x.get("period")), reverse=True):
        p = str(r.get("period"))
        cf = cf_by_year.get(p) or {}
        out.append({"period": p, "revenue": r.get("revenue"), "operating_income": r.get("operating_income"), "net_income": r.get("net_income"), "cash": r.get("cash"),
                    "total_debt": r.get("total_debt"), "total_equity": r.get("total_equity"), "retained_earnings": r.get("retained_earnings"), "total_assets": r.get("total_assets"),
                    "total_liabilities": r.get("total_liabilities"), "current_assets": r.get("current_assets"), "current_liabilities": r.get("current_liabilities"),
                    "operating_cf": cf.get("operating_cf"), "investing_cf": cf.get("investing_cf"), "financing_cf": cf.get("financing_cf"),
                    "depreciation_amortization": r.get("depreciation_amortization")})
    return out


# ---------------------------------------------------------------------------------------------------------------- the seven relationships
def relationships(periods: list, *, unit_economics: Optional[list] = None, cohort: Optional[dict] = None, source: str = "saved data") -> list:
    P = sorted([p for p in periods or [] if p.get("period")], key=lambda p: str(p["period"]), reverse=True)
    L, Pv = (P[0] if P else None), (P[1] if len(P) > 1 else None)
    out = [_rev_cost(L, Pv, source), _profit_cash(L, source), _debt_invest(L, Pv, source), _liq_capex(L, Pv, source), _retention(unit_economics, cohort, source),
           _retained(L, Pv, source), _short_long(L, Pv, source)]
    return out


def _rev_cost(L, Pv, S):
    rid, title = "revenue_vs_cost_growth", "Revenue growth versus cost growth"
    need = [k for k in ("revenue", "operating_income") if _v(L, k) is None or _v(Pv, k) is None]
    if need or L is None or Pv is None:
        return _cannot(rid, title, "needs revenue and operating income for two consecutive periods", ["risk: revenue and operating_income in two periods"])
    c1, c0 = _v(L, "revenue") - _v(L, "operating_income"), _v(Pv, "revenue") - _v(Pv, "operating_income")      # operating costs and expenses
    gr, gc = _g(_v(Pv, "revenue"), _v(L, "revenue")), _g(c0, c1)
    if gr is None or gc is None:
        return _cannot(rid, title, "a previous-period figure is zero, so a growth rate is not defined", ["risk: non-zero revenue and operating costs in the earlier period"])
    m1, m0 = _v(L, "operating_income") / _v(L, "revenue") * 100 if _v(L, "revenue") else None, _v(Pv, "operating_income") / _v(Pv, "revenue") * 100 if _v(Pv, "revenue") else None
    ly = _layers()
    ly["confirmed"] += [f"Revenue changed {_pc(gr)} and operating costs (revenue minus operating income) changed {_pc(gc)} between {Pv['period']} and {L['period']}.",
                        f"The gap is {half_up(gr - gc, 1):+.1f} percentage points." + (f" Operating margin moved from {_pc(m0)} to {_pc(m1)} ({half_up(m1 - m0, 1):+.1f} pp)." if m1 is not None and m0 is not None else "")]
    if gc > gr and m1 is not None and m0 is not None and m1 < m0:
        a, ly["supported"] = "concern", [f"Costs grew faster than revenue and the operating margin fell: growth did not convert into proportional operating profit in {L['period']}."]
    elif gc <= gr:
        a, ly["supported"] = "ok", ["Costs grew no faster than revenue: operating leverage was not negative in this comparison."]
    else:
        a = None
    ly["hypotheses"].append("Why costs moved as they did cannot be read from these figures. A cost breakdown (cost of sales, staff, marketing, one-off items) would show whether it is growth-related, investment-related or inefficiency.")
    ly["missing"].append("cost breakdown by type for both periods")
    ev = [_ev("revenue growth %", gr, "%", L["period"], "(revenue - previous revenue) / previous revenue", S), _ev("operating cost growth %", gc, "%", L["period"], "(operating costs - previous) / previous; operating costs = revenue - operating income", S)]
    return _rel(rid, title, a, " ".join(ly["confirmed"] + ly["supported"]), ev, ly, ["cost breakdown by type"])


def _profit_cash(L, S):
    rid, title = "profit_vs_cash_flow", "Profitability versus cash flow"
    ni, ocf = _v(L, "net_income"), _v(L, "operating_cf")
    if ni is None or ocf is None:
        return _cannot(rid, title, "needs net income and operating cash flow for the same period", ["risk: net_income", "cashflow: operating_cf (yearly, or twelve months)"])
    ly = _layers()
    ev = [_ev("net income", ni, "money", L["period"], "as entered", S), _ev("operating cash flow", ocf, "money", L["period"], "as entered", S, "cashflow")]
    if ni > 0:
        conv = ocf / ni
        ev.append(_ev("cash conversion (OCF / net income)", conv, "x", L["period"], "operating cash flow / net income (net income must be positive)", S))
        ly["confirmed"].append(f"Net income {_money(ni)} and operating cash flow {_money(ocf)}: cash conversion {half_up(conv, 2):.2f}x.")
        if conv >= 1.0:
            a, ly["supported"] = "ok", ["Operating cash flow covers net income: the profit is cash-backed in this period."]
        elif conv >= 0.8:
            a, ly["supported"] = None, ["Operating cash flow is within 20% below net income: broadly cash-backed."]
        else:
            a, ly["supported"] = "concern", [f"Operating cash flow is only {_pc(conv * 100)} of net income: a large part of the reported profit did not arrive as operating cash in this period."]
            ly["hypotheses"].append("Possible reasons the figures cannot separate: working-capital build (receivables, inventory), non-cash income items, or timing. The cash-flow statement lines or a working-capital schedule would confirm or refute.")
            ly["missing"].append("working-capital movements")
    else:
        a = "concern" if ocf < 0 else None
        ly["confirmed"].append(f"Net income {_money(ni)} (not positive) and operating cash flow {_money(ocf)}; a conversion ratio is not defined for a loss.")
        ly["supported"].append("Loss with negative operating cash flow: the business consumed cash in operations." if ocf < 0 else "Loss, but operating cash flow is positive: the loss is not a cash outflow from operations in this period (non-cash charges may explain it).")
        if ocf >= 0:
            ly["hypotheses"].append("Non-cash charges (depreciation, impairments) may explain a loss alongside positive cash flow; the statement lines would confirm.")
    return _rel(rid, title, a, " ".join(ly["confirmed"] + ly["supported"]), ev, ly, ly["missing"])


def _debt_invest(L, Pv, S):
    rid, title = "debt_vs_investment", "Debt growth versus investment and productive capacity"
    d1, d0, icf, ocf = _v(L, "total_debt"), _v(Pv, "total_debt"), _v(L, "investing_cf"), _v(L, "operating_cf")
    if d1 is None or d0 is None or icf is None:
        return _cannot(rid, title, "needs interest-bearing debt in two periods and investing cash flow", ["risk: total_debt in two periods", "cashflow: investing_cf"])
    dd = d1 - d0
    inv = -icf if icf < 0 else 0.0
    gr = _g(_v(Pv, "revenue"), _v(L, "revenue"))
    ly = _layers()
    ly["confirmed"].append(f"Interest-bearing debt moved from {_money(d0)} to {_money(d1)} ({_money(dd)}; {_pc(_g(d0, d1))}). Investing cash flow was {_money(icf)}" + (f" and operating cash flow {_money(ocf)}." if ocf is not None else "."))
    ev = [_ev("change in total debt", dd, "money", L["period"], "total debt - previous total debt", S), _ev("investing cash flow", icf, "money", L["period"], "as entered (proxy for capital spending; includes acquisitions and securities)", S, "cashflow")]
    if ocf is not None:
        ev.append(_ev("operating cash flow", ocf, "money", L["period"], "as entered", S, "cashflow"))
    ly["missing"].append("productive capacity (capacity, units produced, fixed assets by type) to judge what the investment bought")
    if dd > 0 and ocf is not None and ocf < 0 and inv < abs(ocf):
        a, ly["supported"] = "concern", ["Debt rose while operating cash flow was negative and investment outflow was smaller than the operating outflow: borrowing appears to fund operating cash needs, not investment."]
    elif dd > 0 and inv > 0 and ocf is not None and ocf >= inv:
        a, ly["supported"] = None, ["Debt rose although operating cash flow covered the investment outflow: the increase was not needed to fund investment from operations (its purpose is not shown by these figures)."]
        ly["hypotheses"].append("The extra debt may serve acquisitions, buybacks, liquidity buffers or refinancing; the financing cash-flow lines would show which.")
    elif dd > 0 and inv > 0 and ocf is not None and ocf < inv:
        a, ly["supported"] = None, ["Investment outflow exceeded operating cash flow and debt rose: part of the investment appears to be debt-funded. This is not negative by itself; it depends on the return on that investment."]
        if gr is not None:
            ly["supported"].append(f"Revenue changed {_pc(gr)} in the same period (an association, not proof that the investment caused it).")
            ev.append(_ev("revenue growth %", gr, "%", L["period"], "(revenue - previous) / previous", S))
    elif dd <= 0:
        a, ly["supported"] = "ok", ["Debt did not increase in this period."]
    else:
        a, ly["supported"] = None, ["Debt rose; the figures do not show whether it funded investment or operations."]
    return _rel(rid, title, a, " ".join(ly["confirmed"] + ly["supported"]), ev, ly, ly["missing"])


def _liq_capex(L, Pv, S):
    rid, title = "liquidity_vs_capex", "Liquidity deterioration versus capital expenditure"
    c1, c0 = _v(L, "cash"), _v(Pv, "cash")
    if c1 is None or c0 is None:
        return _cannot(rid, title, "needs the cash balance in two periods", ["risk: cash in two periods"])
    dc = c1 - c0
    ocf, icf, fcf = _v(L, "operating_cf"), _v(L, "investing_cf"), _v(L, "financing_cf")
    gr = _g(_v(Pv, "revenue"), _v(L, "revenue"))
    cr = lambda p: (_v(p, "current_assets") / _v(p, "current_liabilities")) if _v(p, "current_assets") is not None and _v(p, "current_liabilities") else None   # noqa: E731
    cr1, cr0 = cr(L), cr(Pv)
    ly = _layers()
    ev = [_ev("change in cash", dc, "money", L["period"], "cash - previous cash", S)]
    ly["confirmed"].append(f"Cash moved from {_money(c0)} to {_money(c1)} ({_money(dc)})." + (f" Current ratio {half_up(cr0, 2):.2f} -> {half_up(cr1, 2):.2f}." if cr1 is not None and cr0 is not None else ""))
    if dc >= 0 or (c0 and abs(dc) / abs(c0) < MATERIAL):
        a = "ok" if (cr1 is None or cr1 >= CURRENT_RATIO_FLOOR) else None
        ly["supported"].append("Cash did not fall in this period." if dc >= 0 else f"Cash fell by less than {int(MATERIAL * 100)}% of the earlier balance: not treated as a deterioration.")
        return _rel(rid, title, a, " ".join(ly["confirmed"] + ly["supported"]), ev, ly, [])
    if None in (ocf, icf, fcf):
        ly["missing"].append("operating, investing and financing cash flow for the same period")
        ly["supported"].append("Cash fell, but without the three cash-flow lines the figures cannot show whether investment, operations or financing caused it.")
        return _rel(rid, title, None, " ".join(ly["confirmed"] + ly["supported"]), ev, ly, ly["missing"])
    ev += [_ev("operating cash flow", ocf, "money", L["period"], "as entered", S, "cashflow"), _ev("investing cash flow", icf, "money", L["period"], "as entered (proxy for capital spending)", S, "cashflow"),
           _ev("financing cash flow", fcf, "money", L["period"], "as entered", S, "cashflow")]
    ly["confirmed"].append(f"Cash-flow lines: operating {_money(ocf)}, investing {_money(icf)}, financing {_money(fcf)} (sum {_money(ocf + icf + fcf)}; the difference to the cash change, if any, is currency effects or other items not entered).")
    if ocf >= 0 and icf < 0 and abs(icf) >= abs(dc):
        a = None if (cr1 is None or cr1 >= CURRENT_RATIO_FLOOR) else "concern"
        ly["supported"].append("The cash fall is explained by investing outflows: operations generated cash. This is investment-driven, not an operating deterioration." + (f" Revenue changed {_pc(gr)}." if gr is not None else ""))
        if a == "concern":
            ly["supported"].append("The current ratio is below 1, so the investment is also being carried by short-term liabilities.")
        ly["hypotheses"].append("Whether the investment will restore liquidity later depends on its return; the figures do not show it.")
    elif ocf < 0:
        a = "concern"
        ly["supported"].append("Operating cash flow was negative (operations used cash in this period) and cash fell" + (f"; revenue changed {_pc(gr)}." if gr is not None else "."))
        if gr is not None and gr < 0:
            ly["supported"].append("Falling sales together with negative operating cash flow is an operating deterioration, not an investment effect.")
    else:
        a = None
        ly["supported"].append("Cash fell with positive operating cash flow, but investing outflows do not by themselves explain the whole fall (financing outflows such as repayments or distributions may).")
    return _rel(rid, title, a, " ".join(ly["confirmed"] + ly["supported"]), ev, ly, ly["missing"])


def _retention(ue, cohort, S):
    rid, title = "retention_vs_acquisition", "Customer retention versus acquisition and marketing cost"
    rows = sorted([r for r in ue or [] if r.get("period")], key=lambda r: str(r["period"]))
    usable = [r for r in rows if r.get("active_customers") and r.get("churned_customers") is not None and r.get("new_customers") is not None and r.get("marketing_spend") is not None]
    if len(usable) < 2:
        return _cannot(rid, title, "needs unit economics rows with active customers, customers lost, new customers and marketing spend in at least two periods",
                       ["unit_economics: active_customers, churned_customers, new_customers, marketing_spend in two periods"])
    a1, a0 = usable[-1], usable[-2]
    ch = lambda r: float(r["churned_customers"]) / float(r["active_customers"]) * 100   # noqa: E731
    cac = lambda r: float(r["marketing_spend"]) / float(r["new_customers"]) if r["new_customers"] else None   # noqa: E731
    ly = _layers()
    net = float(a1["new_customers"]) - float(a1["churned_customers"])
    ly["confirmed"].append(f"{a1['period']}: churn {_pc(ch(a1))} (was {_pc(ch(a0))}), new customers {a1['new_customers']:g}, lost {a1['churned_customers']:g} (net {net:+g}), marketing spend {_money(float(a1['marketing_spend']))} (was {_money(float(a0['marketing_spend']))})." + (f" CAC {half_up(cac(a1), 2):.2f} (was {half_up(cac(a0), 2):.2f})." if cac(a1) is not None and cac(a0) is not None else ""))
    ev = [_ev("churn rate %", ch(a1), "%", str(a1["period"]), "customers lost / active customers", S, "unit_economics"), _ev("net customer change", net, "customers", str(a1["period"]), "new customers - customers lost", S, "unit_economics")]
    sp_g = _g(float(a0["marketing_spend"]), float(a1["marketing_spend"]))
    if net < 0 and sp_g is not None and sp_g > 0:
        a, ly["supported"] = "concern", ["Marketing spend rose while more customers were lost than gained: acquisition spend is not growing the customer base."]
    elif ch(a1) > ch(a0) and cac(a1) is not None and cac(a0) is not None and cac(a1) > cac(a0):
        a, ly["supported"] = "concern", ["Churn and acquisition cost both rose: replacing lost customers is getting more expensive."]
    elif net >= 0 and ch(a1) <= ch(a0):
        a, ly["supported"] = "ok", ["The customer base grew (or held) while churn did not rise."]
    else:
        a, ly["supported"] = None, ["Retention and acquisition moved in different directions; the figures do not settle which matters more."]
    if cohort and (cohort.get("periods") or []):
        p1 = cohort["periods"][0]
        if p1.get("weightedAvgPct") is not None and p1.get("unweightedAvgPct") is not None:
            ly["confirmed"].append(f"Cohort retention after one period: weighted {_pc(p1['weightedAvgPct'])}, unweighted {_pc(p1['unweightedAvgPct'])} over {p1['eligibleCohorts']} cohort(s).")
            ev.append(_ev("retention after 1 period (weighted)", p1["weightedAvgPct"], "%", None, "sum of active users / sum of cohort sizes (eligible cohorts)", S, "behavior"))
            ev.append(_ev("retention after 1 period (unweighted)", p1["unweightedAvgPct"], "%", None, "mean of the cohort percentages (eligible cohorts)", S, "behavior"))
    else:
        ly["missing"].append("behavior: cohort retention data (to cross-check the churn figure)")
    ly["hypotheses"].append("Why customers leave or why acquisition cost changed (price, product, channel mix, seasonality) is not in these figures; the Customer Voice and Campaign modules would help confirm.")
    return _rel(rid, title, a, " ".join(ly["confirmed"][:1] + ly["supported"]), ev, ly, ly["missing"])


def _retained(L, Pv, S):
    rid, title = "retained_earnings_vs_equity_debt", "Retained earnings versus equity, debt and profitability"
    re1, re0, ni, eq1 = _v(L, "retained_earnings"), _v(Pv, "retained_earnings"), _v(L, "net_income"), _v(L, "total_equity")
    if re1 is None or re0 is None or ni is None:
        return _cannot(rid, title, "needs retained earnings in two periods and net income", ["risk: retained_earnings in two periods", "risk: net_income"])
    dre = re1 - re0
    other = ni - dre                                                   # net income not retained: distributions, buybacks or adjustments
    ly = _layers()
    ly["confirmed"].append(f"Retained earnings moved from {_money(re0)} to {_money(re1)} ({_money(dre)}) against net income of {_money(ni)}; net income not retained = {_money(other)}.")
    ev = [_ev("change in retained earnings", dre, "money", L["period"], "retained earnings - previous", S), _ev("net income not retained", other, "money", L["period"], "net income - change in retained earnings", S)]
    if eq1:
        share = re1 / eq1 * 100
        ly["confirmed"].append(f"Retained earnings are {_pc(share)} of total equity" + (f"; liabilities are {half_up(_v(L, 'total_liabilities') / eq1, 2):.2f}x equity." if _v(L, "total_liabilities") is not None and eq1 > 0 else "."))
        ev.append(_ev("retained earnings / total equity %", share, "%", L["period"], "retained earnings / total equity", S))
    scale = max(abs(ni), 1.0)
    if abs(other) <= 0.02 * scale:
        a, ly["supported"] = "ok" if ni > 0 else None, ["The change in retained earnings matches net income: no distribution or adjustment is visible."]
    elif other > 0:
        a, ly["supported"] = None, [f"{_money(other)} of net income was not added to retained earnings."]
        ly["hypotheses"].append("Dividends, share buybacks or accounting adjustments could explain it; the equity statement would confirm which. This is not negative by itself.")
        ly["missing"].append("statement of changes in equity")
    else:
        a, ly["supported"] = None, [f"Retained earnings rose by {_money(-other)} more than net income: items other than net income (adjustments, reclassification) were booked."]
        ly["missing"].append("statement of changes in equity")
    if re1 < 0:
        a = "concern"
        ly["supported"].append("Retained earnings are negative (accumulated deficit).")
    return _rel(rid, title, a, " ".join(ly["confirmed"][:1] + ly["supported"]), ev, ly, ly["missing"])


def _short_long(L, Pv, S):
    rid, title = "short_term_vs_long_term_investment", "Short-term deterioration versus long-term strategic investment"
    cr = lambda p: (_v(p, "current_assets") / _v(p, "current_liabilities")) if _v(p, "current_assets") is not None and _v(p, "current_liabilities") else None   # noqa: E731
    cr1, cr0, icf, ocf, da = cr(L), cr(Pv), _v(L, "investing_cf"), _v(L, "operating_cf"), _v(L, "depreciation_amortization")
    gr = _g(_v(Pv, "revenue"), _v(L, "revenue"))
    if cr1 is None or cr0 is None:
        return _cannot(rid, title, "needs current assets and current liabilities in two periods", ["risk: current_assets and current_liabilities in two periods"])
    ly = _layers()
    c1, c0 = _v(L, "cash"), _v(Pv, "cash")
    short_down = cr1 < cr0 * (1 - MATERIAL) or (c1 is not None and c0 and c1 < c0 * (1 - MATERIAL))          # a drop of less than 5 % is noise, not a deterioration
    ly["confirmed"].append(f"Current ratio {half_up(cr0, 2):.2f} -> {half_up(cr1, 2):.2f}.")
    ev = [_ev("current ratio", cr1, "x", L["period"], "current assets / current liabilities", S), _ev("current ratio (previous)", cr0, "x", str(Pv["period"]), "current assets / current liabilities", S)]
    if not short_down:
        return _rel(rid, title, "ok" if cr1 >= CURRENT_RATIO_FLOOR else None, " ".join(ly["confirmed"] + [f"No material short-term deterioration (changes under {int(MATERIAL * 100)}% are not treated as one)."]), ev, ly, [])
    if icf is None or ocf is None:
        ly["missing"].append("investing and operating cash flow, to tell investment from deterioration")
        ly["supported"].append("Short-term liquidity weakened; without cash-flow lines the figures cannot show whether long-term investment accompanied it.")
        return _rel(rid, title, None, " ".join(ly["confirmed"] + ly["supported"]), ev, ly, ly["missing"])
    inv = -icf if icf < 0 else 0.0
    ly["confirmed"].append(f"Investing outflow {_money(inv)}; operating cash flow {_money(ocf)}" + (f"; depreciation and amortisation {_money(da)}" if da is not None else "") + ".")
    ev += [_ev("investing cash flow", icf, "money", L["period"], "as entered (proxy for capital spending)", S, "cashflow"), _ev("operating cash flow", ocf, "money", L["period"], "as entered", S, "cashflow")]
    expanding = da is not None and inv > da
    if ocf > 0 and inv > 0 and (gr is not None and gr > 0) and expanding:
        a = None
        ly["supported"].append(f"Short-term liquidity weakened while operations generated cash, investment outflow exceeded depreciation and amortisation (net expansion proxy) and revenue grew {_pc(gr)}: the pattern fits a long-term investment phase.")
        ly["hypotheses"].append("Whether the investment is strategic and will pay back is not shown by the figures; returns on the new capacity would confirm or refute it.")
        ev.append(_ev("revenue growth %", gr, "%", L["period"], "(revenue - previous) / previous", S))
    elif ocf <= 0 or (gr is not None and gr < 0):
        a = "concern"
        ly["supported"].append("Short-term liquidity weakened together with " + ("negative operating cash flow" if ocf <= 0 else "falling revenue") + ": no investment pattern offsets it; this is a deterioration, not a strategic choice visible in the figures.")
    else:
        a = None
        ly["supported"].append("Short-term liquidity weakened; the figures do not meet all the conditions that would mark it as a long-term investment phase (positive operating cash flow, investment above depreciation, growing revenue).")
        if da is None:
            ly["missing"].append("depreciation_amortization (to tell net expansion from replacement spending)")
    return _rel(rid, title, a, " ".join(ly["confirmed"][:1] + ly["supported"]), ev, ly, ly["missing"])
