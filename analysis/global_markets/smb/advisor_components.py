"""Advisor v2: nine specialised analytical components plus a coordination layer (0.3.36).

Deterministic rules on the saved datasets (and, for listed companies, labelled public context). No external AI, no network, no mutation of the inputs.

Every finding carries: module, metric, value, unit, period, basis (calculated / estimated / assumption / official / market), calculation text and origin
(internal = entered or imported by the user, official = official financial statements, public = public market data). A component without the data it needs
is ``cannot_assess`` and says what is needed: missing data is never read as low risk. Listed companies: management analysis only; public signals appear as
labelled context and investment-style wording is never produced.
"""
from __future__ import annotations

import re
from typing import Optional

from . import ratios as ratios_mod

COMPONENTS = (("financial_management", "Financial management"), ("risk_management", "Risk management"), ("sales_performance", "Sales performance"),
              ("marketing_performance", "Marketing performance"), ("customer_behaviour", "Customer behaviour"), ("pricing_profitability", "Pricing and profitability"),
              ("strategic_management", "Strategic management"), ("market_competitor", "Market and competitor analysis"), ("cash_flow_liquidity", "Cash flow and liquidity"))
HORIZONS = (("immediate", "Immediate"), ("next30", "Next 30 days"), ("next90", "Next 90 days"), ("longTerm", "Long term"))
SEV = {"high": 3, "medium": 2, "low": 1, "info": 0}
QUALITY = {"calculated": 1.0, "official": 1.0, "market": 0.8, "estimated": 0.7, "assumption": 0.5}
RANK_FORMULA = "score = severity (high 3, medium 2, low 1) x breadth (number of modules in the evidence) x evidence quality (calculated/official 1.0, market 0.8, estimated 0.7, assumption 0.5; mean over the evidence)"
EXTERNAL_AI = {"available": False, "requiresConsent": True,
               "note": "External AI interpretation: not enabled (requires explicit consent). All analysis here is rule based and runs without any external service."}
_BANNED = re.compile(r"\b(buy|sell|hold|outperform|underperform|overweight|underweight|target price|price target|strong buy|accumulate)\b", re.I)
_FIN_INST = re.compile(r"\b(bank|banks|banking|insurance|insurer|reinsur\w*|financial services|asset manage\w*|broker\w*)\b", re.I)


def _f(x) -> Optional[float]:
    try:
        return None if x is None or x == "" or isinstance(x, bool) else float(x)
    except (TypeError, ValueError):
        return None


def _r(x, n=1):
    return None if x is None else round(float(x), n)


def _pct(new, old) -> Optional[float]:
    return None if new is None or old in (None, 0) else (new - old) / abs(old) * 100.0


def scrub(text):
    """Investment-style wording is never emitted: strings that contain it are replaced."""
    return "[investment-style wording withheld]" if isinstance(text, str) and _BANNED.search(text) else text


class Ctx:
    def __init__(self, used: dict, res: dict, profile: Optional[dict], public: Optional[dict], ctype: str):
        self.used, self.res, self.profile, self.public, self.ctype = used, res, profile or {}, public if isinstance(public, dict) else None, ctype
        self.rows = {m: d.get("rows") or [] for m, d in used.items()}

    def origin(self, mod: str) -> str:
        return "official" if (self.used.get(mod) or {}).get("origin") == "official" else "internal"

    def source(self, mod: str) -> str:
        d = self.used.get(mod) or {}
        return "demo" if d.get("source") == "demo" else "official statement" if d.get("origin") == "official" else "saved data"

    def sorted_rows(self, mod: str) -> list:
        return sorted([r for r in self.rows.get(mod, []) if r.get("period") not in (None, "")], key=lambda r: str(r["period"]))

    def sector_text(self) -> str:
        lst = self.profile.get("listing") or {}
        return " ".join(str(x) for x in (self.profile.get("sector"), lst.get("sector"), lst.get("name"), ((self.public or {}).get("sector") or {}).get("name")) if x)


def ev(c: Ctx, mod: str, metric: str, value, unit: str, period, basis: str, calc: str, origin: Optional[str] = None) -> dict:
    org = origin or c.origin(mod)
    src = c.source(mod) if mod in c.used else ("public market data" if org == "public" else "saved data")
    return {"module": mod, "metric": metric, "value": value, "unit": unit, "period": None if period is None else str(period), "basis": basis, "calculation": calc, "origin": org, "source": src}


def finding(comp, fid, sev, kind, title, detail, primary: dict, more=None, action=None) -> dict:
    """A finding: flat citation of its primary evidence plus the full evidence list. Risks, conflicts and opportunities must carry an action."""
    assert kind in ("strength", "info") or action, fid
    evid = [primary] + list(more or [])
    out = {"id": fid, "component": comp, "severity": sev, "kind": kind, "title": title, "detail": detail, "module": primary["module"], "metric": primary["metric"], "value": primary["value"],
           "unit": primary["unit"], "period": primary["period"], "basis": primary["basis"], "calculation": primary["calculation"], "origin": primary["origin"], "evidence": evid}
    if action:
        out["action"] = action
    return out


def act(text, horizon, kpi, direction, limits, rationale=None) -> dict:
    return {"action": text, "horizon": horizon, "kpi": kpi, "expectedDirection": direction, "limitations": limits, "rationale": rationale}


def comp_result(cid, findings, needs=None, reason=None, extra=None) -> dict:
    title = dict(COMPONENTS)[cid]
    if reason:
        return {"id": cid, "title": title, "status": "cannot_assess", "findings": [], "evidence": [], "reason": reason, "needs": needs or [], **(extra or {})}
    findings = sorted(findings, key=lambda f: (-SEV[f["severity"]], f["id"]))
    return {"id": cid, "title": title, "status": "assessed", "findings": findings, "evidence": [e for f in findings for e in f["evidence"]], "reason": None, "needs": [], **(extra or {})}


# ----------------------------------------------------------------------------------------------------------------- shared reads
def kpi_series(c: Ctx) -> list:
    out = []
    for r in c.sorted_rows("kpi"):
        out.append({"period": str(r["period"]), "revenue": _f(r.get("revenue")), "costs": _f(r.get("costs")), "customers": _f(r.get("customers")), "target": _f(r.get("target_revenue"))})
    return out


def risk_year(c: Ctx):
    return ratios_mod.latest_year(c.res.get("risk"))


def risk_ratios(c: Ctx) -> dict:
    y = risk_year(c)
    return {r["id"]: r["value"] for r in (y or {}).get("ratios", []) if r.get("available")}


def ue_metrics(c: Ctx) -> dict:
    return {m["id"]: m["value"] for m in (c.res.get("unit_economics") or {}).get("metrics", []) if m.get("value") is not None}


def contribution_margin(c: Ctx):
    cm = ue_metrics(c).get("contribution_margin")
    if cm is not None:
        return cm, "Unit economics"
    costed = [p for p in (c.res.get("pricing") or {}).get("products", []) if p.get("marginPct") is not None and p.get("revenue")]
    if costed:
        return sum(p["marginPct"] / 100 * p["revenue"] for p in costed) / sum(p["revenue"] for p in costed), "Pricing"
    return None, None


def cash_view(c: Ctx) -> Optional[dict]:
    """Per-period net cash change and the latest position from the Cash Flow module rows only. Profit is never substituted for cash."""
    rows = c.sorted_rows("cashflow")
    if not rows:
        return None
    pts = []
    for r in rows:
        o, i, x, cl = _f(r.get("opening_cash")), _f(r.get("cash_inflows")), _f(r.get("cash_outflows")), _f(r.get("closing_cash"))
        op, iv, fi = _f(r.get("operating_cf")), _f(r.get("investing_cf")), _f(r.get("financing_cf"))
        net = None
        if i is not None and x is not None:
            net = i - abs(x) if x >= 0 else i + x
        elif None not in (op, iv, fi):
            net = op + iv + fi
        elif o is not None and cl is not None:
            net = cl - o
        if cl is None and o is not None and net is not None:
            cl = o + net
        pts.append({"period": str(r["period"]), "opening": o, "closing": cl, "net": net, "operating": op, "reconciles": None if None in (o, cl, net) else abs(o + net - cl) <= max(1.0, 0.005 * abs(cl))})
    return {"points": pts, "monthly": all(re.match(r"^\d{4}-\d{2}$", p["period"]) for p in pts)}


# ----------------------------------------------------------------------------------------------------------------- components
def financial_management(c: Ctx) -> dict:
    s = [x for x in kpi_series(c) if x["revenue"] is not None]
    fs: list = []
    if len(s) < 2 and not risk_year(c):
        return comp_result("financial_management", [], ["kpi: revenue and costs for at least two periods", "or risk: annual statements"], "needs KPI revenue and costs for at least two periods, or Financial Health statements")
    if len(s) >= 2:
        a, b = s[-2], s[-1]
        gr = _pct(b["revenue"], a["revenue"])
        per = f"{a['period']} to {b['period']}"
        rev_ev = ev(c, "kpi", "revenue growth %", _r(gr, 2), "%", per, "calculated", "(revenue - previous revenue) / previous revenue")
        if b["costs"] is not None and a["costs"] is not None:
            gc = _pct(b["costs"], a["costs"])
            p0, p1 = a["revenue"] - a["costs"], b["revenue"] - b["costs"]
            gp = _pct(p1, p0)
            cost_ev = ev(c, "kpi", "cost growth %", _r(gc, 2), "%", per, "calculated", "(costs - previous costs) / previous costs")
            prof_ev = ev(c, "kpi", "revenue minus entered costs change %", _r(gp, 2), "%", per, "calculated", "(profit - previous profit) / |previous profit|, profit = revenue - entered costs")
            ctx_text = f"Revenue changed {_r(gr)}%, entered costs changed {_r(gc)}% and revenue minus entered costs changed {_r(gp)}% ({per}). Costs entered may be incomplete."
            if gr > 0 and gc < gr and p1 > p0:
                fs.append(finding("financial_management", "efficiency_improved", "info", "strength", "Cost growth is below revenue growth: operating efficiency improved",
                                  ctx_text + " Cost growth below revenue growth can mean better operating efficiency; it is not treated as negative.", prof_ev, [rev_ev, cost_ev]))
            elif gr > 0 and gc > gr and p1 < p0:
                fs.append(finding("financial_management", "costs_outgrow_revenue", "medium", "risk", "Costs grew faster than revenue and revenue minus costs fell",
                                  ctx_text, prof_ev, [rev_ev, cost_ev], act("Find which cost lines grew faster than sales in " + b["period"] + " and decide which are one-off and which are structural.", "next30",
                                                                          "Revenue minus entered costs / revenue (%)", "improve", "Entered costs may be incomplete; one month can reflect timing.",
                                                                          "Cost growth above revenue growth together with a lower profit.")))
            elif gr > 0 and gc > gr:
                fs.append(finding("financial_management", "costs_faster_profit_up", "info", "info", "Costs grew faster than revenue, but revenue minus costs still rose",
                                  ctx_text + " Read together this is not a deterioration; watch whether the gap keeps widening.", prof_ev, [rev_ev, cost_ev]))
            elif gr <= 0 and gc > 0:
                fs.append(finding("financial_management", "revenue_down_costs_up", "high" if p1 < 0 else "medium", "risk", "Revenue fell while entered costs rose",
                                  ctx_text, prof_ev, [rev_ev, cost_ev], act("Review the cost base against the lower revenue and agree which costs to flex first.", "immediate" if p1 < 0 else "next30", "Revenue minus entered costs",
                                                                          "improve", "Costs entered may be incomplete; a single fall may be seasonal.", "Revenue down and costs up in the same period.")))
            elif gr <= 0 and gc < gr:
                fs.append(finding("financial_management", "costs_cut_faster", "info", "info", "Costs fell faster than revenue", ctx_text, prof_ev, [rev_ev, cost_ev]))
            if p1 < 0:
                fs.append(finding("financial_management", "loss_making", "high", "risk", f"Revenue minus entered costs is negative in {b['period']}",
                                  f"Revenue {_r(b['revenue'], 0):,.0f} against entered costs {_r(b['costs'], 0):,.0f}.".replace(",", " "),
                                  ev(c, "kpi", "revenue minus entered costs", _r(p1, 2), "money", b["period"], "calculated", "revenue - entered costs"),
                                  [ev(c, "kpi", "revenue", b["revenue"], "money", b["period"], "calculated", "as entered"), ev(c, "kpi", "costs", b["costs"], "money", b["period"], "calculated", "as entered")],
                                  act("Set a cost or price move that returns monthly revenue minus costs above zero, with an owner and a date.", "immediate", "Revenue minus entered costs", "improve",
                                      "Based only on entered costs.", "Revenue minus entered costs below zero.")))
            if len(s) >= 6 and all(x["costs"] is not None for x in s):
                m0, m1 = (s[0]["revenue"] - s[0]["costs"]) / s[0]["revenue"] * 100, (s[-1]["revenue"] - s[-1]["costs"]) / s[-1]["revenue"] * 100
                fs.append(finding("financial_management", "margin_window", "info", "strength" if m1 >= m0 else "info", f"Margin moved {_r(m1 - m0)} percentage points over {len(s)} periods",
                                  f"{_r(m0)}% to {_r(m1)}% ({s[0]['period']} to {s[-1]['period']}). Absolute change in percentage points.",
                                  ev(c, "kpi", "margin change (pp)", _r(m1 - m0, 2), "pp", f"{s[0]['period']} to {s[-1]['period']}", "calculated", "margin last - margin first, margin = (revenue - costs) / revenue")))
        else:
            fs.append(finding("financial_management", "revenue_growth_only", "info", "info", f"Revenue changed {_r(gr)}% ({per}); costs are missing so profit is not assessed",
                              "Without entered costs, no cost or profit statement is made.", rev_ev))
    y = risk_year(c)
    if y:
        rows = c.sorted_rows("risk")
        revs = [(str(r["period"]), _f(r.get("revenue")), _f(r.get("net_income"))) for r in rows]
        if len(revs) >= 2 and revs[-1][1] is not None and revs[-2][1]:
            g = _pct(revs[-1][1], revs[-2][1])
            fs.append(finding("financial_management", "annual_revenue_growth", "info", "info", f"Annual revenue changed {_r(g)}% ({revs[-2][0]} to {revs[-1][0]})", "From the annual statements in Financial Health.",
                              ev(c, "risk", "annual revenue growth %", _r(g, 2), "%", f"{revs[-2][0]} to {revs[-1][0]}", "calculated", "(revenue - previous year revenue) / previous year revenue")))
        if revs[-1][1] and revs[-1][2] is not None:
            nm = revs[-1][2] / revs[-1][1] * 100
            fs.append(finding("financial_management", "net_margin", "low" if nm < 0 else "info", "risk" if nm < 0 else "info", f"Net margin is {_r(nm)}% in {revs[-1][0]}", "Net income divided by revenue from the annual statements.",
                              ev(c, "risk", "net margin %", _r(nm, 2), "%", revs[-1][0], "calculated", "net income / revenue"),
                              action=act("Check what drives the net loss (operating result, interest, one-offs) in the annual statements.", "next90", "Net margin (%)", "improve", "Annual figures only; no intra-year view.") if nm < 0 else None))
    if not fs:
        return comp_result("financial_management", [], ["kpi: costs for at least two periods"], "the entered figures do not allow a revenue and cost comparison")
    return comp_result("financial_management", fs)


def risk_management(c: Ctx) -> dict:
    y = risk_year(c)
    if not y:
        return comp_result("risk_management", [], ["risk: balance sheet and income figures"], "needs Financial Health (balance sheet) data")
    per, fs, rr = str(y["period"]), [], risk_ratios(c)
    z = y.get("altman") or {}
    fin_inst = bool(_FIN_INST.search(c.sector_text()))
    if fin_inst:
        fs.append(finding("risk_management", "distress_model_not_applicable", "info", "info", "Distress score models are not applied to banks, insurers and other financial institutions",
                          "The Altman Z″ screening score is not meaningful for specialised financial institutions; use sector-specific solvency measures.",
                          ev(c, "risk", "Altman Z″ applicability", "not applicable", "", per, "calculated", "sector text matches a financial institution (bank, insurer, asset manager)")))
    elif z.get("value") is not None:
        zone = z.get("zone")
        fs.append(finding("risk_management", "altman_zone", "high" if zone == "distress" else "medium" if zone == "grey" else "info", "risk" if zone in ("grey", "distress") else "strength",
                          f"Altman Z″ screening score {z['value']} (zone {zone})", "A screening signal on the entered statements, not a verdict and not calibrated on small Nordic companies.",
                          ev(c, "risk", "Altman Z″", z["value"], "score", per, "calculated", "Altman Z″ from working capital, retained earnings, EBIT and equity ratios (screening signal)"),
                          action=act("Review the weakest Z″ component (working capital, retained earnings, EBIT or equity to liabilities) with your accountant.", "immediate" if zone == "distress" else "next30", "Altman Z″", "improve",
                                     "Screening score on book values; not a prediction.") if zone in ("grey", "distress") else None))
    spec = (("current_ratio", 1.0, "lt", "Current ratio", "x", "high", "immediate", "Agree short-term financing and payment terms so current assets cover current liabilities.", "current assets / current liabilities"),
            ("cash_ratio", 0.2, "lt", "Cash ratio", "x", "medium", "next30", "Build a cash buffer plan against short-term debts.", "cash / current liabilities"),
            ("interest_coverage", 2.0, "lt", "Interest coverage", "x", "medium", "next30", "Test the debt service plan against lower operating profit.", "operating profit / interest expense"),
            ("equity_ratio", 0.2, "lt", "Equity ratio", "ratio", "medium", "next90", "Plan equity or retained earnings build-up to restore a buffer.", "equity / total assets"))
    for rid, thr, _, name, unit, sev, hor, text, calc in spec:
        if rid in rr:
            v = rr[rid]
            low = v < thr
            fs.append(finding("risk_management", f"risk_{rid}", sev if low else "info", "risk" if low else "strength", f"{name} is {_r(v, 2)}" + (f", below the common threshold {thr}" if low else ""), f"Threshold {thr} is a common management rule of thumb.",
                              ev(c, "risk", name, _r(v, 4), unit, per, "calculated", calc), action=act(text, hor, name, "improve", "Balance sheet date figures; thresholds are rules of thumb.", f"{name} below {thr}.") if low else None))
    trend = (c.res.get("risk") or {}).get("trend") or {}
    if trend.get("zChange") is not None and trend["zChange"] < 0 and not fin_inst:
        fs.append(finding("risk_management", "z_falling", "low", "risk", f"Altman Z″ fell by {_r(abs(trend['zChange']), 2)} versus the previous year", "Direction of the screening score between the last two annual statements.",
                          ev(c, "risk", "Z″ change", _r(trend["zChange"], 4), "score", per, "calculated", "Z″ latest year - Z″ previous year"),
                          action=act("Identify which Z″ component weakened year over year.", "next90", "Altman Z″", "improve", "Two data points only.")))
    if not fs:
        return comp_result("risk_management", [], ["risk: liquidity and solvency inputs"], "the Financial Health rows lack the figures for ratios")
    return comp_result("risk_management", fs)


def sales_performance(c: Ctx) -> dict:
    s = [x for x in kpi_series(c) if x["revenue"] is not None]
    j = (c.res.get("journey") or {}).get("stages") or []
    prods = (c.res.get("pricing") or {}).get("products") or []
    if not s and not j and not prods:
        return comp_result("sales_performance", [], ["kpi: revenue, customers, target", "or journey stages", "or pricing sales volumes"], "needs KPI, Customer Journey or Pricing sales data")
    fs = []
    if s and s[-1]["target"]:
        att = s[-1]["revenue"] / s[-1]["target"] * 100
        sev = "info" if att >= 100 else "medium"
        fs.append(finding("sales_performance", "target_attainment", sev, "strength" if att >= 100 else "risk", f"Revenue is {_r(att)}% of target in {s[-1]['period']}", "Revenue against the revenue target entered in KPI.",
                          ev(c, "kpi", "target attainment %", _r(att, 2), "%", s[-1]["period"], "calculated", "revenue / revenue target"),
                          action=act("Locate the main gap to target (volume, price or mix) and decide whether to act on sales or revise the target.", "next30", "Target attainment (%)", "improve", "Depends on how the target was set.") if att < 100 else None))
    if len(s) >= 2 and s[-1]["customers"] is not None and s[-2]["customers"]:
        gcu = _pct(s[-1]["customers"], s[-2]["customers"])
        gr = _pct(s[-1]["revenue"], s[-2]["revenue"])
        fs.append(finding("sales_performance", "customers_change", "info" if gcu >= 0 else "low", "info" if gcu >= 0 else "risk", f"Customers changed {_r(gcu)}% while revenue changed {_r(gr)}%", "Customer count and revenue move separately; the gap shows revenue per customer.",
                          ev(c, "kpi", "customer change %", _r(gcu, 2), "%", f"{s[-2]['period']} to {s[-1]['period']}", "calculated", "(customers - previous customers) / previous customers"),
                          [ev(c, "kpi", "revenue growth %", _r(gr, 2), "%", f"{s[-2]['period']} to {s[-1]['period']}", "calculated", "(revenue - previous revenue) / previous revenue")],
                          act("Check whether the customer decline comes from fewer new or more lost customers.", "next30", "Customers", "improve", "Customer definition may differ between modules.") if gcu < 0 else None))
    if j and len(j) >= 2 and j[-1].get("fromFirstPct") is not None:
        fs.append(finding("sales_performance", "journey_conversion", "info", "info", f"{j[-1]['fromFirstPct']}% of first-stage users reach \"{j[-1]['stage']}\"", "End-to-end conversion in the entered customer journey.",
                          ev(c, "journey", f"conversion to {j[-1]['stage']} %", j[-1]["fromFirstPct"], "%", None, "calculated", "users at stage / users at first stage")))
    tot = sum(p["revenue"] for p in prods if p.get("revenue"))
    if prods and tot > 0:
        top = max(prods, key=lambda p: p.get("revenue") or 0)
        sh = top["revenue"] / tot * 100
        if sh > 60 and len(prods) > 1:
            fs.append(finding("sales_performance", "revenue_concentration", "low", "risk", f"{top['product']} is {_r(sh)}% of priced revenue", "A high share in one product increases dependence on it.",
                              ev(c, "pricing", f"revenue share {top['product']} %", _r(sh, 2), "%", None, "calculated", "product revenue / total priced revenue"),
                              action=act(f"Plan how to grow a second product line alongside {top['product']}.", "longTerm", "Share of top product revenue (%)", "reduce", "Only products entered in Pricing are counted.")))
    if not fs:
        return comp_result("sales_performance", [], ["kpi: target_revenue or customers"], "the entered data has no sales indicators to compare")
    return comp_result("sales_performance", fs)


def marketing_performance(c: Ctx) -> dict:
    ch = [x for x in (c.res.get("campaign") or {}).get("channels", [])]
    if not ch:
        why = "marketing performance is internal data and is not publicly disclosed" if c.ctype == "listed" else "needs Campaign data (spend and attributed revenue per channel)"
        return comp_result("marketing_performance", [], ["campaign: spend, revenue per channel"], why)
    fs = []
    be_cm, be_src = contribution_margin(c)
    be = 1 / be_cm if be_cm and be_cm > 0 else None
    for x in ch:
        if x.get("roas") is None:
            continue
        e = ev(c, "campaign", f"ROAS {x['channel']}", x["roas"], "x", None, "calculated", "attributed revenue / ad spend")
        if be is not None:
            be_ev = ev(c, "campaign", "break-even ROAS", _r(be, 4), "x", None, "calculated", f"1 / contribution margin ({be_src})")
            if x["roas"] < be:
                fs.append(finding("marketing_performance", f"roas_below_{x['channel']}", "high", "risk", f"{x['channel']}: ROAS {_r(x['roas'], 2)}x is below break-even {_r(be, 2)}x", "Attributed revenue does not cover the variable costs of what the ads sold.",
                                  e, [be_ev], act(f"Review or pause {x['channel']} spend, or improve targeting and the offer.", "immediate", "ROAS", "improve", "Attribution is as reported by the user.", "ROAS below 1 / contribution margin.")))
            else:
                fs.append(finding("marketing_performance", f"roas_ok_{x['channel']}", "info", "strength", f"{x['channel']}: ROAS {_r(x['roas'], 2)}x is above break-even {_r(be, 2)}x", "Covers variable costs on the entered figures.", e, [be_ev]))
        else:
            fs.append(finding("marketing_performance", f"roas_{x['channel']}", "info", "info", f"{x['channel']}: ROAS {_r(x['roas'], 2)}x; break-even cannot be assessed", "A contribution margin (Unit economics or Pricing unit costs) is needed to judge whether this return is enough.", e))
    tot = sum(x.get("spend") or 0 for x in ch)
    if tot > 0 and len(ch) > 1:
        top = max(ch, key=lambda x: x.get("spend") or 0)
        sh = top["spend"] / tot * 100
        if sh > 70:
            fs.append(finding("marketing_performance", "spend_concentration", "low", "risk", f"{top['channel']} takes {_r(sh)}% of ad spend", "Most spend depends on one channel.",
                              ev(c, "campaign", f"spend share {top['channel']} %", _r(sh, 2), "%", None, "calculated", "channel spend / total spend"),
                              action=act("Test a small budget on a second channel and compare ROAS.", "next90", "Spend share of the top channel (%)", "reduce", "Needs comparable attribution across channels.")))
    cac = ue_metrics(c).get("cac")
    if cac is not None:
        fs.append(finding("marketing_performance", "cac_reference", "info", "info", f"Customer acquisition cost is {_r(cac, 2)}", "From Unit economics, calculated from marketing spend and new customers.", ev(c, "unit_economics", "CAC", _r(cac, 4), "money", None, "calculated", "marketing spend / new customers")))
    return comp_result("marketing_performance", fs)


def _p1(c: Ctx):
    out = []
    for h in (c.res.get("behavior") or {}).get("cohorts", []):
        rp = h.get("retentionPct") or {}
        v = rp.get("1") if rp.get("1") is not None else rp.get("1.0")
        if v is not None:
            out.append((h["cohort"], h.get("size"), v))
    return out


def customer_behaviour(c: Ctx) -> dict:
    p1, um = _p1(c), ue_metrics(c)
    voc = (c.res.get("voc") or {}).get("themes") or []
    jr = (c.res.get("journey") or {}).get("stages") or []
    if not (p1 or um or voc or jr):
        why = "customer behaviour is internal data and is not publicly disclosed" if c.ctype == "listed" else "needs Customer Behaviour, Unit economics, Voice of Customer or Journey data"
        return comp_result("customer_behaviour", [], ["behavior: cohorts", "unit_economics: customers and churn", "voc: theme scores"], why)
    fs = []
    if p1:
        un = sum(v for _, _, v in p1) / len(p1)
        w = [(s, v) for _, s, v in p1 if s]
        wt = sum(s * v for s, v in w) / sum(s for s, _ in w) if w else None
        low = un < 50
        fs.append(finding("customer_behaviour", "cohort_retention_p1", "medium" if low else "info", "risk" if low else "info", f"Period-one retention averages {_r(un)}% across {len(p1)} cohort(s)" + (f" (size weighted {_r(wt)}%)" if wt is not None else ""),
                          "Only cohorts with an observed period one are counted; missing observations are not zero.",
                          ev(c, "behavior", "average period-one retention %", _r(un, 2), "%", None, "calculated", "mean of retention after one period over eligible cohorts"),
                          [ev(c, "behavior", "eligible cohorts", len(p1), "count", None, "calculated", "cohorts with an observed period one")],
                          act("Look at what happens to new customers in the first period (onboarding, first purchase, follow-up).", "next30", "Period-one retention (%)", "improve", "Few cohorts; small cohorts vary a lot.") if low else None))
        if len(p1) >= 2:
            d = p1[-1][2] - p1[0][2]
            fs.append(finding("customer_behaviour", "cohort_p1_change", "info", "info", f"Period-one retention moved {_r(d)} percentage points between the first and latest cohort", f"{p1[0][0]}: {_r(p1[0][2])}% to {p1[-1][0]}: {_r(p1[-1][2])}% (relative {_r(_pct(p1[-1][2], p1[0][2]))}%).",
                              ev(c, "behavior", "period-one retention change (pp)", _r(d, 2), "pp", f"{p1[0][0]} to {p1[-1][0]}", "calculated", "retention latest cohort - retention first cohort")))
    if um.get("churn_rate") is not None:
        ch = um["churn_rate"]
        fs.append(finding("customer_behaviour", "churn_rate", "medium" if ch > 0.10 else "info", "risk" if ch > 0.10 else "info", f"Churn is {_r(ch * 100)}% per period", "Customers lost divided by customers at the start, averaged over periods.",
                          ev(c, "unit_economics", "churn rate", _r(ch, 4), "ratio", None, "calculated", "customers lost / customers at start, averaged"),
                          action=act("Contact recently lost customers and list the top reasons.", "next30", "Churn rate", "reduce", "Needs customers lost per period to be complete.") if ch > 0.10 else None))
    if um.get("ltv_to_cac") is not None and um["ltv_to_cac"] < 3:
        fs.append(finding("customer_behaviour", "ltv_cac_low", "high" if um["ltv_to_cac"] < 1 else "medium", "risk", f"LTV : CAC is {_r(um['ltv_to_cac'], 2)} (estimate)", "Each new customer is expected to return little more than it costs to win; the estimate rests on average churn and margin.",
                          ev(c, "unit_economics", "LTV : CAC", _r(um["ltv_to_cac"], 4), "x", None, "estimated", "LTV / CAC; LTV = ARPU x contribution margin / churn"),
                          action=act("Work on retention or margin, or lower acquisition cost, then re-measure with more periods.", "next90", "LTV : CAC", "improve", "Estimate; few periods make it unstable.", "LTV : CAC under 3.")))
    if voc:
        low = voc[0]
        if low["scorePct"] < 70:
            fs.append(finding("customer_behaviour", "voc_low", "medium", "risk", f"Customers rate \"{low['theme']}\" lowest ({low['scorePct']}%)", "The lowest rated theme is the clearest weakness in feedback.", ev(c, "voc", f"{low['theme']} score %", low["scorePct"], "%", None, "calculated", "average rating / top of scale"),
                              action=act(f"Pick one concrete improvement for \"{low['theme']}\" and re-survey.", "next90", f"{low['theme']} score (%)", "improve", "Aggregated scores only; no text analysed.")))
        else:
            fs.append(finding("customer_behaviour", "voc_ok", "info", "strength", f"All rated themes score at least 70% (lowest: \"{low['theme']}\" {low['scorePct']}%)", "From aggregated customer ratings.", ev(c, "voc", f"{low['theme']} score %", low["scorePct"], "%", None, "calculated", "average rating / top of scale")))
    drops = [s for s in jr[1:] if s.get("dropOffPct") is not None]
    if drops:
        w = max(drops, key=lambda s: s["dropOffPct"])
        if w["dropOffPct"] > 50:
            fs.append(finding("customer_behaviour", "journey_dropoff", "medium", "risk", f"{w['dropOffPct']}% of users drop off at \"{w['stage']}\"", "The largest step loss in the entered journey.", ev(c, "journey", f"drop-off at {w['stage']} %", w["dropOffPct"], "%", None, "calculated", "1 - users at stage / users at previous stage"),
                              action=act(f"Investigate why users leave at \"{w['stage']}\" before adding more traffic.", "next30", "Step conversion (%)", "improve", "Journey counts are as entered.")))
    return comp_result("customer_behaviour", fs)


def pricing_profitability(c: Ctx) -> dict:
    prods = (c.res.get("pricing") or {}).get("products") or []
    s = kpi_series(c)
    if not prods and not (s and s[-1]["costs"] is not None and s[-1]["revenue"]):
        return comp_result("pricing_profitability", [], ["pricing: price, unit_cost, quantity", "or kpi: revenue and costs"], "needs Pricing unit costs or KPI revenue and costs")
    fs = []
    for p in prods:
        mp = p.get("marginPct")
        if mp is None:
            continue
        e = ev(c, "pricing", f"unit margin % ({p['product']})", mp, "%", None, "calculated", "(price - unit cost) / price")
        if mp < 20:
            fs.append(finding("pricing_profitability", f"thin_margin_{p['product']}", "high" if mp < 0 else "medium", "risk", f"{p['product']}: unit margin is {mp}%", "A thin margin leaves little room for discounts, ads or cost increases.", e,
                              action=act(f"Review the price or unit cost of {p['product']}.", "immediate" if mp < 0 else "next30", f"Unit margin {p['product']} (%)", "improve", "Unit cost as entered; overheads not allocated.", "Unit margin under 20%.")))
    tot = sum(p.get("contribution") or 0 for p in prods)
    if prods and tot > 0:
        top = max(prods, key=lambda p: p.get("contribution") or 0)
        fs.append(finding("pricing_profitability", "top_contribution", "info", "info", f"{top['product']} gives {_r(top['contribution'] / tot * 100)}% of contribution", "Where the unit margin is earned.", ev(c, "pricing", f"contribution share {top['product']} %", _r(top["contribution"] / tot * 100, 2), "%", None, "calculated", "product contribution / total contribution")))
    if s and s[-1]["costs"] is not None and s[-1]["revenue"]:
        mg = (s[-1]["revenue"] - s[-1]["costs"]) / s[-1]["revenue"] * 100
        fs.append(finding("pricing_profitability", "company_margin", "info", "info", f"Company margin is {_r(mg)}% in {s[-1]['period']}", "Revenue minus entered costs over revenue.", ev(c, "kpi", "profit margin %", _r(mg, 2), "%", s[-1]["period"], "calculated", "(revenue - costs) / revenue")))
    if not fs:
        return comp_result("pricing_profitability", [], ["pricing: unit_cost"], "unit costs are missing, so margins cannot be assessed")
    return comp_result("pricing_profitability", fs)


def strategic_management(c: Ctx, others: list) -> dict:
    g = (c.res.get("governance") or {}).get("items") or []
    s = kpi_series(c)
    fs = []
    bad = [i for i in g if i["status"] == "off_track"]
    if g:
        fs.append(finding("strategic_management", "governance_status", "high" if bad and len(bad) * 2 >= len(g) else "medium" if bad else "info", "risk" if bad else "strength", f"{len(bad)} of {len(g)} governance KPIs are off track",
                          (", ".join(i["kpi"] for i in bad) + ".") if bad else "No governance KPI is off track.", ev(c, "governance", "KPIs off track", len(bad), "count", None, "calculated", "status from current value vs target"),
                          [ev(c, "governance", f"{i['kpi']} (current vs target {i['target']})", i["current"], i.get("unit") or "", None, "calculated", "current value vs target") for i in bad][:4],
                          act("Agree an owner and a recovery step for each off-track KPI and review them monthly.", "next30" if len(bad) * 2 < len(g) else "immediate", "KPIs off track", "reduce", "Targets are set by you; the rule only compares values.") if bad else None))
    hit = [x for x in others if x["status"] == "assessed" and any(f["severity"] in ("high", "medium") and f["kind"] == "risk" for f in x["findings"])]
    if len(hit) >= 3:
        fs.append(finding("strategic_management", "pressure_across_areas", "medium", "risk", f"{len(hit)} areas show medium or high flags at the same time", ", ".join(x["title"] for x in hit) + ".",
                          ev(c, "advisor", "areas with medium or high flags", len(hit), "count", None, "calculated", "count of components with a medium or high risk finding", "internal"),
                          action=act("Sequence the fixes: first cash and liquidity, then margin, then growth; avoid starting all at once.", "next30", "Areas with medium or high flags", "reduce", "Priorities below show the ranked order.")))
    cov = len(c.used)
    if not fs and not s:
        return comp_result("strategic_management", [], ["governance: KPIs with targets", "kpi: revenue_target"], "needs Governance KPIs or KPI targets")
    if cov < 5:
        fs.append(finding("strategic_management", "data_coverage", "info", "info", f"Only {cov} module(s) have data", "Cross-area conclusions need several modules.", ev(c, "advisor", "modules with data", cov, "count", None, "calculated", "count of confirmed modules", "internal"),
                          action=None))
    return comp_result("strategic_management", fs) if fs else comp_result("strategic_management", [], ["governance"], "needs Governance KPIs or KPI targets")


def market_competitor(c: Ctx) -> dict:
    prods = [p for p in (c.res.get("pricing") or {}).get("products", []) if p.get("priceVsCompetitorPct") is not None]
    pub = c.public if c.ctype == "listed" else None
    fs, needs = [], []
    for p in prods:
        pv = p["priceVsCompetitorPct"]
        e = ev(c, "pricing", f"price vs competitor % ({p['product']})", pv, "%", None, "calculated", "(own average price - competitor price) / competitor price")
        if pv > 5:
            fs.append(finding("market_competitor", f"premium_{p['product']}", "low", "info", f"{p['product']} is priced {pv}% above the competitor price you entered", "Position only; whether the premium is justified depends on perceived value.", e))
        elif pv < -5:
            fs.append(finding("market_competitor", f"discount_{p['product']}", "low", "opportunity", f"{p['product']} is priced {abs(pv)}% below the competitor price you entered", "There may be room for a small test; elasticity is not known from this data.", e,
                              action=act(f"Test a small price rise on part of {p['product']} sales and watch volume.", "next90", f"Unit margin {p['product']} (%)", "improve", "Competitor price is entered by you, not market-verified.")))
    if pub:
        pf = ((pub.get("market") or {}).get("performance")) or {}
        price = (pub.get("market") or {}).get("price") or {}
        for k in ("1y", "3y", "5y", "10y"):
            if _f(pf.get(k)) is not None:
                fs.append(finding("market_competitor", f"public_perf_{k}", "info", "info", f"Public context: share price performance {k}: {_r(_f(pf[k]))}% (market data, not advice)",
                                  "Labelled public market context; it is not a management result and not an investment signal.", ev(c, "public_market", f"share price performance {k} %", _r(_f(pf[k]), 2), "%", price.get("asOf"), "market", "provider price history; as retrieved", "public")))
        comp = ((pub.get("sector") or {}).get("comparison")) or {}
        items = [(k, v) for k, v in (comp.items() if isinstance(comp, dict) else []) if isinstance(v, (int, float)) and not isinstance(v, bool)]
        for k, v in sorted(items)[:6]:
            fs.append(finding("market_competitor", f"sector_{k}", "info", "info", f"Public context: sector comparison {k} = {_r(v, 2)}", "Sector reference from the public market database; labelled context only.", ev(c, "public_market", f"sector comparison {k}", _r(v, 4), "", None, "market", "sector reference statistic", "public")))
    if not fs:
        if c.ctype == "listed":
            needs = ["public: refresh market data and sector comparison (Listed > Refresh)", "pricing: competitor_price"]
            return comp_result("market_competitor", [], needs, "needs public market data or sector comparison for the linked company, or competitor prices entered in Pricing")
        return comp_result("market_competitor", [], ["pricing: competitor_price"], "needs competitor prices in Pricing; market data is not used for non-listed companies")
    return comp_result("market_competitor", fs)


def cash_flow_liquidity(c: Ctx) -> dict:
    cv = cash_view(c)
    if not cv:
        return comp_result("cash_flow_liquidity", [], ["cashflow: monthly opening, inflows, outflows, closing cash"], "needs Cash Flow data; accounting profit is never used as a substitute for cash flow. Balance sheet liquidity ratios are under Risk management")
    pts, fs = cv["points"], []
    last = pts[-1]
    nets = [p["net"] for p in pts if p["net"] is not None]
    recent = nets[-3:]
    if last["net"] is not None:
        fs.append(finding("cash_flow_liquidity", "net_cash_change", "medium" if last["net"] < 0 else "info", "risk" if last["net"] < 0 else "info", f"Net cash change is {_r(last['net'], 0):,.0f} in {last['period']}".replace(",", " "),
                          "Cash in minus cash out for the latest period.", ev(c, "cashflow", "net cash change", _r(last["net"], 2), "money", last["period"], "calculated", "cash inflows - cash outflows (or sum of operating, investing and financing flows)"),
                          action=act("Review the largest cash outflows of the period and which can be delayed or reduced.", "next30", "Net cash change", "improve", "One period can be timing.", "Net cash change below zero.") if last["net"] < 0 else None))
    if cv["monthly"] and recent and last["closing"] is not None:
        avg = sum(recent) / len(recent)
        if avg < 0:
            runway = last["closing"] / -avg
            sev = "high" if runway < 3 else "medium" if runway < 6 else "low"
            fs.append(finding("cash_flow_liquidity", "cash_runway", sev, "risk", f"Cash runway is about {_r(runway)} months at the recent burn", f"Closing cash {_r(last['closing'], 0):,.0f} divided by the average net outflow of the last {len(recent)} month(s).".replace(",", " "),
                              ev(c, "cashflow", "cash runway", _r(runway, 2), "months", last["period"], "estimated", f"closing cash / -(average net cash change of the last {len(recent)} months)"),
                              [ev(c, "cashflow", "average net cash change", _r(avg, 2), "money", last["period"], "calculated", "mean of the last months")],
                              act("Secure financing or cut outflows so that runway exceeds 6 months; set a weekly cash review until then.", "immediate" if runway < 3 else "next30", "Cash runway (months)", "improve", "Assumes the recent burn continues; estimate.", "Runway below 6 months.") if runway < 6 else None) if runway < 6 else
                      finding("cash_flow_liquidity", "cash_runway", "low", "info", f"Cash runway is about {_r(runway)} months at the recent burn", "Closing cash over the average net outflow.", ev(c, "cashflow", "cash runway", _r(runway, 2), "months", last["period"], "estimated", "closing cash / -(average net cash change)")))
    if last["operating"] is not None and last["operating"] < 0:
        fs.append(finding("cash_flow_liquidity", "operating_cf_negative", "medium", "risk", f"Operating cash flow is negative in {last['period']}", "The core business consumed cash in the period.", ev(c, "cashflow", "operating cash flow", _r(last["operating"], 2), "money", last["period"], "calculated", "as entered"),
                          action=act("Check receivables, stock and supplier terms: where operating cash is tied up.", "next30", "Operating cash flow", "improve", "Timing effects possible.")))
    bad = [p for p in pts if p["reconciles"] is False]
    if bad:
        fs.append(finding("cash_flow_liquidity", "reconciliation_mismatch", "low", "risk", f"Opening cash + net flow differs from closing cash in {len(bad)} period(s)", "Reported, not corrected.", ev(c, "cashflow", "reconciliation mismatches", len(bad), "count", bad[-1]["period"], "calculated", "opening + net cash change vs closing cash, within 0.5%"),
                          action=act("Reconcile opening, flows and closing cash against the bank statements.", "next30", "Reconciliation mismatches", "reduce", "Cannot tell which figure is wrong.")))
    if len(pts) >= 2 and pts[0]["opening"] is not None and last["closing"] is not None and last["closing"] < pts[0]["opening"]:
        fs.append(finding("cash_flow_liquidity", "closing_below_opening", "low", "info", "Closing cash is below opening cash over the period shown", f"{pts[0]['period']} to {last['period']}.", ev(c, "cashflow", "closing minus opening cash", _r(last["closing"] - pts[0]["opening"], 2), "money", f"{pts[0]['period']} to {last['period']}", "calculated", "closing cash latest - opening cash first")))
    if not fs:
        return comp_result("cash_flow_liquidity", [], ["cashflow: cash inflows and outflows or closing cash"], "the entered cash rows do not allow a net change or position")
    return comp_result("cash_flow_liquidity", fs)


def build_components(c: Ctx) -> list:
    base = {f.__name__: f(c) for f in (financial_management, risk_management, sales_performance, marketing_performance, customer_behaviour, pricing_profitability, market_competitor, cash_flow_liquidity)}
    strategic = strategic_management(c, list(base.values()))
    base["strategic_management"] = strategic
    return [base[cid] for cid, _ in COMPONENTS]


# ----------------------------------------------------------------------------------------------------------------- coordination
def conflicts(c: Ctx, comps: list) -> list:
    """Explicit pairs of signals that pull in different directions. Each check is detected, not detected or cannot_assess."""
    out = []
    s = [x for x in kpi_series(c) if x["revenue"] is not None]
    gr = _pct(s[-1]["revenue"], s[-2]["revenue"]) if len(s) >= 2 else None
    cv = cash_view(c)
    rr = risk_ratios(c)
    um = ue_metrics(c)
    ch = (c.res.get("campaign") or {}).get("channels") or []
    prods = (c.res.get("pricing") or {}).get("products") or []
    voc = (c.res.get("voc") or {}).get("themes") or []
    p1 = _p1(c)

    def add(cid, pair, title, state, sev=None, text=None, evid=None, need=None, action=None):
        out.append({"id": cid, "pair": pair, "title": title, "status": state, "severity": sev, "statement": text if state == "detected" else (f"Cannot assess: needs {need}." if state == "cannot_assess" else "Not detected on the entered data."),
                    "evidence": evid or [], "needs": [need] if need and state == "cannot_assess" else [], "action": action})

    # 1 growth vs liquidity
    liq = []
    if cv and cv["monthly"]:
        nets = [p["net"] for p in cv["points"] if p["net"] is not None][-3:]
        if nets and cv["points"][-1]["closing"] is not None and sum(nets) / len(nets) < 0 and cv["points"][-1]["closing"] / -(sum(nets) / len(nets)) < 6:
            liq.append(ev(c, "cashflow", "cash runway", _r(cv["points"][-1]["closing"] / -(sum(nets) / len(nets)), 2), "months", cv["points"][-1]["period"], "estimated", "closing cash / -(average net cash change of the last months)"))
    if rr.get("current_ratio") is not None and rr["current_ratio"] < 1:
        liq.append(ev(c, "risk", "Current ratio", _r(rr["current_ratio"], 4), "x", (risk_year(c) or {}).get("period"), "calculated", "current assets / current liabilities"))
    if gr is None or (not cv and not rr):
        add("growth_vs_liquidity", ["revenue growth", "liquidity"], "Revenue growth vs liquidity", "cannot_assess", need="KPI revenue for two periods and Cash Flow or Financial Health data")
    elif gr > 0 and liq:
        add("growth_vs_liquidity", ["revenue growth", "liquidity"], "Revenue growth vs liquidity", "detected", "high", f"Revenue grew {_r(gr)}% while liquidity is tight. Growth can consume cash before it is collected.",
            [ev(c, "kpi", "revenue growth %", _r(gr, 2), "%", s[-1]["period"], "calculated", "(revenue - previous revenue) / previous revenue")] + liq,
            act("Fund growth explicitly: check payment terms, stock and receivables before pushing growth further.", "immediate", "Cash runway / current ratio", "improve", "Depends on how growth is financed."))
    else:
        add("growth_vs_liquidity", ["revenue growth", "liquidity"], "Revenue growth vs liquidity", "not_detected")
    # 2 ROAS vs LTV:CAC
    cm, _src = contribution_margin(c)
    be = 1 / cm if cm and cm > 0 else 1.0
    good = [x for x in ch if x.get("roas") is not None and x["roas"] >= be]
    if not ch or um.get("ltv_to_cac") is None:
        add("roas_vs_ltv_cac", ["return on ad spend", "customer lifetime value"], "ROAS vs LTV : CAC", "cannot_assess", need="Campaign (ROAS) and Unit economics (LTV : CAC)")
    elif good and um["ltv_to_cac"] < 3:
        add("roas_vs_ltv_cac", ["return on ad spend", "customer lifetime value"], "ROAS vs LTV : CAC", "detected", "medium", f"At least one channel returns more than its break-even ROAS, yet LTV : CAC is {_r(um['ltv_to_cac'], 2)} (estimate, under 3). The first purchase pays back, but lifetime value may not justify acquisition cost.",
            [ev(c, "campaign", f"ROAS {good[0]['channel']}", good[0]["roas"], "x", None, "calculated", "attributed revenue / ad spend"), ev(c, "unit_economics", "LTV : CAC", _r(um["ltv_to_cac"], 4), "x", None, "estimated", "LTV / CAC")],
            act("Compare channel ROAS with repeat purchases: favour channels that bring customers who stay.", "next90", "LTV : CAC", "improve", "LTV is an estimate that rests on average churn."))
    else:
        add("roas_vs_ltv_cac", ["return on ad spend", "customer lifetime value"], "ROAS vs LTV : CAC", "not_detected")
    # 3 price premium vs VOC price complaints
    price_t = next((t for t in voc if re.search(r"pric|pris|hinta|hind", str(t["theme"]), re.I)), None)
    prem = [p for p in prods if (p.get("priceVsCompetitorPct") or 0) > 5]
    if not prods or not voc:
        add("price_vs_voc", ["price position", "customer price feedback"], "Price position vs customer price feedback", "cannot_assess", need="Pricing (competitor price) and Voice of Customer (a price theme)")
    elif prem and price_t and price_t["scorePct"] < 70:
        add("price_vs_voc", ["price position", "customer price feedback"], "Price position vs customer price feedback", "detected", "medium", f"{prem[0]['product']} is priced {prem[0]['priceVsCompetitorPct']}% above the competitor price while customers rate price {price_t['scorePct']}%. Price may be a barrier.",
            [ev(c, "pricing", f"price vs competitor % ({prem[0]['product']})", prem[0]["priceVsCompetitorPct"], "%", None, "calculated", "(own price - competitor price) / competitor price"), ev(c, "voc", "price score %", price_t["scorePct"], "%", None, "calculated", "average rating / top of scale")],
            act("Check whether the price premium is matched by value customers see before raising prices again.", "next30", "Price score (%)", "improve", "Competitor price is entered by you."))
    else:
        add("price_vs_voc", ["price position", "customer price feedback"], "Price position vs customer price feedback", "not_detected")
    # 4 target met but cash burn
    att = s[-1]["revenue"] / s[-1]["target"] * 100 if s and s[-1]["target"] else None
    burn = cv and cv["points"][-1]["net"] is not None and cv["points"][-1]["net"] < 0
    if att is None or not cv:
        add("target_vs_cash_burn", ["KPI target", "cash burn"], "KPI target met vs cash burn", "cannot_assess", need="KPI revenue target and Cash Flow data")
    elif att >= 100 and burn:
        add("target_vs_cash_burn", ["KPI target", "cash burn"], "KPI target met vs cash burn", "detected", "high", f"Revenue is {_r(att)}% of target, yet net cash change is negative in {cv['points'][-1]['period']}. Hitting the revenue target is not turning into cash.",
            [ev(c, "kpi", "target attainment %", _r(att, 2), "%", s[-1]["period"], "calculated", "revenue / revenue target"), ev(c, "cashflow", "net cash change", _r(cv["points"][-1]["net"], 2), "money", cv["points"][-1]["period"], "calculated", "cash inflows - cash outflows")],
            act("Add a cash target next to the revenue target and review collection and cost timing.", "immediate", "Net cash change", "improve", "Timing can explain one period."))
    else:
        add("target_vs_cash_burn", ["KPI target", "cash burn"], "KPI target met vs cash burn", "not_detected")
    # 5 profit vs cash
    if len(s) < 1 or s[-1]["costs"] is None or not cv:
        add("profit_vs_cash", ["profit", "cash"], "Profit vs cash", "cannot_assess", need="KPI revenue and costs and Cash Flow data")
    elif s[-1]["revenue"] - s[-1]["costs"] > 0 and burn:
        add("profit_vs_cash", ["profit", "cash"], "Profit vs cash", "detected", "medium", "Revenue minus entered costs is positive while cash fell. Profit and cash are different: look at receivables, stock, investment and financing flows.",
            [ev(c, "kpi", "revenue minus entered costs", _r(s[-1]["revenue"] - s[-1]["costs"], 2), "money", s[-1]["period"], "calculated", "revenue - entered costs"), ev(c, "cashflow", "net cash change", _r(cv["points"][-1]["net"], 2), "money", cv["points"][-1]["period"], "calculated", "cash inflows - cash outflows")],
            act("Bridge profit to cash for the period (receivables, stock, capex, loan payments).", "next30", "Net cash change", "improve", "Periods may not align exactly."))
    else:
        add("profit_vs_cash", ["profit", "cash"], "Profit vs cash", "not_detected")
    # 6 satisfaction vs retention
    if not voc or not (p1 or um.get("churn_rate") is not None):
        add("satisfaction_vs_retention", ["customer satisfaction", "retention"], "Customer satisfaction vs retention", "cannot_assess", need="Voice of Customer and Customer Behaviour or Unit economics churn")
    else:
        mean_voc = sum(t["scorePct"] for t in voc) / len(voc)
        un = sum(v for _, _, v in p1) / len(p1) if p1 else None
        weak = (un is not None and un < 60) or (um.get("churn_rate") is not None and um["churn_rate"] > 0.10)
        if mean_voc >= 80 and weak:
            e2 = ev(c, "behavior", "average period-one retention %", _r(un, 2), "%", None, "calculated", "mean of retention after one period") if un is not None else ev(c, "unit_economics", "churn rate", _r(um["churn_rate"], 4), "ratio", None, "calculated", "customers lost / customers at start")
            add("satisfaction_vs_retention", ["customer satisfaction", "retention"], "Customer satisfaction vs retention", "detected", "medium", f"Customers rate their experience high (mean {_r(mean_voc)}%) but retention is weak. Satisfaction scores may come from customers who stayed; reasons for leaving are not visible in the data.",
                [ev(c, "voc", "mean theme score %", _r(mean_voc, 2), "%", None, "calculated", "mean of theme scores"), e2], act("Survey customers who left, not only those who stayed.", "next90", "Retention (%)", "improve", "Aggregated ratings only."))
        else:
            add("satisfaction_vs_retention", ["customer satisfaction", "retention"], "Customer satisfaction vs retention", "not_detected")
    # 7 revenue vs customers
    if len(s) >= 2 and s[-1]["customers"] is not None and s[-2]["customers"]:
        gcu = _pct(s[-1]["customers"], s[-2]["customers"])
        if gr is not None and gr > 0 and gcu < 0:
            add("revenue_vs_customers", ["revenue", "customers"], "Revenue vs customer count", "detected", "low", f"Revenue rose {_r(gr)}% while customers fell {_r(abs(gcu))}%: growth leans on fewer customers (price or spend per customer).",
                [ev(c, "kpi", "revenue growth %", _r(gr, 2), "%", s[-1]["period"], "calculated", "(revenue - previous revenue) / previous revenue"), ev(c, "kpi", "customer change %", _r(gcu, 2), "%", s[-1]["period"], "calculated", "(customers - previous customers) / previous customers")],
                act("Check concentration and churn among the remaining customers.", "next90", "Customers", "improve", "Customer definition may change over time."))
        else:
            add("revenue_vs_customers", ["revenue", "customers"], "Revenue vs customer count", "not_detected")
    else:
        add("revenue_vs_customers", ["revenue", "customers"], "Revenue vs customer count", "cannot_assess", need="KPI revenue and customers for two periods")
    return out


def priorities(comps: list, confl: list) -> list:
    items = []
    for cp in comps:
        for f in cp["findings"]:
            if f["kind"] in ("risk", "conflict", "opportunity") and f["severity"] != "info":
                items.append((f["id"], f["title"], f["severity"], f["evidence"], cp["id"]))
    for x in confl:
        if x["status"] == "detected":
            items.append((f"conflict_{x['id']}", x["title"] + ": conflicting signals", x["severity"], x["evidence"], "coordination"))
    out = []
    for fid, title, sev, evid, comp in items:
        mods = {e["module"] for e in evid if e["module"] not in ("advisor", "public_market")}
        breadth = max(1, len(mods))
        q = sum(QUALITY.get(e["basis"], 0.5) for e in evid) / len(evid) if evid else 0.5
        score = SEV[sev] * breadth * q
        out.append({"id": fid, "title": title, "component": comp, "severity": sev, "breadth": breadth, "evidenceQuality": _r(q, 2), "score": _r(score, 2),
                    "why": f"severity {sev} ({SEV[sev]}) x breadth {breadth} module(s) x evidence quality {_r(q, 2)} = {_r(score, 2)}"})
    out.sort(key=lambda p: (-p["score"], -SEV[p["severity"]], p["id"]))
    for i, p in enumerate(out[:10], 1):
        p["rank"] = i
        p["why"] = f"Rank {i}: " + p["why"]
    return out[:10]


def actions(c: Ctx, comps: list, confl: list, prios: list) -> dict:
    rank = {p["id"]: p["rank"] for p in prios}
    pool = []
    for cp in comps:
        for f in cp["findings"]:
            a = f.get("action")
            if a:
                pool.append((f["id"], cp["id"], f["title"], f["detail"], a, f["evidence"]))
    for x in confl:
        if x["status"] == "detected" and x.get("action"):
            pool.append((f"conflict_{x['id']}", "coordination", x["title"], x["statement"], x["action"], x["evidence"]))
    for cp in comps:                                    # data gaps become specific collection actions, never zero-risk statements
        if cp["status"] == "cannot_assess" and cp["needs"] and not (c.ctype == "listed" and cp["id"] in ("marketing_performance", "customer_behaviour")):
            mod = (cp["needs"][0].split(":")[0] or "advisor").strip()
            mod = mod if mod in ("kpi", "risk", "pricing", "campaign", "cashflow", "behavior", "voc", "governance", "unit_economics", "journey") else "advisor"
            pool.append((f"gap_{cp['id']}", cp["id"], f"{cp['title']} cannot be assessed", cp["reason"],
                         act(f"Enter or import the data for {cp['title'].lower()}: {', '.join(cp['needs'][:2])}.", "next90" if cp["id"] != "cash_flow_liquidity" else "next30", "Modules with data", "improve", "Collecting data does not itself change the result.",
                             "Missing data is not low risk; it blocks this assessment."),
                         [ev(c, mod, "saved rows", len(c.rows.get(mod, [])), "count", None, "calculated", "count of saved confirmed rows", "internal")]))
    for cp in comps:                                    # sustain actions for strengths (long term, stabilise)
        for f in cp["findings"]:
            if f["id"] == "efficiency_improved":
                pool.append((f["id"], cp["id"], f["title"], f["detail"], act("Document what drove cost growth below revenue growth so the efficiency is kept as volume grows.", "longTerm", "Revenue minus entered costs / revenue (%)", "stabilise",
                                                                              "Costs entered may be incomplete."), f["evidence"]))
    acts = {h: [] for h, _ in HORIZONS}
    for fid, comp, title, detail, a, evid in pool:
        acts[a["horizon"]].append({"id": fid, "component": comp, "action": a["action"], "rationale": a.get("rationale") or f"{title}. {detail}", "kpi": a["kpi"], "limitations": a["limitations"],
                                   "expectedDirection": a["expectedDirection"], "evidence": evid, "priorityRank": rank.get(fid)})
    for h in acts:
        acts[h].sort(key=lambda x: (x["priorityRank"] is None, x["priorityRank"] or 0, x["id"]))
    return acts


def action_rows(acts: dict) -> list:
    rows = []
    for h, label in HORIZONS:
        for a in acts.get(h, []):
            rows.append({"horizon": label, "action": a["action"], "rationale": a["rationale"], "kpi": a["kpi"], "expectedDirection": a["expectedDirection"], "limitations": a["limitations"],
                         "evidence": "; ".join(f"{e['module']}: {e['metric']} = {e['value']} {e['unit']} ({e['basis']}, {e['origin']})".replace("  ", " ") for e in a["evidence"][:3])})
    return rows


def public_context(c: Ctx) -> Optional[dict]:
    """Listed companies: public signals are shown separately, labelled, never as a recommendation, never mixed with internal evidence."""
    if c.ctype != "listed":
        return None
    pub = c.public or {}
    sig = pub.get("signals") or {}
    clean = {}
    for k, v in (sig.items() if isinstance(sig, dict) else []):
        if isinstance(v, dict):
            clean[k] = {kk: scrub(vv) for kk, vv in v.items() if isinstance(vv, (str, int, float, bool)) or vv is None}
        else:
            clean[k] = scrub(v) if isinstance(v, (str, int, float, bool)) or v is None else None
    return {"label": "Public context. Not management advice and not an investment recommendation.", "available": bool(pub), "signals": clean,
            "unavailable": pub.get("unavailable") or ([] if pub else [{"item": "public data", "reason": "no public data stored; refresh the listed company data"}])}


def coordinate(datasets_used: dict, res: dict, profile: Optional[dict], public: Optional[dict]) -> dict:
    ctype = (profile or {}).get("companyType") or "smb"
    c = Ctx(datasets_used, res, profile, public, ctype)
    comps = build_components(c)
    confl = conflicts(c, comps)
    prios = priorities(comps, confl)
    acts = actions(c, comps, confl, prios)
    det = [x for x in confl if x["status"] == "detected"]
    return {"companyType": ctype, "mode": "management_analysis", "investmentAdvice": False, "components": comps,
            "coordination": {"conflicts": confl, "conflictsDetected": len(det), "priorities": prios, "rankFormula": RANK_FORMULA},
            "actions": acts, "actionPlanRows": action_rows(acts), "publicContext": public_context(c), "externalAi": dict(EXTERNAL_AI)}
