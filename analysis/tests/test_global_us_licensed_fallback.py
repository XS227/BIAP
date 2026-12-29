import pytest

from global_markets.country_packs import get_exchange
from global_markets.providers import GlobalProviderError
from global_markets.scanner import GlobalMarketScanner


class _Bulk:
    def batch_quotes(self, companies, country, spec):
        return [{"ticker": "AAPL", "price": 1.0}], [], "EODHD bulk"


def _scanner(monkeypatch, bulk):
    scanner = GlobalMarketScanner()
    def refuse(*_):
        raise GlobalProviderError("Nasdaq full screener failed: ReadTimeout")
    monkeypatch.setattr(scanner.us_screener, "batch_quotes", refuse)
    scanner.eodhd_bulk = bulk
    return scanner


def test_us_uses_licensed_bulk_when_nasdaq_refuses(monkeypatch):
    quotes, errors, label, reused = _scanner(monkeypatch, _Bulk())._stage_one_quotes([], "US", get_exchange("US", "NYSE"))
    assert quotes and errors == [] and not reused and "fallback after Nasdaq screener outage" in label


def test_us_still_fails_closed_without_a_licensed_key(monkeypatch):
    with pytest.raises(GlobalProviderError):
        _scanner(monkeypatch, None)._stage_one_quotes([], "US", get_exchange("US", "NYSE"))
