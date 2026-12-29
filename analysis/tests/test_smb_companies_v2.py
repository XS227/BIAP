"""My Company V2 (0.3.36), company types: smb / private / listed, lazy migration of old profiles, type switching keeps data, several independent profiles."""
import hashlib
import json

import pytest

from global_markets.smb import companies as C, store as st
from global_markets.smb.store import CustomerStore
from test_smb_store_routes import A as HA, B as BASE, C as HC, client, keyfile  # noqa: E402,F401

UA = hashlib.sha256(b"tenant-a").hexdigest()[:24]            # the user id the API derives from the bearer token
ROWS = [{"period": "2026-01", "revenue": "100"}, {"period": "2026-02", "revenue": "150"}]


def _new(client, **kw):
    body = {"name": "Beta AB", "currency": "SEK", "industry": "Retail", "country": "SE", **kw}
    r = client.post(BASE + "/companies", headers=HA, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _h(c):
    return {**HA, "X-BIAP-Company": c["id"]}


# ---------------------------------------------------------------- lazy migration: an old profile without companyType is "smb", nothing is rewritten
def test_old_profile_reads_as_smb_without_rewriting_the_file(client):
    assert client.put(BASE + "/profile", headers=HA, json={"currency": "NOK", "companyName": "Old AS", "industry": "Bakery"}).status_code == 200
    from global_markets.source_cache import data_root
    store = CustomerStore(data_root())
    key = [p for p in store.dir.glob("*.enc")][0]
    # simulate a profile saved by 0.3.35: remove the type keys from the stored file
    d = store.load(UA)
    for k in ("companyType", "sector"):
        d["profile"].pop(k, None)
    store._write(UA, d)
    before = key.read_bytes()
    prof = client.get(BASE + "/profile", headers=HA).json()
    assert prof["profile"]["companyType"] == "smb" and prof["profile"]["companyName"] == "Old AS" and prof["companyTypes"] == ["smb", "private", "listed"]
    lst = client.get(BASE + "/companies", headers=HA).json()["companies"]
    assert lst[0]["companyType"] == "smb" and lst[0]["id"] == "main"
    assert key.read_bytes() == before                                                       # reading migrated nothing on disk
    assert "companyType" not in store.get_profile(UA)


def test_old_index_entries_without_a_type_are_smb(client):
    from global_markets.source_cache import data_root
    store = CustomerStore(data_root())
    c = _new(client)
    d = store.load(UA)
    d["companies"] = [{k: v for k, v in e.items() if k not in ("companyType", "sector")} for e in d["companies"]]
    store._write(UA, d)
    d = store.load(C.scope_key(UA, c["id"]))
    d["profile"].pop("companyType", None)
    store._write(C.scope_key(UA, c["id"]), d)
    got = {x["id"]: x for x in client.get(BASE + "/companies", headers=HA).json()["companies"]}
    assert got[c["id"]]["companyType"] == "smb"


# ---------------------------------------------------------------- create / update validation
def test_create_with_each_type_and_sector_and_validation(client):
    got = {}
    for t in ("smb", "private", "listed"):
        c = _new(client, name=f"Co {t}", companyType=t, sector="Software")
        assert c["companyType"] == t and c["sector"] == "Software"
        got[t] = c
    assert _new(client, name="no type given")["companyType"] == "smb"
    prof = client.get(BASE + "/profile", headers=_h(got["listed"])).json()["profile"]
    assert prof["companyType"] == "listed" and prof["sector"] == "Software"
    lst = {c["id"]: c for c in client.get(BASE + "/companies", headers=HA).json()["companies"]}
    assert [lst[got[t]["id"]]["companyType"] for t in ("smb", "private", "listed")] == ["smb", "private", "listed"]
    for bad in ({"companyType": "public"}, {"companyType": ""}, {"companyType": "LISTED"}, {"sector": "x" * 61}):
        assert client.post(BASE + "/companies", headers=HA, json={"name": "x", "currency": "NOK", **bad}).status_code == 422
        assert client.put(f"{BASE}/companies/{got['smb']['id']}", headers=HA, json=bad).status_code == 422


def test_switching_the_type_keeps_every_saved_dataset_and_the_public_section(client):
    c = _new(client, companyType="smb")
    H = _h(c)
    assert client.put(BASE + "/datasets/kpi", headers=H, json={"rows": ROWS}).json()["saved"]
    from global_markets.source_cache import data_root
    store = CustomerStore(data_root())
    scope = C.scope_key(UA, c["id"])
    store.put_public(scope, {"listing": {"ticker": "X"}, "marker": "PUBLIC-1"})
    snapshot = json.dumps(store.load(scope)["datasets"], sort_keys=True)
    for t in ("private", "listed", "smb", "listed", "private"):
        r = client.put(f"{BASE}/companies/{c['id']}", headers=HA, json={"companyType": t})
        assert r.status_code == 200 and r.json()["companyType"] == t
        assert client.get(BASE + "/profile", headers=H).json()["profile"]["companyType"] == t
        assert json.dumps(store.load(scope)["datasets"], sort_keys=True) == snapshot            # nothing deleted, nothing changed
        assert store.get_public(scope)["marker"] == "PUBLIC-1"                                  # the stored public section stays
    assert client.post(BASE + "/compute/kpi", headers=H).json()["periods"][1]["growthPct"] == 50.0
    # a non-listed company keeps the stored section but cannot be refreshed or linked
    assert client.post(BASE + "/listed/refresh", headers=H, json={}).status_code == 422
    assert client.put(BASE + "/listed/link", headers=H, json={"country": "NO", "exchange": "EURONEXT_OSLO", "ticker": "ABG"}).status_code == 422
    assert client.get(BASE + "/listed/public", headers=H).json()["marker"] == "PUBLIC-1"


def test_profile_save_without_type_keeps_type_sector_listing_and_refresh_settings(client):
    c = _new(client, companyType="listed", sector="Energy")
    H = _h(c)
    from global_markets.source_cache import data_root
    store = CustomerStore(data_root())
    scope = C.scope_key(UA, c["id"])
    store.merge_profile(scope, {"listing": {"country": "NO", "exchange": "EURONEXT_OSLO", "ticker": "ABG"}, "refresh": {"autoRefresh": "daily"}})
    r = client.put(BASE + "/profile", headers=H, json={"currency": "SEK", "companyName": "Renamed"})
    p = r.json()["profile"]
    assert p["companyType"] == "listed" and p["sector"] == "Energy" and p["listing"]["ticker"] == "ABG" and p["refresh"]["autoRefresh"] == "daily"
    r = client.put(BASE + "/profile", headers=H, json={"currency": "SEK", "companyType": "private", "sector": "Utilities"})
    assert r.json()["profile"]["companyType"] == "private" and r.json()["profile"]["listing"]["ticker"] == "ABG"       # the link is kept when the type changes
    lst = {x["id"]: x for x in client.get(BASE + "/companies", headers=HA).json()["companies"]}
    assert lst[c["id"]]["companyType"] == "private" and lst[c["id"]]["sector"] == "Utilities"


def test_clearing_the_sector(client):
    c = _new(client, sector="Retail")
    assert client.put(f"{BASE}/companies/{c['id']}", headers=HA, json={"sector": ""}).json()["sector"] is None
    assert "sector" not in client.get(BASE + "/profile", headers=_h(c)).json()["profile"]


# ---------------------------------------------------------------- several companies are independent (data, settings, currency, history)
def test_three_company_types_are_independent_in_data_currency_settings_and_history(client):
    smb = _new(client, name="Bakery AS", currency="NOK", companyType="smb", country="NO")
    prv = _new(client, name="Private GmbH", currency="EUR", companyType="private", country="DE")
    lis = _new(client, name="Listed plc", currency="GBP", companyType="listed", country="GB")
    for c, rev in ((smb, "10"), (prv, "20"), (lis, "30")):
        assert client.put(BASE + "/datasets/kpi", headers=_h(c), json={"rows": [{"period": "2026-01", "revenue": rev}, {"period": "2026-02", "revenue": rev + "0"}]}).json()["saved"]
    got = {c["id"]: client.get(BASE + "/datasets/kpi", headers=_h(c)).json()["rows"][0]["revenue"] for c in (smb, prv, lis)}
    assert list(got.values()) == [10.0, 20.0, 30.0]
    cur = {c["id"]: client.get(BASE + "/profile", headers=_h(c)).json()["profile"]["currency"] for c in (smb, prv, lis)}
    assert list(cur.values()) == ["NOK", "EUR", "GBP"]
    # settings only on the listed one; the others have none and cannot set them
    assert client.put(BASE + "/listed/settings", headers=_h(lis), json={"autoRefresh": "weekly"}).json()["refresh"]["autoRefresh"] == "weekly"
    for other in (smb, prv):
        assert client.put(BASE + "/listed/settings", headers=_h(other), json={"autoRefresh": "daily"}).status_code == 422
        assert "refresh" not in client.get(BASE + "/profile", headers=_h(other)).json()["profile"]
    assert client.put(BASE + "/listed/settings", headers=_h(lis), json={"autoRefresh": "hourly"}).status_code == 422
    # one company's currency change does not touch the others
    done = client.put(BASE + "/profile", headers=_h(prv), json={"currency": "USD", "currencyAction": "convert", "rate": 2}).json()
    assert done["figuresConverted"] and client.get(BASE + "/datasets/kpi", headers=_h(prv)).json()["rows"][0]["revenue"] == 40.0
    assert client.get(BASE + "/datasets/kpi", headers=_h(smb)).json()["rows"][0]["revenue"] == 10.0
    assert client.get(BASE + "/datasets/kpi", headers=_h(lis)).json()["rows"][0]["revenue"] == 30.0
    assert client.get(BASE + "/profile", headers=_h(lis)).json()["profile"]["currency"] == "GBP"
    # history is per company
    assert client.post(BASE + "/compute/kpi", headers=_h(smb)).status_code == 200
    kinds = {c["id"]: [h["kind"] for h in client.get(BASE + "/history", headers=_h(c)).json()["history"]] for c in (smb, prv, lis)}
    assert "compute" in kinds[smb["id"]] and "compute" not in kinds[prv["id"]] and "compute" not in kinds[lis["id"]]
    # deleting one leaves the others
    assert client.delete(f"{BASE}/companies/{prv['id']}?confirm=true", headers=HA).json() == {"deleted": True}
    assert client.get(BASE + "/datasets/kpi", headers=_h(lis)).json()["rows"][0]["revenue"] == 30.0


def test_another_account_cannot_reach_a_listed_company(client):
    c = _new(client, companyType="listed")
    from global_markets.source_cache import data_root
    store = CustomerStore(data_root())
    scope = C.scope_key(UA, c["id"])
    store.put_public(scope, {"listing": {"ticker": "ABG"}, "marker": "PUBLIC-A"})
    foreign = {**HC, "X-BIAP-Company": c["id"]}
    for m, path, body in (("GET", "/listed/public", None), ("GET", "/listed/history?years=3", None), ("POST", "/listed/refresh", {}), ("POST", "/listed/populate", {}),
                          ("PUT", "/listed/settings", {"autoRefresh": "daily"}), ("PUT", "/listed/link", {"country": "NO", "exchange": "EURONEXT_OSLO", "ticker": "ABG"})):
        r = client.request(m, BASE + path, headers=foreign, json=body) if body is not None else client.request(m, BASE + path, headers=foreign)
        assert r.status_code == 404, (m, path, r.status_code)
        r = client.request(m, BASE + path, json=body) if body is not None else client.request(m, BASE + path)
        assert r.status_code == 401, (m, path)
    # the other account's own main company has no public section at all
    other = client.get(BASE + "/listed/public", headers=HC).json()
    assert other.get("marker") is None and other["listing"] is None
