from datetime import datetime, timedelta, timezone

import pytest

from global_markets.cached_market import PersistentMarketProvider
from global_markets.country_packs import get_exchange
from global_markets.lse_vendor_quotes import VENDOR_LABEL
from global_markets.models import GlobalCompany
from global_markets.nasdaq_nordic import NasdaqNordicOfficialClient
from global_markets.providers import GlobalProviderError
from global_markets.regional_yahoo_chart import RegionalYahooChartMarketProvider
from global_markets.scanner import GlobalMarketScanner

MARKETS = [("SE", "NASDAQ_STOCKHOLM", "SEK", "ERIC.B", "ERIC-B.ST"), ("DK", "NASDAQ_COPENHAGEN", "DKK", "NOVO.B", "NOVO-B.CO"),
           ("FI", "NASDAQ_HELSINKI", "EUR", "NOKIA", "NOKIA.HE"), ("IS", "NASDAQ_ICELAND", "ISK", "ICEAIR", "ICEAIR.IC")]


def _company(country, exchange, currency, ticker):
    return GlobalCompany(country=country, exchange=exchange, currency=currency, ticker=ticker, name=ticker,
                         mic_code=get_exchange(country, exchange).mic, isin="SE0000000001", instrument_type="Common Stock")


def _ts(days_ago):
    return int((datetime.now(timezone.utc) - timedelta(days=days_ago)).replace(hour=8, minute=0).timestamp())


def _payload(currency, days_ago=1, close=100.0):
    return {"chart": {"result": [{"meta": {"currency": currency, "exchangeName": "X"}, "timestamp": [_ts(days_ago + 1), _ts(days_ago)],
                                  "indicators": {"quote": [{"close": [90.0, close], "high": [95.0, 105.0], "low": [85.0, 95.0], "volume": [10, 20]}]}}],
                      "error": None}}


def _blocked(monkeypatch, answer):
    seen = []
    def refuse(self, **_):
        raise GlobalProviderError("Nasdaq Nordic Main Market request failed: ReadTimeout")
    def get(self, symbol):
        seen.append(symbol)
        return answer
    monkeypatch.setattr(NasdaqNordicOfficialClient, "_rows", refuse)
    monkeypatch.setattr(RegionalYahooChartMarketProvider, "_get", get)
    return seen


@pytest.mark.parametrize("country,exchange,currency,ticker,symbol", MARKETS)
def test_refused_nasdaq_falls_back_to_labelled_vendor_close(monkeypatch, country, exchange, currency, ticker, symbol):
    seen = _blocked(monkeypatch, _payload(currency))
    quotes, errors, label = NasdaqNordicOfficialClient().batch_quotes([_company(country, exchange, currency, ticker)], country, get_exchange(country, exchange))
    assert seen == [symbol] and errors == []
    assert quotes[0]["price"] == 100.0 and quotes[0]["priceSource"] == VENDOR_LABEL and "official" not in quotes[0]["provider"]
    assert label.startswith(VENDOR_LABEL) and "Nasdaq Nordic official price source unavailable" in label


def test_wrong_currency_gives_no_price(monkeypatch):
    _blocked(monkeypatch, _payload("USD"))
    quotes, errors, _ = NasdaqNordicOfficialClient().batch_quotes([_company(*MARKETS[0][:4])], "SE", get_exchange("SE", "NASDAQ_STOCKHOLM"))
    assert quotes == [] and "NASDAQ_STOCKHOLM" in errors[0]


def test_working_nasdaq_is_still_used(monkeypatch):
    monkeypatch.setattr(RegionalYahooChartMarketProvider, "_get", lambda *_: pytest.fail("vendor used"))
    monkeypatch.setattr(NasdaqNordicOfficialClient, "eligible_rows", lambda self, **_: ([{"isin": "SE0000000001", "lastSalePrice": "101", "volume": "5"}], {}))
    monkeypatch.setattr("global_markets.nasdaq_nordic._valid_isin", lambda v: v)
    quotes, _, label = NasdaqNordicOfficialClient().batch_quotes([_company(*MARKETS[0][:4])], "SE", get_exchange("SE", "NASDAQ_STOCKHOLM"))
    assert quotes[0]["price"] == 101 and "official" in quotes[0]["provider"] and VENDOR_LABEL not in label


@pytest.mark.parametrize("cached_days,expected", [(12, 100.0), (0, 77.0)])
def test_vendor_close_replaces_only_an_older_cached_price(monkeypatch, tmp_path, cached_days, expected):
    _blocked(monkeypatch, _payload("SEK"))
    company = _company(*MARKETS[0][:4])
    quotes, _, _ = NasdaqNordicOfficialClient().batch_quotes([company], "SE", get_exchange("SE", "NASDAQ_STOCKHOLM"))
    seed = GlobalMarketScanner._seed_screening_quote(company, quotes[0])
    now = datetime.now(timezone.utc)
    cache = {"fetchedAt": now.isoformat(), "provider": "yahoo-public-chart-global",
             "market": {"price": 77.0, "currency": "SEK", "price_observed_at": (now - timedelta(days=cached_days)).isoformat()}}
    assert PersistentMarketProvider(None, data_dir=str(tmp_path))._decode(seed, cache, fallback=True).price == expected


@pytest.mark.parametrize("minutes_after_close,expected", [(5, 90.0), (30, 100.0)])
def test_close_stamped_a_minute_early_is_kept_once_the_session_is_over(monkeypatch, minutes_after_close, expected):
    payload = _payload("EUR", days_ago=0)
    result = payload["chart"]["result"][0]
    start = result["timestamp"][-1]
    end = start + 30600
    result["meta"].update(regularMarketTime=end - 60, currentTradingPeriod={"regular": {"start": start, "end": end}})
    monkeypatch.setattr("global_markets.yahoo_chart.time.time", lambda: end + minutes_after_close * 60)
    _blocked(monkeypatch, payload)
    quotes, _, _ = NasdaqNordicOfficialClient().batch_quotes([_company(*MARKETS[2][:4])], "FI", get_exchange("FI", "NASDAQ_HELSINKI"))
    assert quotes[0]["price"] == expected
