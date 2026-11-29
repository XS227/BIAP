"""Exchange lists: never downloaded inside a user request, written to disk by jobs even when BIAP_GLOBAL_ONLINE_FIRST is set,
and /global/risk answers "data not yet available" for a ticker that is not in the stored list."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import global_api_server
import global_routes
from global_markets import universe_sync
from global_markets.cached_universe import PersistentUniverseProvider
from global_markets.country_packs import COUNTRY_PACKS
from global_markets.models import GlobalCompany, SourceEvidence
from global_markets.providers import GlobalProviderError, InstrumentUniverseProvider, ProviderRegistry
from global_markets.request_mode import LIST_NOT_YET_AVAILABLE, cache_only, stored_lists_only, user_request
from global_markets.runtime import build_registry

EXCHANGE = {"country": "DE", "exchange": "FRANKFURT"}


class Upstream(InstrumentUniverseProvider):
    provider_id = "official-fake-universe"

    def __init__(self, ticker: str = "NEW") -> None:
        self.ticker = ticker
        self.calls = 0

    def list_instruments(self, *, country=None, exchange=None):
        self.calls += 1
        return [GlobalCompany(country="DE", exchange="FRANKFURT", currency="EUR", ticker=self.ticker, name=f"{self.ticker} AG",
                              mic_code="XFRA", isin="DE0000000001",
                              sources=[SourceEvidence(provider=self.provider_id, source_type="instrument_reference", quality=0.9)])]


def _stored(tmp_path: Path, ticker: str = "OLD", age_days: float = 30) -> PersistentUniverseProvider:
    """A provider whose disk snapshot holds ``ticker`` and is ``age_days`` old."""
    provider = PersistentUniverseProvider(Upstream(ticker), data_dir=str(tmp_path))
    provider.refresh(**EXCHANGE)
    path = tmp_path / "universe" / "DE" / "FRANKFURT.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["fetchedAt"] = (datetime.now(timezone.utc) - timedelta(days=age_days)).isoformat()
    path.write_text(json.dumps(payload), encoding="utf-8")
    provider.upstream = Upstream("NEW")
    return provider


@pytest.mark.parametrize("mode", [user_request, cache_only])
def test_request_serves_stale_stored_list_without_download(tmp_path, mode):
    provider = _stored(tmp_path)
    with mode():
        rows = list(provider.list_instruments(**EXCHANGE))
    assert [r.ticker for r in rows] == ["OLD"] and provider.upstream.calls == 0
    assert rows[0].raw_provider_fields["catalog_cache"] == "fallback"
    assert not stored_lists_only()


def test_list_between_two_daily_runs_is_not_labelled_fallback(tmp_path):
    provider = _stored(tmp_path, age_days=1)
    with user_request():
        rows = list(provider.list_instruments(**EXCHANGE))
    assert rows[0].raw_provider_fields["catalog_cache"] == "fresh" and provider.upstream.calls == 0


def test_request_without_stored_list_says_not_yet_available(tmp_path):
    provider = PersistentUniverseProvider(Upstream(), data_dir=str(tmp_path))
    with user_request():
        with pytest.raises(GlobalProviderError, match="data not yet available"):
            list(provider.list_instruments(**EXCHANGE))
        with pytest.raises(GlobalProviderError, match="data not yet available"):
            provider.refresh(**EXCHANGE)
    assert provider.upstream.calls == 0


def test_job_refresh_returns_new_list_and_persists_it_under_online_first(tmp_path, monkeypatch):
    """The 2026-11-28 bug: the download was kept in memory only and the OLD disk list was returned, on every call."""
    provider = _stored(tmp_path)
    monkeypatch.setenv("BIAP_GLOBAL_ONLINE_FIRST", "1")
    first = list(provider.list_instruments(**EXCHANGE))
    second = list(provider.list_instruments(**EXCHANGE))
    assert [r.ticker for r in first] == ["NEW"] and [r.ticker for r in second] == ["NEW"]
    assert provider.upstream.calls == 1
    stored = json.loads((tmp_path / "universe" / "DE" / "FRANKFURT.json").read_text(encoding="utf-8"))
    assert [r["ticker"] for r in stored["instruments"]] == ["NEW"]
    assert not list((tmp_path / "universe" / "DE").glob("*.tmp"))


def _registry(provider) -> ProviderRegistry:
    registry = ProviderRegistry()
    registry.register_universe("DE", "FRANKFURT", provider)
    return registry


def test_api_requests_never_download_a_list(tmp_path, monkeypatch):
    provider = _stored(tmp_path)
    monkeypatch.setattr(global_routes, "build_registry", lambda: _registry(provider))
    client = TestClient(global_api_server.app)
    for query in ("", "?q=OLD", "?q=NOPE"):
        response = client.get(f"/global/instruments/DE/FRANKFURT{query}")
        assert response.status_code == 200, response.text
    assert client.get("/global/instruments/DE/FRANKFURT").json()["instruments"][0]["ticker"] == "OLD"
    assert provider.upstream.calls == 0


def test_api_without_stored_list_is_503_not_a_download(tmp_path, monkeypatch):
    provider = PersistentUniverseProvider(Upstream(), data_dir=str(tmp_path))
    monkeypatch.setattr(global_routes, "build_registry", lambda: _registry(provider))
    response = TestClient(global_api_server.app).get("/global/instruments/DE/FRANKFURT")
    assert response.status_code == 503 and response.json()["detail"] == LIST_NOT_YET_AVAILABLE
    assert provider.upstream.calls == 0


@pytest.mark.parametrize("stored", [True, False])
def test_risk_unknown_ticker_is_not_yet_available_without_download(tmp_path, monkeypatch, stored):
    provider = _stored(tmp_path) if stored else PersistentUniverseProvider(Upstream(), data_dir=str(tmp_path))
    if not stored:
        provider.upstream.calls = 0
    monkeypatch.setattr(global_routes, "build_registry", lambda: _registry(provider))
    monkeypatch.setattr(global_routes.risk_agent, "enabled", lambda: True)
    response = TestClient(global_api_server.app).post("/global/risk", json={"ticker": "NOSUCH", **EXCHANGE})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["level"] is None and body["status"] == "INSUFFICIENT_DATA" and body["calibration"] == "unavailable"
    assert body["dataNotYetAvailable"] is True and body["ticker"] == "NOSUCH" and body["version"] == 2
    assert any("data not yet available" in reason for reason in body["reasons"])
    assert provider.upstream.calls == 0


def test_other_routes_still_reject_an_unlisted_ticker(tmp_path, monkeypatch):
    provider = _stored(tmp_path)
    monkeypatch.setattr(global_routes, "build_registry", lambda: _registry(provider))
    response = TestClient(global_api_server.app).post("/global/analyze", json={"ticker": "NOSUCH", **EXCHANGE})
    assert response.status_code == 400 and "not listed" in response.json()["detail"]
    assert provider.upstream.calls == 0


def test_every_registered_list_provider_is_the_stored_one():
    """The no-download rule lives in PersistentUniverseProvider: no exchange may be registered without it."""
    registry = build_registry()
    for country, pack in COUNTRY_PACKS.items():
        for spec in pack.exchanges:
            assert isinstance(registry.universe(country, spec.code), PersistentUniverseProvider), (country, spec.code)


def test_daily_job_covers_every_agent_scope_exchange_and_not_iran(monkeypatch):
    seen: list[tuple[str, str]] = []

    class Provider:
        def refresh(self, *, country, exchange):
            seen.append((country, exchange))
            return [object()]

    class Registry:
        def universe(self, country, exchange):
            return Provider()

    monkeypatch.setattr(universe_sync, "build_registry", Registry)
    assert universe_sync.main(["--all-markets"]) == 0
    expected = {(c, e.code) for c, pack in COUNTRY_PACKS.items() if c != "IR" for e in pack.exchanges}
    assert set(seen) == expected and len(seen) == len(expected) and ("DE", "FRANKFURT") in expected
    assert not any(country == "IR" for country, _ in seen)
    seen.clear()
    assert universe_sync.main([]) == 0
    assert {c for c, _ in seen} <= {"SE", "NO", "FR", "IT", "GB", "US"}


class _Down(Upstream):
    def list_instruments(self, *, country=None, exchange=None):
        raise GlobalProviderError("upstream down")


def _job(monkeypatch, tmp_path, *, down: set[str], stored: set[str]) -> int:
    """Run the daily job on two exchanges, each with a real stored-list provider."""
    providers = {}
    for code in ("XETRA", "FRANKFURT"):
        provider = PersistentUniverseProvider(Upstream(), data_dir=str(tmp_path / code))
        if code in stored:
            path = tmp_path / code / "universe" / "DE" / f"{code}.json"
            provider.refresh(country="DE", exchange="FRANKFURT")
            payload = json.loads((path.parent / "FRANKFURT.json").read_text(encoding="utf-8"))
            path.write_text(json.dumps({**payload, "exchange": code}), encoding="utf-8")
        if code in down:
            provider.upstream = _Down()
        else:
            provider.refresh = lambda *, country, exchange: [object()]
        providers[code] = provider

    class Registry:
        def universe(self, country, exchange):
            return providers[exchange]

    monkeypatch.setattr(universe_sync, "build_registry", Registry)
    monkeypatch.setattr(universe_sync, "_all_exchanges", lambda: [("DE", "XETRA"), ("DE", "FRANKFURT")])
    return universe_sync.main(["--all-markets"])


def test_failed_market_with_a_stored_list_is_only_a_warning(monkeypatch, tmp_path, capsys):
    assert _job(monkeypatch, tmp_path, down={"XETRA"}, stored={"XETRA"}) == 0
    out = capsys.readouterr().out
    assert "UNIVERSE_SYNC warning DE:XETRA keeps stored list count=1" in out and "upstream down" in out
    assert "saved=1 warnings=1 failed_without_list=0" in out


def test_failed_market_without_a_stored_list_fails_the_job(monkeypatch, tmp_path, capsys):
    assert _job(monkeypatch, tmp_path, down={"XETRA"}, stored=set()) == 1
    assert "UNIVERSE_SYNC failed DE:XETRA no stored list" in capsys.readouterr().out


def test_a_stored_file_the_api_cannot_use_counts_as_no_list(monkeypatch, tmp_path):
    """IN/BSE on 2026-11-28: a file with an old schema is on disk but is not served."""
    path = tmp_path / "XETRA" / "universe" / "DE" / "XETRA.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"schemaVersion": 23, "country": "DE", "exchange": "XETRA", "instruments": [{}], "count": 1}),
                    encoding="utf-8")
    assert _job(monkeypatch, tmp_path, down={"XETRA"}, stored=set()) == 1


def test_job_that_saves_nothing_fails_even_when_every_list_is_stored(monkeypatch, tmp_path, capsys):
    assert _job(monkeypatch, tmp_path, down={"XETRA", "FRANKFURT"}, stored={"XETRA", "FRANKFURT"}) == 1
    assert "saved=0 warnings=2 failed_without_list=0" in capsys.readouterr().out
