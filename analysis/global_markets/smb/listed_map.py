"""Mapping of official public financial statements to My Company (SMB) module fields. Pure functions, no I/O, no network, no store access.

Two jobs:

1. ``items`` - the vocabulary of statement items shown for a listed company (``ITEMS``), where each one comes from in
   (a) the stored BIAP fundamentals snapshot (``SNAPSHOT_FIELDS``; ESEF / OAM, UK NSM, Nordic, Companies House ... all normalised by the existing
   providers) and (b) the raw SEC EDGAR companyfacts of US filers (``US_TAGS``; multi-year annual series and 10-Q quarters).
2. ``populate`` - the EXACT, documented mapping of annual items into the module datasets (``RISK_MAP``, ``KPI_MAP``, ``CASHFLOW_MAP``). A row is only
   written when every REQUIRED field of the module is disclosed; a missing item is never replaced by zero, never derived and never taken from another
   year. Items that no public statement discloses (customers, CAC, retention, marketing, pricing, VOC ...) have NO mapping at all.

Item basis: ``official`` = a tagged value of the filing; ``calculated`` = produced by the BIAP provider or by this module from official values of the SAME
period (EBITDA, free cash flow, debt = current + non-current parts, US total liabilities = total assets - total equity when the filing omits the Liabilities
tag); the basis travels with every item in ``itemBasis`` and is listed per populated dataset under ``official.calculatedFields``.
"""
from __future__ import annotations

from datetime import date
from typing import Any, Optional

MAPPING_VERSION = "listed-map-1"

# item key -> (label, kind)   kind: money | per_share | count
ITEMS: dict[str, tuple[str, str]] = {
    "revenue": ("Revenue", "money"),
    "costs_and_expenses": ("Total costs and expenses (as disclosed)", "money"),
    "gross_profit": ("Gross profit", "money"),
    "operating_income": ("Operating income (EBIT)", "money"),
    "depreciation_amortization": ("Depreciation and amortisation", "money"),
    "ebitda": ("EBITDA", "money"),
    "interest_expense": ("Interest expense", "money"),
    "net_income": ("Net income", "money"),
    "eps": ("Earnings per share (reported)", "per_share"),
    "dividend_per_share": ("Dividend per share", "per_share"),
    "total_assets": ("Total assets", "money"),
    "current_assets": ("Current assets", "money"),
    "cash_and_equivalents": ("Cash and cash equivalents", "money"),
    "total_liabilities": ("Total liabilities", "money"),
    "current_liabilities": ("Current liabilities", "money"),
    "total_debt": ("Total debt", "money"),
    "retained_earnings": ("Retained earnings", "money"),
    "total_equity": ("Total equity", "money"),
    "operating_cash_flow": ("Operating cash flow", "money"),
    "investing_cash_flow": ("Investing cash flow", "money"),
    "financing_cash_flow": ("Financing cash flow", "money"),
    "capex": ("Capital expenditure", "money"),
    "free_cash_flow": ("Free cash flow", "money"),
    "shares_outstanding": ("Shares outstanding", "count"),
}

# Stored BIAP fundamentals snapshot (fundamentals/<C>/<X>/<T>-<key>/{latest,history/*}.json) -> item key. ``fundamentals`` block unless noted.
SNAPSHOT_FIELDS: dict[str, str] = {
    "revenue": "revenue", "gross_profit": "gross_profit", "operating_income": "operating_income", "ebitda": "ebitda", "net_income": "net_income",
    "eps": "eps", "dividend_per_share": "dividend_per_share", "total_assets": "total_assets", "current_assets": "current_assets",
    "cash_and_equivalents": "cash_and_equivalents", "total_liabilities": "total_liabilities", "current_liabilities": "current_liabilities",
    "total_debt": "total_debt", "retained_earnings": "retained_earnings", "total_equity": "total_equity", "operating_cash_flow": "operating_cash_flow",
    "free_cash_flow": "free_cash_flow", "interest_expense": "interest_expense", "shares_outstanding": "shares_outstanding",
}
# raw_provider_fields.oam_credit_extraction.<key> -> item key (ESEF filers only; None when not tagged)
SNAPSHOT_EXTRACTION_FIELDS: dict[str, str] = {"depreciation_amortisation": "depreciation_amortization", "capex": "capex"}
# items that BIAP derives from official values (not tagged one-to-one in the filing)
SNAPSHOT_CALCULATED = frozenset({"ebitda", "free_cash_flow"})

# SEC us-gaap companyfacts: item -> (flow|instant, tags in priority order). Per period the first tag that has a value is used.
US_TAGS: dict[str, tuple[str, tuple[str, ...]]] = {
    "revenue": ("flow", ("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet", "RevenueFromContractWithCustomerIncludingAssessedTax")),
    "costs_and_expenses": ("flow", ("CostsAndExpenses",)),
    "gross_profit": ("flow", ("GrossProfit",)),
    "operating_income": ("flow", ("OperatingIncomeLoss",)),
    "depreciation_amortization": ("flow", ("DepreciationDepletionAndAmortization", "DepreciationAndAmortization", "DepreciationAmortizationAndAccretionNet")),
    "interest_expense": ("flow", ("InterestExpenseNonOperating", "InterestExpenseNonoperating", "InterestExpenseDebt", "InterestExpense")),
    "net_income": ("flow", ("NetIncomeLoss", "ProfitLoss")),
    "eps": ("flow", ("EarningsPerShareDiluted", "EarningsPerShareBasic")),
    "dividend_per_share": ("flow", ("CommonStockDividendsPerShareDeclared", "CommonStockDividendsPerShareCashPaid")),
    "total_assets": ("instant", ("Assets",)),
    "current_assets": ("instant", ("AssetsCurrent",)),
    "cash_and_equivalents": ("instant", ("CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents")),
    "total_liabilities": ("instant", ("Liabilities",)),
    "current_liabilities": ("instant", ("LiabilitiesCurrent",)),
    "retained_earnings": ("instant", ("RetainedEarningsAccumulatedDeficit",)),
    "total_equity": ("instant", ("StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", "StockholdersEquity")),   # same choice rule as sec_edgar._consistent_equity
    "operating_cash_flow": ("flow", ("NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations")),
    "investing_cash_flow": ("flow", ("NetCashProvidedByUsedInInvestingActivities", "NetCashProvidedByUsedInInvestingActivitiesContinuingOperations")),
    "financing_cash_flow": ("flow", ("NetCashProvidedByUsedInFinancingActivities", "NetCashProvidedByUsedInFinancingActivitiesContinuingOperations")),
    "capex": ("flow", ("PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsForAdditionsToPropertyPlantAndEquipment")),
    "shares_outstanding": ("instant", ("CommonStockSharesOutstanding",)),
}
US_DEBT_TOTAL = ("LongTermDebtAndFinanceLeaseObligations", "LongTermDebt")                                                    # one tag holds the total
US_DEBT_PARTS = (("LongTermDebtAndFinanceLeaseObligationsCurrent", "LongTermDebtCurrent"),
                 ("LongTermDebtAndFinanceLeaseObligationsNoncurrent", "LongTermDebtNoncurrent"))                           # else current + noncurrent
US_QUARTER_ITEMS = ("revenue", "gross_profit", "operating_income", "net_income", "eps", "total_assets", "current_assets", "cash_and_equivalents",
                    "total_liabilities", "current_liabilities", "total_equity")      # 10-Q cash-flow lines are year-to-date, so quarterly cash flow is not offered
ANNUAL_DAYS = (340, 390)
QUARTER_DAYS = (70, 110)


def _day(value: Any) -> Optional[date]:
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _num(value: Any) -> Optional[float]:
    if value is None or isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    f = float(value)
    return f if f == f and f not in (float("inf"), float("-inf")) else None


def fiscal_year_label(period_end: str) -> Optional[str]:
    """Fiscal-year label of an annual statement = the calendar year in which the fiscal year ENDS (period ``2026-09-30`` -> ``2026``)."""
    d = _day(period_end)
    return None if d is None else f"{d.year:04d}"


# ---------------------------------------------------------------------------------------------------------------- SEC companyfacts
def _duration_ok(row: dict, window: tuple, flow: bool) -> bool:
    if not flow:
        return True
    start, end = _day(row.get("start")), _day(row.get("end"))
    return bool(start and end and window[0] <= (end - start).days <= window[1])


def _series(gaap: dict, tags: tuple, *, flow: bool, window: tuple, rows_fn) -> dict:
    """{period_end: row} for the first tag (in priority order) that has a value for that period. ``rows_fn`` is SECEdgarFundamentalsProvider._annual_rows
    (annual forms) or a quarterly reader; the newest filing wins for a period (restatements replace the original)."""
    out: dict[str, dict] = {}
    for tag in tags:
        concept = gaap.get(tag)
        if not isinstance(concept, dict):
            continue
        for row in rows_fn(concept):
            end = str(row.get("end") or "")
            if not end or end in out or _num(row.get("val")) is None:
                continue
            if not _duration_ok(row, window, flow):
                continue
            out[end] = row
    return out


def _quarter_rows(concept: dict) -> list:
    """10-Q facts of the filing's OWN quarter only: a 10-Q also carries comparatives (prior year-end balance sheet, prior-year quarter) with the same
    ``fp``; they are dropped by keeping, per accession, only the facts that end on the latest date of that accession."""
    rows = []
    units = concept.get("units") if isinstance(concept, dict) else None
    for unit, entries in (units or {}).items():
        for r in entries if isinstance(entries, list) else []:
            if isinstance(r, dict) and str(r.get("form") or "").upper() in ("10-Q", "10-Q/A") and r.get("fp") in ("Q1", "Q2", "Q3"):
                rows.append({**r, "_unit": str(unit)})
    latest: dict = {}
    for r in rows:
        key = r.get("accn")
        if str(r.get("end") or "") > latest.get(key, ""):
            latest[key] = str(r.get("end") or "")
    rows = [r for r in rows if str(r.get("end") or "") == latest.get(r.get("accn"))]
    rows.sort(key=lambda r: (str(r.get("end") or ""), str(r.get("filed") or "")), reverse=True)
    return rows


def _currency_of(rows: list) -> Optional[str]:
    for r in rows:
        code = str(r.get("_unit") or "").upper().split("/")[0]
        if len(code) == 3 and code.isalpha() and code not in ("PURE",):
            return code
    return None


def _equity_choice(including: Optional[dict], parent: Optional[dict], assets: Optional[float], liabilities: Optional[float]) -> Optional[dict]:
    """Total equity of one period: the NCI-inclusive total is preferred; when both exist and differ, the one that satisfies assets = liabilities + equity
    (within 2 %) wins; without liabilities a negative NCI-inclusive total never overrides a positive parent total. Same rule as the BIAP SEC provider."""
    if including is None or parent is None:
        return including or parent
    inc, par = float(including["val"]), float(parent["val"])
    if inc == par:
        return including
    if assets and liabilities is not None:
        ties = lambda e: abs(assets - (liabilities + e)) <= 0.02 * abs(assets)            # noqa: E731
        return parent if (not ties(inc) and ties(par)) else including
    return parent if inc < 0 < par else including


def us_statements(payload: dict, annual_rows_fn, *, max_years: int = 12, max_quarters: int = 12) -> dict:
    """Annual and quarterly statements from a raw SEC companyfacts payload -> {annual:[...], quarterly:[...], notes:[...]}.

    ``annual_rows_fn`` is the existing ``SECEdgarFundamentalsProvider._annual_rows`` (10-K / 20-F / 40-F fiscal-year facts), so the form filter is the same
    one the BIAP provider uses. Flow items are accepted only when the fact spans a full year (340-390 days) so a fourth-quarter column inside a 10-K can
    never be read as the annual figure.
    """
    facts = payload.get("facts") if isinstance(payload, dict) else None
    gaap = facts.get("us-gaap") if isinstance(facts, dict) else None
    if not isinstance(gaap, dict) or not gaap:
        return {"annual": [], "quarterly": [], "notes": ["SEC companyfacts holds no us-gaap statements for this issuer"]}
    notes: list[str] = []

    def collect(kind: str):
        per: dict[str, dict] = {}                      # period_end -> {"items":{}, "basis":{}, "rows":{}}
        for item, (shape, tags) in US_TAGS.items():
            if kind == "quarter" and item not in US_QUARTER_ITEMS:
                continue
            if kind == "annual" and item == "total_equity":
                continue                                                                  # chosen below (needs assets and liabilities)
            flow = shape == "flow"
            if kind == "annual":
                ser = _series(gaap, tags, flow=flow, window=ANNUAL_DAYS, rows_fn=annual_rows_fn)
            else:
                ser = _series(gaap, tags, flow=flow, window=QUARTER_DAYS, rows_fn=_quarter_rows)
            for end, row in ser.items():
                slot = per.setdefault(end, {"items": {}, "basis": {}, "rows": {}})
                slot["items"][item] = float(row["val"])
                slot["basis"][item] = "official"
                slot["rows"][item] = row
        if kind == "annual":                                                          # total equity: the NCI-inclusive total unless the balance-sheet identity says the parent figure
            inc = _series(gaap, (US_TAGS["total_equity"][1][0],), flow=False, window=ANNUAL_DAYS, rows_fn=annual_rows_fn)
            par = _series(gaap, (US_TAGS["total_equity"][1][1],), flow=False, window=ANNUAL_DAYS, rows_fn=annual_rows_fn)
            for end in set(inc) | set(par):
                slot = per.setdefault(end, {"items": {}, "basis": {}, "rows": {}})
                a, liab = slot["items"].get("total_assets"), slot["items"].get("total_liabilities")
                pick = _equity_choice(inc.get(end), par.get(end), a, liab)
                if pick is not None:
                    slot["items"]["total_equity"], slot["basis"]["total_equity"], slot["rows"]["total_equity"] = float(pick["val"]), "official", pick
        if kind == "annual":                                                          # total debt: one total tag, else current + noncurrent (calculated)
            total = _series(gaap, US_DEBT_TOTAL, flow=False, window=ANNUAL_DAYS, rows_fn=annual_rows_fn)
            cur = _series(gaap, US_DEBT_PARTS[0], flow=False, window=ANNUAL_DAYS, rows_fn=annual_rows_fn)
            non = _series(gaap, US_DEBT_PARTS[1], flow=False, window=ANNUAL_DAYS, rows_fn=annual_rows_fn)
            for end in set(total) | (set(cur) & set(non)):
                slot = per.setdefault(end, {"items": {}, "basis": {}, "rows": {}})
                if end in total:
                    slot["items"]["total_debt"], slot["basis"]["total_debt"], slot["rows"]["total_debt"] = float(total[end]["val"]), "official", total[end]
                else:
                    slot["items"]["total_debt"] = float(cur[end]["val"]) + float(non[end]["val"])
                    slot["basis"]["total_debt"], slot["rows"]["total_debt"] = "calculated", cur[end]
        return per

    out = {"annual": [], "quarterly": [], "notes": notes}
    annual = collect("annual")
    core = ("revenue", "net_income", "total_assets")
    for end in sorted(annual, reverse=True):
        slot = annual[end]
        if not any(k in slot["items"] for k in core):
            continue                                                                    # a date that only carries stray facts is not a statement
        anchor = next((slot["rows"][k] for k in core if k in slot["rows"]), next(iter(slot["rows"].values())))
        items, basis = dict(slot["items"]), dict(slot["basis"])
        if "total_liabilities" not in items and "total_assets" in items and "total_equity" in items and items["total_assets"] >= items["total_equity"]:
            # the SEC companyfacts often omit the Liabilities tag: assets - consolidated equity, the same derivation the BIAP SEC provider applies (labelled calculated)
            items["total_liabilities"], basis["total_liabilities"] = items["total_assets"] - items["total_equity"], "calculated"
        if "operating_cash_flow" in items and "capex" in items:
            items["free_cash_flow"], basis["free_cash_flow"] = items["operating_cash_flow"] - abs(items["capex"]), "calculated"
        if "operating_income" in items and "depreciation_amortization" in items and items["depreciation_amortization"] >= 0:
            items["ebitda"], basis["ebitda"] = items["operating_income"] + items["depreciation_amortization"], "calculated"
        out["annual"].append({"period": end, "fiscalYear": fiscal_year_label(end), "currency": _currency_of(list(slot["rows"].values())),
                              "items": items, "itemBasis": basis, "form": anchor.get("form"), "filed": anchor.get("filed"), "accession": anchor.get("accn")})
        if len(out["annual"]) >= max_years:
            break
    quarters = collect("quarter")
    for end in sorted(quarters, reverse=True):
        slot = quarters[end]
        if not any(k in slot["items"] for k in ("revenue", "net_income", "total_assets")):
            continue
        anchor = next(iter(slot["rows"].values()))
        out["quarterly"].append({"period": end, "fiscalYear": fiscal_year_label(end), "fiscalPeriod": anchor.get("fp"), "currency": _currency_of(list(slot["rows"].values())),
                                 "items": dict(slot["items"]), "itemBasis": dict(slot["basis"]), "form": anchor.get("form"), "filed": anchor.get("filed"),
                                 "accession": anchor.get("accn")})
        if len(out["quarterly"]) >= max_quarters:
            break
    if out["quarterly"]:
        notes.append("Quarters are the 10-Q periods Q1-Q3; the fourth quarter is inside the annual statement and is not reported separately. "
                     "10-Q cash-flow statements are year-to-date, so quarterly cash flow is not shown.")
    return out


# ---------------------------------------------------------------------------------------------------------------- snapshot -> items
def snapshot_items(snapshot: dict) -> tuple[dict, dict]:
    """(items, itemBasis) of one stored fundamentals snapshot. Only non-null numbers are taken; nothing is derived here."""
    fu = snapshot.get("fundamentals") if isinstance(snapshot.get("fundamentals"), dict) else {}
    items: dict[str, float] = {}
    basis: dict[str, str] = {}
    for src, item in SNAPSHOT_FIELDS.items():
        v = _num(fu.get(src))
        if v is not None:
            items[item] = v
            basis[item] = "calculated" if item in SNAPSHOT_CALCULATED else "official"
    raw = snapshot.get("raw_provider_fields") if isinstance(snapshot.get("raw_provider_fields"), dict) else {}
    ext = raw.get("oam_credit_extraction") if isinstance(raw.get("oam_credit_extraction"), dict) else {}
    for src, item in SNAPSHOT_EXTRACTION_FIELDS.items():
        v = _num(ext.get(src))
        if v is not None and item not in items:
            items[item] = abs(v) if item == "capex" else v
            basis[item] = "official"
    return items, basis


def has_income_statement(items: dict) -> bool:
    return any(k in items for k in ("revenue", "net_income", "operating_income"))


# ---------------------------------------------------------------------------------------------------------------- populate mapping
# module field -> statement item key. ``required`` fields must ALL be present for a row to be written.
RISK_MAP: dict[str, str] = {
    "current_assets": "current_assets", "current_liabilities": "current_liabilities", "retained_earnings": "retained_earnings",
    "operating_income": "operating_income", "total_assets": "total_assets", "total_liabilities": "total_liabilities", "total_equity": "total_equity",
    "revenue": "revenue", "gross_profit": "gross_profit", "net_income": "net_income", "interest_expense": "interest_expense", "cash": "cash_and_equivalents",
    "depreciation_amortization": "depreciation_amortization", "total_debt": "total_debt",
}
# risk fields that no public statement discloses in a form this mapping may copy: left empty, never estimated
RISK_NOT_MAPPED = {"inventory": "inventory is not part of the normalised statement items", "debt_service": "yearly debt service is not disclosed as one figure",
                   "market_value_equity": "market value is market data, not a statement item (added only with includeMarketValue, latest year, labelled)"}
KPI_MAP: dict[str, str] = {"revenue": "revenue", "costs": "costs_and_expenses"}
KPI_NOT_MAPPED = {"customers": "customer counts are internal metrics", "target_revenue": "targets are internal management figures"}
CASHFLOW_MAP: dict[str, str] = {"operating_cf": "operating_cash_flow", "investing_cf": "investing_cash_flow", "financing_cf": "financing_cash_flow",
                                "closing_cash": "cash_and_equivalents"}
CASHFLOW_NOT_MAPPED = {"opening_cash": "not disclosed as a separate item; it is not derived from the previous year", "cash_inflows": "gross inflows are not disclosed in the normalised items",
                       "cash_outflows": "gross outflows are not disclosed in the normalised items"}
NEVER_POPULATED = ("pricing", "unit_economics", "campaign", "governance", "journey", "voc", "behavior")
NEVER_REASON = "internal management metrics are not disclosed in public statements and are never filled from public data"
POPULATE_MODULES = ("risk", "kpi", "cashflow")


def rows_for(module: str, annual: list, columns: dict, currency: str) -> tuple[list, list]:
    """(rows, skipped) for ``module`` from official annual statements (newest first). ``columns`` = {field name: required} of the module in fields.py;
    only mapped fields that exist there are written. ``skipped`` = [{"period", "reason"}]."""
    mapping = {"risk": RISK_MAP, "kpi": KPI_MAP, "cashflow": CASHFLOW_MAP}[module]
    rows, skipped, seen = [], [], set()
    for st in annual:
        label = st.get("fiscalYear") or fiscal_year_label(st.get("period", ""))
        items = st.get("items") or {}
        if not label or label in seen:
            if label in seen:
                skipped.append({"period": st.get("period"), "reason": f"another statement already represents fiscal year {label}"})
            continue
        row: dict[str, Any] = {"period": label}
        if "currency" in columns:
            row["currency"] = currency
        for field, item in mapping.items():
            if field in columns and item in items and _num(items[item]) is not None:
                row[field] = float(items[item])
        required = [f for f, req in columns.items() if req and f not in ("period", "currency")]
        missing = [f for f in required if f not in row]
        if module == "cashflow":
            if not any(f in row for f in ("operating_cf", "investing_cf", "financing_cf", "closing_cash")):
                missing = ["any cash-flow figure"]
            elif "closing_cash" not in row:
                missing = ["closing_cash (cash and equivalents not disclosed)"]
            else:
                missing = []
        if missing:
            skipped.append({"period": st.get("period"), "reason": "not disclosed: " + ", ".join(missing)})
            continue
        seen.add(label)
        rows.append(row)
    return rows, skipped


def describe() -> dict:
    """The mapping as data (used by the docs and by GET /listed/mapping-style checks in tests)."""
    return {"version": MAPPING_VERSION, "risk": {"map": RISK_MAP, "notMapped": RISK_NOT_MAPPED}, "kpi": {"map": KPI_MAP, "notMapped": KPI_NOT_MAPPED},
            "cashflow": {"map": CASHFLOW_MAP, "notMapped": CASHFLOW_NOT_MAPPED}, "neverPopulated": {m: NEVER_REASON for m in NEVER_POPULATED},
            "snapshotFields": SNAPSHOT_FIELDS, "usTags": {k: list(v[1]) for k, v in US_TAGS.items()}}
