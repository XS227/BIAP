"""Bounded retry with backoff for single public JSON/CSV downloads (Nasdaq screener, Nasdaq Nordic, ...).

Respects provider limits: a 403 or 429 is never retried (the caller fails fast and the refresh job keeps its cached snapshot); only timeouts,
connection errors and 5xx/408 are retried, at most ``len(delays)`` extra times with growing, jittered waits. Final failures are re-raised unchanged.
"""
from __future__ import annotations

import random
import time
from typing import Callable, Optional

import requests

DEFAULT_DELAYS = (5.0, 15.0)
RETRY_STATUS = {408, 500, 502, 503, 504}


def get_with_retry(url: str, *, params=None, headers: Optional[dict] = None, timeout: float = 45.0, connect_timeout: float = 10.0,
                   delays: tuple = DEFAULT_DELAYS, sleeper: Callable[[float], None] = time.sleep, on_retry: Optional[Callable[[int, str], None]] = None):
    """requests.get with (connect, read) timeouts; returns the response (``raise_for_status`` is left to the caller)."""
    last: Optional[BaseException] = None
    for attempt in range(len(delays) + 1):
        try:
            response = requests.get(url, params=params, headers=headers, timeout=(min(connect_timeout, timeout), timeout))
        except (requests.Timeout, requests.ConnectionError) as exc:
            last, reason = exc, type(exc).__name__
        else:
            if response.status_code not in RETRY_STATUS:
                return response                                  # includes 403/429: never retried
            last, reason = requests.HTTPError(f"HTTP {response.status_code}", response=response), f"HTTP {response.status_code}"
        if attempt >= len(delays):
            raise last
        if on_retry:
            on_retry(attempt + 1, reason)
        sleeper(delays[attempt] * (0.8 + 0.4 * random.random()))
    raise last  # pragma: no cover
