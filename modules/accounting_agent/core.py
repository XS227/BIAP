"""Independent accounting document validation. No external writes."""
from decimal import Decimal, InvalidOperation
from datetime import date
import hashlib

def money(value):
    d = Decimal(str(value))
    if not d.is_finite():
        raise ValueError("Non-finite amount")
    return d

def validate(document, seen=(), open_period=None):
    errors = []
    for field in ("supplier_id", "invoice_id", "currency", "date"):
        if not isinstance(document.get(field), str) or not document[field].strip():
            errors.append("Missing " + field)
    try:
        issued = date.fromisoformat(document["date"])
        if open_period and not open_period[0] <= issued <= open_period[1]:
            errors.append("Outside open period")
    except (ValueError, KeyError, TypeError):
        errors.append("Invalid date")
    try:
        net, vat, gross = (money(document[k]) for k in ("net", "vat", "gross"))
        if net + vat != gross:
            errors.append("Totals mismatch")
        lines = document["lines"]
        if not isinstance(lines, list) or not lines:
            raise ValueError("Missing lines")
        if sum((money(x["net"]) for x in lines), Decimal(0)) != net:
            errors.append("Line net mismatch")
        if sum((money(x["vat"]) for x in lines), Decimal(0)) != vat:
            errors.append("Line VAT mismatch")
    except (InvalidOperation, ValueError, KeyError, TypeError):
        errors.append("Invalid or missing amounts")
    key = hashlib.sha256(repr((document.get("supplier_id"), document.get("invoice_id"))).encode()).hexdigest()
    if key in seen:
        errors.append("Possible duplicate")
    return {"status": "BLOCK" if errors else "REVIEW", "errors": errors,
            "duplicate_key": key, "requires_human_review": True}

class AccountingAdapter:
    """Provider contract; implementations must enforce tenant and authorization."""
    def inspect(self, tenant_id, document):
        raise NotImplementedError
    def prepare_draft(self, tenant_id, document):
        raise NotImplementedError
    def submit(self, tenant_id, draft_id, approval_id):
        raise NotImplementedError("External submission disabled until provider validation")
