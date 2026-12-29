"""Markets display views across the supported market codes: abstain vs neutral, sector vs market-wide scope, dividend and beta honesty."""
from dataclasses import replace
from datetime import datetime, timezone

import pytest

from global_markets import markets_views as mv
from global_markets.core_agents import comparison_agent
from global_markets.models import AgentSignal, GlobalCompany

NOW = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
MARKETS = [("US", "NASDAQ", "USD"), ("US", "NYSE", "USD"), ("GB", "LSE", "GBP"), ("DE", "XETRA", "EUR"), ("FR", "EURONEXT_PARIS", "EUR"),
           ("IT", "EURONEXT_MILAN", "EUR"), ("ES", "BME_MADRID", "EUR"), ("NL", "EURONEXT_AMSTERDAM", "EUR"), ("NO", "EURONEXT_OSLO", "NOK"),
           ("SE", "NASDAQ_STOCKHOLM", "SEK"), ("DK", "NASDAQ_COPENHAGEN", "DKK"), ("FI", "NASDAQ_HELSINKI", "EUR")]


def co(country="US", exchange="NASDAQ", currency="USD", **kw):
    return GlobalCompany(country=country, exchange=exchange, currency=currency, ticker="TEST", name="Test Co", **kw)


SECTOR_RAW = {"peer_pe_benchmark_scope": "same_sector_scan_median", "peer_pe_benchmark_count": 14,
              "benchmark_sector": "Retail", "sector_source": "sec-sic", "peer_scan_cache_state": "fresh",
              "peer_benchmark_freshness_factor": 0.9}


@pytest.mark.parametrize("country,exchange,currency", MARKETS)
def test_sector_comparison_carries_scope_count_median_and_no_invented_average(country, exchange, currency):
    c = co(country, exchange, currency, pe=20.0, sector_pe=30.0, sector="Retail", raw_provider_fields=dict(SECTOR_RAW))
    v = mv.comparison_view(c, [comparison_agent(c)])
    assert v["scope"] == "SECTOR" and v["peerCount"] == 14 and v["sectorMedianPe"] == 30.0
    assert v["discountToMedianPct"] == 33.3 and v["outcome"] == "FAVOURABLE" and v["comparedMetric"] == "P/E"
    assert v["averagePe"] is None and v["peerNames"] is None and "median" in v["averagePeNote"]


@pytest.mark.parametrize("country,exchange,currency", MARKETS)
def test_no_sector_peers_is_abstain_and_market_wide_median_is_context_only(country, exchange, currency):
    raw = {"exchange_pe_median_informational": 18.0}
    c = co(country, exchange, currency, pe=20.0, sector_pe=None, sector="Retail", raw_provider_fields=raw)
    v = mv.comparison_view(c, [comparison_agent(c)])
    assert v["outcome"] == "ABSTAIN" and v["scope"] == "MARKET_WIDE_CONTEXT_ONLY"
    assert v["sectorMedianPe"] is None and v["marketWideMedianPe"] == 18.0 and v["discountToMedianPct"] is None
    assert "not a sector comparison" in v["scopeLabel"]


def test_neutral_is_a_real_comparison_inside_the_band_not_an_abstention():
    c = co(pe=28.0, sector_pe=30.0, sector="Retail", raw_provider_fields=dict(SECTOR_RAW))
    sig = comparison_agent(c)
    assert sig.vote == 0.0 and sig.confidence > 0.25
    v = mv.comparison_view(c, [sig])
    assert v["outcome"] == "NEUTRAL" and v["scope"] == "SECTOR"
    abstained = co(pe=28.0, sector_pe=None, sector="Retail", raw_provider_fields={})
    assert mv.comparison_view(abstained, [comparison_agent(abstained)])["outcome"] == "ABSTAIN"


def test_unfavourable_and_missing_pe_and_missing_signal():
    c = co(pe=50.0, sector_pe=30.0, sector="Retail", raw_provider_fields=dict(SECTOR_RAW))
    assert mv.comparison_view(c, [comparison_agent(c)])["outcome"] == "UNFAVOURABLE"
    nope = co(pe=None, sector_pe=None)
    v = mv.comparison_view(nope, [comparison_agent(nope)])
    assert v["outcome"] == "ABSTAIN" and v["scope"] == "NONE" and v["ownPe"] is None
    assert mv.comparison_view(nope, [])["outcome"] == "ABSTAIN"


def test_dividend_unavailable_is_not_zero():
    assert mv.dividend_view(co())["status"] == "UNAVAILABLE" and mv.dividend_view(co())["yieldPct"] is None
    zero = mv.dividend_view(co(dividend_per_share=0.0))
    assert zero["status"] == "ZERO_REPORTED" and zero["yieldPct"] == 0.0
    assert mv.dividend_view(co(dividend_yield_pct=0.0))["status"] == "ZERO_REPORTED"
    pays = mv.dividend_view(co(dividend_yield_pct=1.8, dividend_per_share=1.2))
    assert pays["status"] == "PAYS" and pays["yieldPct"] == 1.8
    derived = mv.dividend_view(co(dividend_yield_pct=1.8, raw_provider_fields={"derived_metrics": ["dividend_yield_pct=annual_dividend_per_share/price"]}))
    assert derived["derivedFromDividendPerShare"] is True


def test_beta_is_never_invented():
    assert mv.beta_view(co())["status"] == "UNAVAILABLE" and mv.beta_view(co())["value"] is None
    assert mv.beta_view(co(beta=1.24)) == {"status": "AVAILABLE", "value": 1.24, "note": mv.beta_view(co(beta=1.24))["note"]}


class _Ev:
    freshness_score = 1.0


def test_live_freshness_separates_price_statements_and_peers():
    c = co(price_observed_at="2026-12-28T21:00:00+00:00", filing_period_end="2025-12-31",
           raw_provider_fields={"peer_benchmark_freshness_factor": 0.8, "peer_scan_cache_state": "stale"})
    fe = {"fundamentalPeriodAgeDays": 362, "freshnessTier": "LAST_ANNUAL_FILING", "freshness": "last_annual"}
    v = mv.live_freshness_view(c, _Ev(), fe, now=NOW)
    assert v["basis"] == "live_analysis" and v["price"]["ageDays"] == 0.6
    assert v["statements"]["periodAgeDays"] == 362 and v["statements"]["tier"] == "LAST_ANNUAL_FILING"
    assert v["peers"] == {"freshnessFactor": 0.8, "scanCacheState": "stale"}
    assert v["evidenceScore"] == 1.0 and "450" in v["evidenceScoreNote"]
    empty = mv.live_freshness_view(co(), _Ev(), None, now=NOW)
    assert empty["price"]["ageDays"] is None and empty["statements"]["periodAgeDays"] is None


def _src(provider, stype="official_financial_statement", **kw):
    from global_markets.models import SourceEvidence
    return SourceEvidence(provider=provider, source_type=stype, **kw)


def test_duplicate_sources_fold_and_cached_copies_are_not_independent():
    live = dict(source_id="0001018724-26-000012", source_url="https://www.sec.gov/Archives/edgar/data/1018724/000101872426000012/",
                period_end="2025-12-31", observed_at="2026-12-28T10:00:00+00:00")
    c = co(sources=[_src("sec-edgar-xbrl", **live), _src("sec-edgar-xbrl", **live), _src("sec-edgar-xbrl-cached", **live),
                    _src("nasdaq-screener", "market_data"), _src("biap-derived-metrics", "derived_valuation_metric", notes="pe=price/eps")])
    v = mv.evidence_sources_view(c)
    assert v["recordCount"] == 5 and v["distinctCount"] == 4
    live_row = next(r for r in v["rows"] if r["provider"] == "sec-edgar-xbrl")
    assert live_row["duplicates"] == 1 and live_row["independent"] is True and live_row["sourceUrl"].startswith("https://www.sec.gov/")
    assert live_row["periodEnd"] == "2025-12-31" and live_row["retrievedAt"].startswith("2026-12-28")
    cached = next(r for r in v["rows"] if r["provider"].endswith("-cached"))
    assert cached["isCachedCopy"] is True and cached["independent"] is False and cached["sharesOriginWith"] == 1
    derived = next(r for r in v["rows"] if r["derived"])
    assert derived["independent"] is False and derived["notes"] == "pe=price/eps"
    assert v["independentCount"] == 2           # SEC filing + exchange screener; the cache and the derived row add nothing


def test_cache_only_origin_is_reported_and_no_sources_is_empty_not_invented():
    v = mv.evidence_sources_view(co(sources=[_src("sec-edgar-xbrl-cached", period_end="2025-12-31")]))
    assert v["independentCount"] == 0 and v["cachedOnlyOrigins"] == 1
    empty = mv.evidence_sources_view(co(sources=[]))
    assert empty["rows"] == [] and empty["independentCount"] == 0 and empty["recordCount"] == 0
