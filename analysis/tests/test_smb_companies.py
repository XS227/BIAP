"""Company isolation: separate files and keys per company, backward compatible main company, demo kept apart."""
import pytest
from global_markets.smb import companies as C
from global_markets.smb.store import CustomerStore


@pytest.fixture()
def store(tmp_path):
    key = tmp_path / "k"; key.write_text(__import__("global_markets.smb.store", fromlist=["x"]).generate_key_text()); key.chmod(0o600)
    return CustomerStore(tmp_path, key_file=key)


ROW = [{"period": "2026-01", "revenue": 100.0}]


def test_main_company_keeps_the_bare_user_id_and_old_data(store):
    store.put_dataset("u1", "kpi", ROW, source="manual", confirmed=True)
    lst = C.list_companies(store, "u1")
    assert [c["id"] for c in lst["companies"]] == ["main"] and lst["active"] == "main"
    assert C.resolve(store, "u1", None) == "u1" and C.resolve(store, "u1", "main") == "u1"


def test_companies_are_isolated_from_each_other_and_from_other_users(store):
    a = C.create_company(store, "u1", name="Alfa AS", currency="NOK", industry="Retail", country="NO")
    b = C.create_company(store, "u1", name="Beta AB", currency="SEK", country="SE")
    ka, kb = C.resolve(store, "u1", a["id"]), C.resolve(store, "u1", b["id"])
    assert len({ka, kb, "u1"}) == 3 and store.path_for(ka) != store.path_for(kb)
    store.put_dataset(ka, "kpi", ROW, source="manual", confirmed=True)
    assert store.get_dataset(kb, "kpi") is None and store.get_dataset("u1", "kpi") is None
    assert store.get_profile(ka)["currency"] == "NOK" and store.get_profile(kb)["currency"] == "SEK"
    with pytest.raises(C.CompanyError):
        C.resolve(store, "u2", a["id"])                 # another account cannot address this company
    store.put_connection(ka, "fiken", {"company": "x"})
    assert store.list_connections(kb) == {}


def test_unknown_or_malformed_company_ids_are_refused_never_mapped_to_main(store):
    for bad in ("c12345678", "../x", "main:c:demo", "x" * 40):
        with pytest.raises(C.CompanyError):
            C.resolve(store, "u1", bad)


def test_delete_removes_only_that_company(store):
    a = C.create_company(store, "u1", name="A", currency="NOK"); b = C.create_company(store, "u1", name="B", currency="NOK")
    ka, kb = C.resolve(store, "u1", a["id"]), C.resolve(store, "u1", b["id"])
    store.put_dataset(ka, "kpi", ROW, source="manual", confirmed=True); store.put_dataset(kb, "kpi", ROW, source="manual", confirmed=True)
    store.put_dataset("u1", "kpi", ROW, source="manual", confirmed=True)
    C.set_active(store, "u1", a["id"]); C.delete_company(store, "u1", a["id"])
    assert store.get_dataset(kb, "kpi") and store.get_dataset("u1", "kpi")
    assert C.list_companies(store, "u1")["active"] == "main"
    with pytest.raises(C.CompanyError):
        C.delete_company(store, "u1", "main")


def test_demo_company_is_separate_and_unique(store):
    d = C.create_company(store, "u1", name="Fjordbakeri AS (Demo)", currency="NOK", demo=True)
    assert d["id"] == "demo" and d["demo"] is True
    with pytest.raises(C.CompanyError):
        C.create_company(store, "u1", name="again", currency="NOK", demo=True)
    store.put_dataset("u1", "kpi", ROW, source="manual", confirmed=True)
    assert store.get_dataset(C.resolve(store, "u1", "demo"), "kpi") is None
