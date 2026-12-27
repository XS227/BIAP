"""Journal-entry proposal for one validated purchase document. Balanced by construction in Decimal; every line carries its reasoning.

Never invents an account: a line whose expense account cannot be derived from the tenant chart stays account=None ('needs account')
and the entry cannot be approved until the user chooses one."""
from __future__ import annotations

import re
from decimal import Decimal
from typing import Any, Mapping, Optional

from .coa import SAMPLE_CHART, input_vat_account
from .money import D, q, s


def _has_word(text: str, keyword: str) -> bool:
    """Whole-word match (letters/digits on both sides end the word; Norwegian letters count as letters): 'rent' matches 'Rent of office' but not 'apparent'.
    A keyword may be several words ('office rent'). Compound words are NOT split, so a tenant lists the compounds it wants ('husleie')."""
    return re.search(r"(?<![^\W_])" + re.escape(keyword.lower()) + r"(?![^\W_])", text) is not None


def _classify(text: str, accounts: Mapping[str, Any]) -> tuple[Optional[str], str]:
    t = (text or "").lower()
    hits = [(code, kw) for code, a in accounts.items() if a.get("type") == "expense" for kw in a.get("keywords", []) if kw and _has_word(t, kw)]
    codes = {c for c, _ in hits}
    if len(codes) == 1:
        code, kw = hits[0]
        return code, f"description contains '{kw}' -> {code} {accounts[code]['name']} (whole-word keyword rule of the tenant chart)"
    if len(codes) > 1:
        return None, f"description matches several accounts ({', '.join(sorted(codes))}); the user must choose"
    return None, "no keyword of the tenant chart matches the description; the user must choose the expense account"


def select_vat_code(rate: Optional[Decimal], vat_codes: Mapping[str, Any], direction: str = "input", category: Optional[str] = None) -> dict:
    """Pick a VAT code from the tenant's mapping table by RATE + DIRECTION (+ the document's tax category when the table gives one).

    -> {'code': str|None, 'status': 'matched'|'ambiguous'|'none', 'candidates': [...], 'why': str}. Never guesses: with several candidates
    the status is 'ambiguous' and a person must choose. Table fields used: rate, kind ('input' / 'output' / 'none'), optional 'category'
    (the e-invoice tax category, e.g. S, Z, AE). A 0% rate may use a kind 'none' code."""
    if rate is None:
        return {"code": None, "status": "none", "candidates": [], "why": "no VAT rate on the document"}
    cands = []
    for code, v in vat_codes.items():
        if D(v.get("rate")) != rate:
            continue
        if v.get("kind") == direction or (v.get("kind") == "none" and rate == 0):
            cands.append(code)
    if category and len(cands) > 1:
        narrowed = [c for c in cands if str(vat_codes[c].get("category", "")).upper() == str(category).upper()]
        if narrowed:
            cands = narrowed
    if len(cands) == 1:
        return {"code": cands[0], "status": "matched", "candidates": cands, "why": f"VAT code {cands[0]}: {direction} VAT at {s(rate)}% in the tenant table"}
    if not cands:
        return {"code": None, "status": "none", "candidates": [], "why": f"no {direction} VAT code for {s(rate)}% in the tenant table"}
    return {"code": None, "status": "ambiguous", "candidates": sorted(cands),
            "why": f"{len(cands)} {direction} VAT codes match {s(rate)}% ({', '.join(sorted(cands))}); a person must choose"}


def capital_setting(chart: Mapping[str, Any], date: Optional[str]) -> Optional[Mapping[str, Any]]:
    """The capitalisation limit in force on `date` (tenant table; the verified sample table when the tenant has none)."""
    rules = chart.get("capitalisation") or SAMPLE_CHART["capitalisation"]
    if not date:
        return None
    live = [r for r in rules if not r.get("from") or r["from"] <= date]
    return max(live, key=lambda r: r.get("from") or "") if live else None


def asset_check(line: Mapping[str, Any], chart: Mapping[str, Any], date: Optional[str], currency: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    """Capital asset or current expense? -> (review reason | None, hard block | None). Amounts are excl. deductible VAT.

    Owner decision (12 Dec 2026), the law version: review only when the cost is at or above the limit; below it the purchase is expensed
    whatever its life. At or above the limit, a stated useful life under the minimum also means expense."""
    if line.get("kind") != "expense":
        return None, None
    acct = line.get("account")
    if acct and acct != chart.get("fixedAssetAccount") and not (chart["accounts"].get(acct) or {}).get("capitalCandidate"):
        return None, None
    rule = capital_setting(chart, date)
    if rule is None:
        return None, "capital-asset rule cannot be applied without a document date"
    if rule.get("verified") is not True:
        return None, f"the capitalisation limit in force ({rule.get('threshold')} {rule.get('currency')}) is UNVERIFIED"
    limit, years = D(rule["threshold"]), rule["minLifeYears"]
    life, amount = line.get("usefulLifeYears"), D(line.get("amount"))
    if currency and currency != rule.get("currency", "NOK"):
        return f"amount in {currency} cannot be compared with the {rule.get('currency')} limit; check whether this is a fixed asset", None
    if amount is None or amount < limit or (life is not None and float(life) < years):
        return None, None
    return f"amount {s(amount)} is at or above the limit of {s(limit)} {rule.get('currency')}: capitalise if its useful life is at least {years} years", None


def _apply_asset_rule(row: dict, chart: Mapping[str, Any], date: Optional[str], currency: Optional[str]) -> None:
    reason, _ = asset_check(row, chart, date, currency)
    fixed = chart.get("fixedAssetAccount")
    if reason and fixed in chart["accounts"]:
        row.update(expenseAccount=row["account"], account=fixed, assetReview=reason)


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
            sel = select_vat_code(D(ln.get("vatRate")), vcodes, "input", ln.get("vatCategory"))
            sd, amt = side(abs(n), n >= 0)
            row = {"side": sd, "account": code, "amount": s(amt), "vatCode": sel["code"], "text": ln.get("description"),
                   "reasoning": why + "; " + sel["why"], "kind": "expense"}
            if sel["status"] != "matched" and D(ln.get("vatRate")) not in (None, Decimal(0)):
                row["vatReview"] = sel["status"]
                row["vatCandidates"] = sel["candidates"]
            _apply_asset_rule(row, chart, date, inv.get("currency"))
            out.append(row)
    else:
        net = D((inv.get("totals") or {}).get("net"))
        if net is not None:
            sd, amt = side(abs(net), net >= 0)
            words = [w for w in inv.get("lineText") or [] if w]
            code, why = _classify(" ".join(words), acc) if words else (None, "no line items in the source, so no account can be derived; the user must choose")
            row = {"side": sd, "account": code, "amount": s(amt), "vatCode": None, "text": "; ".join(words) or "document net (no line items)",
                   "reasoning": why, "kind": "expense"}
            _apply_asset_rule(row, chart, date, inv.get("currency"))
            out.append(row)
    # input VAT per rate bucket
    for b in breakdown:
        v = D(b.get("vat"))
        if v is None or v == 0:
            continue
        sel = select_vat_code(D(b.get("rate")), vcodes, "input", b.get("category"))
        code = sel["code"]
        vat_acc = input_vat_account(chart, code) if code else None
        sd, amt = side(abs(v), v >= 0)
        row = {"side": sd, "account": vat_acc, "amount": s(amt), "vatCode": code, "text": f"input VAT {b.get('rate')}%",
               "reasoning": (f"VAT {s(v)} at {b.get('rate')}% on {b.get('taxable')}; VAT code {code} -> account {vat_acc}" if code else
                             f"{sel['why']}; the user must choose"), "kind": "vat"}
        if sel["status"] != "matched":
            row["vatReview"] = sel["status"]
            row["vatCandidates"] = sel["candidates"]
        out.append(row)
    if not breakdown:
        vat = D((inv.get("totals") or {}).get("vat"))
        if vat:
            sd, amt = side(abs(vat), vat >= 0)
            acct = chart.get("inputVatAccount")
            out.append({"side": sd, "account": acct, "amount": s(amt), "vatCode": None, "text": "input VAT", "kind": "vat",
                        "reasoning": "VAT total without a rate breakdown: the tenant's default input-VAT account is proposed; the user must choose the VAT code"})
    # payable
    pay = chart.get("payableAccount")
    sd = "debit" if credit else "credit"        # the payable is the opposite side of the cost
    out.append({"side": sd, "account": pay, "amount": s(abs(gross)), "vatCode": None, "text": f"supplier {((inv.get('supplier') or {}).get('name')) or ''}".strip(),
                "reasoning": f"liability to the supplier for the gross amount {s(abs(gross))} ({'credit note reverses the invoice' if credit else 'purchase invoice'}) -> payable account {pay}", "kind": "payable"})
    deb = sum((D(l["amount"]) for l in out if l["side"] == "debit"), Decimal(0))
    cre = sum((D(l["amount"]) for l in out if l["side"] == "credit"), Decimal(0))
    diff = deb - cre
    if diff != 0:
        rnd = chart.get("roundingAccount")
        if abs(diff) <= Decimal("0.05") and rnd:
            sd = "credit" if diff > 0 else "debit"
            out.append({"side": sd, "account": rnd, "amount": s(abs(diff)), "vatCode": None, "text": "rounding", "kind": "rounding",
                        "reasoning": f"document rounding of {s(abs(diff))} to the tenant's rounding account {rnd}"})
        else:
            hint = ("the net amount is missing: type it in the document fields" if not net_lines and D((inv.get("totals") or {}).get("net")) is None
                    else "fix the extracted amounts")
            problems.append(f"entry does not balance: debit {s(deb)} vs credit {s(cre)} (difference {s(diff)}); {hint}")
    deb = sum((D(l["amount"]) for l in out if l["side"] == "debit"), Decimal(0))
    cre = sum((D(l["amount"]) for l in out if l["side"] == "credit"), Decimal(0))
    open_lines = [i for i, l in enumerate(out) if l["account"] is None]
    return {"status": "draft", "period": period, "documentDate": date, "currency": inv.get("currency"), "lines": out,
            "debitTotal": s(deb), "creditTotal": s(cre), "balanced": deb == cre, "openLines": open_lines, "problems": problems,
            "reasoning": "Purchase invoice: expense and input VAT debited, supplier liability credited (reversed for a credit note)."}


def check_against_document(entry: Mapping[str, Any], inv: Mapping[str, Any]) -> list[str]:
    """A balanced entry can still be wrong: its amounts must be the document's amounts."""
    totals = inv.get("totals") or {}
    def total(kind):
        return sum((abs(D(l["amount"]) or Decimal(0)) for l in entry.get("lines") or [] if l.get("kind") == kind), Decimal(0))
    why = []
    for kind, key, name in (("expense", "net", "net"), ("vat", "vat", "VAT"), ("payable", "gross", "gross")):
        want = D(totals.get(key))
        if want is None:
            if key != "vat" or total(kind) != 0:
                why.append(f"the document has no {name} amount")
        elif abs(total(kind) - abs(want)) > Decimal("0.05"):
            why.append(f"the {name} booked ({s(total(kind))}) does not match the document ({s(abs(want))})")
    return why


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
        if l.get("vatReview") and not l.get("vatCode"):
            cand = f" (candidates: {', '.join(l['vatCandidates'])})" if l.get("vatCandidates") else ""
            why.append(f"line {i + 1}: VAT code needs a person's choice ({l['vatReview']}){cand}")
        elif l.get("vatCode") and l["vatCode"] not in (chart.get("vatCodes") or {}):
            why.append(f"line {i + 1}: VAT code {l['vatCode']} is not in the tenant table")
        elif l.get("vatCode") and chart["vatCodes"][l["vatCode"]].get("verified") is not True:
            why.append(f"line {i + 1}: VAT code {l['vatCode']} is UNVERIFIED; approval is blocked until the tenant table confirms it")
        elif l.get("vatCode") and chart["vatCodes"][l["vatCode"]].get("kind") == "output":
            why.append(f"line {i + 1}: VAT code {l['vatCode']} is a sales code; a purchase cannot use it")
        elif l.get("kind") == "vat" and not l.get("vatCode"):
            why.append(f"line {i + 1}: choose a VAT code")
        review, block = asset_check(l, chart, entry.get("documentDate"), entry.get("currency"))
        if block:
            why.append(f"line {i + 1}: {block}")
        elif review and l.get("assetReviewed") != l.get("account"):
            why.append(f"line {i + 1}: accountant review needed ({review})")
        a = D(l.get("amount"))
        if a is None or a <= 0:
            why.append(f"line {i + 1}: amount must be positive")
        if l.get("side") not in ("debit", "credit"):
            why.append(f"line {i + 1}: side must be debit or credit")
    if not why:
        deb = sum((D(l["amount"]) for l in lines if l["side"] == "debit"), Decimal(0))
        cre = sum((D(l["amount"]) for l in lines if l["side"] == "credit"), Decimal(0))
        if deb != cre:
            why.append(f"not balanced: debit {s(deb)} vs credit {s(cre)}")
    if not entry.get("period"):
        why.append("accounting period missing")
    return why
