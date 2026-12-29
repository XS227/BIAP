"""GET /global/smb/workspaces: research is licence-gated on the server by the BIAP_RESEARCH_USER_IDS setting (names only; values are never returned)."""
import hashlib

from test_smb_e2e_fixtures import A, B, C, client  # noqa: F401


def uid(token):
    return hashlib.sha256(token.encode()).hexdigest()[:24]


def by_id(resp):
    return {w["id"]: w for w in resp.json()["workspaces"]}


def test_three_workspaces_and_default(client, monkeypatch):
    monkeypatch.delenv("BIAP_RESEARCH_USER_IDS", raising=False)
    r = client.get(f"{B}/workspaces", headers=A)
    assert r.status_code == 200 and r.json()["default"] == "markets"
    w = by_id(r)
    assert list(w) == ["markets", "smb", "research"]
    assert w["markets"]["allowed"] and w["smb"]["allowed"] and not w["research"]["allowed"] and w["research"]["reason"]


def test_research_only_for_listed_users(client, monkeypatch):
    monkeypatch.setenv("BIAP_RESEARCH_USER_IDS", f" {uid('tenant-a')} , someone-else ")
    assert by_id(client.get(f"{B}/workspaces", headers=A))["research"]["allowed"] is True
    other = client.get(f"{B}/workspaces", headers=C)
    assert by_id(other)["research"]["allowed"] is False
    assert uid("tenant-a") not in other.text and "BIAP_RESEARCH_USER_IDS" not in other.text      # the list is never exposed


def test_empty_setting_allows_nobody(client, monkeypatch):
    monkeypatch.setenv("BIAP_RESEARCH_USER_IDS", " , ")
    assert by_id(client.get(f"{B}/workspaces", headers=A))["research"]["allowed"] is False


def test_requires_login_and_flag(client, monkeypatch):
    assert client.get(f"{B}/workspaces").status_code == 401
    monkeypatch.setenv("SMB_MODULES_ENABLED", "0")
    assert client.get(f"{B}/workspaces", headers=A).status_code == 404
