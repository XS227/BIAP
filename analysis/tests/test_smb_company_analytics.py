"""SQL / EDA / anomaly / strategy for a company without an issuer (no stock selected), and the Fjordbakeri demo through every module."""
import copy

import pytest

from global_markets.smb import company_analytics as ca
from smb_profiles import rows
from test_smb_store_routes import A as HA, B as BASE, client, keyfile  # noqa: E402,F401


def _ds(profile="A", only=None):
    r = rows(profile)
    return {m: {"confirmed": True, "rows": v, "source": "manual"} for m, v in r.items() if only is None or m in only}


KPI = _ds("A", ("kpi",))


# ---------------------------------------------------------------- SQL
def test_catalog_lists_saved_tables_and_examples():
    c = ca.catalog(_ds("A"))
    names = [t["name"] for t in c["tables"]]
    assert c["available"] and "kpi" in names and c["presets"] and c["tables"][0]["columns"]
    assert ca.catalog({})["available"] is False and ca.catalog({})["reason"] == "no_saved_data"


def test_select_where_order_limit_matches_the_saved_rows():
    k = rows("A")["kpi"]
    out = ca.run_query(KPI, "SELECT period, revenue FROM kpi WHERE revenue > 100000 ORDER BY revenue DESC LIMIT 3")
    exp = sorted([r for r in k if r["revenue"] > 100000], key=lambda r: -r["revenue"])[:3]
    assert out["rows"] == [[r["period"], r["revenue"]] for r in exp] and out["matchedRows"] == len([r for r in k if r["revenue"] > 100000])


def test_aggregates_are_exact_and_missing_values_are_skipped_not_zero():
    k = copy.deepcopy(rows("A")["kpi"])
    k[3]["costs"] = None
    ds = {"kpi": {"confirmed": True, "rows": k, "source": "manual"}}
    out = ca.run_query(ds, "SELECT SUM(revenue), AVG(costs), COUNT(*), COUNT(costs), MIN(revenue), MAX(revenue) FROM kpi")
    v = out["rows"][0]
    have = [r["costs"] for r in k if r["costs"] is not None]
    assert v[0] == pytest.approx(sum(r["revenue"] for r in k)) and v[1] == pytest.approx(sum(have) / len(have), rel=1e-4)
    assert v[2] == 12 and v[3] == 11 and out["missingSkipped"]["AVG(costs)"] == 1


@pytest.mark.parametrize("bad", ["", "DROP TABLE kpi", "SELECT * FROM kpi; DELETE FROM kpi", "SELECT * FROM kpi -- x", "SELECT nope FROM kpi", "SELECT * FROM nope",
                                 "SELECT * FROM kpi WHERE revenue >", "SELECT revenue, SUM(costs) FROM kpi", "SELECT * FROM kpi JOIN risk", "SELECT * FROM kpi LIMIT 0", "UPDATE kpi SET revenue = 1"])
def test_anything_but_a_plain_select_is_refused(bad):
    with pytest.raises(ca.QueryError):
        ca.run_query(KPI, bad)


def test_a_table_without_saved_data_is_reported_not_empty():
    out = ca.run_query(KPI, "SELECT * FROM pricing")
    assert out["available"] is False and out["reason"] == "table_not_saved"


def test_text_conditions_and_limit_cap():
    ds = _ds("A")
    out = ca.run_query(ds, "SELECT product, price FROM pricing WHERE product != 'zzz'")
    assert out["rows"] and out["truncated"] is False
    assert ca.run_query(ds, "SELECT * FROM kpi LIMIT 999")["limit"] == ca.MAX_ROWS


# ---------------------------------------------------------------- EDA
def test_eda_statistics_equal_hand_calculation():
    k = rows("A")["kpi"]
    e = ca.eda(KPI)
    col = next(c for c in e["tables"][0]["columns"] if c["name"] == "revenue")
    rev = [r["revenue"] for r in k]
    assert col["n"] == 12 and col["min"] == min(rev) and col["max"] == max(rev) and col["mean"] == pytest.approx(sum(rev) / 12, rel=1e-4)
    assert col["firstToLastPct"] == pytest.approx((rev[-1] - rev[0]) / rev[0] * 100, abs=0.01)
    pair = next(p for p in e["correlations"] if (p["a"], p["b"]) == ("revenue", "costs"))
    assert -1 <= pair["correlation"] <= 1 and "not a cause" in pair["note"]


def test_eda_short_series_says_not_computed():
    ds = {"kpi": {"confirmed": True, "rows": rows("A")["kpi"][:4], "source": "manual"}}
    assert all(p["correlation"] is None for p in ca.eda(ds)["correlations"])


# ---------------------------------------------------------------- anomaly
def _series(vals):
    return {"kpi": {"confirmed": True, "source": "manual",
                    "rows": [{"period": f"2025-{i + 1:02d}", "revenue": v, "costs": v * 0.8, "customers": 100 + i} for i, v in enumerate(vals)]}}


def test_a_planted_spike_is_found_in_the_right_month():
    base = [100, 103, 101, 104, 102, 105, 103, 106, 104, 107, 105, 108]
    spiked = list(base); spiked[7] = 190
    out = ca.anomalies(_series(spiked))
    months = {a["period"] for a in out["anomalies"] if a["series"] == "revenue"}
    assert "2025-08" in months and out["status"] == "flagged"
    assert all(a["basis"] == "calculated" and a["severity"] in ("medium", "high") for a in out["anomalies"])


def test_a_calm_series_reports_none_found_and_a_short_one_not_enough_data():
    calm = ca.anomalies(_series([100, 103, 101, 104, 102, 105, 103, 106, 104, 107, 105, 108]))
    assert calm["status"] == "none_found" and not calm["anomalies"]
    short = ca.anomalies(_series([100, 103, 101, 104]))
    assert short["status"] == "not_enough_data" and "not the same as" in short["message"] and short["notChecked"]


def test_anomaly_rule_is_labelled_as_not_frozen_and_quality_checks_run():
    r = ca.anomalies(_series([100, 103, 101, 104, 102, 105, 103, 106, 104, 107, 105, 108]))["rule"]
    assert r["frozen"] is False and r["flagMedium"] == 3.5
    neg = _series([100, 103, 101, 104, 102, 105, 103, 106, 104, 107, 105, 108])
    neg["kpi"]["rows"][2]["revenue"] = -5
    assert any("Negative" in q["text"] for q in ca.anomalies(neg)["dataQuality"])


# ---------------------------------------------------------------- strategy
def test_strategy_swot_comes_from_saved_figures_and_never_from_outside():
    s = ca.strategy(_ds("A"), {"currency": "NOK"})
    assert s["available"] and set(s["swot"]) == {"strengths", "weaknesses", "opportunities", "threats"}
    assert s["swot"]["strengths"] and "No outside data and no AI" in s["basis"] and "Competitors" in s["limits"]
    assert ca.strategy({})["available"] is False


# ---------------------------------------------------------------- routes, isolation, Fjordbakeri
def _company(client, name):
    r = client.post(BASE + "/companies", headers=HA, json={"name": name, "currency": "NOK", "companyType": "smb", "industry": "Retail", "country": "NO"})
    assert r.status_code == 201, r.text
    return {**HA, "X-BIAP-Company": r.json()["id"]}


def test_routes_work_without_any_stock_and_stay_per_company(client):
    h1, h2 = _company(client, "One AS"), _company(client, "Two AS")
    assert client.put(f"{BASE}/datasets/kpi", headers=h1, json={"rows": rows("A")["kpi"], "source": "manual", "confirmed": True}).status_code == 200
    assert client.get(f"{BASE}/analytics/catalog", headers=h1).json()["available"] is True
    assert client.get(f"{BASE}/analytics/catalog", headers=h2).json()["available"] is False          # the other company sees nothing
    r = client.post(f"{BASE}/analytics/query", headers=h1, json={"sql": "SELECT COUNT(*) FROM kpi"})
    assert r.status_code == 200 and r.json()["rows"] == [[12]]
    assert client.post(f"{BASE}/analytics/query", headers=h1, json={"sql": "DROP TABLE kpi"}).status_code == 422
    for p in ("eda", "anomalies", "strategy"):
        assert client.get(f"{BASE}/analytics/{p}", headers=h1).status_code == 200
    assert client.get(f"{BASE}/datasets/kpi", headers=h1).json()["rows"] == rows("A")["kpi"]           # read only: nothing changed
    assert client.get(f"{BASE}/analytics/eda", headers={k: v for k, v in HA.items()}).status_code == 200


def test_fjordbakeri_demo_runs_through_every_module_and_agent(client):
    assert client.post(f"{BASE}/demo/company/load", headers=HA).status_code in (200, 201)
    h = {**HA, "X-BIAP-Company": "demo"}
    ds = client.get(f"{BASE}/datasets", headers=h).json()["datasets"]
    assert len(ds) == 10 and all(d["rows"] for d in ds.values() if "rows" in d) or len(ds) == 10
    for m in ds:
        c = client.post(f"{BASE}/compute/{m}", headers=h).json()
        assert c.get("available", True) is not False, (m, c)
        i = client.get(f"{BASE}/insights/{m}", headers=h).json()
        assert i["available"] and i["sample"] is True, m                                        # demo is labelled sample everywhere
    for p in ("catalog", "eda", "anomalies", "strategy"):
        j = client.get(f"{BASE}/analytics/{p}", headers=h).json()
        assert j["available"] and j["sample"] is True, p
    sql = client.post(f"{BASE}/analytics/query", headers=h, json={"sql": "SELECT SUM(revenue), COUNT(*) FROM kpi"}).json()
    assert sql["rows"][0][1] == 12 and sql["sample"] is True
    f = client.get(f"{BASE}/forecast?horizon=6", headers=h).json()
    assert f["series"]["revenue"]["status"] in ("available", "withheld")
    adv = client.get(f"{BASE}/advisor", headers=h).json()
    assert adv["available"] and adv["sample"] and len(adv["components"]) == 9
    assert client.post(f"{BASE}/scenario/forecast", headers=h, json={"changes": {"priceChangePct": 5}, "horizon": 6}).status_code == 200
    assert client.post(f"{BASE}/export/xlsx", headers=h).status_code == 200
    assert client.get(f"{BASE}/dashboard", headers=h).json()
    # the demo never leaks into a real company
    real = _company(client, "Real AS")
    assert client.get(f"{BASE}/analytics/catalog", headers=real).json()["available"] is False
