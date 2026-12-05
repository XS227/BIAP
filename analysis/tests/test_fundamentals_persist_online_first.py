"""PR B: normalized statements reach the disk even under BIAP_GLOBAL_ONLINE_FIRST, so the cache-only agents see the newest filing."""
from __future__ import annotations

from dataclasses import replace

from global_markets.cached_fundamentals import PersistentFundamentalsProvider
from global_markets.models import GlobalCompany, SourceEvidence
from global_markets.providers import FundamentalsProvider, append_source
from global_markets.request_mode import cache_only


def _seed() -> GlobalCompany:
    return GlobalCompany(country="US", exchange="NASDAQ", mic_code="XNAS", currency="USD", ticker="TEST", name="Test Company")


class Filing(FundamentalsProvider):
    def __init__(self, period: str, revenue: float):
        self.provider_id = "official-test"
        self.period, self.revenue = period, revenue

    def enrich_fundamentals(self, company):
        enriched = replace(company, revenue=self.revenue, net_income=10.0, filing_period_end=self.period,
                           filing_observed_at=f"{self.period}T00:00:00+00:00")
        return append_source(enriched, SourceEvidence(provider=self.provider_id, source_type="official_regulatory_xbrl",
                                                      source_id="f", period_end=self.period, quality=1.0))


def test_live_refresh_is_stored_and_cache_only_reads_the_newer_filing(tmp_path, monkeypatch):
    monkeypatch.setenv("BIAP_GLOBAL_ONLINE_FIRST", "1")
    old = PersistentFundamentalsProvider(Filing("2025-09-27", 100.0), data_dir=str(tmp_path), fresh_hours=0)
    old.enrich_fundamentals(_seed())
    new = PersistentFundamentalsProvider(Filing("2026-09-26", 130.0), data_dir=str(tmp_path), fresh_hours=0)
    new.enrich_fundamentals(_seed())
    reader = PersistentFundamentalsProvider(Filing("2099-01-01", 1.0), data_dir=str(tmp_path))
    with cache_only():
        got = reader.enrich_fundamentals(_seed())
    assert (got.filing_period_end, got.revenue) == ("2026-09-26", 130.0)


def test_an_older_filing_never_replaces_a_newer_stored_one(tmp_path, monkeypatch):
    monkeypatch.setenv("BIAP_GLOBAL_ONLINE_FIRST", "1")
    PersistentFundamentalsProvider(Filing("2026-09-26", 130.0), data_dir=str(tmp_path), fresh_hours=0).enrich_fundamentals(_seed())
    PersistentFundamentalsProvider(Filing("2025-09-27", 100.0), data_dir=str(tmp_path), fresh_hours=0).enrich_fundamentals(_seed())
    reader = PersistentFundamentalsProvider(Filing("2099-01-01", 1.0), data_dir=str(tmp_path))
    with cache_only():
        got = reader.enrich_fundamentals(_seed())
    assert (got.filing_period_end, got.revenue) == ("2026-09-26", 130.0)
    assert (reader._archive_path(_seed(), "2025-09-27")).exists()      # the older period is still archived
