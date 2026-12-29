"""Forecast V2 for My Company: deterministic, rule-based projections of monthly revenue, entered costs, profit, cash flow and customers.

Nothing here is saved or sent anywhere; every function reads the datasets it is given and works on copies of the numbers.

Methods (all on the company's OWN monthly history, no outside data, no AI):
  naive    last observed value carried forward (the benchmark every other method has to beat)
  linear   ordinary least-squares straight line through all months
  damped   Holt damped trend (alpha 0.5, beta 0.3, phi 0.9): the trend fades out instead of continuing for ever
  seasonal straight line plus an additive month-of-year index (only with at least 24 months of history)

Choice of method: rolling-origin backtest. The history is cut at every origin t (t from half the history, at least 4 points, to n-1); each method forecasts
the following months from the first t months only, and its errors against what really happened are collected. A method is used only if its weighted
absolute percentage error (WAPE = sum|error| / sum|actual|) is strictly lower than the naive benchmark's. If none beats naive the forecast falls back to
naive with a wide interval and is labelled indicative.

Prediction interval: for the chosen method the 80th percentile (nearest rank) of |error| / sqrt(h) over all backtest errors, times sqrt(h) for horizon h.
It is what past forecasts of this company missed by, NOT a statistical confidence level.

Reliability (the weaker of the history-length rule and the backtest-error rule):
  length  < 12 months: indicative, 3-month horizon at most;  12-23 months: moderate, up to 6 months;  >= 24 months: good, up to 12 months
  error   WAPE <= 15 %: good;  <= 30 %: moderate;  <= 50 %: indicative;  > 50 %: the forecast is withheld
  "good" also needs at least 6 backtest origins; a naive fallback is never better than indicative.
A forecast is withheld when there are fewer than 6 months, periods are not consecutive YYYY-MM months, a month has no value, or the backtest error is above 50 %.
"""
from __future__ import annotations

import math
import re
from typing import Optional

LABEL = "Forecast: estimated from your past figures, not actual data"
INTERVAL_NOTE = "The range is what past forecasts of this series missed by (80 % of backtest errors); it is not a confidence level."
THRESHOLDS = {"minMonths": 6, "indicativeBelowMonths": 12, "goodFromMonths": 24, "horizonIndicative": 3, "horizonModerate": 6, "horizonGood": 12,
              "wapeGood": 0.15, "wapeModerate": 0.30, "wapeWithhold": 0.50, "goodMinOrigins": 6, "seasonalMinMonths": 24, "intervalQuantile": 0.8}
ALPHA, BETA, PHI = 0.5, 0.3, 0.9
_MONTH = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
RANK = {"indicative": 0, "moderate": 1, "good": 2}
SERIES = {"revenue": ("Revenue", +1), "costs": ("Entered costs", -1), "profit": ("Revenue minus entered costs", +1), "cashflow": ("Net cash flow", +1), "customers": ("Customers (KPI)", +1)}
NON_NEGATIVE = ("revenue", "costs", "customers")


# ------------------------------------------------------------------ data access
def _num(v) -> Optional[float]:
    if v is None or isinstance(v, bool) or v == "":
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _month_index(p) -> Optional[int]:
    m = _MONTH.match(str(p or "").strip())
    return int(m.group(1)) * 12 + int(m.group(2)) - 1 if m else None


def _label(i: int) -> str:
    return f"{i // 12}-{i % 12 + 1:02d}"


def _usable(datasets: dict) -> tuple:
    """(datasets used, sample flag): confirmed datasets with rows; real data wins, sample (demo) data only when nothing real exists. Same rule as the other modules."""
    from .fields import MODULES
    u = {m: d for m, d in (datasets or {}).items() if m in MODULES and isinstance(d, dict) and d.get("confirmed") and d.get("rows")}
    real = {m: d for m, d in u.items() if d.get("source") != "demo"}
    return (real, False) if real else (u, bool(u))


def _monthly(rows: list, value_of, what: str) -> dict:
    """{'periods':[idx...], 'values':[...]} or {'why': reason}. ``value_of(row)`` gives the number or None. Every month must be present, unique and consecutive."""
    pts = {}
    for r in rows:
        p = r.get("period")
        if p in (None, ""):
            return {"why": f"{what}: rows without a period (YYYY-MM) cannot be placed in time."}
        i = _month_index(p)
        if i is None:
            return {"why": f"{what}: period '{p}' is not a month (YYYY-MM); a monthly forecast needs monthly figures."}
        if i in pts:
            return {"why": f"{what}: the month {_label(i)} appears more than once."}
        pts[i] = value_of(r)
    if not pts:
        return {"why": f"{what}: no monthly rows."}
    idx = sorted(pts)
    missing = [_label(i) for i in range(idx[0], idx[-1] + 1) if i not in pts]
    if missing:
        return {"why": f"{what}: months are not consecutive (missing {', '.join(missing[:4])}{' ...' if len(missing) > 4 else ''}); a forecast needs a gap-free monthly history."}
    empty = [_label(i) for i in idx if pts[i] is None]
    if empty:
        return {"why": f"{what}: no value in {', '.join(empty[:4])}{' ...' if len(empty) > 4 else ''}; a missing month is never treated as zero."}
    return {"start": idx[0], "values": [float(pts[i]) for i in idx]}


def _cash_net(rows: list) -> dict:
    """Monthly net cash change from the cash-flow module: closing - opening; else operating + investing + financing; else inflows - |outflows|; else the
    difference of two consecutive closing balances. Profit is never substituted for cash flow."""
    by = {}
    for r in rows:
        i = _month_index(r.get("period"))
        if i is None:
            return {"why": "Cash flow: the forecast needs monthly rows (YYYY-MM); annual or undated rows are not used."}
        if i in by:
            return {"why": f"Cash flow: the month {_label(i)} appears more than once."}
        by[i] = r
    if not by:
        return {"why": "Cash flow: no monthly rows."}
    net, how = {}, set()
    for i in sorted(by):
        r = by[i]
        o, c = _num(r.get("opening_cash")), _num(r.get("closing_cash"))
        op, iv, fi = _num(r.get("operating_cf")), _num(r.get("investing_cf")), _num(r.get("financing_cf"))
        ci, co = _num(r.get("cash_inflows")), _num(r.get("cash_outflows"))
        if o is not None and c is not None:
            net[i] = c - o
            how.add("closing - opening")
        elif None not in (op, iv, fi):
            net[i] = op + iv + fi
            how.add("operating + investing + financing")
        elif ci is not None and co is not None:
            net[i] = ci - abs(co)
            how.add("inflows - outflows")
        elif c is not None and i - 1 in by and _num(by[i - 1].get("closing_cash")) is not None:
            net[i] = c - _num(by[i - 1].get("closing_cash"))
            how.add("change in closing balance")
    if not net:
        return {"why": "Cash flow: no month has enough cash figures (needs closing and opening cash, the three cash-flow parts, or inflows and outflows)."}
    out = _monthly([{"period": _label(i), "v": v} for i, v in net.items()], lambda r: r["v"], "Cash flow")
    if "why" in out:
        return out
    last = by[max(by)]
    out["how"] = sorted(how)
    out["lastClosing"] = _num(last.get("closing_cash"))
    out["lastPeriod"] = max(by)
    return out


def extract(datasets: dict) -> tuple:
    """({series id: {'start','values'} or {'why'}}, used modules, sample)."""
    used, sample = _usable(datasets)
    out = {}
    kpi = (used.get("kpi") or {}).get("rows")
    if kpi:
        out["revenue"] = _monthly(kpi, lambda r: _num(r.get("revenue")), "KPI revenue")
        out["costs"] = _monthly(kpi, lambda r: _num(r.get("costs")), "KPI costs")
        out["profit"] = _monthly(kpi, lambda r: None if _num(r.get("revenue")) is None or _num(r.get("costs")) is None else _num(r["revenue"]) - _num(r["costs"]), "KPI revenue and costs")
        out["customers"] = _monthly(kpi, lambda r: _num(r.get("customers")), "KPI customers")
    else:
        why = "Needs KPI data (monthly revenue, costs and customers)."
        out.update({k: {"why": why} for k in ("revenue", "costs", "profit", "customers")})
    cf = (used.get("cashflow") or {}).get("rows")
    out["cashflow"] = _cash_net(cf) if cf else {"why": "withheld: no monthly cash data (the Cash flow module has no saved monthly rows)."}
    return out, used, sample


# ------------------------------------------------------------------ methods
def _ols(ys: list) -> tuple:
    n = len(ys)
    xs = range(n)
    mx, my = (n - 1) / 2, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    b = 0.0 if sxx == 0 else sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    return my - b * mx, b


def _seasonal_index(ys: list, a: float, b: float, m0: int) -> list:
    """Additive month-of-year index from the residuals around the straight line, centred on zero over the months that were observed."""
    sums, cnt = [0.0] * 12, [0] * 12
    for i, y in enumerate(ys):
        k = (m0 + i) % 12
        sums[k] += y - (a + b * i)
        cnt[k] += 1
    raw = [sums[k] / cnt[k] if cnt[k] else None for k in range(12)]
    seen = [v for v in raw if v is not None]
    mean = sum(seen) / len(seen) if seen else 0.0
    return [0.0 if v is None else v - mean for v in raw]


def predict(method: str, ys: list, h: int, m0: int = 0) -> list:
    """Forecast of the next ``h`` months after ``ys`` (``m0``: month of the year, 0-11, of ys[0]; only used by the seasonal method)."""
    n = len(ys)
    if method == "naive":
        return [ys[-1]] * h
    if method == "linear":
        a, b = _ols(ys)
        return [a + b * (n - 1 + k) for k in range(1, h + 1)]
    if method == "damped":
        lvl, trend = ys[0], (ys[1] - ys[0] if n > 1 else 0.0)
        for y in ys[1:]:
            prev = lvl
            lvl = ALPHA * y + (1 - ALPHA) * (prev + PHI * trend)
            trend = BETA * (lvl - prev) + (1 - BETA) * PHI * trend
        out, acc = [], 0.0
        for k in range(1, h + 1):
            acc += PHI ** k
            out.append(lvl + acc * trend)
        return out
    if method == "seasonal":
        a, b = _ols(ys)
        idx = _seasonal_index(ys, a, b, m0)
        return [a + b * (n - 1 + k) + idx[(m0 + n - 1 + k) % 12] for k in range(1, h + 1)]
    raise ValueError(method)


def _methods(n: int) -> list:
    return ["naive", "linear", "damped"] + (["seasonal"] if n >= THRESHOLDS["seasonalMinMonths"] else [])


def _origins(n: int, seasonal: bool) -> range:
    first = max(4, n // 2)
    if seasonal:
        first = max(first, 13)
    return range(first, n)


def _backtest(method: str, ys: list, m0: int, hmax: int, origins: range) -> list:
    errs = []                                                    # (h, error = actual - forecast, actual)
    for t in origins:
        hm = min(hmax, len(ys) - t)
        f = predict(method, ys[:t], hm, m0)
        errs += [(h, ys[t + h - 1] - f[h - 1], ys[t + h - 1]) for h in range(1, hm + 1)]
    return errs


def _wape(errs: list) -> float:
    den = sum(abs(a) for _, _, a in errs)
    num = sum(abs(e) for _, e, _ in errs)
    return 0.0 if num < 1e-9 else (math.inf if den == 0 else num / den)


def _quantile(vals: list, q: float) -> float:
    s = sorted(vals)
    return s[max(0, math.ceil(q * len(s)) - 1)]


def _scale(errs: list) -> float:
    return _quantile([abs(e) / math.sqrt(h) for h, e, _ in errs], THRESHOLDS["intervalQuantile"]) if errs else 0.0


def _round(x: float, sid: str) -> float:
    return round(x, 1 if sid == "customers" else 2)


# ------------------------------------------------------------------ one series
def _withheld(sid: str, reason: str, n: int = 0) -> dict:
    return {"id": sid, "label": SERIES[sid][0], "status": "withheld", "reason": reason, "months": n, "method": None, "points": [], "scenarios": {"best": [], "base": [], "worst": []},
            "backtest": None, "reliability": None, "assumptions": [], "limitations": [reason]}


def forecast_series(sid: str, series: dict, horizon: int, extra: Optional[dict] = None) -> dict:
    if "why" in series:
        return _withheld(sid, series["why"])
    ys, start = series["values"], series["start"]
    n = len(ys)
    T = THRESHOLDS
    if n < T["minMonths"]:
        return _withheld(sid, f"A forecast needs at least {T['minMonths']} consecutive months; there are {n}.", n)
    len_rel = "indicative" if n < T["indicativeBelowMonths"] else "moderate" if n < T["goodFromMonths"] else "good"
    len_cap = {"indicative": T["horizonIndicative"], "moderate": T["horizonModerate"], "good": T["horizonGood"]}[len_rel]
    methods = _methods(n)
    m0 = start % 12
    h_eval = min(horizon, len_cap)
    origins = _origins(n, "seasonal" in methods)
    cands = {}
    for m in methods:
        e = _backtest(m, ys, m0, h_eval, origins)
        cands[m] = {"errs": e, "wape": _wape(e)}
    if len(cands["naive"]["errs"]) < 3:
        return _withheld(sid, "The history is too short to test a forecast against what really happened (fewer than 3 backtest errors).", n)
    best = "naive"
    for m in methods[1:]:
        if cands[m]["wape"] < cands["naive"]["wape"] - 1e-12 and cands[m]["wape"] < cands[best]["wape"] - 1e-12:
            best = m
    errs, wape = cands[best]["errs"], cands[best]["wape"]
    if wape > T["wapeWithhold"]:
        return _withheld(sid, f"Withheld: the best method's backtest error is {wape * 100:.0f} % (WAPE), above the {T['wapeWithhold'] * 100:.0f} % limit. The series is too irregular to project.", n)
    err_rel = "good" if wape <= T["wapeGood"] else "moderate" if wape <= T["wapeModerate"] else "indicative"
    rel = min(len_rel, err_rel, key=RANK.get)
    if rel == "good" and len(origins) < T["goodMinOrigins"]:
        rel = "moderate"
    if best == "naive":
        rel = "indicative"
    cap = {"indicative": T["horizonIndicative"], "moderate": T["horizonModerate"], "good": T["horizonGood"]}[rel]
    h = min(horizon, cap)
    s = _scale(errs)
    f = predict(best, ys, h, m0)
    sign = SERIES[sid][1]
    pts, base, best_l, worst_l = [], [], [], []
    for k in range(1, h + 1):
        w = s * math.sqrt(k)
        b, lo, hi = f[k - 1], f[k - 1] - w, f[k - 1] + w
        if sid in NON_NEGATIVE:
            b, lo, hi = max(b, 0.0), max(lo, 0.0), max(hi, 0.0)
        per = _label(start + n - 1 + k)
        pts.append({"period": per, "base": _round(b, sid), "low": _round(lo, sid), "high": _round(hi, sid)})
        base.append({"period": per, "value": _round(b, sid)})
        best_l.append({"period": per, "value": _round(hi if sign > 0 else lo, sid)})
        worst_l.append({"period": per, "value": _round(lo if sign > 0 else hi, sid)})
    inside = sum(1 for hh, e, _ in errs if abs(e) <= s * math.sqrt(hh) + 1e-9)
    nz = [(e, a) for _, e, a in errs if a != 0]
    mape = round(sum(abs(e / a) for e, a in nz) / len(nz) * 100, 2) if nz else None
    naive_w = cands["naive"]["wape"]
    names = {"naive": "last value carried forward (naive)", "linear": "linear trend", "damped": "damped trend", "seasonal": "linear trend with month-of-year seasonal index"}
    ass = [f"Method: {names[best]}, chosen by rolling-origin backtest on your own {n} months ({', '.join(m for m in methods)} compared; naive WAPE {naive_w * 100:.1f} %, chosen WAPE {wape * 100:.1f} %).",
           "Best / worst scenario bands are the upper and lower ends of the interval (for costs the lower end is 'best'); base is the method's forecast. No driver is invented.",
           INTERVAL_NOTE, "Forecast figures are estimates (basis: estimated), not actual data."]
    if sid in NON_NEGATIVE:
        ass.append("Values are not allowed below zero.")
    if sid == "profit":
        ass.append("Profit here means revenue minus ENTERED costs; costs that were not entered are not in it.")
    lim = ["Assumes the pattern of your past months continues; prices, campaigns, one-off events and market changes are not modelled."]
    if best == "naive":
        lim.append("No trend or seasonal method beat the naive benchmark on the backtest, so the last value is shown with a wide interval (indicative only).")
    if n < T["indicativeBelowMonths"]:
        lim.append(f"Only {n} months of history: indicative only, shown for at most {T['horizonIndicative']} months ahead. 12 or more months are needed for a moderate rating.")
    elif n < T["goodFromMonths"]:
        lim.append(f"{n} months of history: moderate at best and at most {T['horizonModerate']} months ahead; 24 months are needed for a good rating and a 12-month horizon.")
    if h < horizon:
        lim.append(f"Requested {horizon} months, shown {h}: the reliability rating '{rel}' allows at most {cap} months ahead.")
    if rel != len_rel and rel != "good":
        lim.append(f"Rating reduced to '{rel}' because the backtest error ({wape * 100:.1f} %) is higher than the limit for '{len_rel}'.")
    if "seasonal" not in methods:
        lim.append("A seasonal pattern needs at least 24 months of history; seasonality is not modelled.")
    out = {"id": sid, "label": SERIES[sid][0], "status": "available", "method": best, "methodLabel": names[best], "basis": "estimated", "months": n, "history": [{"period": _label(start + i), "value": _round(v, sid)} for i, v in enumerate(ys)],
           "points": pts, "scenarios": {"best": best_l, "base": base, "worst": worst_l},
           "backtest": {"origins": len(origins), "n": len(errs), "mape": mape, "wape": round(wape * 100, 2), "naiveWape": None if math.isinf(naive_w) else round(naive_w * 100, 2),
                        "intervalCoverage": round(inside / len(errs), 3), "horizonsEvaluated": h_eval, "candidates": [{"method": m, "wape": None if math.isinf(c["wape"]) else round(c["wape"] * 100, 2)} for m, c in cands.items()],
                        "intervalHalfWidthPerRootMonth": round(s, 4)},
           "reliability": rel, "intervalNote": INTERVAL_NOTE, "assumptions": ass, "limitations": lim}
    if extra:
        out.update(extra)
    return out


# ------------------------------------------------------------------ break-even and sensitivity
def _pricing_inputs(rows: list) -> Optional[dict]:
    costed = [r for r in rows if _num(r.get("price")) is not None and _num(r.get("quantity")) and _num(r.get("unit_cost")) is not None]
    q = sum(_num(r["quantity"]) for r in costed)
    if not costed or q <= 0:
        return None
    return {"price": sum(_num(r["price"]) * _num(r["quantity"]) for r in costed) / q, "unitCost": sum(_num(r["unit_cost"]) * _num(r["quantity"]) for r in costed) / q, "units": q,
            "rowsUsed": len(costed), "rowsTotal": len(rows)}


def _recent(series: dict, k: int = 3) -> Optional[float]:
    if "values" not in series:
        return None
    v = series["values"][-k:]
    return sum(v) / len(v)


def break_even(used: dict, ser: dict, fixed_costs: Optional[float] = None, currency: Optional[str] = None) -> dict:
    """Break-even per month: units = fixed costs / (price - unit cost); revenue = units x price. Needs price and unit cost (Pricing, quantity-weighted over the
    products that have a unit cost) and monthly fixed costs (given by the caller as an assumption, or estimated as entered KPI costs minus entered variable
    costs of Unit economics over the months both exist)."""
    missing = []
    pr = _pricing_inputs((used.get("pricing") or {}).get("rows") or [])
    if pr is None:
        missing.append("price and unit cost per unit (Pricing data with a unit cost)")
    fixed, fbasis, fsrc = None, None, None
    if fixed_costs is not None:
        if fixed_costs > 0:
            fixed, fbasis, fsrc = float(fixed_costs), "assumption", "entered by you as monthly fixed costs for this calculation"
    else:
        kpi = {_month_index(r.get("period")): _num(r.get("costs")) for r in (used.get("kpi") or {}).get("rows") or []}
        ue = {_month_index(r.get("period")): _num(r.get("variable_cost")) for r in (used.get("unit_economics") or {}).get("rows") or []}
        both = sorted(i for i in kpi if i is not None and kpi[i] is not None and ue.get(i) is not None)
        if len(both) >= 3:
            fixed = sum(kpi[i] - ue[i] for i in both) / len(both)
            fbasis, fsrc = "estimated", f"entered KPI costs minus entered variable costs (Unit economics), average of {len(both)} months; includes marketing and every cost that is not variable"
            if fixed <= 0:
                fixed, missing_note = None, "entered KPI costs are not above the variable costs, so no fixed-cost level can be derived"
                missing.append("monthly fixed costs (" + missing_note + ")")
        else:
            missing.append("monthly fixed costs (not stored in any module; give them as the assumption fixedCosts, or enter KPI costs and Unit economics variable costs for at least 3 shared months)")
    if fixed_costs is not None and fixed is None:
        missing.append("monthly fixed costs (the value given must be above zero)")
    if missing:
        return {"unavailable": True, "reason": "Break-even needs " + "; ".join(missing) + ".", "missing": missing}
    margin = pr["price"] - pr["unitCost"]
    if margin <= 0:
        return {"unavailable": True, "reason": f"Unit cost ({pr['unitCost']:.2f}) is not below the price ({pr['price']:.2f}), so each unit sold adds no contribution and there is no break-even volume.", "missing": []}
    units = fixed / margin
    cur_rev = _recent(ser.get("revenue", {}))
    out = {"unavailable": False, "currency": currency, "period": "per month", "price": round(pr["price"], 2), "unitCost": round(pr["unitCost"], 2), "contributionPerUnit": round(margin, 2),
           "fixedCosts": round(fixed, 2), "fixedCostsBasis": fbasis, "fixedCostsSource": fsrc, "breakEvenUnits": round(units, 1), "breakEvenRevenue": round(units * pr["price"], 2),
           "formula": "units = fixed costs / (price - unit cost); revenue = units x price", "basis": "calculated",
           "inputs": {"price": "quantity-weighted average price of the products that have a unit cost (Pricing)", "unitCost": "quantity-weighted average unit cost (Pricing)",
                      "productsUsed": f"{pr['rowsUsed']} of {pr['rowsTotal']} pricing rows"},
           "limitations": ["Assumes one average product mix, constant price and unit cost, and fixed costs that do not change with volume."]}
    if cur_rev is not None:
        out["currentMonthlyRevenue"] = round(cur_rev, 2)
        out["currentRevenueNote"] = "average of the last 3 KPI months"
        out["marginOfSafetyPct"] = None if cur_rev == 0 else round((cur_rev - out["breakEvenRevenue"]) / cur_rev * 100, 1)
    return out


def sensitivity(used: dict, ser: dict, currency: Optional[str], delta: float = 10.0) -> list:
    """One-at-a-time +/-10 % changes on the latest 3 months (average per month). Each row: driver, deltaPct, effect, unit, metric, basis, note; effect None with a reason
    when an input is missing."""
    rev, cost = _recent(ser.get("revenue", {})), _recent(ser.get("costs", {}))
    cur = currency or "currency"
    unit = f"{cur} per month"
    rows = []

    def add(driver, sign, effect, metric, note, basis="calculated", u=None):
        rows.append({"driver": driver, "deltaPct": sign * delta, "effect": None if effect is None else round(effect, 2), "unit": u or unit, "metric": metric, "basis": basis, "note": note})

    # variable cost share: entered Unit economics variable cost over the same months, else the Pricing unit-cost share (estimated)
    var_share, var_basis = None, None
    ue = {_month_index(r.get("period")): r for r in (used.get("unit_economics") or {}).get("rows") or []}
    ue_rows = [r for r in ue.values() if _num(r.get("variable_cost")) is not None and _num(r.get("revenue")) and _num(r.get("revenue")) > 0]
    if ue_rows:
        last = sorted(ue_rows, key=lambda r: str(r["period"]))[-3:]
        var_share, var_basis = sum(_num(r["variable_cost"]) for r in last) / sum(_num(r["revenue"]) for r in last), "calculated (Unit economics variable cost over revenue, last 3 months)"
    else:
        pr = [r for r in (used.get("pricing") or {}).get("rows") or [] if _num(r.get("unit_cost")) is not None and _num(r.get("price")) and _num(r.get("quantity"))]
        rv = sum(_num(r["price"]) * _num(r["quantity"]) for r in pr)
        if pr and rv > 0:
            var_share, var_basis = sum(_num(r["unit_cost"]) * _num(r["quantity"]) for r in pr) / rv, "estimated (Pricing unit cost over price, whole saved period)"
    for sign in (+1, -1):
        s = "+" if sign > 0 else "-"
        if rev is None:
            add("price", sign, None, "profit", "needs KPI revenue")
            add("volume", sign, None, "profit", "needs KPI revenue")
        else:
            add("price", sign, rev * delta / 100 * sign, "profit", f"{s}{delta:.0f} % price on average monthly revenue, volume unchanged, all of it reaches profit (before tax)")
            if var_share is None:
                add("volume", sign, None, "profit", "needs variable costs (Unit economics variable cost or Pricing unit cost) to know what extra volume costs")
            else:
                add("volume", sign, rev * delta / 100 * sign * (1 - var_share), "profit", f"{s}{delta:.0f} % volume: revenue changes by that share and variable costs ({var_share * 100:.1f} % of revenue, {var_basis}) follow; fixed costs unchanged",
                    "calculated" if var_basis.startswith("calculated") else "estimated")
        if cost is None:
            add("cost", sign, None, "profit", "needs KPI costs")
        else:
            add("cost", sign, -cost * delta / 100 * sign, "profit", f"{s}{delta:.0f} % on average monthly entered costs, revenue unchanged")
    camp = (used.get("campaign") or {}).get("rows") or []
    per = {r.get("period") for r in camp if r.get("period")}
    spend = sum(_num(r.get("spend")) or 0 for r in camp)
    for sign in (+1, -1):
        s = "+" if sign > 0 else "-"
        if not camp or not per or any(not r.get("period") for r in camp) or any(_month_index(p) is None for p in per):
            add("ad budget", sign, None, "profit", "needs Campaign spend with a month (YYYY-MM) on every row")
        else:
            add("ad budget", sign, -(spend / len(per)) * delta / 100 * sign, "profit",
                f"{s}{delta:.0f} % of average monthly campaign spend ({len(per)} months); only the direct spend effect, no change in attributed revenue is assumed")
    ch = [r for r in ue_rows if _num(r.get("churned_customers")) is not None and _num(r.get("active_customers")) and _num(r.get("active_customers")) > 0]
    for sign in (+1, -1):
        s = "+" if sign > 0 else "-"
        if not ch:
            add("churn", sign, None, "revenue", "needs Unit economics churned and active customers and revenue")
            continue
        last = sorted(ch, key=lambda r: str(r["period"]))[-3:]
        lost = sum(_num(r["churned_customers"]) for r in last) / len(last)
        arpu = sum(_num(r["revenue"]) for r in last) / sum(_num(r["active_customers"]) for r in last)
        eff = -lost * delta / 100 * sign * arpu
        metric = "revenue"
        note = f"{s}{delta:.0f} % churn = {lost * delta / 100 * sign:+.1f} lost customers a month x revenue per active customer {arpu:.2f}; revenue effect of one month's churn, not profit"
        if var_share is not None:
            eff *= (1 - var_share)
            metric = "profit"
            note = note.replace("revenue effect of one month's churn, not profit", f"after variable costs ({var_share * 100:.1f} % of revenue); effect of one month's churn")
        add("churn", sign, eff, metric, note, "calculated")
    return rows


# ------------------------------------------------------------------ public API
def forecast(datasets: dict, profile: Optional[dict] = None, horizon: int = 6, fixed_costs: Optional[float] = None) -> dict:
    """The body of GET /forecast for one horizon (3, 6 or 12 months). Reads ``datasets``; never writes."""
    if horizon not in (3, 6, 12):
        raise ValueError("horizon must be 3, 6 or 12")
    ser, used, sample = extract(datasets)
    cur = (profile or {}).get("currency") or next((d.get("currency") for d in used.values() if d.get("currency")), None)
    series = {}
    for sid in SERIES:
        extra = None
        s = ser.get(sid) or {"why": "No data."}
        if sid == "cashflow" and "values" in s:
            extra = {"derivedFrom": s["how"], "basis": "estimated"}
        series[sid] = forecast_series(sid, s, horizon, extra)
        if sid == "cashflow" and series[sid]["status"] == "available" and s.get("lastClosing") is not None:
            run, proj = s["lastClosing"], []
            for p in series[sid]["scenarios"]["base"]:
                run += p["value"]
                proj.append({"period": p["period"], "value": round(run, 2)})
            series[sid]["projectedClosingCash"] = {"points": proj, "note": f"last saved closing cash ({_label(s['lastPeriod'])}) plus the cumulative base net cash flow; no interval is given for the balance."}
    notes = [LABEL + ". Nothing here is saved; it is not advice.", "Profit is revenue minus ENTERED costs. Cash flow comes only from the Cash flow module; customers from KPI customers.",
             f"Reliability: fewer than 12 months is indicative only (3 months ahead); 12-23 months moderate (up to 6); 24 months or more can be good (up to 12), always limited by the backtest error. A forecast is withheld for fewer than {THRESHOLDS['minMonths']} months, gaps, or backtest error above {THRESHOLDS['wapeWithhold'] * 100:.0f} %."]
    if sample:
        notes.append("The saved data is SAMPLE data (fictional example figures).")
    return {"horizon": horizon, "label": LABEL, "simulation": False, "forecast": True, "sample": sample, "currency": cur, "thresholds": THRESHOLDS, "series": series,
            "breakEven": break_even(used, ser, fixed_costs, cur), "sensitivity": sensitivity(used, ser, cur), "notes": notes}


def forecast_all(datasets: dict, profile: Optional[dict] = None, horizons: tuple = (3, 6, 12)) -> dict:
    """What the route returns for the longest horizon, plus ``byHorizon`` with the route body for every requested horizon (each backtested for its own horizon)."""
    hs = sorted({int(h) for h in horizons if h in (3, 6, 12)}) or [12]
    by = {str(h): forecast(datasets, profile, h) for h in hs}
    top = dict(by[str(hs[-1])])
    top["byHorizon"] = by
    return top
