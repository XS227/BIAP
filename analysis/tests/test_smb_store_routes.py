"""SMB: encrypted per-customer store, safe migration of the shared JSON file, and the routes (flag, tokens, tenant isolation, PDF confirmation)."""
import base64
import json
import os
import stat

import pytest
from fastapi.testclient import TestClient

from global_markets.smb import store as st, templates
from test_smb_core import STATEMENT, _pdf

B = "/global/smb"
A, C = {"Authorization": "Bearer tenant-a"}, {"Authorization": "Bearer tenant-c"}


@pytest.fixture()
def keyfile(tmp_path):
    k = tmp_path / "master.key"
    k.write_text(st.generate_key_text())
    os.chmod(k, 0o600)
    return k


@pytest.fixture()
def cs(tmp_path, keyfile):
    return st.CustomerStore(tmp_path / "data", keyfile)


# ---- store
def test_round_trip_files_are_encrypted_private_and_named_without_the_user_id(cs):
    cs.put_dataset("alice@example.test", "kpi", [{"period": "2026-01", "revenue": 12345.0}], source="manual", confirmed=True)
    files = list(cs.dir.glob("*.enc"))
    assert len(files) == 1 and "alice" not in files[0].name
    raw = files[0].read_bytes()
    assert b"12345" not in raw and b"revenue" not in raw and b"alice" not in raw
    assert stat.S_IMODE(files[0].stat().st_mode) == 0o600 and stat.S_IMODE(cs.dir.stat().st_mode) == 0o700
    assert cs.get_dataset("alice@example.test", "kpi")["rows"] == [{"period": "2026-01", "revenue": 12345.0}]


def test_customers_are_isolated_and_a_swapped_file_fails_closed(cs):
    cs.put_dataset("u1", "kpi", [{"revenue": 1}], source="manual", confirmed=True)
    cs.put_dataset("u2", "kpi", [{"revenue": 2}], source="manual", confirmed=True)
    assert cs.get_dataset("u1", "kpi")["rows"] == [{"revenue": 1}] and cs.get_dataset("u2", "kpi")["rows"] == [{"revenue": 2}]
    assert cs.get_dataset("u3", "kpi") is None
    os.replace(cs.path_for("u1"), cs.path_for("u3"))                      # another customer's file moved under u3's name
    with pytest.raises(st.StoreCorrupt):
        cs.load("u3")


def test_tampering_and_wrong_key_are_detected(cs, tmp_path):
    cs.put_dataset("u1", "kpi", [{"revenue": 1}], source="manual", confirmed=True)
    p = cs.path_for("u1")
    blob = bytearray(p.read_bytes())
    blob[40] ^= 1
    p.write_bytes(bytes(blob))
    with pytest.raises(st.StoreCorrupt):
        cs.load("u1")
    other = tmp_path / "other.key"
    other.write_text(st.generate_key_text())
    os.chmod(other, 0o600)
    cs.put_dataset("u2", "kpi", [{"revenue": 1}], source="manual", confirmed=True)
    with pytest.raises(st.StoreCorrupt):
        st.CustomerStore(tmp_path / "data", other).load("u2")


def test_store_refuses_without_a_proper_key(tmp_path, monkeypatch):
    monkeypatch.delenv(st.KEY_ENV, raising=False)
    with pytest.raises(st.StoreUnavailable):
        st.CustomerStore(tmp_path).load("u1")
    loose = tmp_path / "loose.key"
    loose.write_text(st.generate_key_text())
    os.chmod(loose, 0o644)
    with pytest.raises(st.StoreUnavailable, match="chmod 600"):
        st.CustomerStore(tmp_path, loose).load("u1")
    short = tmp_path / "short.key"
    short.write_text("abc")
    os.chmod(short, 0o600)
    with pytest.raises(st.StoreUnavailable):
        st.CustomerStore(tmp_path, short).load("u1")


def test_invalid_user_ids_are_rejected(cs):
    for bad in ("", "../x", "a b", "x" * 201):
        with pytest.raises(ValueError):
            cs.put_dataset(bad, "kpi", [], source="manual", confirmed=True)


def test_delete_removes_the_dataset_and_its_backup_but_only_that_one(cs):
    cs.put_dataset("u1", "kpi", [{"revenue": 1}], source="manual", confirmed=True)
    cs.put_dataset("u1", "voc", [{"theme": "a", "score": 1}], source="manual", confirmed=True)
    cs.put_dataset("u1", "kpi", [{"revenue": 2}], source="manual", confirmed=True)       # creates a .bak
    assert cs.delete_dataset("u1", "kpi") is True and cs.delete_dataset("u1", "kpi") is False
    assert not list(cs.dir.glob("*.bak")) and set(cs.list_datasets("u1")) == {"voc"}


# ---- migration of the shared JSON file
def test_migration_copies_every_customer_and_never_touches_the_source(cs, tmp_path):
    src = tmp_path / "business_datasets.json"
    shared = {"u1": {"name": "sales", "columns": ["a"], "rows": [{"a": "1"}], "source": "csv-paste"}, "u2": {"name": "x", "columns": ["b"], "rows": [{"b": "2"}]},
              "bad user": {"rows": []}, "u3": {"rows": "oops"}}
    src.write_text(json.dumps(shared))
    before = src.read_bytes()
    mtime = src.stat().st_mtime_ns
    assert st.migrate_shared_json(src, cs, dry_run=True) == {"users": 4, "migrated": 2, "alreadyPresent": 0, "invalid": 2, "dryRun": True}
    assert cs.list_datasets("u1") == {}                                                        # dry run writes nothing
    report = st.migrate_shared_json(src, cs)
    assert report["migrated"] == 2 and report["invalid"] == 2
    assert src.read_bytes() == before and src.stat().st_mtime_ns == mtime                      # source unchanged
    assert cs.get_dataset("u1", "legacy_business_dataset")["rows"] == [{"a": "1"}]
    assert st.migrate_shared_json(src, cs)["alreadyPresent"] == 2                              # idempotent, nothing overwritten


def test_migration_does_not_overwrite_an_existing_entry(cs, tmp_path):
    src = tmp_path / "s.json"
    src.write_text(json.dumps({"u1": {"rows": [{"a": "old"}]}}))
    cs.put_dataset("u1", "legacy_business_dataset", [{"a": "newer"}], source="manual", confirmed=True)
    st.migrate_shared_json(src, cs)
    assert cs.get_dataset("u1", "legacy_business_dataset")["rows"] == [{"a": "newer"}]


# ---- routes
@pytest.fixture()
def client(monkeypatch, tmp_path, keyfile):
    monkeypatch.setenv("BIAP_GLOBAL_DATA_DIR", str(tmp_path / "gdata"))
    monkeypatch.setenv("SMB_MODULES_ENABLED", "1")
    monkeypatch.setenv(st.KEY_ENV, str(keyfile))
    monkeypatch.delenv("BIAP_AUTH_JWT_SECRET", raising=False)
    from global_api_server import app
    return TestClient(app)


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def test_flag_off_means_404_and_no_route_works_without_a_token(client, monkeypatch):
    from global_smb_routes import router
    for m, path in sorted((m, r.path) for r in router.routes for m in r.methods):
        url = path.replace("{module}", "kpi").replace("{provider}", "fiken")
        if path.endswith("/callback"):                                          # the provider's redirect has no login header: it is protected by the single-use state
            assert client.request(m, url).status_code == 400, (m, path)
            continue
        assert client.request(m, url, json={}).status_code == 401, (m, path)
    monkeypatch.delenv("SMB_MODULES_ENABLED")
    assert client.get(B + "/spec", headers=A).status_code == 404
    assert client.post(B + "/compute/kpi", headers=A).status_code == 404


def test_spec_and_templates(client):
    spec = client.get(B + "/spec", headers=A).json()
    assert [m["id"] for m in spec["modules"]][:2] == ["kpi", "risk"] and spec["markets"] == ["NO", "SE", "DK", "FI"]
    assert client.get(B + "/templates/risk.csv", headers=A).text == templates.csv_template("risk")
    assert client.get(B + "/templates/nope.csv", headers=A).status_code == 404
    assert client.get(B + "/templates.xlsx", headers=A).content[:2] == b"PK"


def test_manual_csv_and_excel_entry_then_compute(client):
    manual = client.put(B + "/datasets/kpi", headers=A, json={"rows": [{"period": "2026-01", "revenue": "100"}, {"period": "2026-02", "revenue": "120"}]}).json()
    assert manual["saved"] and manual["rowCount"] == 2
    res = client.post(B + "/compute/kpi", headers=A).json()
    assert res["periods"][1]["growthPct"] == 20.0 and "Not investment" in res["notice"]["en"] and res["notice"]["fa"]
    csv_res = client.put(B + "/datasets/risk", headers=A, json={"filename": "r.csv", "contentBase64": _b64(templates.csv_template("risk").encode())}).json()
    assert csv_res["saved"] and csv_res["source"] == "csv"
    risk = client.post(B + "/compute/risk", headers=A).json()
    assert risk["years"][0]["altman"]["zone"] == "safe" and risk["trend"]["to"] == "2025"
    xl = client.put(B + "/datasets/voc", headers=A, json={"filename": "v.xlsx", "contentBase64": _b64(templates.xlsx_template())}).json()
    assert xl["saved"] and xl["source"] == "xlsx"
    assert set(client.get(B + "/datasets", headers=A).json()["datasets"]) == {"kpi", "risk", "voc"}


def test_bad_data_is_not_saved_and_is_explained(client):
    out = client.put(B + "/datasets/kpi", headers=A, json={"rows": [{"period": "2026-01", "revenue": "abc"}]}).json()
    assert out["ok"] is False and out["saved"] is False and out["issues"][0]["column"] == "revenue"
    assert client.post(B + "/compute/kpi", headers=A).json()["reason"] == "needs_private_data"
    assert client.put(B + "/datasets/kpi", headers=A, json={"filename": "x.exe", "contentBase64": _b64(b"MZ")}).status_code == 422
    assert client.put(B + "/datasets/kpi", headers=A, json={"filename": "x.csv", "contentBase64": "***"}).status_code == 422
    assert client.put(B + "/datasets/kpi", headers=A, json={}).status_code == 422
    assert client.put(B + "/datasets/zzz", headers=A, json={"rows": []}).status_code == 404


def test_dry_run_shows_the_result_without_saving(client):
    out = client.put(B + "/datasets/kpi", headers=A, json={"dryRun": True, "rows": [{"period": "2026-01", "revenue": "1"}]}).json()
    assert out["ok"] and not out["saved"] and client.get(B + "/datasets", headers=A).json()["datasets"] == {}


def test_pdf_is_extracted_for_review_and_only_saved_after_confirmation(client):
    ext = client.post(B + "/pdf/extract", headers=A, json={"contentBase64": _b64(_pdf(STATEMENT))}).json()
    assert ext["confirmationRequired"] is True and ext["fields"]["total_assets"]["value"] == 2100000
    assert client.get(B + "/datasets", headers=A).json()["datasets"] == {}                  # extraction stores nothing
    row = {"period": "2025", "currency": "NOK", **{k: v["value"] for k, v in ext["fields"].items() if k in
           ("current_assets", "current_liabilities", "retained_earnings", "operating_income", "total_assets", "total_liabilities", "total_equity")}}
    row["total_liabilities"] = 1250000
    unconfirmed = client.put(B + "/datasets/risk", headers=A, json={"rows": [row], "source": "pdf"})
    assert unconfirmed.status_code == 422 and "confirmed" in unconfirmed.json()["detail"]
    assert client.post(B + "/compute/risk", headers=A).json()["reason"] == "needs_private_data"
    ok = client.put(B + "/datasets/risk", headers=A, json={"rows": [row], "source": "pdf", "confirmed": True}).json()
    assert ok["saved"] and client.post(B + "/compute/risk", headers=A).json()["years"][0]["altman"]["available"] is True
    assert client.post(B + "/pdf/extract", headers=A, json={"contentBase64": _b64(b"not a pdf")}).status_code == 422


def test_tenants_are_isolated_and_delete_works(client):
    client.put(B + "/datasets/kpi", headers=A, json={"rows": [{"period": "2026-01", "revenue": "1"}, {"period": "2026-02", "revenue": "2"}]})
    assert client.get(B + "/datasets/kpi", headers=C).status_code == 404
    assert client.get(B + "/datasets", headers=C).json()["datasets"] == {}
    assert client.post(B + "/compute/kpi", headers=C).json()["reason"] == "needs_private_data"
    assert client.delete(B + "/datasets/kpi", headers=C).json() == {"deleted": False}
    assert client.get(B + "/datasets/kpi", headers=A).json()["rows"][0]["revenue"] == 1.0
    assert client.delete(B + "/datasets/kpi", headers=A).json() == {"deleted": True}
    assert client.get(B + "/datasets/kpi", headers=A).status_code == 404


def test_missing_key_gives_503_not_a_plaintext_fallback(client, monkeypatch, tmp_path):
    monkeypatch.delenv(st.KEY_ENV)
    r = client.put(B + "/datasets/kpi", headers=A, json={"rows": [{"period": "2026-01", "revenue": "1"}]})
    assert r.status_code == 503
    assert not list((tmp_path / "gdata").rglob("*.json")) and not list((tmp_path / "gdata").rglob("*.enc"))


def test_put_replaces_the_dataset_and_get_returns_rows_and_saved_at_per_user(client):
    two = [{"period": "2026-01", "revenue": "1"}, {"period": "2026-02", "revenue": "2"}]
    client.put(B + "/datasets/kpi", headers=A, json={"rows": two})
    client.put(B + "/datasets/kpi", headers=A, json={"rows": two[:1] + [{"period": "2026-03", "revenue": "3"}]})
    got = client.get(B + "/datasets/kpi", headers=A).json()
    assert [r["period"] for r in got["rows"]] == ["2026-01", "2026-03"] and got["savedAt"] and got["confirmed"] is True
    assert client.get(B + "/datasets/kpi", headers=C).status_code == 404
