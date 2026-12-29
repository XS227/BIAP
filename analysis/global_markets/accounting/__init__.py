"""AI Accounting: user-supplied financial statements -> reviewed IFRS-style lines -> ratios and failure/credit models.

Stateless by design: nothing is written to disk or a database, nothing is logged, nothing leaves the server process (the only
outbound path in BIAP for user content is the existing AI proxy, and this module does not call it). The numbers always come from
the user-confirmed mapping; a model with a missing input reports ``available=False`` and names the missing line.
"""
FLAG = "AI_ACCOUNTING_ENABLED"


def enabled() -> bool:
    import os
    return os.environ.get(FLAG, "").strip().lower() in {"1", "true", "yes", "on"}
