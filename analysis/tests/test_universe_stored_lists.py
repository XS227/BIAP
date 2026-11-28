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


def test_daily_job_covers_every_exchange_and_reports_failures(monkeypatch):
    seen: list[tuple[str, str]] = []

    class Provider:
        def refresh(self, *, country, exchange):
            seen.append((country, exchange))
            if (country, exchange) == ("DE", "XETRA"):
                raise GlobalProviderError("upstream down")
            return [object()]

    class Registry:
        def universe(self, country, exchange):
            return Provider()

    monkeypatch.setattr(universe_sync, "build_registry", Registry)
    assert universe_sync.main(["--all-markets"]) == 1
    expected = {(c, e.code) for c, pack in COUNTRY_PACKS.items() for e in pack.exchanges}
    assert set(seen) == expected and ("DE", "FRANKFURT") in expected and len(seen) == len(expected)
    seen.clear()
    assert universe_sync.main([]) == 0
    assert {c for c, _ in seen} <= {"SE", "NO", "FR", "IT", "GB", "US"}
