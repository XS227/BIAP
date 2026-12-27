"""Combine the three evidence sources of one document: structured e-invoice (priority) > QR/barcode > text layer (OCR/PDF text).

Fields are only taken from a source that actually contains them; nothing is invented. When two sources both carry a field and they
disagree, the structured value wins AND the difference is reported."""
from __future__ import annotations

import io
import re
from typing import Any, Optional

from .amounts import labelled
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


MAX_OCR_PAGES = 5


def pdf_page_images(content: bytes) -> list[bytes]:
    """Embedded raster images of the first pages (a scanned PDF is one picture per page). No renderer is needed; vector-only pages give nothing."""
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(content))
    out: list[bytes] = []
    for page in reader.pages[:MAX_OCR_PAGES]:
        try:
            for img in page.images[:2]:
                if len(img.data) <= 10 * 1024 * 1024:
                    out.append(img.data)
        except Exception:
            continue
    return out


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
    "currency": r"\b(N[O0]K|SEK|DKK|EUR|USD|GBP|CHF)\b",
}


def _iso(d: str) -> Optional[str]:
    m = re.fullmatch(r"(\d{2})[./](\d{2})[./](\d{4})", d)
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else d


_COMPANY = re.compile(r"^[A-ZÆØÅ0-9][\w&.,'’ \-]{1,60}[ ](?:AS|ASA|ANS|DA|ENK|SA|AB|ApS|A/S|GmbH|Ltd\.?|Limited|Inc\.?|LLC|Oy)$")
_BUYER = re.compile(r"^(?:til|kunde|faktura til|bill to|customer|leveres)\b", re.I)
_HEADER = re.compile(r"faktura ?(?:nr|nummer|dato)|invoice (?:no|number|date)|forfall|due date|org\.? ?n", re.I)
_TOTALS = re.compile(r"\b(?:mva|vat|moms|sum|total|netto|betale|to pay|amount due)\b", re.I)


def _lines(text: str) -> list[str]:
    return [x for x in (re.sub(r"^[^\wÆØÅæøå]+|[^\w)\.]+$", "", ln).strip() for ln in text.splitlines()) if x]


def supplier_name(text: str) -> Optional[str]:
    """A line near the top that ends in a company form (AS, Ltd, GmbH ...). Nothing else is taken as the supplier's name."""
    for ln in _lines(text)[:8]:
        if _BUYER.search(ln):
            return None
        if ":" not in ln and _COMPANY.match(ln):
            return ln
    return None


def line_texts(text: str) -> list[str]:
    """Free-text description lines printed between the header fields and the totals (used only to SUGGEST an account)."""
    rows = _lines(text)
    total = next((i for i, ln in enumerate(rows) if _TOTALS.search(ln) and re.search(r"\d", ln)), None)
    header = [i for i, ln in enumerate(rows[:total]) if _HEADER.search(ln)] if total is not None else []
    if not header:
        return []
    out = [ln for ln in rows[header[-1] + 1:total] if not re.search(r"[:;]", ln) and sum(c.isalpha() for c in ln) >= max(4, 0.6 * len(ln.replace(" ", "")))]
    return out[:10]


def has_invoice_fields(parsed: dict) -> bool:
    return any(k in parsed for k in ("invoiceId", "issueDate", "dueDate", "totals", "supplier"))


def parse_text(text: str, fmt: str = "text-layer") -> dict:
    """Low-confidence field finder on printed text. Only fields that are literally found are returned; line items are NOT read from text."""
    out: dict = {"format": fmt, "source": "text"}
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
        elif path == "currency":
            v = v.upper().replace("0", "O")
        _set(out, path, v)
    if not out.get("currency"):                                   # no code printed: € and £ name one currency each ($ and kr do not)
        symbols = {c for sign, c in (("€", "EUR"), ("£", "GBP")) if sign in text}
        if len(symbols) == 1:
            out["currency"] = symbols.pop()
    name = supplier_name(text)
    if name:
        _set(out, "supplier.name", name)
    found = labelled(text)
    if found.get("totals"):
        out["totals"] = found["totals"]
    if found.get("vatRate"):
        out["vatRate"] = found["vatRate"]
    if found.get("country"):
        _set(out, "supplier.country", found["country"])
    words = line_texts(text)
    if words:
        out["lineText"] = words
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
    rate = next((sources[k]["vatRate"] for k in present if sources[k].get("vatRate")), None)
    if rate and not merged.get("vatBreakdown"):
        merged["vatRate"] = rate
    if not merged.get("lines"):
        words = next((sources[k]["lineText"] for k in present if sources[k].get("lineText")), None)
        if words:
            merged["lineText"] = words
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


def _ocr_source(text: str, notes: list[str]) -> Optional[dict]:
    """OCR text -> text source, or None (with a note) when not a single invoice field was recognised, so noise never counts as evidence."""
    parsed = parse_text(text, "ocr")
    if len(parsed) <= 2:
        notes.append("OCR text contained no recognisable invoice fields")
        return None
    return parsed


def _ocr_pdf(content: bytes, notes: list[str], info: dict) -> str:
    from . import ocr
    images = pdf_page_images(content)
    if not images:
        notes.append("PDF has no text layer and no embedded page image to read (vector or empty pages)")
        return ""
    texts, confs = [], []
    try:
        for data in images:
            res = ocr.ocr_image(data)
            texts.append(res["text"])
            if res["confidence"] is not None:
                confs.append(res["confidence"])
            info["languages"] = res["languages"]
    except ocr.ImageRejected as exc:
        notes.append(f"PDF page image rejected: {exc}")
    except ocr.OcrUnavailable as exc:
        notes.append(f"PDF has no text layer (scanned): {exc}")
        return ""
    info["confidence"] = round(sum(confs) / len(confs), 1) if confs else None
    notes.append(f"scanned PDF read by OCR ({len(texts)} page image(s), mean confidence {info['confidence']}): low confidence, check every field")
    return "\n".join(texts)


def extract(filename: str, content: bytes, qr_payloads: Optional[list[str]] = None) -> dict:
    """One uploaded file (XML / PDF / image) plus optional scanned payload strings -> merge() result with notes."""
    name = (filename or "").lower()
    sources: dict[str, dict] = {}
    notes: list[str] = []
    ocr_info: dict = {}
    xml = None
    if name.endswith(".xml") or content[:200].lstrip().startswith(b"<"):
        xml = content
    elif name.endswith(".pdf"):
        xml = pdf_embedded_xml(content)
        try:
            text = pdf_text(content)
            layer = parse_text(text) if text.strip() else None
            if layer and has_invoice_fields(layer):
                sources["text"] = layer
            else:
                # no text layer, or one without a single invoice field (scanner apps add such layers): read the page image
                text_from_ocr = _ocr_pdf(content, notes, ocr_info)
                parsed = _ocr_source(text_from_ocr, notes) if text_from_ocr else None
                if parsed or layer and len(layer) > 2:
                    sources["text"] = parsed or layer
        except Exception as exc:
            notes.append(f"PDF text could not be read: {exc}")
    elif name.endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".gif")):
        from . import ocr
        from .barcode import DecoderUnavailable, decode_image
        try:
            qr_payloads = (qr_payloads or []) + decode_image(content)
        except DecoderUnavailable as exc:
            notes.append(str(exc))
        except (ocr.ImageRejected, ocr.OcrUnavailable) as exc:
            notes.append(f"barcode decoding: {exc}")
        try:
            res = ocr.ocr_image(content)
            ocr_info.update(languages=res["languages"], confidence=res["confidence"])
            parsed = _ocr_source(res["text"], notes) if res["text"].strip() else None
            if parsed:
                sources["text"] = parsed
                notes.append(f"text read by OCR ({'+'.join(res['languages'])}, mean confidence {res['confidence']}): low confidence, check every field against the image")
            elif not res["text"].strip():
                notes.append("OCR found no text in the image")
        except ocr.ImageRejected as exc:
            notes.append(f"image rejected: {exc}")
        except ocr.OcrUnavailable as exc:
            notes.append(f"{exc}; structured data and QR/barcodes only")
    elif name.endswith(".heic"):
        notes.append("HEIC photos are not supported on the server: share the photo as JPEG/PNG or scan the QR code in the app")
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
    if ocr_info:
        result["ocr"] = ocr_info
    return result
