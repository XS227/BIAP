"""2026-12-03: the Yahoo hourly budget (2400 requests) ran out 29 minutes into the NASDAQ scan; the 564 stocks analysed after that fell back
to a 15 October snapshot, so their price was 43 days old and Evidence blocked them ("fresh_price" missing). An official exchange-wide
quote fetched in the same scan is newer and must survive an upstream failure."""
import logging
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from global_markets import analysis_ledger as al
from global_markets.cached_market import PersistentMarketProvider
from global_markets.models import GlobalCompany, SourceEvidence
from global_markets.providers import GlobalProviderError, MarketDataProvider

NOW = datetime.now(timezone.utc)
OLD = (NOW - timedelta(days=43)).replace(microsecond=0)
TODAY = NOW.date().isoformat()
BUDGET = "Yahoo hourly request budget exhausted"


class Upstream(MarketDataProvider):
    provider_id = "fake-yahoo"

    def __init__(self, observed: datetime):
        self.fail, self.observed = False, observed

    def enrich_market(self, company):
        if self.fail:
            raise GlobalProviderError(BUDGET)
        return replace(company, price=342.0, price_observed_at=self.observed.isoformat(), avg_volume_30d=40e6, price_52w_high=348.0,
                       price_52w_low=243.0, sources=[*company.sources, SourceEvidence(provider="fake-yahoo", source_type="daily_market_history", quality=0.9)])


def seed(*, provider="official-nasdaq-us-stock-screener", source_type="official_exchange_market_quote", date=TODAY, basis=None, price=355.58):
    raw = {"stage_one_market_provider": provider, **({"stage_one_quote_date_basis": basis} if basis else {})}
    return GlobalCompany(country="US", exchange="NASDAQ", mic_code="XNAS", currency="USD", ticker="AAPL", name="Apple", price=price,
                         price_observed_at=f"{date}T00:00:00+00:00", raw_provider_fields=raw,
                         sources=[SourceEvidence(provider=provider, source_type=source_type, quality=1.0)])


def provider_with_old_snapshot(tmp_path, *, fresh_hours=0):
    upstream = Upstream(OLD)
    cache = PersistentMarketProvider(upstream, data_dir=str(tmp_path), fresh_hours=fresh_hours)
    cache.enrich_market(GlobalCompany(country="US", exchange="NASDAQ", mic_code="XNAS", currency="USD", ticker="AAPL", name="Apple"))
    upstream.fail = True
    return cache


def test_failed_refresh_keeps_the_newer_official_stage_one_quote(tmp_path):
    out = provider_with_old_snapshot(tmp_path).enrich_market(seed())
    assert out.price == pytest.approx(355.58) and out.price_observed_at.startswith(TODAY)
    assert out.raw_provider_fields["market_cache"] == "fallback"
    assert out.raw_provider_fields["market_price_from"] == "stage_one_quote"
    assert BUDGET in out.raw_provider_fields["market_fallback_reason"]
    assert out.avg_volume_30d == 40e6 and out.price_52w_high == 348.0           # history still comes from the snapshot


def test_older_stage_one_quote_never_replaces_a_newer_snapshot(tmp_path):
    cache = provider_with_old_snapshot(tmp_path)
    out = cache.enrich_market(seed(date=(OLD - timedelta(days=3)).date().isoformat()))
    assert out.price == pytest.approx(342.0) and "market_price_from" not in out.raw_provider_fields


def test_vendor_quote_without_official_source_does_not_override_the_snapshot(tmp_path):
    out = provider_with_old_snapshot(tmp_path).enrich_market(seed(provider="some-vendor", source_type="verified_market_price_quote"))
    assert out.price == pytest.approx(342.0) and out.price_observed_at.startswith(OLD.date().isoformat())
    assert out.raw_provider_fields["market_cache"] == "fallback"


def test_fresh_snapshot_rule_is_unchanged_without_a_dated_basis(tmp_path):
    upstream = Upstream(NOW - timedelta(hours=1))
    cache = PersistentMarketProvider(upstream, data_dir=str(tmp_path), fresh_hours=6)
    cache.enrich_market(seed())
    out = cache.enrich_market(seed(price=999.0))                    # snapshot is fresh: no upstream call, snapshot price wins
    assert out.price == pytest.approx(342.0) and out.raw_provider_fields["market_cache"] == "fresh"
    assert "market_price_from" not in out.raw_provider_fields


def test_us_trading_calendar_session_basis_is_honoured(tmp_path):
    upstream = Upstream(NOW - timedelta(days=3))
    cache = PersistentMarketProvider(upstream, data_dir=str(tmp_path), fresh_hours=6)
    cache.enrich_market(seed())
    out = cache.enrich_market(seed(date=(NOW - timedelta(days=1)).date().isoformat(), basis="trading_calendar_session", price=360.0))
    assert out.price == pytest.approx(360.0) and out.raw_provider_fields["market_price_from"] == "stage_one_quote"


def test_the_kept_quote_is_recent_enough_for_the_evidence_price_gate(tmp_path):
    out = provider_with_old_snapshot(tmp_path).enrich_market(seed())
    age_days = (NOW - datetime.fromisoformat(out.price_observed_at)).total_seconds() / 86400
    assert age_days < 7.0                                           # the gate limit; the old snapshot was 43 days old


def _result(ticker, **fields):
    return {"ticker": ticker, "call": "HOLD", "score": 0.5, "confidence": 0.6,
            "evidence": {"status": "PASS", "missing_critical": [], "official_fundamental_detail": ""},
            "fundamentalEvidence": {"fundamental_source": "SEC EDGAR"}, "company": {"raw_provider_fields": fields}}


def test_scan_batch_counts_stocks_priced_from_an_old_snapshot(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("BIAP_GLOBAL_DATA_DIR", str(tmp_path))
    led = al.AnalysisLedger("US", "NASDAQ")
    try:
        universe = [SimpleNamespace(ticker=f"T{i:03d}", name=f"C{i}") for i in range(60)]
        led.sync_universe(universe, {u.ticker: {"ticker": u.ticker, "liquidityValue": 1000.0 - i} for i, u in enumerate(universe)}, screening_source="test")

        def analyze(company):
            i = int(company.ticker[1:])
            if i < 30:
                return _result(company.ticker, market_cache="fallback", market_fallback_reason=f"GlobalProviderError: {BUDGET} (after {2400 + i} requests)")
            if i < 40:
                return _result(company.ticker, market_cache="fallback", market_price_from="stage_one_quote", market_fallback_reason=BUDGET)
            return _result(company.ticker, market_cache="fresh")
        with caplog.at_level(logging.WARNING):
            out = al.drain(led, analyze, batch_limit=500, time_budget_sec=60.0, refresh_after_hours=24.0, universe_by_ticker={u.ticker: u for u in universe})
    finally:
        led.close()
    assert out["attempted"] == 60 and out["marketFallback"] == 30            # the 10 stocks that kept today's quote are not counted
    assert list(out["marketFallbackReasons"].values()) == [30] and "N requests" in next(iter(out["marketFallbackReasons"]))
    assert "market refresh failed for 30 of 60" in caplog.text
