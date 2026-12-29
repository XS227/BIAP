"""SMB module: a small, unlisted company (clinic, salon, consultant, small shop) enters its own data and the modules compute on it.

No market data, no research data, no LLM and no network call is used anywhere in this package. Flag: ``SMB_MODULES_ENABLED`` (default off).
"""
import os

FLAG = "SMB_MODULES_ENABLED"
NOTICE_EN = "Calculated from the figures you entered. Not investment, tax, legal or credit advice."
NOTICE_FA = "محاسبه بر پایهٔ ارقامی است که شما وارد کرده‌اید. توصیهٔ سرمایه‌گذاری، مالیاتی، حقوقی یا اعتباری نیست."


def enabled() -> bool:
    return os.environ.get(FLAG, "").strip().lower() in {"1", "true", "yes", "on"}
