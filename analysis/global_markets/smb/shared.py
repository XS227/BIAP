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
    if not period or (datasets.get(module) or {}).get("source") == "demo":
        return out
    for fld, mods in SHARED_FIELDS.items():
        if module not in mods or any(o["field"] == fld for o in out):
            continue
        for src in mods:
            if src == module or not _real(datasets, src):
                continue
            rows = _real(datasets, src)["rows"]
            if src == "risk":
                rows = [r for r in rows if not currency or str(r.get("currency") or "").upper() == currency]
            exact = [r for r in rows if str(r.get("period")) == period and r.get(fld) is not None]
            if exact:
                out.append({"field": fld, "value": exact[0][fld], "from": src, "fromPeriod": period, "how": "same period", "currency": currency})
                break
            if _YEAR.match(period) and src == "kpi":                       # a year equals the sum of its 12 saved months, only when all 12 exist
                months = {str(r["period"]): r[fld] for r in rows if str(r.get("period", "")).startswith(period + "-") and r.get(fld) is not None}
                if len(months) == 12:
                    out.append({"field": fld, "value": round(sum(months.values()), 2), "from": src, "fromPeriod": period, "how": "sum of 12 saved months", "currency": currency})
                    break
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
