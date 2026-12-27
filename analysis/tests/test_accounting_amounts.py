"""INV-5202 (bug reports of 12 Dec) and amount extraction / VAT consistency. Expected values written by hand before the code. Synthetic data."""
import base64
import hashlib

import pytest
from fastapi.testclient import TestClient

import invoice_layouts as L
from global_markets.accounting import docextract, ocr
from global_markets.accounting.ledger import Ledger, LedgerError

EXPECT = {"supplier.name": "Test Supplier AS", "supplier.orgNumber": "912345602", "supplier.country": "NO", "invoiceId": "INV-5202",
          "issueDate": "2026-12-12", "dueDate": "2027-01-12", "currency": "NOK", "totals.net": "1200.00", "totals.vat": "300.00", "totals.gross": "1500.00"}


def got(inv, path):
    for p in path.split("."):
        inv = (inv or {}).get(p)
    return inv


@pytest.mark.parametrize("name,data", [("i.pdf", L.pdf()), ("cols.pdf", L.pdf(columns_apart=True))], ids=["pdf", "pdf-columns"])
def test_inv5202_pdf(name, data):
    inv = docextract.extract(name, data)["invoice"]
    assert {k: got(inv, k) for k in EXPECT} == EXPECT and inv["vatRate"] == "25"


@pytest.mark.skipif(not ocr.status()["ocrAvailable"], reason="OCR tools not installed")
def test_inv5202_jpg():
    inv = docextract.extract("i.jpg", L.jpg())["invoice"]
    assert {k: got(inv, k) for k in EXPECT} == EXPECT and inv["vatRate"] == "25"


# one layout per supported country: (lines, net, vat, gross, rate, country)
COUNTRIES = {
    "NO": (["Land: Norge", "Netto / ekskl. MVA: 1 200,00", "MVA 25%: 300,00", "Sum å betale (NOK): 1 500,00"], "1200.00", "300.00", "1500.00", "25"),
    "SE": (["Land: Sverige", "Summa exkl. moms: 1 200,00", "Moms 25%: 300,00", "Att betala: 1 500,00 SEK"], "1200.00", "300.00", "1500.00", "25"),
    "DK": (["Land: Danmark", "Subtotal ekskl. moms: 1.200,00", "Moms 25 %: 300,00", "I alt at betale: DKK 1.500,00"], "1200.00", "300.00", "1500.00", "25"),
    "DE": (["Land: Deutschland", "Nettobetrag: 1.200,00 €", "MwSt. 19%: 228,00 €", "Gesamtbetrag: 1.428,00 €"], "1200.00", "228.00", "1428.00", "19"),
    "FI": (["Maa: Suomi", "Veroton: 1 200,00", "ALV 25,5 %: 306,00", "Maksettava: 1 506,00 EUR"], "1200.00", "306.00", "1506.00", "25.5"),
    "GB": (["Country: United Kingdom", "Subtotal (excl. VAT): £1,200.00", "VAT @ 20%: £240.00", "Total due (incl. VAT): £1,440.00"], "1200.00", "240.00", "1440.00", "20"),
}


@pytest.mark.parametrize("cc", sorted(COUNTRIES))
def test_each_supported_country(cc):
    lines, net, vat, gross, rate = COUNTRIES[cc]
    p = docextract.parse_text("\n".join(["Test Supplier AS"] + lines))
    assert (p["supplier"]["country"], p["totals"], p["vatRate"]) == (cc, {"net": net, "vat": vat, "gross": gross}, rate)


@pytest.mark.parametrize("lines,totals", [
    (["Netto MVA Sum å betale", "1 200,00 300,00 1 500,00"], {"net": "1200.00", "vat": "300.00", "gross": "1500.00"}),      # header row
    (["MVA 25% 1 200,00 300,00"], {"net": "1200.00", "vat": "300.00"}),                                                       # basis + VAT
    (["MVA 25% 900,00 300,00"], None),                                                            # two amounts that do not fit: nothing
    (["Sum å betale: 1 500,00", "Å betale: 1 600,00"], None),                                     # conflicting: nothing
    (["Netto Sum", "1 200,00"], None),                                                            # counts differ: nothing
    (["Org.nr: 912 345 602 MVA"], None),                                                          # an organisation number is not an amount
    (["Sum ekskl. mva 1 200,00"], {"net": "1200.00"}),
    (["Sum inkl. mva 1 500,00"], {"gross": "1500.00"}),
])
def test_amounts_are_never_guessed(lines, totals):
    assert docextract.parse_text("\n".join(lines)).get("totals") == totals


def test_country_is_only_taken_when_stated():
    assert docextract.parse_text("Test Supplier AS\nSum å betale: NOK 100,00").get("supplier", {}).get("country") is None
    assert docextract.parse_text("Test Supplier AS\nKunde: Buyer AS\nLand: Sverige").get("supplier", {}).get("country") is None


# ---------------------------------------------------------------- validation and approval
def base(**totals):
    return {"invoiceId": "INV-5202", "issueDate": "2026-12-12", "currency": "NOK", "vatRate": "25",
            "supplier": {"name": "Test Supplier AS", "orgNumber": "912345602", "country": "NO"}, "totals": totals}


def register(led, inv):
    return led.register_document("u", hashlib.sha256(repr(inv).encode()).hexdigest(), {"invoice": inv, "differences": [], "sourcesPresent": ["text"]}, ["text"])


@pytest.fixture()
def led(tmp_path):
    x = Ledger(tmp_path, "u")
    yield x
    x.close()


def codes(d):
    return {i["code"] for i in d["validation"]["issues"] if i["severity"] == "error"}


def test_the_reported_failure_is_blocked_with_no_proposal(led):
    inv = base(vat="1200.00", gross="1200.00")
    del inv["supplier"]["country"]
    d = register(led, inv)
    assert d["status"] == "blocked" and d["entries"] == []
    assert {"vat_impossible", "missing_field"} <= codes(d)
    assert {i["field"] for i in d["validation"]["issues"] if i["code"] == "missing_field"} == {"totals.net", "supplier.country"}
    assert d["approval"]["eligible"] is False and d["extraction"]["status"] == "incomplete"


def test_typing_net_zero_does_not_get_round_it(led):
    d = register(led, base(vat="1200.00", gross="1200.00"))
    d = led.complete_document("u", d["id"], {"totals.net": "0"})
    assert d["status"] == "blocked" and d["entries"] == [] and "vat_impossible" in codes(d)


@pytest.mark.parametrize("patch,code", [
    ({"totals": {"net": "1200.00", "vat": "300.00", "gross": "1600.00"}}, "net_plus_vat_vs_gross"),
    ({"totals": {"net": "1000.00", "vat": "500.00", "gross": "1500.00"}}, "vat_impossible"),          # 50 % is above any Norwegian rate
    ({"totals": {"net": "1200.00", "vat": "180.00", "gross": "1380.00"}}, "vat_vs_rate"),             # 15 % amount, 25 % printed
    ({"vatRate": "19"}, "vat_rate_unsupported"),
    ({"supplier": {"name": "Test Supplier AS", "country": "SE"}}, "vat_treatment_undetermined"),      # foreign VAT is not Norwegian input VAT
])
def test_inconsistent_or_unsupported_vat_is_blocked(led, patch, code):
    inv = {**base(net="1200.00", vat="300.00", gross="1500.00"), **patch}
    d = register(led, inv)
    assert d["status"] == "blocked" and d["entries"] == [] and code in codes(d)


def test_correct_invoice_is_proposed_and_eligible_only_once_the_accounts_are_right(led):
    d = register(led, {**base(net="1200.00", vat="300.00", gross="1500.00"), "lineText": ["Kontorrekvisita og papir"]})
    assert d["status"] != "blocked" and d["extraction"]["status"] == "complete"
    e = d["entries"][0]
    assert [(l["kind"], l["account"], l["amount"]) for l in e["lines"]] == [("expense", "6800", "1200.00"), ("vat", "2710", "300.00"), ("payable", "2400", "1500.00")]
    assert d["approval"]["eligible"] is False                                                        # no VAT code chosen yet
    e = led.edit_entry("u", e["id"], [{**l, "vatCode": "1"} if l["kind"] == "vat" else l for l in e["lines"]])
    assert led.get_document(d["id"])["approval"]["eligible"] is True


def test_a_balanced_entry_that_does_not_match_the_document_cannot_be_approved(led):
    d = register(led, {**base(net="1200.00", vat="300.00", gross="1500.00"), "lineText": ["Kontorrekvisita og papir"]})
    e = d["entries"][0]
    wrong = [{**l, "amount": {"expense": "1000.00", "vat": "500.00"}.get(l["kind"], l["amount"]), "vatCode": "1" if l["kind"] == "vat" else l["vatCode"]} for l in e["lines"]]
    e = led.edit_entry("u", e["id"], wrong)
    assert e["balanced"] is True
    with pytest.raises(LedgerError, match="does not match the document"):
        led.approve_entry("u", e["id"], confirm=True, expected_version=e["version"])


def test_a_draft_stored_before_these_checks_cannot_be_approved(led, monkeypatch):
    from global_markets.accounting import validate as val
    with monkeypatch.context() as m:                       # register as the old code did: no errors, a proposal is made
        m.setattr(val, "validate", lambda *a, **k: {"status": "ok", "issues": []})
        d = register(led, base(vat="1200.00", gross="1200.00"))
    d = led.get_document(d["id"])
    assert d["status"] == "blocked" and d["approval"]["eligible"] is False
    with pytest.raises(LedgerError, match="blocked"):
        led.approve_entry("u", d["entries"][0]["id"], confirm=True, expected_version=1)


@pytest.mark.parametrize("cc", sorted(COUNTRIES))
def test_each_supported_country_from_a_column_pdf(cc):
    lines, net, vat, gross, rate = COUNTRIES[cc]
    head = ["Test Supplier AS", lines[0]]
    totals = [(a.split(": ", 1)[0] + ":", a.split(": ", 1)[1]) for a in lines[1:]]
    inv = docextract.extract("i.pdf", L.pdf(head, totals, columns_apart=True))["invoice"]
    assert (inv["supplier"]["country"], inv["totals"], inv["vatRate"]) == (cc, {"net": net, "vat": vat, "gross": gross}, rate)


@pytest.mark.skipif(not ocr.status()["ocrAvailable"], reason="OCR tools not installed")
def test_inv5202_as_a_worse_photo():
    from test_accounting_owner_rules import _degrade
    inv = docextract.extract("i.jpg", _degrade(L.jpg()))["invoice"]
    assert {k: got(inv, k) for k in ("supplier.country", "totals.net", "totals.vat", "totals.gross")} == {k: EXPECT[k] for k in ("supplier.country", "totals.net", "totals.vat", "totals.gross")}


@pytest.mark.parametrize("text,currency", [("Gesamtbetrag: 1.428,00 €", "EUR"), ("Total due: £1,440.00", "GBP"), ("Sum å betale (NOK): 1 500,00", "NOK"),
                                           ("Total: €10.00\nTotal: £9.00", None), ("Total: 10.00", None)])
def test_currency_from_code_or_unambiguous_symbol(text, currency):
    assert docextract.parse_text(text).get("currency") == currency
