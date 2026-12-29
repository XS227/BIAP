"""EPS derived as net income / weighted-average shares when no EPS is tagged for the latest fiscal period (Airbnb, ADT)."""
from global_markets.models import GlobalCompany
from global_markets.sec_edgar import SECEdgarFundamentalsProvider


def _c(value, unit="USD", end="2025-12-31"):
    return {"units": {unit: [{"form": "10-K", "fp": "FY", "fy": 2025, "start": f"{end[:4]}-01-01", "end": end, "filed": "2026-02-20", "val": value}]}}


def _provider(monkeypatch, extra):
    provider = SECEdgarFundamentalsProvider(user_agent="BIAP test test@example.com")
    monkeypatch.setattr(provider, "_resolve_cik", lambda company: 1559720)
    gaap = {"Revenues": _c(12_000_000_000), "NetIncomeLoss": _c(2_500_000_000), "Assets": _c(20_000_000_000), "Liabilities": _c(12_000_000_000), **extra}
    monkeypatch.setattr(provider, "_get_json", lambda url: {"entityName": "Airbnb, Inc.", "facts": {"us-gaap": gaap}})
    return provider


def _company():
    return GlobalCompany(country="US", exchange="NASDAQ", mic_code="XNAS", currency="USD", ticker="ABNB", name="Airbnb, Inc. - Class A Common Stock")


def test_eps_is_derived_from_weighted_shares_and_marked(monkeypatch):
    out = _provider(monkeypatch, {"WeightedAverageNumberOfSharesOutstandingBasic": _c(625_000_000, unit="shares")}).enrich_fundamentals(_company())
    assert round(out.eps, 4) == 4.0
    d = out.raw_provider_fields["eps_derived"]
    assert d["status"] == "derived" and d["weighted_average_shares"] == 625_000_000 and d["period_end"] == "2025-12-31"


def test_tagged_eps_is_never_replaced(monkeypatch):
    out = _provider(monkeypatch, {"EarningsPerShareDiluted": _c(3.9, unit="USD/shares"),
                                  "WeightedAverageNumberOfSharesOutstandingBasic": _c(625_000_000, unit="shares")}).enrich_fundamentals(_company())
    assert out.eps == 3.9 and "eps_derived" not in out.raw_provider_fields


def test_stale_eps_of_an_older_year_is_not_carried_forward(monkeypatch):
    out = _provider(monkeypatch, {"EarningsPerShareDiluted": _c(-0.57, unit="USD/shares", end="2019-12-31"),
                                  "WeightedAverageNumberOfSharesOutstandingBasic": _c(625_000_000, unit="shares")}).enrich_fundamentals(_company())
    assert round(out.eps, 4) == 4.0 and out.raw_provider_fields["eps_derived"]["status"] == "derived"


def test_no_weighted_shares_means_no_eps(monkeypatch):
    out = _provider(monkeypatch, {}).enrich_fundamentals(_company())
    assert out.eps is None and "eps_derived" not in out.raw_provider_fields


def test_weighted_shares_of_another_period_are_not_used(monkeypatch):
    out = _provider(monkeypatch, {"WeightedAverageNumberOfSharesOutstandingBasic": _c(600_000_000, unit="shares", end="2024-12-31")}).enrich_fundamentals(_company())
    assert out.eps is None
