"""PR E: normalized market snapshots reach the disk under BIAP_GLOBAL_ONLINE_FIRST, so the cache-only agents see the current price date."""
from __future__ import annotations

from dataclasses import replace

from global_markets.cached_market import PersistentMarketProvider
from global_markets.models import GlobalCompany
from global_markets.providers import MarketDataProvider
from global_markets.request_mode import cache_only


def _seed() -> GlobalCompany:
    return GlobalCompany(country="US", exchange="NASDAQ", mic_code="XNAS", currency="USD", ticker="TEST", name="Test Company")


class Quote(MarketDataProvider):
    def __init__(self, price: float, observed: str):
        self.provider_id = "quote-test"
        self.price, self.observed = price, observed

    def enrich_market(self, company):
        return replace(company, price=self.price, price_observed_at=self.observed)


def _store(tmp_path, price, observed):
    PersistentMarketProvider(Quote(price, observed), data_dir=str(tmp_path), fresh_hours=0).enrich_market(_seed())


def _cache_only_read(tmp_path):
    with cache_only():
        return PersistentMarketProvider(None, data_dir=str(tmp_path)).enrich_market(_seed())


def test_live_refresh_is_stored_and_cache_only_reads_the_new_price(tmp_path, monkeypatch):
    monkeypatch.setenv("BIAP_GLOBAL_ONLINE_FIRST", "1")
    _store(tmp_path, 100.0, "2026-10-15T13:30:00+00:00")
    _store(tmp_path, 110.0, "2026-12-04T14:30:00+00:00")
    got = _cache_only_read(tmp_path)
    assert (got.price, got.price_observed_at[:10]) == (110.0, "2026-12-04")


def test_an_older_price_never_replaces_a_newer_stored_one(tmp_path, monkeypatch):
    monkeypatch.setenv("BIAP_GLOBAL_ONLINE_FIRST", "1")
    _store(tmp_path, 110.0, "2026-12-04T14:30:00+00:00")
    _store(tmp_path, 100.0, "2026-10-15T13:30:00+00:00")
    got = _cache_only_read(tmp_path)
    assert (got.price, got.price_observed_at[:10]) == (110.0, "2026-12-04")
