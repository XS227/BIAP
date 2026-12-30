"""Cross-market regression for the Markets changes: every market the price-refresh jobs cover (13 exchanges in 10 countries
+ Frankfurt/Xetra), against complete, missing, stale and conflicting inputs, BUY/HOLD/SELL tiers.

Synthetic companies only; no stored scan, frozen research file or model parameter is read.
"""
from datetime import datetime, timezone

import pytest

from global_markets import decision_overlay as ov, markets_views as mv
from global_markets.agents import evidence_agent
from global_markets.core_agents import comparison_agent
from global_markets.models import AgentSignal, GlobalCompany, SourceEvidence

NOW = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)
MARKETS = [("NL", "EURONEXT_AMSTERDAM", "EUR"), ("DK", "NASDAQ_COPENHAGEN", "DKK"), ("FI", "NASDAQ_HELSINKI", "EUR"),
           ("NO", "EURONEXT_OSLO", "NOK"), ("IT", "EURONEXT_MILAN", "EUR"), ("FR", "EURONEXT_PARIS", "EUR"),
           ("SE", "NASDAQ_STOCKHOLM", "SEK"), ("DE", "XETRA", "EUR"), ("DE", "FRANKFURT", "EUR"), ("ES", "BME_MADRID", "EUR"),
           ("GB", "LSE", "GBP"), ("US", "NASDAQ", "USD"), ("US", "NYSE", "USD")]
IDS = [f"{c}:{e}" for c, e, _ in MARKETS]


def company(country, exchange, currency, *, price_age_days=1.0, period_end="2026-06-30", price="present", sources=True, **kw):
    from datetime import timedelta
    observed = (NOW - timedelta(days=price_age_days)).isoformat()
    base = dict(country=country, exchange=exchange, currency=currency, ticker="TST", name="Test Co", sector="Industrials",
                price=None if price == "missing" else 100.0, price_observed_at=observed, market_cap=1e10, price_52w_high=120.0,
                price_52w_low=70.0, volatility_annualized_pct=22.0, max_drawdown_pct=-18.0, pe=18.0, revenue=1e9, revenue_yoy_pct=12.0,
                net_income=1.2e8, net_margin_pct=12.0, total_assets=2e9, total_liabilities=8e8, operating_cash_flow=1.6e8,
                free_cash_flow=1.1e8, total_debt=3e8, filing_period_end=period_end,
                sources=[SourceEvidence(provider="fixture", source_type="market+filing", observed_at=observed, quality=0.95)] if sources else [])
    return GlobalCompany(**{**base, **kw})


SIGNALS = (AgentSignal("fundamental", 0.7, 0.8, "growth"), AgentSignal("risk", 0.2, 0.7, "ok"),
           AgentSignal("forecast", 0.4, 0.6, "momentum"), AgentSignal("comparison", 0.5, 0.7, "valuation"))


@pytest.mark.parametrize("country,exchange,currency", MARKETS, ids=IDS)
class TestEveryMarket:
    def test_complete_and_fresh_passes(self, country, exchange, currency):
        ev = evidence_agent(company(country, exchange, currency), SIGNALS, now=NOW)
        assert ev.status == "PASS" and ev.missing_critical == ()

    def test_missing_price_blocks(self, country, exchange, currency):
        ev = evidence_agent(company(country, exchange, currency, price="missing"), SIGNALS, now=NOW)
        assert ev.status == "BLOCK" and "verified_price" in ev.missing_critical

    def test_stale_price_blocks_and_fresh_boundary_passes(self, country, exchange, currency):
        assert evidence_agent(company(country, exchange, currency, price_age_days=10), SIGNALS, now=NOW).missing_critical == ("fresh_price",)
        assert evidence_agent(company(country, exchange, currency, price_age_days=6.5), SIGNALS, now=NOW).status == "PASS"

    def test_old_statements_block_but_an_annual_year_old_is_still_current(self, country, exchange, currency):
        old = evidence_agent(company(country, exchange, currency, period_end="2025-05-01"), SIGNALS, now=NOW)       # 607 days
        assert old.status == "BLOCK" and "fresh_fundamentals" in old.missing_critical
        year = evidence_agent(company(country, exchange, currency, period_end="2025-12-31"), SIGNALS, now=NOW)     # 363 days
        assert year.status == "PASS"
        assert year.freshness_score == 1.0                # the score treats <=450-day annual periods as full: read the separate ages

    def test_no_source_blocks(self, country, exchange, currency):
        ev = evidence_agent(company(country, exchange, currency, sources=False), SIGNALS, now=NOW)
        assert ev.status == "BLOCK" and "source_provenance" in ev.missing_critical

    def test_tiers_are_capped_only_on_the_buy_side_and_the_reason_is_named(self, country, exchange, currency):
        why = ("coverage=94%; freshness=1.00; priceAgeDays=0.9; fundamentalPeriodAgeDays=350.0; officialFundamentals=OFFICIAL_CURRENT")
        view = ov.evidence_freshness_view("PASS", why, "2026-12-16T21:49:07+00:00", now=NOW, quote_observed="2026-12-16")
        assert view["effectiveEvidenceStatus"] == "BLOCK" and "price is" in view["blockReason"]
        for tier, expect in (("BUY", "HOLD"), ("ACCUMULATE", "HOLD"), ("HOLD", "HOLD"), ("REDUCE", "REDUCE"), ("SELL", "SELL")):
            out = ov.cap_for_evidence({"tier": tier, "label": tier, "flags": []}, "BLOCK", 0.8, block_reason=view["blockReason"])
            assert out["tier"] == expect
            if tier in ("BUY", "ACCUMULATE"):
                assert out["blockingGate"]["code"] == "EVIDENCE_BLOCK" and "price is" in out["blockingGate"]["detail"]

    def test_comparison_abstains_without_a_sector_benchmark_and_never_fills_one(self, country, exchange, currency):
        c = company(country, exchange, currency, sector_pe=None, raw_provider_fields={"exchange_pe_median_informational": 21.0})
        view = mv.comparison_view(c, [comparison_agent(c)])
        assert view["outcome"] == "ABSTAIN" and view["sectorMedianPe"] is None and view["scope"] == "MARKET_WIDE_CONTEXT_ONLY"
        sector = company(country, exchange, currency, sector_pe=24.0, raw_provider_fields={
            "peer_pe_benchmark_scope": "same_sector_scan_median", "peer_pe_benchmark_count": 9})
        sv = mv.comparison_view(sector, [comparison_agent(sector)])
        assert sv["scope"] == "SECTOR" and sv["peerCount"] == 9 and sv["outcome"] in ("FAVOURABLE", "NEUTRAL")

    def test_dividend_and_beta_do_not_invent_values(self, country, exchange, currency):
        c = company(country, exchange, currency)
        assert mv.dividend_view(c)["status"] == "UNAVAILABLE" and mv.beta_view(c)["value"] is None
        assert mv.dividend_view(company(country, exchange, currency, dividend_per_share=0.0))["status"] == "ZERO_REPORTED"


def test_conflicting_agents_are_flagged_without_hiding_a_pass():
    c = company("US", "NASDAQ", "USD")
    conflict = (AgentSignal("fundamental", 0.8, 0.8, "strong"), AgentSignal("risk", -0.8, 0.8, "weak"))
    ev = evidence_agent(c, conflict, now=NOW)
    assert ev.status == "PASS" and ev.contradictions
