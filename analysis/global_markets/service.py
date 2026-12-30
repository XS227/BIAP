"""Country-aware orchestration for BIAP Global.

This service is the boundary between UI/API requests and provider/agent logic.
It validates country/exchange identity, enriches evidence with fault isolation,
runs six scoring agents plus Evidence/Verification, independent distress/credit
assessment and Portfolio agents, and refuses to force a directional call when
verification/confidence is insufficient.
"""

from __future__ import annotations

from dataclasses import asdict, replace
from datetime import datetime, timezone
import os
import re
from statistics import median
from typing import Iterable, Optional

from . import decision_logic
from . import markets_views
from .advanced_agents import run_advanced_agents
from .agents import PortfolioCandidate, evidence_agent, portfolio_agent
from .evidence_contract import fundamental_evidence_contract
from .core_agents import run_core_agents
from .country_packs import get_exchange
from .credit_scoring import score_legal_entity_company
from .decision_support import build_decision_table, profile_assessment
from .distress import distress_agent
from .decision_reasons import split_decision_reasons
from .financial_signals import is_correctly_classified_financial
from .us_isin import enrich_with_us_isin
from .governance import decision_governance_agent
from .opportunity import classify_opportunity
from .exchange_shares import apply_to_company as apply_exchange_share_counts
from .fx import ECBReferenceFXProvider, TwelveDataFXProvider
from .issuer import issuer_key_of
from .sector_reference import apply_sector_reference
from .models import DistressAssessment, GlobalCompany, InvestorProfile, SourceEvidence
from .providers import ProviderDiagnostics, ProviderRegistry
from .runtime import build_registry
from .source_cache import data_root, read_json
from .source_catalog import SOURCE_PLANS
from .universe import _ordinary_equity_row


def instrument_seed(
    *,
    country: str,
    exchange: str,
    ticker: str,
    name: Optional[str] = None,
    currency: Optional[str] = None,
    isin: Optional[str] = None,
    lei: Optional[str] = None,
) -> GlobalCompany:
    spec = get_exchange(country, exchange)
    quote_currency = (currency or (spec.currencies[0] if spec.currencies else "")).strip().upper()
    if not quote_currency:
        raise ValueError(f"currency is required for {country}/{exchange}")
    ticker = ticker.strip()
    if not ticker:
        raise ValueError("ticker is required")
    normalized_lei = lei.strip().upper() if lei else None
    if normalized_lei and (len(normalized_lei) != 20 or not normalized_lei.isalnum()):
        raise ValueError("LEI must be a 20-character alphanumeric identifier")
    return GlobalCompany(
        country=country.strip().upper(),
        exchange=spec.code,
        mic_code=spec.mic,
        currency=quote_currency,
        ticker=ticker,
        name=(name or ticker).strip(),
        isin=isin.strip().upper() if isin else None,
        lei=normalized_lei,
    )


def _weighted_score(signals) -> tuple[float, float]:
    if decision_logic.is_v2():
        return decision_logic.weighted_score_v2(signals)
    weighted = 0.0
    confidence_total = 0.0
    for signal in signals:
        confidence = max(0.0, min(1.0, float(signal.confidence)))
        weighted += max(-1.0, min(1.0, float(signal.vote))) * confidence
        confidence_total += confidence
    if confidence_total <= 0:
        return 0.0, 0.0
    return weighted / confidence_total, confidence_total / max(1, len(signals))


def _supported_operating_equity(company: GlobalCompany) -> bool:
    try:
        spec = get_exchange(company.country, company.exchange)
    except Exception:
        return False
    raw = company.raw_provider_fields
    row = {
        "name": company.name,
        "type": company.instrument_type or "Common Stock",
        "cfi_code": raw.get("cfi"),
        # Same certification the catalog applies (cached_universe): the LSE
        # adapter already screened the row on its official description, so the
        # generic digit-led-ticker / name heuristics must not reject 1SN, LWDB
        # or 3IN here while the catalog lists them.
        "trusted_official_equity": (
            company.country.upper() == "GB"
            and raw.get("official_universe") is True
            and bool(str(raw.get("lse_description") or "").strip())
        ),
    }
    return _ordinary_equity_row(
        country=company.country,
        spec=spec,
        row=row,
        symbol=company.ticker,
        currency=company.currency,
    )


def _peer_invalidations(country: str, exchange: str) -> dict:
    """Optional source-update feed: {ticker: newest known period end} that supersedes cached peer fundamentals."""
    feed = read_json(data_root() / "source-index" / "peer-invalidations.json", default=None)
    entry = feed.get(f"{country.upper()}:{exchange.upper()}") if isinstance(feed, dict) else None
    return entry if isinstance(entry, dict) else {}


def _peer_benchmark_info(wrapper: dict) -> dict:
    """Freshness of a stored peer benchmark (see ``freshness`` for the five-dimension model).

    * wrappers with a v2 ``benchmark`` block: source-aware, fingerprint-checked, per-dimension
      verdicts (filing / universe / calc / quote); nothing is judged by a single wall-clock TTL;
    * legacy wrappers (no block): unchanged behaviour, ``cachedAt`` <= 24 h.
    The target company's own quote and risk signals are judged elsewhere and never revive a benchmark.
    """
    from . import freshness

    now = datetime.now(timezone.utc)
    try:
        base = datetime.fromisoformat(str(wrapper.get("cachedAt") or "").replace("Z", "+00:00"))
    except ValueError:
        return {"state": "scan_cache_invalid"}
    base = (base if base.tzinfo else base.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
    base_age = (now - base).total_seconds() / 3600.0
    if isinstance(wrapper.get("benchmark"), dict):
        country, exchange = str(wrapper.get("country") or ""), str(wrapper.get("exchange") or "")
        verdict = freshness.evaluate(wrapper, country, now, _peer_invalidations(country, exchange))
        return {"state": "ok" if verdict["usable"] else "scan_cache_stale", "model": "v2", "method": verdict.get("method"),
                "validatedAt": verdict.get("validatedAt"), "baseCachedAt": base.isoformat(), "baseAgeHours": round(base_age, 2),
                "dimensions": verdict["dimensions"], "reason": verdict.get("reason"),
                "excluded": verdict.get("excluded", [])}
    out = {"model": "legacy_24h", "method": "full_scan", "validatedAt": base.isoformat(), "ageHours": round(base_age, 2),
           "baseCachedAt": base.isoformat(), "baseAgeHours": round(base_age, 2)}
    return {**out, "state": "scan_cache_stale" if (base_age < 0 or base_age > 24) else "ok"}


def _scan_peer_state(company: GlobalCompany) -> tuple[Optional[list], str]:
    """(rows, state); state is ok | scan_cache_missing | scan_cache_stale | scan_cache_invalid."""
    country = "".join(ch for ch in company.country.upper() if ch.isalnum() or ch in {"-", "_"})
    exchange = "".join(ch for ch in company.exchange.upper() if ch.isalnum() or ch in {"-", "_"})
    wrapper = read_json(data_root() / "scan-cache" / country / f"{exchange}.json", default=None)
    if wrapper is None:
        return None, "scan_cache_missing"
    if not isinstance(wrapper, dict) or wrapper.get("schemaVersion") not in {1, 2, 3}:
        return None, "scan_cache_invalid"
    info = _peer_benchmark_info(wrapper)
    if info["state"] != "ok":
        return None, info["state"]
    excluded = set(info.get("excluded") or [])
    payload = wrapper.get("payload")
    rows = payload.get("deepResults") if isinstance(payload, dict) else None
    if isinstance(rows, list):
        if excluded:  # peers whose fundamentals cannot be validated never enter a median
            rows = [r for r in rows if str(((r or {}).get("company") or {}).get("ticker") or "").upper() not in excluded]
        return rows, "ok"
    return None, "scan_cache_invalid"


def _peer_freshness_factor(info: Optional[dict]) -> Optional[float]:
    """v2: 1 - 0.30 x (share of peers kept with a possibly-newer or undated report); None when not known."""
    factor = (((info or {}).get("dimensions") or {}).get("filing") or {}).get("freshnessFactor")
    return float(factor) if isinstance(factor, (int, float)) and not isinstance(factor, bool) else None


def _peer_benchmark_meta(company: GlobalCompany) -> Optional[dict]:
    country = "".join(ch for ch in company.country.upper() if ch.isalnum() or ch in {"-", "_"})
    exchange = "".join(ch for ch in company.exchange.upper() if ch.isalnum() or ch in {"-", "_"})
    wrapper = read_json(data_root() / "scan-cache" / country / f"{exchange}.json", default=None)
    if not isinstance(wrapper, dict):
        return None
    info = _peer_benchmark_info(wrapper)
    return None if info.get("state") == "scan_cache_invalid" else info


def _scan_peer_rows(company: GlobalCompany) -> Optional[list]:
    """Deep-analyzed rows of the persisted same-exchange scan (<=24h old), else None."""
    return _scan_peer_state(company)[0]


def _benchmark_sector(company: GlobalCompany) -> tuple[str, Optional[str]]:
    """(sector used to pick peers, label of its source). The official classification first; without one, the reviewed supplement
    (current sector, not point-in-time) by market:ticker, labelled. ("", None) when neither exists."""
    official = (company.sector or "").strip()
    if official:
        return official, None
    from .performance_agent import SECTOR_SUPPLEMENT_LABEL, load_config, load_sector_supplement
    try:
        entry = (load_sector_supplement(load_config()).get("entries") or {}).get(f"{company.country}:{company.exchange}:{company.ticker}")
    except Exception:
        entry = None
    sector = str((entry or {}).get("sector") or "").strip()
    return (sector, SECTOR_SUPPLEMENT_LABEL) if sector else ("", None)


def _peer_metric_entries(company: GlobalCompany, rows: list, field: str, upper: float) -> list[dict]:
    """Valid peers of ``field`` (other issuers, 0 < value < upper) with their names; ``sameSector`` marks the benchmark sector."""
    entries: list[dict] = []
    target_sector = _benchmark_sector(company)[0].casefold()
    for row in rows:
        if not isinstance(row, dict):
            continue
        peer = row.get("company")
        if not isinstance(peer, dict):
            continue
        if str(peer.get("ticker") or "").strip().upper() == company.ticker.strip().upper():
            continue
        # Another share class of the same issuer (GOOG vs GOOGL) is not a peer.
        if issuer_key_of(peer) == issuer_key_of(company):
            continue
        try:
            value = float(peer.get(field))
        except (TypeError, ValueError):
            continue
        if not (0 < value < upper):
            continue
        peer_sector = str(peer.get("sector") or "").strip().casefold()
        entries.append({"ticker": str(peer.get("ticker") or ""), "name": str(peer.get("name") or "") or None, "value": value,
                        "sameSector": bool(target_sector and peer_sector and peer_sector == target_sector)})
    return entries


def _peer_metric_values(company: GlobalCompany, rows: list, field: str, upper: float) -> tuple[list[float], list[float]]:
    """(same-sector, same-market) positive values of ``field`` for other issuers."""
    entries = _peer_metric_entries(company, rows, field, upper)
    return [e["value"] for e in entries if e["sameSector"]], [e["value"] for e in entries]


def _peer_table(company: GlobalCompany) -> Optional[dict]:
    """The P/E peers behind the benchmark: names, values, sample size, median and mean, with the same scope rule as ``_peer_pe_benchmark``."""
    rows, state = _scan_peer_state(company)
    if rows is None:
        return {"state": state, "peers": [], "sampleSize": 0}
    entries = _peer_metric_entries(company, rows, "pe", 500)
    sector = [e for e in entries if e["sameSector"]]
    if len(sector) >= 3:
        return {"state": state, "scope": "same_sector_scan_median", "entries": sector, "sectorLabel": _benchmark_sector(company)[0]}
    if len(entries) >= 5:
        return {"state": state, "scope": "same_exchange_scan_median", "entries": entries, "sectorLabel": None}
    return {"state": state, "peers": [], "sampleSize": 0, "scope": None}


def _peer_pe_benchmark(company: GlobalCompany) -> tuple[Optional[float], Optional[str], int]:
    """Return a recent derived peer P/E benchmark from the persisted market scan.

    This is deliberately a comparison metric, never official filing evidence.
    Same-sector peers are preferred when at least three valid peers exist;
    otherwise a broader same-exchange median requires at least five peers.
    """
    rows = _scan_peer_rows(company)
    if rows is None:
        return None, None, 0
    same_sector, same_market = _peer_metric_values(company, rows, "pe", 500)
    if len(same_sector) >= 3:
        return float(median(same_sector)), "same_sector_scan_median", len(same_sector)
    if len(same_market) >= 5:
        return float(median(same_market)), "same_exchange_scan_median", len(same_market)
    return None, None, 0


def _peer_pb_benchmark(company: GlobalCompany) -> Optional[dict]:
    """Same-sector P/B median for classified financial issuers only (>=3 peers).

    No exchange-wide fallback: a bank's P/B against an all-sector median is not
    a valid benchmark. Derived comparison metric, never filing evidence.
    """
    if not is_correctly_classified_financial(company):
        return None
    rows = _scan_peer_rows(company)
    if rows is None:
        return None
    same_sector, _ = _peer_metric_values(company, rows, "pb", 50)
    if len(same_sector) < 3:
        return None
    return {
        "value": float(median(same_sector)),
        "scope": "same_sector_scan_median",
        "count": len(same_sector),
        "cohort": "deep_analyzed_scan_sample_excluding_same_issuer",
    }


def _peer_ps_benchmark(company: GlobalCompany, market_cap: Optional[float]) -> Optional[dict]:
    """Same-sector P/S (market cap / revenue) median for LOSS-MAKING issuers that have no valid P/E (>=3 peers, no exchange fallback).

    A labelled substitute shown with zero weight; derived comparison metric, never filing evidence. Peers' P/S is computed from their own
    market cap and revenue in the persisted scan sample (excluding the same issuer).
    """
    eps, ni = company.eps, company.net_income
    loss = (eps is not None and float(eps) <= 0) or (eps is None and ni is not None and float(ni) <= 0)
    if not loss or not market_cap or float(market_cap) <= 0 or not company.revenue or float(company.revenue) <= 0:
        return None
    rows = _scan_peer_rows(company)
    if rows is None:
        return None
    target = (company.sector or "").strip().casefold()
    if not target:
        return None
    values = []
    for row in rows:
        peer = row.get("company") if isinstance(row, dict) else None
        if not isinstance(peer, dict) or str(peer.get("ticker") or "").strip().upper() == company.ticker.strip().upper():
            continue
        if issuer_key_of(peer) == issuer_key_of(company) or str(peer.get("sector") or "").strip().casefold() != target:
            continue
        try:
            cap, rev = float(peer.get("market_cap")), float(peer.get("revenue"))
        except (TypeError, ValueError):
            continue
        if cap > 0 and rev > 0 and peer.get("currency") == peer.get("reporting_currency") and 0 < cap / rev < 500:
            values.append(cap / rev)
    if len(values) < 3:
        return None
    return {"ps": float(market_cap) / float(company.revenue), "value": float(median(values)), "scope": "same_sector_scan_median",
            "count": len(values), "cohort": "deep_analyzed_scan_sample_excluding_same_issuer"}


_CLASS_SUFFIX = re.compile(r"[.\-/ ](?:[A-Z]|[A-Z]{1,2}\d?|SDB|PREF|PR)$")


def _has_share_class_suffix(ticker: str) -> bool:
    return bool(_CLASS_SUFFIX.search((ticker or "").strip().upper()))


def _fx_context(company: GlobalCompany) -> dict:
    """Date-aligned reporting->listing FX for one company (see ``fx_history``).

    Returns ``{"ok": True, "from", "to", "balance", "flow"}`` or
    ``{"ok": False, "reason"}``. Never raises and never guesses a date.
    """
    from datetime import date, timedelta
    from . import fx_history

    reporting = str(company.reporting_currency or "").upper()
    listing = str(company.currency or "").upper()
    out = {"ok": False, "from": reporting, "to": listing}
    if not company.filing_period_end:
        return {**out, "reason": "filing_period_end_missing"}
    try:
        period_end = date.fromisoformat(str(company.filing_period_end)[:10])
    except ValueError:
        return {**out, "reason": "filing_period_end_unparseable"}
    provider = fx_history.default_provider()
    if not provider.available():
        return {**out, "reason": "fx_history_cache_unavailable"}
    try:
        balance = provider.rate(reporting, listing, period_end)
        start = period_end - timedelta(days=364)
        flow = provider.average(reporting, listing, start, period_end)
    except Exception as exc:  # GlobalProviderError and malformed-cache errors alike
        return {**out, "reason": f"{type(exc).__name__}:{str(exc)[:120]}"}
    return {**out, "ok": True, "balance": balance.as_dict(), "flow": flow.as_dict(),
            "method": "balance_items@period_end_spot;flows@fiscal_year_mean;price/market_cap in listing currency"}


EV_EBITDA_ANOMALY_HIGH = 100.0


def _derive_metrics(company: GlobalCompany) -> GlobalCompany:
    """Fill mathematically derivable valuation fields without inventing inputs.

    Cross-currency listings are intentionally excluded from per-share valuation
    derivations because filing EPS/book value and quote price may not share the
    same currency or share class.
    """
    market_cap = company.market_cap
    book_value_per_share = company.book_value_per_share
    pe = company.pe
    pb = company.pb
    ev_ebitda = company.ev_ebitda
    dividend_yield_pct = company.dividend_yield_pct
    sector_pe = company.sector_pe

    same_currency = (
        not company.reporting_currency
        or company.reporting_currency.upper() == company.currency.upper()
    )
    shares = company.shares_outstanding
    price = company.price

    derived: list[str] = []
    # Cross-currency reporters: each filing quantity is converted into the
    # listing currency at the ECB reference rate of its own date (balance sheet
    # instants at the period-end fixing, flows at the fiscal-year mean). Without
    # a verifiable rate the per-share ratios stay suppressed, as before.
    fx_info: dict = {}
    balance_rate = flow_rate = 1.0
    if not same_currency:
        fx_info = _fx_context(company)
        if fx_info.get("ok"):
            balance_rate = float(fx_info["balance"]["rate"])
            flow_rate = float(fx_info["flow"]["rate"])
            same_currency = True
            derived.append(
                f"fx_converted:{fx_info['from']}->{fx_info['to']}"
                f";balance_rate={balance_rate:.6g}@{fx_info['balance']['rate_date']}"
                f";flow_rate={flow_rate:.6g}(mean of {fx_info['flow']['observations']} fixings {fx_info['flow']['requested']})"
                f";source={fx_info['balance']['provider']}"
            )
        else:
            derived.append(f"fx_unavailable:{fx_info.get('reason', 'unknown')}")
    eps_reporting = company.eps
    eps = None if company.eps is None else float(company.eps) * flow_rate
    equity = None if company.total_equity is None else float(company.total_equity) * balance_rate
    debt = None if company.total_debt is None else float(company.total_debt) * balance_rate
    cash = None if company.cash_and_equivalents is None else float(company.cash_and_equivalents) * balance_rate
    ebitda = None if company.ebitda is None else float(company.ebitda) * flow_rate
    dps = None if company.dividend_per_share is None else float(company.dividend_per_share) * flow_rate
    if (
        eps not in (None, 0)
        and company.net_income not in (None, 0)
        and (float(eps) > 0) != (float(company.net_income) > 0)
    ):
        # Volvo Cars FY2025: the filing tags BasicEarningsLossPerShare = +0.06
        # while ProfitLoss = -2,968m. The filed figures contradict each other,
        # so neither a P/E derived from the EPS nor a provider-supplied P/E is
        # trustworthy. Withhold both (never flip the sign) and document it.
        derived.append(
            f"eps_withheld:sign_contradicts_net_income(eps={float(eps):.6g},net_income={float(company.net_income):.6g});pe_suppressed"
        )
        eps = None
        eps_reporting = None
        pe = None
    if same_currency and price not in (None, 0) and eps not in (None, 0):
        # A per-share fact mis-scaled by the filer (EPS 0.655 tagged in
        # thousands -> 655) reaches us from any source, including snapshots
        # cached before the iXBRL guard. Positive EPS above the price (P/E < 1)
        # or a loss per share above 20x the price is withheld, never rescaled.
        ratio = float(eps) / float(price)
        if ratio > 1.0 or ratio < -20.0:
            derived.append(f"eps_withheld:implausible_vs_price(eps={float(eps):.6g},price={float(price):.6g})")
            eps = None
            eps_reporting = None
    if (
        same_currency
        and shares not in (None, 0)
        and eps_reporting not in (None, 0)
        and float(eps_reporting) > 0
        and company.net_income not in (None, 0)
        and float(company.net_income) > 0
    ):
        # Nextpower (NXT): a 2023 share count (62m) next to FY2026 diluted
        # shares of ~152m (net income / EPS) understated market cap 2.5x. A
        # share count more than 2x away from net income / EPS is not used for
        # market cap, book value per share or EV/EBITDA; it is withheld.
        implied_shares = float(company.net_income) / float(eps_reporting)
        if not 0.5 <= float(shares) / implied_shares <= 2.0:
            derived.append(
                f"shares_withheld:inconsistent_with_net_income_over_eps(shares={float(shares):.6g},implied={implied_shares:.6g})"
            )
            shares = None
    exchange_cap = company.raw_provider_fields.get("exchange_market_cap")
    if (
        isinstance(exchange_cap, dict)
        and market_cap is not None
        and market_cap == exchange_cap.get("value")
        and price not in (None, 0)
        and eps_reporting not in (None, 0)
        and company.net_income not in (None, 0)
        and float(company.net_income) / float(eps_reporting) > 0
    ):
        # Exchange-reported market cap vs price * (net income / EPS): a gap of
        # more than 2x means another share class / a different issuer scope.
        implied_cap = float(price) * float(company.net_income) / float(eps_reporting)   # > 0 by the guard above
        if not 0.5 <= float(market_cap) / implied_cap <= 2.0:
            derived.append(
                f"market_cap_withheld:exchange_value_inconsistent_with_net_income_over_eps(cap={float(market_cap):.6g},implied={implied_cap:.6g})"
            )
            market_cap = None
    shares_basis = ""
    for meta_key in ("oam_credit_extraction", "esef_credit_extraction"):
        meta = company.raw_provider_fields.get(meta_key)
        if isinstance(meta, dict) and meta.get("shares_outstanding_basis"):
            shares_basis = str(meta["shares_outstanding_basis"])
    if (
        shares_basis
        and company.shares_outstanding is not None
        and shares is not None
        and _has_share_class_suffix(company.ticker)
    ):
        # An issued count is the company total across classes; a class-suffixed
        # ticker prices only one class, so price*issued would be wrong.
        derived.append("shares_withheld:issued_count_not_verified_single_class(class_suffixed_ticker)")
        shares = None
    if market_cap is None and price not in (None, 0) and shares not in (None, 0):
        market_cap = float(price) * float(shares)
        derived.append(
            "market_cap=price*shares_issued(labelled fallback: single-class filing, treasury shares not deducted)"
            if shares_basis and shares == company.shares_outstanding
            else "market_cap=price*shares_outstanding"
        )

    if same_currency and shares not in (None, 0) and equity is not None and book_value_per_share is None:
        book_value_per_share = float(equity) / float(shares)
        derived.append("book_value_per_share=equity/shares_outstanding")

    if same_currency and price not in (None, 0) and eps not in (None, 0) and float(eps) > 0 and pe is None:
        # EPS above the price was withheld above (CIR FY2025: EUR 0.0325
        # tagged in thousands -> P/E 0.02), so P/E is only derived from a
        # plausible per-share figure.
        pe = float(price) / float(eps)
        derived.append("pe=price/eps")

    if (
        same_currency
        and dividend_yield_pct is None
        and price not in (None, 0)
        and dps is not None
        and float(dps) >= 0
    ):
        dividend_yield_pct = float(dps) / float(price) * 100.0
        derived.append("dividend_yield_pct=annual_dividend_per_share/price")

    peer_scope = None
    peer_count = 0
    exchange_pe_median = None
    peer_scan_state = _scan_peer_state(company)[1]
    peer_bench = _peer_benchmark_meta(company)
    from . import freshness as _fr

    price_state = _fr.quote_state(company.price_observed_at, datetime.now(timezone.utc))
    if sector_pe is None:
        peer_pe, peer_scope, peer_count = _peer_pe_benchmark(company)
        if peer_pe is not None and peer_scope == "same_sector_scan_median":
            sector_pe = peer_pe
            derived.append(f"sector_pe={peer_scope}")
            if peer_scope == "same_sector_scan_median" and _benchmark_sector(company)[1]:
                derived.append("sector_pe_sector_source=" + _benchmark_sector(company)[1])
        elif peer_pe is not None:
            # An exchange-wide median is not a sector benchmark: keep it as
            # context only so valuation agents never score against it.
            exchange_pe_median = peer_pe
            derived.append(f"exchange_pe_median={peer_scope}(informational, not used as sector_pe)")

    if same_currency and price not in (None, 0) and book_value_per_share not in (None, 0) and float(book_value_per_share) > 0 and pb is None:
        pb = float(price) / float(book_value_per_share)
        derived.append("pb=price/book_value_per_share")
    elif (
        same_currency
        and pb is None
        and market_cap not in (None, 0)
        and equity not in (None, 0)
        and float(equity) > 0
    ):
        # No verified share count, but an exchange-reported / derived market cap
        # exists: P/B = market cap / book equity is the same ratio.
        pb = float(market_cap) / float(equity)
        derived.append("pb=market_cap/total_equity")

    peer_ps = None
    if company.currency == company.reporting_currency and not (company.raw_provider_fields or {}).get("peer_ps_benchmark"):
        peer_ps = _peer_ps_benchmark(company, market_cap)
        if peer_ps is not None:
            derived.append("peer_ps_benchmark=same_sector_scan_median")

    peer_pb = None
    if pb is not None and float(pb) > 0 and not (company.raw_provider_fields or {}).get("peer_pb_benchmark"):
        peer_pb = _peer_pb_benchmark(company)
        if peer_pb is not None:
            derived.append("peer_pb_benchmark=same_sector_scan_median")

    if (
        same_currency
        and ev_ebitda is None
        and market_cap is not None
        and ebitda not in (None, 0)
        and float(ebitda) > 0
    ):
        if debt is None or cash is None:
            # A missing balance-sheet input is not zero: omitting debt understates
            # and omitting cash overstates enterprise value. Withhold, say why.
            absent = [n for n, v in (("total_debt", debt), ("cash_and_equivalents", cash)) if v is None]
            derived.append("ev_ebitda_withheld:enterprise_value_input_missing(" + ",".join(absent) + ")")
        else:
            enterprise_value = float(market_cap) + float(debt) - float(cash)
            if enterprise_value > 0:
                ev_ebitda = enterprise_value / float(ebitda)
                derived.append("ev_ebitda=(market_cap+debt-cash)/ebitda")

    # Impairment-inclusive D&A is not standard D&A. When it is the only D&A the
    # filing tags, expose the multiple as a separately labelled adjusted metric
    # with its provenance; it never enters ev_ebitda or standard comparisons.
    adjusted_metrics: dict = {}
    nonstd = (company.raw_provider_fields or {}).get("nonstandard_metrics")
    adj_ebitda = nonstd.get("ebitda_incl_impairment") if isinstance(nonstd, dict) else None
    if (
        same_currency
        and company.ebitda is None
        and isinstance(adj_ebitda, (int, float))
        and not isinstance(adj_ebitda, bool)
        and float(adj_ebitda) > 0
        and market_cap is not None
        and debt is not None
        and cash is not None
    ):
        adj_value = float(adj_ebitda) * flow_rate
        adj_ev = float(market_cap) + float(debt) - float(cash)
        if adj_ev > 0:
            adjusted_metrics["ev_ebitda_incl_impairment"] = {
                "value": adj_ev / adj_value,
                "standard": False,
                "label": "ADJUSTED, NON-STANDARD: EV / (EBIT + impairment-inclusive D&A); not comparable with standard EV/EBITDA",
                "formula": "(market_cap+debt-cash) / " + str(nonstd.get("formula")),
                "sourceConcept": nonstd.get("sourceConcept"),
                "fiscalPeriodEnd": nonstd.get("fiscalPeriodEnd"),
                "ebitdaInclImpairment": adj_value,
                "enterpriseValue": adj_ev,
                "confidence": nonstd.get("confidence"),
                "provenance": "official structured filing (see company.sources); impairment not separable from D&A in the tagged concept",
            }

    # Flag, never delete: extreme multiples are usually a real, tiny-EBITDA
    # artefact of valid source data, but must not be read as a clean valuation.
    ratio_anomalies = []
    if ev_ebitda is not None and (float(ev_ebitda) > EV_EBITDA_ANOMALY_HIGH or float(ev_ebitda) < 0):
        ratio_anomalies.append({
            "metric": "ev_ebitda",
            "value": round(float(ev_ebitda), 2),
            "rule": f"outside 0..{EV_EBITDA_ANOMALY_HIGH:g}x",
            "action": "flagged_value_retained",
            "note": "source values kept; EBITDA small relative to enterprise value or provider/definition mismatch",
        })

    if not derived and not ratio_anomalies and not adjusted_metrics:
        return company

    return replace(
        company,
        market_cap=market_cap,
        shares_outstanding=shares,
        book_value_per_share=book_value_per_share,
        eps=eps_reporting,
        pe=pe,
        sector_pe=sector_pe,
        pb=pb,
        ev_ebitda=ev_ebitda,
        dividend_yield_pct=dividend_yield_pct,
        raw_provider_fields={
            **company.raw_provider_fields,
            "derived_metrics": derived,
            **({"ratio_anomalies": ratio_anomalies} if ratio_anomalies else {}),
            **({"adjusted_metrics": adjusted_metrics} if adjusted_metrics else {}),
            **({
                "peer_pe_benchmark_scope": peer_scope,
                "peer_pe_benchmark_count": peer_count,
                # The cohort is the deep-analyzed sample of the daily scan,
                # not every listed company; exchange-wide medians are not
                # sector-specific and must not be read as a sector P/E.
                "peer_pe_benchmark_cohort": "deep_analyzed_scan_sample_excluding_same_issuer",
                "peer_pe_benchmark_is_sector_specific": peer_scope == "same_sector_scan_median",
                **({"exchange_pe_median_informational": exchange_pe_median} if exchange_pe_median is not None else {}),
            } if peer_scope else {}),
            "peer_scan_cache_state": peer_scan_state,
            **({"peer_benchmark_freshness": peer_bench} if peer_bench else {}),
            **({"peer_benchmark_freshness_factor": _peer_freshness_factor(peer_bench)}
               if decision_logic.is_v2() and _peer_freshness_factor(peer_bench) is not None else {}),
            "price_state": price_state,
            **({"peer_pb_benchmark": peer_pb} if peer_pb is not None else {}),
            **({"sector_source": _benchmark_sector(company)[1], "benchmark_sector": _benchmark_sector(company)[0]} if _benchmark_sector(company)[1] else {}),
            **({"peer_ps_benchmark": peer_ps} if peer_ps is not None else {}),
            **({"fx_conversion": fx_info} if fx_info else {}),
        },
        sources=[
            *company.sources,
            SourceEvidence(
                provider="biap-derived-metrics",
                source_type="derived_valuation_metric",
                quality=0.9,
                notes="; ".join(derived),
            ),
        ],
    )


class UnsupportedInstrument(ValueError):
    """The instrument is not an ordinary operating-company equity (ETF/ETN, unit, warrant, SPAC shell, structured product)."""


def _evaluate(company: GlobalCompany, registry: ProviderRegistry):
    if not _supported_operating_equity(company):
        raise UnsupportedInstrument(
            f"{company.ticker} is not a supported ordinary operating-company equity; "
            "leveraged/inverse products, units, warrants, SPAC shells and structured securities are excluded"
        )
    enriched, diagnostics = registry.enrich_best_effort(company)
    enriched = apply_sector_reference(enriched)
    enriched = apply_exchange_share_counts(enriched)
    enriched = _derive_metrics(enriched)
    signals = run_core_agents(enriched) + run_advanced_agents(enriched)
    evidence = evidence_agent(enriched, signals)
    distress = distress_agent(enriched)
    credit_scoring = score_legal_entity_company(enriched, distress)
    raw_score, decision_confidence = _weighted_score(signals)
    final_score = raw_score * evidence.confidence_multiplier
    overall_confidence = decision_confidence * evidence.confidence_multiplier
    return (
        enriched,
        diagnostics,
        signals,
        evidence,
        distress,
        credit_scoring,
        raw_score,
        final_score,
        decision_confidence,
        overall_confidence,
    )


def _call(
    score: float,
    confidence: float,
    evidence_status: str,
    distress: Optional[DistressAssessment] = None,
) -> str:
    # New BUY candidates are held to the strictest evidence state. WARN can
    # still show analysis, but cannot be promoted into a fresh buy idea.
    if evidence_status == "BLOCK":
        return "NO_RECOMMENDATION"
    if confidence < 0.35:
        # v2 (P1.2): low confidence blocks only active calls. A score inside (-0.25, 0.25) is a neutral HOLD whatever the confidence.
        return "HOLD_OR_WATCH" if decision_logic.is_v2() and abs(score) < 0.25 else "NO_RECOMMENDATION"
    if score >= 0.25 and confidence >= 0.45 and evidence_status == "PASS":
        if distress is not None and distress.positive_block:
            return "NO_RECOMMENDATION"
        return "BUY_CANDIDATE"
    if score <= -0.25 and confidence >= 0.45:
        return "AVOID_OR_REVIEW"
    return "HOLD_OR_WATCH"


def _distress_consistency(preliminary_call: str, distress: DistressAssessment) -> str:
    if distress.status in {"HIGH_RISK", "ELEVATED_RISK"}:
        if preliminary_call == "BUY_CANDIDATE":
            return "MATERIAL_CONTRADICTION"
        if preliminary_call == "AVOID_OR_REVIEW":
            return "STRONG_CORROBORATION"
        return "RISK_CAUTION"
    if distress.status == "LOW_RISK":
        if preliminary_call == "BUY_CANDIDATE":
            return "SUPPORTIVE"
        if preliminary_call == "AVOID_OR_REVIEW":
            return "MIXED"
    if distress.status == "NOT_APPLICABLE":
        return "MODEL_NOT_APPLICABLE"
    return "INSUFFICIENT_DISTRESS_DATA"


def _source_plan_payload(country: str) -> dict:
    code = country.strip().upper()
    plan = dict(SOURCE_PLANS.get(code, {}))
    status = str(plan.get("status") or "")
    configured = status not in {"market-ready", ""}
    runtime_note = None
    if code == "JP":
        configured = bool((os.environ.get("BIAP_EDINET_API_KEY") or "").strip())
        if not configured:
            runtime_note = "EDINET adapter exists but BIAP_EDINET_API_KEY is not configured on the server."
    elif code == "KR":
        configured = bool((os.environ.get("BIAP_OPENDART_API_KEY") or "").strip())
        if not configured:
            runtime_note = "OpenDART adapter exists but BIAP_OPENDART_API_KEY is not configured on the server."
    elif status == "partial":
        runtime_note = (
            "A verified official fundamentals adapter is connected for a strict issuer allow-list; "
            "unsupported tickers remain blocked until an official source is added."
        )
    elif status == "market-ready":
        runtime_note = "Market routing is available; verified official fundamentals adapter is not connected yet."
    plan["runtimeConfigured"] = configured
    if runtime_note:
        plan["runtimeNote"] = runtime_note
    return plan


def _critical_data_gaps(enriched, signals) -> tuple[str, ...]:
    """Critical comparison evidence that is missing for a company that could be compared.

    A valid positive P/E with no usable sector benchmark (peer scan missing,
    stale, invalid or too small) means the valuation comparison could not be
    made. A BUY must not be accepted on that basis.
    """
    pe = enriched.pe
    if pe is None or pe <= 0:
        return ()
    comparison = next((s for s in signals if getattr(s, "agent", "") == "comparison"), None)
    if comparison is not None and comparison.confidence >= 0.5:
        return ()
    state = (enriched.raw_provider_fields or {}).get("peer_scan_cache_state") or "unknown"
    if decision_logic.is_v2() and state == "ok" and enriched.sector_pe:
        # v2: the benchmark exists; what is missing is confidence in it (peer reports possibly superseded or undated, P1.4 discount).
        return (
            f"peer benchmark available, but the comparison confidence is {comparison.confidence:.3f} (below 0.5) because the peers' "
            "latest reports may be superseded (open quarterly report window) or are undated; a BUY is suspended until the peers' new "
            "reports are read",
        )
    return (
        "valuation benchmark unavailable (peer scan state: "
        f"{state}); a BUY requires verified comparison evidence",
    )


def _peer_group_size(enriched) -> Optional[int]:
    """Valid same-sector companies behind the valuation benchmark, or None if unverifiable."""
    raw = enriched.raw_provider_fields or {}
    if raw.get("peer_pe_benchmark_scope") == "same_sector_scan_median":
        count = raw.get("peer_pe_benchmark_count")
        if isinstance(count, int) and not isinstance(count, bool):
            return count
    pb = raw.get("peer_pb_benchmark")
    if isinstance(pb, dict) and pb.get("scope") == "same_sector_scan_median" and isinstance(pb.get("count"), int):
        return pb["count"]
    return None


def _positive_signal_agents(signals) -> tuple[str, ...]:
    return tuple(
        sorted(
            str(getattr(s, "agent", ""))
            for s in signals
            if float(getattr(s, "vote", 0.0) or 0.0) > 0.0 and float(getattr(s, "confidence", 0.0) or 0.0) > 0.0
        )
    )


def _analysis_payload(
    enriched,
    diagnostics: ProviderDiagnostics,
    signals,
    evidence,
    distress: DistressAssessment,
    credit_scoring: dict,
    raw_score: float,
    score: float,
    decision_confidence: float,
    confidence: float,
) -> dict:
    preliminary_call = _call(score, confidence, evidence.status)
    v2_extras: dict = {}
    if decision_logic.is_v2():
        v2_extras["analyzedAt"] = datetime.now(timezone.utc).isoformat()      # P3: when THIS number was computed (live analysis)
    if decision_logic.is_v2():
        # v2: cross-dimension disagreement is informational; a severely negative, confident risk agent caps a BUY_CANDIDATE
        # (the conservative vocabulary has no ACCUMULATE) instead of the v1 REVIEW.
        notes = decision_logic.cross_dimension_notes(signals)
        if notes:
            v2_extras["agentNotes"] = notes
        if preliminary_call == "BUY_CANDIDATE" and decision_logic.severe_risk(signals):
            preliminary_call = "HOLD_OR_WATCH"
            v2_extras["riskCap"] = {"capped": "BUY_CANDIDATE", "to": "HOLD_OR_WATCH",
                                    "reason": "risk agent vote <= -0.70 at confidence >= 0.65"}
    fundamental_evidence = fundamental_evidence_contract(enriched)
    critical_gaps = _critical_data_gaps(enriched, signals)
    governance = decision_governance_agent(
        proposed_call=preliminary_call,
        score=score,
        overall_confidence=confidence,
        decision_confidence=decision_confidence,
        evidence=evidence,
        distress=distress,
        critical_data_gaps=critical_gaps,
        buy_review_rules=True,
        peer_group_size=_peer_group_size(enriched),
        positive_signal_agents=_positive_signal_agents(signals),
    )
    if (decision_logic.is_v2() and preliminary_call == "BUY_CANDIDATE" and governance.action == "REVIEW"
            and decision_logic.comparison_only_review(governance.review_reasons)
            and evidence.status == "PASS" and distress.status in {"LOW_RISK", "NOT_APPLICABLE"} and not distress.positive_block):
        # v2 (P1.5): the only thing between a positive score and a BUY is the comparison evidence (no usable peer benchmark / peer group
        # too small). Issue a capped HOLD_OR_WATCH with an explicit qualifier instead of NO_RECOMMENDATION. No new call category.
        v2_extras["abstentionCap"] = {"capped": "BUY_CANDIDATE", "to": "HOLD_OR_WATCH", "reasons": list(governance.review_reasons),
                                      **decision_logic.ABSTENTION_QUALIFIER}
        governance = decision_governance_agent(
            proposed_call="HOLD_OR_WATCH", score=score, overall_confidence=confidence, decision_confidence=decision_confidence,
            evidence=evidence, distress=distress, critical_data_gaps=critical_gaps, buy_review_rules=True,
            peer_group_size=_peer_group_size(enriched), positive_signal_agents=_positive_signal_agents(signals))
    if decision_logic.is_v2() and governance.action == "REVIEW":
        # v2 (P1.3, owner 2026-11-02): no human review queue. A REVIEW becomes a neutral HOLD_OR_WATCH labelled "needs review";
        # the reasons stay on the record and the stock appears in the simple management list (GET /global/review-list).
        v2_extras["needsReview"] = {"capped": preliminary_call, "to": "HOLD_OR_WATCH", "reasons": list(governance.review_reasons),
                                    **decision_logic.NEEDS_REVIEW_LABEL}
        governance = replace(governance, final_call="HOLD_OR_WATCH", abstained=False,
                             reasoning="Needs review (shown as Hold Or Watch): " + "; ".join(governance.review_reasons))
    call = governance.final_call
    distress_gate_applied = (
        preliminary_call == "BUY_CANDIDATE"
        and call == "NO_RECOMMENDATION"
        and distress.positive_block
    )
    peer_table = markets_views.peer_table_view(enriched, _peer_table(enriched))
    return {
        "identity": enriched.identity(),
        "country": enriched.country,
        "exchange": enriched.exchange,
        "mic": enriched.mic_code,
        "ticker": enriched.ticker,
        "name": enriched.name,
        "isin": enriched.isin,
        "lei": enriched.lei,
        "currency": enriched.currency,
        "call": call,
        "score": round(score, 6),
        "rawScore": round(raw_score, 6),
        # Backward-compatible "confidence" remains the overall calibrated value.
        "confidence": round(confidence, 6),
        "decisionConfidence": round(decision_confidence, 6),
        "evidenceConfidence": round(evidence.confidence_multiplier, 6),
        "overallCalibratedConfidence": round(confidence, 6),
        "providerDiagnostics": diagnostics.to_dict(),
        "sourcePlan": _source_plan_payload(enriched.country),
        "evidence": asdict(evidence),
        "fundamentalEvidence": fundamental_evidence,
        "marketViews": {
            "freshness": markets_views.live_freshness_view(enriched, evidence, fundamental_evidence),
            "comparison": markets_views.attach_peer_table(markets_views.comparison_view(enriched, signals), peer_table),
            "dividend": markets_views.dividend_view(enriched),
            "beta": markets_views.beta_view(enriched),
            "sources": markets_views.evidence_sources_view(enriched),
            "decisionBreakdown": markets_views.decision_breakdown(signals),
            "peerTable": peer_table,
            "metricsAudit": markets_views.metrics_audit_view(enriched),
            "priceHistory": markets_views.price_history_view(enriched),
            "governanceView": markets_views.governance_view(asdict(governance)),
        },
        "distress": asdict(distress),
        "creditScoring": credit_scoring,
        "governance": asdict(governance),
        "decisionReasons": split_decision_reasons(
            governance=asdict(governance),
            evidence=asdict(evidence),
            distress=asdict(distress),
            fundamental_evidence=fundamental_evidence,
            confidence=confidence,
        ),
        "opportunity": classify_opportunity(
            preliminary_call=preliminary_call,
            final_call=call,
            score=score,
            confidence=confidence,
            evidence=asdict(evidence),
            distress=asdict(distress),
            governance=asdict(governance),
            signals=signals,
            metrics={"return6mPct": enriched.return_6m_pct},
        ),
        "decisionIntegrity": {
            "preliminaryCall": preliminary_call,
            "finalCall": call,
            "distressGateApplied": distress_gate_applied,
            "crossAgentConsistency": _distress_consistency(preliminary_call, distress),
            "governanceAction": governance.action,
            "governanceAccepted": governance.accepted,
            "governanceEscalated": governance.escalated,
            "governanceAbstained": governance.abstained,
            "notes": "Agent 8 governs whether the analysis may be accepted/reviewed/abstained. Agent 9 is an independent distress/credit sidecar. Agent 10 is report-only credit scoring for the selected legal entity and never creates or changes BUY/SELL decisions.",
        },
        **v2_extras,
        "signals": [asdict(signal) for signal in signals],
        "decisionTable": build_decision_table(
            enriched,
            signals,
            evidence,
            call=call,
            score=score,
            confidence=confidence,
            decision_confidence=decision_confidence,
            distress=distress,
        ),
        "company": asdict(enriched),
    }


def analyze_company(
    company: GlobalCompany,
    *,
    registry: Optional[ProviderRegistry] = None,
) -> dict:
    registry = registry or build_registry()
    evaluated = _evaluate(company, registry)
    # Identifier only (flag-gated, best effort): never affects scoring or gates.
    evaluated = (enrich_with_us_isin(evaluated[0]), *evaluated[1:])
    return _analysis_payload(*evaluated)


def resolve_fx_rates(currencies, base: str) -> tuple[dict[str, float], dict[str, str], dict[str, dict]]:
    """Rates (currency -> base) from explicit sources only; failures are reported, never defaulted."""
    rates: dict[str, float] = {}
    errors: dict[str, str] = {}
    sources: dict[str, dict] = {}
    currencies = list(currencies)
    if not currencies:
        return rates, errors, sources
    providers = []
    if os.environ.get("BIAP_GLOBAL_MARKET_API_KEY"):
        providers.append(TwelveDataFXProvider())
    providers.append(ECBReferenceFXProvider())
    for currency in currencies:
        failures: list[str] = []
        for provider in providers:
            try:
                rates[currency] = provider.rate(currency, base)
            except Exception as exc:
                failures.append(f"{provider.provider_id}: {str(exc)[:160]}")
                continue
            sources[currency] = provider.source_info() if hasattr(provider, "source_info") else {"provider": provider.provider_id}
            break
        else:
            errors[currency] = " | ".join(failures)[:300]
    return rates, errors, sources


def _portfolio_investment_input(enriched, payload: dict, evidence) -> dict:
    """v2 portfolio: the investment ranking supplies tier, score and confidence; the conservative engine is a risk filter.

    A stock is vetoed when its evidence is not PASS or the conservative preliminary call is AVOID_OR_REVIEW (SELL-like).
    Distress positive_block is rejected by ``portfolio_agent`` itself. No ranking row (``tier`` None) means not eligible.
    """
    from . import decision_overlay

    view = decision_overlay.market_view(enriched.country, enriched.exchange) or {}
    decision = view.get(enriched.ticker)
    if decision is not None:
        decision = decision_overlay.cap_for_evidence(decision, evidence.status, payload.get("confidence"))
    veto = None
    if evidence.status != "PASS":
        veto = f"evidence is {evidence.status}, not PASS"
    elif (payload.get("decisionIntegrity") or {}).get("preliminaryCall") == "AVOID_OR_REVIEW":
        veto = "the conservative engine calls AVOID_OR_REVIEW"
    return {"tier": (decision or {}).get("tier"), "score": (decision or {}).get("score"),
            "confidence": (decision or {}).get("confidence"), "veto": veto}


def portfolio_from_instruments(
    profile: InvestorProfile,
    instruments: Iterable[GlobalCompany],
    *,
    registry: Optional[ProviderRegistry] = None,
    fx_to_base: Optional[dict[str, float]] = None,
) -> dict:
    registry = registry or build_registry()
    staged = [_evaluate(company, registry) for company in instruments]

    base = profile.base_currency.strip().upper()
    rates = {
        currency.strip().upper(): float(rate)
        for currency, rate in (fx_to_base or {}).items()
        if float(rate) > 0
    }
    rates[base] = 1.0
    required_currencies = {enriched.currency.upper() for enriched, *_ in staged}
    missing_fx = sorted(currency for currency in required_currencies if currency not in rates)
    fx_errors: dict[str, str] = {}

    fx_sources: dict[str, dict] = {
        currency.strip().upper(): {"provider": "client-supplied"} for currency in (fx_to_base or {})
    }
    resolved, fx_errors, resolved_sources = resolve_fx_rates(missing_fx, base)
    rates.update(resolved)
    fx_sources.update(resolved_sources)

    candidates: list[PortfolioCandidate] = []
    analyses: list[dict] = []
    v2 = decision_logic.is_v2()
    investment_inputs: dict[str, dict] = {}
    for (
        enriched,
        diagnostics,
        signals,
        evidence,
        distress,
        credit_scoring,
        raw_score,
        score,
        decision_confidence,
        confidence,
    ) in staged:
        currency = enriched.currency.upper()
        block_reasons: list[str] = []
        if evidence.status != "PASS":
            block_reasons.append(f"portfolio requires PASS evidence, got {evidence.status}")
        if distress.positive_block:
            block_reasons.append(f"distress safety gate: {distress.reasoning}")
        if currency not in rates:
            block_reasons.append(f"verified FX rate {currency}/{base} unavailable")

        portfolio_evidence = evidence
        if block_reasons:
            missing = list(evidence.missing_critical)
            if currency not in rates:
                missing.append("fx_rate")
            portfolio_evidence = replace(
                evidence,
                status="BLOCK",
                confidence_multiplier=0.0,
                missing_critical=tuple(dict.fromkeys(missing)),
                reasoning=f"{evidence.reasoning}; " + "; ".join(block_reasons),
            )

        payload = _analysis_payload(
            enriched,
            diagnostics,
            signals,
            evidence,
            distress,
            credit_scoring,
            raw_score,
            score,
            decision_confidence,
            confidence,
        )
        payload["portfolioEligible"] = portfolio_evidence.status == "PASS"
        if currency in fx_errors:
            payload["fxError"] = fx_errors[currency]
        analyses.append(payload)
        candidates.append(PortfolioCandidate(enriched, signals, portfolio_evidence, distress))
        if v2:
            investment_inputs[enriched.identity()] = _portfolio_investment_input(enriched, payload, evidence)

    proposal = portfolio_agent(profile, candidates, fx_to_base=rates, investment=investment_inputs if v2 else None)
    return {
        "proposal": asdict(proposal),
        "profileAssessment": profile_assessment(profile),
        "fxToBase": rates,
        "fxSources": fx_sources,
        "fxErrors": fx_errors,
        "analyses": analyses,
    }
