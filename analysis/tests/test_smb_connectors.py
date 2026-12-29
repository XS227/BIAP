"""Tripletex / Fiken read-only connectors: only allow-listed hosts and GET, no credential in errors or repr, OAuth state check. All traffic is a mock."""
import pytest

from global_markets.accounting import readers as r
from global_markets.smb import importer


class Mock:
    def __init__(self, *answers):
        self.calls, self.answers = [], list(answers)

    def __call__(self, method, url, headers, params, form):
        self.calls.append((method, url, dict(headers), params, form))
        return self.answers.pop(0) if self.answers else (200, {})


def test_tripletex_session_then_reads_only_get(monkeypatch):
    t = Mock((200, {"value": {"token": "SESSION-SECRET"}}), (200, {"values": [{"number": 1920, "name": "Bank"}]}), (200, {"values": [{"account": {"number": 1920, "name": "Bank"}, "balanceOut": 1000.5}]}))
    c = r.TripletexReader("CONSUMER-SECRET", "EMPLOYEE-SECRET", transport=t)
    c.open_session()
    assert c.accounts() == [{"code": "1920", "name": "Bank"}]
    assert c.balances("2025-01-01", "2025-12-31") == [{"code": "1920", "name": "Bank", "balance": 1000.5}]
    methods = [m for m, *_ in t.calls]
    assert methods == ["PUT", "GET", "GET"]                                   # the handshake is the only non-GET and creates no accounting data
    assert all(u.startswith("https://api-test.tripletex.tech/v2/") for _, u, *_ in t.calls)
    assert t.calls[1][2]["Authorization"].startswith("Basic ")


def test_tripletex_refuses_production_and_unopened_sessions():
    with pytest.raises(r.ConnectorError):
        r.TripletexReader("a", "b", base="https://tripletex.no/v2")
    with pytest.raises(r.ConnectorError, match="open_session"):
        r.TripletexReader("a", "b", transport=Mock()).accounts()


def test_no_credential_ever_appears_in_repr_or_errors():
    t = Mock((200, {"value": {"token": "SESSION-SECRET"}}), (403, None))
    c = r.TripletexReader("CONSUMER-SECRET", "EMPLOYEE-SECRET", transport=t)
    c.open_session()
    with pytest.raises(r.ConnectorError) as e:
        c.accounts()
    for text in (repr(c.__dict__), str(e.value), repr(r._Secret("TOP-SECRET"))):
        for secret in ("CONSUMER-SECRET", "EMPLOYEE-SECRET", "SESSION-SECRET", "TOP-SECRET"):
            assert secret not in text


@pytest.mark.parametrize("status,exc", [(429, r.Transient), (503, r.Transient), (401, r.ConnectorError), (404, r.ConnectorError)])
def test_status_mapping(status, exc):
    c = r.TripletexReader("a", "b", transport=Mock((200, {"value": {"token": "s"}}), (status, None)))
    c.open_session()
    with pytest.raises(exc):
        c.accounts()


def test_only_get_and_allow_listed_hosts_can_be_requested():
    for method, url in (("POST", "https://api.fiken.no/api/v2/x"), ("DELETE", "https://api.fiken.no/api/v2/x"), ("GET", "https://evil.example/x"), ("GET", "http://api.fiken.no/x")):
        with pytest.raises(r.ConnectorError):
            r._check(method, url)
    r._check("GET", "https://api.fiken.no/api/v2/x")


def test_fiken_needs_an_allow_listed_test_company(monkeypatch):
    monkeypatch.delenv("BIAP_FIKEN_TEST_COMPANY_SLUGS", raising=False)
    with pytest.raises(r.ConnectorError, match="allow-list"):
        r.FikenReader("tok", "real-company")
    monkeypatch.setenv("BIAP_FIKEN_TEST_COMPANY_SLUGS", "demo-co, other")
    t = Mock((200, [{"accountCode": "1920", "name": "Bank"}]), (200, [{"accountCode": "1920", "name": "Bank", "balance": 250050}]))
    c = r.FikenReader("tok", "demo-co", transport=t)
    assert c.accounts("2025-12-31") == [{"code": "1920", "name": "Bank"}]
    assert c.balances("2025-12-31")[0]["balance"] == 2500.5                  # minor units converted
    assert [m for m, *_ in t.calls] == ["GET", "GET"] and t.calls[0][2]["Authorization"] == "Bearer tok"


def test_fiken_oauth_state_and_token_exchange():
    t = Mock((200, {"access_token": "ACCESS", "expires_in": 3600}))
    o = r.FikenOAuth("cid", "CLIENT-SECRET", "https://app.example.test/cb", transport=t)
    url, state = o.authorize_url()
    assert url.startswith(r.FIKEN_AUTHORIZE) and f"state={state}" in url and "CLIENT-SECRET" not in url
    with pytest.raises(r.ConnectorError, match="state"):
        o.exchange_code("code", "forged", state)
    token = o.exchange_code("code", state, state)
    assert token.get() == "ACCESS" and repr(token) == "<secret>"
    assert t.calls[0][0] == "POST" and t.calls[0][1] == r.FIKEN_TOKEN


def test_token_expiry_fails_closed(monkeypatch):
    s = r._Secret("x", ttl=1)
    monkeypatch.setattr(r.time, "time", lambda: s.expires + 1)
    with pytest.raises(r.ConnectorError, match="expired"):
        s.get()


def test_balances_become_a_risk_proposal_that_needs_confirmation():
    b = [{"code": "1920", "balance": 260000.0}, {"code": "1500", "balance": 690000.0}, {"code": "1200", "balance": 1150000.0}, {"code": "2000", "balance": -850000.0},
         {"code": "2400", "balance": -620000.0}, {"code": "2220", "balance": -630000.0}]
    p = r.risk_proposal(b, period="2025")
    f = p["fields"]
    assert f["current_assets"] == 950000 and f["total_assets"] == 2100000 and f["total_equity"] == 850000
    assert f["current_liabilities"] == 620000 and f["total_liabilities"] == 1250000
    assert p["confirmationRequired"] is True and p["stillMissing"] == ["retained_earnings", "operating_income"]
    # the proposal flows through the normal importer, which names what is still missing
    res = importer.from_records("risk", [f])
    assert not res["ok"] and set(res["missingColumns"]) == {"retained_earnings", "operating_income"}


def test_the_module_never_calls_the_network_by_itself():
    import inspect
    src = inspect.getsource(r)
    assert "anthropic" not in src.lower() and src.count("requests.request(") == 1
