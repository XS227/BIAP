"""Canadian cross-listed issuers that file Form 40-F with US-GAAP statements (CIGI, DSGX, EPRX, FSV) were read as having no annual period."""
from global_markets.models import GlobalCompany
from global_markets.providers import GlobalProviderError
from global_markets.sec_edgar import SECEdgarFundamentalsProvider
import pytest


def _concept(value, *, form="40-F", fp="FY", end="2025-12-31"):
    return {"units": {"USD": [{"form": form, "fp": fp, "fy": 2025, "start": "2025-01-01", "end": end, "filed": "2026-03-01", "val": value}]}}


def _provider(monkeypatch, form, fp="FY"):
    provider = SECEdgarFundamentalsProvider(user_agent="BIAP test test@example.com")
    monkeypatch.setattr(provider, "_resolve_cik", lambda company: 913353)
    monkeypatch.setattr(provider, "_get_json", lambda url: {
        "entityName": "Colliers International Group Inc.",
        "facts": {"us-gaap": {
            "Revenues": _concept(5_000_000_000, form=form, fp=fp),
            "NetIncomeLoss": _concept(120_000_000, form=form, fp=fp),
            "Assets": _concept(6_000_000_000, form=form, fp=fp),
            "Liabilities": _concept(4_000_000_000, form=form, fp=fp),
        }},
    })
    return provider


def _company():
    return GlobalCompany(country="US", exchange="NASDAQ", mic_code="XNAS", currency="USD", ticker="CIGI",
                         name="Colliers International Group Inc. - Subordinate Voting Shares")


def test_annual_40f_facts_are_read_like_20f(monkeypatch):
    enriched = _provider(monkeypatch, "40-F").enrich_fundamentals(_company())
    assert enriched.filing_period_end == "2025-12-31"
    assert enriched.total_assets == 6_000_000_000 and enriched.net_income == 120_000_000


def test_40f_amendment_is_accepted_too(monkeypatch):
    assert _provider(monkeypatch, "40-F/A").enrich_fundamentals(_company()).total_assets == 6_000_000_000


def test_interim_rows_filed_on_40f_are_still_rejected(monkeypatch):
    with pytest.raises(GlobalProviderError):
        _provider(monkeypatch, "40-F", fp="Q2").enrich_fundamentals(_company())


def test_6k_interim_filings_are_not_annual(monkeypatch):
    with pytest.raises(GlobalProviderError):
        _provider(monkeypatch, "6-K").enrich_fundamentals(_company())
