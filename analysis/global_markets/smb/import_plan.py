"""Central data import: one workbook (up to nine sheets), one CSV or one PDF -> a per-module *plan* that the app shows before anything is saved.

``build_plan`` is pure (bytes in, plan out; no store access except the read-only ``existing`` lookup passed in). ``commit`` saves only what the caller
approved, never replaces existing data without an explicit ``replace`` entry, and never saves rows that failed validation. Rules, not guesses: a sheet
whose module cannot be identified with a clear margin is reported as unmatched. No network, no LLM, nothing is written to disk.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import io
import re
import zipfile
from typing import Any, Callable, Optional

from . import importer
from .fields import CURRENCIES, MODULES, ORDER

MAX_SHEETS = 30
HEADER_SCAN_ROWS = 8
SCORE_MIN = 0.6
SCORE_MARGIN = 0.12
REPLACE_REASON = "existing data \u2013 replace not approved"

# sheet name (lower case, separators -> space) -> module. English and Norwegian words people really use.
_NAMES: dict[str, tuple] = {
    "kpi": ("kpi", "kpis", "kpi data", "nøkkeltall", "nokkeltall", "key figures", "key performance indicators", "resultater", "omsetning"),
    "risk": ("risk", "financial health", "financialhealth", "finansiell helse", "regnskap", "årsregnskap", "arsregnskap", "accounts", "annual accounts",
             "balanse", "balance sheet", "financial statements", "financials", "finans", "altman"),
    "pricing": ("pricing", "prising", "priser", "prices", "pris", "price", "prissetting", "produkter", "products"),
    "unit_economics": ("unit economics", "unit economy", "enhetsøkonomi", "enhetsokonomi", "unit", "ue", "cac ltv", "lønnsomhet per kunde"),
    "campaign": ("campaign", "campaigns", "kampanje", "kampanjer", "annonser", "ads", "advertising", "marketing", "markedsføring", "markedsforing"),
    "governance": ("governance", "styring", "kpi register", "kpi register", "kpi styring", "målstyring", "malstyring", "objectives", "mål", "okr"),
    "journey": ("customer journey", "journey", "kundereise", "kundereisen", "funnel", "salgstrakt"),
    "voc": ("voice of customer", "voc", "kundetilbakemeldinger", "tilbakemeldinger", "kundefeedback", "feedback", "customer feedback", "nps", "kundeundersøkelse"),
    "cashflow": ("cash flow", "cashflow", "cash flows", "kontantstrøm", "kontantstrom", "kontantstrømoppstilling", "likviditet", "likviditetsbudsjett", "likviditetsoversikt",
                 "kassaflöde", "kassaflode", "likviditetsanalys", "pengestrøm", "pengestrom", "liquidity", "cash position", "liquidity budget", "kassebeholdning"),
    "behavior": ("customer behaviour", "customer behavior", "behaviour", "behavior", "kundeatferd", "kundeadferd", "kundeadferd", "kohort", "kohorter",
                 "cohort", "cohorts", "retention", "kunder", "customers", "kundeadferd"),
}
_NAME_INDEX: dict[str, str] = {}
for _m, _names in _NAMES.items():
    for _n in _names:
        _NAME_INDEX.setdefault(_n, _m)
for _m in ORDER:
    _NAME_INDEX.setdefault(_m.replace("_", " "), _m)
    _NAME_INDEX.setdefault(MODULES[_m].en.lower().split(" (")[0], _m)

_INFO_SHEETS = {"readme", "read me", "info", "about", "instructions", "instruksjoner", "veiledning", "les meg", "lesmeg", "guide", "columns", "kolonner",
                "notes", "notater", "metadata", "cover", "forside", "innhold", "contents", "help", "hjelp"}
_CUR_HEADERS = {"currency", "valuta", "ccy", "currency code", "valutakode", "valuutta"}
_FORMULA_START = ("=",)


class PlanError(ValueError):
    """The file cannot be used at all; the message is shown to the user (HTTP 422)."""


# ------------------------------------------------------------------ helpers
def _norm_name(name: str) -> str:
    s = re.sub(r"[_\-&/.]+", " ", str(name).lower())
    return re.sub(r"\s+", " ", s).strip()


def _module_from_name(name: str) -> Optional[str]:
    n = _norm_name(name)
    hit = _NAME_INDEX.get(n)
    if hit:
        return hit
    stripped = re.sub(r"\s*\(?\d+\)?$", "", n).strip()           # "kpi (2)", "kampanje 2"
    return _NAME_INDEX.get(stripped) if stripped != n else None


def _text(cell: Any) -> str:
    return "" if cell is None else str(cell).strip()


def _score(module: str, headers: list[str]) -> tuple[float, int]:
    mapping, _ = importer._column_map(module, headers)
    m = MODULES[module]
    matched = {c.name for c in mapping.values()}
    req = [c.name for c in m.columns if c.required and c.name != "currency"]
    groups = list(m.any_of)
    need = len(req) + len(groups)
    have = len(set(req) & matched) + sum(1 for g in groups if matched & set(g))
    nonempty = sum(1 for h in headers if h)
    if not nonempty or not need:
        return 0.0, len(mapping)
    return round(0.7 * have / need + 0.3 * len(mapping) / nonempty, 4), len(mapping)


def detect_module(headers: list[str]) -> tuple[Optional[str], float, str]:
    """-> (module or None, best score, reason). Needs a clear score and a margin to the runner-up; a tie is never guessed."""
    scores = sorted(((*_score(m, headers), m) for m in ORDER), reverse=True)
    (best, count, mod), second = scores[0], scores[1]
    if best < SCORE_MIN or count < 2:
        return None, best, "the column names do not match any module clearly"
    if best - second[0] < SCORE_MARGIN:
        return None, best, f"the column names fit several modules equally well ({mod}, {second[2]})"
    return mod, best, ""


def _pick_header(rows: list[list]) -> tuple[int, list[str]]:
    """First rows may hold a title; the header is the row (among the first few) that matches module columns best."""
    best_i, best_s = 0, -1.0
    for i, raw in enumerate(rows[:HEADER_SCAN_ROWS]):
        hdr = [_text(c) for c in raw]
        s = max(_score(m, hdr)[0] for m in ORDER) if any(hdr) else 0.0
        if s > best_s + 1e-9:
            best_i, best_s = i, s
    return best_i, [_text(c) for c in rows[best_i]]


# ------------------------------------------------------------------ reading
def _check_zip(content: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            infos = z.infolist()
            names = {i.filename for i in infos}
            if "xl/workbook.xml" not in names:
                raise PlanError("this is not an Excel workbook (.xlsx)")
            if sum(i.file_size for i in infos) > 150 * 1024 * 1024 or any(i.file_size > 80 * 1024 * 1024 for i in infos):
                raise PlanError("the workbook expands to more than 150 MB and was refused")
            if any(i.compress_size and i.file_size > 20 * 1024 * 1024 and i.file_size / i.compress_size > 200 for i in infos):
                raise PlanError("the workbook has an implausible compression ratio and was refused")
    except zipfile.BadZipFile as exc:
        raise PlanError("the file is not a valid .xlsx workbook (it may be corrupt)") from exc


def read_workbook(content: bytes) -> list[dict]:
    """-> [{'sheet', 'rows'|None, 'error'|None}] in workbook order. Values only: formulas, macros and external links are never evaluated or followed."""
    if len(content) > importer.MAX_BYTES:
        raise PlanError("file larger than 12 MB")
    _check_zip(content)
    from openpyxl import load_workbook
    try:
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:                                                       # noqa: BLE001 - any parser failure is a rejected file
        raise PlanError(f"the workbook could not be read ({type(exc).__name__}); it may be corrupt or password protected") from exc
    out = []
    try:
        for name in wb.sheetnames[:MAX_SHEETS]:
            try:
                ws = wb[name]
                rows = []
                for row in ws.iter_rows(values_only=True, max_row=importer.MAX_ROWS + HEADER_SCAN_ROWS + 2, max_col=importer.MAX_COLS + 1):
                    if row and any(c is not None and str(c).strip() for c in row):
                        rows.append(list(row))
                out.append({"sheet": name, "rows": rows, "error": None})
            except Exception as exc:                                               # noqa: BLE001
                out.append({"sheet": name, "rows": None, "error": f"sheet could not be read ({type(exc).__name__})"})
        extra = max(0, len(wb.sheetnames) - MAX_SHEETS)
    finally:
        wb.close()
    if not out:
        raise PlanError("the workbook has no sheets")
    out[0]["_extra"] = extra
    return out


def _workbook_currency(sheets: list[dict]) -> Optional[str]:
    """A currency stated once for the whole workbook, e.g. a README row 'Currency | NOK'."""
    for sh in sheets:
        if _norm_name(sh["sheet"]) not in _INFO_SHEETS or not sh.get("rows"):
            continue
        for raw in sh["rows"][:60]:
            cells = [_text(c) for c in raw]
            for i, c in enumerate(cells[:-1]):
                if _norm_name(c).rstrip(":") in _CUR_HEADERS and cells[i + 1].upper() in CURRENCIES:
                    return cells[i + 1].upper()
    return None


def _convert_periods(module: str, headers: list[str], rows: list[list]) -> list[list]:
    """Excel dates / whole-number floats in a period column become 'YYYY-MM' / 'YYYY' before the normal validation (which stays unchanged)."""
    mapping, _ = importer._column_map(module, headers)
    idx = [i for i, c in mapping.items() if c.kind == "period"]
    if not idx:
        return rows
    out = []
    for raw in rows:
        raw = list(raw)
        for i in idx:
            if i >= len(raw):
                continue
            v = raw[i]
            if isinstance(v, (_dt.datetime, _dt.date)):
                raw[i] = f"{v.year:04d}-{v.month:02d}"
            elif isinstance(v, float) and v.is_integer():
                raw[i] = str(int(v))
        out.append(raw)
    return out


# ------------------------------------------------------------------ one module
def _periods_of(rows: list[dict]) -> list[str]:
    return sorted({str(r["period"]) for r in rows if r.get("period")})


def _entry(module: str, sheet: Optional[str], headers: list[str], rows: list[list], *, detected_by: str, score: Optional[float], profile_cur: Optional[str],
           sheet_cur: Optional[str], existing: Optional[dict], hdr_note: Optional[str] = None) -> dict:
    m = MODULES[module]
    rows = _convert_periods(module, headers, rows)
    mapping, _ = importer._column_map(module, headers)
    # sheet level currency from an extra currency column that is not part of the module's own columns
    extra_cur: set[str] = set()
    cur_idx = [i for i, h in enumerate(headers) if h.strip().lower() in _CUR_HEADERS and i not in mapping]
    for raw in rows:
        for i in cur_idx:
            v = _text(raw[i]).upper() if i < len(raw) else ""
            if v:
                extra_cur.add(v)
    declared = sorted(extra_cur) if extra_cur else ([sheet_cur] if sheet_cur else [])
    defaults = {}
    if module == "risk":
        fallback = declared[0] if len(declared) == 1 else profile_cur
        defaults = {"currency": fallback} if fallback else {}
    res = importer.normalize(module, headers, rows, defaults or None)
    out_rows = res["rows"]
    keep_all = bool(defaults)                                         # a default fills empty cells, so normalize keeps every row
    kept = [n for n, raw in enumerate(rows, 1) if keep_all or any(i < len(raw) and _text(raw[i]) for i in mapping)]
    if len(kept) != len(out_rows):
        kept = list(range(1, len(out_rows) + 1))
    row_no = dict(enumerate(kept))                                   # index in out_rows -> data row number
    issues = list(res["issues"])
    text_cols = {c.name for c in m.columns if c.kind == "text"}
    for k, rec in enumerate(out_rows):                               # formula-looking text is not accepted into stored data
        for name in text_cols:
            v = rec.get(name)
            if isinstance(v, str) and v.startswith(_FORMULA_START):
                issues.append(importer._issue(row_no[k], name, "invalid_value", f"{name}: text starting with '=' is not accepted (formulas are never evaluated)"))
                rec[name] = None
    bad_rows = {i["row"] for i in issues}
    valid = [rec for k, rec in enumerate(out_rows) if row_no[k] not in bad_rows]

    missing: list[dict] = [{"field": f, "rows": "all", "note": "column not found in the sheet"} for f in res["missingColumns"]]
    by_col: dict[str, list[int]] = {}
    for i in issues:
        if i["code"] == "required_empty":
            by_col.setdefault(i["column"], []).append(i["row"])
    missing += [{"field": f, "rows": sorted(set(r))[:50], "note": "required value is empty"} for f, r in by_col.items()]
    invalid = [{"row": i["row"], "column": i["column"], "message": i["message"]} for i in issues if i["code"] == "invalid_value"][:100]

    groups: dict = {}
    for k, rec in enumerate(out_rows):
        key = importer._duplicate_key(module, rec)
        if key is not None:
            groups.setdefault(key, []).append(row_no[k])
    keyed = importer._KEYS.get(module)
    duplicates = []
    for key, nums in groups.items():
        if len(nums) > 1:
            label = " / ".join(str(x) for x in key) if keyed else "identical rows"
            duplicates.append({"key": label, "period": (key[0] if keyed and keyed[0] == "period" else None), "rows": nums})
    periods = _periods_of(valid)

    cur_set = set(declared)
    if module == "risk":                                              # the module's own currency column, as written in the file (not the filled default)
        cur_set = {_text(raw[i]).upper() for raw in rows for i, c in mapping.items() if c.name == "currency" and i < len(raw) and _text(raw[i])} or cur_set
    cur_set = {c for c in cur_set if c in CURRENCIES}
    detected = next(iter(cur_set)) if len(cur_set) == 1 else None
    mixed = len(cur_set) > 1
    mismatch = bool(profile_cur) and (mixed or (detected is not None and detected != profile_cur))
    notes: list[str] = []
    if hdr_note:
        notes.append(hdr_note)
    if mixed:
        notes.append("several currencies in one sheet: " + ", ".join(sorted(cur_set)) + "; one company has one currency")
    elif mismatch:
        notes.append(f"the sheet is in {detected} but the company currency is {profile_cur}; figures are never relabelled. Change the company currency or fix the file")
    elif detected is None:
        notes.append(f"no currency in the sheet: the company currency {profile_cur or '(not set)'} is used")
    if len(valid) < m.min_rows and valid:
        notes.append(f"this module needs at least {m.min_rows} rows for a full result")

    if not rows:
        status = "empty"
    elif res["missingColumns"] or not valid:
        status = "invalid"
    elif issues or mismatch:
        status = "partial"
    else:
        status = "ready"

    ex = {"exists": False, "existingRows": 0, "existingPeriods": [], "overlapPeriods": [], "source": None}
    if existing:
        ex_periods = _periods_of(existing.get("rows") or [])
        ex = {"exists": True, "existingRows": len(existing.get("rows") or []), "existingPeriods": ex_periods,
              "overlapPeriods": sorted(set(ex_periods) & set(periods)), "source": existing.get("source"), "savedAt": existing.get("savedAt")}
    return {
        "module": module, "title": m.en, "sheet": sheet, "detectedBy": detected_by, "score": score, "status": status,
        "recordCount": len(out_rows), "validCount": len(valid), "droppedIfPartial": len(out_rows) - len(valid) if status == "partial" else 0,
        "periods": periods, "periodRange": [periods[0], periods[-1]] if periods else None,
        "currency": {"detected": detected, "mixed": sorted(cur_set) if mixed else None, "profile": profile_cur, "match": None if detected is None and not mixed else not mismatch},
        "currencyMismatch": mismatch, "columns": [{"header": headers[i], "field": c.name} for i, c in sorted(mapping.items())],
        "missing": missing, "invalid": invalid, "duplicates": duplicates, "willReplace": ex, "unmatchedColumns": res["unknownColumns"], "notes": notes,
        "_valid": valid, "_all": out_rows,
    }


def _strip(entry: dict) -> dict:
    return {k: v for k, v in entry.items() if not k.startswith("_")}


# ------------------------------------------------------------------ PDF
def _pdf_plan(content: bytes, profile_cur: Optional[str]) -> dict:
    from ..accounting import docextract
    if len(content) > importer.MAX_BYTES or not content.startswith(b"%PDF"):
        raise PlanError("not a PDF or larger than 12 MB")
    try:
        text = docextract.pdf_text(content)
    except ValueError as exc:
        raise PlanError(f"the PDF could not be read: {exc}") from exc
    except Exception as exc:                                                         # noqa: BLE001
        raise PlanError(f"the PDF could not be read ({type(exc).__name__})") from exc
    if len(text.strip()) < 40:
        raise PlanError("no text layer \u2013 cannot extract. This PDF looks scanned (an image). BIAP does not guess figures from images: enter the figures by hand or import an Excel/CSV file")
    found = importer.extract_statement_text(text)
    fields_out, row = [], {"period": None, "currency": found["currency"]}
    labels = [f for f, _ in importer._PDF_LABELS]
    for name in labels:
        hit = found["fields"].get(name)
        fields_out.append({"field": name, "found": bool(hit), "value": hit["value"] if hit else None, "source": hit["line"] if hit else None,
                           **({"ambiguous": True} if hit and hit.get("ambiguous") else {})})
        if hit:
            row[name] = hit["value"]
    required = [c.name for c in MODULES["risk"].columns if c.required and c.name not in ("period", "currency")]
    warnings = []
    if found["currency"] and profile_cur and found["currency"] != profile_cur:
        warnings.append(f"the PDF states {found['currency']} but the company currency is {profile_cur}")
    if any(f.get("ambiguous") for f in fields_out):
        warnings.append("some figures could be read in more than one way (flagged ambiguous): check them against the document line shown")
    warnings.append("the reporting year was not read from the document: enter it before saving")
    return {"kind": "pdf", "currency": {"detected": found["currency"], "profile": profile_cur, "match": None if not found["currency"] or not profile_cur else found["currency"] == profile_cur},
            "modules": [], "unmatchedSheets": [], "warnings": warnings, "canImportAll": False,
            "extracted": {"module": "risk", "method": "text-layer", "scale": found["scale"], "rows": [row], "fields": fields_out,
                          "stillMissing": [n for n in required if n not in found["fields"]], "requiresConfirmation": True,
                          "message": "These figures were read from the document by fixed rules. Missing figures are shown as not found, never as zero. Check, complete and confirm before saving."}}


# ------------------------------------------------------------------ plan
def sniff(filename: str, content: bytes) -> str:
    name = (filename or "").lower()
    if content.startswith(b"%PDF"):
        return "pdf"
    if content.startswith(b"PK\x03\x04"):
        return "xlsx"
    if name.endswith((".csv", ".txt", ".tsv")):
        return "csv"
    raise PlanError("unsupported file: send an .xlsx workbook, a .csv file or a text-based PDF")


def build_plan(filename: str, content: bytes, *, profile_cur: Optional[str], existing: Callable[[str], Optional[dict]], module: Optional[str] = None,
               rows_override: Optional[dict] = None) -> dict:
    """The whole preview. ``existing(module)`` returns the stored dataset (or None). ``rows_override`` replaces the parsed rows of a module with edited ones."""
    if module is not None and module not in MODULES:
        raise PlanError("unknown module")
    if not content:
        raise PlanError("the file is empty")
    if len(content) > importer.MAX_BYTES:
        raise PlanError("file larger than 12 MB")
    kind = sniff(filename, content)
    digest = hashlib.sha256(content).hexdigest()
    if kind == "pdf":
        plan = _pdf_plan(content, profile_cur)
        plan["fileSha256"] = digest
        if rows_override and "risk" in rows_override:
            ov = _override_entry("risk", rows_override["risk"], profile_cur, existing("risk"))
            plan["modules"], plan["_entries"] = [_strip(ov)], [ov]
        return plan

    warnings: list[str] = []
    unmatched: list[dict] = []
    ignored: list[dict] = []
    entries: list[dict] = []
    if kind == "csv":
        try:
            headers, rows = importer.read_csv(content)
        except importer.ImportRejected as exc:
            raise PlanError(str(exc)) from exc
        stem = re.sub(r"\.[a-z]+$", "", (filename or "").rsplit("/", 1)[-1], flags=re.I)
        mod, why, by, sc = module, "", "request", None
        if not mod:
            mod, sc, why = detect_module(headers)
            by = "headers"
            if not mod:
                by_name = _module_from_name(stem)
                if by_name:
                    mod, by = by_name, "filename"
        if not mod:
            unmatched.append({"sheet": filename, "reason": why or "module could not be identified; choose the module"})
        else:
            entries.append(_entry(mod, None, headers, rows, detected_by=by, score=sc, profile_cur=profile_cur, sheet_cur=None, existing=existing(mod)))
    else:
        sheets = read_workbook(content)
        if sheets[0].get("_extra"):
            warnings.append(f"only the first {MAX_SHEETS} sheets were read ({sheets[0]['_extra']} more ignored)")
        wb_cur = _workbook_currency(sheets)
        by_module: dict[str, list[dict]] = {}
        for sh in sheets:
            name = sh["sheet"]
            if sh["error"]:
                unmatched.append({"sheet": name, "reason": sh["error"]})
                continue
            by_name = _module_from_name(name)
            if not by_name and _norm_name(name) in _INFO_SHEETS:
                ignored.append({"sheet": name, "reason": "information sheet (README / column guide): ignored"})
                continue
            if not sh["rows"]:
                if by_name:
                    entries.append(_entry(by_name, name, [], [], detected_by="name", score=None, profile_cur=profile_cur, sheet_cur=wb_cur, existing=existing(by_name)))
                    by_module.setdefault(by_name, []).append(entries[-1])
                else:
                    unmatched.append({"sheet": name, "reason": "sheet is empty"})
                continue
            hi, headers = _pick_header(sh["rows"])
            body = sh["rows"][hi + 1:]
            if len(body) > importer.MAX_ROWS:
                unmatched.append({"sheet": name, "reason": f"more than {importer.MAX_ROWS} rows"})
                continue
            if len([h for h in headers if h]) > importer.MAX_COLS:
                unmatched.append({"sheet": name, "reason": f"more than {importer.MAX_COLS} columns"})
                continue
            mod, sc, why, by = by_name, None, "", "name"
            if not mod:
                mod, sc, why = detect_module(headers)
                by = "headers"
            if not mod:
                unmatched.append({"sheet": name, "reason": why})
                continue
            note = f"{hi} line(s) above the column names were skipped" if hi else None
            e = _entry(mod, name, headers, body, detected_by=by, score=sc if sc is not None else _score(mod, headers)[0], profile_cur=profile_cur,
                       sheet_cur=wb_cur, existing=existing(mod), hdr_note=note)
            entries.append(e)
            by_module.setdefault(mod, []).append(e)
        for mod, group in by_module.items():
            if len(group) > 1:
                names = ", ".join(repr(g["sheet"]) for g in group)
                warnings.append(f"module {mod} was found in several sheets ({names}); sheets are never merged silently. Keep one sheet and import again")
                for g in group:
                    g["status"] = "invalid" if g["status"] != "empty" else "empty"
                    g["conflict"] = True
                    g["notes"].append(f"module found in several sheets ({names}): not saved")
        if module:
            if not any(e["module"] == module for e in entries):
                warnings.append(f"no sheet for module {module} was found in the workbook")
            entries = [e for e in entries if e["module"] == module]

    if rows_override:
        for mod, rows in rows_override.items():
            if mod not in MODULES:
                continue
            ov = _override_entry(mod, rows, profile_cur, existing(mod), kind_hint=kind)
            entries = [e for e in entries if e["module"] != mod] + [ov]

    ordered = sorted(entries, key=lambda e: (ORDER.index(e["module"]), e.get("sheet") or ""))
    detected = {e["currency"]["detected"] for e in ordered if e["currency"]["detected"]}
    mism = [e["module"] for e in ordered if e["currencyMismatch"]]
    if mism:
        warnings.append("currency mismatch in: " + ", ".join(mism) + f" (company currency {profile_cur}). These modules are not saved and nothing is relabelled")
    if any(e["currency"]["detected"] is None and not e["currency"]["mixed"] for e in ordered):
        warnings.append(f"no currency found in some sheets: the company currency {profile_cur or '(not set)'} is used")
    if ignored:
        warnings.append("ignored information sheets: " + ", ".join(i["sheet"] for i in ignored))
    ready = [e["module"] for e in ordered if e["status"] == "ready"]
    return {"kind": kind, "fileSha256": digest,
            "currency": {"detected": next(iter(detected)) if len(detected) == 1 else None, "detectedAll": sorted(detected), "profile": profile_cur,
                         "match": None if not detected else (not mism)},
            "modules": [_strip(e) for e in ordered], "unmatchedSheets": unmatched, "ignoredSheets": ignored, "warnings": warnings,
            "readyModules": ready, "canImportAll": bool(ready), "_entries": ordered}


def _override_entry(module: str, rows: list, profile_cur: Optional[str], existing: Optional[dict], kind_hint: str = "pdf") -> dict:
    headers: list[str] = []
    for rec in rows:
        for k in rec:
            if k not in headers:
                headers.append(str(k))
    table = [[rec.get(h) for h in headers] for rec in rows]
    e = _entry(module, None, headers, table, detected_by="confirmed rows", score=None, profile_cur=profile_cur, sheet_cur=None, existing=existing)
    e["edited"] = True
    return e


# ------------------------------------------------------------------ commit
def commit(plan: dict, *, approve: list[str], replace: list[str], kind: str, profile_cur: Optional[str],
           save: Callable[[str, list[dict], str, dict], None], note_history: Optional[Callable[[str, str], None]] = None) -> dict:
    """Applies the approvals to a freshly built plan. ``save(module, rows, source, extra)`` is the store call (atomic per module)."""
    entries = {}
    for e in plan.get("_entries", []):
        entries.setdefault(e["module"], []).append(e)
    wanted = list(dict.fromkeys(approve))
    if "all" in wanted:
        wanted = [m for m in ORDER if any(e["status"] == "ready" for e in entries.get(m, []))]
    saved, skipped = [], []
    for mod in wanted:
        if mod not in MODULES:
            skipped.append({"module": mod, "reason": "unknown module"})
            continue
        group = entries.get(mod) or []
        if not group:
            skipped.append({"module": mod, "reason": "module not found in the file"})
            continue
        if len(group) > 1 or group[0].get("conflict"):
            skipped.append({"module": mod, "reason": "module found in several sheets; keep one sheet"})
            continue
        e = group[0]
        if e["status"] in ("invalid", "empty"):
            first = (e["missing"] or e["invalid"] or [{"note": "no valid rows"}])[0]
            why = first.get("message") or (f"missing {first['field']}" if "field" in first else first.get("note"))
            skipped.append({"module": mod, "reason": f"{e['status']}: {why}"})
            continue
        if e["currencyMismatch"]:
            skipped.append({"module": mod, "reason": "currency mismatch \u2013 " + (e["notes"][0] if e["notes"] else "file currency differs from the company currency")})
            continue
        has = e["willReplace"]["exists"]
        if has and mod not in replace:
            skipped.append({"module": mod, "reason": REPLACE_REASON})
            continue
        rows = e["_valid"]
        cur = e["currency"]["detected"] or profile_cur
        try:
            save(mod, rows, kind, {"currency": cur} if cur else {})
        except Exception as exc:                                                       # noqa: BLE001 - reported, the other modules are independent
            skipped.append({"module": mod, "reason": f"could not be saved ({type(exc).__name__}); nothing of this module was changed"})
            continue
        dropped = e["recordCount"] - len(rows)
        saved.append({"module": mod, "rowCount": len(rows), "replaced": has, "source": kind, "partial": dropped > 0, "droppedRows": dropped})
        if note_history:
            try:
                note_history(mod, f"import {kind}: {len(rows)} rows" + (" (replaced existing data)" if has else "") + (f", {dropped} invalid rows not saved" if dropped else ""))
            except Exception:                                                          # noqa: BLE001 - history is best effort
                pass
    return {"saved": saved, "skipped": skipped,
            "message": (f"{len(saved)} module(s) saved, {len(skipped)} skipped. Every module is saved on its own; a skipped module was not changed."
                        if wanted else "Nothing was approved, so nothing was saved.")}
