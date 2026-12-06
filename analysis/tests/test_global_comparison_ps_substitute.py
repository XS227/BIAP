"""Loss-making issuers (no valid positive P/E): P/S vs a same-sector median as a labelled, zero-weight substitute."""
from global_markets import service
from global_markets.core_agents import comparison_agent
from global_markets.models import GlobalCompany


def _co(**kw):
    base = dict(country="DE", exchange="XETRA", mic_code="XETR", currency="EUR", reporting_currency="EUR", ticker="LOSS", name="Loss AG", sector="Technology",
                price=10.0, eps=-1.0, net_income=-5e6, revenue=50e6, market_cap=100e6)
    base.update(kw)
    return GlobalCompany(**base)


def _peer(i, cap, rev, **kw):
    c = {"ticker": f"P{i}", "name": f"Peer {i}", "sector": "Technology", "currency": "EUR", "reporting_currency": "EUR", "market_cap": cap, "revenue": rev}
    c.update(kw)
    return {"company": c}


def _rows(n=4):
    return [_peer(i, 100e6 * (i + 1), 100e6) for i in range(n)]         # P/S 1, 2, 3, 4 -> median 2.5


def test_loss_maker_gets_a_labelled_neutral_zero_weight_ps_comparison(monkeypatch):
    monkeypatch.setattr(service, "_scan_peer_rows", lambda company: _rows())
    block = service._peer_ps_benchmark(_co(), 100e6)
    assert block["ps"] == 2.0 and block["value"] == 2.5 and block["count"] == 4 and block["scope"] == "same_sector_scan_median"
    sig = comparison_agent(_co(raw_provider_fields={"peer_ps_benchmark": block}))
    assert sig.vote == 0.0 and sig.confidence == 0.0
    assert "P/S 2.00 vs same-sector median 2.50 (-20%, 4 peers)" in sig.reasoning
    assert "substitute for a loss-making issuer" in sig.reasoning and "information only, zero weight in the decision" in sig.reasoning


def test_profitable_issuer_never_gets_the_ps_substitute(monkeypatch):
    monkeypatch.setattr(service, "_scan_peer_rows", lambda company: _rows())
    assert service._peer_ps_benchmark(_co(eps=2.0, net_income=5e6), 100e6) is None


def test_fewer_than_three_same_sector_peers_or_other_sector_or_currency_give_no_benchmark(monkeypatch):
    monkeypatch.setattr(service, "_scan_peer_rows", lambda company: _rows(2))
    assert service._peer_ps_benchmark(_co(), 100e6) is None
    monkeypatch.setattr(service, "_scan_peer_rows", lambda company: [_peer(i, 100e6, 100e6, sector="Energy") for i in range(5)])
    assert service._peer_ps_benchmark(_co(), 100e6) is None
    monkeypatch.setattr(service, "_scan_peer_rows", lambda company: [_peer(i, 100e6, 100e6, reporting_currency="USD") for i in range(5)])
    assert service._peer_ps_benchmark(_co(), 100e6) is None


def test_missing_market_cap_revenue_or_sector_gives_no_benchmark(monkeypatch):
    monkeypatch.setattr(service, "_scan_peer_rows", lambda company: _rows())
    assert service._peer_ps_benchmark(_co(market_cap=None), None) is None
    assert service._peer_ps_benchmark(_co(revenue=0.0), 100e6) is None
    assert service._peer_ps_benchmark(_co(sector=None), 100e6) is None


def test_without_a_benchmark_the_comparison_agent_still_abstains():
    sig = comparison_agent(_co())
    assert sig.confidence == 0.0 and sig.reasoning == "valid positive P/E unavailable"
