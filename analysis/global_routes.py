"""FastAPI routes for BIAP Global.

Global routes are isolated from the existing Iran `/stock/*` contract. They can
evolve independently while the Iran production endpoints stay intact.
"""
from __future__ import annotations

from dataclasses import asdict, replace
import os
import re
from typing import Optional

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from global_markets import agent_scope, decision_accuracy, decision_logic, decision_overlay, performance_agent, risk_agent
from global_markets.broker_catalog import broker_readiness
from global_markets.country_packs import country_catalog, get_exchange
from global_markets.credit_scoring import score_individual_credit
from global_markets.models import InvestorProfile
from global_markets.request_mode import NOT_YET_AVAILABLE, cache_only
from global_markets.service import UnsupportedInstrument
from global_markets.runtime import build_registry
from global_markets.scan_gate import GATE as SCAN_GATE, ScanFailure
from global_markets.scan_service import scan_global_market, scan_global_top10
from global_markets.service import analyze_company, instrument_seed, portfolio_from_instruments
from global_markets.source_catalog import SOURCE_PLANS, requirements_payload

router = APIRouter(prefix="/global", tags=["BIAP Global"])


class InstrumentRequest(BaseModel):
    country: str = Field(min_length=2, max_length=2)
    exchange: str = Field(min_length=2, max_length=64)
    ticker: str = Field(min_length=1, max_length=64)
    name: Optional[str] = Field(default=None, max_length=200)
    currency: Optional[str] = Field(default=None, min_length=3, max_length=3)
    # Catalog providers sometimes return entitlement sentinel text instead of an
    # identifier. Accept the transport value here and sanitize it before it can
    # become issuer evidence; this keeps old cached snapshots from breaking the
    # analysis endpoint while still refusing to trust malformed identifiers.
    isin: Optional[str] = Field(default=None, max_length=64)
    lei: Optional[str] = Field(default=None, max_length=64)


class ScanRequest(BaseModel):
    country: str = Field(min_length=2, max_length=2)
    exchange: str = Field(min_length=2, max_length=64)
    topN: int = Field(default=10, ge=1, le=50)
    discoveryLimit: int = Field(default=5000, ge=10, le=5000)
    # One interactive call advances the persistent analysis queue by at most
    # this many companies; it is NOT a cap on how many companies get analyzed.
    batchLimit: int = Field(default=10, ge=1, le=100)
    # Legacy field from app versions <= 0.3.21 that sent deepLimit=75. It used to
    # be a hidden cap; it is now only a hint for the batch size and is bounded.
    deepLimit: Optional[int] = Field(default=None, ge=1, le=200)


class GlobalTop10Request(BaseModel):
    topN: int = Field(default=10, ge=1, le=25)
    maxAgeHours: float = Field(default=30.0, ge=0, le=36)


class PortfolioProfileRequest(BaseModel):
    capital: float = Field(gt=0)
    baseCurrency: str = Field(min_length=3, max_length=3)
    riskTolerance: str = Field(default="medium", min_length=2, max_length=32)
    horizon: str = Field(default="5y", min_length=1, max_length=32)
    allowedCountries: list[str] = Field(default_factory=list, max_length=40)
    allowedExchanges: list[str] = Field(default_factory=list, max_length=80)
    maxPositionPct: float = Field(default=10.0, gt=0, le=100)
    maxCountryPct: float = Field(default=40.0, gt=0, le=100)
    maxSectorPct: float = Field(default=30.0, gt=0, le=100)
    minCashReservePct: float = Field(default=10.0, ge=0, lt=100)
    maxPositions: int = Field(default=10, ge=1, le=50)
    objectives: list[str] = Field(default_factory=list, max_length=12)
    liquidityNeed: str = Field(default="medium", min_length=2, max_length=32)
    maxDrawdownComfortPct: Optional[float] = Field(default=None, ge=0, le=100)


class PortfolioRequest(BaseModel):
    profile: PortfolioProfileRequest
    instruments: list[InstrumentRequest] = Field(min_length=1, max_length=50)
    fxToBase: dict[str, float] = Field(default_factory=dict)


class IndividualCreditRequest(BaseModel):
    paymentOnTimeRatio: float = Field(ge=0, le=1)
    creditUtilization: float = Field(ge=0)
    creditHistoryYears: float = Field(ge=0)
    debtToIncome: float = Field(ge=0)
    activeAccounts: float = Field(ge=0)
    bouncedChecks: Optional[float] = Field(default=None, ge=0)
    pastDefaults: Optional[float] = Field(default=None, ge=0)


def _clean_isin(value: Optional[str]) -> Optional[str]:
    text = (value or "").strip().upper()
    return text if len(text) == 12 and text.isalnum() else None


def _clean_lei(value: Optional[str]) -> Optional[str]:
    text = (value or "").strip().upper()
    return text if len(text) == 20 and text.isalnum() else None


def _search_text(value: object) -> str:
    # Unicode letters/digits are kept (accented Latin, Persian, Arabic, CJK, Cyrillic...). The old a-z0-9 split turned a non-Latin query into ""
    # and "" matched every instrument, so a Persian/Arabic search returned the whole market.
    return " ".join(part for part in re.split(r"[\W_]+", str(value or "").casefold()) if part)


def _instrument_search_score(item, query: str) -> Optional[int]:
    """Score explicit ticker/identifier/company-name matches.

    Inner-word substring matches are deliberately excluded: querying APPLE must
    not return Pineapple Power merely because the letters occur in the middle
    of one word.
    """
    q = _search_text(query)
    if not q:
        return None if str(query or "").strip() else 0
    q_compact = q.replace(" ", "")
    ticker = _search_text(item.ticker).replace(" ", "")
    isin = _search_text(item.isin).replace(" ", "") if item.isin else ""
    lei = _search_text(item.lei).replace(" ", "") if item.lei else ""
    name = _search_text(item.name)
    words = [word for word in name.split(" ") if word]

    if ticker == q_compact:
        return 1000
    # HKEX publishes five-digit stock codes (for example 00388), while BIAP
    # exposes the conventional ticker without leading zeroes (388). Treat only
    # an all-digit zero-padding difference as exact; 3880 must remain a prefix.
    if ticker.isdigit() and q_compact.isdigit() and ticker.lstrip("0") == q_compact.lstrip("0"):
        return 1000
    if ticker.startswith(q_compact):
        return 900
    if isin and isin == q_compact:
        return 850
    if isin and isin.startswith(q_compact):
        return 820
    if lei and lei == q_compact:
        return 800
    if lei and lei.startswith(q_compact):
        return 780
    if name == q:
        return 760
    if q in words:
        return 700
    if any(word.startswith(q) for word in words):
        return 620
    parts = [part for part in q.split(" ") if part]
    if len(parts) > 1 and all(any(word == part or word.startswith(part) for word in words) for part in parts):
        return 560
    return None


def _rank_instruments(instruments, query: str):
    ranked = []
    seen: set[tuple[str, str, str]] = set()
    for item in instruments:
        score = _instrument_search_score(item, query)
        if score is None:
            continue
        key = (str(item.country).upper(), str(item.exchange).upper(), str(item.ticker).upper())
        if key in seen:
            continue
        seen.add(key)
        ranked.append((score, item))
    ranked.sort(key=lambda pair: (-pair[0], pair[1].ticker.casefold()))
    return ranked


def _ticker_alias_key(value: str) -> str:
    """Match class-share separator aliases without conflating unrelated symbols."""
    return re.sub(r"[.\- /]", "", str(value or "").strip().upper())


class _UnlistedInstrument(ValueError):
    """The official stored list of the exchange does not contain the ticker."""


def _on_stored_list_but_excluded(provider, seed) -> bool:
    """True when the stored list file holds the ticker although the reader's ordinary-equity filter drops it (clearer 400 text, same status)."""
    reader = getattr(provider, "_read_payload", None)
    try:
        payload = reader(seed.country, seed.exchange) if callable(reader) else None
    except Exception:
        return False
    rows = payload.get("instruments") if isinstance(payload, dict) else None
    key = _ticker_alias_key(seed.ticker)
    return any(isinstance(r, dict) and _ticker_alias_key(str(r.get("ticker") or "")) == key for r in rows or [])


class _UnlistedHTTPError(HTTPException):
    """400 for an unlisted ticker; /risk answers "data not yet available" instead."""


def _seed(req: InstrumentRequest):
    try:
        seed = instrument_seed(
            country=req.country,
            exchange=req.exchange,
            ticker=req.ticker,
            name=req.name,
            currency=req.currency,
            isin=_clean_isin(req.isin),
            lei=_clean_lei(req.lei),
        )

        # Analysis requests intentionally expose only stable public identifiers.
        # Re-resolve the selected instrument through the authoritative universe
        # so provider-specific identity metadata (verified SEC aliases, legal
        # issuer names, etc.) survives the search -> analyze boundary without
        # requiring clients to round-trip internal raw_provider_fields.
        membership_error = None
        try:
            registry = build_registry()
            provider = registry.universe(seed.country, seed.exchange)
            upstream = getattr(provider, "upstream", provider)
            provider_id = str(getattr(upstream, "provider_id", "") or "")
            authoritative = provider_id.startswith("official-")
            search = getattr(provider, "search_instruments", None)
            candidates = []
            if callable(search):
                candidates = list(search(
                    country=seed.country,
                    exchange=seed.exchange,
                    query=seed.ticker,
                    limit=30,
                ))
            if not candidates or not any(
                _ticker_alias_key(item.ticker) == _ticker_alias_key(seed.ticker)
                for item in candidates
            ):
                candidates = list(provider.list_instruments(
                    country=seed.country,
                    exchange=seed.exchange,
                ))
            exact = next(
                (
                    item for item in candidates
                    if _ticker_alias_key(item.ticker) == _ticker_alias_key(seed.ticker)
                    and (not seed.isin or not item.isin or item.isin.upper() == seed.isin.upper())
                ),
                None,
            )
            if exact is not None:
                return replace(
                    exact,
                    name=req.name.strip() if req.name else exact.name,
                    currency=(req.currency or exact.currency).strip().upper(),
                    isin=_clean_isin(req.isin) or exact.isin,
                    lei=_clean_lei(req.lei) or exact.lei,
                )
            if authoritative:
                if _on_stored_list_but_excluded(provider, seed):
                    membership_error = _UnlistedInstrument(
                        f"{seed.ticker} is on the stored {seed.country}/{seed.exchange} list but is not an ordinary operating-company equity "
                        "(bond, fund, SPAC shell or structured product), so it is not in the official universe the agents analyse"
                    )
                else:
                    membership_error = _UnlistedInstrument(
                        f"{seed.ticker} is not listed in the official {seed.country}/{seed.exchange} universe"
                    )
        except Exception:
            # A genuine provider outage may still use the sanitized legacy seed,
            # but a successful authoritative lookup that proves the ticker is
            # not on the selected venue must never be downgraded to a guessed MIC.
            pass
        if membership_error is not None:
            raise membership_error
        return seed
    except _UnlistedInstrument as exc:
        raise _UnlistedHTTPError(status_code=400, detail=str(exc)) from exc
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/countries")
def global_countries():
    catalog = country_catalog()
    return {"count": len(catalog), "countries": catalog}


@router.get("/instruments/{country}/{exchange}")
def global_instruments(
    country: str,
    exchange: str,
    q: Optional[str] = Query(default=None, max_length=80),
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0, le=20000),
):
    """Browse an exchange or perform a targeted instrument search.

    Search is deliberately independent from a full exchange refresh. Exact
    ticker/name discovery (for example AAPL) must not wait for thousands of
    catalog rows to download just because the persistent snapshot is missing or
    stale. A full snapshot is only required for unfiltered browsing/scan flows.
    """
    try:
        spec = get_exchange(country, exchange)
        registry = build_registry()
        provider = registry.universe(country, spec.code)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)[:500]) from exc

    snapshot_info = None
    if hasattr(provider, "snapshot_info"):
        try:
            snapshot_info = provider.snapshot_info(country=country.upper(), exchange=spec.code)
        except Exception:
            snapshot_info = None

    q = q.strip() if q else q          # a whitespace-only query is a plain browse, not a search
    if q:
        candidates = []
        targeted_error = None
        targeted_search = getattr(provider, "search_instruments", None)
        if callable(targeted_search):
            try:
                candidates.extend(targeted_search(
                    country=country.upper(),
                    exchange=spec.code,
                    query=q,
                    limit=min(120, max(30, limit)),
                ))
            except Exception as exc:
                targeted_error = exc

        # If targeted discovery already produced a match, do not force a full
        # catalog refresh. This is the latency/resilience path used by mobile
        # ticker search when the persistent exchange snapshot is absent/stale.
        ranked_targeted = _rank_instruments(candidates, q)
        # A targeted provider may return broad/prefix candidates that rank for
        # the query while omitting the exact exchange ticker. Before trusting
        # that shortcut, require an exact normalized ticker/identifier/name
        # match. Otherwise fall back to the authoritative local catalog.
        exact_targeted = any(score >= 1000 for score, _ in ranked_targeted)
        if exact_targeted:
            instruments = [item for _, item in ranked_targeted]
        else:
            try:
                local = list(provider.list_instruments(country=country.upper(), exchange=spec.code))
            except Exception as exc:
                if ranked_targeted:
                    instruments = [item for _, item in ranked_targeted]
                elif targeted_error is not None:
                    detail = f"targeted search failed ({type(targeted_error).__name__}); catalog unavailable ({type(exc).__name__})"
                    raise HTTPException(status_code=503, detail=detail[:500]) from exc
                else:
                    raise HTTPException(status_code=503, detail=str(exc)[:500]) from exc
            else:
                ranked_local = _rank_instruments(local, q)
                # Exact ticker lookup is the primary mobile/API contract. Keep
                # it deterministic even if a provider-specific display field
                # later changes search normalization.
                if not ranked_local:
                    q_ticker = _search_text(q).replace(" ", "")
                    exact_local = [
                        item for item in local
                        if _search_text(item.ticker).replace(" ", "") == q_ticker
                    ]
                    instruments = exact_local
                else:
                    instruments = [item for _, item in ranked_local]
    else:
        try:
            instruments = list(provider.list_instruments(country=country.upper(), exchange=spec.code))
        except Exception as exc:
            raise HTTPException(status_code=503, detail=str(exc)[:500]) from exc

    # Results must belong to the selected exchange whatever a provider returned for the text query.
    if q:
        instruments = [
            item for item in instruments
            if str(item.country).upper() == country.upper() and str(item.exchange).upper() == spec.code.upper()
        ]

    # list_instruments() may have created/refreshed the persistent snapshot.
    # Re-read metadata after that operation so a single API response cannot
    # simultaneously return official instruments while claiming catalog
    # availability is false/stale from the pre-refresh state.
    if hasattr(provider, "snapshot_info"):
        try:
            snapshot_info = provider.snapshot_info(country=country.upper(), exchange=spec.code)
        except Exception:
            pass

    total = len(instruments)
    page = instruments[offset:offset + limit]
    next_offset = offset + len(page)
    has_more = next_offset < total
    return {
        "country": country.upper(),
        "exchange": spec.code,
        "mic": spec.mic,
        "totalMatched": total,
        "returned": len(page),
        "offset": offset,
        "hasMore": has_more,
        "nextOffset": next_offset if has_more else None,
        "catalog": snapshot_info,
        "instruments": [asdict(item) for item in page],
    }


@router.get("/requirements")
def global_requirements():
    return {"requirements": requirements_payload(), "sources": SOURCE_PLANS}


@router.get("/brokers")
def global_brokers():
    """Public metadata only; never returns broker secrets or account data."""
    return broker_readiness()


@router.get("/status")
def global_status():
    live_switch_requested = os.environ.get("BIAP_GLOBAL_LIVE_TRADING_ENABLED", "false").strip().lower() == "true"
    twelve_data_configured = bool((os.environ.get("BIAP_GLOBAL_MARKET_API_KEY") or "").strip())
    eodhd_bulk_configured = bool((os.environ.get("BIAP_EODHD_API_TOKEN") or "").strip())
    market_configured = twelve_data_configured or eodhd_bulk_configured
    return {
        "mode": "research-paper-first",
        "liveTrading": False,
        "decisionAccuracyEnabled": decision_accuracy.enabled(),
        "performanceAgentEnabled": performance_agent.enabled(),
        "liveBrokerConnected": False,
        "liveTradingSwitchRequested": live_switch_requested,
        "marketProviderConfigured": market_configured,
        "marketProviderMode": ("eodhd-whole-exchange-eod" if eodhd_bulk_configured else "twelve-data-batch" if twelve_data_configured else "public-eod-fallback-plus-persistent-cache"),
        "licensedMarketFeedConfigured": market_configured,
        "twelveDataBatchConfigured": twelve_data_configured,
        "eodhdBulkEodConfigured": eodhd_bulk_configured,
        "publicMarketFallbackConfigured": True,
        "marketCacheConfigured": True,
        "marketCacheHours": float(os.environ.get("BIAP_GLOBAL_MARKET_CACHE_HOURS", "6")),
        "marketCachePolicy": "verified snapshots only; stale timestamps are preserved and EvidenceAgent may block them",
        "secConfigured": bool(os.environ.get("BIAP_SEC_USER_AGENT")),
        "openDartConfigured": bool(os.environ.get("BIAP_OPENDART_API_KEY")),
        "edinetConfigured": bool(os.environ.get("BIAP_EDINET_API_KEY")),
        "companiesHouseConfigured": bool(os.environ.get("BIAP_COMPANIES_HOUSE_API_KEY")),
        "esefConfigured": True,
        "iranBridgeConfigured": True,
        "universeCacheConfigured": True,
        "universeCacheHours": float(os.environ.get("BIAP_GLOBAL_UNIVERSE_CACHE_HOURS", "12")),
        "universeMaxRows": int(os.environ.get("BIAP_GLOBAL_UNIVERSE_MAX_ROWS", "20000")),
        "countries": len(country_catalog()),
        "riskAgentEnabled": risk_agent.enabled(),
        "notes": "No live global broker is connected. Public EOD market fallback is lower trust than a licensed feed; missing/stale evidence is never fabricated and can force NO_RECOMMENDATION.",
    }


@router.post("/scan")
def global_scan(req: ScanRequest):
    country, exchange = req.country.strip().upper(), req.exchange.strip().upper()
    try:
        get_exchange(country, exchange)
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    interactive_max = int(os.environ.get("BIAP_GLOBAL_INTERACTIVE_BATCH_MAX", "10"))
    batch_limit = max(1, min(req.batchLimit if req.deepLimit is None else min(req.batchLimit, req.deepLimit), interactive_max))
    budget = float(os.environ.get("BIAP_GLOBAL_INTERACTIVE_BUDGET_SEC", "20"))
    key = (country, exchange, req.topN, req.discoveryLimit, batch_limit)
    try:
        result, gate = SCAN_GATE.run(
            key,
            lambda: scan_global_market(
                country=country,
                exchange=exchange,
                top_n=req.topN,
                discovery_limit=req.discoveryLimit,
                deep_limit=batch_limit,
                time_budget_sec=budget,
            ),
        )
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ScanFailure as failure:
        headers = {"Retry-After": str(failure.retry_after_sec)} if failure.retry_after_sec else None
        raise HTTPException(
            status_code=failure.http_status,
            detail=failure.detail(country=country, exchange=exchange),
            headers=headers,
        ) from failure
    if isinstance(result, dict) and gate.get("sharedInFlight"):
        result = {**result, "scanShared": True}
    return result


@router.get("/analysis-ledger")
def global_analysis_ledger(
    country: str,
    exchange: str,
    status: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
):
    """Every discovered company with its audited analysis state, reason and source."""
    from global_markets.analysis_ledger import AnalysisLedger, STATUSES, ledger_path

    country, exchange = country.strip().upper(), exchange.strip().upper()
    try:
        get_exchange(country, exchange)
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    wanted = status.strip().upper() if status else None
    if wanted and wanted not in STATUSES:
        raise HTTPException(status_code=400, detail=f"status must be one of {', '.join(STATUSES)}")
    if not ledger_path(country, exchange).exists():
        return {"country": country, "exchange": exchange, "counts": None, "rows": [], "note": "No scan has registered this market yet."}
    ledger = AnalysisLedger(country, exchange)
    try:
        rows = ledger.summaries(status=wanted, limit=max(1, min(int(limit), 500)), offset=max(0, int(offset)))
        counts = ledger.counts()
    finally:
        ledger.close()
    view = decision_overlay.market_view(country, exchange)
    if view:
        for row in rows:
            decision = view.get(str(row.get("ticker") or ""))
            if decision is not None:
                row["investment"] = decision      # additive: the stored conservative ``call`` is unchanged
                row["blockingGate"] = decision.get("blockingGate")
    return {"country": country, "exchange": exchange, "counts": counts, "rows": rows,
            "decisionMode": "investment" if view else "conservative"}


@router.get("/review-list")
def global_review_list(country: str, exchange: str, limit: int = 200):
    """Simple management list (P1.3, v2): stocks whose governance result was REVIEW and is shown as a labelled HOLD_OR_WATCH."""
    from global_markets.analysis_ledger import AnalysisLedger, ledger_path

    country, exchange = country.strip().upper(), exchange.strip().upper()
    try:
        get_exchange(country, exchange)
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not ledger_path(country, exchange).exists():
        return {"country": country, "exchange": exchange, "count": 0, "rows": []}
    ledger = AnalysisLedger(country, exchange)
    rows = []
    try:
        for result in ledger.full_results():
            nr = result.get("needsReview")
            if not nr:
                continue
            rows.append({"ticker": result.get("ticker"), "name": result.get("name"), "call": result.get("call"),
                         "score": result.get("score"), "confidence": result.get("confidence"),
                         "wouldHaveBeen": nr.get("capped"), "reasons": nr.get("reasons") or [], "labelFa": nr.get("labelFa")})
    finally:
        ledger.close()
    rows.sort(key=lambda r: -(abs(r.get("score") or 0) * (r.get("confidence") or 0)))
    return {"country": country, "exchange": exchange, "count": len(rows), "rows": rows[:max(1, min(int(limit), 1000))]}


@router.get("/recommendations")
def global_recommendations(country: str, exchange: str, tier: Optional[str] = None, limit: int = 50, offset: int = 0):
    """Investment-mode tiers (BUY/ACCUMULATE/HOLD/REDUCE/SELL) for one exchange, best rank first."""
    from global_markets.analysis_ledger import AnalysisLedger, ledger_path

    country, exchange = country.strip().upper(), exchange.strip().upper()
    try:
        get_exchange(country, exchange)
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    wanted = tier.strip().upper() if tier else None
    if wanted and wanted not in decision_overlay.TIER_LABEL:
        raise HTTPException(status_code=400, detail=f"tier must be one of {', '.join(decision_overlay.TIERS)}")
    view = decision_overlay.market_view(country, exchange) if ledger_path(country, exchange).exists() else {}
    if not view:
        return {"country": country, "exchange": exchange, "decisionMode": "conservative", "counts": None, "rows": [],
                "note": "Investment mode is off, this exchange is outside the research scope, or no scan has registered it yet."}
    ranked = sorted((t for t, d in view.items() if d["rank"] is not None and (not wanted or d["tier"] == wanted)),
                    key=lambda t: view[t]["rank"])
    start, size = max(0, int(offset)), max(1, min(int(limit), 500))
    names = {}
    if ranked[start:start + size]:
        ledger = AnalysisLedger(country, exchange)
        try:
            # only the names of the page being returned; decoding every stored summary of the market per request raised the service memory peak
            names = ledger.names(ranked[start:start + size])
        finally:
            ledger.close()
    rows = [{"ticker": t, "name": names.get(t), "investment": view[t]} for t in ranked[start:start + size]]
    return {"country": country, "exchange": exchange, "decisionMode": "investment",
            "counts": decision_overlay.tier_counts(view), "total": len(ranked), "rows": rows,
            "disclaimer": decision_overlay.DISCLAIMER}


@router.get("/opportunities")
def global_opportunities(country: str, exchange: str, limit: int = 20):
    """Ranked investment opportunities (BUY/WATCH/REVIEW), separate from the Qualified BUY gate."""
    from global_markets.analysis_ledger import AnalysisLedger, ledger_path
    from global_markets.opportunity import market_opportunities

    country, exchange = country.strip().upper(), exchange.strip().upper()
    try:
        get_exchange(country, exchange)
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not ledger_path(country, exchange).exists():
        return {"country": country, "exchange": exchange, "ranked": [], "note": "No scan has registered this market yet."}
    ledger = AnalysisLedger(country, exchange)
    try:
        return {"country": country, "exchange": exchange,
                **market_opportunities(ledger.full_results(), max(1, min(int(limit), 20)))}
    finally:
        ledger.close()


@router.post("/scan-global")
def global_scan_top10(req: GlobalTop10Request):
    try:
        return scan_global_top10(top_n=req.topN, max_age_hours=req.maxAgeHours)
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)[:500]) from exc


def _official_snapshot_view(result: dict) -> dict:
    """v2: score / confidence / call come from the stored scan snapshot (same as the list and Kiasha), with its scan time.

    The live analysis is kept under ``live`` with its own time; the agent tables below still come from that live run
    (``detailsFromLive``). v1, or a ticker without a stored snapshot, is returned unchanged.
    """
    if not decision_logic.is_v2():
        return result
    from global_markets.analysis_ledger import AnalysisLedger, ledger_path
    country, exchange = str(result.get("country") or "").upper(), str(result.get("exchange") or "").upper()
    if not (country and exchange and ledger_path(country, exchange).exists()):
        return result
    ledger = AnalysisLedger(country, exchange)
    try:
        snap = ledger.snapshot(str(result.get("ticker") or ""))
    finally:
        ledger.close()
    if not snap:
        return result
    evidence = result.get("evidence") if isinstance(result.get("evidence"), dict) else {}
    contract = (result.get("fundamentalEvidence") or {}).get("freshnessDetail") if isinstance(result.get("fundamentalEvidence"), dict) else None
    contract = contract if isinstance(contract, dict) else {}
    live = {"analyzedAt": result.get("analyzedAt"), "score": result.get("score"), "confidence": result.get("confidence"),
            "call": result.get("call"), "note": "May differ from the official tier: computed now on current inputs.",
            # PR C: the live gate and confidences travel with the live numbers, with the dates of the inputs behind them
            "evidenceStatus": evidence.get("status"), "decisionConfidence": result.get("decisionConfidence"),
            "evidenceConfidence": result.get("evidenceConfidence"), "overallCalibratedConfidence": result.get("overallCalibratedConfidence"),
            "priceObservedAt": contract.get("priceObservedAt"), "filingPeriodEnd": contract.get("latestOfficialPeriodEnd")}
    official = {"analyzedAt": snap["analyzed_at"], "score": snap["score"], "confidence": snap["confidence"], "call": snap["call"] or result.get("call"),
                "evidenceStatus": snap.get("evidence_status"), "source": "stored scan snapshot"}
    # which top-level fields are the official (stored) numbers and which still come from the live run (additive; no value moved)
    sources = {**{k: "stored" for k in ("score", "confidence", "call", "analyzedAt", "blockingGate")},
               **{k: "live" for k in ("evidence", "decisionConfidence", "evidenceConfidence", "overallCalibratedConfidence", "governance", "distress")}}
    return {**result, "score": snap["score"], "confidence": snap["confidence"], "call": snap["call"] or result.get("call"),
            "analyzedAt": snap["analyzed_at"], "officialSnapshot": True, "detailsFromLive": True, "live": live, "official": official,
            "fieldSources": sources}


@router.post("/analyze")
def global_analyze(req: InstrumentRequest):
    try:
        result = analyze_company(_seed(req))
        if isinstance(result, dict):
            result = _official_snapshot_view(result)          # v2: headline numbers = the stored scan snapshot, live kept apart
            view = decision_overlay.market_view(str(result.get("country") or ""), str(result.get("exchange") or ""))
            decision = view.get(str(result.get("ticker") or ""))
            if decision is not None:
                evidence = result.get("evidence") if isinstance(result.get("evidence"), dict) else {}
                decision = decision_overlay.cap_for_evidence(decision, evidence.get("status"), result.get("confidence"))
                result = {**result, "investment": decision}     # additive; ``call`` stays the conservative value
            result = {**result, "engines": decision_logic.engines_block(result, decision)}   # additive, P1.11 labels
            # P1.9: the gate of the engine whose label is displayed (investment tier when present, else the conservative call)
            result["blockingGate"] = (decision.get("blockingGate") if decision is not None
                                      else decision_logic.conservative_blocking_gate(result))
        return result
    except HTTPException:
        raise
    except UnsupportedInstrument as exc:      # ETF/ETN/unit/warrant/SPAC: a client error, not a server failure
        raise HTTPException(status_code=422, detail=str(exc)[:300]) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)[:500]) from exc


@router.get("/accuracy/summary")
def global_accuracy_summary(horizon: int = 1, cohort: str = "v1-20261020", market: Optional[str] = None):
    """Decision Accuracy Agent (flag ``DECISION_ACCURACY_AGENT_ENABLED``, default off -> 404): realised BUY/SELL results vs benchmark."""
    if not decision_accuracy.enabled():
        raise HTTPException(status_code=404, detail="decision accuracy agent disabled")
    cfg = decision_accuracy.load_config()
    if horizon not in cfg["horizons_months"] or cohort not in cfg["cohorts"]:
        raise HTTPException(status_code=422, detail=f"horizon must be one of {cfg['horizons_months']} and cohort one of {cfg['cohorts']}")
    try:
        return {"agent": "decision_accuracy", "version": decision_accuracy.VERSION, "advisoryOnly": True,
                **decision_accuracy.summarize(decision_accuracy.load_cohort(cohort), horizon, market=market, config=cfg)}
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)[:300]) from exc


@router.get("/accuracy/decisions")
def global_accuracy_decisions(horizon: int = 1, cohort: str = "v1-20261020", market: Optional[str] = None, side: Optional[str] = None,
                              q: Optional[str] = None, sort: str = "edge_desc", limit: int = 20, offset: int = 0):
    """Per-stock rows behind ``/accuracy/summary`` (flag ``DECISION_ACCURACY_AGENT_ENABLED``, default off -> 404)."""
    if not decision_accuracy.enabled():
        raise HTTPException(status_code=404, detail="decision accuracy agent disabled")
    cfg = decision_accuracy.load_config()
    if horizon not in cfg["horizons_months"] or cohort not in cfg["cohorts"] or (side and side.upper() not in ("BUY", "SELL")):
        raise HTTPException(status_code=422, detail=f"horizon must be one of {cfg['horizons_months']}, cohort one of {cfg['cohorts']}, side BUY or SELL")
    try:
        return {"agent": "decision_accuracy", "version": decision_accuracy.VERSION, "advisoryOnly": True,
                **decision_accuracy.list_decisions(decision_accuracy.load_cohort(cohort), horizon, market=market, side=side, q=q, sort=sort,
                                                   limit=limit, offset=offset, config=cfg)}
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)[:300]) from exc
    except OSError as exc:
        raise HTTPException(status_code=503, detail=str(exc)[:300]) from exc


@router.get("/accuracy/stock")
def global_accuracy_stock(country: str, exchange: str, ticker: str):
    if not decision_accuracy.enabled():
        raise HTTPException(status_code=404, detail="decision accuracy agent disabled")
    try:
        return decision_accuracy.stock_record(decision_accuracy.load_all(), country, exchange, ticker)
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)[:300]) from exc


def _not_yet_available(diagnostics, result: dict) -> dict:
    """Flag an agent answer that lacks data only because the stored copy is missing (cache-only request), not because the data cannot exist."""
    err = " ".join(str(getattr(diagnostics, a, "") or "") for a in ("fundamentals_error", "market_error"))
    if NOT_YET_AVAILABLE[:30] in err:
        return {**result, "dataNotYetAvailable": True, "dataNote": NOT_YET_AVAILABLE,
                "reasons": [*(result.get("reasons") or []), "data not yet available: the filing is fetched by a background job"]}
    return result


@router.post("/performance")
def global_performance(req: InstrumentRequest):
    """Performance Agent (advisory sidecar, flag ``PERFORMANCE_AGENT_ENABLED``, default off -> 404). Read-only."""
    if not performance_agent.enabled():
        raise HTTPException(status_code=404, detail="performance agent disabled")
    if agent_scope.is_excluded(req.country):
        raise HTTPException(status_code=404, detail="country excluded from the Global agents")
    try:
        from global_markets.service import _evaluate
        with cache_only():          # never wait on a live download: stored data, or "data not yet available"
            evaluated = _evaluate(_seed(req), build_registry())
        enriched = evaluated[0]
        result = performance_agent.assess(enriched)
        return {"country": enriched.country, "exchange": enriched.exchange, "ticker": enriched.ticker, "name": enriched.name,
                **_not_yet_available(evaluated[1], result)}
    except HTTPException:
        raise
    except UnsupportedInstrument as exc:      # ETF/ETN/unit/warrant/SPAC: a client error, not a server failure
        raise HTTPException(status_code=422, detail=str(exc)[:300]) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)[:500]) from exc


def _unlisted_risk(req: InstrumentRequest) -> dict:
    """Risk answer for a ticker that is not in the stored exchange list: no level, no download, nothing guessed."""
    seed = instrument_seed(country=req.country, exchange=req.exchange, ticker=req.ticker, name=req.name, currency=req.currency)
    result = risk_agent.assess(seed)
    note = (f"data not yet available: {seed.ticker} is not in the stored {seed.country}/{seed.exchange} instrument list "
            "(the list is refreshed daily)")
    return {"country": seed.country, "exchange": seed.exchange, "ticker": seed.ticker, "name": seed.name, **result,
            "dataNotYetAvailable": True, "dataNote": note, "reasons": [*(result.get("reasons") or []), note]}


@router.post("/risk")
def global_risk(req: InstrumentRequest):
    """Risk Agent (advisory sidecar, flag ``RISK_AGENT_ENABLED``, default off -> 404). Read-only: no ledger or decision is changed."""
    if not risk_agent.enabled():
        raise HTTPException(status_code=404, detail="risk agent disabled")
    if agent_scope.is_excluded(req.country):
        raise HTTPException(status_code=404, detail="country excluded from the Global agents")
    try:
        from global_markets.service import _evaluate
        from global_markets import risk_inputs
        with cache_only():          # never wait on a live download: stored data, or "data not yet available"
            evaluated = _evaluate(_seed(req), build_registry())
        enriched = evaluated[0]
        conf = risk_inputs.load_config()
        result = risk_agent.assess(enriched, fx=risk_inputs.statement_fx(enriched), scale=risk_inputs.statement_scale(enriched, conf), config=conf)
        return {"country": enriched.country, "exchange": enriched.exchange, "ticker": enriched.ticker, "name": enriched.name,
                **_not_yet_available(evaluated[1], result)}
    except _UnlistedHTTPError:
        return _unlisted_risk(req)
    except HTTPException:
        raise
    except UnsupportedInstrument as exc:      # ETF/ETN/unit/warrant/SPAC: a client error, not a server failure
        raise HTTPException(status_code=422, detail=str(exc)[:300]) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)[:500]) from exc


@router.post("/ai-analysis")
def global_ai_analysis(req: InstrumentRequest, request: Request, lang: str = "en"):
    """Additive: AI narrative from the stored Global analysis only; cached per company per day,
    rate-limited per device (no user accounts in Global)."""
    import ai_company_analysis as aca
    res = global_analyze(req)
    device = request.headers.get("x-biap-device") or (request.client.host if request.client else "unknown")
    return aca.run("global", "%s:%s" % (res.get("exchange"), res.get("ticker")), aca.global_facts(res), "global:" + device[:64], lang)


@router.post("/credit/individual")
def global_individual_credit(req: IndividualCreditRequest):
    """Agent 10 retail scorecard for hypothetical/research scenarios only.

    Report-only: it never returns approve/decline and must not be treated as a
    calibrated lender PD without fitting/validation on the lender's own data.
    """
    result = score_individual_credit(
        payment_on_time_ratio=req.paymentOnTimeRatio,
        credit_utilization=req.creditUtilization,
        credit_history_years=req.creditHistoryYears,
        debt_to_income=req.debtToIncome,
        active_accounts=req.activeAccounts,
        bounced_checks=req.bouncedChecks,
        past_defaults=req.pastDefaults,
    )
    return {
        "agent": 10,
        "mode": "individual",
        "reportOnly": True,
        "creditDecision": None,
        "trainingOnly": True,
        "creditScoring": result,
    }


@router.post("/portfolio")
def global_portfolio(req: PortfolioRequest):
    profile = InvestorProfile(
        capital=req.profile.capital,
        base_currency=req.profile.baseCurrency.upper(),
        risk_tolerance=req.profile.riskTolerance,
        horizon=req.profile.horizon,
        allowed_countries=tuple(value.upper() for value in req.profile.allowedCountries),
        allowed_exchanges=tuple(value.upper() for value in req.profile.allowedExchanges),
        max_position_pct=req.profile.maxPositionPct,
        max_country_pct=req.profile.maxCountryPct,
        max_sector_pct=req.profile.maxSectorPct,
        min_cash_reserve_pct=req.profile.minCashReservePct,
        max_positions=req.profile.maxPositions,
        objectives=tuple(value.strip().lower() for value in req.profile.objectives if value.strip()),
        liquidity_need=req.profile.liquidityNeed,
        max_drawdown_comfort_pct=req.profile.maxDrawdownComfortPct,
    )
    instruments = [_seed(item) for item in req.instruments]
    fx = {currency.upper(): float(rate) for currency, rate in req.fxToBase.items() if float(rate) > 0}
    try:
        proposal = portfolio_from_instruments(profile, instruments, fx_to_base=fx)
        if isinstance(proposal, dict):
            if decision_logic.is_v2():
                engine = {"engine": decision_logic.ENGINE_INVESTMENT, "label": decision_logic.ENGINE_LABEL[decision_logic.ENGINE_INVESTMENT],
                          "description": "Built from the investment ranking (BUY and ACCUMULATE); the conservative check only excludes stocks "
                                         "without PASS evidence, with a distress block or with an AVOID call.",
                          "riskFilter": decision_logic.ENGINE_CONSERVATIVE, "logicVersion": decision_logic.logic_version()}
            else:
                engine = {"engine": decision_logic.ENGINE_CONSERVATIVE, "label": decision_logic.ENGINE_LABEL[decision_logic.ENGINE_CONSERVATIVE],
                          "description": "Built from the conservative engine's absolute score and confidence floors, not from the investment tiers.",
                          "logicVersion": decision_logic.logic_version()}
            proposal = {**proposal, "engine": engine}
        return proposal
    except Exception as exc:
        raise HTTPException(status_code=503, detail=str(exc)[:500]) from exc
