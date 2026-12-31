"""Financial health of a private company from its own statement figures: Altman Z'' (book equity, no market value) and basic ratios.

Pure functions; a missing input switches off only the figures that need it and the result names what is missing. Nothing is estimated.
Altman Z'' (1995, emerging-market/non-manufacturer variant): 6.56*WC/TA + 3.26*RE/TA + 6.72*EBIT/TA + 1.05*BookEquity/TL.
Zones used by BIAP Global elsewhere: above 2.6 safe, 1.1 to 2.6 grey, below 1.1 distress. The model was not calibrated on small Nordic
companies, so the zone is a screening signal about the entered figures, not a prediction for the company.
"""
from __future__ import annotations

from typing import Optional

SAFE_ABOVE, DISTRESS_BELOW = 2.6, 1.1
ALTMAN_INPUTS = ("current_assets", "current_liabilities", "retained_earnings", "operating_income", "total_assets", "total_liabilities", "total_equity")


def _n(row: dict, key: str) -> Optional[float]:
    v = row.get(key)
    return None if v is None else float(v)


def _ratio(num: Optional[float], den: Optional[float]) -> Optional[float]:
    if num is None or den is None or den == 0:
        return None
    return num / den


def _metric(mid: str, en: str, fa: str, value: Optional[float], unit: str, needs: list[str], row: dict, note: Optional[str] = None) -> dict:
    missing = [k for k in needs if row.get(k) is None]
    zero = [k for k in needs if row.get(k) == 0 and k in ("total_assets", "total_liabilities", "revenue", "current_liabilities", "total_equity", "interest_expense", "debt_service")]
    out = {"id": mid, "name": {"en": en, "fa": fa}, "value": None if value is None else round(value, 8), "unit": unit,
           "available": value is not None, "missing": missing}
    if value is None and not missing and zero:
        out["reason"] = f"{', '.join(zero)} is zero"
    if note:
        out["note"] = note
    return out


def altman_private(row: dict) -> dict:
    missing = [k for k in ALTMAN_INPUTS if row.get(k) is None]
    ta, tl = _n(row, "total_assets"), _n(row, "total_liabilities")
    if missing or not ta or not tl:
        need = missing or [k for k, v in (("total_assets", ta), ("total_liabilities", tl)) if not v]
        return {"id": "altman_z2", "name": {"en": "Altman Z'' (private company)", "fa": "آلتمن Z″ (شرکت خصوصی)"}, "available": False,
                "missing": need, "value": None, "zone": None}
    wc = float(row["current_assets"]) - float(row["current_liabilities"])
    parts = {"working_capital_to_assets": wc / ta, "retained_earnings_to_assets": float(row["retained_earnings"]) / ta,
             "ebit_to_assets": float(row["operating_income"]) / ta, "equity_to_liabilities": float(row["total_equity"]) / tl}
    z = 6.56 * parts["working_capital_to_assets"] + 3.26 * parts["retained_earnings_to_assets"] + 6.72 * parts["ebit_to_assets"] + 1.05 * parts["equity_to_liabilities"]
    zone = "safe" if z > SAFE_ABOVE else "grey" if z >= DISTRESS_BELOW else "distress"
    return {"id": "altman_z2", "name": {"en": "Altman Z'' (private company)", "fa": "آلتمن Z″ (شرکت خصوصی)"}, "available": True, "missing": [],
            "value": round(z, 8), "zone": zone, "components": {k: round(v, 8) for k, v in parts.items()},
            "thresholds": {"safeAbove": SAFE_ABOVE, "distressBelow": DISTRESS_BELOW},
            "note": "Book equity is used instead of market value. Not calibrated on small Nordic companies: a screening signal about the entered figures only."}


def ratios(row: dict) -> list[dict]:
    g = lambda k: _n(row, k)                                                     # noqa: E731
    ca, cl, inv, cash = g("current_assets"), g("current_liabilities"), g("inventory"), g("cash")
    rev, gp, ebit, ni = g("revenue"), g("gross_profit"), g("operating_income"), g("net_income")
    ta, tl, eq, intr, ds = g("total_assets"), g("total_liabilities"), g("total_equity"), g("interest_expense"), g("debt_service")
    quick = _ratio(ca - inv, cl) if ca is not None and inv is not None else None
    return [
        _metric("current_ratio", "Current ratio", "نسبت جاری", _ratio(ca, cl), "x", ["current_assets", "current_liabilities"], row),
        _metric("quick_ratio", "Quick ratio (current assets minus inventory)", "نسبت آنی", quick, "x", ["current_assets", "inventory", "current_liabilities"], row),
        _metric("cash_ratio", "Cash ratio", "نسبت نقدی", _ratio(cash, cl), "x", ["cash", "current_liabilities"], row),
        _metric("gross_margin", "Gross margin", "حاشیهٔ سود ناخالص", _ratio(gp, rev), "ratio", ["gross_profit", "revenue"], row),
        _metric("operating_margin", "Operating margin", "حاشیهٔ سود عملیاتی", _ratio(ebit, rev), "ratio", ["operating_income", "revenue"], row),
        _metric("net_margin", "Net margin", "حاشیهٔ سود خالص", _ratio(ni, rev), "ratio", ["net_income", "revenue"], row),
        _metric("equity_ratio", "Equity ratio (equity / total assets)", "نسبت حقوق صاحبان سهام", _ratio(eq, ta), "ratio", ["total_equity", "total_assets"], row),
        _metric("liabilities_to_assets", "Liabilities / total assets", "بدهی به دارایی", _ratio(tl, ta), "ratio", ["total_liabilities", "total_assets"], row),
        _metric("debt_to_equity", "Liabilities / equity", "بدهی به حقوق صاحبان سهام", _ratio(tl, eq) if eq and eq > 0 else None, "x",
                ["total_liabilities", "total_equity"], row, "Not computed when equity is zero or negative." if eq is not None and eq <= 0 else None),
        _metric("interest_coverage", "Interest coverage (EBIT / interest expense)", "پوشش بهره", _ratio(ebit, intr), "x", ["operating_income", "interest_expense"], row),
        _metric("ebit_to_debt_service", "EBIT / yearly debt service", "سود عملیاتی به اقساط", _ratio(ebit, ds), "x", ["operating_income", "debt_service"], row,
                "EBIT is used as a proxy for cash available for debt service."),
    ]


def latest_year(res: Optional[dict]) -> Optional[dict]:
    """The newest year of an ``assess`` result. ``years`` is newest FIRST, so the last element is the OLDEST: never use ``years[-1]`` for the latest figures."""
    ys = (res or {}).get("years") or []
    return max(ys, key=lambda y: str(y.get("period"))) if ys else None


def assess(rows: list[dict]) -> dict:
    """Latest year first. ``trend`` compares the two latest years when both have a Z''."""
    ordered = sorted(rows, key=lambda r: str(r.get("period")), reverse=True)
    years = [{"period": r.get("period"), "currency": r.get("currency"), "altman": altman_private(r), "ratios": ratios(r)} for r in ordered]
    trend = None
    if len(years) >= 2 and years[0]["altman"]["available"] and years[1]["altman"]["available"]:
        trend = {"from": years[1]["period"], "to": years[0]["period"], "zChange": round(years[0]["altman"]["value"] - years[1]["altman"]["value"], 8)}
    return {"module": "risk", "years": years, "trend": trend}
