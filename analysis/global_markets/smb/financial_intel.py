"""Financial intelligence for My Company V2: distress models with a stated applicability table, ratio groups and listed-company extras.

Every metric is ``{id, name, value|None, unit, basis, formula, inputs, period, currency, origin, available, reason?, previous?}``:

* ``basis``: ``calculated`` (formula on the entered or official figures), ``estimated`` (rests on an assumption, e.g. a proxy or a burn rate) or
  ``provider`` (passed through unchanged from the listed-company data, which names its own source). Nothing is estimated silently; a figure whose
  inputs are missing is ``available: false`` with the reason. A missing input is never read as zero.
* ``origin``: ``internal`` (figures the user entered), ``official`` (copied from an official statement) or ``market`` (market data).

Scientific formulas are not re-derived: Altman Z'' is ``ratios.altman_private`` (the existing SMB implementation, same coefficients and zones), the Zmijewski
link and band come from ``distress.zmijewski_probability`` / ``zmijewski_band`` (BIAP Risk Agent adapter, read only). The Zmijewski INDEX uses the canonical
coefficients of ``distress.distress_agent`` (-4.3 - 4.5*NI/TA + 5.7*TL/TA - 0.004*CA/CL), because the adapter keeps them inline. The original Altman Z (1968) is
not in the repository and is implemented here with its published coefficients and zones.

Confidentiality: this module READS the company's own datasets and the ``public`` section of the same company. It never writes anywhere. Internal figures are
never put into ``public``, never reach public signals, and public signals (agent consensus, Risk Agent outputs) are shown only as labelled, read-only extras.
"""
from __future__ import annotations

import re
from typing import Any, Optional

from . import cashflow as _cashflow
from . import insights, ratios

PUBLIC_SIGNAL_LABEL = "public signal - not management advice"
ORIGINS = {"internal": "figures you entered", "official": "copied from an official statement", "market": "market data"}

# ---------------------------------------------------------------- applicability table (documented in docs/SMB_FINANCIAL_INTELLIGENCE.md)
MODEL_APPLICABILITY = [
    {"model": "altman_z", "name": "Altman Z (1968, original)", "appliesTo": "publicly listed MANUFACTURING companies with a market value of equity (market capitalisation in the same currency as the statements)",
     "notAppliedTo": ["banks, insurers and other financial institutions", "companies without a market price (SMB, private)", "non-manufacturing companies (use Z'')"],
     "inputs": ["current_assets", "current_liabilities", "retained_earnings", "operating_income", "revenue", "total_assets", "total_liabilities", "market_value_equity"],
     "zones": {"safe": "> 2.99", "grey": "1.81 to 2.99", "distress": "< 1.81"}, "reference": "Altman (1968), Journal of Finance 23(4)"},
    {"model": "altman_z2", "name": "Altman Z'' (1995, non-manufacturers / private / emerging markets)", "appliesTo": "non-financial companies of every type; primary model for non-manufacturing and private companies (book equity, no market value)",
     "notAppliedTo": ["banks, insurers and other financial institutions"],
     "inputs": list(ratios.ALTMAN_INPUTS), "zones": {"safe": f"> {ratios.SAFE_ABOVE}", "grey": f"{ratios.DISTRESS_BELOW} to {ratios.SAFE_ABOVE}", "distress": f"< {ratios.DISTRESS_BELOW}"},
     "reference": "Altman, Hartzell and Peck (1995); implemented as ratios.altman_private (existing SMB module)"},
    {"model": "zmijewski", "name": "Zmijewski (1984) probit", "appliesTo": "non-financial companies of every type (statement figures only)",
     "notAppliedTo": ["banks, insurers and other financial institutions"],
     "inputs": ["net_income", "total_assets", "total_liabilities", "current_assets", "current_liabilities"],
     "zones": {"distress-unlikely": "P < 20%", "watch band": "20% to 50%", "distress-likely": "P >= 50%"},
     "reference": "Zmijewski (1984), Journal of Accounting Research 22; link and band from distress.zmijewski_probability / zmijewski_band"},
]
FINANCIAL_TOKENS = ("bank", "banking", "insurance", "insurer", "reinsurance", "financial", "capital markets", "broker", "asset management", "credit services", "mortgage",
                    "securities", "investment fund", "pension fund", "leasing")
MANUFACTURING_TOKENS = ("manufactur", "industrial", "materials", "chemical", "steel", "machinery", "automotive", "food", "beverage", "bakery", "textile", "metal",
                        "packaging", "electronics equipment", "aerospace", "paper", "plastics", "consumer goods", "production")
CAPITAL_INTENSIVE_TOKENS = ("oil", "gas", "coal", "pipeline", "utilit", "electric", "power", "water", "shipping", "marine", "tanker", "offshore", "real estate", "reit", "property")

# canonical field -> accepted keys in the listed-company statements (lower case)
_ALIASES = {
    "current_assets": ("current_assets", "currentassets", "assetscurrent", "total_current_assets"),
    "current_liabilities": ("current_liabilities", "currentliabilities", "liabilitiescurrent", "total_current_liabilities"),
    "retained_earnings": ("retained_earnings", "retainedearnings", "retainedearningsaccumulateddeficit"),
    "operating_income": ("operating_income", "operatingincome", "operatingincomeloss", "ebit"),
    "total_assets": ("total_assets", "totalassets", "assets"),
    "total_liabilities": ("total_liabilities", "totalliabilities", "liabilities"),
    "total_equity": ("total_equity", "totalequity", "equity", "stockholdersequity", "shareholders_equity"),
    "revenue": ("revenue", "revenues", "total_revenue", "sales"),
    "gross_profit": ("gross_profit", "grossprofit"),
    "net_income": ("net_income", "netincome", "netincomeloss", "profit_loss"),
    "interest_expense": ("interest_expense", "interestexpense"),
    "cash": ("cash", "cash_and_equivalents", "cashandcashequivalents"),
    "inventory": ("inventory", "inventories"),
    "debt_service": ("debt_service",),
    "depreciation_amortization": ("depreciation_amortization", "depreciationandamortization", "depreciation"),
    "total_debt": ("total_debt", "debt"),
    "market_value_equity": ("market_value_equity",),
}


# ---------------------------------------------------------------- helpers
def _f(x) -> Optional[float]:
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v and abs(v) != float("inf") else None


def _r(x, n=8):
    return None if x is None else round(float(x), n)


def _metric(mid: str, name: str, unit: str, formula: str, needs: dict, fn, *, period=None, currency=None, origin="internal", basis="calculated", note=None) -> dict:
    missing = [k for k, v in needs.items() if v is None]
    out = {"id": mid, "name": name, "value": None, "unit": unit, "basis": basis, "formula": formula, "inputs": {k: _r(v, 6) for k, v in needs.items() if v is not None},
           "period": period, "currency": currency, "origin": origin, "available": False}
    if missing:
        out["reason"] = "missing input: " + ", ".join(missing)
        out["missing"] = missing
    else:
        try:
            v = fn()
        except ZeroDivisionError:
            v = None
        if v is None:
            out["reason"] = "the denominator is zero or not meaningful (for example equity at or below zero)"
        else:
            out["value"], out["available"] = _r(v), True
    if note:
        out["note"] = note
    return out


# ---------------------------------------------------------------- classification of the company
def classify(profile: Optional[dict], public: Optional[dict], row: Optional[dict]) -> dict:
    """Financial institution / manufacturer / capital-intensive from profile.sector, profile.industry, the listed sector text and SIC. Evidence is returned."""
    profile = profile or {}
    texts = [str(profile.get(k) or "") for k in ("sector", "industry")]
    pub_sector = ((public or {}).get("sector") or {})
    texts += [str(pub_sector.get(k) or "") for k in ("name", "industry")]
    listing = profile.get("listing") or {}
    texts += [str(listing.get("sector") or "")]
    text = " ".join(t for t in texts if t).lower()
    sic_raw = str(profile.get("sic") or (public or {}).get("sic") or pub_sector.get("sic") or "")
    sic = int(sic_raw[:4]) if re.match(r"^\d{4}", sic_raw) else None
    fin_hit = next((t for t in FINANCIAL_TOKENS if t in text), None)
    why, financial = None, False
    if sic is not None and (6000 <= sic <= 6499 or 6700 <= sic <= 6799):
        financial, why = True, f"SIC {sic} is a financial-sector code (6000-6499, 6700-6799)"
    elif fin_hit:
        financial, why = True, f"sector/industry text contains '{fin_hit}'"
    elif not text.strip() and (profile.get("companyType") == "listed") and row:
        ta, eq = _f(row.get("total_assets")), _f(row.get("total_equity"))
        if ta and eq and eq > 0 and ta / eq >= 15.0:
            financial, why = True, f"no sector text and assets/equity {ta / eq:.1f}x >= 15x (balance sheet of a deposit-taker or insurer; same rule as the BIAP Risk Agent adapter)"
    manufacturing = (not financial) and any(t in text for t in MANUFACTURING_TOKENS)
    cap = (not financial) and any(t in text for t in CAPITAL_INTENSIVE_TOKENS)
    return {"financialInstitution": financial, "financialReason": why, "manufacturing": manufacturing, "capitalIntensive": cap, "sectorText": text.strip() or None,
            "evidence": why or ("sector text: " + text.strip() if text.strip() else "no sector information; treated as a non-financial company")}


# ---------------------------------------------------------------- inputs
def _pub_items(items: dict) -> dict:
    low = {str(k).lower().replace(" ", "_"): v for k, v in (items or {}).items()}
    out = {}
    for field, names in _ALIASES.items():
        for n in names:
            if n in low and _f(low[n]) is not None:
                out[field] = _f(low[n])
                break
    return out


def _risk_rows(datasets: dict, public: Optional[dict]) -> tuple:
    """-> (latest row, previous row, source label, origin, currency). Internal Financial Health data (incl. official figures copied into it) wins; otherwise the
    official annual statements of the listed company. Nothing is merged between the two."""
    used, _sample = insights.select(datasets)
    d = used.get("risk")
    if d and d.get("rows"):
        rows = sorted(d["rows"], key=lambda r: str(r.get("period")), reverse=True)
        origin = d.get("origin") or ("official" if d.get("source") == "official" else "internal")
        return rows[0], (rows[1] if len(rows) > 1 else None), "financial health dataset", origin, rows[0].get("currency")
    annual = (((public or {}).get("statements") or {}).get("annual")) or []
    ann = sorted([a for a in annual if isinstance(a, dict) and a.get("items")], key=lambda a: str(a.get("period")), reverse=True)
    if ann:
        def row(a):
            return {"period": str(a.get("period")), "currency": a.get("currency"), **_pub_items(a["items"])}
        return row(ann[0]), (row(ann[1]) if len(ann) > 1 else None), "official annual statements of the linked listed company", "official", ann[0].get("currency")
    return None, None, None, None, None


def _market_value_equity(row: dict, public: Optional[dict], currency: Optional[str]) -> tuple:
    """(value, origin text, reason). The row value (entered or official) first; then the public market capitalisation, only in the same currency (no FX is invented)."""
    v = _f(row.get("market_value_equity"))
    if v is not None:
        return v, "market_value_equity as entered", None
    mc = (((public or {}).get("market") or {}).get("marketCap")) or {}
    val = _f(mc.get("value"))
    if val is None:
        return None, None, "no market value of equity (not entered, and no market capitalisation in the listed-company data)"
    if mc.get("currency") and currency and str(mc["currency"]).upper() != str(currency).upper():
        return None, None, f"market capitalisation is in {mc['currency']} but the statements are in {currency}; no currency conversion is made"
    return val, f"market capitalisation as of {mc.get('asOf') or 'unknown date'} ({mc.get('source') or 'listed-company data'})", None


# ---------------------------------------------------------------- distress models
def _na(model: str, name: str, reason: str, reference: str) -> dict:
    return {"id": model, "name": name, "applicable": False, "available": False, "value": None, "zone": None, "reason": reason, "reference": reference, "basis": "calculated"}


def _models(row: dict, prev: Optional[dict], cls: dict, profile: dict, public: Optional[dict], period: str, currency: Optional[str], origin: str) -> dict:
    ctype = (profile or {}).get("companyType") or "smb"
    listed = ctype == "listed"
    refs = {m["model"]: m["reference"] for m in MODEL_APPLICABILITY}
    names = {m["model"]: m["name"] for m in MODEL_APPLICABILITY}
    if cls["financialInstitution"]:
        why = ("Bankruptcy/distress models are not applied to banks, insurers and other specialised financial institutions: their balance sheets are legitimately "
               f"highly leveraged and their liabilities are operating funds, so working-capital and leverage ratios are not comparable. Evidence: {cls['financialReason']}.")
        return {k: _na(k, names[k], why, refs[k]) for k in ("altman_z", "altman_z2", "zmijewski")}
    out = {}
    # ---- Altman Z''
    z2 = ratios.altman_private(row)
    if z2["available"]:
        z2prev = ratios.altman_private(prev) if prev else None
        out["altman_z2"] = {"id": "altman_z2", "name": names["altman_z2"], "applicable": True, "available": True, "value": z2["value"], "zone": z2["zone"], "unit": "score",
                            "basis": "calculated", "formula": "6.56*WC/TA + 3.26*RE/TA + 6.72*EBIT/TA + 1.05*BookEquity/TL (WC = current assets - current liabilities)",
                            "inputs": {k: _f(row.get(k)) for k in ratios.ALTMAN_INPUTS}, "components": z2["components"], "thresholds": z2["thresholds"], "period": period, "currency": currency,
                            "origin": origin, "reference": refs["altman_z2"],
                            "previous": {"value": z2prev["value"], "zone": z2prev["zone"]} if z2prev and z2prev["available"] else None,
                            "note": z2["note"] + (" Capital-intensive sector: structurally high liabilities make the distress zone less informative." if cls["capitalIntensive"] else ""),
                            "applicabilityRule": "non-financial companies; primary model for non-manufacturing and private companies"}
    else:
        out["altman_z2"] = {"id": "altman_z2", "name": names["altman_z2"], "applicable": True, "available": False, "value": None, "zone": None, "basis": "calculated", "period": period,
                            "reason": "missing input: " + ", ".join(z2["missing"]), "missing": z2["missing"], "reference": refs["altman_z2"]}
    # ---- Altman Z (original)
    if not listed:
        out["altman_z"] = _na("altman_z", names["altman_z"], "The original Altman Z needs a market value of equity, so it is only used for publicly listed companies; for an unlisted company Z'' (book equity) is the applicable model.", refs["altman_z"])
    elif not cls["manufacturing"]:
        out["altman_z"] = _na("altman_z", names["altman_z"], "The original Altman Z was calibrated on listed manufacturers; this company is not classified as a manufacturer (" + cls["evidence"] + "). Z'' is shown instead.", refs["altman_z"])
    else:
        mve, mve_src, mve_why = _market_value_equity(row, public, currency)
        needs = {k: _f(row.get(k)) for k in ("current_assets", "current_liabilities", "retained_earnings", "operating_income", "revenue", "total_assets", "total_liabilities")}
        needs["market_value_equity"] = mve
        miss = [k for k, v in needs.items() if v is None]
        if miss or not needs["total_assets"] or not needs["total_liabilities"]:
            out["altman_z"] = {"id": "altman_z", "name": names["altman_z"], "applicable": True, "available": False, "value": None, "zone": None, "basis": "calculated", "period": period,
                               "reason": (mve_why if "market_value_equity" in miss and mve_why else "missing input: " + ", ".join(miss or ["total_assets/total_liabilities are zero"])), "missing": miss, "reference": refs["altman_z"]}
        else:
            ta, tl = needs["total_assets"], needs["total_liabilities"]
            wc = needs["current_assets"] - needs["current_liabilities"]
            z = 1.2 * wc / ta + 1.4 * needs["retained_earnings"] / ta + 3.3 * needs["operating_income"] / ta + 0.6 * mve / tl + 1.0 * needs["revenue"] / ta
            zone = "safe" if z > 2.99 else "grey" if z >= 1.81 else "distress"
            out["altman_z"] = {"id": "altman_z", "name": names["altman_z"], "applicable": True, "available": True, "value": _r(z), "zone": zone, "unit": "score", "basis": "calculated",
                               "formula": "1.2*WC/TA + 1.4*RE/TA + 3.3*EBIT/TA + 0.6*MarketValueEquity/TL + 1.0*Sales/TA", "inputs": {k: _r(v, 6) for k, v in needs.items()},
                               "marketValueSource": mve_src, "thresholds": {"safeAbove": 2.99, "distressBelow": 1.81}, "period": period, "currency": currency, "origin": origin,
                               "reference": refs["altman_z"], "applicabilityRule": "listed manufacturing company with market value of equity"}
    # ---- Zmijewski
    needs = {k: _f(row.get(k)) for k in ("net_income", "total_assets", "total_liabilities", "current_assets", "current_liabilities")}
    miss = [k for k, v in needs.items() if v is None]
    if miss or not needs["total_assets"] or not needs["current_liabilities"]:
        out["zmijewski"] = {"id": "zmijewski", "name": names["zmijewski"], "applicable": True, "available": False, "value": None, "zone": None, "basis": "calculated", "period": period,
                            "reason": "missing input: " + ", ".join(miss) if miss else "total assets or current liabilities are zero", "missing": miss, "reference": refs["zmijewski"]}
    else:
        from global_markets.distress import zmijewski_band, zmijewski_probability      # read only: BIAP Risk Agent adapter
        idx = -4.3 - 4.5 * needs["net_income"] / needs["total_assets"] + 5.7 * needs["total_liabilities"] / needs["total_assets"] - 0.004 * needs["current_assets"] / needs["current_liabilities"]
        p = zmijewski_probability(idx)
        out["zmijewski"] = {"id": "zmijewski", "name": names["zmijewski"], "applicable": True, "available": True, "value": _r(idx), "index": _r(idx), "probability": _r(p), "zone": zmijewski_band(p),
                            "unit": "index", "basis": "calculated", "formula": "index = -4.3 - 4.5*NI/TA + 5.7*TL/TA - 0.004*CA/CL; P(distress) = Phi(index) (link as set in distress.zmijewski_probability)",
                            "inputs": {k: _r(v, 6) for k, v in needs.items()}, "period": period, "currency": currency, "origin": origin, "reference": refs["zmijewski"],
                            "note": "Screening signal about the figures; not a prediction for this company.", "applicabilityRule": "non-financial companies"}
    return out


# ---------------------------------------------------------------- ratio groups
def _ratio_set(row: dict, period: str, currency: Optional[str], origin: str) -> dict:
    g = lambda k: _f(row.get(k))                                                   # noqa: E731
    ca, cl, inv, cash = g("current_assets"), g("current_liabilities"), g("inventory"), g("cash")
    rev, gp, ebit, ni = g("revenue"), g("gross_profit"), g("operating_income"), g("net_income")
    ta, tl, eq, intr, ds = g("total_assets"), g("total_liabilities"), g("total_equity"), g("interest_expense"), g("debt_service")
    da, debt = g("depreciation_amortization"), g("total_debt")
    kw = {"period": period, "currency": currency, "origin": origin}
    div = lambda a, b: None if b in (None, 0) else a / b                           # noqa: E731
    pos = lambda a, b: None if b is None or b <= 0 else a / b                      # noqa: E731
    M = {}
    def add(group, *a, **k):
        m = _metric(*a, **{**kw, **k})
        m["group"] = group
        M[m["id"]] = m
    add("liquidity", "current_ratio", "Current ratio", "x", "current assets / current liabilities", {"current_assets": ca, "current_liabilities": cl}, lambda: div(ca, cl))
    add("liquidity", "quick_ratio", "Quick ratio", "x", "(current assets - inventory) / current liabilities", {"current_assets": ca, "inventory": inv, "current_liabilities": cl}, lambda: div(ca - inv, cl))
    add("liquidity", "cash_ratio", "Cash ratio", "x", "cash / current liabilities", {"cash": cash, "current_liabilities": cl}, lambda: div(cash, cl))
    add("workingCapital", "working_capital", "Working capital", "currency", "current assets - current liabilities", {"current_assets": ca, "current_liabilities": cl}, lambda: ca - cl)
    add("workingCapital", "working_capital_to_revenue", "Working capital / revenue", "ratio", "(current assets - current liabilities) / revenue", {"current_assets": ca, "current_liabilities": cl, "revenue": rev}, lambda: div(ca - cl, rev))
    add("solvency", "debt_to_equity", "Total liabilities / equity", "x", "total liabilities / total equity (equity must be positive)", {"total_liabilities": tl, "total_equity": eq}, lambda: pos(tl, eq))
    add("solvency", "interest_bearing_debt_to_equity", "Interest-bearing debt / equity", "x", "total debt / total equity (equity must be positive)", {"total_debt": debt, "total_equity": eq}, lambda: pos(debt, eq))
    add("solvency", "debt_to_assets", "Total liabilities / total assets", "ratio", "total liabilities / total assets", {"total_liabilities": tl, "total_assets": ta}, lambda: div(tl, ta))
    add("solvency", "equity_ratio", "Equity ratio", "ratio", "total equity / total assets", {"total_equity": eq, "total_assets": ta}, lambda: div(eq, ta))
    add("profitability", "gross_margin", "Gross margin", "ratio", "gross profit / revenue", {"gross_profit": gp, "revenue": rev}, lambda: div(gp, rev))
    add("profitability", "operating_margin", "Operating margin", "ratio", "operating income (EBIT) / revenue", {"operating_income": ebit, "revenue": rev}, lambda: div(ebit, rev))
    add("profitability", "net_margin", "Net margin", "ratio", "net income / revenue", {"net_income": ni, "revenue": rev}, lambda: div(ni, rev))
    add("profitability", "ebitda", "EBITDA", "currency", "operating income (EBIT) + depreciation and amortisation", {"operating_income": ebit, "depreciation_amortization": da}, lambda: ebit + da)
    add("profitability", "ebitda_margin", "EBITDA margin", "ratio", "(EBIT + depreciation and amortisation) / revenue", {"operating_income": ebit, "depreciation_amortization": da, "revenue": rev}, lambda: div(ebit + da, rev))
    add("profitability", "roa", "Return on assets", "ratio", "net income / total assets (year-end assets)", {"net_income": ni, "total_assets": ta}, lambda: div(ni, ta))
    add("profitability", "roe", "Return on equity", "ratio", "net income / total equity (year-end equity, must be positive)", {"net_income": ni, "total_equity": eq}, lambda: pos(ni, eq))
    add("efficiency", "asset_turnover", "Asset turnover", "x", "revenue / total assets (year-end assets)", {"revenue": rev, "total_assets": ta}, lambda: div(rev, ta))
    add("coverage", "interest_coverage", "Interest coverage", "x", "operating income (EBIT) / interest expense", {"operating_income": ebit, "interest_expense": intr}, lambda: div(ebit, intr))
    if da is not None:
        add("coverage", "debt_service_coverage", "Debt service coverage", "x", "(EBIT + depreciation and amortisation) / yearly debt service",
            {"operating_income": ebit, "depreciation_amortization": da, "debt_service": ds}, lambda: div(ebit + da, ds), note="EBITDA is used as the cash-flow proxy.")
    else:
        add("coverage", "debt_service_coverage", "Debt service coverage (EBIT proxy)", "x", "operating income (EBIT) / yearly debt service",
            {"operating_income": ebit, "debt_service": ds}, lambda: div(ebit, ds), basis="estimated",
            note="Depreciation and amortisation is not entered, so EBIT stands in for cash available for debt service (a conservative proxy); enter depreciation_amortization for an EBITDA-based figure.")
    return M


def _with_previous(cur: dict, prev: Optional[dict]) -> None:
    for mid, m in cur.items():
        p = (prev or {}).get(mid)
        if p and p["available"]:
            m["previous"] = {"period": p["period"], "value": p["value"]}
            if m["available"]:
                m["change"] = _r(m["value"] - p["value"])


# ---------------------------------------------------------------- cash flow analysis
def _cash_block(datasets: dict, row: Optional[dict], period: Optional[str]) -> Optional[dict]:
    used, _ = insights.select(datasets)
    d = used.get("cashflow")
    if not d or not d.get("rows"):
        return None
    res = _cashflow.compute(d["rows"])
    if not res.get("available"):
        return {"available": False, "reason": res.get("reason")}
    out = {"available": True, "source": "cashflow module", "origin": d.get("origin") or "internal", "summary": res["summary"], "runway": res["runway"], "warnings": res["warnings"],
           "metrics": [{**m, "origin": d.get("origin") or "internal"} for m in res["metrics"]]}
    # cash conversion: operating cash flow of a fiscal year / net income of the same year; only when all 12 months (or the yearly row) are entered
    conv = {"id": "cash_conversion", "name": "Cash conversion", "unit": "ratio", "basis": "calculated", "formula": "operating cash flow of the year / net income of the same year",
            "value": None, "available": False, "period": period}
    ni = _f((row or {}).get("net_income"))
    if row is None or ni is None or not period:
        conv["reason"] = "needs net income in Financial Health and operating cash flow in the Cash Flow module for the same year"
    else:
        ops = [p for p in res["periods"] if p["period"] == period or (p["granularity"] == "month" and p["period"].startswith(str(period) + "-"))]
        if len(ops) == 1 and ops[0]["granularity"] == "year" and ops[0]["operating_cf"] is not None:
            ocf = ops[0]["operating_cf"]
        elif len(ops) == 12 and all(p["operating_cf"] is not None for p in ops):
            ocf = sum(p["operating_cf"] for p in ops)
        else:
            ocf = None
            conv["reason"] = f"operating cash flow is not entered for all of {period}"
        if ocf is not None and ni != 0:
            conv.update(value=_r(ocf / ni), available=True, inputs={"operating_cf": _r(ocf, 2), "net_income": _r(ni, 2)})
        elif ocf is not None:
            conv["reason"] = "net income is zero"
    out["metrics"].append(conv)
    return out


# ---------------------------------------------------------------- listed-company extras (read only, from the `public` section)
def _listed_block(public: Optional[dict]) -> dict:
    pub = public or {}
    mk = pub.get("market") or {}
    out = {"label": "market data and public signals of the linked listed company; no internal figure is used here", "metrics": [], "market": None, "sectorComparison": None, "signals": None}
    ratios_in = pub.get("ratios") or {}
    for rid, name in (("eps", "Earnings per share"), ("pe", "Price / earnings"), ("pb", "Price / book"), ("evEbitda", "EV / EBITDA"), ("dividendYield", "Dividend yield")):
        r = ratios_in.get(rid)
        if isinstance(r, dict) and not r.get("unavailable") and _f(r.get("value")) is not None:
            out["metrics"].append({"id": rid, "name": name, "value": _r(r["value"]), "available": True, "basis": r.get("basis") or "provider", "inputs": r.get("inputs") or {}, "period": r.get("period"),
                                   "formula": "as supplied by the listed-company data (" + str(r.get("basis") or "provider") + ")", "origin": "market"})
        else:
            out["metrics"].append({"id": rid, "name": name, "value": None, "available": False, "basis": "provider", "origin": "market",
                                   "reason": (r or {}).get("reason") or "not provided by the listed-company data"})
    mc, pr = mk.get("marketCap") or {}, mk.get("price") or {}
    out["market"] = {"marketCap": {"value": _f(mc.get("value")), "currency": mc.get("currency"), "asOf": mc.get("asOf"), "source": mc.get("source"), "basis": "provider", "origin": "market"} if mc else {"available": False, "reason": "no market capitalisation in the listed-company data"},
                     "price": {"value": _f(pr.get("value")), "currency": pr.get("currency"), "asOf": pr.get("asOf"), "source": pr.get("source"), "basis": "provider", "origin": "market"} if pr else {"available": False, "reason": "no price in the listed-company data"},
                     "performance": mk.get("performance") or {"available": False, "reason": "no share performance in the listed-company data"}}
    sec = pub.get("sector") or {}
    out["sectorComparison"] = {"sector": sec.get("name"), "comparison": sec["comparison"], "origin": "market", "basis": "provider"} if sec.get("comparison") else {"available": False, "reason": "no sector comparison in the listed-company data"}
    sig = pub.get("signals")
    out["signals"] = {"label": PUBLIC_SIGNAL_LABEL, "readOnly": True, **{k: v for k, v in sig.items()}} if isinstance(sig, dict) and sig else {"available": False, "reason": "no public signals in the listed-company data"}
    return out


# ---------------------------------------------------------------- public API
def compute(datasets: dict, profile: Optional[dict] = None, public: Optional[dict] = None) -> dict:
    profile = profile or {}
    ctype = profile.get("companyType") or "smb"
    row, prev, src, origin, cur = _risk_rows(datasets, public if ctype == "listed" else None)
    cur = cur or profile.get("currency")
    base = {"companyType": ctype, "currency": cur, "modelApplicability": {"table": MODEL_APPLICABILITY}, "basisLegend": {"calculated": "formula on the figures shown under inputs", "estimated": "rests on an assumption or proxy named in the note",
            "provider": "passed through unchanged from the listed-company data"}, "originLegend": ORIGINS,
            "separation": "Internal figures are never mixed into public company data or public signals; listed-company extras come only from the public section."}
    cash = _cash_block(datasets, row, str(row.get("period")) if row else None)
    if row is None:
        out = {**base, "available": bool(cash), "reason": None if cash else "no_financial_statement_figures",
               "message": "No Financial Health figures (and, for a listed company, no official annual statement) are available, so no ratio or distress model is calculated.",
               "models": {}, "metrics": {}, "classification": classify(profile, public if ctype == "listed" else None, None), "cashFlow": cash}
        if ctype == "listed":
            out["listed"] = _listed_block(public)
        return out
    period = str(row.get("period"))
    pub = public if ctype == "listed" else None
    cls = classify(profile, pub, row)
    models = _models(row, prev, cls, {**profile, "companyType": ctype}, pub, period, cur, origin)
    ms = _ratio_set(row, period, cur, origin)
    if prev:
        _with_previous(ms, _ratio_set(prev, str(prev.get("period")), prev.get("currency") or cur, origin))
    groups: dict = {}
    for m in ms.values():
        groups.setdefault(m["group"], []).append(m)
    out = {**base, "available": True, "period": period, "previousPeriod": str(prev.get("period")) if prev else None, "inputSource": src, "origin": origin, "classification": cls,
           "models": models, "metrics": groups, "cashFlow": cash,
           "missingInputs": sorted({k for m in ms.values() if not m["available"] for k in m.get("missing", [])}),
           "notice": "Calculations on the figures shown; screening signals, not predictions and not advice."}
    if ctype == "listed":
        out["listed"] = _listed_block(public)
    out["relationships"] = _relationships(datasets, pub)
    return out


def _relationships(datasets: dict, public: Optional[dict]) -> list:
    """Cross-variable reading (revenue vs cost growth, profit vs cash flow, debt vs investment, ...): relationships between figures, with confirmed / supported /
    hypothesis / missing kept apart. Listed company: its own official annual statements; otherwise the company's own saved rows."""
    from . import crossvar
    try:
        if public is not None and ((public.get("statements") or {}).get("annual")):
            return crossvar.relationships(crossvar.from_statements(public["statements"]["annual"]), source="official annual statements")
        used, _sample = insights.select(datasets)
        return crossvar.relationships(crossvar.from_internal((used.get("risk") or {}).get("rows") or [], (used.get("cashflow") or {}).get("rows") or []),
                                      unit_economics=(used.get("unit_economics") or {}).get("rows"), source="saved data")
    except Exception as exc:                                                           # noqa: BLE001 - additive block, never breaks the ratios
        return [{"id": "cross_variable_error", "status": "cannot_assess", "title": "Cross-variable reading", "statement": f"not available ({type(exc).__name__})", "evidence": [], "basis": "unavailable", "missing": [], "assessment": None}]


def attach(result: dict, datasets: dict, profile: Optional[dict] = None, public: Optional[dict] = None) -> dict:
    """Additive hook for POST /compute/risk: adds ``result["financialIntelligence"]`` and returns ``result``. A failure here never breaks the existing result."""
    try:
        result["financialIntelligence"] = compute(datasets, profile, public)
    except Exception as exc:                                                       # noqa: BLE001 - additive block; report, never raise
        result["financialIntelligence"] = {"available": False, "reason": "calculation_error", "message": f"{type(exc).__name__}"}
    return result
