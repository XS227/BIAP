"""Free cash flow only from a verified operating cash flow AND CapEx of the same fiscal period (Markets, Amazon-shaped filer)."""
from global_markets.models import GlobalCompany
from global_markets.sec_edgar import SECEdgarFundamentalsProvider


def _concept(value, *, end="2025-12-31", filed="2026-02-06", start="2025-01-01", fy=2025, unit="USD"):
    return {"units": {unit: [{"form": "10-K", "fp": "FY", "fy": fy, "start": start, "end": end, "filed": filed, "val": value}]}}


def _enrich(monkeypatch, gaap):
    provider = SECEdgarFundamentalsProvider(user_agent="BIAP test test@example.com")
    monkeypatch.setattr(provider, "_resolve_cik", lambda company: 1018724)
    monkeypatch.setattr(provider, "_get_json", lambda url: {"entityName": "Test Retail Inc.", "facts": {"us-gaap": gaap}})
    company = GlobalCompany(country="US", exchange="NASDAQ", mic_code="XNAS", currency="USD", ticker="TEST", name="Test Retail Inc.")
    return provider.enrich_fundamentals(company)


BASE = {"RevenueFromContractWithCustomerExcludingAssessedTax": _concept(716_924_000_000), "NetIncomeLoss": _concept(77_670_000_000),
        "Assets": _concept(800_000_000_000), "NetCashProvidedByUsedInOperatingActivities": _concept(139_514_000_000)}


def test_capex_reported_only_as_productive_assets_gives_fcf(monkeypatch):
    got = _enrich(monkeypatch, {**BASE, "PaymentsToAcquireProductiveAssets": _concept(131_819_000_000),
                                "PaymentsToAcquirePropertyPlantAndEquipment": _concept(6_737_000_000, end="2016-12-31", fy=2016, start="2016-01-01", filed="2017-02-10")})
    assert got.operating_cash_flow == 139_514_000_000
    assert got.free_cash_flow == 139_514_000_000 - 131_819_000_000      # the 2016 PP&E fact is stale and must not be picked


def test_current_ppe_tag_still_wins_when_it_is_the_newest(monkeypatch):
    got = _enrich(monkeypatch, {**BASE, "PaymentsToAcquirePropertyPlantAndEquipment": _concept(100_000_000_000),
                                "PaymentsToAcquireProductiveAssets": _concept(131_819_000_000)})
    assert got.free_cash_flow == 139_514_000_000 - 100_000_000_000      # tie on period: tag order decides, as before


def test_no_capex_means_no_free_cash_flow(monkeypatch):
    got = _enrich(monkeypatch, dict(BASE))
    assert got.operating_cash_flow == 139_514_000_000 and got.free_cash_flow is None


def test_capex_from_an_older_period_than_ocf_is_not_mixed_in(monkeypatch):
    stale = _concept(90_000_000_000, end="2024-12-31", fy=2024, start="2024-01-01", filed="2025-02-06")
    got = _enrich(monkeypatch, {**BASE, "PaymentsToAcquireProductiveAssets": stale})
    assert got.free_cash_flow is None


def test_no_operating_cash_flow_means_no_free_cash_flow(monkeypatch):
    base = {k: v for k, v in BASE.items() if k != "NetCashProvidedByUsedInOperatingActivities"}
    got = _enrich(monkeypatch, {**base, "PaymentsToAcquireProductiveAssets": _concept(131_819_000_000)})
    assert got.free_cash_flow is None
