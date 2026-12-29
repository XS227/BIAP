"""Bounded retry for single public downloads: retries timeouts/5xx, never 403/429, re-raises the final failure."""
import pytest
import requests

from global_markets import http_retry as hr


class Resp:
    def __init__(self, status):
        self.status_code = status


def _patch(monkeypatch, outcomes, calls):
    def fake_get(url, **kw):
        calls.append(kw["timeout"])
        out = outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return Resp(out)
    monkeypatch.setattr(hr.requests, "get", fake_get)


def test_timeout_then_success_waits_with_backoff(monkeypatch):
    calls, waits = [], []
    _patch(monkeypatch, [requests.ReadTimeout("x"), 503, 200], calls)
    assert hr.get_with_retry("https://example.test/x", sleeper=waits.append).status_code == 200
    assert len(calls) == 3 and len(waits) == 2 and 4 <= waits[0] <= 6 and 12 <= waits[1] <= 18
    assert calls[0] == (10.0, 45.0)                                      # connect and read timeouts are separate


@pytest.mark.parametrize("status", [429, 403, 404])
def test_rate_limit_and_client_errors_are_never_retried(monkeypatch, status):
    calls, waits = [], []
    _patch(monkeypatch, [status, 200], calls)
    assert hr.get_with_retry("https://example.test/x", sleeper=waits.append).status_code == status
    assert len(calls) == 1 and waits == []


def test_final_failure_is_reraised_after_the_bounded_attempts(monkeypatch):
    calls, waits = [], []
    _patch(monkeypatch, [requests.ReadTimeout("a"), requests.ConnectionError("b"), requests.ReadTimeout("c")], calls)
    with pytest.raises(requests.ReadTimeout):
        hr.get_with_retry("https://example.test/x", sleeper=waits.append)
    assert len(calls) == 3 and len(waits) == 2
    _patch(monkeypatch, [500, 502, 504], calls)
    with pytest.raises(requests.HTTPError):
        hr.get_with_retry("https://example.test/x", sleeper=lambda s: None)


def test_providers_use_the_retrying_getter(monkeypatch):
    from global_markets import nasdaq_nordic, us_official
    seen = []
    monkeypatch.setattr(us_official, "get_with_retry", lambda *a, **k: seen.append("us") or (_ for _ in ()).throw(requests.ReadTimeout("t")))
    monkeypatch.setattr(nasdaq_nordic, "get_with_retry", lambda *a, **k: seen.append("nordic") or (_ for _ in ()).throw(requests.ReadTimeout("t")))
    from global_markets.providers import GlobalProviderError
    with pytest.raises(GlobalProviderError, match="screener failed: ReadTimeout"):
        us_official.NasdaqUSFullScreenerClient()._rows()
    with pytest.raises(GlobalProviderError, match="request failed: ReadTimeout"):
        nasdaq_nordic.NasdaqNordicOfficialClient()._rows(country="DK", exchange="NASDAQ_COPENHAGEN")
    assert seen == ["us", "nordic"]
