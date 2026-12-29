"""Comparison peers for issuers without an official sector: the reviewed supplement sector (current sector, not point-in-time), labelled."""
from global_markets import service
from global_markets.models import GlobalCompany
from global_markets.performance_agent import SECTOR_SUPPLEMENT_LABEL, load_config, load_sector_supplement


def _co(**kw):
    base = dict(country="DE", exchange="XETRA", mic_code="XETR", currency="EUR", ticker="X", name="X AG", sector=None)
    base.update(kw)
    return GlobalCompany(**base)


def _entry():
    entries = load_sector_supplement(load_config()).get("entries") or {}
    key = next(k for k in entries if k.startswith("DE:XETRA:"))
    c, ex, t = key.split(":")
    return c, ex, t, entries[key]["sector"]


def test_supplement_sector_is_used_only_when_the_official_sector_is_missing_and_is_labelled():
    c, ex, t, sector = _entry()
    assert service._benchmark_sector(_co(country=c, exchange=ex, ticker=t)) == (sector, SECTOR_SUPPLEMENT_LABEL)
    assert service._benchmark_sector(_co(country=c, exchange=ex, ticker=t, sector="Utilities")) == ("Utilities", None)
    assert service._benchmark_sector(_co(ticker="NOT_IN_SUPPLEMENT")) == ("", None)


def test_peer_values_match_peers_on_the_supplement_sector_and_nothing_else():
    c, ex, t, sector = _entry()
    rows = [{"company": {"ticker": f"P{i}", "name": f"Peer {i}", "sector": sector, "pe": 10.0 + i}} for i in range(4)]
    same_sector, _ = service._peer_metric_values(_co(country=c, exchange=ex, ticker=t), rows, "pe", 500)
    assert len(same_sector) == 4
    assert service._peer_metric_values(_co(ticker="NOT_IN_SUPPLEMENT"), rows, "pe", 500)[0] == []
