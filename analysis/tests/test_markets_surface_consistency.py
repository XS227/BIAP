"""Market List, Stock Details and Kiasha read the same decision for one stock, on every exchange (Markets task, priority 2).

The three surfaces are: the ledger rows / recommendations endpoints (list and Kiasha picks) and ``/analyze`` (details). They share
``decision_overlay.market_view``. These tests prove the tier, rank, label and gate agree, and that the only legal difference
(live Evidence stricter than the stored scan) is labelled, never silent. Exchanges outside the frozen investment scope stay
conservative on all three surfaces.
"""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from global_markets import analysis_ledger as al
from global_markets import decision_overlay as ov
from global_markets import investment_mode as im

MARKETS = [("NL", "EURONEXT_AMSTERDAM"), ("DK", "NASDAQ_COPENHAGEN"), ("FI", "NASDAQ_HELSINKI"), ("NO", "EURONEXT_OSLO"),
           ("IT", "EURONEXT_MILAN"), ("FR", "EURONEXT_PARIS"), ("SE", "NASDAQ_STOCKHOLM"), ("DE", "XETRA"), ("DE", "FRANKFURT"),
           ("ES", "BME_MADRID"), ("GB", "LSE"), ("US", "NASDAQ"), ("US", "NYSE")]
IDS = [f"{c}:{e}" for c, e in MARKETS]


def _signals(strength):
    return [{"agent": a, "vote": v, "confidence": 0.7, "reasoning": ""} for a, v in (
        ("fundamental", strength), ("risk", strength / 2), ("forecast", strength), ("comparison", strength / 3),
        ("quality", strength), ("liquidity", 0.1))]


def _result(country, exchange, i, strength, evidence="PASS"):
    return {"ticker": f"T{i:03d}", "name": f"Company {i}", "country": country, "exchange": exchange, "call": "HOLD_OR_WATCH",
            "score": strength, "confidence": 0.7, "evidence": {"status": evidence, "confidence_multiplier": 1.0,
                                                               "reasoning": "priceAgeDays=0.5; fundamentalPeriodAgeDays=120"},
            "distress": {"status": "LOW_RISK", "positive_block": False}, "signals": _signals(strength),
            "company": {"sector": "Tech", "ticker": f"T{i:03d}"}, "analyzedAt": "2026-12-28T10:00:00+00:00"}


def _build(tmp_path, monkeypatch, country, exchange, overrides=None):
    monkeypatch.setenv("BIAP_GLOBAL_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DECISION_MODE", "investment")
    led = al.AnalysisLedger(country, exchange)
    uni = [SimpleNamespace(ticker=f"T{i:03d}", name=f"Company {i}") for i in range(20)]
    led.sync_universe(uni, {u.ticker: {"ticker": u.ticker, "liquidityValue": 1000.0} for u in uni}, screening_source="t")
    for i in range(20):
        led.record_result(f"T{i:03d}", (overrides or {}).get(i) or _result(country, exchange, i, 0.9 - 0.08 * i))
    led.close()


def _client(monkeypatch, live):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    import global_routes
    monkeypatch.setattr(global_routes, "_seed", lambda req: req)
    monkeypatch.setattr(global_routes, "analyze_company", lambda seed: deepcopy(live[seed.ticker]))
    app = FastAPI()
    app.include_router(global_routes.router)
    return TestClient(app), global_routes.router.prefix


def _detail(c, prefix, country, exchange, ticker):
    r = c.post(f"{prefix}/analyze", json={"country": country, "exchange": exchange, "ticker": ticker})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.parametrize("country,exchange", MARKETS, ids=IDS)
def test_list_picks_and_details_agree_on_every_exchange(tmp_path, monkeypatch, country, exchange):
    _build(tmp_path, monkeypatch, country, exchange)
    live = {f"T{i:03d}": _result(country, exchange, i, 0.9 - 0.08 * i) for i in range(20)}
    c, prefix = _client(monkeypatch, live)
    rows = {r["ticker"]: r for r in c.get(f"{prefix}/analysis-ledger", params={"country": country, "exchange": exchange, "limit": 100}).json()["rows"]}
    if f"{country}:{exchange}" not in im.INVESTMENT_MODE_MARKETS:
        # outside the frozen research scope: every surface stays on the conservative call, none shows an investment tier
        assert not any("investment" in r for r in rows.values())
        assert _detail(c, prefix, country, exchange, "T000").get("investment") is None
        return
    picks = c.get(f"{prefix}/recommendations", params={"country": country, "exchange": exchange, "limit": 100}).json()["rows"]
    pick = {p["ticker"]: p["investment"] for p in picks}
    for ticker in ("T000", "T005", "T019"):
        listed, detail = rows[ticker]["investment"], _detail(c, prefix, country, exchange, ticker)["investment"]
        for key in ("tier", "label", "rank", "score", "confidence"):
            assert listed.get(key) == detail.get(key) == pick[ticker].get(key), (ticker, key)
        assert listed.get("blockingGate") == detail.get("blockingGate")


@pytest.mark.parametrize("country,exchange", [m for m in MARKETS if f"{m[0]}:{m[1]}" in im.INVESTMENT_MODE_MARKETS], ids=[i for i in IDS if i in im.INVESTMENT_MODE_MARKETS])
def test_stored_block_stays_on_every_surface_even_when_the_live_run_passes(tmp_path, monkeypatch, country, exchange):
    """Owner rule 2026-11-29: a stored BLOCK stays until the next scan. A fresh live PASS must not lift the tier on the details screen."""
    _build(tmp_path, monkeypatch, country, exchange, {0: _result(country, exchange, 0, 0.95, evidence="BLOCK")})
    live = {f"T{i:03d}": _result(country, exchange, i, 0.9 - 0.08 * i) for i in range(20)}
    live["T000"] = _result(country, exchange, 0, 0.95, evidence="PASS")
    c, prefix = _client(monkeypatch, live)
    listed = {r["ticker"]: r for r in c.get(f"{prefix}/analysis-ledger", params={"country": country, "exchange": exchange, "limit": 100}).json()["rows"]}["T000"]["investment"]
    detail = _detail(c, prefix, country, exchange, "T000")["investment"]
    assert listed["tier"] == detail["tier"] and listed["tier"] not in ("BUY", "ACCUMULATE")
    assert listed["blockingGate"]["code"] == detail["blockingGate"]["code"] == "EVIDENCE_BLOCK"


@pytest.mark.parametrize("country,exchange", [("US", "NASDAQ"), ("GB", "LSE"), ("SE", "NASDAQ_STOCKHOLM")])
def test_live_block_caps_the_details_screen_and_is_labelled_not_silent(tmp_path, monkeypatch, country, exchange):
    """The only legal difference: live Evidence is stricter than the stored scan. Details cap to HOLD, say why, and keep the stored tier."""
    _build(tmp_path, monkeypatch, country, exchange)
    live = {f"T{i:03d}": _result(country, exchange, i, 0.9 - 0.08 * i) for i in range(20)}
    live["T000"] = _result(country, exchange, 0, 0.9, evidence="BLOCK")
    c, prefix = _client(monkeypatch, live)
    listed = {r["ticker"]: r for r in c.get(f"{prefix}/analysis-ledger", params={"country": country, "exchange": exchange, "limit": 100}).json()["rows"]}["T000"]["investment"]
    detail = _detail(c, prefix, country, exchange, "T000")
    assert listed["tier"] == "BUY" and detail["investment"]["tier"] == "HOLD"
    assert detail["investment"]["tierBeforeEvidenceCap"] == "BUY" and detail["investment"]["blockingGate"]["code"] == "EVIDENCE_BLOCK"
    assert detail["investment"]["notice"] and detail["storedScanEvidence"]["storedEvidenceStatus"] == "PASS"
