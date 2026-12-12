"""Validation of one extracted invoice. Returns issues; never repairs or invents a value. status: ok | needs_review | blocked."""
from __future__ import annotations

import re
from decimal import Decimal
from typing import Any, Mapping, Optional

from .money import D, q, s

# Standard VAT rates (percent) by supplier country. Sample reference data: the tenant's own VAT-code table is authoritative.
VAT_RATES = {"NO": {25, 15, 12, 0}, "SE": {25, 12, 6, 0}, "DK": {25, 0}, "DE": {19, 7, 0}, "FI": {25.5, 10, 0}, "GB": {20, 5, 0}}
# Rates that apply only in a period: (rate, from, to), ISO dates, inclusive, None = open. Law goes by the DELIVERY date; the invoice date is used.
FI_SOURCE = "https://vero.fi/en/businesses-and-corporations/taxes-and-charges/vat/rates-of-vat/the-changes-to-VAT-rates/"
SE_SOURCE = "https://www.riksdagen.se/en/news/articles/2026/feb/25/temporarily-reduced-vat-on-food_cmsd274f5ec-c794-4c1f-8eaf-7811a27dfcb5en/"
DATED_RATES = {"FI": ((14, None, "2025-12-31"), (13.5, "2026-01-01", None))}
# Swedish FOOD only. 6% (books, transport) and 12% (restaurant service) stay valid for other supplies, so these never reject a rate.
FOOD_RATES = {"SE": ((12, None, "2026-03-31"), (6, "2026-04-01", "2027-12-31"), (12, "2028-01-01", None))}


def _in_period(date: Optional[str], start: Optional[str], end: Optional[str]) -> bool:
    return date is None or ((start is None or date >= start) and (end is None or date <= end))


def rates_for(country: str, date: Optional[str]) -> Optional[set]:
    """Accepted rates for a supplier country on a date; None when there is no table for the country."""
    base = VAT_RATES.get(country)
    return None if base is None else base | {r for r, a, b in DATED_RATES.get(country, ()) if _in_period(date, a, b)}


def food_rate(country: str, date: str) -> Optional[float]:
    return next((r for r, a, b in FOOD_RATES.get(country, ()) if _in_period(date, a, b)), None)


REQUIRED = ("invoiceId", "issueDate", "currency", "supplier.name", "totals.gross")
TOL = Decimal("0.02")


def _get(d, path):
    for p in path.split("."):
        d = d.get(p) if isinstance(d, dict) else None
        if d is None:
            return None
    return d


def issue(severity: str, code: str, message: str, field: Optional[str] = None) -> dict:
    return {"severity": severity, "code": code, "field": field, "message": message}


def no_org_valid(org: str) -> bool:
    """Norwegian organisation number: 9 digits, modulus-11 check digit (weights 3,2,7,6,5,4,3,2)."""
    if not re.fullmatch(r"\d{9}", org or ""):
        return False
    total = sum(int(c) * w for c, w in zip(org[:8], (3, 2, 7, 6, 5, 4, 3, 2)))
    rem = 11 - total % 11
    check = 0 if rem == 11 else rem
    return check != 10 and check == int(org[8])


def _vat_checks(inv: Mapping[str, Any], jurisdiction: str) -> list[dict]:
    """Can these amounts and this VAT exist at all? A balanced journal entry says nothing about that."""
    out: list[dict] = []
    net, vat, gross = (D(_get(inv, "totals.net")), D(_get(inv, "totals.vat")), D(_get(inv, "totals.gross")))
    lines = inv.get("lines") or []
    country = (_get(inv, "supplier.country") or "").upper() or None
    breakdown_rates = [D(b.get("rate")) for b in inv.get("vatBreakdown") or []]
    printed = D(inv.get("vatRate"))
    if not lines and net is None:
        out.append(issue("error", "missing_field", "totals.net is missing in the document; it was not guessed", "totals.net"))
    if vat is None and None not in (net, gross) and abs(net - gross) > TOL:
        out.append(issue("error", "missing_field", "totals.vat is missing although net and gross differ; it was not guessed", "totals.vat"))
    charged = vat is not None and vat != 0
    if charged and not country:
        out.append(issue("error", "missing_field", "supplier.country is missing: VAT treatment cannot be determined without it", "supplier.country"))
    date = inv.get("deliveryDate") or inv.get("issueDate")
    rates = rates_for(country or jurisdiction, date)
    for r in [r for r in ([printed] if printed is not None else []) + breakdown_rates if r is not None]:
        if rates is not None and float(r) not in rates:
            out.append(issue("error", "vat_rate_unsupported", f"{r}% is not a supported {country or jurisdiction} VAT rate ({sorted(rates)})", "totals.vat"))
    if charged and gross is not None and abs(vat) >= abs(gross):
        out.append(issue("error", "vat_impossible", f"VAT cannot equal or exceed gross (VAT {s(vat)}, gross {s(gross)})", "totals.vat"))
    elif charged and gross is not None:
        top = Decimal(str(max(rates or rates_for(jurisdiction, date))))
        base = gross - vat if net is None else net
        if abs(vat) > abs(base) * top / 100 + TOL or abs(vat) > abs(gross) * top / (100 + top) + TOL:
            out.append(issue("error", "vat_impossible", f"VAT {s(vat)} is impossible for a gross amount of {s(gross)}" + (f" and net {s(net)}" if net is not None else "")
                             + f": no supported rate is above {top}%", "totals.vat"))
    if printed is not None and None not in (net, vat) and not breakdown_rates and abs(q(net * printed / 100) - vat) > TOL:
        out.append(issue("error", "vat_vs_rate", f"the document prints {inv['vatRate']}% but VAT {s(vat)} is not that share of net {s(net)} (expected {s(net * printed / 100)})", "totals.vat"))
    if charged and country and country != jurisdiction:
        out.append(issue("error", "vat_treatment_undetermined", f"supplier country {country}: its VAT is not {jurisdiction} input VAT and the treatment is not determined; "
                         "an accountant must handle this document", "supplier.country"))
    return out


def validate(inv: Mapping[str, Any], *, differences: list, known: Optional[Mapping[str, Any]] = None, periods: Optional[Mapping[str, str]] = None,
             accounts: Optional[Mapping[str, Any]] = None, vat_codes: Optional[Mapping[str, Any]] = None, jurisdiction: str = "NO") -> dict:
    """known: {'duplicates': [doc ids], 'supplierNames': [names seen for this org]}; periods: {'2026-11': 'closed'}; accounts/vat_codes: the tenant chart."""
    known, periods = known or {}, periods or {}
    out: list[dict] = []
    for f in REQUIRED:
        if _get(inv, f) in (None, ""):
            out.append(issue("error", "missing_field", f"{f} is missing in the document; it was not guessed", f))
    for d in differences:
        out.append(issue("warn", "source_mismatch", f"{d['field']}: {d['kept']['source']} says {d['kept']['value']}, {d['other']['source']} says "
                         f"{d['other']['value']} (the {d['kept']['source']} value is used)", d["field"]))
    net, vat, gross = (D(_get(inv, "totals.net")), D(_get(inv, "totals.vat")), D(_get(inv, "totals.gross")))
    lines = inv.get("lines") or []
    out += _vat_checks(inv, jurisdiction)
    if lines:
        nets = [D(ln.get("net")) for ln in lines]
        if any(n is None for n in nets):
            out.append(issue("warn", "line_without_amount", "a line has no net amount", "lines"))
        elif net is not None and abs(sum(nets) - net) > TOL:
            out.append(issue("error", "lines_vs_net", f"lines sum to {s(sum(nets))} but the document net is {s(net)}", "totals.net"))
    elif net is not None:
        out.append(issue("warn", "no_lines", "no line items were read (text/QR sources carry totals only); account choice needs the user", "lines"))
    if None not in (net, vat, gross) and abs(net + vat - gross) > TOL:
        out.append(issue("error", "net_plus_vat_vs_gross", f"net {s(net)} + VAT {s(vat)} = {s(net + vat)} but gross is {s(gross)}", "totals.gross"))
    for b in inv.get("vatBreakdown") or []:
        t, v, r = D(b.get("taxable")), D(b.get("vat")), D(b.get("rate"))
        if None not in (t, v, r) and abs(q(t * r / 100) - v) > TOL:
            out.append(issue("error", "vat_vs_rate", f"VAT {s(v)} on {s(t)} is not {r}% (expected {s(t * r / 100)})", "vatBreakdown"))
    if inv.get("vatBreakdown") and vat is not None:
        tot = sum((D(b.get("vat")) or Decimal(0)) for b in inv["vatBreakdown"])
        if abs(tot - vat) > TOL:
            out.append(issue("error", "vat_breakdown_vs_total", f"VAT breakdown sums to {s(tot)} but the total VAT is {s(vat)}", "totals.vat"))
    country = (_get(inv, "supplier.country") or "").upper() or None
    rates = rates_for(country or "", inv.get("deliveryDate") or inv.get("issueDate"))
    date = inv.get("deliveryDate") or inv.get("issueDate")
    if date and country in FOOD_RATES:                                # a reminder, not a judgement: the goods are not known to be food
        used = {float(r) for r in [D(inv.get("vatRate"))] + [D(b.get("rate")) for b in inv.get("vatBreakdown") or []] if r is not None}
        expected = food_rate(country, date)
        other = 6 if expected == 12 else 12
        if other in used:
            out.append(issue("warn", "vat_rate_food_period", f"{other}% on an invoice dated {date}: food was at {expected}% then; confirm what was bought", "totals.vat"))
    for b in inv.get("vatBreakdown") or []:
        r = D(b.get("rate"))
        if r is None:
            continue
        if rates is None:
            out.append(issue("info", "vat_rules_unknown_country", f"no standard-rate table for supplier country {country or 'unknown'}; VAT rate {r}% not checked", "vatBreakdown"))
        elif float(r) not in rates:
            out.append(issue("warn", "vat_rate_unusual", f"{r}% is not a standard {country} VAT rate ({sorted(rates)})", "vatBreakdown"))
        if vat_codes is not None:
            from .journal import select_vat_code
            sel = select_vat_code(r, vat_codes, "input", b.get("category"))
            if sel["status"] == "none":
                out.append(issue("warn", "vat_code_missing", f"the tenant has no input VAT code for {r}%", "vatBreakdown"))
            elif sel["status"] == "ambiguous":
                out.append(issue("warn", "vat_code_ambiguous", sel["why"], "vatBreakdown"))
    org = _get(inv, "supplier.orgNumber")
    if org is None:
        out.append(issue("warn", "supplier_unverified", "no organisation number: supplier identity cannot be verified", "supplier.orgNumber"))
    elif country in (None, "NO") and not no_org_valid(org):
        out.append(issue("error" if country == "NO" else "warn", "org_number_invalid", f"{org} fails the Norwegian modulus-11 check", "supplier.orgNumber"))
    vat_no = _get(inv, "supplier.vatNumber")
    if org and vat_no and re.fullmatch(r"NO\d{9}MVA", vat_no.replace(" ", "")) and org not in vat_no:
        out.append(issue("error", "vat_number_mismatch", f"VAT number {vat_no} does not contain organisation number {org}", "supplier.vatNumber"))
    names = {re.sub(r"[^a-z0-9]", "", n.lower()) for n in known.get("supplierNames", [])}
    nm = _get(inv, "supplier.name")
    if nm and names and re.sub(r"[^a-z0-9]", "", nm.lower()) not in names:
        out.append(issue("warn", "supplier_name_changed", f"this organisation number was earlier booked under a different name ({sorted(known['supplierNames'])})", "supplier.name"))
    if known.get("duplicates"):
        out.append(issue("error", "duplicate", f"same supplier and invoice number (or identical content) already registered: {known['duplicates']}", "invoiceId"))
    if known.get("possibleDuplicates"):
        out.append(issue("warn", "possible_duplicate", f"same supplier, date and gross amount as {known['possibleDuplicates']}", "invoiceId"))
    date = _get(inv, "issueDate")
    if date and re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        st = periods.get(date[:7])
        if st == "closed":
            out.append(issue("error", "period_closed", f"accounting period {date[:7]} is closed", "issueDate"))
    elif date:
        out.append(issue("error", "date_format", f"issue date '{date}' is not YYYY-MM-DD", "issueDate"))
    due, issued = _get(inv, "dueDate"), date
    if due and issued and re.fullmatch(r"\d{4}-\d{2}-\d{2}", due) and due < issued:
        out.append(issue("warn", "due_before_issue", "due date is before the issue date", "dueDate"))
    status = "blocked" if any(i["severity"] == "error" for i in out) else "needs_review" if any(i["severity"] == "warn" for i in out) else "ok"
    return {"status": status, "issues": out}
