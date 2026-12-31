"""Three different questions that used to be mixed into one "confidence" label, answered once, for every surface (insights, advisor, dashboard, Excel, PDF, app).

* INPUT COMPLETENESS - how much of what the module can use was entered: ``complete`` only when every optional field the module has is filled in at least in
  the saved rows AND nothing is listed as missing; ``partial`` from 50 %; otherwise ``incomplete``. Nothing is "complete" because the missing list is empty.
* SOURCE RELIABILITY - where the figures came from (typed by the user, imported file, PDF/OCR extraction, accounting export, official filing, sample data).
  It says nothing about the analysis.
* ANALYTICAL CONFIDENCE - how much the calculations can support: number of periods/observations and the share of statements that rest on estimates.
  A descriptive label, not a statistical probability.

``level`` / ``confidence`` (legacy keys the app already reads) keep their meaning: the overall data-quality level and the analytical-confidence label.
"""
from __future__ import annotations

from typing import Optional

SOURCE_RELIABILITY = {
    "official": ("high", "official filing or register"),
    "accounting": ("high", "export from an accounting system"),
    "xlsx": ("moderate", "imported file; not verified by BIAP"),
    "csv": ("moderate", "imported file; not verified by BIAP"),
    "manual": ("moderate", "typed in by the user; not verified by BIAP"),
    "pdf": ("low", "extracted from a PDF (text/OCR): check every figure"),
    "demo": ("sample", "fictional sample data"),
}


def observation_level(n_obs: int, snapshot: bool) -> str:
    if snapshot:
        return "good" if n_obs >= 8 else "fair" if n_obs >= 4 else "limited" if n_obs >= 2 else "very limited"
    return "good" if n_obs >= 12 else "fair" if n_obs >= 6 else "limited" if n_obs >= 3 else "very limited"


def completeness(fill: Optional[float], missing_items: int) -> dict:
    """``fill`` = share (0..1) of the module's optional fields filled across the saved rows; None when the module has no optional field."""
    f = 1.0 if fill is None else fill
    label = "complete" if f >= 0.999 and not missing_items else "partial" if f >= 0.5 else "incomplete"
    return {"label": label, "pct": None if fill is None else round(f * 100, 1), "missingItems": missing_items,
            "basis": "share of the module's optional fields that are filled, and the number of items listed as missing information"}


def source_reliability(source: Optional[str]) -> dict:
    label, why = SOURCE_RELIABILITY.get(str(source or "manual"), SOURCE_RELIABILITY["manual"])
    return {"label": label, "source": source or "manual", "basis": why}


def level_from(n_obs: int, snapshot: bool, fill: Optional[float], est_share: Optional[float]) -> str:
    """The overall data-quality level (good / fair / limited / insufficient), one rule for insights and advisor."""
    lvl_n = observation_level(n_obs, snapshot)
    comp = 1.0 if fill is None else fill
    if lvl_n == "good" and comp >= 0.8 and (est_share or 0) <= 0.5:
        return "good"
    if lvl_n in ("good", "fair") and comp >= 0.5:
        return "fair"
    if lvl_n in ("good", "fair", "limited") or comp >= 0.5:
        return "limited"
    return "insufficient"


def confidence_label(level: str) -> str:
    return {"good": "high", "fair": "moderate"}.get(level, "low")


def assess(*, n_obs: int, snapshot: bool, fill: Optional[float], est_share: Optional[float], missing_items: int, source: Optional[str], sample: bool = False) -> dict:
    level = level_from(n_obs, snapshot, fill, est_share)
    analytical = confidence_label(level)
    return {"level": level, "confidence": analytical,
            "dimensions": {"inputCompleteness": completeness(fill, missing_items), "sourceReliability": source_reliability("demo" if sample else source),
                           "analyticalSupport": {"label": analytical, "observations": n_obs, "estimateSharePct": None if est_share is None else round(est_share * 100, 1),
                                                    "basis": "number of periods/observations and the share of statements that rest on estimates; a descriptive label, not a statistical probability"}}}
