"""Combine the three evidence sources of one document: structured e-invoice (priority) > QR/barcode > text layer (OCR/PDF text).

Fields are only taken from a source that actually contains them; nothing is invented. When two sources both carry a field and they
disagree, the structured value wins AND the difference is reported."""
from __future__ import annotations

import io
import re
from typing import Any, Optional

from .barcode import parse_payload
from .invoice import InvoiceFormatError, parse_ubl
from .money import D, parse_amount, s

PRIORITY = ("structured", "qr", "text")
COMPARE = ("invoiceId", "issueDate", "dueDate", "currency", "supplier.orgNumber", "supplier.name", "totals.net", "totals.vat", "totals.gross",
           "payment.account", "payment.reference")
MAX_PDF = 20 * 1024 * 1024


def _get(d: dict, path: str):
    for part in path.split("."):
        d = d.get(part) if isinstance(d, dict) else None
        if d is None:
            return None
    return d


def _set(d: dict, path: str, value):
    parts = path.split(".")
    for p in parts[:-1]:
        d = d.setdefault(p, {})
    d[parts[-1]] = value


def _norm(path: str, v) -> str:
    text = str(v).strip()
    if path.startswith("totals."):
        a = D(text)
        return s(a) if a is not None else text
    if path.endswith("name"):
        return re.sub(r"[^a-z0-9]", "", text.lower())
    if path in ("payment.account",):
        return re.sub(r"\s", "", text).upper()
    return text.lower()


# --- PDF: embedded structured XML (ZUGFeRD / Factur-X / EHF attachments) and the text layer -------------------------------------
def pdf_embedded_xml(content: bytes) -> Optional[bytes]:
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(content))
    try:
        for name, blobs in (reader.attachments or {}).items():
            if name.lower().endswith(".xml") and blobs:
                return blobs[0]
    except Exception:
        return None
    return None


def pdf_text(content: bytes) -> str:
    from pypdf import PdfReader
    if not content.startswith(b"%PDF") or len(content) > MAX_PDF:
        raise ValueError("not a PDF or larger than 20 MB")
    reader = PdfReader(io.BytesIO(content))
    if reader.is_encrypted:
        raise ValueError("encrypted PDF")
    return "\n".join((p.extract_text() or "") for p in reader.pages[:30])


_PATTERNS = {
    "invoiceId": r"(?:invoice\s*(?:no|number|nr)|fakturanr|fakturanummer|rechnungsnummer)\.?\s*[:#]?\s*([A-Z0-9][A-Z0-9\-/]{2,30})",
    "issueDate": r"(?:invoice date|fakturadato|rechnungsdatum|date)\s*[:]?\s*(\d{4}-\d{2}-\d{2}|\d{2}[./]\d{2}[./]\d{4})",
    "dueDate": r"(?:due date|forfallsdato|förfallodatum|fälligkeitsdatum)\s*[:]?\s*(\d{4}-\d{2}-\d{2}|\d{2}[./]\d{2}[./]\d{4})",
    "supplier.orgNumber": r"(?:org\.?\s*(?:nr|no|number)|organisasjonsnummer)\.?\s*[:]?\s*(\d{3}\s?\d{3}\s?\d{3})",
    "totals.gross": r"(?:total(?: incl\.? (?:vat|mva))?|å betale|to pay|amount due|sum å betale)\s*[:]?\s*(?:[A-Z]{3}\s*)?([\d.,\s]+\d)",
    "totals.vat": r"(?:vat|mva|moms)\s*(?:\d+\s*%)?\s*[:]?\s*(?:[A-Z]{3}\s*)?([\d.,\s]+\d)",
    "currency": r"\b(NOK|SEK|DKK|EUR|USD|GBP|CHF)\b",
}


def _iso(d: str) -> Optional[str]:
    m = re.fullmatch(r"(\d{2})[./](\d{2})[./](\d{4})", d)
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else d


def parse_text(text: str) -> dict:
    """Low-confidence field finder on printed text. Only fields that are literally found are returned; line items are NOT read from text."""
    out: dict = {"format": "text-layer", "source": "text"}
    for path, pat in _PATTERNS.items():
        m = re.search(pat, text, re.I)
        if not m:
            continue
        v = m.group(1).strip()
        if path.startswith("totals."):
            a = parse_amount(v)
            if a is None:
                continue
            v = s(a)
        elif path.endswith("Date"):
            v = _iso(v)
        elif path == "supplier.orgNumber":
            v = re.sub(r"\D", "", v)
        _set(out, path, v)
    return out


def merge(sources: dict[str, dict]) -> dict:
    """sources: {'structured'|'qr'|'text': partial invoice dict}. -> {'invoice', 'provenance', 'differences', 'sourcesPresent'}."""
    present = [k for k in PRIORITY if sources.get(k)]
    merged: dict = {}
    prov: dict = {}
    diffs = []
    base = sources.get("structured") or {}
    for k in ("lines", "vatBreakdown", "documentType", "typeCode", "format", "customer", "buyerReference"):
        if k in base and base[k] not in (None, [], {}):
            merged[k] = base[k]
    for path in COMPARE + ("dueDate", "supplier.country", "supplier.vatNumber"):
        values = [(src, _get(sources[src], path)) for src in present if _get(sources[src], path) not in (None, "")]
        if not values:
            continue
        src0, v0 = values[0]
        _set(merged, path, v0)
        prov[path] = src0
        for src, v in values[1:]:
            if _norm(path, v) != _norm(path, v0):
                diffs.append({"field": path, "kept": {"source": src0, "value": v0}, "other": {"source": src, "value": v}})
    return {"invoice": merged, "provenance": prov, "differences": diffs, "sourcesPresent": present}


def extract(filename: str, content: bytes, qr_payloads: Optional[list[str]] = None) -> dict:
    """One uploaded file (XML / PDF / image) plus optional scanned payload strings -> merge() result with notes."""
    name = (filename or "").lower()
    sources: dict[str, dict] = {}
    notes: list[str] = []
    xml = None
    if name.endswith(".xml") or content[:200].lstrip().startswith(b"<"):
        xml = content
    elif name.endswith(".pdf"):
        xml = pdf_embedded_xml(content)
        try:
            text = pdf_text(content)
            if text.strip():
                sources["text"] = parse_text(text)
            else:
                notes.append("PDF has no text layer (scanned): OCR is not available on this server")
        except Exception as exc:
            notes.append(f"PDF text could not be read: {exc}")
    elif name.endswith((".png", ".jpg", ".jpeg", ".webp", ".heic")):
        from .barcode import DecoderUnavailable, decode_image
        try:
            qr_payloads = (qr_payloads or []) + decode_image(content)
        except DecoderUnavailable as exc:
            notes.append(str(exc))
        notes.append("image OCR is not available on this server; structured data and QR/barcodes only")
    else:
        notes.append("unsupported file type (use EHF/UBL XML, PDF or an image)")
    if xml is not None:
        try:
            sources["structured"] = parse_ubl(xml)
        except InvoiceFormatError as exc:
            notes.append(f"structured XML rejected: {exc}")
    parsed_qr = [parse_payload(p) for p in (qr_payloads or [])]
    good = next((p for p in parsed_qr if p.get("recognised")), None)
    if good:
        sources["qr"] = good
    result = merge(sources)
    result["qr"] = parsed_qr
    result["notes"] = notes
    return result
