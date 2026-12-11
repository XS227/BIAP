"""Journal-entry proposal for one validated purchase document. Balanced by construction in Decimal; every line carries its reasoning.

Never invents an account: a line whose expense account cannot be derived from the tenant chart stays account=None ('needs account')
and the entry cannot be approved until the user chooses one."""
from __future__ import annotations

import re
from decimal import Decimal
from typing import Any, Mapping, Optional

from .money import D, q, s


def _classify(text: str, accounts: Mapping[str, Any]) -> tuple[Optional[str], str]:
    t = (text or "").lower()
    hits = [(code, kw) for code, a in accounts.items() if a.get("type") == "expense" for kw in a.get("keywords", []) if kw and kw in t]
    codes = {c for c, _ in hits}
    if len(codes) == 1:
        code, kw = hits[0]
        return code, f"description contains '{kw}' -> {code} {accounts[code]['name']} (keyword rule of the tenant chart)"
    if len(codes) > 1:
        return None, f"description matches several accounts ({', '.join(sorted(codes))}); the user must choose"
    return None, "no keyword of the tenant chart matches the description; the user must choose the expense account"


def _vat_code_for(rate: Optional[Decimal], vat_codes: Mapping[str, Any]) -> Optional[str]:
    if rate is None:
        return None
    for code, v in vat_codes.items():
        if D(v.get("rate")) == rate:
            return code
    return None


def propose(inv: Mapping[str, Any], chart: Mapping[str, Any], *, period: Optional[str] = None) -> dict:
    acc, vcodes = chart["accounts"], chart.get("vatCodes", {})
    credit = inv.get("documentType") == "credit_note"
    date = inv.get("issueDate")
    period = period or (date[:7] if date and re.fullmatch(r"\d{4}-\d{2}-\d{2}", date) else None)
    out: list[dict] = []
    problems: list[str] = []
    net_lines = inv.get("lines") or []
    breakdown = inv.get("vatBreakdown") or []
    gross = D((inv.get("totals") or {}).get("gross"))
    if gross is None:
        return {"status": "cannot_propose", "reason": "gross amount missing: no entry proposed", "lines": [], "period": period}

    def side(amount: Decimal, debit_normal: bool):
        d = debit_normal != credit
        return ("debit", amount) if d else ("credit", amount)

    # expense lines: one per document line, else a single line for the whole net (account must come from the user)
    if net_lines:
        for ln in net_lines:
            n = D(ln.get("net"))
            if n is None:
                problems.append(f"line {ln.get('id')}: no net amount")
                continue
            code, why = _classify(ln.get("description") or "", acc)
            vc = _vat_code_for(D(ln.get("vatRate")), vcodes)
            sd, amt = side(abs(n), n >= 0)
            out.append({"side": sd, "account": code, "amount": s(amt), "vatCode": vc, "text": ln.get("description"), "reasoning": why +
                        (f"; VAT code {vc} from rate {ln.get('vatRate')}%" if vc else "; no VAT code found for this rate in the tenant table"), "kind": "expense"})
    else:
        net = D((inv.get("totals") or {}).get("net"))
        if net is not None:
            sd, amt = side(abs(net), net >= 0)
            out.append({"side": sd, "account": None, "amount": s(amt), "vatCode": None, "text": "document net (no line items)",
                        "reasoning": "no line items in the source, so no account can be derived; the user must choose", "kind": "expense"})
    # input VAT per rate bucket
    for b in breakdown:
        v = D(b.get("vat"))
        if v is None or v == 0:
            continue
        code = _vat_code_for(D(b.get("rate")), vcodes)
        vat_acc = vcodes.get(code, {}).get("account") if code else None
        sd, amt = side(abs(v), v >= 0)
        out.append({"side": sd, "account": vat_acc, "amount": s(amt), "vatCode": code, "text": f"input VAT {b.get('rate')}%",
                    "reasoning": f"VAT {s(v)} at {b.get('rate')}% on {b.get('taxable')}; VAT code {code} -> account {vat_acc}" if code else
                    f"no VAT code for {b.get('rate')}% in the tenant table; the user must choose", "kind": "vat"})
    if not breakdown:
        vat = D((inv.get("totals") or {}).get("vat"))
        if vat:
            sd, amt = side(abs(vat), vat >= 0)
            out.append({"side": sd, "account": None, "amount": s(amt), "vatCode": None, "text": "input VAT", "reasoning": "VAT total without a rate breakdown; the user must choose the VAT code/account", "kind": "vat"})
    # payable
    pay = chart.get("payableAccount")
    sd = "debit" if credit else "credit"        # the payable is the opposite side of the cost
    out.append({"side": sd, "account": pay, "amount": s(abs(gross)), "vatCode": None, "text": f"supplier {((inv.get('supplier') or {}).get('name')) or ''}".strip(),
                "reasoning": f"liability to the supplier for the gross amount {s(abs(gross))} ({'credit note reverses the invoice' if credit else 'purchase invoice'}) -> payable account {pay}", "kind": "payable"})
    deb = sum(D(l["amount"]) for l in out if l["side"] == "debit")
    cre = sum(D(l["amount"]) for l in out if l["side"] == "credit")
    diff = deb - cre
    if diff != 0:
        rnd = chart.get("roundingAccount")
        if abs(diff) <= Decimal("0.05") and rnd:
            sd = "credit" if diff > 0 else "debit"
            out.append({"side": sd, "account": rnd, "amount": s(abs(diff)), "vatCode": None, "text": "rounding", "kind": "rounding",
                        "reasoning": f"document rounding of {s(abs(diff))} to the tenant's rounding account {rnd}"})
        else:
            problems.append(f"entry does not balance: debit {s(deb)} vs credit {s(cre)} (difference {s(diff)}); fix the extracted amounts")
    deb = sum(D(l["amount"]) for l in out if l["side"] == "debit")
    cre = sum(D(l["amount"]) for l in out if l["side"] == "credit")
    open_lines = [i for i, l in enumerate(out) if l["account"] is None]
    return {"status": "draft", "period": period, "documentDate": date, "currency": inv.get("currency"), "lines": out,
            "debitTotal": s(deb), "creditTotal": s(cre), "balanced": deb == cre, "openLines": open_lines, "problems": problems,
            "reasoning": "Purchase invoice: expense and input VAT debited, supplier liability credited (reversed for a credit note)."}


def check_entry(entry: Mapping[str, Any], chart: Mapping[str, Any]) -> list[str]:
    """Blocking reasons for approval (empty list = may be approved by the user)."""
    why = []
    lines = entry.get("lines") or []
    if len(lines) < 2:
        why.append("an entry needs at least two lines")
    for i, l in enumerate(lines):
        if not l.get("account"):
            why.append(f"line {i + 1}: account not chosen")
        elif l["account"] not in chart["accounts"]:
            why.append(f"line {i + 1}: account {l['account']} is not in the tenant chart")
        a = D(l.get("amount"))
        if a is None or a <= 0:
            why.append(f"line {i + 1}: amount must be positive")
        if l.get("side") not in ("debit", "credit"):
            why.append(f"line {i + 1}: side must be debit or credit")
    if not why:
        deb = sum(D(l["amount"]) for l in lines if l["side"] == "debit")
        cre = sum(D(l["amount"]) for l in lines if l["side"] == "credit")
        if deb != cre:
            why.append(f"not balanced: debit {s(deb)} vs credit {s(cre)}")
    if not entry.get("period"):
        why.append("accounting period missing")
    return why
