"""Cash Flow module (tenth SMB module, V2): cash balance and flows per month (``YYYY-MM``) or year (``YYYY``). Pure functions, no I/O.

Rules, all deterministic and stated in the output:

* Cash flow is only what was entered. It is never derived from accounting profit (revenue minus costs) and a missing value is never read as zero.
* A row is usable when it has a period and either ``closing_cash`` or (``opening_cash`` and net flows). Net flows = inflows and outflows, or operating,
  investing and financing flows together. Other rows are listed under ``invalidRows`` and left out of every figure.
* Net cash change of a row = closing - opening; if that is not possible inflows - outflows; else operating + investing + financing; else, for a
  consecutive row, closing - previous closing. The first possible rule wins and is named in ``netChangeBasis``.
* Reconciliation: when a row allows two or more of the three routes to net change they must agree within ``TOLERANCE`` (1 currency unit, i.e. rounding of whole
  amounts). A difference is REPORTED (``reconciliation.status = "mismatch"``), the entered figures are never changed.
* Chain: the opening cash of a period should equal the closing cash of the previous consecutive period (same tolerance); a break is a warning.
* Runway (months) = closing cash / average monthly net burn, ONLY when the average net cash change of the latest ``RUNWAY_MONTHS`` consecutive months is
  negative and closing cash is known. It is an ESTIMATE (it assumes the burn continues unchanged); a yearly row spreads its net change over 12 months.
* Liquidity warnings (rule shown on each): runway below 3 months (high) or below 6 months (medium); negative closing cash (high); operating cash flow
  negative in the latest period (medium) or in 3 consecutive months (high); closing cash below opening cash in the latest period (medium);
  reconciliation mismatch and chain break (medium).
* The monthly cash-flow forecast is not made here (forecast.py uses this module's monthly data).
"""
from __future__ import annotations

import re
from typing import Optional

TOLERANCE = 1.0
RUNWAY_MONTHS = 3
RUNWAY_HIGH_BELOW, RUNWAY_MEDIUM_BELOW = 3.0, 6.0
NEG_OP_CONSECUTIVE = 3
_MONTH = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
_YEAR = re.compile(r"^\d{4}$")

BASIS_LEGEND = {"calculated": "formula on the entered figures", "estimated": "rests on an assumption (the burn continues unchanged)",
                "entered": "taken as entered, not recalculated"}


def _num(x) -> Optional[float]:
    if x is None or isinstance(x, bool):
        return None
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _gran(period: str) -> Optional[str]:
    p = str(period)
    return "month" if _MONTH.match(p) else "year" if _YEAR.match(p) else None


def prev_period(period: str) -> Optional[str]:
    p = str(period)
    if _MONTH.match(p):
        y, m = int(p[:4]), int(p[5:])
        return f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"
    if _YEAR.match(p):
        return str(int(p) - 1)
    return None


def _r(x: Optional[float], n: int = 2) -> Optional[float]:
    return None if x is None else round(float(x), n)


def _m(mid: str, en: str, fa: str, value, unit: str, basis: str, formula: str, inputs: Optional[dict] = None, period: Optional[str] = None, reason: Optional[str] = None) -> dict:
    out = {"id": mid, "name": {"en": en, "fa": fa}, "value": _r(value, 4), "unit": unit, "available": value is not None, "basis": basis,
           "formula": formula, "inputs": inputs or {}, "period": period}
    if value is None and reason:
        out["reason"] = reason
    return out


def _row_check(r: dict) -> Optional[str]:
    """None when the row is usable, else the reason."""
    if _gran(r.get("period")) is None:
        return "period must be YYYY-MM or YYYY"
    op, cl = _num(r.get("opening_cash")), _num(r.get("closing_cash"))
    infl, outf = _num(r.get("cash_inflows")), _num(r.get("cash_outflows"))
    trio = [_num(r.get(k)) for k in ("operating_cf", "investing_cf", "financing_cf")]
    flows = (infl is not None and outf is not None) or all(v is not None for v in trio)
    if cl is None and not (op is not None and flows):
        return "needs closing_cash, or opening_cash together with net flows (inflows and outflows, or operating, investing and financing cash flow)"
    return None


def _analyse_row(r: dict) -> dict:
    op, cl = _num(r.get("opening_cash")), _num(r.get("closing_cash"))
    infl, outf = _num(r.get("cash_inflows")), _num(r.get("cash_outflows"))
    ocf, icf, fcf = (_num(r.get(k)) for k in ("operating_cf", "investing_cf", "financing_cf"))
    cands = {}
    if cl is not None and op is not None:
        cands["closing minus opening"] = cl - op
    if infl is not None and outf is not None:
        cands["inflows minus outflows"] = infl - outf
    if None not in (ocf, icf, fcf):
        cands["operating + investing + financing"] = ocf + icf + fcf
    net, basis = (None, None)
    for name in ("closing minus opening", "inflows minus outflows", "operating + investing + financing"):
        if name in cands:
            net, basis = cands[name], name
            break
    closing, closing_basis = cl, ("entered" if cl is not None else None)
    if cl is None and op is not None and net is not None:
        closing, closing_basis = op + net, "derived: opening + net flows"
    if len(cands) >= 2:
        vals = list(cands.values())
        diff = max(vals) - min(vals)
        rec = {"status": "ok" if diff <= TOLERANCE else "mismatch", "difference": _r(diff), "tolerance": TOLERANCE, "routes": {k: _r(v) for k, v in cands.items()},
               "rule": "opening + net flows must equal closing within %.0f currency unit(s); a difference is reported, never corrected" % TOLERANCE}
    else:
        rec = {"status": "not_checkable", "difference": None, "tolerance": TOLERANCE, "routes": {k: _r(v) for k, v in cands.items()},
               "rule": "needs two independent routes to net cash change (closing/opening, inflows/outflows, or operating+investing+financing)"}
    return {"period": str(r["period"]), "granularity": _gran(r["period"]), "currency": r.get("currency"), "opening_cash": op, "closing_cash": closing,
            "closingCashBasis": closing_basis, "cash_inflows": infl, "cash_outflows": outf, "operating_cf": ocf, "investing_cf": icf, "financing_cf": fcf,
            "netChange": net, "netChangeBasis": basis, "reconciliation": rec, "chain": None}


def _consecutive_tail(rows: list[dict]) -> list[dict]:
    """The longest run of consecutive same-granularity periods ending at the last row."""
    run = rows[-1:]
    for r in reversed(rows[:-1]):
        if r["granularity"] == run[0]["granularity"] and prev_period(run[0]["period"]) == r["period"]:
            run.insert(0, r)
        else:
            break
    return run


def compute(rows: list[dict]) -> dict:
    invalid, good = [], []
    for i, raw in enumerate(rows, start=1):
        why = _row_check(raw)
        (invalid.append({"row": i, "period": raw.get("period"), "reason": why}) if why else good.append(raw))
    if not good:
        return {"module": "cashflow", "available": False, "reason": "no_usable_rows", "invalidRows": invalid, "need": 1, "have": 0}
    ordered = sorted((_analyse_row(r) for r in good), key=lambda x: (x["period"]))
    # chain: net change from consecutive closing balances when the row itself gives no route; opening vs previous closing
    notes, warnings = [], []
    by_period = {p["period"]: p for p in ordered}
    for p in ordered:
        prev = by_period.get(prev_period(p["period"]))
        if prev is not None and prev["granularity"] == p["granularity"]:
            if p["netChange"] is None and p["closing_cash"] is not None and prev["closing_cash"] is not None:
                p["netChange"], p["netChangeBasis"] = p["closing_cash"] - prev["closing_cash"], "closing minus previous period closing"
            if p["opening_cash"] is not None and prev["closing_cash"] is not None:
                d = p["opening_cash"] - prev["closing_cash"]
                p["chain"] = {"status": "ok" if abs(d) <= TOLERANCE else "break", "previousPeriod": prev["period"], "previousClosing": _r(prev["closing_cash"]), "difference": _r(d)}
    last = ordered[-1]
    cur = next((p["currency"] for p in reversed(ordered) if p.get("currency")), None)
    # ---- summary
    withnet = [p for p in ordered if p["netChange"] is not None]
    total_net = sum(p["netChange"] for p in withnet) if withnet else None
    first_open = next((p for p in ordered if p["opening_cash"] is not None), None)
    span = None
    if first_open is not None and last["closing_cash"] is not None:
        span = last["closing_cash"] - first_open["opening_cash"]

    def total(key: str):
        have = [p[key] for p in ordered if p[key] is not None]
        return (sum(have), len(have)) if have else (None, 0)
    ocf_t, ocf_n = total("operating_cf")
    icf_t, icf_n = total("investing_cf")
    fcf_t, fcf_n = total("financing_cf")
    both = [p for p in ordered if p["operating_cf"] is not None and p["investing_cf"] is not None]
    free_cf = sum(p["operating_cf"] + p["investing_cf"] for p in both) if both else None
    # ---- runway
    window = [p for p in _consecutive_tail(ordered) if p["netChange"] is not None][-RUNWAY_MONTHS:]
    run = {"value": None, "unit": "months", "basis": "estimated", "rule": f"closing cash / average monthly net cash burn of the last {RUNWAY_MONTHS} consecutive months; only when that average is negative and closing cash is known",
           "reason": None, "averageMonthlyNet": None, "windowPeriods": [p["period"] for p in window]}
    if last["closing_cash"] is None:
        run["reason"] = "closing cash is not known for the latest period"
    elif last["granularity"] == "year":
        net = last["netChange"]
        if net is None:
            run["reason"] = "the latest yearly row has no net cash change"
        else:
            run["averageMonthlyNet"] = _r(net / 12)
            window = [last]
            run["windowPeriods"] = [last["period"]]
            run["note"] = "yearly row: the net change is spread evenly over 12 months"
    elif len(window) < RUNWAY_MONTHS or window[-1] is not last:
        run["reason"] = f"needs {RUNWAY_MONTHS} consecutive months ending with the latest period that each have a net cash change"
    else:
        run["averageMonthlyNet"] = _r(sum(p["netChange"] for p in window) / len(window), 4)
    avg = run["averageMonthlyNet"]
    if run["reason"] is None and avg is not None:
        if avg >= 0:
            run["reason"] = "average net cash change is not negative, so no runway applies"
        elif last["closing_cash"] <= 0:
            run["value"], run["note"] = 0.0, "cash is already at or below zero"
        else:
            run["value"] = _r(last["closing_cash"] / -avg, 2)
    # ---- warnings
    def warn(wid, sev, rule, text, period=None, **vals):
        warnings.append({"id": wid, "severity": sev, "rule": rule, "text": text, "period": period, "values": vals})
    if run["value"] is not None:
        if run["value"] < RUNWAY_HIGH_BELOW:
            warn("low_runway", "high", f"runway below {RUNWAY_HIGH_BELOW:g} months", f"At the current burn the cash lasts about {run['value']:.1f} months (estimate).", last["period"], runwayMonths=run["value"])
        elif run["value"] < RUNWAY_MEDIUM_BELOW:
            warn("low_runway", "medium", f"runway below {RUNWAY_MEDIUM_BELOW:g} months", f"At the current burn the cash lasts about {run['value']:.1f} months (estimate).", last["period"], runwayMonths=run["value"])
    if last["closing_cash"] is not None and last["closing_cash"] < 0:
        warn("negative_closing_cash", "high", "closing cash below zero", "Closing cash is negative (overdraft).", last["period"], closingCash=_r(last["closing_cash"]))
    if last["operating_cf"] is not None and last["operating_cf"] < 0:
        tail = [p for p in _consecutive_tail(ordered) if p["operating_cf"] is not None]
        n = 0
        for p in reversed(tail):
            if p["operating_cf"] < 0:
                n += 1
            else:
                break
        if n >= NEG_OP_CONSECUTIVE:
            warn("negative_operating_cf", "high", f"operating cash flow negative in {NEG_OP_CONSECUTIVE} consecutive periods", f"Operating cash flow has been negative for {n} consecutive periods.", last["period"], consecutive=n, operatingCf=_r(last["operating_cf"]))
        else:
            warn("negative_operating_cf", "medium", "operating cash flow negative in the latest period", "Operating cash flow is negative in the latest period.", last["period"], operatingCf=_r(last["operating_cf"]))
    if last["opening_cash"] is not None and last["closing_cash"] is not None and last["closing_cash"] < last["opening_cash"]:
        warn("closing_below_opening", "medium", "closing cash below opening cash in the latest period", "Cash decreased during the latest period.", last["period"],
             opening=_r(last["opening_cash"]), closing=_r(last["closing_cash"]))
    for p in ordered:
        if p["reconciliation"]["status"] == "mismatch":
            warn("reconciliation_mismatch", "medium", f"entered routes to net cash change differ by more than {TOLERANCE:g}", f"{p['period']}: opening, flows and closing do not reconcile (difference {p['reconciliation']['difference']}). Nothing was corrected.", p["period"], difference=p["reconciliation"]["difference"])
        if p["chain"] and p["chain"]["status"] == "break":
            warn("chain_break", "medium", "opening cash differs from previous period closing cash", f"{p['period']}: opening cash differs from the closing cash of {p['chain']['previousPeriod']} by {p['chain']['difference']}.", p["period"], difference=p["chain"]["difference"])
    warnings.sort(key=lambda w: {"high": 0, "medium": 1, "low": 2}[w["severity"]])
    if len(ordered) != len({p["period"] for p in ordered}):
        notes.append("Duplicate periods are present; the later row is not merged into the earlier one.")
    gaps = [p["period"] for p in ordered if prev_period(p["period"]) not in by_period and p is not ordered[0] and p["granularity"] == ordered[0]["granularity"]]
    if gaps:
        notes.append("Periods are not consecutive before: " + ", ".join(gaps) + ". Totals only cover the rows entered.")
    # ---- metrics (each with formula, inputs, basis)
    per = last["period"]
    metrics = [
        _m("closing_cash", "Closing cash (latest period)", "موجودی پایان دوره", last["closing_cash"], "currency", "entered" if last["closingCashBasis"] == "entered" else "calculated",
           "closing_cash as entered, or opening_cash + net flows when closing is absent", {"closing_cash": _r(last["closing_cash"]), "basis": last["closingCashBasis"]}, per, "no closing cash"),
        _m("net_cash_change_latest", "Net cash change (latest period)", "تغییر خالص نقد دوره", last["netChange"], "currency", "calculated", last["netChangeBasis"] or "net change", {"route": last["netChangeBasis"]}, per,
           "needs closing/opening, inflows/outflows or the three cash flow lines"),
        _m("net_cash_change_total", "Net cash change (sum of periods with a net change)", "مجموع تغییر خالص نقد", total_net, "currency", "calculated", "sum of net cash change over the rows that have one",
           {"periodsWithNet": len(withnet), "periodsTotal": len(ordered)}, f"{ordered[0]['period']}..{per}", "no period has a net cash change"),
        _m("cash_change_over_span", "Cash change first opening to last closing", "تغییر نقد از ابتدا تا انتها", span, "currency", "calculated", "last closing_cash - first opening_cash",
           {"firstOpening": _r(first_open["opening_cash"]) if first_open else None, "lastClosing": _r(last["closing_cash"])}, f"{ordered[0]['period']}..{per}", "needs an opening balance in the first period"),
        _m("operating_cf_total", "Operating cash flow (sum)", "جریان نقد عملیاتی", ocf_t, "currency", "calculated", "sum of operating_cf", {"periods": ocf_n}, f"{ordered[0]['period']}..{per}", "operating_cf not entered"),
        _m("investing_cf_total", "Investing cash flow (sum)", "جریان نقد سرمایه‌گذاری", icf_t, "currency", "calculated", "sum of investing_cf", {"periods": icf_n}, f"{ordered[0]['period']}..{per}", "investing_cf not entered"),
        _m("financing_cf_total", "Financing cash flow (sum)", "جریان نقد تأمین مالی", fcf_t, "currency", "calculated", "sum of financing_cf", {"periods": fcf_n}, f"{ordered[0]['period']}..{per}", "financing_cf not entered"),
        _m("free_cash_flow", "Free cash flow (operating + investing)", "جریان نقد آزاد", free_cf, "currency", "calculated", "sum over rows with both lines of operating_cf + investing_cf", {"periods": len(both)},
           f"{ordered[0]['period']}..{per}", "needs operating_cf and investing_cf in the same rows"),
        _m("avg_monthly_net_cash", f"Average monthly net cash change (last {RUNWAY_MONTHS} months)", "میانگین تغییر خالص ماهانه", avg, "currency", "calculated",
           f"mean of net cash change over the last {RUNWAY_MONTHS} consecutive months (a yearly row: net / 12)", {"periods": run["windowPeriods"]}, per, run["reason"]),
        _m("runway_months", "Cash runway", "دورهٔ بقای نقدی", run["value"], "months", "estimated", run["rule"], {"closingCash": _r(last["closing_cash"]), "averageMonthlyNet": avg}, per, run["reason"]),
    ]
    return {"module": "cashflow", "available": True, "currency": cur, "periods": [{**p, **{k: _r(p[k]) for k in ("opening_cash", "closing_cash", "cash_inflows", "cash_outflows", "operating_cf", "investing_cf", "financing_cf", "netChange")}} for p in ordered],
            "summary": {"periods": len(ordered), "first": ordered[0]["period"], "last": per, "latestGranularity": last["granularity"], "closingCash": _r(last["closing_cash"]),
                        "netChangeTotal": _r(total_net), "cashChangeOverSpan": _r(span), "operatingCfTotal": _r(ocf_t), "investingCfTotal": _r(icf_t), "financingCfTotal": _r(fcf_t),
                        "freeCashFlow": _r(free_cf)},
            "runway": run, "warnings": warnings, "metrics": metrics, "invalidRows": invalid, "notes": notes, "basisLegend": BASIS_LEGEND,
            "notice": "Cash flow is the figures you entered; it is never derived from profit. Runway is an estimate that assumes the recent burn continues unchanged."}


def headline(result: dict) -> Optional[str]:
    """One neutral sentence for the dashboard module card."""
    if not result.get("available"):
        return None
    s, rw = result["summary"], result["runway"]
    base = f"Closing cash {s['closingCash']:,.0f} in {s['last']}" if s.get("closingCash") is not None else f"Cash flow entered for {s['periods']} period(s)"
    if rw["value"] is not None:
        base += f"; estimated runway {rw['value']:.1f} months"
    return base
