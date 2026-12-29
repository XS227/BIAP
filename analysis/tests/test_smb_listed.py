"""My Company V2 (0.3.36), publicly listed companies: markets, search, link, refresh, public section, history, populate, settings, isolation.

Two groups. (1) Synthetic, always run: the mapping, ratios, performance, history, populate rules, lazy auto-refresh, tenant isolation, and the public/confidential
separation. (2) Real cached companies from the staging copy of the production caches (BIAP_STAGING_DATA, default ~/biap-smb-staging/data): the populated figures are
compared with the stored official statements by an independent reader; they skip cleanly when that directory is absent. The tests never use the network
(the offline guard is installed for the real-data tests) and never write to the staging copy (checked at the end).
"""
import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from global_markets.smb import companies as C, fields, listed as L, listed_map as M
from global_markets.smb.store import CustomerStore
from test_smb_store_routes import A as HA, B as BASE, C as HC, client, keyfile  # noqa: E402,F401

UA = hashlib.sha256(b"tenant-a").hexdigest()[:24]
STAGING = Path(os.environ.get("BIAP_STAGING_DATA", "/home/ubuntu/biap-smb-staging/data"))
needs_cache = pytest.mark.skipif(not (STAGING / "fundamentals").is_dir() or not (STAGING / "universe").is_dir(), reason="staging copy of the market caches is not present")
MARKER = "SECRET-INTERNAL-MARKER-7731"


def _new(client, **kw):
    r = client.post(BASE + "/companies", headers=HA, json={"name": "Listed plc", "currency": "NOK", "companyType": "listed", **kw})
    assert r.status_code == 201, r.text
    return r.json()


def _h(c):
    return {**HA, "X-BIAP-Company": c["id"]}


def _store():
    from global_markets.source_cache import data_root
    return CustomerStore(data_root())


def _annual(year, cur="NOK", **items):
    base = {"revenue": 1000.0 + 100 * (year - 2021), "gross_profit": 400.0, "operating_income": 120.0, "net_income": 80.0, "total_assets": 2000.0, "total_liabilities": 1200.0,
            "total_equity": 800.0, "current_assets": 700.0, "current_liabilities": 500.0, "retained_earnings": 300.0, "cash_and_equivalents": 150.0, "operating_cash_flow": 130.0,
            "investing_cash_flow": -60.0, "financing_cash_flow": -40.0, "total_debt": 600.0, "interest_expense": 25.0, "eps": 2.0, "ebitda": 180.0}
    base.update(items)
    base = {k: v for k, v in base.items() if v is not None}
    return {"period": f"{year}-12-31", "fiscalYear": str(year), "periodType": "annual", "currency": cur, "items": base, "itemBasis": {k: "official" for k in base}, "kind": "official",
            "official": True, "source": {"provider": "official-test", "type": "official_regulatory_xbrl", "url": None, "documentId": f"D{year}"}, "retrievedAt": "2026-12-01T00:00:00+00:00",
            "filing": {"observedAt": f"{year + 1}-03-01", "documentId": f"D{year}"}}


def _public(years=(2025, 2024, 2023, 2022, 2021), cur="NOK"):
    return {"listing": {"country": "NO", "exchange": "EURONEXT_OSLO", "ticker": "TST"}, "retrievedAt": "2026-12-01T00:00:00+00:00",
            "statements": {"annual": [_annual(y, cur) for y in years], "quarterly": []}, "market": {}, "ratios": {}, "unavailable": []}


def _listed_with_public(client, **kw):
    c = _new(client, **kw)
    scope = C.scope_key(UA, c["id"])
    store = _store()
    store.put_public(scope, _public(cur=kw.get("currency", "NOK")))
    store.merge_profile(scope, {"listing": {"country": "NO", "exchange": "EURONEXT_OSLO", "ticker": "TST"}})
    return c, scope, store


# ================================================================= (1) synthetic
def test_markets_are_exactly_the_registry_markets(client):
    from global_markets.country_packs import country_catalog
    out = client.get(BASE + "/listed/markets", headers=HA).json()
    got = {c["country"]: [e["code"] for e in c["exchanges"]] for c in out["countries"]}
    want = {p["country"]: [e["code"] for e in p["exchanges"]] for p in country_catalog() if p["enabled"]}
    assert got == want and len(got) >= 25
    for c in ("NO", "SE", "DK", "FI", "US", "DE", "FR", "NL", "IT", "GB"):
        assert c in got
    nok = next(e for e in next(c for c in out["countries"] if c["country"] == "NO")["exchanges"])
    assert nok["currency"] == "NOK"
    assert client.get(BASE + "/listed/markets").status_code == 401


def test_search_validation(client):
    assert client.get(BASE + "/listed/search?country=NO&q=a", headers=HA).status_code == 422
    assert client.get(BASE + "/listed/search?country=NORWAY&q=abg", headers=HA).status_code == 422
    assert client.get(BASE + "/listed/search?country=ZZ&q=abc", headers=HA).status_code == 422
    assert client.get(BASE + "/listed/search?country=NO&exchange=NASDAQ&q=abc", headers=HA).status_code == 422
    assert client.get(BASE + "/listed/search?country=NO&q=abg").status_code == 401


def test_link_requires_listed_type_and_a_stored_instrument(client):
    smb = client.post(BASE + "/companies", headers=HA, json={"name": "Bakery", "currency": "NOK"}).json()
    assert client.put(BASE + "/listed/link", headers=_h(smb), json={"country": "NO", "exchange": "EURONEXT_OSLO", "ticker": "ABG"}).status_code == 422
    c = _new(client)
    r = client.put(BASE + "/listed/link", headers=_h(c), json={"country": "NO", "exchange": "EURONEXT_OSLO", "ticker": "NOSUCH"})
    assert r.status_code == 422                                                       # no stored list / not on the list: refused, not guessed
    assert client.put(BASE + "/listed/link", headers=_h(c), json={"country": "NO", "exchange": "NASDAQ", "ticker": "X"}).status_code == 422
    assert client.post(BASE + "/listed/refresh", headers=_h(c), json={}).status_code == 422          # nothing linked yet
    pub = client.get(BASE + "/listed/public", headers=_h(c)).json()
    assert pub["listing"] is None and pub["statements"] == {"annual": [], "quarterly": []} and pub["unavailable"][0]["reason"]


def test_us_style_us_gaap_extraction_uses_full_year_facts_and_own_quarter_only():
    from global_markets.sec_edgar import SECEdgarFundamentalsProvider as S

    def fact(val, end, start, form, fp, accn, filed):
        return {"val": val, "end": end, "start": start, "form": form, "fp": fp, "accn": accn, "filed": filed, "fy": int(end[:4])}
    payload = {"facts": {"us-gaap": {
        "Revenues": {"units": {"USD": [
            fact(1000, "2025-12-31", "2025-01-01", "10-K", "FY", "a1", "2026-02-01"),
            fact(260, "2025-12-31", "2025-10-01", "10-K", "FY", "a1", "2026-02-01"),            # Q4 column inside the 10-K: never the annual figure
            fact(900, "2024-12-31", "2024-01-01", "10-K", "FY", "a0", "2025-02-01"),
            fact(250, "2026-03-31", "2026-01-01", "10-Q", "Q1", "q1", "2026-05-01"),
            fact(230, "2025-03-31", "2025-01-01", "10-Q", "Q1", "q1", "2026-05-01"),            # prior-year comparative inside the Q1 10-Q
            fact(500, "2026-06-30", "2026-01-01", "10-Q", "Q2", "q2", "2026-08-01"),            # six months year-to-date
            fact(255, "2026-06-30", "2026-04-01", "10-Q", "Q2", "q2", "2026-08-01")]}},
        "Assets": {"units": {"USD": [fact(5000, "2025-12-31", None, "10-K", "FY", "a1", "2026-02-01"), fact(4800, "2024-12-31", None, "10-K", "FY", "a0", "2025-02-01"),
                                     fact(5100, "2026-03-31", None, "10-Q", "Q1", "q1", "2026-05-01"), fact(5000, "2025-12-31", None, "10-Q", "Q1", "q1", "2026-05-01")]}},
        "NetCashProvidedByUsedInOperatingActivities": {"units": {"USD": [fact(300, "2025-12-31", "2025-01-01", "10-K", "FY", "a1", "2026-02-01")]}},
        "PaymentsToAcquirePropertyPlantAndEquipment": {"units": {"USD": [fact(80, "2025-12-31", "2025-01-01", "10-K", "FY", "a1", "2026-02-01")]}},
        "LongTermDebtCurrent": {"units": {"USD": [fact(10, "2025-12-31", None, "10-K", "FY", "a1", "2026-02-01")]}},
        "LongTermDebtNoncurrent": {"units": {"USD": [fact(90, "2025-12-31", None, "10-K", "FY", "a1", "2026-02-01")]}},
        "DepreciationDepletionAndAmortization": {"units": {"USD": [fact(40, "2025-12-31", "2025-01-01", "10-K", "FY", "a1", "2026-02-01")]}},
        "OperatingIncomeLoss": {"units": {"USD": [fact(150, "2025-12-31", "2025-01-01", "10-K", "FY", "a1", "2026-02-01")]}}}}}
    out = M.us_statements(payload, S._annual_rows)
    a = {s["period"]: s for s in out["annual"]}
    assert a["2025-12-31"]["items"]["revenue"] == 1000 and a["2024-12-31"]["items"]["revenue"] == 900 and a["2025-12-31"]["currency"] == "USD"
    it, bs = a["2025-12-31"]["items"], a["2025-12-31"]["itemBasis"]
    assert it["total_debt"] == 100 and bs["total_debt"] == "calculated" and it["free_cash_flow"] == 220 and bs["free_cash_flow"] == "calculated"
    assert it["ebitda"] == 190 and bs["revenue"] == "official" and "costs_and_expenses" not in it and "total_liabilities" not in it      # absent = absent, not zero
    q = {s["period"]: s for s in out["quarterly"]}
    assert q["2026-03-31"]["items"]["revenue"] == 250 and q["2026-03-31"]["items"]["total_assets"] == 5100
    assert q["2026-06-30"]["items"]["revenue"] == 255                                    # the three-month column, not the six-month year-to-date
    assert "2025-03-31" not in q and "2025-12-31" not in q                                # comparatives are not quarters of this filing
    assert "operating_cash_flow" not in q["2026-03-31"]["items"]                          # 10-Q cash flows are year-to-date: not offered


def test_populate_mapping_requires_every_required_field_and_never_invents():
    cols = {c.name: c.required for c in fields.MODULES["risk"].columns}
    full = _annual(2025)
    rows, skipped = M.rows_for("risk", [full], cols, "NOK")
    assert rows[0]["period"] == "2025" and rows[0]["currency"] == "NOK" and rows[0]["cash"] == 150.0 and rows[0]["total_debt"] == 600.0
    assert "inventory" not in rows[0] and "debt_service" not in rows[0] and "market_value_equity" not in rows[0] and not skipped
    short = _annual(2024, total_liabilities=None)
    rows, skipped = M.rows_for("risk", [short], cols, "NOK")
    assert rows == [] and "total_liabilities" in skipped[0]["reason"]
    zero = _annual(2023, retained_earnings=0.0)
    assert M.rows_for("risk", [zero], cols, "NOK")[0][0]["retained_earnings"] == 0.0         # a real zero stays; only a missing value is dropped
    kpi_cols = {c.name: c.required for c in fields.MODULES["kpi"].columns}
    r, _ = M.rows_for("kpi", [_annual(2025)], kpi_cols, "NOK")
    assert r == [{"period": "2025", "revenue": 1100.0 + 300.0}] and "customers" not in r[0] and "target_revenue" not in r[0]
    r, s = M.rows_for("kpi", [_annual(2025, revenue=None)], kpi_cols, "NOK")
    assert r == [] and s
    if "cashflow" in fields.MODULES:
        cc = {c.name: c.required for c in fields.MODULES["cashflow"].columns}
        r, _ = M.rows_for("cashflow", [_annual(2025)], cc, "NOK")
        assert r[0]["operating_cf"] == 130.0 and r[0]["closing_cash"] == 150.0 and "opening_cash" not in r[0] and "cash_inflows" not in r[0]
        r, s = M.rows_for("cashflow", [_annual(2025, cash_and_equivalents=None)], cc, "NOK")
        assert r == [] and s
    # two statements of the same fiscal-year label: the newer period end wins, the other is reported
    rows, skipped = M.rows_for("kpi", [{**_annual(2025), "period": "2025-12-31"}, {**_annual(2025), "period": "2025-03-31"}], kpi_cols, "NOK")
    assert len(rows) == 1 and len(skipped) == 1
    assert set(M.NEVER_POPULATED) == {"pricing", "unit_economics", "campaign", "governance", "journey", "voc", "behavior"}
    for mod in M.NEVER_POPULATED:
        assert mod not in M.POPULATE_MODULES


def test_populate_routes_never_overwrite_internal_data_and_label_origin(client):
    c, scope, store = _listed_with_public(client)
    H = _h(c)
    internal = [{"period": "2025", "revenue": "555"}]
    assert client.put(BASE + "/datasets/kpi", headers=H, json={"rows": internal}).json()["saved"]
    out = client.post(BASE + "/listed/populate", headers=H, json={}).json()
    pop = {p["module"]: p for p in out["populated"]}
    assert "kpi" not in pop and {"risk"} <= set(pop)
    assert next(s for s in out["skipped"] if s["module"] == "kpi")["reason"].startswith("internal data exists")
    ds = client.get(BASE + "/datasets/kpi", headers=H).json()
    assert ds["rows"] == [{"period": "2025", "revenue": 555.0}] and ds.get("origin") != "official" and ds["source"] == "manual"
    risk = client.get(BASE + "/datasets/risk", headers=H).json()
    assert risk["origin"] == "official" and risk["source"] == "official" and risk["confirmed"] is True and risk["currency"] == "NOK"
    assert [r["period"] for r in risk["rows"]] == ["2021", "2022", "2023", "2024", "2025"] and risk["official"]["mappingVersion"] == M.MAPPING_VERSION
    assert pop["risk"]["periodRange"] == ["2021", "2025"] and pop["risk"]["rows"] == 5
    res = client.post(BASE + "/compute/risk", headers=H).json()
    assert res.get("available") is not False and res["years"][0]["altman"] and res["source"] == "official" and res["sample"] is False   # the module computes on official rows
    # a refresh of official data replaces the previous official rows, not internal ones
    again = client.post(BASE + "/listed/populate", headers=H, json={"modules": ["risk"]}).json()
    assert again["populated"][0]["module"] == "risk"
    # explicit replace replaces the internal dataset (the owner asked for it)
    out = client.post(BASE + "/listed/populate", headers=H, json={"modules": ["kpi"], "replace": True}).json()
    assert out["populated"][0]["module"] == "kpi"
    assert client.get(BASE + "/datasets/kpi", headers=H).json()["origin"] == "official"
    assert [r["revenue"] for r in client.get(BASE + "/datasets/kpi", headers=H).json()["rows"]][-1] == 1400.0


def test_replace_can_name_the_modules_the_owner_agreed_to_replace(client):
    c, scope, store = _listed_with_public(client)
    H = _h(c)
    for m, rows in (("kpi", [{"period": "2025", "revenue": "5"}]), ("risk", None)):
        if rows:
            assert client.put(BASE + "/datasets/" + m, headers=H, json={"rows": rows}).json()["saved"]
    out = client.post(BASE + "/listed/populate", headers=H, json={"modules": ["kpi", "risk"], "replace": ["risk"]}).json()
    assert [p["module"] for p in out["populated"]] == ["risk"] and out["skipped"][0]["module"] == "kpi"          # kpi was not named: kept
    assert client.get(BASE + "/datasets/kpi", headers=H).json()["rows"] == [{"period": "2025", "revenue": 5.0}]
    out = client.post(BASE + "/listed/populate", headers=H, json={"modules": ["kpi"], "replace": ["kpi"]}).json()
    assert out["populated"][0]["module"] == "kpi" and client.get(BASE + "/datasets/kpi", headers=H).json()["origin"] == "official"
    assert client.post(BASE + "/listed/populate", headers=H, json={"replace": "yes"}).status_code == 422
    assert client.put(BASE + "/listed/settings", headers=H, json={"autoRefresh": "weekly"}).json()["autoRefresh"] == "weekly"


def test_populate_never_touches_internal_management_modules(client):
    c, scope, store = _listed_with_public(client)
    H = _h(c)
    out = client.post(BASE + "/listed/populate", headers=H, json={"modules": ["unit_economics", "campaign", "journey", "voc", "behavior", "pricing", "governance", "nope"]}).json()
    assert out["populated"] == []
    reasons = {s["module"]: s["reason"] for s in out["skipped"]}
    assert set(reasons) == {"unit_economics", "campaign", "journey", "voc", "behavior", "pricing", "governance", "nope"}
    assert "never filled from public data" in reasons["campaign"] and reasons["nope"] == "unknown module"
    assert client.get(BASE + "/datasets", headers=H).json()["datasets"] == {}
    # the default (no modules) writes only the three compatible modules
    out = client.post(BASE + "/listed/populate", headers=H, json={}).json()
    assert {p["module"] for p in out["populated"]} <= {"risk", "kpi", "cashflow"}
    assert set(client.get(BASE + "/datasets", headers=H).json()["datasets"]) <= {"risk", "kpi", "cashflow"}


def test_populate_without_statements_and_with_currency_conflicts(client):
    c = _new(client)
    assert client.post(BASE + "/listed/populate", headers=_h(c), json={}).json()["populated"] == []
    # statements in EUR into a NOK company that already holds internal data: refused, never converted
    c, scope, store = _listed_with_public(client, name="Eur plc")
    store.put_public(scope, _public(cur="EUR"))
    H = _h(c)
    assert client.put(BASE + "/datasets/kpi", headers=H, json={"rows": [{"period": "2025", "revenue": "5"}]}).json()["saved"]
    out = client.post(BASE + "/listed/populate", headers=H, json={}).json()
    assert out["populated"] == [] and "never converted" in out["skipped"][0]["reason"]
    assert client.get(BASE + "/profile", headers=H).json()["profile"]["currency"] == "NOK"
    # an empty company adopts the statement currency (nothing to convert, nothing overwritten)
    c2, scope2, store2 = _listed_with_public(client, name="Eur plc 2")
    store2.put_public(scope2, _public(cur="EUR"))
    out = client.post(BASE + "/listed/populate", headers=_h(c2), json={"modules": ["risk"]}).json()
    assert out["populated"][0]["currency"] == "EUR" and client.get(BASE + "/profile", headers=_h(c2)).json()["profile"]["currency"] == "EUR"


def test_history_3_5_10_years_subject_to_availability(client):
    c, scope, store = _listed_with_public(client)
    H = _h(c)
    h3 = client.get(BASE + "/listed/history?years=3", headers=H).json()
    assert h3["requestedYears"] == 3 and h3["yearsAvailable"] == 3 and [r["fiscalYear"] for r in h3["rows"]] == ["2025", "2024", "2023"] and h3["notes"] == []
    top = h3["rows"][0]
    assert top["revenueGrowthPct"] == pytest.approx((1400 / 1300 - 1) * 100) and top["netMarginPct"] == pytest.approx(80 / 1400 * 100) and top["roePct"] == pytest.approx(10.0)
    assert top["currentRatio"] == pytest.approx(1.4) and top["debtToEquity"] == pytest.approx(0.75) and top["cashConversion"] == pytest.approx(130 / 80) and top["kind"] == "calculated"
    h5 = client.get(BASE + "/listed/history?years=5", headers=H).json()
    assert h5["yearsAvailable"] == 5 and h5["rows"][-1]["revenueGrowthPct"] is None and "revenueGrowthPct" in h5["rows"][-1]["unavailable"]    # no 2020 statement: no growth, not 0
    h10 = client.get(BASE + "/listed/history?years=10", headers=H).json()
    assert h10["yearsAvailable"] == 5 and h10["requestedYears"] == 10 and "only 5 official annual statement(s)" in h10["notes"][0]
    assert h10["summary"]["revenueCagrPct"] == pytest.approx(((1400 / 1000) ** (365.25 / 1461) - 1) * 100, abs=0.01)
    assert client.get(BASE + "/listed/history?years=4", headers=H).status_code == 422
    # a gap year: growth over a missing year is not shown
    store.put_public(scope, _public(years=(2025, 2023, 2022)))
    h = client.get(BASE + "/listed/history?years=3", headers=H).json()
    assert h["rows"][0]["fiscalYear"] == "2025" and h["rows"][0]["revenueGrowthPct"] is None


def test_performance_uses_stored_daily_history_and_reports_what_is_missing():
    from datetime import date, timedelta
    d0 = date(2020, 1, 1)
    pts = [{"date": (d0 + timedelta(days=i)).isoformat(), "close": 100.0 + i * 0.1, "adjusted_close": 50.0 + i * 0.05} for i in range(0, 1500, 1)]
    out = L.performance(pts)
    last = pts[-1]
    assert out["1y"] == pytest.approx((last["adjusted_close"] / next(p for p in pts if p["date"] == (date.fromisoformat(last["date"]) - timedelta(days=365)).isoformat())["adjusted_close"] - 1) * 100, abs=0.2)
    assert out["3y"] is not None and out["5y"] is None and "10y" in out["reasons"] and "5y" in out["reasons"] and out["basis"].startswith("adjusted close")
    assert L.performance([])["1y"] is None and L.performance([])["reasons"]["1y"]
    assert L.performance([{"date": "2026-01-01", "close": 1.0}] * 3)["1y"] is None


def _en(**kw):
    base = dict(pe=None, pb=None, ev_ebitda=None, dividend_yield_pct=None)
    base.update(kw)
    return SimpleNamespace(**base)


def _mk(price=10.0, cur="NOK", cap=1000.0):
    return {"price": {"value": price, "currency": cur, "asOf": "2026-12-01", "kind": "market"}, "marketCap": {"value": cap, "currency": cur, "kind": "market"}}


def test_ratios_calculated_provider_or_unavailable_with_reason():
    ann = [_annual(2025, dividend_per_share=1.0)]
    r = L.compute_ratios(_en(), ann, _mk())
    assert r["eps"]["basis"] == "provider" and r["eps"]["kind"] == "official" and r["eps"]["value"] == 2.0
    assert r["pe"]["basis"] == "calculated" and r["pe"]["value"] == 5.0 and r["pe"]["inputs"]["price"] == 10.0 and r["pe"]["period"] == "2025-12-31"
    assert r["pb"]["value"] == pytest.approx(1000 / 800, abs=1e-3) and r["pb"]["inputs"] == {"marketCap": 1000.0, "totalEquity": 800.0}
    assert r["evEbitda"]["value"] == pytest.approx((1000 + 600 - 150) / 180, abs=1e-3) and r["dividendYield"]["value"] == pytest.approx(10.0)
    # price in another currency than the statement: no raw division; the market layer's own (FX-aware) value is labelled provider, else unavailable
    r = L.compute_ratios(_en(pe=7.7), ann, _mk(cur="USD"))
    assert r["pe"]["basis"] == "provider" and r["pe"]["value"] == 7.7 and "differ" in r["pe"]["note"]
    r = L.compute_ratios(_en(), ann, _mk(cur="USD"))
    assert r["pe"]["unavailable"] and r["pb"]["unavailable"] and r["dividendYield"]["unavailable"]
    # loss: P/E is not meaningful, not negative
    r = L.compute_ratios(_en(), [_annual(2025, eps=-1.0, net_income=-50.0)], _mk())
    assert r["pe"]["unavailable"] and "not meaningful" in r["pe"]["reason"]
    # EPS from net income / shares when not reported
    r = L.compute_ratios(_en(), [_annual(2025, eps=None, shares_outstanding=40.0)], _mk())
    assert r["eps"]["basis"] == "calculated" and r["eps"]["value"] == 2.0
    r = L.compute_ratios(_en(), [_annual(2025, eps=None)], _mk())
    assert r["eps"]["unavailable"] and "share count" in r["eps"]["reason"]
    # missing inputs are named
    r = L.compute_ratios(_en(), [_annual(2025, ebitda=None, total_debt=None)], {"price": _mk()["price"], "marketCap": {"unavailable": True, "reason": "x"}})
    assert r["evEbitda"]["unavailable"] and "market capitalisation" in r["evEbitda"]["reason"] and "EBITDA" in r["evEbitda"]["reason"]
    assert r["dividendYield"]["unavailable"]


def test_auto_refresh_is_lazy_and_never_breaks_a_read(client, monkeypatch):
    c, scope, store = _listed_with_public(client)
    H = _h(c)
    calls = []
    monkeypatch.setattr(L, "refresh", lambda *a, **k: calls.append(a[1]) or {})
    client.get(BASE + "/listed/public", headers=H)
    assert calls == []                                                                   # autoRefresh off: a read never refreshes
    assert client.put(BASE + "/listed/settings", headers=H, json={"autoRefresh": "daily"}).json()["refresh"]["autoRefresh"] == "daily"
    out = client.get(BASE + "/listed/public", headers=H).json()
    assert calls == [scope] and out["autoRefresh"]["mode"] == "daily" and out["autoRefresh"]["ran"] is True                  # never refreshed: stale
    from datetime import datetime, timezone, timedelta
    fresh = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
    store.merge_profile(scope, {"refresh": {"autoRefresh": "daily", "lastAt": fresh}})
    client.get(BASE + "/listed/public", headers=H)
    assert calls == [scope]                                                              # fresh within 24 h: no refresh
    old = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    store.merge_profile(scope, {"refresh": {"autoRefresh": "weekly", "lastAt": old}})
    client.get(BASE + "/listed/public", headers=H)
    assert calls == [scope]                                                              # weekly: 2 days is still fresh
    store.merge_profile(scope, {"refresh": {"autoRefresh": "weekly", "lastAt": (datetime.now(timezone.utc) - timedelta(days=8)).isoformat()}})
    client.get(BASE + "/listed/public", headers=H)
    assert len(calls) == 2
    monkeypatch.setattr(L, "refresh", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("source down")))
    store.merge_profile(scope, {"refresh": {"autoRefresh": "daily", "lastAt": old}})
    r = client.get(BASE + "/listed/public", headers=H)
    assert r.status_code == 200 and "automatic refresh failed" in r.json()["autoRefresh"]["error"] and r.json()["statements"]["annual"]          # stored data still served
    assert L.is_stale({"autoRefresh": "off", "lastAt": None}) is False and L.is_stale({"autoRefresh": "daily"}) is True


# ---------------------------------------------------------------- public / confidential separation and isolation
def test_global_market_code_never_imports_the_smb_package():
    root = Path(__file__).resolve().parents[1]
    files = [p for p in (root / "global_markets").glob("*.py")] + [root / "global_routes.py"]
    assert len(files) > 50
    pat = re.compile(r"^\s*(from|import)\s+[\w.]*(\bsmb\b|global_smb)", re.M)
    offenders = [p.name for p in files if pat.search(p.read_text(encoding="utf-8", errors="ignore"))]
    assert offenders == []
    # no other global-market sub-package (everything except the SMB package and the SMB accounting connectors) imports it either
    for sub in (root / "global_markets").iterdir():
        if sub.is_dir() and sub.name not in ("smb", "accounting", "__pycache__"):
            assert [p.name for p in sub.rglob("*.py") if pat.search(p.read_text(encoding="utf-8", errors="ignore"))] == []
    # and the public-data module does not read the confidential datasets
    src = (root / "global_markets" / "smb" / "listed.py").read_text()
    assert "get_dataset" not in src and 'load(scope).get("datasets")' in src and "list_datasets" not in src                   # the one read is the populate overwrite check


def test_confidential_data_never_enters_the_public_section_or_a_market_call(client, monkeypatch):
    c, scope, store = _listed_with_public(client)
    H = _h(c)
    assert client.put(BASE + "/datasets/governance", headers=H, json={"rows": [{"kpi_name": f"{MARKER} churn", "owner": MARKER, "target": "5", "current_value": "987654.321"}]}).json()["saved"]
    assert client.put(BASE + "/datasets/kpi", headers=H, json={"rows": [{"period": "2026-01", "revenue": "987654.321", "costs": "123456.789"}]}).json()["saved"]
    seen = []

    def fake_eval(listing):
        seen.append(json.dumps(listing, default=str))
        raise RuntimeError("no market data in this test")
    monkeypatch.setattr(L, "_evaluate_company", fake_eval)
    monkeypatch.setattr(L, "read_statements", lambda company: (seen.append(repr(company)) or {"annual": [], "quarterly": [], "unavailable": []}))
    rep = client.post(BASE + "/listed/refresh", headers=H, json={}).json()
    assert rep["statements"] == {"annual": 0, "quarterly": 0}
    blob = json.dumps(store.get_public(scope)) + json.dumps(client.get(BASE + "/listed/public", headers=H).json()) + json.dumps(client.get(BASE + "/listed/history?years=3", headers=H).json())
    for secret in (MARKER, "987654.321", "123456.789"):
        assert secret not in blob and all(secret not in s for s in seen)
    assert set(json.loads(seen[0])) <= {"country", "exchange", "ticker", "isin", "name", "currency", "mic", "linkedAt"}          # only public identifiers reach the market code
    assert "datasets" not in store.get_public(scope) and "profile" not in store.get_public(scope)
    # the confidential datasets are untouched by refresh
    assert client.get(BASE + "/datasets/governance", headers=H).json()["rows"][0]["owner"] == MARKER


def test_public_sections_are_per_company_and_per_account(client):
    a, sa, store = _listed_with_public(client, name="A plc")
    b = _new(client, name="B plc")
    pa = client.get(BASE + "/listed/public", headers=_h(a)).json()
    pb = client.get(BASE + "/listed/public", headers=_h(b)).json()
    assert pa["statements"]["annual"] and pb["statements"]["annual"] == [] and pb["listing"] is None
    assert client.get(BASE + "/listed/public", headers=HC).json()["statements"]["annual"] == []
    assert client.get(BASE + "/listed/public", headers={**HC, "X-BIAP-Company": a["id"]}).status_code == 404
    # nothing public is written into datasets, and populate writes only into the caller's company
    client.post(BASE + "/listed/populate", headers=_h(a), json={})
    assert client.get(BASE + "/datasets", headers=_h(b)).json()["datasets"] == {} and client.get(BASE + "/datasets", headers=HC).json()["datasets"] == {}
    assert "public" not in store.load(sa)["datasets"]


def test_unauthenticated_and_flag_off(client, monkeypatch):
    for m, p in (("GET", "/listed/markets"), ("GET", "/listed/search?country=NO&q=abg"), ("PUT", "/listed/link"), ("POST", "/listed/refresh"), ("GET", "/listed/public"),
                 ("GET", "/listed/history"), ("POST", "/listed/populate"), ("PUT", "/listed/settings")):
        assert client.request(m, BASE + p, json={}).status_code == 401, p
    monkeypatch.delenv("SMB_MODULES_ENABLED")
    assert client.get(BASE + "/listed/markets", headers=HA).status_code == 404 and client.get(BASE + "/listed/public", headers=HA).status_code == 404


# ================================================================= (2) real cached companies (staging copy, offline)
REAL = [("US", "NYSE", "MLI"), ("US", "NYSE", "GGG"), ("NO", "EURONEXT_OSLO", "ABG"), ("SE", "NASDAQ_STOCKHOLM", "VOLV.B"), ("DK", "NASDAQ_COPENHAGEN", "NOVO.B"),
        ("FI", "NASDAQ_HELSINKI", "NOKIA"), ("DE", "XETRA", "SIE"), ("FR", "EURONEXT_PARIS", "TTE"), ("NL", "EURONEXT_AMSTERDAM", "ASML"), ("GB", "LSE", "SHEL")]
SHARED = ("fundamentals", "market", "history", "universe", "scan-cache", "sector-reference", "shares", "fx", "source-index", "cache", "filings", "daily-snapshots")


@pytest.fixture()
def market_env(monkeypatch, tmp_path):
    """A data root whose read-only market caches are symlinks to the staging copy; the SMB store is a fresh private directory. No network."""
    root = tmp_path / "gdata-real"
    root.mkdir()
    for d in SHARED:
        if (STAGING / d).exists():
            (root / d).symlink_to(STAGING / d)
    monkeypatch.setenv("BIAP_GLOBAL_DATA_DIR", str(root))
    monkeypatch.setenv("RISK_AGENT_ENABLED", "1")
    from global_markets import offline_guard
    offline_guard.install()
    marker = tmp_path / "mtime-marker"
    marker.write_text("x")
    time.sleep(0.05)
    yield root, marker
    offline_guard.uninstall()


@pytest.fixture()
def rclient(market_env, monkeypatch, keyfile):
    from fastapi.testclient import TestClient
    from global_api_server import app
    from global_markets.smb import store as st
    monkeypatch.setenv("SMB_MODULES_ENABLED", "1")
    monkeypatch.setenv(st.KEY_ENV, str(keyfile))
    monkeypatch.delenv("BIAP_AUTH_JWT_SECRET", raising=False)
    return TestClient(app)


def _snap_dir(country, exchange, ticker):
    slug = "".join(ch for ch in ticker.upper() if ch.isalnum() or ch in "-_")
    hits = [p for p in (STAGING / "fundamentals" / country / exchange).glob(f"{slug}-" + "?" * 20) if (p / "latest.json").exists()]
    return hits[0] if hits else None


def _snapshots(country, exchange, ticker):
    d = _snap_dir(country, exchange, ticker)
    out = {}
    if d is None:
        return out
    for f in [d / "latest.json", *sorted((d / "history").glob("*.json"))]:
        s = json.loads(f.read_text())
        per = s.get("filingPeriodEnd")
        if per and s.get("officialEvidence") and (s["fundamentals"].get("revenue") is not None or s["fundamentals"].get("net_income") is not None) and per not in out:
            out[per] = s["fundamentals"]
    return out


# independent expectation (written separately from listed_map): risk field -> snapshot field
RISK_EXPECT = {"current_assets": "current_assets", "current_liabilities": "current_liabilities", "retained_earnings": "retained_earnings", "operating_income": "operating_income",
               "total_assets": "total_assets", "total_liabilities": "total_liabilities", "total_equity": "total_equity", "revenue": "revenue", "gross_profit": "gross_profit",
               "net_income": "net_income", "interest_expense": "interest_expense", "cash": "cash_and_equivalents", "total_debt": "total_debt"}
RISK_REQUIRED = ("current_assets", "current_liabilities", "retained_earnings", "operating_income", "total_assets", "total_liabilities", "total_equity")


def _sec_raw(cik):
    url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{int(cik):010d}.json"
    p = STAGING / "cache" / "sec-edgar" / f"{hashlib.sha256(url.encode()).hexdigest()}.json"
    return json.loads(p.read_text())["payload"] if p.exists() else None


def _raw_fy(raw, tag, end, flow=True):
    """Independent reader: the latest-filed 10-K fiscal-year fact of ``tag`` ending ``end`` (a full-year duration for flows)."""
    from datetime import date
    best = None
    for unit, entries in raw["facts"]["us-gaap"].get(tag, {}).get("units", {}).items():
        for e in entries:
            if e.get("form") != "10-K" or e.get("fp") != "FY" or e.get("end") != end:
                continue
            if flow:
                if not e.get("start") or not 350 <= (date.fromisoformat(end) - date.fromisoformat(e["start"])).days <= 380:
                    continue
            if best is None or e["filed"] > best["filed"]:
                best = e
    return None if best is None else best["val"]


RAW_TAG = {"total_assets": ("Assets", False), "net_income": ("NetIncomeLoss", True), "operating_income": ("OperatingIncomeLoss", True),
           "current_assets": ("AssetsCurrent", False), "current_liabilities": ("LiabilitiesCurrent", False), "total_liabilities": ("Liabilities", False),
           "retained_earnings": ("RetainedEarningsAccumulatedDeficit", False)}


def _check_against_raw_sec(ticker, end, row, calculated=()):
    snap = json.loads((_snap_dir("US", "NYSE", ticker) / "latest.json").read_text())
    raw = _sec_raw(snap["raw_provider_fields"]["sec_cik"])
    n = 0
    for field, (tag, flow) in RAW_TAG.items():
        if field in row and field in calculated:                                              # labelled calculated: must obey the stated identity
            assert field == "total_liabilities" and row[field] == pytest.approx(row["total_assets"] - row["total_equity"], abs=1.0) and _raw_fy(raw, tag, end, flow=flow) is None
            n += 1
        elif field in row:
            want = _raw_fy(raw, tag, end, flow=flow)
            assert want is not None and row[field] == want, (ticker, end, field)
            n += 1
    assert n >= 5


@needs_cache
@pytest.mark.parametrize("country,exchange,ticker", REAL)
def test_real_company_link_refresh_populate_matches_the_stored_official_statements(rclient, country, exchange, ticker):
    expected = _snapshots(country, exchange, ticker)
    if not expected:
        pytest.skip(f"{ticker}: no official snapshot in the staging copy")
    c = _new(rclient, name=f"{ticker} test", currency="USD")
    H = _h(c)
    s = rclient.get(BASE + "/listed/search", params={"country": country, "exchange": exchange, "q": ticker}, headers=H).json()
    hit = next(r for r in s["results"] if r["ticker"].upper() == ticker.upper())
    assert hit["exchange"] == exchange and hit["country"] == country and hit["currency"] and hit["name"] and s["source"].startswith("BIAP Global stored")
    lk = rclient.put(BASE + "/listed/link", headers=H, json={"country": country, "exchange": exchange, "ticker": ticker}).json()["listing"]
    assert lk["ticker"].upper() == ticker.upper() and lk["exchange"] == exchange
    rep = rclient.post(BASE + "/listed/refresh", headers=H, json={}).json()
    assert rep["statements"]["annual"] >= 1 and rep["market"]["price"] is True and rep["retrievedAt"]
    pub = rclient.get(BASE + "/listed/public", headers=H).json()
    # provenance on every dataset
    for st in pub["statements"]["annual"]:
        assert st["kind"] in ("official", "provider") and st["period"] and st["currency"] and st["source"]["provider"] and st["retrievedAt"] and st["filing"] is not None
    pr = pub["market"]["price"]
    assert pr["kind"] == "market" and pr["asOf"] and pr["currency"] and pr["retrievedAt"] and pr["value"] > 0 and pr["source"]["provider"]
    assert set(pub["provenanceLegend"]) >= {"official", "market", "calculated", "estimated", "unavailable", "manual"}
    for k, v in pub["ratios"].items():                                                       # every ratio is either a value with basis+inputs+period or unavailable with a reason
        assert (v.get("unavailable") and v["reason"]) or (v["basis"] in ("calculated", "provider") and v["inputs"] and v["period"]), (k, v)
    assert pub["signals"]["label"].startswith("public signal") and "agentConsensus" in pub["signals"] and "risk" in pub["signals"]
    assert pub["signals"]["agentConsensus"].get("label", "public signal").startswith("public signal")
    # --- independent comparison of the populated figures with the stored official snapshots
    out = rclient.post(BASE + "/listed/populate", headers=H, json={}).json()
    pop = {p["module"]: p for p in out["populated"]}
    assert "kpi" in pop and "cashflow" in pop
    kpi = rclient.get(BASE + "/datasets/kpi", headers=H).json()
    assert kpi["origin"] == "official" and kpi["source"] == "official"
    by_year = {}
    for per, fu in expected.items():
        by_year[per[:4]] = (per, fu)
    checked = 0
    for row in kpi["rows"]:
        if country == "US" and row["period"] not in by_year:
            continue                                                                         # older SEC years are checked against the raw facts in the risk block below
        if row["period"] in by_year and by_year[row["period"]][1].get("revenue") is not None:
            assert row["revenue"] == pytest.approx(by_year[row["period"]][1]["revenue"], rel=1e-9)
            checked += 1
        assert "customers" not in row and "target_revenue" not in row                      # internal metrics are never filled
    assert checked >= 1
    cf = rclient.get(BASE + "/datasets/cashflow", headers=H).json()
    for row in cf["rows"]:
        if row["period"] not in by_year:
            assert country == "US"
            end = cf["official"]["periodEnds"][row["period"]]
            raw = _sec_raw(json.loads((_snap_dir("US", "NYSE", ticker) / "latest.json").read_text())["raw_provider_fields"]["sec_cik"])
            if row.get("operating_cf") is not None:
                assert row["operating_cf"] == _raw_fy(raw, "NetCashProvidedByUsedInOperatingActivities", end)
            if row.get("investing_cf") is not None:
                assert row["investing_cf"] == _raw_fy(raw, "NetCashProvidedByUsedInInvestingActivities", end)
            continue
        fu = by_year.get(row["period"], (None, {}))[1]
        if fu and row.get("operating_cf") is not None:
            assert row["operating_cf"] == pytest.approx(fu["operating_cash_flow"], rel=1e-9)
        if fu and row.get("closing_cash") is not None:
            assert row["closing_cash"] == pytest.approx(fu["cash_and_equivalents"], rel=1e-9)
        assert "opening_cash" not in row and "cash_inflows" not in row and "cash_outflows" not in row
    risk_ds = rclient.get(BASE + "/datasets/risk", headers=H)
    if "risk" in pop:
        risk = risk_ds.json()
        assert risk["origin"] == "official" and risk["currency"] == next(iter(expected.values()))["reporting_currency"]
        for row in risk["rows"]:
            if row["period"] not in by_year:                                                  # US filers: years before the stored snapshots come from the raw SEC facts
                assert country == "US", (ticker, row["period"])
                _check_against_raw_sec(ticker, risk["official"]["periodEnds"][row["period"]], row, risk["official"]["calculatedFields"].get(row["period"], ()))
                continue
            fu = by_year[row["period"]][1]
            for f, src in RISK_EXPECT.items():
                if f in row:
                    assert row[f] == pytest.approx(fu[src], rel=1e-9), (ticker, row["period"], f)
                else:
                    # an absent field is absent in the statement too; total debt is the one exception: the BIAP provider also adds a single current part
                    assert f not in RISK_REQUIRED and (fu.get(src) is None or f == "total_debt"), (ticker, row["period"], f)
            for f in ("inventory", "debt_service", "market_value_equity"):
                assert f not in row
        # a fiscal year that lacks a required item is reported as skipped, not filled
        for sk in out["skipped"]:
            if sk["module"] == "risk" and sk.get("period") and sk["period"] in expected:
                assert any(expected[sk["period"]].get(RISK_EXPECT[f]) is None for f in RISK_REQUIRED), sk
    else:
        assert any(s_["module"] == "risk" for s_ in out["skipped"])
    # items that are not disclosed are reported unavailable, never zero
    for item in pub["unavailable"]:
        assert item["item"] and item["reason"]
    for st in pub["statements"]["annual"]:
        assert all(v is not None for v in st["items"].values())


@needs_cache
def test_us_filer_history_comes_from_sec_companyfacts_and_matches_the_raw_facts_and_the_snapshot(rclient):
    snap = json.loads((_snap_dir("US", "NYSE", "MLI") / "latest.json").read_text())
    raw = _sec_raw(snap["raw_provider_fields"]["sec_cik"])
    if raw is None:
        pytest.skip("raw SEC companyfacts of MLI is not in the staging copy")
    c = _new(rclient, name="MLI", currency="USD")
    H = _h(c)
    rclient.put(BASE + "/listed/link", headers=H, json={"country": "US", "exchange": "NYSE", "ticker": "MLI"})
    assert rclient.post(BASE + "/listed/refresh", headers=H, json={}).json()["statements"]["annual"] >= 10
    pub = rclient.get(BASE + "/listed/public", headers=H).json()
    ann = {s["period"]: s for s in pub["statements"]["annual"]}
    assert all(s["source"]["provider"] == "sec-edgar-xbrl-cached" and s["kind"] == "official" and "companyfacts" in s["source"]["url"] for s in ann.values())
    checked = 0
    for per, s in ann.items():
        ni, ta = _raw_fy(raw, "NetIncomeLoss", per), _raw_fy(raw, "Assets", per, flow=False)
        if ni is not None and "net_income" in s["items"]:
            assert s["items"]["net_income"] == ni
            checked += 1
        if ta is not None and "total_assets" in s["items"]:
            assert s["items"]["total_assets"] == ta
            checked += 1
    assert checked >= 15
    latest = ann[snap["filingPeriodEnd"]]["items"]                                          # the existing BIAP normaliser's snapshot of the latest year agrees
    fu = snap["fundamentals"]
    for item, f in (("revenue", "revenue"), ("net_income", "net_income"), ("total_assets", "total_assets"), ("current_assets", "current_assets"),
                    ("current_liabilities", "current_liabilities"), ("operating_cash_flow", "operating_cash_flow"), ("cash_and_equivalents", "cash_and_equivalents")):
        if fu.get(f) is not None and item in latest:
            assert latest[item] == pytest.approx(fu[f], rel=1e-9), item
    q = pub["statements"]["quarterly"]
    assert q and all(x["periodType"] == "quarterly" and x["fiscalPeriod"] in ("Q1", "Q2", "Q3") and x["kind"] == "official" for x in q)
    h10 = rclient.get(BASE + "/listed/history?years=10", headers=H).json()
    assert h10["yearsAvailable"] == 10 and h10["rows"][0]["revenueGrowthPct"] is not None
    h3 = rclient.get(BASE + "/listed/history?years=3", headers=H).json()
    assert [r["fiscalYear"] for r in h3["rows"]] == [r["fiscalYear"] for r in h10["rows"][:3]] and h3["notes"] == []


@needs_cache
def test_real_company_unavailable_items_are_reported_with_reasons_not_invented(rclient):
    c = _new(rclient, name="ABG", currency="NOK")
    H = _h(c)
    rclient.put(BASE + "/listed/link", headers=H, json={"country": "NO", "exchange": "EURONEXT_OSLO", "ticker": "ABG"})
    if _snap_dir("NO", "EURONEXT_OSLO", "ABG") is None:
        pytest.skip("ABG not in the staging copy")
    rep = rclient.post(BASE + "/listed/refresh", headers=H, json={}).json()
    items = {u["item"]: u["reason"] for u in rep["unavailable"]}
    assert "statements.quarterly" in items and "quarterly" in items["statements.quarterly"]
    pub = rclient.get(BASE + "/listed/public", headers=H).json()
    snap = json.loads((_snap_dir("NO", "EURONEXT_OSLO", "ABG") / "latest.json").read_text())["fundamentals"]
    if snap["shares_outstanding"] is None:
        assert pub["market"]["marketCap"]["unavailable"] and "shares" in pub["market"]["marketCap"]["reason"] and pub["ratios"]["pb"]["unavailable"]
    if snap["dividend_per_share"] is None and snap["dividend_yield_pct"] is None:
        assert pub["ratios"]["dividendYield"]["unavailable"]
    perf = pub["market"]["performance"]
    assert perf["10y"] is None and "10y" in perf["reasons"] and "starts" in perf["reasons"]["10y"]                          # history does not reach back 10 years
    assert pub["statements"]["quarterly"] == []
    for q in ("3y", "5y", "10y"):
        assert f"market.performance.{q}" in items
    # 5/10 years requested with 2 annual statements: reported, not padded
    h = rclient.get(BASE + "/listed/history?years=10", headers=H).json()
    assert h["yearsAvailable"] == len(pub["statements"]["annual"]) < 10 and h["notes"]
    # an unlisted ticker is never guessed
    c2 = _new(rclient, name="Nope", currency="NOK")
    assert rclient.put(BASE + "/listed/link", headers=_h(c2), json={"country": "NO", "exchange": "EURONEXT_OSLO", "ticker": "ZZZZNOPE"}).status_code == 422


@needs_cache
def test_search_by_name_ticker_and_isin_across_markets(rclient):
    H = HA
    def hits(country, q, exchange=None):
        p = {"country": country, "q": q, **({"exchange": exchange} if exchange else {})}
        return rclient.get(BASE + "/listed/search", params=p, headers=H).json()
    assert any(r["ticker"] == "ABG" for r in hits("NO", "ABG")["results"])                         # ticker
    assert any(r["ticker"] == "ABG" for r in hits("NO", "sundal")["results"])                      # name
    isin = next(r["isin"] for r in hits("NO", "ABG")["results"] if r["ticker"] == "ABG")
    assert [r["ticker"] for r in hits("NO", isin)["results"]] == ["ABG"]                           # ISIN
    assert any(r["ticker"].startswith("VOLV") for r in hits("SE", "volvo", "NASDAQ_STOCKHOLM")["results"])
    assert any(r["ticker"] == "SIE" for r in hits("DE", "siemens")["results"])                     # all exchanges of the country when none is given
    assert any(r["ticker"] == "AAPL" for r in hits("US", "apple")["results"])
    assert any(r["ticker"] == "SHEL" for r in hits("GB", "shell", "LSE")["results"])
    out = hits("NO", "ABG")
    assert out["source"] and isinstance(out["warnings"], list) and set(out["results"][0]) >= {"ticker", "name", "isin", "exchange", "country", "currency"}
    assert hits("US", "zzzzzzzqq")["results"] == []


@needs_cache
def test_real_refresh_keeps_internal_data_out_and_staging_untouched(rclient, market_env):
    root, marker = market_env
    c = _new(rclient, name="SIE", currency="EUR")
    H = _h(c)
    assert rclient.put(BASE + "/datasets/unit_economics", headers=H, json={"rows": [{"period": "2026-01", "marketing_spend": "1111.5", "new_customers": "7", "revenue": "99999.5", "active_customers": "40"}]}).json()["saved"]
    rclient.put(BASE + "/listed/link", headers=H, json={"country": "DE", "exchange": "XETRA", "ticker": "SIE"})
    rclient.post(BASE + "/listed/refresh", headers=H, json={})
    out = rclient.post(BASE + "/listed/populate", headers=H, json={"modules": ["unit_economics", "risk"]}).json()
    assert [p["module"] for p in out["populated"]] == ["risk"] and out["skipped"][0]["module"] == "unit_economics"
    ue = rclient.get(BASE + "/datasets/unit_economics", headers=H).json()
    assert ue["rows"][0]["marketing_spend"] == 1111.5 and ue.get("origin") != "official"
    blob = json.dumps(rclient.get(BASE + "/listed/public", headers=H).json())
    assert "1111.5" not in blob and "99999.5" not in blob
    # nothing was written to the read-only staging copy by any of the calls above
    newer = subprocess.run(["find", str(STAGING), "-newer", str(marker), "-type", "f", "-not", "-path", f"{STAGING}/smb/*"], capture_output=True, text=True, timeout=300).stdout.split()
    assert newer == []
