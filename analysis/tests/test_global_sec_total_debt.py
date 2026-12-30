"""Total debt from the SEC filing: a current portion alone is never total debt (Markets audit: Exxon FY2025 showed 6.2 B, filed total about 43 B)."""
from test_global_sec_free_cash_flow import BASE, _concept, _enrich

OLD = dict(end="2017-12-31", fy=2017, start="2017-01-01", filed="2018-02-20")


def test_exxon_shape_current_portion_plus_current_noncurrent_concept(monkeypatch):
    got = _enrich(monkeypatch, {**BASE, "LongTermDebtNoncurrent": _concept(23_100_000_000, **OLD),
                                "LongTermDebtAndCapitalLeaseObligations": _concept(34_241_000_000),
                                "LongTermDebtCurrent": _concept(6_200_000_000), "DebtCurrent": _concept(9_296_000_000)})
    assert got.total_debt == 34_241_000_000 + 9_296_000_000          # DebtCurrent (incl. short-term notes) first on a period tie; stale 2017 tag ignored


def test_coca_cola_shape_new_capital_lease_concepts(monkeypatch):
    got = _enrich(monkeypatch, {**BASE, "LongTermDebtAndCapitalLeaseObligations": _concept(42_119_000_000),
                                "LongTermDebtAndCapitalLeaseObligationsCurrent": _concept(1_822_000_000)})
    assert got.total_debt == 43_941_000_000


def test_lone_current_portion_is_not_reported_as_total_debt(monkeypatch):
    got = _enrich(monkeypatch, {**BASE, "LongTermDebtCurrent": _concept(6_200_000_000)})
    assert got.total_debt is None


def test_current_and_noncurrent_of_different_periods_are_not_added(monkeypatch):
    got = _enrich(monkeypatch, {**BASE, "LongTermDebtCurrent": _concept(6_200_000_000),
                                "LongTermDebtNoncurrent": _concept(30_000_000_000, end="2024-12-31", fy=2024, start="2024-01-01", filed="2025-02-06")})
    assert got.total_debt is None or got.total_debt != 36_200_000_000


def test_reported_total_debt_concept_still_wins(monkeypatch):
    got = _enrich(monkeypatch, {**BASE, "LongTermDebt": _concept(37_507_000_000), "LongTermDebtCurrent": _concept(1_960_000_000),
                                "LongTermDebtNoncurrent": _concept(35_547_000_000)})
    assert got.total_debt == 37_507_000_000


def test_noncurrent_only_with_no_current_tag_is_kept_as_before(monkeypatch):
    got = _enrich(monkeypatch, {**BASE, "LongTermDebtNoncurrent": _concept(5_000_000_000)})
    assert got.total_debt == 5_000_000_000
