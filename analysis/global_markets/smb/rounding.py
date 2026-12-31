"""One rounding standard for every SMB figure (calculation engine, dashboards, Excel export, PDF report, mobile app).

* The engine STORES full precision (``STORE_DP`` decimal places, only to remove float noise). It never rounds a value that another figure is derived from.
* A figure is rounded ONCE, at display time, half away from zero, from the stored value (``half_up``). The mobile app uses the same rule (``roundHalfUp``).
* A change between two percentages is a difference in PERCENTAGE POINTS (``pp``), computed from the unrounded values; a relative change is a separate figure.
Rounding a ratio to 4 places and then showing it with 1 place on a percent scale made 7.647 % appear as 7.7 % on one surface and 7.6 % on another.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

STORE_DP = 8


def store(x, nd: int = STORE_DP) -> Optional[float]:
    return None if x is None else round(float(x), nd)


def half_up(x, nd: int = 1) -> Optional[float]:
    """Display rounding: 7.65 -> 7.7, -7.65 -> -7.7, 0.5 -> 1 (never the binary-float or banker's result)."""
    if x is None:
        return None
    clean = float(f"{float(x):.14g}")                                  # remove binary float noise first (7.6499999999999995 is 7.65): same 14 digits as the app
    return float(Decimal(repr(clean)).quantize(Decimal(1).scaleb(-nd), rounding=ROUND_HALF_UP))


def pp(a: Optional[float], b: Optional[float]) -> Optional[float]:
    """Percentage-point change from the UNROUNDED percentages a and b (both on a 0..100 scale)."""
    return None if a is None or b is None else store(float(b) - float(a))
