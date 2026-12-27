"""Invoice QR / barcode payloads. The camera (or an image decoder) yields a text payload; this module only PARSES text.

Supported payload formats: Swiss QR-bill (SPC), EPC/SEPA credit-transfer QR (BCD), Finnish virtual barcode v4 (54 digits).
Anything else (URLs, vendor codes) is kept as raw text and flagged; links are never fetched (untrusted)."""
from __future__ import annotations

import re
from typing import Optional

from .money import D, s


class DecoderUnavailable(RuntimeError):
    pass


def decode_image(content: bytes) -> list[str]:
    """Decode QR codes / barcodes in an image. Order: zbar (server program), then zxing-cpp, then OpenCV; without any it says so (no OCR guess)."""
    from . import ocr
    if ocr.zbar_available():
        return ocr.zbar_decode(content)
    try:
        import zxingcpp                                # type: ignore
        from PIL import Image                          # type: ignore
        import io
        return [r.text for r in zxingcpp.read_barcodes(Image.open(io.BytesIO(content)))]
    except ImportError:
        pass
    try:
        import cv2                                     # type: ignore
        import numpy as np                             # type: ignore
        img = cv2.imdecode(np.frombuffer(content, np.uint8), cv2.IMREAD_COLOR)
        text, _, _ = cv2.QRCodeDetector().detectAndDecode(img)
        return [text] if text else []
    except ImportError:
        raise DecoderUnavailable("no barcode decoder installed on this server (zbar, zxing-cpp or opencv); scan with the camera or upload the e-invoice XML")


def _swiss(lines: list[str]) -> dict:
    g = lambda i: (lines[i].strip() or None) if i < len(lines) else None
    amount = D(g(18))
    return {"format": "swiss-qr-bill", "payment": {"account": g(3), "reference": g(28), "referenceType": g(27)},
            "supplier": {"name": g(5), "country": g(10), "postcode": g(8), "city": g(9)},
            "currency": g(19), "totals": {"gross": s(amount) if amount is not None else None}, "message": g(29)}


def _epc(lines: list[str]) -> dict:
    g = lambda i: (lines[i].strip() or None) if i < len(lines) else None
    cur_amt = g(7) or ""
    m = re.fullmatch(r"([A-Z]{3})(\d+(?:\.\d{1,2})?)", cur_amt)
    return {"format": "epc-sepa-qr", "supplier": {"name": g(5)}, "payment": {"account": g(6), "reference": g(9) or g(10), "bic": g(4)},
            "currency": m.group(1) if m else None, "totals": {"gross": s(D(m.group(2))) if m else None}}


def _fi_virtual(code: str) -> Optional[dict]:
    if not re.fullmatch(r"4\d{53}", code):
        return None
    iban = "FI" + code[1:17]
    eur, cents = code[17:23], code[23:25]
    due = code[48:54]
    due_iso = None if due == "000000" else f"20{due[0:2]}-{due[2:4]}-{due[4:6]}"
    return {"format": "fi-virtual-barcode-v4", "payment": {"account": iban, "reference": code[28:48].lstrip("0") or None},
            "currency": "EUR", "totals": {"gross": f"{int(eur)}.{cents}"}, "dueDate": due_iso}


def parse_payload(text: str) -> dict:
    """-> {'recognised': bool, 'raw': text, ...fields...}. Unknown payloads are returned unrecognised, never interpreted."""
    raw = (text or "").strip()
    out = {"recognised": False, "raw": raw[:2000], "source": "qr"}
    if not raw:
        return out
    lines = raw.splitlines()
    parsed = None
    if lines[0].strip() == "SPC" and len(lines) >= 20:
        parsed = _swiss(lines)
    elif lines[0].strip() == "BCD" and len(lines) >= 7:
        parsed = _epc(lines)
    elif raw.isdigit():
        parsed = _fi_virtual(raw)
    if parsed:
        return {**out, **parsed, "recognised": True}
    if re.match(r"^https?://", raw, re.I):
        out["note"] = "link (not followed: untrusted)"
    else:
        out["note"] = "unrecognised payload format"
    return out
