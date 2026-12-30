"""Unified build: the analysis agents (financial health / risk, early warnings, management interpretation, forecast, scenario, advisor) read the SMB data the same way
whatever route it arrived by: manual entry, CSV, Excel, PDF (after confirmation) or an accounting import (after confirmation). Small and medium businesses get every agent,
not only listed companies."""
import base64
import io

import pytest
from openpyxl import Workbook

from global_markets.smb import forecast as fc
from smb_profiles import rows
from test_smb_core import STATEMENT, _pdf
from test_smb_store_routes import A as HA, B as BASE, client, keyfile  # noqa: E402,F401

KPI = rows("A")["kpi"]
RISK = rows("A")["risk"]


def _company(client, name):
    r = client.post(BASE + "/companies", headers=HA, json={"name": name, "currency": "NOK", "companyType": "smb", "industry": "Retail", "country": "NO"})
    assert r.status_code == 201, r.text
    return {**HA, "X-BIAP-Company": r.json()["id"]}


def _csv(records):
    cols = list(records[0])
    return "\n".join([",".join(cols)] + [",".join(str(r.get(c, "")) for c in cols) for r in records]).encode()


def _xlsx(sheet, records):
    wb = Workbook(); ws = wb.active; ws.title = sheet
    cols = list(records[0]); ws.append(cols)
    for r in records:
        ws.append([r.get(c) for c in cols])
    buf = io.BytesIO(); wb.save(buf)
    return buf.getvalue()


def _b64(b):
    return base64.b64encode(b).decode()


def _save_via(client, h, route):
    if route == "manual":
        assert client.put(f"{BASE}/datasets/kpi", headers=h, json={"rows": KPI, "source": "manual", "confirmed": True}).status_code == 200
    elif route == "accounting":
        assert client.put(f"{BASE}/datasets/kpi", headers=h, json={"rows": KPI, "source": "accounting", "confirmed": True}).status_code == 200
        assert client.put(f"{BASE}/datasets/kpi", headers=h, json={"rows": KPI, "source": "accounting"}).status_code == 422          # never saved unconfirmed
    elif route == "csv":
        r = client.post(f"{BASE}/import/commit", headers=h, json={"filename": "kpi.csv", "contentBase64": _b64(_csv(KPI)), "module": "kpi", "approve": ["all"], "replace": []})
        assert r.status_code == 200 and r.json()["saved"], r.text[:300]
    elif route == "xlsx":
        r = client.post(f"{BASE}/import/commit", headers=h, json={"filename": "kpi.xlsx", "contentBase64": _b64(_xlsx("kpi", KPI)), "module": "kpi", "approve": ["all"], "replace": []})
        assert r.status_code == 200 and r.json()["saved"], r.text[:300]


@pytest.mark.parametrize("route", ["manual", "csv", "xlsx", "accounting"])
def test_every_input_route_feeds_the_same_agents_with_the_same_numbers(client, route):
    h = _company(client, f"Route {route} AS")
    _save_via(client, h, route)
    per = client.post(f"{BASE}/compute/kpi", headers=h).json()["periods"]
    assert len(per) == 12 and per[11]["revenue"] == KPI[11]["revenue"]
    ins = client.get(f"{BASE}/insights/kpi", headers=h).json()
    assert ins["available"] and ins["version"] == "insights-v2" and ins["dataQuality"]["level"] in ("good", "fair")
    f = client.get(f"{BASE}/forecast?horizon=6", headers=h).json()["series"]["revenue"]
    assert f["status"] in ("available", "withheld") and "reliability" in f
    s = client.post(f"{BASE}/scenario/forecast", headers=h, json={"changes": {"priceChangePct": 5}, "horizon": 6})
    assert s.status_code == 200
    adv = client.get(f"{BASE}/advisor", headers=h).json()
    assert adv["available"] and len(adv["components"]) == 9 and adv["externalAi"]["available"] is False
    assert client.get(f"{BASE}/datasets/kpi", headers=h).json()["rows"][11]["revenue"] == KPI[11]["revenue"]        # scenarios and forecasts changed nothing


def test_pdf_statement_feeds_financial_health_only_after_confirmation(client):
    h = _company(client, "Route pdf AS")
    ext = client.post(f"{BASE}/pdf/extract", headers=h, json={"contentBase64": _b64(_pdf(STATEMENT))}).json()
    assert ext["confirmationRequired"] is True
    assert client.post(f"{BASE}/compute/risk", headers=h).json()["reason"] == "needs_private_data"
    row = {"period": "2025", "currency": "NOK", **{k: v["value"] for k, v in ext["fields"].items() if k in ("current_assets", "current_liabilities", "retained_earnings", "operating_income", "total_assets", "total_liabilities", "total_equity")}}
    row["total_liabilities"] = 1250000
    assert client.put(f"{BASE}/datasets/risk", headers=h, json={"rows": [row], "source": "pdf", "confirmed": True}).status_code == 200
    res = client.post(f"{BASE}/compute/risk", headers=h).json()
    assert res["years"][0]["altman"]["available"] is True and "financialIntelligence" in res
    ins = client.get(f"{BASE}/insights/risk", headers=h).json()
    assert ins["available"] and ins["sectionStatus"]["riskIndicators"] in ("populated", "none_found", "not_enough_data")


def test_financial_agents_run_for_a_small_business_without_any_listing(client):
    h = _company(client, "No listing AS")
    for m, r in rows("D").items():
        client.put(f"{BASE}/datasets/{m}", headers=h, json={"rows": r, "source": "manual", "confirmed": True})
    res = client.post(f"{BASE}/compute/risk", headers=h).json()
    fi = res["financialIntelligence"]
    assert fi["available"] is not False
    z = res["years"][-1]["altman"]
    assert z["id"] == "altman_z2" and z["available"]                                  # the private-company variant is the one applied to non-listed firms
    assert client.get(f"{BASE}/profile", headers=h).json()["profile"]["companyType"] == "smb"
    cf = client.post(f"{BASE}/compute/cashflow", headers=h).json()
    assert cf.get("warnings")                                                          # liquidity warnings for profile D, with no market data at all
    adv = client.get(f"{BASE}/advisor", headers=h).json()
    assert any(c["id"] in ("cash_liquidity", "cashflow", "cash_flow") or "cash" in c["id"] for c in adv["components"])
    assert client.get(f"{BASE}/listed/public", headers=h).status_code in (200, 404, 409, 422)
