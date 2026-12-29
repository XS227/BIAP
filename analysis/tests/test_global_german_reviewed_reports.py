from __future__ import annotations

import pytest

from global_markets.german_reviewed_reports import GermanReviewedAnnualReportProvider
from global_markets.models import GlobalCompany
from global_markets.providers import GlobalProviderError


def _mbg(*, ticker: str = "MBG", isin: str = "DE0007100000") -> GlobalCompany:
    return GlobalCompany(
        country="DE",
        exchange="XETRA",
        mic_code="XETR",
        currency="EUR",
        ticker=ticker,
        name="MERCEDES-BENZ GRP NA O.N.",
        isin=isin,
    )


def test_mercedes_reviewed_annual_report_snapshot_is_official_and_current():
    enriched = GermanReviewedAnnualReportProvider().enrich_fundamentals(_mbg())

    assert enriched.filing_period_end == "2025-12-31"
    assert enriched.revenue == 132_214_000_000
    assert enriched.revenue_prev == 145_594_000_000
    assert enriched.net_income == 5_331_000_000
    assert enriched.total_assets == 255_466_000_000
    assert enriched.total_liabilities == 161_226_000_000
    assert enriched.total_equity == 94_240_000_000
    assert enriched.retained_earnings == 77_631_000_000
    assert enriched.current_assets == 102_132_000_000
    assert enriched.current_liabilities == 73_768_000_000
    assert enriched.cash_and_equivalents == 12_254_000_000
    assert enriched.operating_cash_flow == 18_006_000_000
    assert enriched.free_cash_flow == 8_264_000_000
    assert enriched.total_debt == 100_006_000_000
    assert enriched.eps == 5.34
    assert enriched.sources[-1].provider == "de-reviewed-issuer-annual-report"
    assert enriched.sources[-1].source_type == "official_issuer_financial_statement"
    assert enriched.sources[-1].audit_status == "audited"


def test_reviewed_german_report_requires_exact_isin_and_ticker():
    provider = GermanReviewedAnnualReportProvider()
    with pytest.raises(GlobalProviderError, match="no reviewed"):
        provider.enrich_fundamentals(_mbg(isin="DE0000000001"))
    with pytest.raises(GlobalProviderError, match="ticker mismatch"):
        provider.enrich_fundamentals(_mbg(ticker="NOTMBG"))


@pytest.mark.parametrize(
    ("ticker", "isin", "period", "revenue", "assets", "current_assets", "current_liabilities"),
    [
        ("SHL", "DE000SHL1006", "2025-09-30", 23_375_000_000, 44_370_000_000, 14_098_000_000, 12_644_000_000),
        ("KBX", "DE000KBX1006", "2025-12-31", 7_817_000_000, 8_883_000_000, 4_897_000_000, 2_622_000_000),
        ("BEZ", "DE0005201602", "2025-12-31", 162_900_000, 129_752_000, 74_171_000, 73_636_000),
    ],
)
def test_reviewed_report_registry_covers_remaining_regulated_canaries(
    ticker, isin, period, revenue, assets, current_assets, current_liabilities
):
    provider = GermanReviewedAnnualReportProvider()
    company = GlobalCompany(
        country="DE",
        exchange="XETRA",
        mic_code="XETR",
        currency="EUR",
        ticker=ticker,
        name=ticker,
        isin=isin,
    )

    enriched = provider.enrich_fundamentals(company)

    assert enriched.filing_period_end == period
    assert enriched.revenue == revenue
    assert enriched.total_assets == assets
    assert enriched.current_assets == current_assets
    assert enriched.current_liabilities == current_liabilities
    assert enriched.sources[-1].provider == "de-reviewed-issuer-annual-report"
    assert enriched.sources[-1].audit_status == "audited"


@pytest.mark.parametrize(
    ("ticker", "isin", "expected_sector", "expected_assets"),
    [
        ("MUX", "DE000A2NB650", "Industrials", 5_184_200_000),
        ("UBK", "DE0005570808", "Banking", 7_030_980_000),
        ("BENH", "DE000A11QLP3", "Real Estate", 99_396_000),
        ("KGR", "DE0006336001", "Industrials", 104_494_653.19),
        ("INS", "DE000A2NBX80", "Real Estate", 1_818_151_000),
    ],
)
def test_mux_umweltbank_beno_reviewed_reports(ticker, isin, expected_sector, expected_assets):
    provider = GermanReviewedAnnualReportProvider()
    company = GlobalCompany(
        country="DE",
        exchange="FRANKFURT",
        mic_code="XFRA",
        currency="EUR",
        ticker=ticker,
        name=ticker,
        isin=isin,
    )

    enriched = provider.enrich_fundamentals(company)

    assert enriched.filing_period_end == "2025-12-31"
    assert enriched.total_assets == expected_assets
    assert enriched.sector == expected_sector
    assert enriched.sources[-1].provider == "de-reviewed-issuer-annual-report"
    assert enriched.sources[-1].audit_status == "audited"
    assert enriched.audit_opinion == "unqualified"

    if ticker == "MUX":
        assert enriched.ebitda == 675_300_000
        assert enriched.current_assets == 2_914_700_000
        assert enriched.current_liabilities == 3_325_200_000
        assert enriched.total_debt == 1_654_900_000
    elif ticker == "UBK":
        assert enriched.industry == "Bank"
        assert enriched.net_income == 12_264_000
    elif ticker == "BENH":
        assert enriched.operating_income == 6_542_000
        assert enriched.raw_provider_fields["agent10_ffo"] == 2_246_000
        assert enriched.total_debt == 56_008_000
    elif ticker == "KGR":
        assert enriched.revenue == 118_573_759.47
        assert enriched.current_assets == 57_038_308.93
        assert enriched.current_liabilities == 50_972_933.75
        assert enriched.interest_expense == 1_271_156.70
    elif ticker == "INS":
        assert enriched.revenue == 405_899_000
        assert enriched.retained_earnings == 239_662_000
        assert enriched.current_assets == 1_722_954_000
        assert enriched.current_liabilities == 841_806_000
        assert enriched.total_debt == 500_566_000


@pytest.mark.parametrize(
    "ticker,isin,period,assets,debt,ebitda",
    [
        ("SAP", "DE0007164600", "2025-12-31", 70_361_932_000, 8_070_055_000, 10_928_970_000),
        ("SIE", "DE0007236101", "2026-09-30", 169_866_000_000, 47_222_000_000, 15_326_000_000),
        ("BMW", "DE0005190003", "2025-12-31", 265_967_000_000, 110_469_000_000, 18_878_000_000),
        ("DTE", "DE0005557508", "2025-12-31", 289_769_000_000, 146_723_000_000, 48_831_000_000),
    ],
)
def test_dax_large_caps_have_reviewed_full_statements(ticker, isin, period, assets, debt, ebitda):
    company = _mbg(ticker=ticker, isin=isin)
    enriched = GermanReviewedAnnualReportProvider().enrich_fundamentals(company)

    assert enriched.filing_period_end == period
    assert enriched.total_assets == assets
    assert enriched.total_debt == debt
    assert enriched.ebitda == ebitda
    # The balance sheet must close within rounding of the published millions.
    gap = abs(enriched.total_assets - enriched.total_liabilities - enriched.total_equity)
    assert gap <= 1_000_000
    for field_name in ("current_assets", "current_liabilities", "operating_cash_flow", "total_debt"):
        assert getattr(enriched, field_name) is not None
    assert enriched.sources[-1].source_type == "official_issuer_financial_statement"


def test_bmw_retained_earnings_are_the_group_revenue_reserves_and_the_equity_columns_add_up():
    company = _mbg(ticker="BMW", isin="DE0005190003")
    enriched = GermanReviewedAnnualReportProvider().enrich_fundamentals(company)
    assert enriched.retained_earnings == 95_471_000_000
    # 616 + 2,479 + 95,471 - 2,168 - 701 = 95,697 attributable; + 2,209 non-controlling = 97,906 total equity
    assert (616 + 2_479 + 95_471 - 2_168 - 701) + 2_209 == enriched.total_equity / 1_000_000
