"""Structured invoice reader: EHF / Peppol BIS Billing 3.0 (UBL 2.1 Invoice and CreditNote). Untrusted XML: DTD/entities are refused."""
from __future__ import annotations

import re
from decimal import Decimal
from typing import Any, Optional
from xml.etree import ElementTree as ET

from .money import D, s

NS = {"cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
      "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"}
MAX_XML = 5 * 1024 * 1024
CREDIT_CODES = {"381", "383", "396"}        # credit note, debit-note-as-credit, factored credit note (UNCL1001)


class InvoiceFormatError(ValueError):
    pass


def _t(node, path: str) -> Optional[str]:
    el = node.find(path, NS) if node is not None else None
    return el.text.strip() if el is not None and el.text and el.text.strip() else None


def _a(node, path: str, attr: str) -> Optional[str]:
    el = node.find(path, NS) if node is not None else None
    return el.get(attr) if el is not None else None


def _party(node) -> dict:
    p = node.find("cac:Party", NS) if node is not None else None
    legal = p.find("cac:PartyLegalEntity", NS) if p is not None else None
    tax = p.find("cac:PartyTaxScheme", NS) if p is not None else None
    ident = _t(legal, "cbc:CompanyID")
    scheme = _a(legal, "cbc:CompanyID", "schemeID")
    org = re.sub(r"\D", "", ident or "") if (scheme in (None, "0192") and (ident or "").replace(" ", "").isdigit()) else None
    return {
        "name": _t(legal, "cbc:RegistrationName") or _t(p, "cac:PartyName/cbc:Name"),
        "orgNumber": org, "companyId": ident, "companyIdScheme": scheme,
        "vatNumber": _t(tax, "cbc:CompanyID"),
        "country": _t(p, "cac:PostalAddress/cac:Country/cbc:IdentificationCode"),
        "endpoint": _t(p, "cbc:EndpointID"),
    }


def parse_ubl(content: bytes) -> dict:
    """-> invoice dict (amounts as strings). Raises InvoiceFormatError for anything that is not a UBL Invoice/CreditNote."""
    if len(content) > MAX_XML:
        raise InvoiceFormatError("XML larger than 5 MB")
    head = content[:4096].lower()
    if b"<!doctype" in head or b"<!entity" in content.lower():
        raise InvoiceFormatError("DTD/entity declarations are refused (untrusted document)")
    try:
        root = ET.fromstring(content)
    except ET.ParseError as exc:
        raise InvoiceFormatError(f"not well-formed XML: {exc}") from exc
    kind = root.tag.rsplit("}", 1)[-1]
    if kind not in ("Invoice", "CreditNote"):
        raise InvoiceFormatError(f"unsupported XML root '{kind}' (expected UBL Invoice or CreditNote)")
    tcode = _t(root, "cbc:InvoiceTypeCode") or _t(root, "cbc:CreditNoteTypeCode")
    is_credit = kind == "CreditNote" or tcode in CREDIT_CODES
    lines = []
    for ln in root.findall("cac:CreditNoteLine" if kind == "CreditNote" else "cac:InvoiceLine", NS):
        qty_tag = "cbc:CreditedQuantity" if kind == "CreditNote" else "cbc:InvoicedQuantity"
        lines.append({
            "id": _t(ln, "cbc:ID"), "description": _t(ln, "cac:Item/cbc:Name") or _t(ln, "cac:Item/cbc:Description"),
            "quantity": _t(ln, qty_tag), "unit": _a(ln, qty_tag, "unitCode"), "unitPrice": _t(ln, "cac:Price/cbc:PriceAmount"),
            "net": _t(ln, "cbc:LineExtensionAmount"), "vatCategory": _t(ln, "cac:Item/cac:ClassifiedTaxCategory/cbc:ID"),
            "vatRate": _t(ln, "cac:Item/cac:ClassifiedTaxCategory/cbc:Percent"),
        })
    vat_breakdown = []
    for sub in root.findall("cac:TaxTotal/cac:TaxSubtotal", NS):
        vat_breakdown.append({"category": _t(sub, "cac:TaxCategory/cbc:ID"), "rate": _t(sub, "cac:TaxCategory/cbc:Percent"),
                              "taxable": _t(sub, "cbc:TaxableAmount"), "vat": _t(sub, "cbc:TaxAmount")})
    mon = root.find("cac:LegalMonetaryTotal", NS)
    pay = root.find("cac:PaymentMeans", NS)
    return {
        "format": "ubl-peppol-bis3", "customizationId": _t(root, "cbc:CustomizationID"), "profileId": _t(root, "cbc:ProfileID"),
        "documentType": "credit_note" if is_credit else "invoice", "typeCode": tcode,
        "invoiceId": _t(root, "cbc:ID"), "issueDate": _t(root, "cbc:IssueDate"), "dueDate": _t(root, "cbc:DueDate"),
        "currency": _t(root, "cbc:DocumentCurrencyCode"), "buyerReference": _t(root, "cbc:BuyerReference"),
        "supplier": _party(root.find("cac:AccountingSupplierParty", NS)), "customer": _party(root.find("cac:AccountingCustomerParty", NS)),
        "payment": {"account": _t(pay, "cac:PayeeFinancialAccount/cbc:ID"), "reference": _t(pay, "cbc:PaymentID")},
        "lines": lines, "vatBreakdown": vat_breakdown,
        "totals": {"net": _t(mon, "cbc:TaxExclusiveAmount") or _t(mon, "cbc:LineExtensionAmount"),
                   "vat": _t(root, "cac:TaxTotal/cbc:TaxAmount"), "gross": _t(mon, "cbc:TaxInclusiveAmount"),
                   "payable": _t(mon, "cbc:PayableAmount"), "prepaid": _t(mon, "cbc:PrepaidAmount")},
    }
