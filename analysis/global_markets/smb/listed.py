"""Publicly listed companies inside My Company: public data from the EXISTING BIAP Global market infrastructure, kept apart from the company's own data.

* Reuse, no duplicate database: markets come from ``country_packs``, search from the existing instrument search of ``global_routes``, statements from the
  stored fundamentals snapshots (``cached_fundamentals``; US filers additionally from the raw SEC EDGAR companyfacts kept by ``cached_sec_edgar``),
  prices/market cap/performance/ratios from ``cached_market`` + the stored daily history, sector comparison from the stored same-exchange scan sample,
  public signals from the existing agents. Everything is read IN-PROCESS under ``cache_only()`` + ``user_request()``: no HTTP self-call, no network.
* Public data lives ONLY in the company file under ``public``. Confidential internal datasets are never read here, never sent to a market provider and never
  written into ``public``. The global market code must never import this package (a test scans for it).
* Every dataset carries source, reporting period, retrieval date, currency and ``kind`` (official / market / calculated / estimated / provider / manual).
  A figure that cannot be served is listed under ``unavailable`` with the reason; nothing is invented, estimated silently or set to zero.
"""
from __future__ import annotations

import json
import statistics
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

from . import listed_map as lm
from .companies import type_of
from .history import record_history

SIGNAL_LABEL = "public signal - not management advice"
AUTO_MODES = ("off", "daily", "weekly")
STALE_AFTER = {"daily": timedelta(hours=24), "weekly": timedelta(days=7)}
PROVENANCE_LEGEND = {
    "official": "Official financial statement: a figure tagged in a regulatory filing (SEC EDGAR, ESEF/OAM, national registers).",
    "market": "Market data: a quoted price, market capitalisation or return from the stored exchange/market feed.",
    "calculated": "Calculated result: computed by BIAP from the stated inputs with the stated formula.",
    "estimated": "Estimated result: a model estimate. The public-data layer produces none; estimates appear only in the forecast module and are labelled there.",
    "provider": "Provider value: reported by the BIAP market layer or the filing itself (not recomputed here).",
    "manual": "Manually entered internal company data: your own confidential figures, shown only in your own modules, never in the public section.",
    "unavailable": "Missing or unavailable: the source does not provide it (reason given). It is never replaced by zero or by an estimate.",
}


class ListedError(ValueError):
    """Bad listed-company request (422)."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: Optional[datetime] = None) -> str:
    return (dt or _now()).isoformat(timespec="seconds")


def _num(v: Any) -> Optional[float]:
    return lm._num(v)


# ------------------------------------------------------------------------------------------------------------------ in-process access
class _MarketContext:
    """Cache-only, stored-lists-only context of the existing request modes (no network, no live download)."""

    def __enter__(self):
        from global_markets.request_mode import cache_only, user_request
        self._a, self._b = user_request(), cache_only()
        self._a.__enter__()
        self._b.__enter__()
        return self

    def __exit__(self, *exc):
        self._b.__exit__(*exc)
        self._a.__exit__(*exc)
        return False


def markets() -> dict:
    """Every implemented market of the existing country registry, with its exchanges and trading currency."""
    from global_markets.country_packs import country_catalog
    out = []
    for p in country_catalog():
        if not p.get("enabled"):
            continue
        out.append({"country": p["country"], "name": p["name"],
                    "exchanges": [{"code": e["code"], "label": e["label"], "currency": (e.get("currencies") or [None])[0], "mic": e.get("mic")} for e in p["exchanges"]]})
    return {"countries": out, "source": "BIAP Global country registry (country_packs)"}


def _exchange_codes(country: str) -> list:
    from global_markets.country_packs import get_country_pack
    return [e.code for e in get_country_pack(country).exchanges]


def search(country: str, exchange: Optional[str], q: str, limit: int = 20) -> dict:
    """Search by name, ticker or ISIN with the existing instrument search of the Global routes (stored exchange lists only)."""
    q = (q or "").strip()
    if len(q) < 2:
        raise ListedError("the search text needs at least 2 characters")
    country = (country or "").strip().upper()
    if len(country) != 2:
        raise ListedError("country must be a 2-letter code")
    from global_markets.country_packs import get_exchange
    try:
        codes = [get_exchange(country, exchange).code] if exchange else _exchange_codes(country)
    except KeyError as exc:
        raise ListedError(str(exc.args[0] if exc.args else exc)) from exc
    import global_routes as gr
    from fastapi import HTTPException
    results, warnings = [], []
    with _MarketContext():
        for code in codes:
            try:
                res = gr.global_instruments(country, code, q=q, limit=limit, offset=0)
            except HTTPException as exc:
                warnings.append(f"{country}/{code}: stored instrument list not available ({str(exc.detail)[:120]})")
                continue
            except Exception as exc:                                         # noqa: BLE001  one exchange failing must not hide the others
                warnings.append(f"{country}/{code}: search failed ({type(exc).__name__})")
                continue
            for i in res.get("instruments", []):
                results.append({"ticker": i.get("ticker"), "name": i.get("name"), "isin": i.get("isin"), "exchange": i.get("exchange"), "country": i.get("country"),
                                "currency": i.get("currency"), **({"sector": i["sector"]} if i.get("sector") else {})})
    if len(q) == 12 and q.isalnum() and q[:2].isalpha() and not any(r.get("isin") for r in results) and country == "US":
        warnings.append("US instrument lists carry no ISIN: search US companies by name or ticker")
    return {"results": results[:limit], "source": "BIAP Global stored exchange lists (local cache)", "warnings": warnings}


# ------------------------------------------------------------------------------------------------------------------ link / settings
def get_listing(profile: dict) -> Optional[dict]:
    lst = (profile or {}).get("listing")
    return lst if isinstance(lst, dict) and lst.get("ticker") else None


def _require_listed(profile: dict) -> None:
    if type_of(profile) != "listed":
        raise ListedError("this company is not a Publicly Listed Company: set the company type to listed first")


def link(store, scope: str, req: dict) -> dict:
    profile = store.get_profile(scope)
    _require_listed(profile)
    country, ticker = str(req.get("country") or "").upper(), str(req.get("ticker") or "").strip()
    from global_markets.country_packs import get_exchange
    try:
        spec = get_exchange(country, str(req.get("exchange") or ""))
    except KeyError as exc:
        raise ListedError(str(exc.args[0] if exc.args else exc)) from exc
    found = search(country, spec.code, ticker, limit=50) if len(ticker) >= 2 else {"results": []}
    key = lambda t: "".join(ch for ch in str(t).upper() if ch.isalnum())          # noqa: E731  class-share separators (VOLV.B / VOLV-B) are not identity
    hit = next((r for r in found["results"] if key(r["ticker"]) == key(ticker)), None)
    if hit is None:
        raise ListedError(f"{ticker} is not in the stored {country}/{spec.code} instrument list; pick a company from the search results")
    listing = {"country": country, "exchange": spec.code, "ticker": hit["ticker"], "isin": hit.get("isin") or req.get("isin"), "name": hit.get("name") or req.get("name"),
               "currency": hit.get("currency"), "mic": spec.mic, "linkedAt": _iso()}
    old = get_listing(profile)
    upd = {"listing": listing}
    if hit.get("sector") and not profile.get("sector"):
        upd["sector"] = str(hit["sector"])[:60]
    store.merge_profile(scope, upd)
    if old and (old.get("country"), old.get("exchange"), old.get("ticker")) != (country, spec.code, hit["ticker"]):
        # a different company: the previous public section describes another issuer and must not stay attached
        store.put_public(scope, {})
    return {"listing": listing}


def set_settings(store, scope: str, auto_refresh: str) -> dict:
    profile = store.get_profile(scope)
    _require_listed(profile)
    if auto_refresh not in AUTO_MODES:
        raise ListedError("autoRefresh must be off, daily or weekly")
    refresh = {**(profile.get("refresh") or {}), "autoRefresh": auto_refresh}
    store.merge_profile(scope, {"refresh": refresh})
    return {"autoRefresh": auto_refresh, "refresh": refresh}


# ------------------------------------------------------------------------------------------------------------------ statements
def _identity_ok(snap: dict, company) -> bool:
    ident = snap.get("identity") if isinstance(snap.get("identity"), dict) else {}
    return all(str(ident.get(k) or "").upper() == str(getattr(company, k)).upper() for k in ("country", "exchange", "ticker"))


def _snapshot_files(company) -> tuple[list, Optional[Path]]:
    """Stored fundamentals snapshots of this company (latest + dated history), read straight from the existing cache layout."""
    from global_markets.cached_fundamentals import PersistentFundamentalsProvider
    from global_markets.source_cache import data_root

    class _ReadOnly:                                    # PersistentFundamentalsProvider only needs an upstream id to build its paths; nothing is fetched
        provider_id = "read-only"
    directory = PersistentFundamentalsProvider(_ReadOnly(), data_dir=str(data_root()))._directory(company)
    paths = []
    if (directory / "latest.json").exists():
        paths.append(directory / "latest.json")
    if (directory / "history").is_dir():
        paths.extend(sorted((directory / "history").glob("*.json")))
    return paths, directory


def _source_of(snap: dict) -> dict:
    from global_markets.cached_fundamentals import _payload_official_sources
    rows = _payload_official_sources(snap)
    row = rows[0] if rows else None
    provider = (row or {}).get("provider") or str(snap.get("provider") or "").split("+")[0]
    return {"provider": provider, "type": (row or {}).get("source_type") or "non-official fundamentals", "url": (row or {}).get("source_url"),
            "documentId": (row or {}).get("source_id")}


def _statement_from_snapshot(snap: dict) -> Optional[dict]:
    from global_markets.cached_fundamentals import _REVOKED_OFFICIAL_PROVIDERS, _payload_official_sources
    if any(str(r.get("provider") or "").strip().lower() in _REVOKED_OFFICIAL_PROVIDERS for r in snap.get("sources") or [] if isinstance(r, dict)):
        return None
    fu = snap.get("fundamentals") if isinstance(snap.get("fundamentals"), dict) else {}
    period = str(snap.get("filingPeriodEnd") or fu.get("filing_period_end") or "")[:10]
    if lm._day(period) is None:
        return None
    items, basis = lm.snapshot_items(snap)
    if not items:
        return None
    official = bool(snap.get("officialEvidence")) and bool(_payload_official_sources(snap))
    ec = snap.get("evidenceContract") if isinstance(snap.get("evidenceContract"), dict) else {}
    raw = snap.get("raw_provider_fields") if isinstance(snap.get("raw_provider_fields"), dict) else {}
    src = _source_of(snap)
    return {"period": period, "fiscalYear": lm.fiscal_year_label(period), "periodType": "annual" if lm.has_income_statement(items) else "interim_balance_sheet",
            "currency": fu.get("reporting_currency"), "items": items, "itemBasis": basis, "kind": "official" if official else "provider", "official": official,
            "source": src, "retrievedAt": snap.get("fetchedAt"),
            "filing": {"observedAt": fu.get("filing_observed_at") or ec.get("filingDate"), "documentId": raw.get("oam_document_id") or src.get("documentId"),
                       "url": src.get("url")}}


def _sec_statements(company, latest_snapshot: Optional[dict]) -> Optional[dict]:
    """Multi-year annual + quarterly statements of a US filer from the stored raw SEC companyfacts (None when not stored)."""
    if str(company.country).upper() != "US" or not latest_snapshot:
        return None
    raw = latest_snapshot.get("raw_provider_fields") if isinstance(latest_snapshot.get("raw_provider_fields"), dict) else {}
    try:
        cik = int(raw.get("sec_cik"))
    except (TypeError, ValueError):
        return None
    from global_markets.cached_sec_edgar import CachedSECEdgarFundamentalsProvider
    from global_markets.sec_edgar import SEC_FACTS_BASE, SECEdgarFundamentalsProvider
    from global_markets.source_cache import read_json
    url = f"{SEC_FACTS_BASE}/CIK{cik:010d}.json"
    wrapper = read_json(CachedSECEdgarFundamentalsProvider._cache_path(object.__new__(CachedSECEdgarFundamentalsProvider), url), default=None)
    payload = wrapper.get("payload") if isinstance(wrapper, dict) else None
    if not isinstance(payload, dict):
        return None
    parsed = lm.us_statements(payload, SECEdgarFundamentalsProvider._annual_rows)
    src = {"provider": "sec-edgar-xbrl-cached", "type": "official_regulatory_xbrl", "url": url, "documentId": f"CIK{cik:010d}"}
    for kind in ("annual", "quarterly"):
        for st in parsed[kind]:
            st.update({"periodType": kind, "kind": "official", "official": True, "source": src, "retrievedAt": wrapper.get("fetchedAt"),
                       "filing": {"observedAt": st.get("filed"), "documentId": st.get("accession"), "url": url, "form": st.get("form")}})
            for k in ("filed", "accession", "form"):
                st.pop(k, None)
    return parsed


def read_statements(company) -> dict:
    """{annual:[...], quarterly:[...], unavailable:[...]} from the stored snapshots (+ raw SEC companyfacts for US filers). Newest first."""
    from global_markets.source_cache import read_json
    paths, _ = _snapshot_files(company)
    snaps = []
    for p in paths:
        d = read_json(p, default=None)
        if isinstance(d, dict) and _identity_ok(d, company):
            snaps.append(d)
    unavailable, undated = [], 0
    by_period: dict[str, dict] = {}
    for d in snaps:
        st = _statement_from_snapshot(d)
        if st is None:
            undated += 1
            continue
        cur = by_period.get(st["period"])
        rank = (st["official"], str(st.get("retrievedAt") or ""))
        if cur is None or rank > (cur["official"], str(cur.get("retrievedAt") or "")):
            by_period[st["period"]] = st
    if undated:
        unavailable.append({"item": "statements", "reason": f"{undated} stored snapshot(s) without a usable reporting period or figures were ignored"})
    annual = [s for s in by_period.values() if s["periodType"] == "annual"]
    quarterly = [s for s in by_period.values() if s["periodType"] != "annual"]
    latest = next((d for d in snaps if d is not None and (d.get("raw_provider_fields") or {}).get("sec_cik")), None)
    sec = _sec_statements(company, latest)
    if sec:
        have = {s["period"] for s in sec["annual"]}
        annual = sec["annual"] + [s for s in annual if s["period"] not in have]
        quarterly = sec["quarterly"] + [s for s in quarterly if s["period"] not in {q["period"] for q in sec["quarterly"]}]
    elif str(company.country).upper() == "US":
        unavailable.append({"item": "statements.multiYear", "reason": "the raw SEC EDGAR companyfacts file of this issuer is not in the local cache; only the stored annual snapshots are shown"})
    annual.sort(key=lambda s: s["period"], reverse=True)
    quarterly.sort(key=lambda s: s["period"], reverse=True)
    if not annual:
        unavailable.append({"item": "statements.annual", "reason": "no annual financial statement is stored for this company yet (the background filing job fetches it)"})
    if not any(q["periodType"] == "quarterly" for q in quarterly):
        unavailable.append({"item": "statements.quarterly", "reason": ("no 10-Q quarter is stored for this issuer" if str(company.country).upper() == "US"
                                                                   else "BIAP stores annual filing snapshots for this market; quarterly/interim income statements are not stored")})
    return {"annual": annual, "quarterly": quarterly, "unavailable": unavailable}


# ------------------------------------------------------------------------------------------------------------------ market
def _history_points(company) -> tuple[list, Optional[str]]:
    from global_markets.history_store import history_path
    from global_markets.source_cache import read_json
    folder = history_path(company, "x").parent
    best: list = []
    name = None
    for p in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        d = read_json(p, default=None)
        pts = [x for x in (d.get("points") if isinstance(d, dict) else None) or [] if isinstance(x, dict) and lm._day(x.get("date")) and _num(x.get("close")) is not None]
        if len(pts) > len(best):
            best, name = pts, p.stem
    best.sort(key=lambda x: x["date"])
    return best, name


def performance(points: list) -> dict:
    """Total change of the (adjusted) close over 1/3/5/10 years from the stored daily history; null + reason when the history does not reach back."""
    out: dict[str, Any] = {"1y": None, "3y": None, "5y": None, "10y": None, "reasons": {}}
    if not points:
        out["reasons"] = {k: "no stored daily price history" for k in ("1y", "3y", "5y", "10y")}
        return out
    use_adj = all(_num(p.get("adjusted_close")) is not None for p in points)
    val = lambda p: float(p["adjusted_close"] if use_adj else p["close"])               # noqa: E731
    last = points[-1]
    last_d, first_d = lm._day(last["date"]), lm._day(points[0]["date"])
    for years in (1, 3, 5, 10):
        key = f"{years}y"
        target = last_d - timedelta(days=round(365.25 * years))
        if first_d > target + timedelta(days=10):
            out["reasons"][key] = f"stored history starts {first_d.isoformat()}, which is after the {years}-year start date {target.isoformat()}"
            continue
        base = min((p for p in points if lm._day(p["date"]) >= target - timedelta(days=10)), key=lambda p: abs((lm._day(p["date"]) - target).days))
        if val(base) <= 0:
            out["reasons"][key] = "base price is not positive"
            continue
        out[key] = round((val(last) / val(base) - 1.0) * 100.0, 2)
    out["basis"] = "adjusted close (splits and dividends)" if use_adj else "close (not adjusted)"
    out["asOf"] = last["date"]
    return out


def _monthly_series(points: list, months: int = 120) -> list:
    by_month: dict[str, dict] = {}
    for p in points:
        by_month[p["date"][:7]] = p
    rows = [{"date": p["date"], "close": round(float(p["close"]), 4), **({"adjustedClose": round(float(p["adjusted_close"]), 4)} if _num(p.get("adjusted_close")) is not None else {})}
            for _, p in sorted(by_month.items())]
    return rows[-months:]


def _evaluate_company(listing: dict):
    """The existing agents' own evaluation of the stored data for this listing: (evaluated tuple, GlobalCompany seed). Raises on an unlisted ticker."""
    import global_routes as gr
    from global_markets.runtime import build_registry
    from global_markets.service import _evaluate
    seed = gr._seed(gr.InstrumentRequest(country=listing["country"], exchange=listing["exchange"], ticker=listing["ticker"], isin=listing.get("isin")))
    return _evaluate(seed, build_registry()), seed


def _market_block(en, diag, points: list, retrieved: str, unavailable: list) -> dict:
    raw = en.raw_provider_fields or {}
    market: dict[str, Any] = {}
    src = {"provider": getattr(diag, "market_provider", None), "upstream": raw.get("market_upstream_provider"), "type": "public_daily_market_history",
           "cacheFetchedAt": raw.get("market_cached_at")}
    if en.price and en.price > 0:
        market["price"] = {"value": float(en.price), "asOf": en.price_observed_at, "currency": en.currency, "source": src, "kind": "market", "retrievedAt": raw.get("market_cached_at") or retrieved}
    else:
        market["price"] = {"unavailable": True, "reason": getattr(diag, "market_error", None) or "no verified price in the stored market copy"}
        unavailable.append({"item": "market.price", "reason": market["price"]["reason"]})
    if en.market_cap and en.market_cap > 0:
        market["marketCap"] = {"value": float(en.market_cap), "asOf": en.price_observed_at, "currency": en.currency, "source": src, "kind": "market", "basis": "provider",
                               "note": "BIAP market layer: price x share count (exchange or filing)"}
    elif en.price and en.shares_outstanding:
        market["marketCap"] = {"value": float(en.price) * float(en.shares_outstanding), "asOf": en.price_observed_at, "currency": en.currency, "kind": "calculated", "basis": "calculated",
                               "inputs": {"price": en.price, "sharesOutstanding": en.shares_outstanding}, "source": src}
    else:
        reason = "shares outstanding are not available in the stored copy (not disclosed in the cached filing and no exchange share count)" if en.price else "no price"
        market["marketCap"] = {"unavailable": True, "reason": reason}
        unavailable.append({"item": "market.marketCap", "reason": reason})
    for k, label in (("price_52w_high", "high52w"), ("price_52w_low", "low52w"), ("volatility_annualized_pct", "volatilityPct"), ("max_drawdown_pct", "maxDrawdownPct"),
                     ("return_1m_pct", "return1mPct"), ("return_3m_pct", "return3mPct"), ("return_6m_pct", "return6mPct"), ("beta", "beta")):
        v = _num(getattr(en, k, None))
        market[label] = {"value": v, "kind": "market", "asOf": en.price_observed_at} if v is not None else {"unavailable": True, "reason": "not in the stored market copy"}
    perf = performance(points)
    market["performance"] = {k: perf[k] for k in ("1y", "3y", "5y", "10y")} | {"reasons": perf["reasons"], "basis": perf.get("basis"), "asOf": perf.get("asOf"), "kind": "market"}
    for k, why in perf["reasons"].items():
        unavailable.append({"item": f"market.performance.{k}", "reason": why})
    market["history"] = _monthly_series(points)
    market["historyCoverage"] = {"from": points[0]["date"] if points else None, "to": points[-1]["date"] if points else None, "dailyPoints": len(points), "kind": "market"}
    return market


# ------------------------------------------------------------------------------------------------------------------ ratios
def _ratio(value, basis, inputs, period, unit, kind, note=None):
    out = {"value": round(float(value), 4), "basis": basis, "kind": kind, "inputs": inputs, "period": period, "unit": unit}
    if note:
        out["note"] = note
    return out


def _no(reason: str) -> dict:
    return {"unavailable": True, "reason": reason}


def compute_ratios(en, annual: list, market: dict) -> dict:
    """EPS, P/E, P/B, EV/EBITDA and dividend yield. Calculated here only when price and statement are in the same currency; otherwise the BIAP
    market layer's own value (which handles FX) is shown as basis 'provider'; otherwise unavailable with the reason."""
    st = next((s for s in annual if s.get("official")), None)
    items = (st or {}).get("items") or {}
    period, scur = (st or {}).get("period"), (st or {}).get("currency")
    price = market.get("price") if isinstance(market.get("price"), dict) and not market["price"].get("unavailable") else None
    pcur = price["currency"] if price else None
    same = bool(price and scur and pcur and str(pcur).upper() == str(scur).upper())
    cap = market.get("marketCap") if isinstance(market.get("marketCap"), dict) and not market["marketCap"].get("unavailable") else None
    out: dict[str, Any] = {}

    eps_val, eps_basis = None, None
    if _num(items.get("eps")) is not None:
        eps_val, eps_basis = items["eps"], "provider"
        out["eps"] = _ratio(items["eps"], "provider", {"eps": items["eps"]}, period, f"{scur}/share", "official", "reported in the official statement")
    elif _num(items.get("net_income")) is not None and _num(items.get("shares_outstanding")):
        eps_val, eps_basis = items["net_income"] / items["shares_outstanding"], "calculated"
        out["eps"] = _ratio(eps_val, "calculated", {"net_income": items["net_income"], "shares_outstanding": items["shares_outstanding"]}, period, f"{scur}/share", "calculated",
                            "net income / shares outstanding at period end")
    else:
        out["eps"] = _no("no reported EPS and no share count in the latest official statement" if st else "no official annual statement")

    if eps_val is not None and same:
        out["pe"] = _ratio(price["value"] / eps_val, "calculated", {"price": price["value"], "eps": eps_val, "priceAsOf": price["asOf"]}, period, "x", "calculated",
                           "price / EPS") if eps_val > 0 else _no("EPS is zero or negative: P/E is not meaningful")
    elif _num(en.pe) is not None and not same:
        out["pe"] = _ratio(en.pe, "provider", {"priceCurrency": pcur, "statementCurrency": scur, "priceAsOf": price and price["asOf"]}, period, "x", "calculated",
                           "BIAP market layer value (price and statement currencies differ; converted by the market layer)")
    else:
        out["pe"] = _no("price or EPS missing" if not same else "P/E not available")

    equity = _num(items.get("total_equity"))
    if cap and equity and same and str(cap["currency"]).upper() == str(scur).upper():
        out["pb"] = _ratio(cap["value"] / equity, "calculated", {"marketCap": cap["value"], "totalEquity": equity}, period, "x", "calculated", "market capitalisation / total equity") if equity > 0 \
            else _no("total equity is zero or negative: P/B is not meaningful")
    elif _num(en.pb) is not None:
        out["pb"] = _ratio(en.pb, "provider", {"priceCurrency": pcur, "statementCurrency": scur}, period, "x", "calculated", "BIAP market layer value")
    else:
        out["pb"] = _no("market capitalisation or total equity is not available" if not cap else "P/B not available")

    ebitda, debt, cash = _num(items.get("ebitda")), _num(items.get("total_debt")), _num(items.get("cash_and_equivalents"))
    if cap and same and ebitda and debt is not None and cash is not None and str(cap["currency"]).upper() == str(scur).upper():
        out["evEbitda"] = _ratio((cap["value"] + debt - cash) / ebitda, "calculated", {"marketCap": cap["value"], "totalDebt": debt, "cash": cash, "ebitda": ebitda}, period, "x", "calculated",
                                 "(market capitalisation + total debt - cash) / EBITDA") if ebitda > 0 else _no("EBITDA is zero or negative: EV/EBITDA is not meaningful")
    elif _num(en.ev_ebitda) is not None:
        out["evEbitda"] = _ratio(en.ev_ebitda, "provider", {"priceCurrency": pcur, "statementCurrency": scur}, period, "x", "calculated", "BIAP market layer value")
    else:
        missing = [n for n, v in (("market capitalisation", cap), ("EBITDA", ebitda), ("total debt", debt), ("cash", cash)) if not v and v != 0]
        out["evEbitda"] = _no("not available: " + ", ".join(missing) if missing else "EV/EBITDA not available")

    dps = _num(items.get("dividend_per_share"))
    if price and dps is not None and same:
        out["dividendYield"] = _ratio(dps / price["value"] * 100.0, "calculated", {"dividendPerShare": dps, "price": price["value"], "priceAsOf": price["asOf"]}, period, "%", "calculated",
                                      "dividend per share / price")
    elif _num(en.dividend_yield_pct) is not None:
        out["dividendYield"] = _ratio(en.dividend_yield_pct, "provider", {"priceCurrency": pcur, "statementCurrency": scur}, period, "%", "calculated", "BIAP market layer value")
    else:
        out["dividendYield"] = _no("no dividend per share disclosed in the stored statement" if dps is None else "price not available")
    return out


# ------------------------------------------------------------------------------------------------------------------ sector comparison
def sector_block(en, annual: list, unavailable: list) -> dict:
    from global_markets.service import _benchmark_sector
    from global_markets.source_cache import data_root, read_json
    from global_markets.issuer import issuer_key_of
    sector, label = _benchmark_sector(en)
    raw = en.raw_provider_fields or {}
    out: dict[str, Any] = {"name": en.sector or sector or None, "industry": en.industry, "source": raw.get("sector_source") or ("BIAP sector reference / exchange classification" if en.sector else label),
                           "kind": "provider"}
    if not out["name"]:
        reason = "no sector classification is stored for this company"
        out["comparison"] = _no(reason)
        unavailable.append({"item": "sector", "reason": reason})
        return out
    cslug = "".join(ch for ch in en.country.upper() if ch.isalnum() or ch in "-_")
    xslug = "".join(ch for ch in en.exchange.upper() if ch.isalnum() or ch in "-_")
    wrapper = read_json(data_root() / "scan-cache" / cslug / f"{xslug}.json", default=None)
    rows = (wrapper.get("payload") or {}).get("deepResults") if isinstance(wrapper, dict) and isinstance(wrapper.get("payload"), dict) else None
    if not isinstance(rows, list):
        reason = "no stored same-exchange peer sample (scan cache) for this exchange"
        out["comparison"] = _no(reason)
        unavailable.append({"item": "sector.comparison", "reason": reason})
        return out
    peers = []
    for r in rows:
        c = r.get("company") if isinstance(r, dict) else None
        if not isinstance(c, dict) or str(c.get("ticker") or "").upper() == en.ticker.upper() or issuer_key_of(c) == issuer_key_of(en):
            continue
        peers.append(c)
    target = (out["name"] or "").strip().casefold()
    same_sector = [c for c in peers if str(c.get("sector") or "").strip().casefold() == target]

    def metric(c, name):
        if name == "netMarginPct":
            ni, rev = _num(c.get("net_income")), _num(c.get("revenue"))
            return ni / rev * 100.0 if ni is not None and rev and rev > 0 else None
        v = _num(c.get({"pe": "pe", "pb": "pb", "evEbitda": "ev_ebitda", "dividendYieldPct": "dividend_yield_pct"}[name]))
        return v if v is not None and (v > 0 or name == "dividendYieldPct") else None

    own = {"pe": en.pe, "pb": en.pb, "evEbitda": en.ev_ebitda, "dividendYieldPct": en.dividend_yield_pct}
    st = next((s for s in annual if s.get("official")), None)
    if st and _num(st["items"].get("net_income")) is not None and _num(st["items"].get("revenue")):
        own["netMarginPct"] = st["items"]["net_income"] / st["items"]["revenue"] * 100.0
    metrics = []
    for name in ("pe", "pb", "evEbitda", "dividendYieldPct", "netMarginPct"):
        sv = [m for m in (metric(c, name) for c in same_sector) if m is not None]
        mv = [m for m in (metric(c, name) for c in peers) if m is not None]
        item = {"metric": name, "company": None if _num(own.get(name)) is None else round(float(own[name]), 4), "basis": "calculated", "kind": "calculated"}
        if len(sv) >= 3:
            item.update({"sectorMedian": round(statistics.median(sv), 4), "sectorPeers": len(sv)})
        else:
            item.update({"sectorMedian": None, "sectorPeers": len(sv), "sectorReason": "fewer than 3 same-sector peers with a valid value"})
        if len(mv) >= 5:
            item.update({"marketMedian": round(statistics.median(mv), 4), "marketPeers": len(mv)})
        else:
            item.update({"marketMedian": None, "marketPeers": len(mv), "marketReason": "fewer than 5 same-exchange peers with a valid value"})
        metrics.append(item)
    out["comparison"] = {"metrics": metrics, "asOf": wrapper.get("cachedAt"), "peerSample": f"stored {en.country}/{en.exchange} scan sample, excluding the company itself",
                         "sectorPeers": len(same_sector), "marketPeers": len(peers), "kind": "calculated",
                         "note": "Medians of a stored peer sample; indicative, and the sample date is shown."}
    return out


# ------------------------------------------------------------------------------------------------------------------ public signals (read-only)
def signals_block(evaluated, unavailable: list) -> dict:
    en = evaluated[0]
    out: dict[str, Any] = {"label": SIGNAL_LABEL, "kind": "public_signal"}
    try:
        from global_markets.service import _analysis_payload
        res = _analysis_payload(*evaluated)
        out["agentConsensus"] = {"call": res.get("call"), "score": res.get("score"), "confidence": res.get("confidence"), "evidenceStatus": (res.get("evidence") or {}).get("status"),
                                 "agents": [{"agent": s.get("agent"), "vote": s.get("vote"), "confidence": s.get("confidence"), "reasoning": s.get("reasoning")} for s in res.get("signals", [])],
                                 "label": SIGNAL_LABEL, "computedAt": _iso(), "basis": "BIAP Global agents on stored public data"}
    except Exception as exc:                                                                   # noqa: BLE001
        out["agentConsensus"] = _no(f"the BIAP agents could not evaluate this company from stored data ({type(exc).__name__})")
        unavailable.append({"item": "signals.agentConsensus", "reason": out["agentConsensus"]["reason"]})
    try:
        from global_markets import risk_agent, risk_inputs
        if not risk_agent.enabled():
            out["risk"] = _no("the BIAP Risk Agent is not enabled on this server")
        else:
            conf = risk_inputs.load_config()
            r = risk_agent.assess(en, fx=risk_inputs.statement_fx(en), scale=risk_inputs.statement_scale(en, conf), config=conf)
            out["risk"] = {"level": r.get("level"), "status": r.get("status"), "reasons": list(r.get("reasons") or [])[:6], "watch": list(r.get("watch") or [])[:6],
                           "calibration": r.get("calibration"), "advisoryOnly": True, "label": SIGNAL_LABEL, "computedAt": _iso()}
    except Exception as exc:                                                                   # noqa: BLE001
        out["risk"] = _no(f"the BIAP Risk Agent could not assess this company from stored data ({type(exc).__name__})")
    if out["risk"].get("unavailable"):
        unavailable.append({"item": "signals.risk", "reason": out["risk"]["reason"]})
    return out


# ------------------------------------------------------------------------------------------------------------------ refresh / read
def refresh(store, scope: str, scopes=("statements", "market")) -> dict:
    profile = store.get_profile(scope)
    _require_listed(profile)
    listing = get_listing(profile)
    if not listing:
        raise ListedError("link a listed company first (PUT /listed/link)")
    scopes = tuple(scopes or ("statements", "market"))
    if any(s not in ("statements", "market") for s in scopes):
        raise ListedError("scope may contain statements and market")
    unavailable: list = []
    retrieved = _iso()
    old = store.get_public(scope) if (store.get_public(scope).get("listing") or {}).get("ticker") == listing["ticker"] else {}
    public: dict[str, Any] = {k: old[k] for k in ("statements", "cashflowStatements", "market", "ratios", "sector", "signals") if k in old}
    evaluated, seed = None, None
    with _MarketContext():
        try:
            evaluated, seed = _evaluate_company(listing)
        except Exception as exc:                                                               # noqa: BLE001
            detail = getattr(exc, "detail", None) or str(exc)
            unavailable.append({"item": "market", "reason": f"the stored market data of {listing['country']}/{listing['exchange']}/{listing['ticker']} could not be evaluated: {str(detail)[:200]}"})
            from global_markets.service import instrument_seed
            try:
                seed = instrument_seed(country=listing["country"], exchange=listing["exchange"], ticker=listing["ticker"], isin=listing.get("isin"))
            except Exception:                                                                  # noqa: BLE001
                seed = None
        company = evaluated[0] if evaluated else seed
        if "statements" in scopes and company is not None:
            st = read_statements(company)
            unavailable.extend(st["unavailable"])
            public["statements"] = {"annual": st["annual"], "quarterly": st["quarterly"]}
            public["cashflowStatements"] = [{"period": s["period"], "fiscalYear": s["fiscalYear"], "currency": s["currency"], "kind": s["kind"], "source": s["source"],
                                              "retrievedAt": s["retrievedAt"], "items": {k: v for k, v in s["items"].items() if k in ("operating_cash_flow", "investing_cash_flow", "financing_cash_flow", "capex", "free_cash_flow", "cash_and_equivalents")},
                                              "itemBasis": {k: v for k, v in s["itemBasis"].items() if k in ("operating_cash_flow", "investing_cash_flow", "financing_cash_flow", "capex", "free_cash_flow", "cash_and_equivalents")}}
                                             for s in st["annual"] if any(k in s["items"] for k in ("operating_cash_flow", "investing_cash_flow", "financing_cash_flow"))]
            if not public["cashflowStatements"]:
                unavailable.append({"item": "cashflowStatements", "reason": "no cash-flow statement figure is stored for this company"})
        if "market" in scopes and evaluated is not None:
            en, diag = evaluated[0], evaluated[1]
            points, _name = _history_points(en)
            public["market"] = _market_block(en, diag, points, retrieved, unavailable)
            public["sector"] = sector_block(en, (public.get("statements") or {}).get("annual", []), unavailable)
            public["signals"] = signals_block(evaluated, unavailable)
        if evaluated is not None:
            public["ratios"] = compute_ratios(evaluated[0], (public.get("statements") or {}).get("annual", []), public.get("market") or {})
        else:
            why = "market data could not be evaluated for this company, so ratios that need a price are unavailable"
            public["ratios"] = {k: _no(why) for k in ("eps", "pe", "pb", "evEbitda", "dividendYield")}
        for k, v in public["ratios"].items():
            if v.get("unavailable"):
                unavailable.append({"item": f"ratios.{k}", "reason": v["reason"]})
    public.update({"listing": listing, "retrievedAt": retrieved, "schemaVersion": 1, "provenanceLegend": PROVENANCE_LEGEND, "unavailable": unavailable,
                   "dataNote": "Public data from stored BIAP Global sources. Confidential internal data is never part of this section."})
    refresh_meta = {**(profile.get("refresh") or {}), "lastAt": retrieved, "lastStatus": "partial" if unavailable else "ok"}
    store.put_public(scope, public, profile_updates={"refresh": refresh_meta})
    record_history(store, scope, "listed", None, f"Public data refreshed for {listing['ticker']} ({listing['exchange']})")
    ann, qtr = (public.get("statements") or {}).get("annual", []), (public.get("statements") or {}).get("quarterly", [])
    mk = public.get("market") or {}
    return {"statements": {"annual": len(ann), "quarterly": len(qtr)},
            "market": {"price": bool(mk.get("price") and not mk["price"].get("unavailable")), "marketCap": bool(mk.get("marketCap") and not mk["marketCap"].get("unavailable")),
                       "performance": [k for k in ("1y", "3y", "5y", "10y") if (mk.get("performance") or {}).get(k) is not None], "historyPoints": (mk.get("historyCoverage") or {}).get("dailyPoints", 0)},
            "unavailable": unavailable, "retrievedAt": retrieved, "scope": list(scopes)}


def is_stale(refresh_meta: dict, now: Optional[datetime] = None) -> bool:
    mode = (refresh_meta or {}).get("autoRefresh") or "off"
    if mode not in STALE_AFTER:
        return False
    last = (refresh_meta or {}).get("lastAt")
    try:
        at = datetime.fromisoformat(str(last).replace("Z", "+00:00"))
    except ValueError:
        return True
    return ((now or _now()) - (at if at.tzinfo else at.replace(tzinfo=timezone.utc))) > STALE_AFTER[mode]


def get_public(store, scope: str) -> dict:
    """The stored public section. Lazy auto-refresh: with autoRefresh on and the data older than the interval, a read refreshes first (no timer anywhere).
    A refresh failure never breaks the read: the stored data is returned with ``autoRefresh.error``."""
    profile = store.get_profile(scope)
    ctype = type_of(profile)
    listing = get_listing(profile)
    meta = dict(profile.get("refresh") or {})
    auto: dict[str, Any] = {"mode": meta.get("autoRefresh") or "off", "lastAt": meta.get("lastAt"), "lastStatus": meta.get("lastStatus"), "ran": False}
    if ctype == "listed" and listing and is_stale(meta):
        try:
            refresh(store, scope)
            auto["ran"] = True
        except Exception as exc:                                                               # noqa: BLE001
            auto["error"] = f"automatic refresh failed: {str(exc)[:160]}"
        meta = dict(store.get_profile(scope).get("refresh") or {})
        auto.update({"lastAt": meta.get("lastAt"), "lastStatus": meta.get("lastStatus")})
    public = store.get_public(scope)
    base = {"companyType": ctype, "listing": listing, "autoRefresh": auto, "provenanceLegend": PROVENANCE_LEGEND, "refreshActive": ctype == "listed"}
    if not public:
        reason = "no public data stored yet: run a refresh" if listing else "no listed company is linked yet"
        return {**base, "statements": {"annual": [], "quarterly": []}, "cashflowStatements": [], "market": {}, "ratios": {}, "sector": {}, "signals": {},
                "unavailable": [{"item": "public", "reason": reason}], "retrievedAt": None}
    return {**public, **base, "provenanceLegend": PROVENANCE_LEGEND}


# ------------------------------------------------------------------------------------------------------------------ history analysis
def _pct(a, b) -> Optional[float]:
    return None if a is None or b in (None, 0) else (a / b - 1.0) * 100.0


def history(public: dict, years: int) -> dict:
    """Per-year analysis of the stored official annual statements for the last ``years`` fiscal years (subject to availability)."""
    annual = [s for s in (public.get("statements") or {}).get("annual", []) if s.get("official")]
    annual = sorted(annual, key=lambda s: s["period"], reverse=True)
    window = annual[:years]
    base_row = annual[years] if len(annual) > years else None
    notes = []
    if len(window) < years:
        notes.append(f"only {len(window)} official annual statement(s) are available; {years} were requested")
    rows = []
    chrono = list(reversed(window))
    # growth needs the preceding year: the chronologically first row has none unless a (years+1)th statement exists
    sequence = ([base_row] if base_row else []) + chrono
    for idx, st in enumerate(sequence):
        if base_row and idx == 0:
            continue
        it = st["items"]
        before = sequence[idx - 1] if idx > 0 else None
        gap_ok = bool(before and lm._day(before["period"]) and lm._day(st["period"]) and 330 <= (lm._day(st["period"]) - lm._day(before["period"])).days <= 400)
        prev_items = before["items"] if gap_ok else {}

        def g(name):
            return _pct(it.get(name), prev_items.get(name)) if gap_ok and it.get(name) is not None and prev_items.get(name) not in (None,) and prev_items.get(name) > 0 else None

        def ratio(n, d, pct=False):
            a, b = it.get(n), it.get(d)
            return None if a is None or not b or b <= 0 else (a / b * (100.0 if pct else 1.0))
        rev = it.get("revenue")
        row = {"fiscalYear": st["fiscalYear"], "period": st["period"], "currency": st.get("currency"), "kind": "calculated",
               "revenue": rev, "netIncome": it.get("net_income"), "operatingCashFlow": it.get("operating_cash_flow"), "eps": it.get("eps"),
               "revenueGrowthPct": g("revenue"), "netIncomeGrowthPct": g("net_income"), "epsGrowthPct": g("eps"),
               "grossMarginPct": ratio("gross_profit", "revenue", True), "operatingMarginPct": ratio("operating_income", "revenue", True),
               "netMarginPct": ratio("net_income", "revenue", True), "roePct": ratio("net_income", "total_equity", True), "roaPct": ratio("net_income", "total_assets", True),
               "currentRatio": ratio("current_assets", "current_liabilities"), "debtToEquity": ratio("total_debt", "total_equity"),
               "liabilitiesToAssets": ratio("total_liabilities", "total_assets"), "cashConversion": ratio("operating_cash_flow", "net_income")}
        row["unavailable"] = {k: "an input is not disclosed or the previous fiscal year is not stored" for k, v in row.items()
                              if k.endswith(("Pct", "Ratio", "Equity", "Assets", "Conversion")) and v is None}
        rows.append(row)
    rows.sort(key=lambda r: r["period"], reverse=True)
    summary: dict[str, Any] = {}
    with_rev = [r for r in reversed(rows) if r["revenue"] and r["revenue"] > 0]
    if len(with_rev) >= 2:
        a, b = with_rev[0], with_rev[-1]
        span = (lm._day(b["period"]) - lm._day(a["period"])).days / 365.25
        if span > 0.5:
            summary["revenueCagrPct"] = round(((b["revenue"] / a["revenue"]) ** (1.0 / span) - 1.0) * 100.0, 2)
            summary["revenueCagrFrom"], summary["revenueCagrTo"] = a["fiscalYear"], b["fiscalYear"]
    for key in ("netMarginPct", "roePct", "operatingMarginPct"):
        vals = [r[key] for r in rows if r[key] is not None]
        if vals:
            summary["average" + key[0].upper() + key[1:]] = round(sum(vals) / len(vals), 2)
    return {"requestedYears": years, "yearsAvailable": len(window), "from": chrono[0]["fiscalYear"] if chrono else None, "to": chrono[-1]["fiscalYear"] if chrono else None,
            "rows": rows, "summary": {**summary, "kind": "calculated"}, "notes": notes,
            "formulas": {"revenueGrowthPct": "revenue / previous fiscal year revenue - 1", "netMarginPct": "net income / revenue", "roePct": "net income / year-end total equity",
                         "roaPct": "net income / year-end total assets", "currentRatio": "current assets / current liabilities", "debtToEquity": "total debt / total equity",
                         "cashConversion": "operating cash flow / net income", "revenueCagrPct": "(last revenue / first revenue)^(1 / years between period ends) - 1"},
            "source": "official annual statements stored in the public section", "kind": "calculated"}


# ------------------------------------------------------------------------------------------------------------------ populate
def populate(store, scope: str, modules: Optional[list] = None, replace: Any = False, include_market_value: bool = False, years: int = 10) -> dict:
    """Copies compatible OFFICIAL annual figures into module datasets (origin official). Internal data is never overwritten unless ``replace``:
    ``True`` (every selected module) or a list of module ids the owner explicitly agreed to replace."""
    from . import fields
    profile = store.get_profile(scope)
    _require_listed(profile)
    public = store.get_public(scope)
    annual = [s for s in (public.get("statements") or {}).get("annual", []) if s.get("official")]
    populated, skipped = [], []
    req = list(modules) if modules else list(lm.POPULATE_MODULES)
    for m in req:
        if m in lm.NEVER_POPULATED:
            skipped.append({"module": m, "reason": lm.NEVER_REASON})
        elif m not in lm.POPULATE_MODULES:
            skipped.append({"module": m, "reason": "unknown module"})
    targets = [m for m in req if m in lm.POPULATE_MODULES]
    allowed = set(targets) if replace is True else {m for m in (replace or []) if isinstance(m, str)} if isinstance(replace, (list, tuple, set)) else set()
    replace = bool(allowed)                                                                    # the currency rule below applies when any replacement was agreed
    if not annual:
        return {"populated": [], "skipped": skipped + [{"module": m, "reason": "no official annual statement is stored: refresh the public data first"} for m in targets]}
    annual = annual[:max(1, int(years))]
    currencies = {s.get("currency") for s in annual if s.get("currency")}
    scur = annual[0].get("currency")
    cur = profile.get("currency")
    all_ds = store.load(scope).get("datasets") or {}
    internal_exists = any(ds.get("origin") != "official" and ds.get("rows") for ds in all_ds.values())
    if scur and cur and scur != cur:
        if internal_exists and not replace:
            return {"populated": [], "skipped": skipped + [{"module": m, "reason": f"the statements are in {scur} but this company is kept in {cur} and holds internal data: official figures are never converted. "
                                                                                    f"Change the company currency first, or populate into a company kept in {scur}"} for m in targets]}
        if not internal_exists:
            store.merge_profile(scope, {"currency": scur})
            cur = scur
    if len(currencies) > 1:
        annual = [s for s in annual if s.get("currency") == scur]
        skipped.append({"module": "all", "reason": f"statements in more than one currency ({', '.join(sorted(map(str, currencies)))}); only {scur} years were used and nothing was converted"})
    for m in targets:
        if m not in fields.MODULES:                                              # the cashflow module is added by another work stream: skip until it exists
            skipped.append({"module": m, "reason": "this module is not available in this version"})
            continue
        existing = all_ds.get(m)
        if existing and existing.get("rows") and existing.get("origin") != "official" and m not in allowed:
            skipped.append({"module": m, "reason": "internal data exists for this module. Official figures never overwrite it; send replace=true to replace your data explicitly"})
            continue
        cols = {c.name: c.required for c in fields.MODULES[m].columns}
        rows, skip_rows = lm.rows_for(m, annual, cols, scur or cur)
        skipped.extend({"module": m, "period": s["period"], "reason": s["reason"]} for s in skip_rows)
        if m == "risk" and include_market_value and rows and "market_value_equity" in cols:
            cap = (public.get("market") or {}).get("marketCap") or {}
            if cap.get("value") and str(cap.get("currency")).upper() == str(scur).upper():
                rows = sorted(rows, key=lambda r: r["period"], reverse=True)
                rows[0]["market_value_equity"] = float(cap["value"])
        if not rows:
            skipped.append({"module": m, "reason": "no year discloses every required field for this module"})
            continue
        rows.sort(key=lambda r: r["period"])
        src = annual[0].get("source") or {}
        mapping = {"risk": lm.RISK_MAP, "kpi": lm.KPI_MAP, "cashflow": lm.CASHFLOW_MAP}[m]
        calc = {}
        for st in annual:
            hit = sorted(f for f, it in mapping.items() if st["fiscalYear"] in {r["period"] for r in rows} and (st.get("itemBasis") or {}).get(it) == "calculated" and f in next(r for r in rows if r["period"] == st["fiscalYear"]))
            if hit:
                calc[st["fiscalYear"]] = hit
        extra = {"origin": "official", "currency": scur or cur, "official": {"listing": public.get("listing"), "retrievedAt": public.get("retrievedAt"), "mappingVersion": lm.MAPPING_VERSION,
                                                                          "source": src, "periods": [r["period"] for r in rows], "periodEnds": {s["fiscalYear"]: s["period"] for s in annual if s["fiscalYear"] in {r["period"] for r in rows}},
                                                                          "calculatedFields": calc, "marketValueIncluded": bool(include_market_value and m == "risk"), "replacedInternal": bool(existing and existing.get("origin") != "official")}}
        store.put_dataset(scope, m, rows, source="official", confirmed=True, extra=extra)
        populated.append({"module": m, "rows": len(rows), "periodRange": [rows[0]["period"], rows[-1]["period"]], "origin": "official", "currency": scur or cur})
        record_history(store, scope, "listed", m, f"Official annual figures populated into {fields.MODULES[m].en} ({len(rows)} rows)")
    return {"populated": populated, "skipped": skipped}
