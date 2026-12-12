"""Synthetic invoices reproducing the reported INV-5202 layout (PDF text layer and JPG), and one layout per supported country.
Built from the values in the owner's report; this is not the owner's file."""
import io

from PIL import Image, ImageDraw, ImageFont

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
HEAD = ["Test Supplier AS", "Org.nr: 912 345 602 MVA", "Land: NO (Norge)", "Faktura", "Fakturanr: INV-5202", "Fakturadato: 12.12.2026",
        "Forfallsdato: 12.01.2027", "Kontorrekvisita og papir"]
TOTALS = [("Netto / ekskl. MVA:", "1 200,00"), ("MVA 25%:", "300,00"), ("Sum å betale (NOK):", "1 500,00")]


def jpg(head=HEAD, totals=TOTALS) -> bytes:
    im = Image.new("RGB", (1240, 900), "white")
    d, f = ImageDraw.Draw(im), ImageFont.truetype(FONT, 32)
    y = 30
    for ln in head:
        d.text((60, y), ln, font=f, fill="black")
        y += 58
    for label, value in totals:                       # amounts right-aligned in their own column
        d.text((60, y), label, font=f, fill="black")
        d.text((1100 - d.textlength(value, font=f), y), value, font=f, fill="black")
        y += 58
    out = io.BytesIO()
    im.save(out, "JPEG", quality=85)
    return out.getvalue()


def pdf(head=HEAD, totals=TOTALS, columns_apart=False) -> bytes:
    """A small text-layer PDF. columns_apart writes all labels first, then all amounts (as many PDF generators do)."""
    esc = lambda s: s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    ops, y = [], 800
    for ln in head:
        ops.append((50, y, ln))
        y -= 22
    labels = [(50, y - 22 * i, lab) for i, (lab, _) in enumerate(totals)]
    values = [(420, y - 22 * i, val) for i, (_, val) in enumerate(totals)]
    ops += labels + values if columns_apart else [x for pair in zip(labels, values) for x in pair]
    stream = "".join(f"BT /F1 11 Tf 1 0 0 1 {x} {yy} Tm ({esc(t)}) Tj ET\n" for x, yy, t in ops).encode("cp1252")
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"endstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    out, offs = bytearray(b"%PDF-1.4\n"), []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    x = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % n for n in offs)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objs) + 1, x)
    return bytes(out)
