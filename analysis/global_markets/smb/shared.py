"""Shared data layer: what one module can reuse from another, and what is still missing for a fuller analysis.

Rules: a raw figure is reused only when its definition is the same and the reporting period (and currency) match; the source and period are always
reported so the app can show them; the app puts a suggestion in the form only after the user accepts it. A value that is not there is never read as zero
and never estimated. Sample (demo) data is never offered to real data.
"""
from __future__ import annotations

import re
from typing import Optional

from .fields import MODULES, UNLOCKS

# field -> modules where it has the same definition ("revenue in the period, excluding VAT"). Customers, spend and costs are NOT shared: their definitions differ.
SHARED_FIELDS: dict[str, tuple] = {"revenue": ("kpi", "risk", "unit_economics")}
_YEAR = re.compile(r"^\d{4}$")


def _real(datasets: dict, module: str) -> Optional[dict]:
    d = datasets.get(module)
    return d if d and d.get("confirmed") and d.get("source") != "demo" and d.get("rows") else None


def suggestions(datasets: dict, module: str, period: str, currency: Optional[str]) -> list:
    """Values this module may reuse for ``period``. Each: field, value, from (module id), fromPeriod, how, currency."""
    out = []
    period = str(period or "").strip()
    if not period or not currency or (datasets.get(module) or {}).get("source") == "demo":
        return out
    for fld, mods in SHARED_FIELDS.items():
        if module not in mods or any(o["field"] == fld for o in out):
            continue
        candidates = []
        for src in mods:
            data = _real(datasets, src)
            if src == module or not data:
                continue
            rows = data["rows"]
            if src == "risk":
                rows = [r for r in rows if str(r.get("currency") or "").upper() == currency]
            elif data.get("savedCurrency") != currency:
                continue
            values = [(str(r["period"]), r[fld]) for r in rows if r.get(fld) is not None]
            for key, value in values:
                if key == period:
                    candidates.append((src, value, "same period"))
            if _YEAR.fullmatch(period) and src in ("kpi", "unit_economics"):
                months = [(key, v) for key, v in values if key.startswith(period + "-")]
                if len(months) == 12 and {key for key, _ in months} == {f"{period}-{m:02d}" for m in range(1, 13)}:
                    candidates.append((src, round(sum(v for _, v in months), 2), "sum of 12 saved months"))
        # Do not silently choose between conflicting books or add overlapping periods.
        if candidates and len({round(value, 2) for _, value, _ in candidates}) == 1:
            src, value, how = candidates[0]
            out.append({"field": fld, "value": value, "from": src, "fromPeriod": period, "how": how, "currency": currency})
    return out


def improve(module: str, rows: list) -> list:
    """Optional fields that no saved row has, with what each would add. Only fields that unlock something are listed."""
    out = []
    for c in MODULES[module].columns:
        if c.required or not UNLOCKS.get((module, c.name)):
            continue
        if not any(r.get(c.name) not in (None, "") for r in rows):
            out.append({"field": c.name, "unlocks": UNLOCKS[(module, c.name)]})
    return out
