"""Every accounting endpoint needs a token; one tenant cannot read another's documents; a rejected document can be proposed again. Synthetic data."""
import base64

import pytest
from fastapi.testclient import TestClient

from global_accounting_routes import router
from test_accounting_agent import ubl

B = "/global/accounting"
ROUTES = sorted((m, r.path) for r in router.routes for m in r.methods)


@pytest.fixture()
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("BIAP_GLOBAL_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("AI_ACCOUNTING_ENABLED", "1")
    monkeypatch.delenv("BIAP_AUTH_JWT_SECRET", raising=False)
    from global_api_server import app
    return TestClient(app)


A, C = {"Authorization": "Bearer tenant-a"}, {"Authorization": "Bearer tenant-c"}


@pytest.mark.parametrize("method,path", ROUTES, ids=[f"{m} {p}" for m, p in ROUTES])
def test_every_endpoint_refuses_a_request_without_a_token(client, method, path):
    url = path.replace("{doc_id}", "doc_x").replace("{entry_id}", "je_x")
    assert client.request(method, url, json={}).status_code == 401


def test_open_edit_approve_an_existing_document_and_tenant_isolation(client):
    d = client.post(B + "/documents", headers=A, json={"filename": "i.xml", "contentBase64": base64.b64encode(ubl()).decode()}).json()
    first = d["entries"][0]
    assert client.post(f"{B}/documents/{d['id']}/propose", headers=A).status_code == 409            # one open entry at a time
    assert client.post(f"{B}/entries/{first['id']}/reject", headers=A).status_code == 200
    for method, url in (("GET", f"/documents/{d['id']}"), ("POST", f"/documents/{d['id']}/propose")):
        assert client.request(method, B + url, headers=C).status_code in (404, 409), url              # another tenant sees nothing
    assert client.get(B + "/documents", headers=C).json()["documents"] == []
    again = client.post(f"{B}/documents/{d['id']}/propose", headers=A).json()
    e = next(x for x in again["entries"] if x["status"] == "draft")
    assert client.put(f"{B}/entries/{e['id']}", headers=C, json={"lines": e["lines"]}).status_code in (404, 409)
    e = client.put(f"{B}/entries/{e['id']}", headers=A, json={"lines": e["lines"]}).json()
    ok = client.post(f"{B}/entries/{e['id']}/approve", headers=A, json={"confirm": True, "expectedVersion": e["version"]})
    assert ok.status_code == 200 and ok.json()["status"] == "approved"
    assert client.get(B + "/audit", headers=A).json()["verified"] is True
