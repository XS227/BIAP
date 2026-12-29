"""Server-side OCR (Tesseract) and image barcode/QR decoding (zbar), called as external programs with fixed arguments.

Safety: image bytes are validated and re-encoded with Pillow into a private temp directory first (size and pixel caps, no format
sniffing by the external tools), file names are never taken from the upload, every call has a timeout and a small output cap, and the
recognised text is returned as DATA only (it is never executed or used as an instruction). Nothing is sent to a third party.

Locations: ``BIAP_TESSERACT`` / ``BIAP_ZBARIMG`` override the program path (default: found on PATH); ``TESSDATA_PREFIX`` is passed through.
Languages: ``BIAP_OCR_LANGS`` (default ``eng+nor``); languages that are not installed are dropped and reported, not guessed."""
from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import tempfile
from typing import Optional

MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 40_000_000
MIN_OCR_WIDTH = 1400                    # small phone crops are upscaled to this width; Tesseract reads ~300 dpi text best
TIMEOUT_S = 60
MAX_OUTPUT = 200_000
WANTED_LANGS = ("eng", "nor")


class OcrUnavailable(RuntimeError):
    pass


class ImageRejected(ValueError):
    pass


def _program(env: str, name: str) -> Optional[str]:
    path = os.environ.get(env) or shutil.which(name)
    return path if path and os.access(path, os.X_OK) else None


def _run(args: list[str], timeout: int = TIMEOUT_S) -> subprocess.CompletedProcess:
    # Fixed argument vectors, no shell; the environment is passed through so LD_LIBRARY_PATH/TESSDATA_PREFIX of a user-space install work.
    return subprocess.run(args, capture_output=True, timeout=timeout, check=False, stdin=subprocess.DEVNULL)


def tesseract_languages() -> list[str]:
    exe = _program("BIAP_TESSERACT", "tesseract")
    if not exe:
        return []
    try:
        out = _run([exe, "--list-langs"], 15).stdout.decode("utf-8", "replace").splitlines()
    except (OSError, subprocess.SubprocessError):
        return []
    return [ln.strip() for ln in out[1:] if re.fullmatch(r"[A-Za-z_]{2,12}", ln.strip())]


def ocr_languages() -> list[str]:
    wanted = [x for x in (os.environ.get("BIAP_OCR_LANGS") or "+".join(WANTED_LANGS)).split("+") if x]
    have = set(tesseract_languages())
    return [x for x in wanted if x in have]


def ocr_available() -> bool:
    return bool(ocr_languages())


def zbar_available() -> bool:
    return _program("BIAP_ZBARIMG", "zbarimg") is not None


def status() -> dict:
    return {"ocrAvailable": ocr_available(), "ocrLanguages": ocr_languages(), "imageBarcodeDecoder": zbar_available() or _py_decoder_available()}


def _py_decoder_available() -> bool:
    for mod in ("zxingcpp", "cv2"):
        try:
            __import__(mod)
            return True
        except ImportError:
            continue
    return False


def normalise_image(content: bytes, *, upscale: bool = False) -> bytes:
    """Validate an uploaded image and return a clean grayscale PNG. Raises ImageRejected for anything that is not a plain raster image."""
    if len(content) > MAX_IMAGE_BYTES:
        raise ImageRejected("image larger than 10 MB")
    try:
        from PIL import Image, ImageOps
    except ImportError as exc:
        raise OcrUnavailable("Pillow is not installed on this server") from exc
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS                       # decompression-bomb guard (Pillow raises above 2x this)
    try:
        img = Image.open(io.BytesIO(content))
        if img.width * img.height > MAX_PIXELS:
            raise ImageRejected("image has too many pixels")
        img.load()
        img = ImageOps.exif_transpose(img)                    # phone photos carry their rotation in EXIF
        if img.mode in ("RGBA", "LA", "P"):
            img = img.convert("RGBA")
            bg = Image.new("RGB", img.size, "white")
            bg.paste(img, mask=img.split()[-1])
            img = bg
        img = ImageOps.autocontrast(img.convert("L"))
        if upscale and img.width < MIN_OCR_WIDTH:
            f = MIN_OCR_WIDTH / img.width
            img = img.resize((MIN_OCR_WIDTH, max(1, round(img.height * f))), Image.LANCZOS)
        out = io.BytesIO()
        img.save(out, "PNG")
        return out.getvalue()
    except ImageRejected:
        raise
    except Exception as exc:                                  # PIL.UnidentifiedImageError, DecompressionBombError, truncated files ...
        raise ImageRejected(f"not a readable image ({type(exc).__name__})") from exc


def ocr_image(content: bytes) -> dict:
    """-> {'text', 'languages', 'confidence'} (confidence = mean word confidence 0-100 or None). Raises OcrUnavailable / ImageRejected."""
    exe = _program("BIAP_TESSERACT", "tesseract")
    langs = ocr_languages()
    if not exe or not langs:
        raise OcrUnavailable("OCR is not installed on this server (Tesseract with English and Norwegian language data)")
    png = normalise_image(content, upscale=True)
    with tempfile.TemporaryDirectory(prefix="biap-ocr-") as tmp:
        os.chmod(tmp, 0o700)
        src = os.path.join(tmp, "in.png")
        with open(src, "wb") as fh:
            fh.write(png)
        base = [exe, src, "stdout", "-l", "+".join(langs), "--psm", "6"]
        try:
            text = _run(base).stdout[:MAX_OUTPUT].decode("utf-8", "replace")
            tsv = _run(base + ["tsv"]).stdout[:MAX_OUTPUT * 4].decode("utf-8", "replace")
        except subprocess.TimeoutExpired as exc:
            raise OcrUnavailable("OCR timed out") from exc
    confs = []
    for ln in tsv.splitlines()[1:]:
        p = ln.split("\t")
        if len(p) >= 12 and p[0] == "5" and p[11].strip():
            try:
                c = float(p[10])
            except ValueError:
                continue
            if c >= 0:
                confs.append(c)
    return {"text": text, "languages": langs, "confidence": round(sum(confs) / len(confs), 1) if confs else None}


def zbar_decode(content: bytes) -> list[str]:
    """Decode every QR code / barcode in an image with zbarimg. Returns payload strings (multi-line QR payloads stay intact)."""
    exe = _program("BIAP_ZBARIMG", "zbarimg")
    if not exe:
        raise OcrUnavailable("zbar is not installed on this server")
    png = normalise_image(content)
    from xml.etree import ElementTree as ET            # zbar's own output; stdlib ElementTree does not resolve external entities
    with tempfile.TemporaryDirectory(prefix="biap-zbar-") as tmp:
        os.chmod(tmp, 0o700)
        src = os.path.join(tmp, "in.png")
        with open(src, "wb") as fh:
            fh.write(png)
        try:
            proc = _run([exe, "-q", "--xml", "png:" + src], 30)      # "png:" forces the PNG reader (no format sniffing, no ImageMagick delegates)
        except subprocess.TimeoutExpired as exc:
            raise OcrUnavailable("barcode decoding timed out") from exc
    if proc.returncode not in (0, 4):                  # 4 = no code found
        return []
    out: list[str] = []
    try:
        root = ET.fromstring(proc.stdout[:MAX_OUTPUT])
    except ET.ParseError:
        return []
    for node in root.iter():
        if node.tag.endswith("data") and node.text:
            out.append(node.text)
    return out[:20]
