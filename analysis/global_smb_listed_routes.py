"""SMB V2 routes for Publicly Listed companies. Scoped like every SMB router: each call reads and writes only the caller's own company file.

Public market data comes from the EXISTING BIAP Global infrastructure, read in-process from the local cache (no HTTP self-call, no network). Confidential
internal data is never sent to, or mixed into, the public section: the only thing these routes write is the company's own ``public`` section and, on
populate, ``origin: official`` module datasets.
"""
from __future__ import annotations

from typing import Optional, Union

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, StrictBool

from global_smb_routes import _gate, _guard, _store
from global_smb_scope import scoped_user
from global_markets.smb import listed as _lst

router = APIRouter(prefix="/global/smb", tags=["BIAP Global SMB"])


def _call(fn):
    try:
        return _guard(fn)
    except _lst.ListedError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


class LinkRequest(BaseModel):
    country: str = Field(pattern="^[A-Za-z]{2}$")
    exchange: str = Field(min_length=2, max_length=64)
    ticker: str = Field(min_length=1, max_length=64)
    isin: Optional[str] = Field(default=None, max_length=20)
    name: Optional[str] = Field(default=None, max_length=200)


class RefreshRequest(BaseModel):
    scope: list[str] = Field(default_factory=lambda: ["statements", "market"], max_length=2)


class PopulateRequest(BaseModel):
    modules: Optional[list[str]] = Field(default=None, max_length=20)
    replace: Union[StrictBool, list[str]] = False            # true = every selected module, or the list of modules whose internal data the owner agreed to replace
    includeMarketValue: bool = False
    years: int = Field(default=10, ge=1, le=20)


class SettingsRequest(BaseModel):
    autoRefresh: str = Field(pattern="^(off|daily|weekly)$")


@router.get("/listed/markets")
def listed_markets(user: str = Depends(scoped_user)) -> dict:
    """Markets and exchanges implemented in the existing BIAP Global registry (not a separate list)."""
    _gate()
    return _lst.markets()


@router.get("/listed/search")
def listed_search(country: str = Query(min_length=2, max_length=2), q: str = Query(min_length=2, max_length=80), exchange: Optional[str] = Query(default=None, max_length=64),
                  limit: int = Query(default=20, ge=1, le=50), user: str = Depends(scoped_user)) -> dict:
    """Search stored exchange lists by company name, ticker or ISIN. Reads the local cache only."""
    _gate()
    return _call(lambda: _lst.search(country, exchange, q, limit))


@router.put("/listed/link")
def listed_link(req: LinkRequest, user: str = Depends(scoped_user)) -> dict:
    _gate()
    return _call(lambda: _lst.link(_store(), user, req.model_dump()))


@router.post("/listed/refresh")
def listed_refresh(req: RefreshRequest, user: str = Depends(scoped_user)) -> dict:
    """Re-reads the stored statements, prices, history, ratios, sector comparison and public signals of the linked company into its public section."""
    _gate()
    return _call(lambda: _lst.refresh(_store(), user, tuple(req.scope)))


@router.get("/listed/public")
def listed_public(user: str = Depends(scoped_user)) -> dict:
    """The company's public section: official statements, market data, calculated ratios, sector comparison and public signals, each with source, period, retrieval date and currency."""
    _gate()
    return _call(lambda: _lst.get_public(_store(), user))


@router.get("/listed/history")
def listed_history(years: int = Query(default=5), user: str = Depends(scoped_user)) -> dict:
    """Per-year analysis of the stored official annual statements for 3, 5 or 10 years (fewer when the statements are not available)."""
    _gate()
    if years not in (3, 5, 10):
        raise HTTPException(status_code=422, detail="years must be 3, 5 or 10")
    public = _call(lambda: _lst.get_public(_store(), user))
    return _lst.history(public, years)


@router.post("/listed/populate")
def listed_populate(req: PopulateRequest, user: str = Depends(scoped_user)) -> dict:
    """Copies compatible OFFICIAL annual figures into the Financial Health, KPI (revenue and disclosed costs) and Cash Flow modules as ``origin: official``.
    Internal data is never overwritten unless ``replace`` is true; internal management metrics are never filled from public data."""
    _gate()
    return _call(lambda: _lst.populate(_store(), user, req.modules, req.replace, req.includeMarketValue, req.years))


@router.put("/listed/settings")
def listed_settings(req: SettingsRequest, user: str = Depends(scoped_user)) -> dict:
    _gate()
    return _call(lambda: _lst.set_settings(_store(), user, req.autoRefresh))
