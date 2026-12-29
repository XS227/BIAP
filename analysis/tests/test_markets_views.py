"""Markets display views across the supported market codes: abstain vs neutral, sector vs market-wide scope, dividend and beta honesty."""
from types import SimpleNamespace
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


from global_markets import decision_logic as dl


def _sig(agent, vote, conf):
    return AgentSignal(agent, vote, conf, "t")


def test_breakdown_reproduces_the_real_score_and_confidence_and_names_the_abstainers(monkeypatch):
    monkeypatch.setattr(dl, "is_v2", lambda: True)
    sigs = [_sig("fundamental", 0.7, 0.8), _sig("risk", 0.78, 0.7), _sig("forecast", 0.2, 0.6), _sig("comparison", -0.5, 0.25), _sig("liquidity", 0.0, 0.0)]
    b = mv.decision_breakdown(sigs)
    score, conf = dl.weighted_score_v2(sigs)
    assert b["score"] == pytest.approx(score, abs=1e-6) and b["decisionConfidence"] == pytest.approx(conf, abs=1e-6)
    assert b["abstainingAgents"] == ["comparison", "liquidity"] and b["countedAgents"] == 3 and b["confidenceScaledForFewAgents"] is True
    by = {r["agent"]: r for r in b["agents"]}
    assert by["comparison"]["counted"] is False and by["comparison"]["weightShare"] == 0.0 and "no usable data" in by["comparison"]["excludedBecause"]
    assert sum(r["weightShare"] for r in b["agents"]) == pytest.approx(1.0, abs=1e-3)
    assert sum(r["contribution"] for r in b["agents"]) == pytest.approx(score, abs=1e-3)
    assert b["constants"]["dataMinConfidence"] == 0.30 and "rank-based" in b["tierNote"]


def test_breakdown_with_four_active_agents_is_not_scaled_and_all_abstaining_gives_zero(monkeypatch):
    monkeypatch.setattr(dl, "is_v2", lambda: True)
    four = [_sig(a, 0.4, 0.7) for a in ("a", "b", "c", "d")]
    b = mv.decision_breakdown(four)
    assert b["confidenceScaledForFewAgents"] is False and b["decisionConfidence"] == pytest.approx(0.7)
    none = mv.decision_breakdown([_sig("a", 0.9, 0.1), _sig("b", -0.9, 0.0)])
    assert none["score"] == 0.0 and none["decisionConfidence"] == 0.0 and none["countedAgents"] == 0 and none["abstainingAgents"] == ["a", "b"]


def test_breakdown_v1_counts_every_agent_like_the_old_formula(monkeypatch):
    monkeypatch.setattr(dl, "is_v2", lambda: False)
    sigs = [_sig("a", 0.5, 0.8), _sig("b", -0.5, 0.2)]
    b = mv.decision_breakdown(sigs)
    expect = (0.5 * 0.8 + -0.5 * 0.2) / (0.8 + 0.2)
    assert b["logic"] == "v1" and b["score"] == pytest.approx(expect) and b["abstainingAgents"] == [] and b["constants"] == {}


def _peers(values, sector="Tech"):
    return [{"ticker": f"P{i}", "name": f"Peer {i}", "value": v, "sameSector": True} for i, v in enumerate(values)]


def test_peer_table_has_names_sample_size_median_and_mean_from_the_same_entries():
    table = {"state": "ok", "scope": "same_sector_scan_median", "sectorLabel": "Tech", "entries": _peers([10, 20, 30, 100])}
    v = mv.peer_table_view(SimpleNamespace(pe=35.0), table)
    assert v["status"] == "AVAILABLE" and v["sampleSize"] == 4 and v["median"] == 25.0 and v["mean"] == 40.0
    assert [p["name"] for p in v["peers"]] == ["Peer 0", "Peer 1", "Peer 2", "Peer 3"] and v["companyValue"] == 35.0
    assert "mean follows outliers" in v["note"] and "Same-sector" in v["note"]
    comp = mv.attach_peer_table({"averagePe": None}, v)
    assert comp["averagePe"] == 40.0 and comp["peerNames"][0] == "Peer 0" and comp["peerNamesNote"].startswith("All 4")


def test_peer_table_unavailable_states_estimate_nothing():
    for state, word in (("scan_cache_missing", "no stored scan"), ("scan_cache_stale", "older than 24 hours"), ("ok", "fewer than 3")):
        v = mv.peer_table_view(SimpleNamespace(pe=None), {"state": state, "entries": []})
        assert v["status"] == "UNAVAILABLE" and v["median"] is None and v["mean"] is None and v["peers"] == [] and word in v["note"]
    comp = {"averagePe": None, "peerNames": None}
    assert mv.attach_peer_table(comp, mv.peer_table_view(SimpleNamespace(pe=None), None)) is comp


def test_peer_table_caps_the_list_and_says_how_many_were_left_out_exchange_scope_is_context_only():
    table = {"state": "ok", "scope": "same_exchange_scan_median", "entries": _peers(list(range(1, 31)))}
    v = mv.peer_table_view(SimpleNamespace(pe=12), table)
    assert len(v["peers"]) == 25 and v["omittedPeers"] == 5 and v["sampleSize"] == 30 and v["median"] == 15.5
    assert "context only" in v["note"]
    assert mv.attach_peer_table({}, v)["peerNamesNote"] == "25 of 30 peers shown."


def test_service_peer_table_uses_the_same_filters_as_the_benchmark(monkeypatch):
    from global_markets import service
    company = SimpleNamespace(ticker="OWN", country="SE", exchange="NASDAQ_STOCKHOLM", sector="Tech", isin=None, lei=None, name="Own", cik=None)
    rows = [{"company": {"ticker": t, "name": f"N{t}", "pe": pe, "sector": sec, "lei": f"LEI{t:0<17}"[:20]}} for t, pe, sec in
            [("A", 10, "Tech"), ("B", 20, "Tech"), ("C", 30, "tech"), ("D", -5, "Tech"), ("E", 900, "Tech"), ("OWN", 12, "Tech"), ("F", 15, "Bank")]]
    monkeypatch.setattr(service, "_scan_peer_state", lambda c: (rows, "ok"))
    monkeypatch.setattr(service, "_benchmark_sector", lambda c: ("Tech", None))
    table = service._peer_table(company)
    assert table["scope"] == "same_sector_scan_median" and [e["ticker"] for e in table["entries"]] == ["A", "B", "C"]
    values = service._peer_metric_values(company, rows, "pe", 500)
    assert values == ([10.0, 20.0, 30.0], [10.0, 20.0, 30.0, 15.0])      # unchanged contract: D (<=0), E (>=500) and the issuer itself are excluded


def test_metrics_audit_states_formula_inputs_and_gaps_without_estimating():
    c = GlobalCompany(country="US", exchange="NASDAQ", currency="USD", ticker="X", name="X", price=100.0, eps=5.0, pe=20.0, net_income=50.0,
                      total_equity=500.0, total_assets=1000.0, operating_cash_flow=80.0, free_cash_flow=30.0, filing_period_end="2025-12-31",
                      raw_provider_fields={"derived_metrics": ["pe=price/eps", "ev_ebitda_withheld:enterprise_value_input_missing(total_debt)"]})
    a = mv.metrics_audit_view(c)
    by = {m["key"]: m for m in a["metrics"]}
    assert by["pe"]["value"] == 20.0 and by["pe"]["basis"] == "derived" and by["pe"]["inputs"]["eps"] == 5.0
    assert by["roe"]["value"] == 10.0 and by["roa"]["value"] == 5.0 and "period-end" in by["roe"]["formula"]
    assert by["fcf"]["value"] == 30.0 and by["fcf"]["periodEnd"] == "2025-12-31"
    assert by["ev_ebitda"]["status"] == "UNAVAILABLE" and "enterprise_value_input_missing" in by["ev_ebitda"]["reason"]
    assert by["pb"]["status"] == "UNAVAILABLE" and by["pb"]["value"] is None
    empty = {m["key"]: m for m in mv.metrics_audit_view(GlobalCompany(country="US", exchange="NASDAQ", currency="USD", ticker="Y", name="Y"))["metrics"]}
    assert all(m["status"] == "UNAVAILABLE" and m["value"] is None and m["reason"] for m in empty.values())
    assert "operating cash flow" in empty["fcf"]["reason"]


def _hist(pts, provider="yahoo-public-chart-global", ccy="USD"):
    return {"provider": provider, "identity": {"currency": ccy}, "updatedAt": "2026-10-15T00:00:00+00:00", "points": pts}


def test_price_history_shows_stored_closes_as_saved_and_labels_a_stale_end(tmp_path, monkeypatch):
    c = GlobalCompany(country="US", exchange="NASDAQ", currency="USD", ticker="AMZN", name="A", price=250.0, price_observed_at="2026-12-16T21:00:00+00:00")
    pts = [{"date": f"2026-10-{d:02d}", "close": 250.0 + d, "volume": 1e6} for d in (1, 2, 5, 6)] + [{"date": "2026-10-07", "close": -1}, {"date": "bad", "close": 5}, {"date": "2026-10-08", "close": None}]
    v = mv.price_history_view(c, datetime(2026, 12, 29, tzinfo=timezone.utc), read=lambda path, default=None: _hist(pts), )
    assert v["status"] == "UNAVAILABLE"            # no file exists in this tmp data root: nothing is invented
    from global_markets import history_store as hs
    monkeypatch.setenv("BIAP_GLOBAL_DATA_DIR", str(tmp_path))
    hs.persist_daily_history(c, "yahoo-public-chart-global", pts)
    v = mv.price_history_view(c, datetime(2026, 12, 29, tzinfo=timezone.utc))
    assert v["status"] == "AVAILABLE" and [p["date"] for p in v["points"]] == ["2026-10-01", "2026-10-02", "2026-10-05", "2026-10-06"]
    assert v["lastDate"] == "2026-10-06" and v["stale"] is True and v["lastAgeDays"] > 80 and "not extended to today" in v["note"]
    assert "unofficial" in v["sourceNote"] and "raw close" in v["adjustment"] and v["lastCloseVsQuotePct"] is None
    fresh = mv.price_history_view(c, datetime(2026, 10, 8, tzinfo=timezone.utc))
    assert fresh["stale"] is False and fresh["note"].startswith("Stored daily closes")


def test_price_history_caps_points_flags_gaps_and_compares_with_a_same_day_quote(tmp_path, monkeypatch):
    from global_markets import history_store as hs
    monkeypatch.setenv("BIAP_GLOBAL_DATA_DIR", str(tmp_path))
    c = GlobalCompany(country="GB", exchange="LSE", currency="GBP", ticker="SHEL", name="S", price=40.0, price_observed_at="2026-03-31T16:30:00+00:00")
    from datetime import date, timedelta
    days = [date(2025, 1, 1) + timedelta(days=i) for i in range(400)]
    pts = [{"date": d.isoformat(), "close": 30.0 + i * 0.01} for i, d in enumerate(days) if not (date(2025, 4, 1) <= d <= date(2025, 4, 20))]
    hs.persist_daily_history(c, "yahoo-public-chart-global", pts)
    v = mv.price_history_view(c, datetime(2026, 2, 5, tzinfo=timezone.utc), max_points=100)
    assert v["pointCount"] == 100 and v["storedPointCount"] == len(pts) and v["firstDate"] > "2025-09-01"
    full = mv.price_history_view(c, datetime(2026, 2, 5, tzinfo=timezone.utc), max_points=1000)
    assert full["gapsOver10Days"] == 1 and "gap(s) longer than 10 days" in full["note"]
    c2 = GlobalCompany(country="GB", exchange="LSE", currency="GBP", ticker="SHEL", name="S", price=36.0, price_observed_at=f"{pts[-1]['date']}T16:30:00+00:00")
    assert mv.price_history_view(c2, datetime(2026, 2, 5, tzinfo=timezone.utc))["lastCloseVsQuotePct"] is not None


def test_governance_view_thresholds_match_the_agent_and_the_result_is_quoted_not_changed():
    import inspect
    from global_markets import governance as g
    sig = inspect.signature(g.decision_governance_agent).parameters
    v = mv.governance_view({"action": "REVIEW", "final_call": "HOLD_OR_WATCH", "escalated": True, "review_reasons": ["evidence gate returned WARN"], "reasoning": "Escalated"})
    assert v["thresholds"]["acceptAtOrAbove"] == sig["accept_threshold"].default and v["thresholds"]["humanReviewFrom"] == sig["escalate_threshold"].default
    assert v["thresholds"]["abstainBelow"] == sig["escalate_threshold"].default
    assert any(str(g.MIN_BUY_PEER_GROUP) in t for t in v["reviewTriggers"])
    assert v["result"]["action"] == "REVIEW" and v["result"]["review_reasons"] == ["evidence gate returned WARN"] and "never creates or reverses a direction" in v["role"]
    assert "separate engine" in v["relationToInvestmentRanking"] and "final call" in v["withoutInvestmentRanking"]
    assert mv.governance_view(None)["result"]["action"] is None
