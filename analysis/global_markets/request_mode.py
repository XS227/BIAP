"""Request-scoped modes: "cache only" (Risk, Performance) and "stored exchange lists only" (every API request).

Inside ``cache_only()`` the persistent market/fundamentals providers serve what is stored and never call the upstream source (no ESEF/KAP/SEC
download, no price fetch), so an agent request never waits on a live download. Missing data surfaces as "data not yet available"; the
throttled background job (``filing_backfill``) fetches it. Implemented with a ContextVar, so it applies to the calling request only.

Exchange (instrument) lists are never downloaded inside a user request: ``StoredListsMiddleware`` marks every API request, and
``cache_only()`` implies the same. The daily job ``universe_sync --all-markets`` refreshes the stored lists; jobs are not marked.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar

_CACHE_ONLY: ContextVar[bool] = ContextVar("biap_cache_only", default=False)
_USER_REQUEST: ContextVar[bool] = ContextVar("biap_user_request", default=False)

LIST_NOT_YET_AVAILABLE = ("data not yet available: no stored instrument list for this exchange yet "
                          "(it is fetched by the daily list refresh job)")

NOT_YET_AVAILABLE = "data not yet available: the stored copy is missing and the filing has not been fetched yet (cache-only request)"


def is_cache_only() -> bool:
    return _CACHE_ONLY.get()


@contextmanager
def cache_only():
    token = _CACHE_ONLY.set(True)
    try:
        yield
    finally:
        _CACHE_ONLY.reset(token)


def stored_lists_only() -> bool:
    """True when exchange lists must come from the stored copy (inside a user request or a cache-only block)."""
    return _USER_REQUEST.get() or _CACHE_ONLY.get()


@contextmanager
def user_request():
    token = _USER_REQUEST.set(True)
    try:
        yield
    finally:
        _USER_REQUEST.reset(token)


class StoredListsMiddleware:
    """ASGI middleware: run each HTTP request inside ``user_request()``. Starlette copies the context to its worker threads."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        with user_request():
            await self.app(scope, receive, send)
