"""Global Portfolio Agent regression on the owner's TEST FIXTURE profile (not an investment instruction).

Capital 50,000 EUR, medium risk, 5+ years, growth + value, medium liquidity, drawdown tolerance 25%, max 10 positions, min cash 15%.
Historical drawdown tolerance is a fit input only; nothing here (or in the product) guarantees a future loss limit. Paper proposal only.
"""
from dataclasses import asdict

import pytest
from pydantic import ValidationError

from global_markets.agents import PortfolioCandidate, portfolio_agent
from global_markets.models import AgentSignal, DistressAssessment, EvidenceAssessment, GlobalCompany, InvestorProfile

FIXTURE = dict(capital=50_000.0, base_currency="EUR", risk_tolerance="medium", horizon="5y+", objectives=("growth", "value"),
               liquidity_need="medium", max_drawdown_comfort_pct=25.0, max_positions=10, min_cash_reserve_pct=15.0)
FX = {"USD": 0.9, "GBP": 1.17, "SEK": 0.09, "EUR": 1.0}
MARKETS = [("US", "NASDAQ", "USD"), ("DE", "XETRA", "EUR"), ("GB", "LSE", "GBP"), ("SE", "NASDAQ_STOCKHOLM", "SEK")]
SECTORS = ["Tech", "Health", "Industrials", "Energy", "Retail", "Utilities", "Materials", "Telecom"]


def evidence(status="PASS", missing=()):
    return EvidenceAssessment(status=status, confidence_multiplier=1.0, coverage=0.95, freshness_score=1.0,
                              missing_critical=tuple(missing), reasoning="test evidence")


def candidate(i, *, market=None, vote=0.6, confidence=0.7, price=100.0, drawdown=None, dividend=None, ev=None, distress=None, sector=None, **kw):
    country, exchange, currency = market or MARKETS[i % 4]
    c = GlobalCompany(country=country, exchange=exchange, currency=currency, ticker=f"T{i:02d}", name=f"Test {i}", price=price,
                      sector=sector or SECTORS[i % len(SECTORS)], max_drawdown_pct=drawdown, dividend_yield_pct=dividend,
                      isin=kw.pop("isin", f"XX{i:010d}"), **kw)
    sigs = tuple(AgentSignal(a, vote, confidence, "test") for a in ("fundamental", "risk", "forecast", "comparison"))
    return PortfolioCandidate(company=c, signals=sigs, evidence=ev or evidence(), distress=distress)


def run(cands, **over):
    return portfolio_agent(InvestorProfile(**{**FIXTURE, **over}), cands, fx_to_base=FX)


def test_fixture_portfolio_respects_every_constraint():
    p = run([candidate(i) for i in range(16)])
    assert p.status != "NO_RECOMMENDATION" and 0 < len(p.allocations) <= 10
    assert p.cash_pct >= 15.0 - 1e-6 and p.invested_pct <= 85.0 + 1e-6
    assert abs(p.invested_pct + p.cash_pct - 100.0) < 1e-6
    assert all(a.weight_pct <= 10.0 + 1e-6 for a in p.allocations)
    for country in {a.country for a in p.allocations}:
        assert sum(a.weight_pct for a in p.allocations if a.country == country) <= 40.0 + 1e-6
    for sector in {a.sector for a in p.allocations}:
        assert sum(a.weight_pct for a in p.allocations if a.sector == sector) <= 30.0 + 1e-6
    spent = sum(a.amount_base_currency for a in p.allocations)
    assert spent == pytest.approx(50_000.0 * p.invested_pct / 100.0, rel=1e-6)
    assert all(a.quantity and a.quantity >= 1 and a.reasoning for a in p.allocations)
    assert {a.country for a in p.allocations} <= {"US", "DE", "GB", "SE"}
    assert len({a.identity for a in p.allocations}) == len(p.allocations)


def test_every_exclusion_has_a_structured_reason():
    cands = [candidate(0), candidate(1, ev=evidence("BLOCK", ["fresh_price"])),
             candidate(2),
             candidate(3, price=None), candidate(4, market=("JP", "TSE", "JPY"))]
    p = run(cands)
    why = {r["identity"].split(":")[-1]: r["constraint"] for r in p.rejections}
    assert why["T01"] == "evidence_gate" and why["T03"] == "price_unavailable" and why["T04"] == "fx_unavailable"
    assert len(p.excluded) >= 3 and all(isinstance(x, str) and x for x in p.excluded)


def test_scope_filters_explain_the_exclusion():
    p = run([candidate(i) for i in range(8)], allowed_exchanges=("NASDAQ", "XETRA"))
    assert {a.exchange for a in p.allocations} <= {"NASDAQ", "XETRA"}
    assert any(r["constraint"] == "allowed_exchanges" for r in p.rejections)


def test_no_eligible_stock_gives_an_explained_empty_portfolio_not_a_forced_one():
    p = run([candidate(i, ev=evidence("BLOCK", ["fresh_price"])) for i in range(5)])
    assert p.status == "NO_RECOMMENDATION" and p.allocations == () and p.cash_pct == 100.0 and p.invested_pct == 0.0
    assert p.reasoning and len(p.rejections) == 5 and all(r["constraint"] == "evidence_gate" for r in p.rejections)
    empty = run([])
    assert empty.status == "NO_RECOMMENDATION" and empty.allocations == ()


def test_distress_block_excludes_with_its_own_reason():
    d = DistressAssessment(status="DISTRESS", positive_block=True, reasoning="Zmijewski high")
    p = run([candidate(0), candidate(1, distress=d), candidate(2)])
    assert any(r["constraint"] == "distress_gate" and r["identity"].endswith("T01") for r in p.rejections)
    assert all(not a.identity.endswith("T01") for a in p.allocations)


def test_historical_drawdown_lowers_fit_but_is_neither_a_hard_filter_nor_a_guarantee():
    from global_markets.decision_support import preference_adjustment, profile_assessment
    profile = InvestorProfile(**FIXTURE)
    calm, deep = candidate(0, drawdown=-10.0).company, candidate(1, drawdown=-60.0).company
    assert preference_adjustment(deep, profile) < preference_adjustment(calm, profile)
    note = profile_assessment(profile)["drawdownNote"]
    assert "HISTORICAL" in note and "not a cap on future losses" in note and "guaranteed" in note
    p = run([candidate(0, drawdown=-60.0, vote=0.9, confidence=0.9)])
    assert len(p.allocations) == 1         # a deep past drawdown alone does not delete a qualified stock


def test_cross_currency_sizing_uses_the_stated_fx_and_fails_closed_without_it():
    p = run([candidate(0, market=("GB", "LSE", "GBP"), price=10.0)])
    a = p.allocations[0]
    assert a.currency == "GBP" and a.quantity == int(a.amount_base_currency // (10.0 * 1.17))
    none = portfolio_agent(InvestorProfile(**FIXTURE), [candidate(0, market=("GB", "LSE", "GBP"))], fx_to_base={})
    assert none.status == "NO_RECOMMENDATION" and none.rejections[0]["constraint"] == "fx_unavailable"


def test_max_positions_and_duplicate_issuer():
    p = run([candidate(i) for i in range(30)], max_positions=3)
    assert len(p.allocations) <= 3
    LEI = "5493001KJTIIGC8Y1R12"
    a, b = candidate(0, lei=LEI), candidate(1)
    twin = PortfolioCandidate(company=GlobalCompany(**{**asdict(b.company), "ticker": "TWIN", "exchange": "XETRA", "country": "DE",
                                                       "currency": "EUR", "sources": [], "lei": LEI}),
                              signals=b.signals, evidence=b.evidence)
    q = run([a, twin])
    assert len(q.allocations) == 1 and any(r["constraint"] == "duplicate_issuer" for r in q.rejections)


def test_proposal_is_paper_only_it_carries_no_order_fields():
    p = run([candidate(i) for i in range(6)])
    forbidden = {"order", "orders", "broker", "side", "orderType", "liveExecution"}
    assert not forbidden & set(asdict(p)) and not forbidden & set(asdict(p.allocations[0]))


def test_server_accepts_at_most_four_exchanges():
    import global_routes as gr
    ok = gr.PortfolioProfileRequest(capital=50000, baseCurrency="EUR", riskTolerance="medium", horizon="5y",
                                    allowedExchanges=["NASDAQ", "XETRA", "LSE", "NASDAQ_STOCKHOLM"])
    assert len(ok.allowedExchanges) == 4
    with pytest.raises(ValidationError):
        gr.PortfolioProfileRequest(capital=50000, baseCurrency="EUR", riskTolerance="medium", horizon="5y",
                                   allowedExchanges=["NASDAQ", "XETRA", "LSE", "NASDAQ_STOCKHOLM", "NYSE"])
