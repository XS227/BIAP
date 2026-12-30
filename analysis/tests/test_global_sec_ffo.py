"""FFO for Agent 10 from SEC facts: EBITDA - cash interest paid - cash income taxes paid, same period, never estimated (Markets audit)."""
from test_global_sec_free_cash_flow import BASE, _concept, _enrich

FULL = {**BASE, "OperatingIncomeLoss": _concept(13_762_000_000), "DepreciationDepletionAndAmortization": _concept(1_050_000_000),
        "InterestPaidNet": _concept(1_724_000_000), "IncomeTaxesPaidNet": _concept(2_873_000_000)}
OLD = dict(end="2024-12-31", fy=2024, start="2024-01-01", filed="2025-02-06")


def test_ffo_is_ebitda_minus_interest_paid_minus_taxes_paid(monkeypatch):
    raw = _enrich(monkeypatch, FULL).raw_provider_fields
    assert raw["agent10_ffo"] == 13_762_000_000 + 1_050_000_000 - 1_724_000_000 - 2_873_000_000
    assert raw["agent10_ffo_method"] == "ebitda_minus_interest_paid_minus_income_taxes_paid"
    assert raw["agent10_ffo_inputs"]["interest_paid"] == 1_724_000_000 and raw["agent10_ffo_inputs"]["period_end"] == "2025-12-31"


def test_missing_cash_taxes_or_interest_leaves_ffo_unavailable(monkeypatch):
    for drop in ("InterestPaidNet", "IncomeTaxesPaidNet"):
        raw = _enrich(monkeypatch, {k: v for k, v in FULL.items() if k != drop}).raw_provider_fields
        assert "agent10_ffo" not in raw


def test_cash_paid_facts_of_another_period_are_not_used(monkeypatch):
    raw = _enrich(monkeypatch, {**FULL, "InterestPaidNet": _concept(1_500_000_000, **OLD)}).raw_provider_fields
    assert "agent10_ffo" not in raw


def test_partial_depreciation_ebitda_is_a_lower_bound_and_gives_no_ffo(monkeypatch):
    partial = {k: v for k, v in FULL.items() if k != "DepreciationDepletionAndAmortization"} | {"Depreciation": _concept(900_000_000)}
    raw = _enrich(monkeypatch, partial).raw_provider_fields
    assert raw["ebitda_derivation"]["lower_bound"] is True and "agent10_ffo" not in raw


def test_no_ebitda_means_no_ffo(monkeypatch):
    raw = _enrich(monkeypatch, {**BASE, "InterestPaidNet": _concept(1), "IncomeTaxesPaidNet": _concept(1)}).raw_provider_fields
    assert "agent10_ffo" not in raw
