"""Central import: one workbook with nine sheets, CSV and PDF, preview -> approve -> commit, through the real routes."""
import base64
import csv
import io
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from global_markets.smb import store as st, templates
from global_markets.smb.fields import MODULES, ORDER
from test_smb_core import STATEMENT, _pdf

B = "/global/smb"
A = {"Authorization": "Bearer imp-a"}
OTHER = {"Authorization": "Bearer imp-b"}
DEMO = Path(__file__).resolve().parents[1] / "global_markets" / "smb" / "demo"
ROOT = Path(__file__).resolve().parents[2]
SAMPLE_PDF = ROOT / "docs" / "smb" / "samples" / "sample_accounts_2025.pdf"
SCANNED = Path(__file__).parent / "fixtures" / "accounting" / "scanned-INV-5301.pdf"


def b64(b):
    return base64.b64encode(b).decode()


def _num(v):
    try:
        f = float(v)
        return int(f) if f.is_integer() else f
    except ValueError:
        return v


def demo_rows(module):
    with open(DEMO / f"{module}.csv", encoding="utf-8", newline="") as fh:
        r = list(csv.reader(fh))
    return r[0], r[1:]


def workbook(sheets=None, rename=None, mutate=None) -> bytes:
    """Nine sheets from the repo demo CSVs (template layout, header = field names). ``rename`` maps module -> sheet title; ``mutate`` edits (header, rows)."""
    wb = Workbook()
    wb.remove(wb.active)
    for m in sheets or ORDER:
        head, rows = demo_rows(m)
        rows = [[_num(c) for c in r] for r in rows]
        if mutate and m in mutate:
            head, rows = mutate[m](head, rows)
        ws = wb.create_sheet((rename or {}).get(m, m)[:31])
        ws.append(head)
        for r in rows:
            ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.fixture()
def client(monkeypatch, tmp_path):
    k = tmp_path / "master.key"
    k.write_text(st.generate_key_text())
    os.chmod(k, 0o600)
    monkeypatch.setenv("BIAP_GLOBAL_DATA_DIR", str(tmp_path / "gdata"))
    monkeypatch.setenv("SMB_MODULES_ENABLED", "1")
    monkeypatch.setenv(st.KEY_ENV, str(k))
    monkeypatch.delenv("BIAP_AUTH_JWT_SECRET", raising=False)
    from global_api_server import app
    c = TestClient(app)
    c.put(f"{B}/profile", headers=A, json={"currency": "NOK"})
    return c


def preview(client, content, name="data.xlsx", headers=A, **extra):
    return client.post(f"{B}/import/preview", headers=headers, json={"filename": name, "contentBase64": b64(content), **extra})


def commit(client, content, name="data.xlsx", headers=A, **extra):
    return client.post(f"{B}/import/commit", headers=headers, json={"filename": name, "contentBase64": b64(content), **extra})


def mods(resp):
    return {m["module"]: m for m in resp.json()["modules"]}


# ------------------------------------------------------------------ nine sheets
def test_full_workbook_previews_nine_ready_modules_and_saves_nothing(client):
    r = preview(client, workbook())
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["kind"] == "xlsx" and set(mods(r)) == set(ORDER) and j["unmatchedSheets"] == []
    for m, e in mods(r).items():
        assert e["status"] == "ready" and e["validCount"] == e["recordCount"] > 0, (m, e)
        assert e["willReplace"]["exists"] is False and e["detectedBy"] == "name"
    assert mods(r)["kpi"]["periods"][0] == "2026-01" and mods(r)["kpi"]["periodRange"][0] == "2026-01"
    assert j["canImportAll"] is True and j["currency"]["profile"] == "NOK"
    assert client.get(f"{B}/datasets", headers=A).json()["datasets"] == {}          # preview stores nothing


def test_commit_all_saves_nine_modules_with_source_and_currency(client):
    r = commit(client, workbook(), approve=["all"])
    assert r.status_code == 200, r.text
    assert sorted(s["module"] for s in r.json()["saved"]) == sorted(ORDER) and r.json()["skipped"] == []
    ds = client.get(f"{B}/datasets", headers=A).json()["datasets"]
    assert set(ds) == set(ORDER) and all(d["source"] == "xlsx" and d["confirmed"] for d in ds.values())
    assert client.get(f"{B}/datasets/risk", headers=A).json()["currency"] == "NOK"
    assert client.post(f"{B}/compute/kpi", headers=A).json().get("available") is not False


def test_norwegian_sheet_names_and_shuffled_columns(client):
    names = {"kpi": "Nøkkeltall", "risk": "Regnskap", "pricing": "Prising", "campaign": "Kampanje", "behavior": "Kunder", "journey": "Kundereise", "voc": "Tilbakemeldinger"}
    rev = {m: (lambda h, r: (h[::-1], [x[::-1] for x in r])) for m in ORDER}
    r = preview(client, workbook(rename=names, mutate=rev))
    assert set(mods(r)) == set(ORDER)
    assert all(e["status"] == "ready" for e in mods(r).values())
    assert mods(r)["risk"]["sheet"] == "Regnskap" and mods(r)["behavior"]["sheet"] == "Kunder"


def test_sheets_identified_by_headers_when_names_are_meaningless(client):
    r = preview(client, workbook(rename={m: f"Ark{i}" for i, m in enumerate(ORDER, 1)}))
    got = mods(r)
    assert set(got) == set(ORDER), (r.json()["unmatchedSheets"], list(got))
    assert all(e["detectedBy"] == "headers" and e["status"] == "ready" for e in got.values())


def test_unknown_sheet_and_empty_sheet_are_listed_not_guessed(client):
    wb = load_workbook(io.BytesIO(workbook(["kpi"])))
    ws = wb.create_sheet("Stuff"); ws.append(["foo", "bar"]); ws.append([1, 2])
    wb.create_sheet("Blank")
    ws = wb.create_sheet("README"); ws.append(["Currency", "NOK"]); ws.append(["Notes about this file"])
    buf = io.BytesIO(); wb.save(buf)
    j = preview(client, buf.getvalue()).json()
    assert [m["module"] for m in j["modules"]] == ["kpi"]
    assert {u["sheet"] for u in j["unmatchedSheets"]} == {"Stuff", "Blank"}
    assert j["ignoredSheets"][0]["sheet"] == "README"


def test_missing_required_column_text_in_number_and_duplicate_periods(client):
    def drop_score(h, r):
        i = h.index("score")
        return [x for k, x in enumerate(h) if k != i], [[x for k, x in enumerate(row) if k != i] for row in r]

    def damage(h, r):
        r = [list(x) for x in r]
        r[1][h.index("revenue")] = "abc"
        r[2][0] = r[0][0]                                        # same period twice
        return h, r
    book = workbook(mutate={"voc": drop_score, "kpi": damage})
    r = preview(client, book)
    voc, kpi = mods(r)["voc"], mods(r)["kpi"]
    assert voc["status"] == "invalid" and voc["missing"][0]["field"] == "score" and voc["missing"][0]["rows"] == "all"
    assert kpi["status"] == "partial" and kpi["validCount"] == kpi["recordCount"] - 2 and kpi["droppedIfPartial"] == 2
    assert any(i["column"] == "revenue" and i["row"] == 2 for i in kpi["invalid"])
    assert kpi["duplicates"] and kpi["duplicates"][0]["period"] == "2026-01" and kpi["duplicates"][0]["rows"] == [1, 3]
    assert r.json()["canImportAll"] is True                        # the other modules are still ready
    c = commit(client, book, approve=["voc", "kpi", "pricing"]).json()
    assert [s["module"] for s in c["saved"]] == ["kpi", "pricing"]
    assert c["saved"][0]["partial"] is True and c["saved"][0]["droppedRows"] == 2
    assert c["skipped"][0]["module"] == "voc" and c["skipped"][0]["reason"].startswith("invalid")
    assert client.get(f"{B}/datasets/voc", headers=A).status_code == 404
    assert len(client.get(f"{B}/datasets/kpi", headers=A).json()["rows"]) == kpi["recordCount"] - 2


def test_partial_is_not_saved_without_approval(client):
    def damage(h, r):
        r = [list(x) for x in r]; r[0][h.index("revenue")] = "x"
        return h, r
    c = commit(client, workbook(mutate={"kpi": damage}), approve=["pricing"]).json()
    assert [s["module"] for s in c["saved"]] == ["pricing"] and client.get(f"{B}/datasets/kpi", headers=A).status_code == 404


def test_same_module_in_two_sheets_is_not_merged(client):
    wb = load_workbook(io.BytesIO(workbook(["kpi"])))
    ws = wb.create_sheet("Nøkkeltall"); ws.append(["period", "revenue"]); ws.append(["2027-01", 5])
    buf = io.BytesIO(); wb.save(buf)
    r = preview(client, buf.getvalue())
    assert [e["status"] for e in r.json()["modules"]] == ["invalid", "invalid"] and any("several sheets" in w for w in r.json()["warnings"])
    c = commit(client, buf.getvalue(), approve=["kpi"]).json()
    assert c["saved"] == [] and "several sheets" in c["skipped"][0]["reason"]


def test_wrong_currency_is_flagged_partial_and_never_saved_or_relabelled(client):
    def sek(h, r):
        return h, [[("SEK" if x == "NOK" else x) for x in row] for row in r]
    r = preview(client, workbook(mutate={"risk": sek}))
    risk = mods(r)["risk"]
    assert risk["status"] == "partial" and risk["currencyMismatch"] is True and risk["currency"]["detected"] == "SEK"
    assert r.json()["currency"]["match"] is False and any("currency mismatch" in w for w in r.json()["warnings"])
    c = commit(client, workbook(mutate={"risk": sek}), approve=["risk", "kpi"]).json()
    assert [s["module"] for s in c["saved"]] == ["kpi"] and "currency mismatch" in c["skipped"][0]["reason"]
    assert client.get(f"{B}/datasets/risk", headers=A).status_code == 404


def test_currency_column_on_a_sheet_without_one_is_detected(client):
    def add(h, r):
        return h + ["currency"], [row + ["EUR"] for row in r]
    e = mods(preview(client, workbook(["kpi"], mutate={"kpi": add})))["kpi"]
    assert e["currency"]["detected"] == "EUR" and e["currencyMismatch"] is True and e["status"] == "partial"


def test_missing_currency_uses_profile_currency_and_says_so(client):
    def drop(h, r):
        i = h.index("currency")
        return [x for k, x in enumerate(h) if k != i], [[x for k, x in enumerate(row) if k != i] for row in r]
    r = preview(client, workbook(["risk"], mutate={"risk": drop}))
    e = mods(r)["risk"]
    assert e["status"] == "ready" and any("company currency NOK is used" in n for n in e["notes"])
    commit(client, workbook(["risk"], mutate={"risk": drop}), approve=["risk"])
    assert all(x["currency"] == "NOK" for x in client.get(f"{B}/datasets/risk", headers=A).json()["rows"])


# ------------------------------------------------------------------ existing data
def test_existing_data_is_reported_and_never_overwritten_without_replace(client):
    first = commit(client, workbook(["kpi"]), approve=["kpi"]).json()
    assert first["saved"][0]["replaced"] is False
    r = preview(client, workbook(["kpi"]))
    w = mods(r)["kpi"]["willReplace"]
    assert w["exists"] and w["existingRows"] == len(demo_rows("kpi")[1]) and w["source"] == "xlsx" and w["overlapPeriods"][0] == "2026-01"

    def other(h, r):
        return h, [[row[0], 1] + row[2:] for row in r]
    c = commit(client, workbook(["kpi"], mutate={"kpi": other}), approve=["kpi"]).json()
    assert c["saved"] == [] and c["skipped"] == [{"module": "kpi", "reason": "existing data \u2013 replace not approved"}]
    assert client.get(f"{B}/datasets/kpi", headers=A).json()["rows"][0]["revenue"] != 1
    c = commit(client, workbook(["kpi"], mutate={"kpi": other}), approve=["kpi"], replace=["kpi"]).json()
    assert c["saved"][0]["replaced"] is True
    assert client.get(f"{B}/datasets/kpi", headers=A).json()["rows"][0]["revenue"] == 1


def test_partial_approval_saves_only_the_approved_modules(client):
    c = commit(client, workbook(), approve=["kpi", "voc"]).json()
    assert [s["module"] for s in c["saved"]] == ["kpi", "voc"]
    assert set(client.get(f"{B}/datasets", headers=A).json()["datasets"]) == {"kpi", "voc"}
    assert commit(client, workbook(), approve=[]).json()["saved"] == []


# ------------------------------------------------------------------ bad files
def test_corrupt_oversized_and_unsupported_files_are_422_not_500(client):
    for name, blob in (("a.xlsx", b"PK\x03\x04" + os.urandom(300)), ("a.pdf", b"%PDF-1.4 garbage"), ("a.bin", b"\x00\x01\x02"), ("a.csv", b"")):
        r = preview(client, blob, name)
        assert r.status_code == 422 and isinstance(r.json()["detail"], str), (name, r.status_code, r.text)
    assert preview(client, b"x" * (importer_max() + 1), "big.csv").status_code == 422
    r = client.post(f"{B}/import/preview", headers=A, json={"filename": "a.csv", "contentBase64": "***"})
    assert r.status_code == 422
    assert preview(client, workbook(["kpi"]), module="nope").status_code == 422
    from zipfile import ZipFile
    buf = io.BytesIO()
    with ZipFile(buf, "w") as z:
        z.writestr("hello.txt", "hi")
    assert preview(client, buf.getvalue()).status_code == 422                       # a zip that is not a workbook


def importer_max():
    from global_markets.smb import importer
    return importer.MAX_BYTES


def test_formulas_are_not_evaluated_and_formula_text_is_refused(client):
    wb = Workbook(); ws = wb.active; ws.title = "kpi"
    ws.append(["period", "revenue", "costs"]); ws.append(["2026-01", "=1+1", 5]); ws.append(["2026-02", 100, 5])
    ws2 = wb.create_sheet("governance"); ws2.append(["kpi_name", "target"]); ws2.append(["=HYPERLINK(\"http://x\")", 5]); ws2.append(["Ok", 5])
    buf = io.BytesIO(); wb.save(buf)
    r = preview(client, buf.getvalue())
    kpi, gov = mods(r)["kpi"], mods(r)["governance"]
    assert kpi["validCount"] == 1 and kpi["missing"][0]["field"] == "revenue"                # uncached formula = empty, never 2
    assert gov["validCount"] == 1 and any(m["field"] == "kpi_name" for m in gov["missing"])
    r = preview(client, b"kpi_name,target\n=cmd|' /C calc'!A0,5\nOk,5\n", "governance.csv")
    g = mods(r)["governance"]
    assert g["validCount"] == 1 and "formulas" in g["invalid"][0]["message"]


def test_csv_single_module_detected_from_headers_or_given(client):
    csv_bytes = (DEMO / "campaign.csv").read_bytes()
    r = preview(client, csv_bytes, "export.csv")
    assert r.json()["kind"] == "csv" and list(mods(r)) == ["campaign"] and mods(r)["campaign"]["status"] == "ready"
    assert preview(client, b"a,b\n1,2\n", "x.csv").json()["unmatchedSheets"]
    r = preview(client, (DEMO / "kpi.csv").read_bytes(), "x.csv", module="kpi")
    assert list(mods(r)) == ["kpi"]
    c = commit(client, csv_bytes, "export.csv", approve=["campaign"]).json()
    assert c["saved"][0]["module"] == "campaign"
    assert client.get(f"{B}/datasets/campaign", headers=A).json()["source"] == "csv"


# ------------------------------------------------------------------ PDF
def test_pdf_extracts_figures_requires_confirmation_and_saves_nothing(client):
    r = preview(client, SAMPLE_PDF.read_bytes(), "sample_accounts_2025.pdf")
    assert r.status_code == 200, r.text
    ex = r.json()["extracted"]
    assert ex["requiresConfirmation"] is True and ex["module"] == "risk"
    f = {x["field"]: x for x in ex["fields"]}
    assert f["total_assets"]["found"] and f["total_assets"]["value"] == 2100000 and f["total_assets"]["source"]
    assert all(x["value"] is None for x in ex["fields"] if not x["found"]) and ex["rows"][0]["period"] is None
    assert [k for k in ex["rows"][0] if k not in ("period", "currency")] == [x["field"] for x in ex["fields"] if x["found"]]
    r2 = commit(client, SAMPLE_PDF.read_bytes(), "s.pdf", approve=["risk"]).json()
    assert r2["saved"] == [] and "confirm" in r2["skipped"][0]["reason"]
    assert client.get(f"{B}/datasets", headers=A).json()["datasets"] == {}
    # incomplete confirmed rows (a figure missing) are not saved
    row = {k: v for k, v in ex["rows"][0].items() if v is not None}
    c = commit(client, SAMPLE_PDF.read_bytes(), "s.pdf", approve=["risk"], rows={"risk": [row]}).json()
    assert c["saved"] == [] and "invalid" in c["skipped"][0]["reason"] or "missing" in c["skipped"][0]["reason"]


def test_pdf_confirmed_rows_are_saved_with_source_pdf(client):
    ex = preview(client, SAMPLE_PDF.read_bytes(), "s.pdf").json()["extracted"]
    row = {k: v for k, v in ex["rows"][0].items() if v is not None}
    row.update({"period": "2025", "currency": "NOK"})
    for fld in ex["stillMissing"]:
        row[fld] = 1000                                                                   # the user typed the missing figure
    c = commit(client, SAMPLE_PDF.read_bytes(), "s.pdf", approve=["risk"], rows={"risk": [row]}).json()
    assert c["saved"][0]["module"] == "risk", c
    d = client.get(f"{B}/datasets/risk", headers=A).json()
    assert d["source"] == "pdf" and d["confirmed"] is True and d["rows"][0]["total_assets"] == 2100000


def test_scanned_pdf_has_no_ocr_guess(client):
    r = preview(client, SCANNED.read_bytes(), "scan.pdf")
    assert r.status_code == 422 and "no text layer" in r.json()["detail"]


def test_synthetic_text_pdf_with_unfound_fields(client):
    pdf = _pdf("Annual accounts NOK\n" + STATEMENT.splitlines()[0] + "\nSum eiendeler  500 000   400 000\n" + "x" * 50)
    ex = preview(client, pdf, "a.pdf").json()["extracted"]
    assert any(not x["found"] for x in ex["fields"]) and ex["stillMissing"]


# ------------------------------------------------------------------ isolation
def test_company_and_account_isolation(client):
    cid = client.post(f"{B}/companies", headers=A, json={"name": "Second AS", "currency": "NOK"}).json()["id"]
    HC = {**A, "X-BIAP-Company": cid}
    assert commit(client, workbook(["kpi"]), approve=["kpi"], headers=HC).json()["saved"]
    assert mods(preview(client, workbook(["kpi"])))["kpi"]["willReplace"]["exists"] is False          # main company has none
    assert client.get(f"{B}/datasets", headers=A).json()["datasets"] == {}
    assert mods(preview(client, workbook(["kpi"]), headers=HC))["kpi"]["willReplace"]["exists"] is True
    assert preview(client, workbook(["kpi"]), headers={**OTHER, "X-BIAP-Company": cid}).status_code == 404
    assert commit(client, workbook(["kpi"]), approve=["kpi"], headers={**OTHER, "X-BIAP-Company": cid}).status_code == 404
    assert client.get(f"{B}/datasets", headers=OTHER).json()["datasets"] == {}


def test_import_is_refused_for_the_demo_company_and_without_token_or_flag(client, monkeypatch):
    assert client.post(f"{B}/import/preview", json={"filename": "a.csv", "contentBase64": ""}).status_code == 401
    monkeypatch.setenv("SMB_MODULES_ENABLED", "0")
    assert preview(client, workbook(["kpi"])).status_code == 404


def test_sheet_and_expectation_guards(client):
    wb = Workbook(); wb.remove(wb.active)
    for i in range(35):
        wb.create_sheet(f"s{i}").append(["a"])
    buf = io.BytesIO(); wb.save(buf)
    r = preview(client, buf.getvalue())
    assert r.status_code == 200 and any("first 30 sheets" in w for w in r.json()["warnings"])
    f = workbook(["kpi"])
    assert commit(client, f, approve=["kpi"], expectSha256="0" * 64).status_code == 409
    sha = preview(client, f).json()["fileSha256"]
    assert commit(client, f, approve=["kpi"], expectSha256=sha).json()["saved"]


def test_template_workbook_from_the_repo_is_accepted(client):
    r = preview(client, templates.xlsx_template())
    assert set(mods(r)) == set(ORDER) and r.json()["ignoredSheets"][0]["sheet"] == "columns"
