"""Data entry for the SMB modules: manual rows, CSV, Excel and PDF. Rule based; no LLM, no network.

Every entry path ends in :func:`normalize`, which returns typed rows plus a list of precise issues. PDF extraction only *proposes* figures: the
caller must show them to the user and store them through the normal confirmed path; nothing is calculated from an unconfirmed extraction.
"""
from __future__ import annotations

import csv
import io
import math
import re
import zipfile
from typing import Any, Optional

from .fields import CURRENCIES, MODULES

MAX_BYTES = 12 * 1024 * 1024
MAX_ROWS = 5000
MAX_COLS = 60
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


class ImportRejected(ValueError):
    """The file cannot be read at all (too large, unreadable, wrong type)."""


# ---------------------------------------------------------------- values
def parse_number(value: Any) -> Optional[float]:
    """'1 234,50' -> 1234.5; '(120)' -> -120; '1.234,50' -> 1234.5; '−5' -> -5. Returns None for empty; raises ValueError when not a number."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError("not a number")
    if isinstance(value, (int, float)):
        if not math.isfinite(float(value)):
            raise ValueError("not a finite number")
        return float(value)
    s = str(value).translate(_DIGITS).strip().replace("\u00a0", " ").replace("\u2212", "-").replace("\u2009", " ")
    if s in ("", "-", "–", "n/a", "N/A", "na"):
        return None
    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative, s = True, s[1:-1]
    s = re.sub(r"(?i)^\s*(kr\.?|nok|sek|dkk|eur|€)\s*", "", s)
    s = re.sub(r"(?i)\s*(kr\.?|nok|sek|dkk|eur|€|%)\s*$", "", s).replace(" ", "")
    if s.startswith("-"):
        negative, s = not negative, s[1:]
    if not re.fullmatch(r"\d[\d.,']*|[.,]\d+", s):
        raise ValueError("not a number")
    s = s.replace("'", "")
    if "," in s and "." in s:                       # the last separator is the decimal one
        dec = "," if s.rfind(",") > s.rfind(".") else "."
        other = "." if dec == "," else ","
        if s.count(dec) > 1 or s.rfind(other) > s.rfind(dec):
            raise ValueError("ambiguous separators")
        s = s.replace(other, "").replace(dec, ".")
    else:
        for sep in (",", "."):
            if sep not in s:
                continue
            groups = s.split(sep)
            if len(groups) > 2:                     # 1.234.567 or 1,234,567: thousands separators
                if any(len(g) != 3 for g in groups[1:]):
                    raise ValueError("ambiguous separators")
                s = "".join(groups)
            elif len(groups[1]) == 3 and 1 <= len(groups[0]) <= 3 and groups[0] != "0":
                raise ValueError(f"ambiguous: is '{sep}' a thousands or a decimal separator? write the number without it or with both")
            else:
                s = groups[0] + "." + groups[1]
    out = float(s)
    return -out if negative else out


def parse_period(value: Any) -> str:
    s = str(value).translate(_DIGITS).strip()
    m = re.fullmatch(r"(\d{4})(?:[-/.](\d{1,2}))?", s)
    if not m:
        raise ValueError("period must be YYYY or YYYY-MM")
    year, month = int(m.group(1)), m.group(2)
    if not 1990 <= year <= 2100:
        raise ValueError("year out of range")
    if month is None:
        return f"{year:04d}"
    if not 1 <= int(month) <= 12:
        raise ValueError("month out of range")
    return f"{year:04d}-{int(month):02d}"


# ---------------------------------------------------------------- readers
def decode_text(content: bytes) -> str:
    if len(content) > MAX_BYTES:
        raise ImportRejected("file larger than 12 MB")
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return content.decode(enc)
        except UnicodeDecodeError:
            continue
    return content.decode("latin-1")


def read_csv(content: bytes) -> tuple[list[str], list[list[str]]]:
    text = decode_text(content)
    first = text.splitlines()[0] if text.strip() else ""
    delimiter = max((",", ";", "\t"), key=first.count)
    rows = list(csv.reader(io.StringIO(text), delimiter=delimiter))
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        raise ImportRejected("the file is empty")
    return _bounded(rows[0], rows[1:])


def read_excel(content: bytes, module: Optional[str] = None) -> tuple[list[str], list[list[Any]]]:
    if len(content) > MAX_BYTES:
        raise ImportRejected("file larger than 12 MB")
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            if sum(i.file_size for i in z.infolist()) > 150 * 1024 * 1024:
                raise ImportRejected("workbook expands to more than 150 MB")
    except zipfile.BadZipFile as exc:
        raise ImportRejected("not an .xlsx workbook") from exc
    from openpyxl import load_workbook
    try:
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)      # values only; formulas and macros are never evaluated
    except Exception as exc:                                                          # noqa: BLE001 - any parser failure is a rejected file
        raise ImportRejected(f"workbook could not be read ({type(exc).__name__})") from exc
    try:
        ws = wb[module] if module and module in wb.sheetnames else wb[wb.sheetnames[0]]
        rows = []
        for row in ws.iter_rows(values_only=True, max_row=MAX_ROWS + 2):
            if row and any(c is not None and str(c).strip() for c in row):
                rows.append(list(row))
    finally:
        wb.close()
    if not rows:
        raise ImportRejected("the sheet is empty")
    return _bounded([("" if c is None else str(c)) for c in rows[0]], rows[1:])


def _bounded(header: list, body: list) -> tuple[list, list]:
    if len(header) > MAX_COLS:
        raise ImportRejected(f"more than {MAX_COLS} columns")
    if len(body) > MAX_ROWS:
        raise ImportRejected(f"more than {MAX_ROWS} rows")
    return [str(h).strip() for h in header], body


# ---------------------------------------------------------------- normalisation
def _column_map(module: str, headers: list[str]) -> tuple[dict[int, Any], list[str]]:
    spec = {}
    for col in MODULES[module].columns:
        for key in (col.name, col.fa, *col.aliases):
            spec.setdefault(key.lower().replace(" ", "_") if key.isascii() else key, col)
            spec.setdefault(key.lower(), col)
    mapping, unknown = {}, []
    for i, h in enumerate(headers):
        col = spec.get(h.lower()) or spec.get(h.lower().replace(" ", "_")) or spec.get(h)
        if col is not None and col.name not in {c.name for c in mapping.values()}:
            mapping[i] = col
        elif h:
            unknown.append(h)
    return mapping, unknown


def _issue(row: int, column: str, code: str, message: str) -> dict:
    return {"row": row, "column": column, "code": code, "message": message}


# Columns that identify a row; two rows equal in all of them are a duplicate. None = "the whole row" (only a fully identical row is a duplicate).
_KEYS: dict = {"risk": ("period",), "kpi": ("period",), "unit_economics": ("period",), "campaign": ("period", "channel"), "journey": ("stage_order",),
               "behavior": ("cohort", "period_offset"), "governance": ("kpi_name",), "cashflow": ("period",), "voc": None, "pricing": None}


def _duplicate_key(module: str, rec: dict):
    cols = _KEYS.get(module)
    if cols is None:
        return tuple(sorted((k, str(v)) for k, v in rec.items()))
    values = tuple(rec.get(c) for c in cols)
    if any(v is None for v in values):               # an optional key column that is not filled in cannot identify a row
        return None
    return tuple(str(v).strip().lower() for v in values)


def _duplicate_message(module: str, rec: dict, first: int) -> str:
    cols = _KEYS.get(module)
    what = "the same values as" if cols is None else "the same " + " and ".join(cols) + " (" + ", ".join(str(rec.get(c)) for c in cols) + ") as"
    return f"This row has {what} row {first}. Remove or merge the duplicate before saving."


def normalize(module: str, headers: list[str], rows: list[list[Any]], defaults: Optional[dict] = None) -> dict:
    """-> {'rows': [{name: value}], 'issues': [...], 'missingColumns': [...], 'unknownColumns': [...], 'ok': bool}. Row numbers are 1-based data rows."""
    m = MODULES[module]
    mapping, unknown = _column_map(module, headers)
    present = {c.name for c in mapping.values()}
    defaults = {k: v for k, v in (defaults or {}).items() if v not in (None, "")}      # e.g. the currency of the company profile; only fills an absent or empty cell
    missing = [c.name for c in m.columns if c.required and c.name not in present and c.name not in defaults]
    for group in m.any_of:
        if not present.intersection(group):
            missing.append(" or ".join(group))
    out, issues, seen = [], [], {}
    for n, raw in enumerate(rows, start=1):
        rec: dict = {}
        for i, col in mapping.items():
            cell = raw[i] if i < len(raw) else None
            text = "" if cell is None else str(cell).strip()
            if text == "" and col.name in defaults:
                text, cell = str(defaults[col.name]), str(defaults[col.name])
            if text == "":
                rec[col.name] = None
                if col.required:
                    issues.append(_issue(n, col.name, "required_empty", f"{col.name} is empty"))
                continue
            try:
                if col.kind in ("number", "int"):
                    num = parse_number(cell)
                    if col.kind == "int" and num is not None and not float(num).is_integer():
                        raise ValueError("must be a whole number")
                    rec[col.name] = int(num) if col.kind == "int" and num is not None else num
                elif col.kind == "period":
                    rec[col.name] = parse_period(text)
                else:
                    rec[col.name] = text[:200]
            except ValueError as exc:
                rec[col.name] = None
                issues.append(_issue(n, col.name, "invalid_value", f"{col.name}: {exc} ({text[:30]!r})"))
        for name, value in defaults.items():
            if name not in present and any(c.name == name for c in m.columns):
                rec[name] = value
        if "currency" in rec and rec["currency"]:
            cur = str(rec["currency"]).upper()
            rec["currency"] = cur
            if cur not in CURRENCIES:
                issues.append(_issue(n, "currency", "invalid_value", f"currency must be one of {', '.join(CURRENCIES)}"))
        if any(v is not None for v in rec.values()):
            key = _duplicate_key(module, rec)
            if key is not None and key in seen:
                issues.append(_issue(n, ",".join(_KEYS.get(module) or ()) or "row", "duplicate_row", _duplicate_message(module, rec, seen[key])))
            elif key is not None:
                seen[key] = n
            out.append(rec)
    return {"rows": out, "issues": issues, "missingColumns": missing, "unknownColumns": unknown,
            "ok": not missing and not issues and bool(out)}


def from_csv(module: str, content: bytes, defaults: Optional[dict] = None) -> dict:
    headers, rows = read_csv(content)
    return normalize(module, headers, rows, defaults)


def from_excel(module: str, content: bytes, defaults: Optional[dict] = None) -> dict:
    headers, rows = read_excel(content, module)
    return normalize(module, headers, rows, defaults)


def from_records(module: str, records: list[dict], defaults: Optional[dict] = None) -> dict:
    """Manual form: a list of {column: value}. Unknown keys are reported, not ignored silently."""
    if len(records) > MAX_ROWS:
        raise ImportRejected(f"more than {MAX_ROWS} rows")
    headers: list[str] = []
    for rec in records:
        for k in rec:
            if k not in headers:
                headers.append(str(k))
    return normalize(module, headers, [[rec.get(h) for h in headers] for rec in records], defaults)


# ---------------------------------------------------------------- PDF (risk module only)
# label (lower case, any of these substrings on a line) -> field. First matching label wins; the first number on the line is the current year.
_PDF_LABELS: tuple = (
    ("total_assets", ("total assets", "sum eiendeler", "sum eiendeler", "summa tillgångar", "summa tillgangar", "totala tillgångar", "aktiver i alt", "vastaavaa yhteensä", "vastaavaa yhteensa")),
    ("current_assets", ("total current assets", "sum omløpsmidler", "sum omlopsmidler", "summa omsättningstillgångar", "omsætningsaktiver i alt", "vaihtuvat vastaavat yhteensä")),
    ("current_liabilities", ("total current liabilities", "sum kortsiktig gjeld", "summa kortfristiga skulder", "kortfristet gæld i alt", "lyhytaikainen vieras pääoma yhteensä")),
    ("total_equity", ("total equity", "sum egenkapital", "summa eget kapital", "egenkapital i alt", "oma pääoma yhteensä")),
    ("total_liabilities", ("total liabilities", "sum gjeld", "summa skulder", "gæld i alt", "vieras pääoma yhteensä")),
    ("retained_earnings", ("retained earnings", "opptjent egenkapital", "balanserat resultat", "overført resultat", "edellisten tilikausien voitto")),
    ("operating_income", ("operating profit", "operating income", "driftsresultat", "rörelseresultat", "liikevoitto")),
    ("revenue", ("total revenue", "sum driftsinntekter", "driftsinntekter", "nettoomsättning", "nettoomsætning", "liikevaihto")),
    ("net_income", ("net income", "profit for the year", "årsresultat", "årets resultat", "tilikauden voitto")),
    ("interest_expense", ("interest expense", "rentekostnader", "räntekostnader", "renteudgifter", "korkokulut")),
    ("cash", ("cash and cash equivalents", "bankinnskudd", "kassa og bank", "kassa och bank", "likvide beholdninger", "rahat ja pankkisaamiset")),
    ("inventory", ("inventory", "varelager", "varulager", "varebeholdninger", "vaihto-omaisuus")),
)
_GROUPED = re.compile(r"\(?-?\d{1,3}(?:[ \u00a0.,']\d{3})+(?:[.,]\d+)?\)?")
_PLAIN = re.compile(r"\(?-?\d+(?:[.,]\d+)?\)?")


def _first_number(tail: str) -> tuple[Optional[str], bool]:
    """First number after a label -> (token, ambiguous). Columns are split at two or more spaces or a tab first. When only single spaces separate
    the figures, an even run of digit groups is read as two equal columns (this year, last year): such a figure is flagged ``ambiguous`` so the
    user checks it against the source line."""
    for chunk in re.split(r"\s{2,}|\t", tail.strip()):
        chunk = chunk.strip(" :|")
        found = [m.group(0) for m in (_GROUPED.match(chunk), _PLAIN.match(chunk)) if m]
        if not found:
            continue
        token = max(found, key=len).strip()
        groups = re.split(r"[ \u00a0]", token)
        if len(groups) >= 4 and len(groups) % 2 == 0 and all(re.fullmatch(r"\d+", g) for g in groups):
            half = len(groups) // 2
            first, second = groups[:half], groups[half:]
            if not (len(second[0]) > 3 or (second[0].startswith("0") and second[0] != "0")) and len(first[0]) <= 3 and len(second[0]) <= 3 and not second[0].startswith("0"):
                return " ".join(first), True
        return token, False
    return None, False


_CURRENCY = re.compile(r"\b(" + "|".join(CURRENCIES) + r")\b")
_SCALE = (("mnok", 1e6), ("msek", 1e6), ("mdkk", 1e6), ("meur", 1e6), ("in millions", 1e6), ("i millioner", 1e6), ("miljoner", 1e6), ("miljoonaa", 1e6),
          ("tnok", 1e3), ("tsek", 1e3), ("tdkk", 1e3), ("teur", 1e3), ("in thousands", 1e3), ("i tusen", 1e3), ("tusental", 1e3), ("tuhatta", 1e3))


def extract_statement_text(text: str) -> dict:
    """Pure text -> proposal. Each proposed field keeps the exact line it came from so the user can check it."""
    fields: dict = {}
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    for field, labels in _PDF_LABELS:
        for ln in lines:
            low = ln.lower()
            hit = next((lab for lab in labels if lab in low), None)
            if not hit:
                continue
            tail = ln[low.index(hit) + len(hit):]
            token, ambiguous = _first_number(tail)
            if not token:
                continue
            try:
                value = parse_number(token)
            except ValueError:
                continue
            if value is not None:
                fields[field] = {"value": value, "line": ln[:200], "label": hit, **({"ambiguous": True} if ambiguous else {})}
                break
    low_all = text.lower()
    scale = next((f for key, f in _SCALE if key in low_all), 1.0)
    if scale != 1.0:
        for item in fields.values():
            item["value"] = item["value"] * scale
    cur = _CURRENCY.search(text)
    return {"fields": fields, "currency": cur.group(1) if cur else None, "scale": scale}


def extract_pdf(content: bytes) -> dict:
    """PDF bytes -> proposal for the ``risk`` module. Text layer first, then OCR if the server has it. ``confirmationRequired`` is always true."""
    from ..accounting import docextract, ocr
    notes: list[str] = []
    if len(content) > MAX_BYTES or not content.startswith(b"%PDF"):
        raise ImportRejected("not a PDF or larger than 12 MB")
    try:
        text = docextract.pdf_text(content)
    except ValueError as exc:
        raise ImportRejected(str(exc)) from exc
    except Exception as exc:                                                    # noqa: BLE001 - a damaged, truncated or encrypted PDF is the customer's file, not a server fault
        raise ImportRejected("This PDF could not be read (it may be damaged, truncated or password-protected). Export it again or use Excel/CSV or manual entry.") from exc
    method = "text-layer"
    if len(text.strip()) < 40:
        method, text = "ocr", ""
        try:
            for img in docextract.pdf_page_images(content):
                text += "\n" + ocr.ocr_image(img)["text"]
            notes.append("read by OCR: low confidence, check every figure")
        except (ocr.OcrUnavailable, ocr.ImageRejected) as exc:
            notes.append(f"no text layer and OCR is not usable: {exc}")
        except Exception as exc:                                                # noqa: BLE001
            raise ImportRejected("This PDF could not be read (it may be damaged or protected). Export it again or use Excel/CSV or manual entry.") from exc
    found = extract_statement_text(text)
    required = [c.name for c in MODULES["risk"].columns if c.required and c.name not in ("period", "currency")]
    return {"module": "risk", "method": method, "currency": found["currency"], "scale": found["scale"], "fields": found["fields"],
            "stillMissing": [n for n in required if n not in found["fields"]], "notes": notes, "confirmationRequired": True,
            "message": "These figures were read from the document by fixed rules. Check each against the document, correct them and confirm; nothing is calculated before you confirm."}
