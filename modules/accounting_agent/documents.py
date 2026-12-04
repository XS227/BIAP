"""Local document extraction; extracted text is untrusted data."""
import subprocess
import tempfile
from pathlib import Path

MAX_BYTES = 15 * 1024 * 1024
MAX_TEXT = 100_000

def extract(data: bytes):
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Invalid document size")
    if data.startswith(b"%PDF-"):
        suffix = ".pdf"
    elif data.startswith(b"\x89PNG\r\n\x1a\n"):
        suffix = ".png"
    elif data.startswith(b"\xff\xd8\xff"):
        suffix = ".jpg"
    else:
        raise ValueError("Only PDF, PNG and JPEG supported")
    with tempfile.TemporaryDirectory(prefix="accounting-") as directory:
        path = Path(directory) / ("document" + suffix)
        path.write_bytes(data)
        command = ["pdftotext", "-f", "1", "-l", "10", str(path), "-"] if suffix == ".pdf" else ["tesseract", str(path), "stdout"]
        result = subprocess.run(command, capture_output=True, timeout=30, check=True)
        text = result.stdout.decode("utf-8", errors="replace")
        if len(text) > MAX_TEXT:
            raise ValueError("Extracted text exceeds limit")
        return {"text": text, "requires_review": True,
                "status": "REVIEW" if text.strip() else "MANUAL_EXTRACTION_REQUIRED",
                "page_limit": 10 if suffix == ".pdf" else None}
