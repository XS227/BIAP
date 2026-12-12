"""Fields a person may type in for a document whose extraction left them empty (or wrong): whitelist, format checks, normalisation.

Typed values are the user's own statement, are marked as such (provenance 'user'), are audited with old and new value, and go through the
same validation as extracted values. Nothing here fills a field by itself."""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from .money import parse_amount, s

# path -> label (shown in the app); order is the display order
EDITABLE = {
    "supplier.name": "Supplier name", "supplier.orgNumber": "Organisation number", "supplier.country": "Supplier country",
    "invoiceId": "Invoice number", "issueDate": "Issue date", "dueDate": "Due date", "currency": "Currency",
    "totals.net": "Net amount", "totals.vat": "VAT amount", "totals.gross": "Gross amount (to pay)",
}


def _date(v: str) -> str:
    m = re.fullmatch(r"(\d{2})[./](\d{2})[./](\d{4})", v)
    iso = f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else v
    try:
        return date.fromisoformat(iso).isoformat()
    except ValueError as exc:
        raise ValueError("use a real date, YYYY-MM-DD or DD.MM.YYYY") from exc


def _clean_one(path: str, raw: Any) -> str:
    if not isinstance(raw, str):
        raise ValueError("must be text")
    v = re.sub(r"[\x00-\x1f\x7f]", " ", raw).strip()
    if not v:
        raise ValueError("cannot be empty (leave the field out to keep the current value)")
    if path == "supplier.name":
        if len(v) > 120:
            raise ValueError("at most 120 characters")
        return v
    if path == "invoiceId":
        if len(v) > 60:
            raise ValueError("at most 60 characters")
        return v
    if path in ("issueDate", "dueDate"):
        return _date(v)
    if path == "currency":
        if not re.fullmatch(r"[A-Za-z]{3}", v):
            raise ValueError("a 3-letter currency code, e.g. NOK")
        return v.upper()
    if path == "supplier.country":
        if not re.fullmatch(r"[A-Za-z]{2}", v):
            raise ValueError("a 2-letter country code, e.g. NO")
        return v.upper()
    if path == "supplier.orgNumber":
        d = re.sub(r"[\s.]", "", v)
        if not re.fullmatch(r"\d{9}", d):
            raise ValueError("9 digits")
        return d
    if path.startswith("totals."):
        a = parse_amount(v)
        if a is None or a < 0:
            raise ValueError("an amount such as 1250.00 or 1 250,00")
        return s(a)
    raise ValueError("not an editable field")


def clean(fields: dict) -> tuple[dict, dict]:
    """-> (normalised {path: value}, errors {path: message}). Unknown paths are errors, never ignored."""
    ok: dict[str, str] = {}
    err: dict[str, str] = {}
    for path, raw in (fields or {}).items():
        if path not in EDITABLE:
            err[str(path)[:40]] = "not an editable field"
            continue
        try:
            ok[path] = _clean_one(path, raw)
        except ValueError as exc:
            err[path] = str(exc)
    return ok, err


def apply(inv: dict, cleaned: dict) -> dict:
    """Copy of the invoice with the typed values set; the typed paths are listed in 'userEntered'."""
    out = {**inv}
    for path, v in cleaned.items():
        node = out
        parts = path.split(".")
        for p in parts[:-1]:
            node[p] = dict(node.get(p) or {})
            node = node[p]
        node[parts[-1]] = v
    out["userEntered"] = sorted(set(out.get("userEntered") or []) | set(cleaned))
    return out
