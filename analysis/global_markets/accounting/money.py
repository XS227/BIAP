"""Decimal money helpers: every amount in this module is a Decimal (never a float); strings only at the JSON boundary."""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal, InvalidOperation
from typing import Any, Optional

CENT = Decimal("0.01")


def D(value: Any) -> Optional[Decimal]:
    if value is None or value == "":
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        return None
    try:
        return Decimal(str(value).strip())
    except (InvalidOperation, ValueError):
        return None


def q(value: Decimal) -> Decimal:
    return value.quantize(CENT)


def s(value: Optional[Decimal]) -> Optional[str]:
    return None if value is None else format(q(value), "f")


def parse_amount(text: Any) -> Optional[Decimal]:
    """'1 234,50' / '1.234,50' / '1,234.50' / '(12.00)' / '-12' -> Decimal; not clearly a number -> None (never guessed)."""
    if isinstance(text, (int, float, Decimal)) and not isinstance(text, bool):
        return Decimal(str(text))
    t = unicodedata.normalize("NFKC", str(text or "")).strip().replace("−", "-")
    if not t:
        return None
    neg = t.startswith("(") and t.endswith(")")
    if neg:
        t = t[1:-1].strip()
    if t.startswith("-"):
        neg, t = True, t[1:].strip()
    t = re.sub(r"^[A-Za-z$€£]{1,3}\s*|\s*[A-Za-z$€£]{1,3}$", "", t).replace(" ", "")
    if "," in t and "." in t:
        t = t.replace(",", "") if t.rfind(".") > t.rfind(",") else t.replace(".", "").replace(",", ".")
    elif "," in t:
        head, _, tail = t.rpartition(",")
        t = (head + tail) if len(tail) == 3 and "," in head else head.replace(",", "") + "." + tail
    elif t.count(".") > 1:
        t = t.replace(".", "")
    if not re.fullmatch(r"\d+(?:\.\d+)?", t):
        return None
    v = Decimal(t)
    return -v if neg else v
