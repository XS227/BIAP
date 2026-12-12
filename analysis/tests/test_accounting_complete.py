"""Accounting agent: the user types missing/wrong header fields on a document; re-validation; draft proposal; audit. Synthetic data only."""
import hashlib

import pytest
from fastapi.testclient import TestClient

from global_markets.accounting import docextract, userfields
from global_markets.accounting.ledger import Ledger, LedgerError
from test_accounting_agent import ubl

# what OCR of a photographed invoice typically yields: header fields and totals, but no supplier name, no net, no lines
OCR_TEXT = "Org.nr: 912 345 602\nFakturanr: INV-2001\nFakturadato: 12.11.2026\nForfallsdato: 12.12.2026\nMVA 25%: 250,00\nSum å betale: NOK 1 250,00"


@pytest.fixture()
def led(tmp_path):
    l = Ledger(tmp_path, "user-a")
    yield l
    l.close()


def register_ocr(led, text=OCR_TEXT):
    merged = docextract.merge({"text": docextract.parse_text(text, "ocr")})
    return led.register_document("user-a", hashlib.sha256(text.encode()).hexdigest(), merged, merged["sourcesPresent"])


def test_ocr_document_without_supplier_name_is_blocked_with_no_entry(led):
    d = register_ocr(led)
    assert d["status"] == "blocked" and d["entries"] == []
    assert any(i["code"] == "missing_field" and i["field"] == "supplier.name" for i in d["validation"]["issues"])
    assert d["invoice"].get("supplier", {}).get("name") is None            # never invented


def test_typing_the_supplier_name_unblocks_and_creates_a_draft_proposal(led):
    d = register_ocr(led)
    d1 = led.complete_document("user-a", d["id"], {"supplier.name": "  Test Supplier AS "})
    assert d1["status"] == "blocked" and d1["entries"] == []                         # net and country are still unknown: no proposal
    assert {i["field"] for i in d1["validation"]["issues"] if i["severity"] == "error"} == {"totals.net", "supplier.country"}
    assert d1["invoice"]["supplier"]["name"] == "Test Supplier AS" and d1["invoice"]["userEntered"] == ["supplier.name"] and "user" in d1["sources"]
    d2 = led.complete_document("user-a", d["id"], {"totals.net": "1000.00", "supplier.country": "no"})
    assert d2["status"] != "blocked" and d2["invoice"]["supplier"]["country"] == "NO"
    e = d2["entries"][0]
    vat = next(l for l in e["lines"] if l["kind"] == "vat")
    assert e["status"] == "draft" and e["openLines"] == [0] and e["balanced"]        # the expense account is still the person's choice
    assert vat["account"] == "2710" and vat["vatCode"] is None                       # default account only; the VAT code is never guessed
    with pytest.raises(LedgerError, match="account not chosen(.|\n)*choose a VAT code"):
        led.approve_entry("user-a", e["id"], confirm=True, expected_version=e["version"])


def test_full_path_from_blocked_to_approved(led):
    d = register_ocr(led)
    d = led.complete_document("user-a", d["id"], {"supplier.name": "Test Supplier AS", "totals.net": "1 000,00", "supplier.country": "NO"})
    e = d["entries"][0]
    lines = [{**l, "account": {"expense": "6800", "vat": "2710"}.get(l["kind"], l["account"]), "vatCode": "1" if l["kind"] == "vat" else l["vatCode"]} for l in e["lines"]]
    e2 = led.edit_entry("user-a", e["id"], lines)
    ok = led.approve_entry("user-a", e2["id"], confirm=True, expected_version=e2["version"])
    assert ok["status"] == "approved"


def test_other_missing_required_fields_can_be_typed_too(led):
    d = register_ocr(led, "Sum å betale: NOK 500,00")
    missing = {i["field"] for i in d["validation"]["issues"] if i["code"] == "missing_field"}
    assert {"invoiceId", "issueDate", "supplier.name"} <= missing and d["status"] == "blocked"
    typed = {"invoiceId": "A-77", "issueDate": "05.11.2026", "supplier.name": "Test Supplier AS"}
    d1 = led.complete_document("user-a", d["id"], typed)
    assert d1["status"] == "blocked" and d1["entries"] == [] and d1["invoice"]["issueDate"] == "2026-11-05"      # net is still unknown
    d2 = led.complete_document("user-a", d["id"], {"totals.net": "500.00"})
    assert d2["status"] != "blocked" and d2["entries"]


def test_still_blocked_when_a_required_field_remains_missing(led):
    d = register_ocr(led, "Sum å betale: NOK 500,00")
    d2 = led.complete_document("user-a", d["id"], {"supplier.name": "Test Supplier AS"})
    assert d2["status"] == "blocked" and d2["entries"] == []


def test_typed_values_are_validated_like_extracted_ones(led):
    d = register_ocr(led)
    d2 = led.complete_document("user-a", d["id"], {"supplier.name": "Test Supplier AS", "totals.net": "900.00"})        # 900 + 250 != 1250
    assert d2["status"] == "blocked" and any(i["code"] == "net_plus_vat_vs_gross" for i in d2["validation"]["issues"])


@pytest.mark.parametrize("fields,fragment", [
    ({"issueDate": "31.02.2026"}, "real date"), ({"currency": "NORWEGIAN"}, "3-letter"), ({"totals.gross": "abc"}, "amount"),
    ({"totals.gross": "-5"}, "amount"), ({"supplier.orgNumber": "12345"}, "9 digits"), ({"supplier.name": "   "}, "cannot be empty"),
    ({"supplier.name": "x" * 121}, "120"), ({"lines": "x"}, "not an editable"), ({"status": "approved"}, "not an editable"),
    ({"supplier.country": "NOR"}, "2-letter"),
])
def test_bad_values_and_unknown_fields_are_refused(led, fields, fragment):
    d = register_ocr(led)
    with pytest.raises(LedgerError, match=fragment):
        led.complete_document("user-a", d["id"], fields)
    assert led.get_document(d["id"])["invoice"].get("userEntered") is None        # nothing was applied


def test_normalisation():
    ok, err = userfields.clean({"supplier.orgNumber": "912 345.602", "currency": "nok", "totals.gross": "1 250,50", "dueDate": "2026-12-31", "supplier.country": "no"})
    assert not err and ok == {"supplier.orgNumber": "912345602", "currency": "NOK", "totals.gross": "1250.50", "dueDate": "2026-12-31", "supplier.country": "NO"}


def test_control_characters_are_stripped():
    ok, _ = userfields.clean({"supplier.name": "Test\x00 Supplier\n AS"})
    assert "\x00" not in ok["supplier.name"] and "\n" not in ok["supplier.name"]


def test_changing_a_field_supersedes_the_old_draft_and_keeps_the_record(led):
    d = led.register_document("user-a", "a" * 64, docextract.merge({"structured": __import__("global_markets.accounting.invoice", fromlist=["x"]).parse_ubl(ubl())}), ["structured"])
    old = d["entries"][0]
    d2 = led.complete_document("user-a", d["id"], {"invoiceId": "INV-FIXED"})
    states = {e["id"]: e["status"] for e in d2["entries"]}
    assert states[old["id"]] == "rejected" and list(states.values()).count("draft") == 1 and d2["invoice"]["invoiceId"] == "INV-FIXED"
    assert any(a["action"] == "entry.superseded" for a in led.audit_log())


def test_no_change_after_approval(led):
    from global_markets.accounting import invoice
    d = led.register_document("user-a", "b" * 64, docextract.merge({"structured": invoice.parse_ubl(ubl(invoice_id="INV-9"))}), ["structured"])
    e = d["entries"][0]
    led.approve_entry("user-a", e["id"], confirm=True, expected_version=e["version"])
    with pytest.raises(LedgerError, match="already approved"):
        led.complete_document("user-a", d["id"], {"supplier.name": "Other AS"})


def test_same_value_is_not_a_change(led):
    from global_markets.accounting import invoice
    d = led.register_document("user-a", "c" * 64, docextract.merge({"structured": invoice.parse_ubl(ubl(invoice_id="INV-10"))}), ["structured"])
    with pytest.raises(LedgerError, match="same as the extracted"):
        led.complete_document("user-a", d["id"], {"invoiceId": "INV-10"})


def test_audit_records_old_and_new_value_and_chain_stays_valid(led):
    d = register_ocr(led)
    led.complete_document("user-a", d["id"], {"supplier.name": "Test Supplier AS"})
    ev = [a for a in led.audit_log() if a["action"] == "document.fields_entered"][0]
    assert __import__("json").loads(ev["detail"])["changed"]["supplier.name"] == {"from": None, "to": "Test Supplier AS"}
    assert led.verify_audit()


def test_document_does_not_count_as_its_own_duplicate(led):
    d = register_ocr(led)
    d2 = led.complete_document("user-a", d["id"], {"supplier.name": "Test Supplier AS"})
    assert not any(i["code"].startswith("duplicate") for i in d2["validation"]["issues"])


# --- HTTP -------------------------------------------------------------------------------------------------------------------------
@pytest.fixture()
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("BIAP_GLOBAL_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("AI_ACCOUNTING_ENABLED", "1")
    from global_api_server import app
    return TestClient(app)


A, B = {"Authorization": "Bearer tok-a"}, {"Authorization": "Bearer tok-b"}


def test_fields_over_http(client):
    qr = "BCD\n001\n1\nSCT\n\nTest Supplier AS\nNO9386011117947\nNOK1250.00\n\n\n"
    d = client.post("/global/accounting/documents", headers=A, json={"filename": "scan", "qrPayloads": [qr]}).json()
    assert d["status"] == "blocked" and d["entries"] == []                  # the QR has a name and a total, but no invoice number or date
    spec = client.get("/global/accounting/field-spec", headers=A).json()
    assert "invoiceId" in spec["required"] and {"path": "supplier.name", "label": "Supplier name"} in spec["editable"]
    assert client.put(f"/global/accounting/documents/{d['id']}/fields", headers=B, json={"fields": {"invoiceId": "X"}}).status_code == 409      # other tenant
    assert client.put(f"/global/accounting/documents/{d['id']}/fields", headers=A, json={"fields": {"issueDate": "nope"}}).status_code == 409
    assert client.put(f"/global/accounting/documents/{d['id']}/fields", headers={}, json={"fields": {"invoiceId": "X"}}).status_code == 401
    r = client.put(f"/global/accounting/documents/{d['id']}/fields", headers=A, json={"fields": {"invoiceId": "QR-1", "issueDate": "2026-11-20"}})
    assert r.status_code == 200 and r.json()["status"] == "blocked" and r.json()["entries"] == []                 # a QR code has no net amount
    r = client.put(f"/global/accounting/documents/{d['id']}/fields", headers=A, json={"fields": {"totals.net": "1250.00"}})
    assert r.status_code == 200 and r.json()["status"] != "blocked" and r.json()["entries"][0]["status"] == "draft"
    e = r.json()["entries"][0]
    rej = client.post(f"/global/accounting/entries/{e['id']}/reject", headers=A, json={})
    assert rej.status_code == 200 and rej.json()["status"] == "rejected"


def test_vat_line_of_a_totals_only_document_can_be_booked_on_2710_and_approved(led):
    d = register_ocr(led, OCR_TEXT)
    e = led.complete_document("user-a", d["id"], {"supplier.name": "Test Supplier AS", "totals.net": "1000.00", "supplier.country": "NO"})["entries"][0]
    lines = [{**l, "account": {"expense": "6800", "vat": "2710"}.get(l["kind"], l["account"]), "vatCode": "1" if l["kind"] == "vat" else l["vatCode"]} for l in e["lines"]]
    e = led.edit_entry("user-a", e["id"], lines)
    assert [l["kind"] for l in e["lines"]] == ["expense", "vat", "payable"] and e["openLines"] == []
    assert led.approve_entry("user-a", e["id"], confirm=True, expected_version=e["version"])["status"] == "approved"
