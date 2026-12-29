from datetime import date

from global_markets.esef import ESEFFundamentalsProvider, concept_is_relevant


def fact(concept, value, period, unit="iso4217:EUR"):
    return {
        "value": str(value),
        "dimensions": {"concept": concept, "entity": "scheme:LEI", "period": period, "unit": unit},
    }


def test_extension_credit_concepts_are_conservative_and_mapped():
    p = ESEFFundamentalsProvider()
    end = date(2025, 12, 31)
    duration = "2025-01-01T00:00:00/2026-01-01T00:00:00"
    instant = "2026-01-01T00:00:00"
    facts = [
        fact("issuer:EBITDA", 120, duration),
        fact("issuer:CurrentFinancialDebt", 40, instant),
        fact("issuer:NoncurrentFinancialDebt", 60, instant),
        fact("issuer:RetainedEarnings", 35, instant),
        fact("ifrs-full:Revenue", 1000, duration),
    ]
    result = p.normalized_fields(facts, end)
    meta = result.pop("__normalization_meta__")
    assert result["ebitda"] == 120
    assert result["total_debt"] == 100
    assert result["retained_earnings"] == 35
    assert meta["ebitda_method"] == "direct_explicit_tag"
    assert meta["debt_method"] == "current_plus_noncurrent_borrowings"
    assert concept_is_relevant("issuer:EBITDA")
    assert not concept_is_relevant("issuer:Debt")


def test_ebitda_is_derived_only_from_operating_income_and_explicit_da():
    p = ESEFFundamentalsProvider()
    end = date(2025, 12, 31)
    duration = "2025-01-01T00:00:00/2026-01-01T00:00:00"
    facts = [
        fact("ifrs-full:ProfitLossFromOperatingActivities", 100, duration),
        fact("issuer:DepreciationAndAmortizationExpense", -20, duration),
        fact("ifrs-full:Revenue", 1000, duration),
    ]
    result = p.normalized_fields(facts, end)
    meta = result.pop("__normalization_meta__")
    assert result["ebitda"] == 120
    assert meta["ebitda_method"] == "derived_operating_income_plus_abs_depreciation_amortisation"


def test_liabilities_from_same_period_assets_minus_equity_when_direct_tag_absent():
    p = ESEFFundamentalsProvider()
    end = date(2025, 12, 31)
    instant = "2026-01-01T00:00:00"
    result = p.normalized_fields([
        fact("ifrs-full:Assets", 373172, instant),
        fact("ifrs-full:Equity", 148378, instant),
    ], end)
    assert result["total_liabilities"] == 224794
    assert result["__normalization_meta__"]["liabilities_method"] == "derived_assets_minus_equity_same_filing_period"


def test_liabilities_are_not_derived_from_inconsistent_balance_sheet():
    p = ESEFFundamentalsProvider()
    end = date(2025, 12, 31)
    instant = "2026-01-01T00:00:00"
    result = p.normalized_fields([
        fact("ifrs-full:Assets", 100, instant),
        fact("ifrs-full:Equity", 200, instant),
    ], end)
    assert result["total_liabilities"] is None


def test_incomplete_official_filing_does_not_invent_credit_inputs():
    """An OAM report with only headline IFRS facts must not imply full Agent 10 coverage."""
    p = ESEFFundamentalsProvider()
    end = date(2025, 12, 31)
    instant = "2026-01-01T00:00:00"
    duration = "2025-01-01T00:00:00/2026-01-01T00:00:00"
    result = p.normalized_fields([
        fact("ifrs-full:Assets", 373172, instant),
        fact("ifrs-full:Equity", 148378, instant),
        fact("ifrs-full:ProfitLossFromOperatingActivities", 303, duration),
        fact("ifrs-full:CashFlowsFromUsedInOperatingActivities", 34625, duration),
    ], end)
    assert result["total_liabilities"] == 224794
    assert result["ebitda"] is None
    assert result["total_debt"] is None
    assert result["free_cash_flow"] is None
    assert result["retained_earnings"] is None


def test_shares_outstanding_is_read_only_from_plain_undimensioned_fact():
    p = ESEFFundamentalsProvider()
    end = date(2025, 12, 31)
    instant = "2026-01-01T00:00:00"
    duration = "2025-01-01T00:00:00/2026-01-01T00:00:00"
    plain = fact("ifrs-full:NumberOfSharesOutstanding", 250_000_000, instant, unit="xbrli:shares")
    class_a = fact("ifrs-full:NumberOfSharesOutstanding", 100_000_000, instant, unit="xbrli:shares")
    class_a["dimensions"]["ifrs-full:ClassesOfShareCapitalMember"] = "issuer:ClassAMember"
    revenue = fact("ifrs-full:Revenue", 1000, duration)
    assert concept_is_relevant("ifrs-full:NumberOfSharesOutstanding")
    assert p.normalized_fields([revenue, plain, class_a], end)["shares_outstanding"] == 250_000_000
    # per-class facts alone are never summed or guessed into a total
    assert "shares_outstanding" not in p.normalized_fields([revenue, class_a], end)
    # no fact: key absent, so a provider-supplied share count is not overwritten by None
    assert "shares_outstanding" not in p.normalized_fields([revenue], end)


def test_liabilities_tag_equal_to_total_assets_is_rejected_for_balance_identity():
    """S30/NRG/PAT/GAB-style filings tag 'equity and liabilities' as ifrs-full:Liabilities."""
    p = ESEFFundamentalsProvider()
    end = date(2025, 12, 31)
    instant = "2026-01-01T00:00:00"
    result = p.normalized_fields([
        fact("ifrs-full:Assets", 671400, instant),
        fact("ifrs-full:Liabilities", 671400, instant),
        fact("ifrs-full:Equity", 46900, instant),
    ], end)
    assert result["total_liabilities"] == 624500
    assert result["__normalization_meta__"]["liabilities_method"].startswith("derived_assets_minus_equity_direct")


def test_genuine_liabilities_close_to_assets_with_negligible_equity_are_kept():
    p = ESEFFundamentalsProvider()
    end = date(2025, 12, 31)
    instant = "2026-01-01T00:00:00"
    result = p.normalized_fields([
        fact("ifrs-full:Assets", 1000000, instant),
        fact("ifrs-full:Liabilities", 999500, instant),
        fact("ifrs-full:Equity", 500, instant),
    ], end)
    assert result["total_liabilities"] == 999500
    assert result["__normalization_meta__"]["liabilities_method"] == "direct_ifrs_liabilities"


AXIS = "ifrs-full:ComponentsOfEquityAxis"


def _column(member, value, period="2025-12-31"):
    return {"value": str(value), "dimensions": {"concept": "ifrs-full:Equity", "entity": "scheme:LEI", "period": period,
                                                "unit": "iso4217:EUR", AXIS: f"ifrs-full:{member}"}}


def test_retained_earnings_from_two_split_equity_columns_is_summed_and_marked():
    result = ESEFFundamentalsProvider().normalized_fields([
        _column("RetainedEarningsExcludingProfitLossForReportingPeriodMember", 6321.8),
        _column("RetainedEarningsProfitLossForReportingPeriodMember", 10213.0),
        _column("RetainedEarningsExcludingProfitLossForReportingPeriodMember", 5166.6, "2024-12-31"),
        fact("ifrs-full:Revenue", 5000, "2025-01-01T00:00:00/2026-01-01T00:00:00"),
    ], date(2025, 12, 31))
    meta = result.pop("__normalization_meta__")
    assert round(result["retained_earnings"], 1) == 16534.8
    assert meta["retained_earnings_method"] == "equity_statement_retained_earnings_split_columns_sum"


def test_one_split_column_alone_is_not_used():
    result = ESEFFundamentalsProvider().normalized_fields([
        _column("RetainedEarningsExcludingProfitLossForReportingPeriodMember", 6321.8),
        fact("ifrs-full:Revenue", 5000, "2025-01-01T00:00:00/2026-01-01T00:00:00"),
    ], date(2025, 12, 31))
    assert result["retained_earnings"] is None

def _duration():
    return "2025-01-01T00:00:00/2026-01-01T00:00:00"


def test_missing_operating_profit_is_derived_from_pretax_plus_interest_and_marked():
    result = ESEFFundamentalsProvider().normalized_fields([
        fact("ifrs-full:ProfitLossBeforeTax", 900, _duration()),
        fact("ifrs-full:InterestExpense", 100, _duration()),
        fact("ifrs-full:Revenue", 5000, _duration()),
    ], date(2025, 12, 31))
    meta = result.pop("__normalization_meta__")
    assert result["operating_income"] == 1000
    assert meta["operating_income_method"] == "derived_profit_before_tax_plus_interest_expense_same_period"
    assert result["ebitda"] is None            # EBITDA is not built from a derived EBIT


def test_tagged_operating_profit_is_never_replaced_by_the_derivation():
    result = ESEFFundamentalsProvider().normalized_fields([
        fact("ifrs-full:ProfitLossFromOperatingActivities", 700, _duration()),
        fact("ifrs-full:ProfitLossBeforeTax", 900, _duration()),
        fact("ifrs-full:InterestExpense", 100, _duration()),
        fact("ifrs-full:Revenue", 5000, _duration()),
    ], date(2025, 12, 31))
    meta = result.pop("__normalization_meta__")
    assert result["operating_income"] == 700 and meta["operating_income_method"] == "tagged"


def test_no_derivation_without_interest_for_the_same_period():
    result = ESEFFundamentalsProvider().normalized_fields([
        fact("ifrs-full:ProfitLossBeforeTax", 900, _duration()),
        fact("ifrs-full:InterestExpense", 100, "2024-01-01T00:00:00/2025-01-01T00:00:00"),
        fact("ifrs-full:Revenue", 5000, _duration()),
    ], date(2025, 12, 31))
    assert result["operating_income"] is None


def test_issuer_extension_ebit_line_is_used_when_no_ifrs_operating_profit_is_tagged():
    result = ESEFFundamentalsProvider().normalized_fields([
        fact("airbus:ProfitLossBeforeFinancialResultAndIncomeTaxes", 6082, _duration()),
        fact("ifrs-full:Revenue", 73420, _duration()),
    ], date(2025, 12, 31))
    meta = result.pop("__normalization_meta__")
    assert result["operating_income"] == 6082
    assert meta["operating_income_method"] == "issuer_extension_ebit"


def test_issuer_extension_ebit_never_replaces_a_tagged_operating_profit_or_beats_nothing_else():
    tagged = ESEFFundamentalsProvider().normalized_fields([
        fact("ifrs-full:ProfitLossFromOperatingActivities", 700, _duration()),
        fact("airbus:ProfitLossBeforeFinancialResultAndIncomeTaxes", 6082, _duration()),
        fact("ifrs-full:Revenue", 5000, _duration()),
    ], date(2025, 12, 31))
    assert tagged["operating_income"] == 700
    assert tagged["__normalization_meta__"]["operating_income_method"] == "tagged"
    other = ESEFFundamentalsProvider().normalized_fields([
        fact("airbus:SomethingElse", 6082, _duration()),
        fact("ifrs-full:Revenue", 5000, _duration()),
    ], date(2025, 12, 31))
    assert other["operating_income"] is None


def test_issuer_extension_ebit_of_another_period_is_not_used():
    result = ESEFFundamentalsProvider().normalized_fields([
        fact("airbus:ProfitLossBeforeFinancialResultAndIncomeTaxes", 5304, "2024-01-01T00:00:00/2025-01-01T00:00:00"),
        fact("ifrs-full:Revenue", 5000, _duration()),
    ], date(2025, 12, 31))
    assert result["operating_income"] is None

def _issuer_column(member, value, period="2025-12-31"):
    return {"value": str(value), "dimensions": {"concept": "ifrs-full:Equity", "entity": "scheme:LEI", "period": period,
                                                "unit": "iso4217:EUR", AXIS: member}}


def test_eni_style_issuer_profit_column_is_added_when_it_equals_profit_attributable_to_owners():
    result = ESEFFundamentalsProvider().normalized_fields([
        _column("RetainedEarningsExcludingProfitLossForReportingPeriodMember", 33209),
        _issuer_column("eni:ProfitLossAttributableToOwnersOfParentMember", 2608),
        fact("ifrs-full:ProfitLossAttributableToOwnersOfParent", 2608, _duration()),
        fact("ifrs-full:Revenue", 5000, _duration()),
    ], date(2025, 12, 31))
    meta = result.pop("__normalization_meta__")
    assert result["retained_earnings"] == 35817
    assert meta["retained_earnings_method"] == "equity_statement_retained_earnings_split_columns_sum_issuer_column"


def test_issuer_profit_column_that_differs_from_owners_profit_is_not_used():
    result = ESEFFundamentalsProvider().normalized_fields([
        _column("RetainedEarningsExcludingProfitLossForReportingPeriodMember", 33209),
        _issuer_column("eni:ProfitLossAttributableToOwnersOfParentMember", 2600),
        fact("ifrs-full:ProfitLossAttributableToOwnersOfParent", 2608, _duration()),
        fact("ifrs-full:Revenue", 5000, _duration()),
    ], date(2025, 12, 31))
    assert result["retained_earnings"] is None


def test_issuer_profit_column_alone_without_the_ifrs_column_is_not_used():
    result = ESEFFundamentalsProvider().normalized_fields([
        _issuer_column("eni:ProfitLossAttributableToOwnersOfParentMember", 2608),
        fact("ifrs-full:ProfitLossAttributableToOwnersOfParent", 2608, _duration()),
        fact("ifrs-full:Revenue", 5000, _duration()),
    ], date(2025, 12, 31))
    assert result["retained_earnings"] is None


def _col(member, value, period="2025-12-31"):
    return {"value": str(value), "dimensions": {"concept": "ifrs-full:Equity", "entity": "scheme:LEI", "period": period, "unit": "iso4217:EUR", AXIS: member}}


def _rev():
    return fact("ifrs-full:Revenue", 5000, _duration())


def test_combined_retained_earnings_and_reserves_column_is_used_and_marked_approximate():
    r = ESEFFundamentalsProvider().normalized_fields([_col("acme:RetainedEarningsAndOtherReservesMember", 900), _rev()], date(2025, 12, 31))
    meta = r.pop("__normalization_meta__")
    assert r["retained_earnings"] == 900 and meta["retained_earnings_method"] == "approximate_combined_retained_earnings_and_reserves_column"


def test_excluding_profit_variant_adds_the_profit_column_only_when_it_equals_owners_profit():
    ok = ESEFFundamentalsProvider().normalized_fields([
        _col("acme:OtherReservesAndRetainedEarningsExcludingProfitLossForReportingPeriodMember", 800),
        _col("ifrs-full:RetainedEarningsProfitLossForReportingPeriodMember", 100),
        fact("ifrs-full:ProfitLossAttributableToOwnersOfParent", 100, _duration()), _rev()], date(2025, 12, 31))
    assert ok["retained_earnings"] == 900
    assert ok["__normalization_meta__"]["retained_earnings_method"] == "approximate_combined_retained_earnings_and_reserves_column_plus_profit"
    bad = ESEFFundamentalsProvider().normalized_fields([
        _col("acme:OtherReservesAndRetainedEarningsExcludingProfitLossForReportingPeriodMember", 800),
        _col("ifrs-full:RetainedEarningsProfitLossForReportingPeriodMember", 90),
        fact("ifrs-full:ProfitLossAttributableToOwnersOfParent", 100, _duration()), _rev()], date(2025, 12, 31))
    assert bad["retained_earnings"] is None


def test_two_candidate_columns_and_reserve_only_columns_are_never_used():
    two = ESEFFundamentalsProvider().normalized_fields([_col("a:RetainedEarningsAndOtherReservesMember", 900), _col("a:ReservesAndRetainedEarningsMember", 700), _rev()], date(2025, 12, 31))
    assert two["retained_earnings"] is None
    reserves = ESEFFundamentalsProvider().normalized_fields([_col("a:ConsolidatedReservesMember", 900), _rev()], date(2025, 12, 31))
    assert reserves["retained_earnings"] is None


def test_standard_members_keep_their_exact_methods():
    r = ESEFFundamentalsProvider().normalized_fields([_col("ifrs-full:RetainedEarningsMember", 500), _col("a:RetainedEarningsAndOtherReservesMember", 900), _rev()], date(2025, 12, 31))
    assert r["retained_earnings"] == 500 and r["__normalization_meta__"]["retained_earnings_method"] == "equity_statement_retained_earnings_column"


def test_total_revenue_wins_over_contract_revenue_whatever_the_fact_order():
    for order in (("ifrs-full:RevenueFromContractsWithCustomers", "ifrs-full:Revenue"), ("ifrs-full:Revenue", "ifrs-full:RevenueFromContractsWithCustomers")):
        values = {"ifrs-full:Revenue": 582, "ifrs-full:RevenueFromContractsWithCustomers": 504}
        facts = [fact(c, values[c], _duration()) for c in order]
        facts += [fact(c, values[c] - 100, "2024-01-01T00:00:00/2025-01-01T00:00:00") for c in order]
        r = ESEFFundamentalsProvider().normalized_fields(facts, date(2025, 12, 31))
        assert r["revenue"] == 582 and r["revenue_prev"] == 482


def test_contract_revenue_is_used_when_no_total_revenue_is_tagged():
    r = ESEFFundamentalsProvider().normalized_fields([fact("ifrs-full:RevenueFromContractsWithCustomers", 504, _duration())], date(2025, 12, 31))
    assert r["revenue"] == 504
