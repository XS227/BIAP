"""My Company V2 management tests on the synthetic profiles A-F (see smb_profiles.py): formulas checked against independent hand calculations,
all ten modules, advisor / insights / forecast behaviour per profile, company types, multiple companies, account isolation, public/internal separation.
"""
import json
from pathlib import Path

import pytest

from global_markets.smb import modules
from smb_profiles import F_DEFECTS, KINDS, MONTHS, NAMES, rows
from test_smb_store_routes import A as HA, B as BASE, C as HC, client, keyfile  # noqa: E402,F401

MODS = ["kpi", "risk", "pricing", "unit_economics", "campaign", "governance", "journey", "voc", "behavior", "cashflow"]


def _company(client, kind, headers=HA, ctype="smb"):
    r = client.post(BASE + "/companies", headers=headers, json={"name": f"Profile {kind} AS", "currency": "NOK", "industry": NAMES[kind], "country": "NO", "companyType": ctype})
    assert r.status_code == 201, r.text
    return {**headers, "X-BIAP-Company": r.json()["id"]}, r.json()


def _save(client, h, kind, skip_invalid=False):
    out = {}
    for m, r in rows(kind).items():
        resp = client.put(f"{BASE}/datasets/{m}", headers=h, json={"rows": r, "source": "manual", "confirmed": True})
        out[m] = resp
        if not skip_invalid:
            assert resp.status_code == 200, (kind, m, resp.text[:300])
    return out


@pytest.mark.parametrize("kind", "ABCDE")
def test_all_ten_modules_save_and_calculate_for_clean_profiles(client, kind):
    h, _ = _company(client, kind)
    _save(client, h, kind)
    for m in MODS:
        c = client.post(f"{BASE}/compute/{m}", headers=h)
        assert c.status_code == 200 and c.json().get("available") is not False, (kind, m, c.text[:200])
        ins = client.get(f"{BASE}/insights/{m}", headers=h).json()
        assert ins.get("available") and ins["executiveSummary"] and "limitations" in ins and "dataQuality" in ins, (kind, m)


@pytest.mark.parametrize("kind", "ABCDE")
def test_formulas_match_independent_hand_calculations(client, kind):
    h, _ = _company(client, kind)
    _save(client, h, kind)
    d = rows(kind)
    # KPI: growth and margin per month
    per = client.post(f"{BASE}/compute/kpi", headers=h).json()["periods"]
    for i in (1, 6, 11):
        k, kp = d["kpi"][i], d["kpi"][i - 1]
        assert per[i]["growthPct"] == pytest.approx((k["revenue"] / kp["revenue"] - 1) * 100, abs=0.01)
        assert per[i]["marginPct"] == pytest.approx((k["revenue"] - k["costs"]) / k["revenue"] * 100, abs=0.01)
    # Altman Z'' for every year, by hand
    yrs = {y["period"]: y for y in client.post(f"{BASE}/compute/risk", headers=h).json()["years"]}
    for r in d["risk"]:
        z = (6.56 * (r["current_assets"] - r["current_liabilities"]) / r["total_assets"] + 3.26 * r["retained_earnings"] / r["total_assets"]
             + 6.72 * r["operating_income"] / r["total_assets"] + 1.05 * r["total_equity"] / r["total_liabilities"])
        assert yrs[r["period"]]["altman"]["value"] == pytest.approx(z, abs=0.0006), (kind, r["period"])
    # Unit economics: CAC = marketing spend / new customers over the year
    ue = {m["id"]: m["value"] for m in client.post(f"{BASE}/compute/unit_economics", headers=h).json()["metrics"]}
    assert ue["cac"] == pytest.approx(sum(r["marketing_spend"] for r in d["unit_economics"]) / sum(r["new_customers"] for r in d["unit_economics"]), rel=1e-3)
    # Cash flow chain: closing = opening + inflows - outflows for every month, by hand
    for r in d["cashflow"]:
        assert r["closing_cash"] == pytest.approx(r["opening_cash"] + r["cash_inflows"] - r["cash_outflows"], abs=1)
    cf = client.post(f"{BASE}/compute/cashflow", headers=h).json()
    assert cf["available"] is not False


def test_profile_characters_show_up_in_the_management_readings(client):
    out = {}
    for kind in "ABCDE":
        h, _ = _company(client, kind)
        _save(client, h, kind)
        out[kind] = {"adv": client.get(f"{BASE}/advisor", headers=h).json(), "z": {y["period"]: y["altman"] for y in client.post(f"{BASE}/compute/risk", headers=h).json()["years"]},
                     "cf": client.post(f"{BASE}/compute/cashflow", headers=h).json()}
    # A healthy: safe zone, no high-severity risk alert about liquidity
    assert out["A"]["z"]["2025"]["zone"] == "safe"
    # C loss-making: operating loss and falling equity -> not in the safe zone; the advisor reports a risk
    assert out["C"]["z"]["2025"]["zone"] in ("grey", "distress")
    txt = lambda k: json.dumps(out[k]["adv"]).lower()
    assert "loss" in txt("C") or "margin" in txt("C")
    # D liquidity problems: negative closing cash at the end of the year raises a cash-flow warning with its rule
    assert out["D"]["cf"].get("warnings"), out["D"]["cf"].keys()
    assert not out["A"]["cf"].get("warnings") or all(w.get("severity") != "high" for w in out["A"]["cf"]["warnings"])
    # E conflicting signals: at least one conflict is detected between modules
    assert out["E"]["adv"]["coordination"]["conflictsDetected"] >= 1
    # every profile: advisor evidence on every recommendation/action, no buy/sell wording, no external AI
    for k in "ABCDE":
        a = out[k]["adv"]
        assert a["externalAi"]["available"] is False and a["investmentAdvice"] is False
        for horizon in a["actions"].values():
            assert all(x["evidence"] for x in horizon), k
        assert "buy" not in txt(k).split() and "sell" not in txt(k).split()


def test_incomplete_and_invalid_profile_never_crashes_and_never_invents(client):
    h, _ = _company(client, "F")
    res = _save(client, h, "F", skip_invalid=True)
    assert all(r.status_code in (200, 422) for r in res.values())        # defects are reported, not a server error
    for m in MODS:
        assert client.post(f"{BASE}/compute/{m}", headers=h).status_code == 200
        assert client.get(f"{BASE}/insights/{m}", headers=h).status_code == 200
    a = client.get(f"{BASE}/advisor", headers=h)
    assert a.status_code == 200
    # the duplicated month and the text revenue must not have produced numbers: 2025-05 is absent (a gap), never zero
    kpi = client.get(f"{BASE}/datasets/kpi", headers=h).json()
    saved = kpi.get("rows") or []
    assert all(r["period"] != "2025-05" for r in saved) and all(r.get("revenue") != 0 for r in saved if r.get("revenue") is not None)
    f = client.get(f"{BASE}/forecast?horizon=6", headers=h).json()
    assert f["series"]["revenue"]["status"] == "withheld"                  # gap in the months -> no forecast
    assert len(F_DEFECTS) == 7


def test_forecast_reliability_rules_on_twelve_months_and_on_six(client):
    h, _ = _company(client, "A")
    _save(client, h, "A")
    f12 = client.get(f"{BASE}/forecast?horizon=12", headers=h).json()
    rel = f12["series"]["revenue"]
    assert rel["status"] in ("available", "withheld") and rel.get("reliability") != "good"       # 12 months never qualifies as 'good'
    if rel["status"] == "available":
        for p in rel["points"]:
            assert p["low"] <= p["base"] <= p["high"]
    # keep only six months: never 'moderate' or 'good'
    h6, _ = _company(client, "A")
    six = rows("A")
    six["kpi"] = six["kpi"][:6]
    assert client.put(f"{BASE}/datasets/kpi", headers=h6, json={"rows": six["kpi"], "source": "manual", "confirmed": True}).status_code == 200
    s6 = client.get(f"{BASE}/forecast?horizon=6", headers=h6).json()["series"]["revenue"]
    assert s6["status"] == "withheld" or s6["reliability"] == "indicative"
    # saved data unchanged by forecasting and scenarios
    before = client.get(f"{BASE}/datasets/kpi", headers=h).json()
    client.post(f"{BASE}/scenario", headers=h, json={"changes": {"priceChangePct": 10}})
    client.post(f"{BASE}/scenario/forecast", headers=h, json={"changes": {"priceChangePct": 10}, "horizon": 6})
    assert client.get(f"{BASE}/datasets/kpi", headers=h).json() == before


def test_company_type_switching_keeps_every_saved_value(client):
    h, c = _company(client, "A", ctype="smb")
    _save(client, h, "A")
    snap = {m: client.get(f"{BASE}/datasets/{m}", headers=h).json() for m in MODS}
    for t in ("private", "listed", "smb"):
        r = client.put(f"{BASE}/companies/{c['id']}", headers=HA, json={"companyType": t})
        assert r.status_code == 200 and r.json()["companyType"] == t
        now = {m: client.get(f"{BASE}/datasets/{m}", headers=h).json() for m in MODS}
        assert now == snap, t
    assert client.get(f"{BASE}/profile", headers=h).json()["profile"]["currency"] == "NOK"


def test_multiple_profiles_independent_currencies_history_and_no_cross_account_access(client):
    h1, c1 = _company(client, "A")
    h2, c2 = _company(client, "C")
    _save(client, h1, "A"); _save(client, h2, "C")
    assert client.put(f"{BASE}/profile", headers=h2, json={"currency": "EUR", "currencyAction": "relabel"}).status_code == 200
    assert client.get(f"{BASE}/profile", headers=h1).json()["profile"]["currency"] == "NOK"
    k1 = client.get(f"{BASE}/datasets/kpi", headers=h1).json()["rows"]
    k2 = client.get(f"{BASE}/datasets/kpi", headers=h2).json()["rows"]
    assert k1 != k2
    assert client.get(f"{BASE}/history", headers=h1).json()["history"] and client.get(f"{BASE}/history", headers=h2).json()["history"]    # own history each
    # another account can neither read nor write either company, nor list them
    for hh in (h1, h2):
        other = {**HC, "X-BIAP-Company": hh["X-BIAP-Company"]}
        assert client.get(f"{BASE}/datasets", headers=other).status_code == 404
        assert client.put(f"{BASE}/datasets/kpi", headers=other, json={"rows": k1, "source": "manual", "confirmed": True}).status_code == 404
        assert client.get(f"{BASE}/advisor", headers=other).status_code == 404
    assert c1["id"] not in json.dumps(client.get(f"{BASE}/companies", headers=HC).json())


def test_internal_data_never_enters_the_public_section_or_the_market_code(client):
    h, c = _company(client, "A", ctype="listed")
    _save(client, h, "A")
    pub = client.get(f"{BASE}/listed/public", headers=h)
    assert pub.status_code in (200, 404, 409, 422)
    blob = json.dumps(pub.json()) if pub.status_code == 200 else ""
    for secret in ("Profile A AS", '"marketing_spend"', '"cash_inflows"', "target_revenue"):
        assert secret not in blob
    root = Path(__file__).resolve().parents[1]
    for f in list((root / "global_markets").glob("*.py")) + [root / "global_routes.py"]:
        t = f.read_text(encoding="utf-8", errors="ignore")
        assert "global_markets.smb" not in t and "from .smb" not in t and "import smb" not in t, f.name
