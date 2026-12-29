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


# ---------------------------------------------------------------- routes (header isolation, CRUD, profile per company, history)
from fastapi.testclient import TestClient  # noqa: E402
from test_smb_store_routes import A as HA, B as BASE, C as HC, client, keyfile  # noqa: E402,F401,F811


def _new(client, **kw):
    body = {"name": "Beta AB", "currency": "SEK", "industry": "Retail", "country": "SE", **kw}
    r = client.post(BASE + "/companies", headers=HA, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_route_list_create_update_activate_delete(client):
    first = client.get(BASE + "/companies", headers=HA).json()
    assert [c["id"] for c in first["companies"]] == ["main"] and first["active"] == "main" and first["max"] == 20
    assert "NOK" in first["currencies"] and first["countries"][:4] == ["NO", "SE", "DK", "FI"]
    c = _new(client)
    assert c["id"].startswith("c") and c["currency"] == "SEK" and c["demo"] is False
    up = client.put(f"{BASE}/companies/{c['id']}", headers=HA, json={"name": "Beta Nordic AB", "country": "DK"}).json()
    assert up["name"] == "Beta Nordic AB" and up["country"] == "DK" and up["industry"] == "Retail"
    prof = client.get(BASE + "/profile", headers={**HA, "X-BIAP-Company": c["id"]}).json()["profile"]
    assert prof["companyName"] == "Beta Nordic AB" and prof["country"] == "DK"
    assert client.post(f"{BASE}/companies/{c['id']}/activate", headers=HA).json() == {"active": c["id"]}
    assert client.get(BASE + "/companies", headers=HA).json()["active"] == c["id"]
    assert client.delete(f"{BASE}/companies/{c['id']}", headers=HA).status_code == 422           # confirm required
    assert client.delete(f"{BASE}/companies/{c['id']}?confirm=true", headers=HA).json() == {"deleted": True}
    after = client.get(BASE + "/companies", headers=HA).json()
    assert [x["id"] for x in after["companies"]] == ["main"] and after["active"] == "main"
    assert client.delete(f"{BASE}/companies/main?confirm=true", headers=HA).status_code == 422


def test_route_validation_and_limits(client):
    for bad in ({"name": "", "currency": "NOK"}, {"name": "x", "currency": "XXX"}, {"name": "x", "currency": "NOK", "country": "norway"}, {"name": "x"}):
        assert client.post(BASE + "/companies", headers=HA, json=bad).status_code == 422
    for i in range(19):
        _new(client, name=f"Co {i}")
    assert client.post(BASE + "/companies", headers=HA, json={"name": "one too many", "currency": "NOK"}).status_code == 422


def test_unknown_and_foreign_company_ids_are_404_everywhere(client):
    c = _new(client)
    for bad in ("c00000000", "../x", "main:c:demo"):
        assert client.get(BASE + "/datasets", headers={**HA, "X-BIAP-Company": bad}).status_code == 404
        assert client.put(f"{BASE}/companies/{bad}", headers=HA, json={"name": "x"}).status_code == 404
        assert client.post(f"{BASE}/companies/{bad}/activate", headers=HA).status_code == 404
        assert client.delete(f"{BASE}/companies/{bad}?confirm=true", headers=HA).status_code == 404
    foreign = {**HC, "X-BIAP-Company": c["id"]}                              # another account addressing user A's company
    for path in ("/datasets", "/profile", "/dashboard", "/advisor", "/history", "/connections"):
        assert client.get(BASE + path, headers=foreign).status_code == 404, path
    assert client.put(f"{BASE}/companies/{c['id']}", headers=HC, json={"name": "x"}).status_code == 404
    assert client.get(BASE + "/spec", headers={**HA, "X-BIAP-Company": "c00000000"}).status_code == 200      # spec is not company data


def test_header_isolates_data_profile_results_and_history(client):
    a, b = _new(client, name="A", currency="NOK", country="NO"), _new(client, name="B", currency="EUR", country="DE")
    Ha, Hb = {**HA, "X-BIAP-Company": a["id"]}, {**HA, "X-BIAP-Company": b["id"]}
    rows = [{"period": "2026-01", "revenue": "100"}, {"period": "2026-02", "revenue": "150"}]
    assert client.put(BASE + "/datasets/kpi", headers=Ha, json={"rows": rows}).json()["saved"]
    assert client.get(BASE + "/datasets", headers=Hb).json()["datasets"] == {}
    assert client.get(BASE + "/datasets", headers=HA).json()["datasets"] == {}                # main company too
    assert client.post(BASE + "/compute/kpi", headers=Hb).json()["available"] is False
    assert client.post(BASE + "/compute/kpi", headers=Ha).json()["periods"][1]["growthPct"] == 50.0
    assert client.get(BASE + "/dashboard", headers=Hb).json()["currency"] == "EUR"
    assert client.get(BASE + "/dashboard", headers=Ha).json()["currency"] == "NOK"
    ha = client.get(BASE + "/history", headers=Ha).json()["history"]
    assert [h["kind"] for h in ha] == ["compute", "import"] and ha[0]["module"] == "kpi"
    assert client.get(BASE + "/history", headers=Hb).json()["history"] == []
    assert "100" not in str(ha)                                                               # no figures in the log
    # no header = the stored active company
    client.post(f"{BASE}/companies/{a['id']}/activate", headers=HA)
    assert set(client.get(BASE + "/datasets", headers=HA).json()["datasets"]) == {"kpi"}


def test_profile_currency_industry_country_are_per_company_and_sync_the_index(client):
    a, b = _new(client, name="A", currency="NOK"), _new(client, name="B", currency="DKK")
    Ha, Hb = {**HA, "X-BIAP-Company": a["id"]}, {**HA, "X-BIAP-Company": b["id"]}
    r = client.put(BASE + "/profile", headers=Ha, json={"currency": "NOK", "companyName": "A Renamed", "industry": "Bakery", "country": "NO"})
    assert r.json()["profile"]["industry"] == "Bakery"
    client.put(BASE + "/profile", headers=Ha, json={"currency": "NOK"})                      # a later save without industry keeps it
    assert client.get(BASE + "/profile", headers=Ha).json()["profile"]["industry"] == "Bakery"
    assert client.get(BASE + "/profile", headers=Hb).json()["profile"]["currency"] == "DKK"
    assert client.put(BASE + "/profile", headers=Ha, json={"currency": "NOK", "country": "norway"}).status_code == 422
    assert client.put(BASE + "/profile", headers=Ha, json={"currency": "NOK", "industry": "x" * 61}).status_code == 422
    lst = {c["id"]: c for c in client.get(BASE + "/companies", headers=HA).json()["companies"]}
    assert lst[a["id"]]["name"] == "A Renamed" and lst[a["id"]]["industry"] == "Bakery" and lst[b["id"]]["currency"] == "DKK"
    # currency change of one company with data goes through the existing relabel/convert decision and does not touch the other
    client.put(BASE + "/datasets/kpi", headers=Ha, json={"rows": [{"period": "2026-01", "revenue": "100"}]})
    client.put(BASE + "/datasets/kpi", headers=Hb, json={"rows": [{"period": "2026-01", "revenue": "7"}]})
    assert client.put(BASE + "/profile", headers=Ha, json={"currency": "EUR"}).status_code == 409
    done = client.put(BASE + "/profile", headers=Ha, json={"currency": "EUR", "currencyAction": "convert", "rate": 0.1}).json()
    assert done["figuresConverted"] is True
    assert client.get(BASE + "/datasets/kpi", headers=Ha).json()["rows"][0]["revenue"] == 10.0
    assert client.get(BASE + "/datasets/kpi", headers=Hb).json()["rows"][0]["revenue"] == 7.0
    lst = {c["id"]: c for c in client.get(BASE + "/companies", headers=HA).json()["companies"]}
    assert lst[a["id"]]["currency"] == "EUR" and lst[b["id"]]["currency"] == "DKK"


def test_history_is_capped_and_deduplicated(client, tmp_path):
    from global_markets.smb.history import record_history, get_history
    from global_markets.smb.store import CustomerStore
    from global_markets.source_cache import data_root
    store = CustomerStore(data_root())
    for i in range(60):
        assert record_history(store, "uhist", "compute", "kpi", f"run {i}")
    record_history(store, "uhist", "compute", "kpi", "run 59")                                # same entry within minutes: not logged twice
    h = get_history(store, "uhist")
    assert len(h) == 50 and h[0]["summary"] == "run 59" and h[1]["summary"] == "run 58"
    assert record_history(store, "uhist", "bogus", None, "x") is False


def test_connection_oauth_state_keeps_the_company_scope(client):
    c = _new(client)
    from global_markets.smb.store import CustomerStore
    from global_markets.smb import companies as CO
    from global_markets.source_cache import data_root
    store = CustomerStore(data_root())
    from auth import require_user_id
    uid = require_user_id("Bearer tenant-a")
    scope = CO.scope_key(uid, c["id"])
    state = store.new_state(scope, "fiken")
    assert store.pop_state(state, "fiken") == scope and CO.split_scope(scope) == (uid, c["id"])
    store.put_connection(scope, "fiken", {"company": "x", "accessToken": "secret"})
    other = {**HA, "X-BIAP-Company": c["id"]}
    shown = client.get(BASE + "/connections", headers=other).json()
    assert "secret" not in str(shown)
    fk = lambda h: next(x for x in client.get(BASE + "/connections", headers=h).json()["connections"] if x["provider"] == "fiken")
    assert fk(other)["company"] == "x" and fk(HA)["company"] is None                    # the connection belongs to that company only
