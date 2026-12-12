"""VAT rates that depend on the invoice date. Expected values typed by hand from the official notices:
Finland 14% -> 13.5% on 1 January 2026 (vero.fi); Sweden food 12% -> 6% from 1 April 2026 to 31 December 2027 (riksdagen.se). Synthetic data."""
import pytest

from global_markets.accounting import validate as val


def check(country, rate, date, net=1000.0):
    vat = round(net * rate / 100, 2)
    inv = {"invoiceId": "D-1", "issueDate": date, "currency": "EUR", "vatRate": str(rate), "supplier": {"name": "T AB", "country": country},
           "totals": {"net": f"{net:.2f}", "vat": f"{vat:.2f}", "gross": f"{net + vat:.2f}"}}
    return val.validate(inv, differences=[])["issues"]


@pytest.mark.parametrize("rate,date,accepted", [
    (14, "2025-12-31", True), (14, "2026-01-01", False), (14, "2026-12-12", False), (14, "2025-03-01", True),
    (13.5, "2025-12-31", False), (13.5, "2026-01-01", True), (13.5, "2026-12-12", True),
    (25.5, "2025-12-31", True), (25.5, "2026-01-01", True), (10, "2026-01-01", True)])
def test_finland_reduced_rate_by_invoice_date(rate, date, accepted):
    assert ("vat_rate_unsupported" not in {i["code"] for i in check("FI", rate, date)}) is accepted


@pytest.mark.parametrize("date,rate", [("2026-03-31", 12), ("2026-04-01", 6), ("2027-12-31", 6), ("2028-01-01", 12), ("2025-06-15", 12)])
def test_sweden_food_rate_by_invoice_date(date, rate):
    assert val.food_rate("SE", date) == rate


@pytest.mark.parametrize("rate,date,warned", [
    (6, "2026-03-31", True), (6, "2026-04-01", False), (6, "2027-12-31", False), (6, "2028-01-01", True),
    (12, "2026-03-31", False), (12, "2026-04-01", True), (12, "2028-01-01", False), (25, "2026-03-31", False)])
def test_sweden_rate_that_does_not_fit_food_at_that_date_is_a_warning_not_a_block(rate, date, warned):
    issues = check("SE", rate, date)          # 6% stays valid for e.g. books and 12% for restaurant service, so neither is rejected
    assert "vat_rate_unsupported" not in {i["code"] for i in issues}
    assert any(i["code"] == "vat_rate_food_period" and i["severity"] == "warn" for i in issues) is warned
