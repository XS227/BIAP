"""NOTE AB (Nasdaq Stockholm, ticker NOTE) was rejected by the debt-note name guard although it is an ordinary operating company."""
from global_markets.country_packs import get_exchange
from global_markets.universe import _ordinary_equity_row


def _accepts(name, ticker="NOTE", country="SE", exchange="NASDAQ_STOCKHOLM", currency="SEK"):
    spec = get_exchange(country, exchange)
    return _ordinary_equity_row(country=country, spec=spec, row={"name": name, "type": "Common Stock"}, symbol=ticker, currency=currency)


def test_company_named_note_is_an_ordinary_equity():
    assert _accepts("NOTE") is True


def test_real_notes_and_bonds_are_still_rejected():
    assert _accepts("ACME 5% NOTE 2030", ticker="ACM30") is False
    assert _accepts("ACME NOTES DUE 2031", ticker="ACM31") is False
    assert _accepts("ACME FLOATING RATE NOTE", ticker="ACMF") is False


def test_spacs_and_bond_lines_keep_their_exclusions():
    us = dict(country="US", exchange="NASDAQ", currency="USD")
    assert _accepts("Apex Treasury Corporation - Class A Ordinary Share", ticker="APXT", **us) is False
    assert _accepts("Entergy Arkansas, LLC First Mortgage Bonds, 4.875% Series Due September 1, 2066", ticker="EAI", country="US", exchange="NYSE", currency="USD") is False
