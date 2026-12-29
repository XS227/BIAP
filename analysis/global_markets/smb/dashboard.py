"""My Company management dashboard: tiles, alerts and module status from the saved data. Read only, deterministic.

A tile is ``{value, unit, period, from, reason, extra?}``. When the figure cannot be derived from saved data, ``value`` is null and ``reason`` says what is
missing: a missing figure is never shown as 0 and never estimated. Sample (demo) data is used only when no real data exists and is then flagged ``sample``.
"""
from __future__ import annotations

from typing import Optional

from . import cashflow as _cashflow, insights, modules, ratios
from .fields import MODULES, ORDER


def _tile(value=None, unit="", period=None, frm=None, reason=None, **extra) -> dict:
    t = {"value": None if value is None else round(float(value), 4), "unit": unit, "period": period, "from": frm, "reason": reason}
    if extra:
        t["extra"] = extra
    return t


def _none(reason: str, unit: str = "") -> dict:
    return _tile(None, unit, None, None, reason)


def tiles(used: dict, cur: Optional[str]) -> dict:
    kpi_rows = sorted((used.get("kpi") or {}).get("rows") or [], key=lambda r: r["period"])
    risk = (used.get("risk") or {}).get("rows") or []
    res_risk = modules.compute("risk", risk) if risk else None
    year = res_risk["years"][0] if res_risk else None
    yrow = next((r for r in risk if str(r.get("period")) == str(year["period"])), {}) if year else {}
    unit = cur or "currency"
    out = {}
    if kpi_rows:
        last = kpi_rows[-1]
        out["revenue"] = _tile(last["revenue"], unit, str(last["period"]), "kpi")
        if last.get("costs") is not None:
            out["costs"] = _tile(last["costs"], unit, str(last["period"]), "kpi")
            out["profit"] = _tile(last["revenue"] - last["costs"], unit, str(last["period"]), "kpi", basis="revenue minus the costs entered; not an accounting profit statement")
        else:
            out["costs"] = _none("Costs are not entered in the KPI data.", unit)
            out["profit"] = _none("Needs costs in the KPI data.", unit)
        if len(kpi_rows) >= 2 and kpi_rows[-2]["revenue"]:
            prev = kpi_rows[-2]
            out["growthPct"] = _tile((last["revenue"] - prev["revenue"]) / prev["revenue"] * 100, "%", str(last["period"]), "kpi", comparedWith=str(prev["period"]))
        else:
            out["growthPct"] = _none("Growth needs at least 2 saved periods with revenue.", "%")
    else:
        out["revenue"] = _none("No KPI data saved.", unit)
        out["costs"] = _none("No KPI data saved.", unit)
        out["profit"] = _none("No KPI data saved.", unit)
        out["growthPct"] = _none("No KPI data saved.", "%")
        if year and yrow.get("revenue") is not None:                                    # statement figures are shown only as such, with their own period
            out["revenue"] = _tile(yrow["revenue"], unit, str(year["period"]), "risk")
        if year and yrow.get("net_income") is not None:
            out["profit"] = _tile(yrow["net_income"], unit, str(year["period"]), "risk", basis="net income from the financial statement figures")
    if year:
        rid = {m["id"]: m for m in year["ratios"]}
        cr = rid["current_ratio"]
        cash = rid["cash_ratio"]
        if cr["available"]:
            out["liquidity"] = _tile(cr["value"], "x", str(year["period"]), "risk", metric="current ratio", cashRatio=cash["value"] if cash["available"] else None,
                                     cashRatioReason=None if cash["available"] else "Cash is not entered in the financial health data.")
        else:
            out["liquidity"] = _none("Current ratio needs current assets and current liabilities.", "x")
        a = year["altman"]
        if a["available"]:
            out["health"] = _tile(a["value"], "score", str(year["period"]), "risk", metric="Altman Z''", zone=a["zone"],
                                  note="Screening signal from the entered figures, not a guarantee against bankruptcy.")
        else:
            out["health"] = _none("Altman Z'' needs: " + ", ".join(a.get("missing") or []), "score")
    else:
        out["liquidity"] = _none("No financial health data saved.", "x")
        out["health"] = _none("No financial health data saved.", "score")
    out.update(_cash_tiles(used, unit))
    return out


def _cash_tiles(used: dict, unit: str) -> dict:
    """Cash tiles come from the Cash Flow module only. Accounting profit or the balance-sheet cash of Financial Health is never shown as cash flow."""
    d = used.get("cashflow")
    if not d or not d.get("rows"):
        why = "Cash flow is not entered (Cash Flow module). Accounting profit is not a substitute for cash flow."
        return {"cash": _none(why, unit), "cashRunway": _none(why, "months")}
    res = _cashflow.compute(d["rows"])
    if not res.get("available"):
        why = "Cash flow rows are incomplete: " + "; ".join(f"row {x['row']}: {x['reason']}" for x in (res.get("invalidRows") or [])[:2])
        return {"cash": _none(why, unit), "cashRunway": _none(why, "months")}
    s, rw = res["summary"], res["runway"]
    cash = _tile(s["closingCash"], unit, s["last"], "cashflow", netChange=(res["periods"][-1]["netChange"]), warnings=len(res["warnings"]),
                 basis="closing cash as entered in the Cash Flow module" if res["periods"][-1]["closingCashBasis"] == "entered" else "closing cash derived from opening cash and entered flows")
    if rw["value"] is not None:
        runway = _tile(rw["value"], "months", s["last"], "cashflow", basis="estimate: closing cash / average monthly net burn, assuming the burn continues", window=rw["windowPeriods"])
    else:
        runway = _tile(None, "months", s["last"], "cashflow", rw["reason"])
    return {"cash": cash, "cashRunway": runway}


def _insight(m: str, d: dict, profile: Optional[dict]) -> dict:
    """insights.insight, except for a module the insight builder does not know yet: then a minimal, honest card from the module's own calculation."""
    try:
        return insights.insight(m, d, profile)
    except KeyError:
        res = modules.compute(m, d["rows"]) if d and d.get("rows") else {"available": False}
        ok = bool(res.get("available"))
        hl = _cashflow.headline(res) if m == "cashflow" else None
        return {"module": m, "available": ok, "reason": None if ok else res.get("reason", "no_data"), "headline": hl, "risks": [
            {"severity": w["severity"], "text": w["text"]} for w in (res.get("warnings") or [])] if ok else []}


def build(datasets: dict, profile: Optional[dict] = None) -> dict:
    used, sample = insights.select(datasets)
    cur = (profile or {}).get("currency")
    if not cur:
        cur = next((d.get("currency") for d in used.values() if d.get("currency")), None)
    if not cur and used.get("risk"):
        cur = next((r.get("currency") for r in used["risk"]["rows"] if r.get("currency")), None)
    ins = {m: _insight(m, used[m], profile) for m in ORDER if m in used}
    alerts = [{"severity": r["severity"], "text": r["text"], "module": m} for m, i in ins.items() if i["available"] for r in i["risks"] if r["severity"] in ("high", "medium")]
    alerts.sort(key=lambda a: -insights.SEV[a["severity"]])
    mods = []
    for m in ORDER:
        d = used.get(m)
        i = ins.get(m)
        mods.append({"id": m, "status": "analysed" if i and i["available"] else "no_data", "savedAt": (d or {}).get("savedAt"), "source": (d or {}).get("source"),
                     "headline": i["headline"] if i and i["available"] else None, **({"reason": i["reason"]} if i and not i["available"] else {})})
    return {"currency": cur, "sample": sample, "tiles": tiles(used, cur), "alerts": alerts, "modules": mods,
            "notice": "Rule based reading of the figures you entered. Sample data is never mixed with real data." if not sample else "SAMPLE DATA: fictional example figures, not this company's data."}
