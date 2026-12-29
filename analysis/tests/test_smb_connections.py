"""Accounting connections (Fiken, Fortnox, e-conomic, Tripletex): OAuth state, encrypted token storage, refresh, disconnect, read-only import. All traffic is a mock."""
import os
import urllib.parse

import pytest
from fastapi.testclient import TestClient

from global_markets.accounting import connections as cn, readers as r
from global_markets.smb import store as st

SECRET = "SUPER-SECRET-VALUE"
ENV = {"BIAP_FIKEN_CLIENT_ID": "fid", "BIAP_FIKEN_CLIENT_SECRET": SECRET, "BIAP_FIKEN_REDIRECT_URI": "https://example.test/global/smb/connections/fiken/callback",
       "BIAP_FORTNOX_CLIENT_ID": "xid", "BIAP_FORTNOX_CLIENT_SECRET": SECRET, "BIAP_FORTNOX_REDIRECT_URI": "https://example.test/global/smb/connections/fortnox/callback",
       "BIAP_ECONOMIC_APP_SECRET_TOKEN": SECRET, "BIAP_ECONOMIC_APP_PUBLIC_TOKEN": "pub", "BIAP_ECONOMIC_REDIRECT_URI": "https://example.test/global/smb/connections/e-conomic/callback",
       "BIAP_TRIPLETEX_CONSUMER_TOKEN": SECRET, "BIAP_FIKEN_TEST_COMPANY_SLUGS": "test-co"}


class Mock:
    def __init__(self, *answers):
        self.calls, self.answers = [], list(answers)

    def __call__(self, method, url, headers, params, form):
        self.calls.append((method, url, dict(headers), params, form))
        return self.answers.pop(0) if self.answers else (200, {})


@pytest.fixture()
def env(monkeypatch):
    for k, v in ENV.items():
        monkeypatch.setenv(k, v)


@pytest.fixture()
def store(tmp_path):
    k = tmp_path / "master.key"
    k.write_text(st.generate_key_text())
    os.chmod(k, 0o600)
    return st.CustomerStore(tmp_path / "data", k)


def svc(store, *answers, now=lambda: 1_000_000.0):
    t = Mock(*answers)
    return cn.ConnectionService(store, transport=t, now=now), t


def begin(service, provider="fiken", user="u1"):
    url = service.start(user, provider)["authorizeUrl"]
    return urllib.parse.parse_qs(urllib.parse.urlsplit(url).query), url


# ---------------------------------------------------------------- configuration
def test_nothing_is_configured_without_env_and_no_value_is_ever_returned(store, monkeypatch):
    for k in ENV:
        monkeypatch.delenv(k, raising=False)
    s, _ = svc(store)
    rows = {x["provider"]: x for x in s.status("u1")}
    assert [x["provider"] for x in s.status("u1")] == ["tripletex", "fiken", "fortnox", "e-conomic"]
    assert not any(x["configured"] or x["connected"] for x in rows.values())
    with pytest.raises(r.ConnectorError, match="not set up"):
        s.start("u1", "fiken")
    assert cn.missing_env("fiken") == ["BIAP_FIKEN_CLIENT_ID", "BIAP_FIKEN_CLIENT_SECRET", "BIAP_FIKEN_REDIRECT_URI"]


def test_status_shows_configured_but_never_a_secret(store, env):
    s, _ = svc(store)
    assert all(x["configured"] and not x["connected"] and x["readOnly"] for x in s.status("u1"))
    assert SECRET not in repr(s.status("u1"))


# ---------------------------------------------------------------- authorization-code flow with state
def test_fiken_authorize_url_has_state_client_and_redirect(store, env):
    s, _ = svc(store)
    q, url = begin(s)
    assert url.startswith(r.FIKEN_AUTHORIZE) and q["response_type"] == ["code"] and q["client_id"] == ["fid"] and q["redirect_uri"] == [ENV["BIAP_FIKEN_REDIRECT_URI"]]
    assert len(q["state"][0]) >= 30 and SECRET not in url


def test_callback_stores_tokens_encrypted_and_returns_the_right_user(store, env):
    s, t = svc(store, (200, {"access_token": "ACCESS-1", "refresh_token": "REFRESH-1", "expires_in": 3600}))
    q, _ = begin(s)
    assert s.callback("fiken", {"code": "CODE", "state": q["state"][0]}) == "u1"
    m, url, headers, _, form = t.calls[0]
    assert (m, url) == ("POST", r.FIKEN_TOKEN) and form["grant_type"] == "authorization_code" and form["code"] == "CODE"
    assert headers["Authorization"].startswith("Basic ") and SECRET not in str(form)       # secret travels only in the Basic header
    raw = b"".join(p.read_bytes() for p in store.dir.rglob("*.enc"))
    assert b"ACCESS-1" not in raw and b"REFRESH-1" not in raw
    assert store.get_connection("u1", "fiken")["access"] == "ACCESS-1"
    listed = store.list_connections("u1")["fiken"]
    assert "access" not in listed and "refresh" not in listed and listed["connectedAt"]
    assert next(x for x in s.status("u1") if x["provider"] == "fiken")["connected"] is True
    assert store.get_connection("other-user", "fiken") is None


def test_state_is_single_use_bound_to_provider_and_expires(store, env):
    s, _ = svc(store, (200, {"access_token": "A", "expires_in": 100}))
    q, _ = begin(s)
    state = q["state"][0]
    with pytest.raises(r.ConnectorError):                                       # wrong provider consumes it
        s.callback("fortnox", {"code": "c", "state": state})
    with pytest.raises(r.ConnectorError, match="state"):                        # and it is gone
        s.callback("fiken", {"code": "c", "state": state})
    with pytest.raises(r.ConnectorError, match="state"):
        s.callback("fiken", {"code": "c", "state": "forged"})
    q2, _ = begin(s)
    old = store.dir / "oauth-state"
    for p in old.glob("*.enc"):
        os.utime(p, None)
    late, _t = svc(store, now=lambda: 1_000_000.0)
    import time as _time
    real = _time.time
    try:
        _time.time = lambda: real() + 3600                                      # ten minutes have long passed
        with pytest.raises(r.ConnectorError, match="state"):
            late.callback("fiken", {"code": "c", "state": q2["state"][0]})
    finally:
        _time.time = real


def test_provider_error_in_callback_stores_nothing(store, env):
    s, t = svc(store)
    q, _ = begin(s)
    with pytest.raises(r.ConnectorError, match="not granted"):
        s.callback("fiken", {"error": "access_denied", "state": q["state"][0]})
    assert store.get_connection("u1", "fiken") is None and t.calls == []


# ---------------------------------------------------------------- refresh and disconnect
def connected(store, s_answers, *, expires=1_000_000.0 + 30, provider="fiken"):
    s, t = svc(store, *s_answers)
    store.put_connection("u1", provider, {"access": "OLD", "refresh": "R-OLD", "expiresAt": expires, "connectedAt": "x"})
    return s, t


def test_valid_token_is_reused_and_expiring_token_is_refreshed_with_rotation(store, env):
    s, t = connected(store, [], expires=1_000_000.0 + 3000)
    assert s.access_token("u1", "fiken") == "OLD" and t.calls == []
    s, t = connected(store, [(200, {"access_token": "NEW", "refresh_token": "R-NEW", "expires_in": 3600})])
    assert s.access_token("u1", "fiken") == "NEW"
    assert t.calls[0][4] == {"grant_type": "refresh_token", "refresh_token": "R-OLD"}
    rec = store.get_connection("u1", "fiken")
    assert rec["refresh"] == "R-NEW" and rec["access"] == "NEW" and rec["expiresAt"] > 1_000_000.0 + 3000


def test_refresh_refused_marks_reconnect_but_an_outage_does_not(store, env):
    s, _ = connected(store, [(400, {"error": "invalid_grant"})])
    with pytest.raises(r.ConnectorError, match="connect again"):
        s.access_token("u1", "fiken")
    assert store.get_connection("u1", "fiken")["needsReconnect"] is True
    assert next(x for x in s.status("u1") if x["provider"] == "fiken")["needsReconnect"] is True
    with pytest.raises(r.ConnectorError, match="not connected"):
        s.access_token("u1", "fiken")
    s2, _ = connected(store, [(503, None)])
    with pytest.raises(r.Transient):
        s2.access_token("u1", "fiken")
    assert not store.get_connection("u1", "fiken").get("needsReconnect")


def test_disconnect_deletes_tokens(store, env):
    s, _ = connected(store, [], expires=2_000_000.0)
    assert s.disconnect("u1", "fiken") is True and store.get_connection("u1", "fiken") is None and s.disconnect("u1", "fiken") is False
    assert b"OLD" not in b"".join(p.read_bytes() for p in store.dir.glob("*.enc"))


# ---------------------------------------------------------------- the other providers
def test_fortnox_url_uses_scopes_and_offline_access(store, env, monkeypatch):
    s, _ = svc(store)
    q, url = begin(s, "fortnox")
    assert url.startswith("https://apps.fortnox.se/oauth-v1/auth") and q["scope"] == ["companyinformation bookkeeping"] and q["access_type"] == ["offline"]
    monkeypatch.setenv("BIAP_FORTNOX_SCOPES", "companyinformation")
    assert begin(s, "fortnox")[0]["scope"] == ["companyinformation"]


def test_economic_grant_token_flow_has_no_oauth_and_is_verified_with_self(store, env):
    s, t = svc(store, (200, {"companyName": "Test ApS", "baseCurrency": "DKK"}))
    q, url = begin(s, "e-conomic")
    assert url.startswith("https://secure.e-conomic.com/") and q["appPublicToken"] == ["pub"] and SECRET not in url
    state = urllib.parse.parse_qs(urllib.parse.urlsplit(q["redirectUrl"][0]).query)["state"][0]
    assert s.callback("e-conomic", {"token": "GRANT-1", "state": state}) == "u1"
    m, url, headers, *_ = t.calls[0]
    assert m == "GET" and url == "https://restapi.e-conomic.com/self" and headers["X-AgreementGrantToken"] == "GRANT-1" and headers["X-AppSecretToken"] == SECRET
    assert b"GRANT-1" not in b"".join(p.read_bytes() for p in store.dir.glob("*.enc"))


def test_tripletex_has_no_browser_step_the_employee_token_is_checked_then_stored_encrypted(store, env):
    s, t = svc(store, (200, {"value": {"token": "SESSION"}}))
    assert s.start("u1", "tripletex", employee_token="EMP-1") == {"connected": True}
    assert t.calls[0][0] == "PUT" and "api-test.tripletex.tech" in t.calls[0][1]
    assert b"EMP-1" not in b"".join(p.read_bytes() for p in store.dir.glob("*.enc")) and store.get_connection("u1", "tripletex")["employeeToken"] == "EMP-1"
    with pytest.raises(r.ConnectorError, match="employee token"):
        svc(store)[0].start("u1", "tripletex")


# ---------------------------------------------------------------- read-only import -> proposals
BAL_NO = [{"accountCode": "1920", "name": "Bank", "balance": 30000000}, {"accountCode": "1500", "name": "Kunder", "balance": 20000000}, {"accountCode": "1200", "name": "Maskiner", "balance": 40000000},
          {"accountCode": "2050", "name": "Annen EK", "balance": -25000000}, {"accountCode": "2000", "name": "Aksjekapital", "balance": -10000000},
          {"accountCode": "2400", "name": "Leverandorgjeld", "balance": -30000000}, {"accountCode": "2200", "name": "Langsiktig", "balance": -25000000},
          {"accountCode": "3000", "name": "Salg", "balance": -120000000}, {"accountCode": "4000", "name": "Varekost", "balance": 50000000}, {"accountCode": "5000", "name": "Lonn", "balance": 40000000}]


def test_fiken_import_builds_risk_and_kpi_proposals_with_get_only(store, env):
    s, t = connected(store, [(200, BAL_NO), (200, BAL_NO)], expires=2_000_000.0)
    p = s.import_proposal("u1", "fiken", "risk", period="2025", company="test-co")
    f = p["fields"]
    assert p["confirmationRequired"] is True and p["provider"] == "fiken"
    assert (f["current_assets"], f["total_assets"], f["total_equity"], f["current_liabilities"]) == (500000.0, 900000.0, 350000.0, 300000.0)
    assert f["operating_income"] == 300000.0 and f["revenue"] == 1200000.0 and f["retained_earnings"] == 250000.0 and p["stillMissing"] == []
    k = s.import_proposal("u1", "fiken", "kpi", period="2025", company="test-co")
    assert k["fields"] == {"period": "2025", "currency": "NOK", "revenue": 1200000.0, "costs": 900000.0}
    assert all(m == "GET" for m, *_ in t.calls) and all(u.startswith("https://api.fiken.no/") for _, u, *_ in t.calls)
    assert store.get_dataset("u1", "risk") is None                              # nothing is saved by an import


def test_fiken_company_must_be_on_the_allow_list(store, env):
    s, _ = connected(store, [], expires=2_000_000.0)
    with pytest.raises(r.ConnectorError, match="allow-list"):
        s.import_proposal("u1", "fiken", "risk", period="2025", company="someone-else")


def test_fortnox_import_uses_the_financial_year_and_bas_ranges(store, env):
    rows = {"Accounts": [{"Number": 1930, "Description": "Bank", "BalanceCarriedForward": 400000}, {"Number": 2091, "Description": "Balanserat", "BalanceCarriedForward": -150000},
                         {"Number": 2000, "Description": "EK", "BalanceCarriedForward": -50000}, {"Number": 2440, "Description": "Skulder", "BalanceCarriedForward": -200000}]}
    s, t = connected(store, [(200, {"FinancialYears": [{"Id": 7, "FromDate": "2025-01-01", "ToDate": "2025-12-31"}]}), (200, rows)], expires=2_000_000.0, provider="fortnox")
    p = s.import_proposal("u1", "fortnox", "risk", period="2025")
    assert p["fields"]["currency"] == "SEK" and p["fields"]["retained_earnings"] == 150000.0 and p["fields"]["total_equity"] == 200000.0
    assert [x[0] for x in t.calls] == ["GET", "GET"] and t.calls[1][3] == {"financialyear": 7}
    with pytest.raises(r.ConnectorError, match="no financial year"):
        connected(store, [(200, {"FinancialYears": []})], expires=2_000_000.0, provider="fortnox")[0].import_proposal("u1", "fortnox", "risk", period="2025")


def test_economic_import_makes_no_automatic_mapping(store, env):
    s, t = svc(store, (200, {"collection": [{"accountNumber": 1000, "name": "x", "balance": 5}]}))
    store.put_connection("u1", "e-conomic", {"grantToken": "G", "connectedAt": "x"})
    p = s.import_proposal("u1", "e-conomic", "risk", period="2025")
    assert p["fields"] == {"period": "2025", "currency": "DKK"} and p["balancesRead"] == 1 and t.calls[0][0] == "GET"


def test_import_rejects_other_modules_bad_periods_and_unknown_providers(store, env):
    s, _ = connected(store, [], expires=2_000_000.0)
    for args in (("fiken", "pricing", "2025"), ("fiken", "risk", "25")):
        with pytest.raises(r.ConnectorError):
            s.import_proposal("u1", *args[:2], period=args[2], company="test-co")
    with pytest.raises(r.ConnectorError, match="unknown provider"):
        s.disconnect("u1", "xero")


def test_no_posting_or_payment_path_exists():
    import inspect
    src = inspect.getsource(r)
    for banned in ("\"DELETE\"", "\"PATCH\"", "payment", "/vouchers", "/postings", "/invoices", "createDraft"):
        assert banned not in src, banned
    methods = {m for m in ("GET", "PUT", "POST") if f'"{m}"' in src or f"_check(\"{m}\"" in src}
    assert methods <= {"GET", "PUT", "POST"}                                    # PUT = Tripletex session handshake, POST = OAuth token exchange only


# ---------------------------------------------------------------- routes
@pytest.fixture()
def api(tmp_path, monkeypatch, env):
    k = tmp_path / "master.key"
    k.write_text(st.generate_key_text())
    os.chmod(k, 0o600)
    monkeypatch.setenv("SMB_MODULES_ENABLED", "1")
    monkeypatch.setenv("BIAP_SMB_MASTER_KEY_FILE", str(k))
    monkeypatch.setenv("BIAP_GLOBAL_DATA_DIR", str(tmp_path / "data"))
    import global_api_server
    return TestClient(global_api_server.app)


A = {"Authorization": "Bearer tenant-a"}


def test_routes_status_start_callback_delete(api, monkeypatch):
    t = Mock((200, {"access_token": "ACC", "refresh_token": "REF", "expires_in": 3600}))
    import global_smb_routes as routes
    monkeypatch.setattr(routes, "_service", lambda: cn.ConnectionService(routes._store(), transport=t))
    assert api.get("/global/smb/connections").status_code == 401
    body = api.get("/global/smb/connections", headers=A).json()
    assert body["readOnly"] is True and [c["provider"] for c in body["connections"]] == ["tripletex", "fiken", "fortnox", "e-conomic"] and SECRET not in str(body)
    url = api.post("/global/smb/connections/fiken/start", json={}, headers=A).json()["authorizeUrl"]
    state = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["state"][0]
    bad = api.get("/global/smb/connections/fiken/callback", params={"code": "c", "state": "nope"})
    assert bad.status_code == 400 and "nope" not in bad.text                    # nothing from the request is reflected
    ok = api.get("/global/smb/connections/fiken/callback", params={"code": "c", "state": state})
    assert ok.status_code == 200 and "Connected" in ok.text
    assert [c for c in api.get("/global/smb/connections", headers=A).json()["connections"] if c["provider"] == "fiken"][0]["connected"] is True
    other = api.get("/global/smb/connections", headers={"Authorization": "Bearer tenant-b"}).json()["connections"]
    assert not any(c["connected"] for c in other)                               # another customer sees nothing
    assert api.delete("/global/smb/connections/fiken", headers=A).json()["deleted"] is True
    assert api.get("/global/smb/connections/xero/callback", params={"state": "x"}).status_code == 404
    assert api.post("/global/smb/connections/xero/start", json={}, headers=A).status_code == 404


def test_routes_are_off_when_the_flag_is_off(api, monkeypatch):
    monkeypatch.delenv("SMB_MODULES_ENABLED")
    assert api.get("/global/smb/connections", headers=A).status_code == 404
    assert api.get("/global/smb/connections/fiken/callback", params={"state": "x"}).status_code == 404


def test_accounting_figures_must_be_confirmed_before_they_are_saved(api):
    row = {"period": "2025", "currency": "NOK", "current_assets": "1", "current_liabilities": "1", "retained_earnings": "1", "operating_income": "1", "total_equity": "1", "total_assets": "2", "total_liabilities": "1"}
    assert api.put("/global/smb/datasets/risk", json={"rows": [row], "source": "accounting"}, headers=A).status_code == 422
    assert api.put("/global/smb/datasets/risk", json={"rows": [row], "source": "accounting", "confirmed": True}, headers=A).json()["saved"] is True


# ---------------------------------------------------------------- status extras, companies, selection, sync, error mapping
FIKEN_COMPANIES = [{"name": "Test AS", "slug": "test-co", "organizationNumber": "999888777"}, {"name": "Real AS", "slug": "real-co", "organizationNumber": "111"}]


def test_status_has_last_sync_company_sandbox_and_only_names_of_missing_env(store, monkeypatch, env):
    monkeypatch.delenv("BIAP_FORTNOX_CLIENT_SECRET")
    s, _ = svc(store)
    rows = {x["provider"]: x for x in s.status("u1")}
    assert all(x["lastSyncAt"] is None and x["company"] is None for x in rows.values())
    assert all(isinstance(x["sandbox"]["available"], bool) and x["sandbox"]["note"] for x in rows.values())
    assert rows["fortnox"]["credentialsMissing"] == ["BIAP_FORTNOX_CLIENT_SECRET"] and rows["fiken"]["credentialsMissing"] == []
    assert SECRET not in repr(rows) and "http" not in " ".join(x["sandbox"]["note"] for x in rows.values())


def test_companies_for_each_provider_with_get_only(store, env):
    s, t = connected(store, [(200, FIKEN_COMPANIES)], expires=2_000_000.0)
    assert s.companies("u1", "fiken") == [{"id": "test-co", "name": "Test AS", "orgNumber": "999888777"}]          # only allow-listed test companies
    assert t.calls[0][0] == "GET" and t.calls[0][1] == "https://api.fiken.no/api/v2/companies"
    store.put_connection("u1", "tripletex", {"employeeToken": "E", "connectedAt": "x"})
    s, t = svc(store, (200, {"value": {"token": "S"}}), (200, {"value": {"companyId": 77}}), (200, {"value": {"name": "Trip AS", "organizationNumber": "123456789"}}))
    assert s.companies("u1", "tripletex") == [{"id": "77", "name": "Trip AS", "orgNumber": "123456789"}]
    assert [m for m, *_ in t.calls] == ["PUT", "GET", "GET"]
    s, t = connected(store, [(200, {"CompanyInformation": {"CompanyName": "Fort AB", "OrganizationNumber": "556677-8899", "DatabaseNumber": 5}})], expires=2_000_000.0, provider="fortnox")
    assert s.companies("u1", "fortnox") == [{"id": "5", "name": "Fort AB", "orgNumber": "556677-8899"}]
    store.put_connection("u1", "e-conomic", {"grantToken": "G", "connectedAt": "x"})
    s, t = svc(store, (200, {"agreementNumber": 9, "companyName": "Eco ApS", "company": {"vatNumber": "12345678"}}))
    assert s.companies("u1", "e-conomic") == [{"id": "9", "name": "Eco ApS", "orgNumber": "12345678"}]
    assert t.calls[0][1] == "https://restapi.e-conomic.com/self"


def test_select_company_is_validated_stored_encrypted_and_shown_in_status(store, env):
    s, _ = connected(store, [(200, FIKEN_COMPANIES)], expires=2_000_000.0)
    with pytest.raises(r.ConnectorError, match="allow-list"):
        s.select_company("u1", "fiken", "real-co")                               # not on BIAP_FIKEN_TEST_COMPANY_SLUGS: refused before any call
    s, _ = connected(store, [(200, FIKEN_COMPANIES)], expires=2_000_000.0)
    assert s.select_company("u1", "fiken", "test-co") == {"id": "test-co", "name": "Test AS"}
    row = next(x for x in s.status("u1") if x["provider"] == "fiken")
    assert row["company"] == {"id": "test-co", "name": "Test AS"} and row["connected"] is True
    assert store.get_connection("u1", "fiken")["access"] == "OLD"               # the token record is kept
    s, _ = connected(store, [(200, [])], expires=2_000_000.0)
    with pytest.raises(r.ConnectorError, match="not available"):
        s.select_company("u1", "fiken", "test-co")
    with pytest.raises(r.NotConnected):
        svc(store)[0].companies("u2", "fiken")


def test_sync_uses_the_selected_company_records_last_sync_and_saves_nothing(store, env):
    s, t = connected(store, [(200, FIKEN_COMPANIES), (200, BAL_NO)], expires=2_000_000.0)
    s.select_company("u1", "fiken", "test-co")
    assert next(x for x in s.status("u1") if x["provider"] == "fiken")["lastSyncAt"] is None
    p = s.sync("u1", "fiken", "kpi", period="2025")                              # no company argument: the selection is used
    assert p["confirmationRequired"] is True and t.calls[-1][1].startswith("https://api.fiken.no/api/v2/companies/test-co/")
    assert next(x for x in s.status("u1") if x["provider"] == "fiken")["lastSyncAt"] == "1970-01-12T13:46:40Z"
    assert store.get_dataset("u1", "kpi") is None
    s2, _ = connected(store, [(200, [])], expires=2_000_000.0)
    store.put_connection("u1", "fiken", {**store.get_connection("u1", "fiken"), "lastSyncAt": "before"})
    with pytest.raises(r.ConnectorError, match="no balances"):
        s2.import_proposal("u1", "fiken", "kpi", period="2025", company="test-co")
    assert store.get_connection("u1", "fiken")["lastSyncAt"] == "before"         # a failed import does not count as a synchronisation


def test_refused_access_marks_reconnect_in_the_store(store, env):
    s, _ = connected(store, [(401, None)], expires=2_000_000.0)
    with pytest.raises(r.AuthRefused):
        s.companies("u1", "fiken")
    assert next(x for x in s.status("u1") if x["provider"] == "fiken")["needsReconnect"] is True


import hashlib
UID_A = hashlib.sha256(b"tenant-a").hexdigest()[:24]            # the user id the test token maps to


@pytest.fixture()
def rapi(api, monkeypatch):
    import global_smb_routes as routes
    holder = {"t": Mock()}
    monkeypatch.setattr(routes, "_service", lambda: cn.ConnectionService(routes._store(), transport=holder["t"], now=lambda: 1_000_000.0))
    return api, holder, routes


def test_routes_companies_select_sync_and_status(rapi):
    api, holder, routes = rapi
    base = "/global/smb/connections/fiken"
    assert api.get(base + "/companies", headers=A).status_code == 409                       # not connected
    routes._store().put_connection(UID_A, "fiken", {"access": "T", "refresh": "R", "expiresAt": 2_000_000.0, "connectedAt": "x"})
    holder["t"] = Mock((200, FIKEN_COMPANIES))
    assert api.get(base + "/companies", headers=A).json() == {"companies": [{"id": "test-co", "name": "Test AS", "orgNumber": "999888777"}]}
    holder["t"] = Mock((200, FIKEN_COMPANIES))
    assert api.post(base + "/select", json={"company": "test-co"}, headers=A).json() == {"company": {"id": "test-co", "name": "Test AS"}}
    holder["t"] = Mock((200, FIKEN_COMPANIES))
    assert api.post(base + "/select", json={"company": "real-co"}, headers=A).status_code == 422
    holder["t"] = Mock((200, BAL_NO))
    out = api.post(base + "/sync", json={"module": "risk", "period": "2025"}, headers=A)
    assert out.status_code == 200 and out.json()["confirmationRequired"] is True and out.json()["fields"]["total_assets"] == 900000.0
    fk = next(c for c in api.get("/global/smb/connections", headers=A).json()["connections"] if c["provider"] == "fiken")
    assert fk["lastSyncAt"] == "1970-01-12T13:46:40Z" and fk["company"]["id"] == "test-co" and "access" not in fk
    assert api.get("/global/smb/datasets", headers=A).json()["datasets"] == {}               # nothing is saved by a sync
    assert api.post(base + "/sync", json={"module": "pricing"}, headers=A).status_code == 422
    assert api.get(base + "/companies").status_code == 401
    assert api.get(base + "/companies", headers={"Authorization": "Bearer tenant-b"}).status_code == 409      # another customer is not connected


def test_routes_error_mapping_outage_refusal_and_missing_credentials(rapi, monkeypatch):
    api, holder, routes = rapi
    base = "/global/smb/connections/fiken"
    routes._store().put_connection(UID_A, "fiken", {"access": "T", "refresh": "R", "expiresAt": 2_000_000.0, "connectedAt": "x"})
    holder["t"] = Mock((503, None))
    out = api.get(base + "/companies", headers=A)
    assert out.status_code == 502 and "not reachable" in out.json()["detail"]
    assert next(c for c in api.get("/global/smb/connections", headers=A).json()["connections"] if c["provider"] == "fiken")["connected"] is True       # an outage keeps the connection
    holder["t"] = Mock((403, None))
    out = api.get(base + "/companies", headers=A)
    body = out.json()
    assert out.status_code == 422 and body["needsReconnect"] is True and "reconnect" in body["detail"]
    assert next(c for c in api.get("/global/smb/connections", headers=A).json()["connections"] if c["provider"] == "fiken")["needsReconnect"] is True
    for name in ("BIAP_FIKEN_CLIENT_ID", "BIAP_FIKEN_CLIENT_SECRET"):
        monkeypatch.delenv(name)
    for method, path, body in (("get", "/companies", None), ("post", "/start", {}), ("post", "/sync", {"module": "kpi"}), ("post", "/select", {"company": "x"})):
        res = getattr(api, method)(base + path, headers=A, **({"json": body} if body is not None else {}))
        assert res.status_code == 503 and res.json()["missingEnv"] == ["BIAP_FIKEN_CLIENT_ID", "BIAP_FIKEN_CLIENT_SECRET"], path
        assert SECRET not in res.text and "fid" not in res.text


# ---------------------------------------------------------------- honest rows for systems without a connector (v0.3.33)
def test_unverified_systems_are_listed_as_not_connected_and_never_simulated(store, env):
    real = {r["provider"] for r in cn.ConnectionService(store).status("u")}
    assert real == {"tripletex", "fiken", "fortnox", "e-conomic"}          # the real read-only connectors are unchanged
    rows = {r["provider"]: r for r in cn.ConnectionService.unverified_status()}
    assert set(rows) == {"visma", "other", "sipress"}
    for p, r in rows.items():
        assert r["connected"] is False and r["configured"] is False and r["status"] == "Not connected" and r["available"] is False
        assert p not in cn.PROVIDERS                      # no start/import/callback exists for them
    assert "no verified public API documentation; not built" in rows["sipress"]["note"]
    assert SECRET not in str(rows)


def test_unverified_providers_have_no_endpoints(env, monkeypatch, tmp_path):
    k = tmp_path / "master.key"
    k.write_text(st.generate_key_text())
    os.chmod(k, 0o600)
    monkeypatch.setenv("BIAP_GLOBAL_DATA_DIR", str(tmp_path / "gdata"))
    monkeypatch.setenv("SMB_MODULES_ENABLED", "1")
    monkeypatch.setenv(st.KEY_ENV, str(k))
    from global_api_server import app
    c = TestClient(app)
    h = {"Authorization": "Bearer t"}
    body = c.get("/global/smb/connections", headers=h).json()
    assert {x["provider"] for x in body["notConnectedSystems"]} == {"visma", "other", "sipress"}
    assert all(x["status"] == "Not connected" for x in body["notConnectedSystems"])
    for p in ("visma", "other", "sipress"):
        assert c.post(f"/global/smb/connections/{p}/start", headers=h, json={}).status_code == 404
