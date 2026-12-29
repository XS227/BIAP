"""Per-company analysis history: a short, figure-free log (what happened and when), stored in the company's own encrypted file under ``history``.

Best effort and never blocking: a failure to write the log never fails the request that triggered it. Newest first, at most 50 entries; an identical
entry repeated within five minutes is not logged twice.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

KINDS = ("compute", "import", "advisor", "export", "demo", "listed")
MAX_ENTRIES = 50
DEDUPE_SECONDS = 300


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def get_history(store, scope: str) -> list:
    return list((store.load(scope).get("history") or []))[:MAX_ENTRIES]


def record_history(store, scope: str, kind: str, module: Optional[str], summary: str) -> bool:
    """Adds one entry to the company ``scope``. Returns False (never raises) if it could not be written."""
    if kind not in KINDS:
        return False
    try:
        lock = store._locked(scope)
        try:
            data = store.load(scope)
            hist = list(data.get("history") or [])
            entry = {"at": _now(), "kind": kind, "summary": str(summary)[:200]}
            if module:
                entry["module"] = module
            if hist and all(hist[0].get(k) == entry.get(k) for k in ("kind", "module", "summary")):
                try:
                    age = (datetime.fromisoformat(entry["at"]) - datetime.fromisoformat(hist[0]["at"])).total_seconds()
                except (KeyError, ValueError):
                    age = DEDUPE_SECONDS + 1
                if age < DEDUPE_SECONDS:
                    return True
            data["history"] = ([entry] + hist)[:MAX_ENTRIES]
            store._write(scope, data)
            return True
        finally:
            lock.close()
    except Exception:                                   # noqa: BLE001 - the log must never break the request
        return False
