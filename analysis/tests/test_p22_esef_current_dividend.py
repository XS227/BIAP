"""P2.2: Equinor-style current-asset subtotals (no held-for-sale group) and dividend per share from ESEF facts."""
from datetime import date

import pytest

from global_markets.esef import ESEFFundamentalsProvider

END = date(2025, 12, 31)
DUR = "2025-01-01T00:00:00/2026-01-01T00:00:00"
INST = "2026-01-01T00:00:00"
CA_ALT = "ifrs-full:CurrentAssetsOtherThanAssetsOrDisposalGroupsClassifiedAsHeldForSaleOrAsHeldForDistributionToOwners"
CL_ALT = "ifrs-full:CurrentLiabilitiesOtherThanLiabilitiesIncludedInDisposalGroupsClassifiedAsHeldForSale"
HFS_A = "ifrs-full:NoncurrentAssetsOrDisposalGroupsClassifiedAsHeldForSaleOrAsHeldForDistributionToOwners"
HFS_L = "ifrs-full:LiabilitiesIncludedInDisposalGroupsClassifiedAsHeldForSale"
HFS_A_SALE = "ifrs-full:NoncurrentAssetsOrDisposalGroupsClassifiedAsHeldForSale"
HFS_A_OWNERS = "ifrs-full:NoncurrentAssetsOrDisposalGroupsClassifiedAsHeldForDistributionToOwners"


def fact(concept, value, period, unit="iso4217:USD"):
    return {"value": str(value), "dimensions": {"concept": concept, "entity": "scheme:LEI", "period": period, "unit": unit}}


def norm(*facts):
    return ESEFFundamentalsProvider().normalized_fields([fact("ifrs-full:Revenue", 1000, DUR), *facts], END)


def test_alt_current_subtotals_used_when_primary_absent_and_no_held_for_sale_group():
    r = norm(fact(CA_ALT, 500, INST), fact(CL_ALT, 300, INST))
    meta = r["__normalization_meta__"]
    assert r["current_assets"] == 500 and r["current_liabilities"] == 300
    assert meta["current_assets_method"] == "subtotal_other_than_held_for_sale_no_group_tagged"


def test_primary_tag_wins():
    r = norm(fact("ifrs-full:CurrentAssets", 700, INST), fact(CA_ALT, 500, INST))
    assert r["current_assets"] == 700


def test_alt_not_used_when_held_for_sale_group_exists():
    r = norm(fact(CA_ALT, 500, INST), fact(HFS_A, 40, INST), fact(CL_ALT, 300, INST), fact(HFS_L, 10, INST))
    assert r["current_assets"] is None and r["current_liabilities"] is None


def test_zero_held_for_sale_counts_as_no_group():
    r = norm(fact(CA_ALT, 500, INST), fact(HFS_A, 0, INST))
    assert r["current_assets"] == 500


@pytest.mark.parametrize("concept", [HFS_A_SALE, HFS_A_OWNERS])
def test_every_ifrs_name_of_the_asset_side_group_blocks_the_subtotal(concept):
    """Enel FY2025 tags the group as ...ClassifiedAsHeldForSale: the 33,190m subtotal is not total current assets."""
    r = norm(fact(CA_ALT, 33190, INST), fact(concept, 1095, INST), fact(CL_ALT, 46307, INST), fact(HFS_L, 756, INST))
    assert r["current_assets"] is None and r["current_liabilities"] is None
    assert r["__normalization_meta__"].get("current_assets_method") is None


def test_a_zero_group_line_does_not_hide_another_non_zero_one():
    r = norm(fact(CA_ALT, 500, INST), fact(HFS_A, 0, INST), fact(HFS_A_SALE, 40, INST))
    assert r["current_assets"] is None


def test_prior_year_group_does_not_block_this_year():
    r = norm(fact(CA_ALT, 500, INST), fact(HFS_A_SALE, 40, "2025-01-01T00:00:00"))
    assert r["current_assets"] == 500


ENEL = (fact("ifrs-full:Assets", 178657, INST), fact("ifrs-full:NoncurrentAssets", 144372, INST), fact(CA_ALT, 33190, INST),
        fact(HFS_A_SALE, 1095, INST), fact("ifrs-full:Liabilities", 131852, INST), fact("ifrs-full:NoncurrentLiabilities", 84789, INST),
        fact(CL_ALT, 46307, INST), fact(HFS_L, 756, INST), fact("ifrs-full:Equity", 46805, INST))


def test_held_for_sale_current_totals_come_from_the_balance_sheet_identity():
    r = norm(*ENEL)
    meta = r["__normalization_meta__"]
    assert r["current_assets"] == 178657 - 144372 == 33190 + 1095
    assert r["current_liabilities"] == 131852 - 84789 == 46307 + 756
    assert meta["current_assets_method"] == meta["current_liabilities_method"] == "total_minus_noncurrent_includes_held_for_sale_group"


@pytest.mark.parametrize("change", [
    {"ifrs-full:NoncurrentAssets": 145467},           # group already inside non-current: the three tags exceed the total
    {"ifrs-full:NoncurrentAssets": None},             # a part is not tagged
    {CA_ALT: None},
    {"ifrs-full:Assets": None},
])
def test_identity_is_not_used_unless_the_tags_add_up(change):
    facts = [f for f in ENEL if f["dimensions"]["concept"] not in change]
    facts += [fact(c, v, INST) for c, v in change.items() if v is not None]
    r = norm(*facts)
    assert r["current_assets"] is None
    assert r["current_liabilities"] == 47063          # each side is checked on its own


def test_a_tagged_current_total_still_wins_over_the_identity():
    r = norm(*ENEL, fact("ifrs-full:CurrentAssets", 34000, INST))
    assert r["current_assets"] == 34000


def test_dividend_per_share_recognised_then_declared():
    rec = "ifrs-full:DividendsRecognisedAsDistributionsToOwnersPerShare"
    dec = "ifrs-full:DividendsProposedOrDeclaredBeforeFinancialStatementsAuthorisedForIssueButNotRecognisedAsDistributionToOwnersPerShare"
    r = norm(fact(rec, 1.2, DUR), fact(dec, 1.5, DUR))
    assert r["dividend_per_share"] == 1.2 and r["__normalization_meta__"]["dividend_per_share_basis"] == "recognised_in_year"
    r = norm(fact(dec, 1.5, DUR))
    assert r["dividend_per_share"] == 1.5 and r["__normalization_meta__"]["dividend_per_share_basis"] == "declared_not_recognised"
    assert "dividend_per_share" not in norm()          # absent key, never a guess


def test_de_reviewed_record_accepts_dividend_and_ffo():
    from global_markets.german_reviewed_reports import GermanReviewedAnnualReportProvider
    from global_markets.models import GlobalCompany
    row = {"isin": "DE0007164600", "ticker": "SAP", "periodEnd": "2025-12-31", "sourceUrl": "https://example.com/r.pdf", "currency": "EUR",
           "fundamentals": {"revenue": 100.0, "dividend_per_share": 2.5, "ffo": 40.0, "ffo_method": "reviewed:interest_paid_from_cash_flow"}}
    prov = GermanReviewedAnnualReportProvider(registry={"DE0007164600": row})
    out = prov.enrich_fundamentals(GlobalCompany(country="DE", exchange="XETRA", currency="EUR", ticker="SAP", name="SAP", isin="DE0007164600"))
    assert out.dividend_per_share == 2.5
    assert out.raw_provider_fields["agent10_ffo"] == 40.0 and out.raw_provider_fields["agent10_ffo_method"].startswith("reviewed:")
