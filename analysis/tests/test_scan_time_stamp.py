"""P3 (v2): every score row carries the time of the scan that produced it; v1 payloads stay byte-identical."""
import pytest

from global_markets import analysis_ledger as al
from tests.test_global_analysis_ledger import _register, _drain, _result  # noqa: F401  (fixture helpers)


@pytest.fixture()
def ledger(tmp_path, monkeypatch):
    monkeypatch.setenv("BIAP_GLOBAL_DATA_DIR", str(tmp_path))
    led = al.AnalysisLedger("SE", "NASDAQ_STOCKHOLM")
    yield led
    led.close()


def test_ledger_summaries_carry_analyzed_at_only_in_v2(ledger, monkeypatch):
    universe = _register(ledger, 3)
    _drain(ledger, universe, lambda c: _result(c.ticker))
    monkeypatch.setenv("DECISION_LOGIC_VERSION", "v2")
    assert all(r.get("analyzedAt") for r in ledger.summaries(limit=10))
    monkeypatch.setenv("DECISION_LOGIC_VERSION", "v1")
    assert all("analyzedAt" not in r for r in ledger.summaries(limit=10))


def test_detail_headline_comes_from_snapshot_and_live_is_kept_apart(ledger, monkeypatch):
    from global_routes import _official_snapshot_view
    universe = _register(ledger, 1)
    _drain(ledger, universe, lambda c: _result(c.ticker))
    live = {"country": "SE", "exchange": "NASDAQ_STOCKHOLM", "ticker": "T000", "score": 0.99, "confidence": 0.1,
            "call": "HOLD_OR_WATCH", "analyzedAt": "2030-01-01T00:00:00+00:00"}
    monkeypatch.setenv("DECISION_LOGIC_VERSION", "v1")
    assert _official_snapshot_view(live) == live
    monkeypatch.setenv("DECISION_LOGIC_VERSION", "v2")
    out = _official_snapshot_view(live)
    assert out["score"] == 0.5 and out["confidence"] == 0.6 and out["officialSnapshot"] is True
    assert out["analyzedAt"] != live["analyzedAt"]
    assert out["live"]["score"] == 0.99 and out["live"]["analyzedAt"] == live["analyzedAt"]
    assert _official_snapshot_view({**live, "ticker": "NOPE"}) == {**live, "ticker": "NOPE"}


def test_pr_c_official_and_live_blocks_label_every_mixed_field(ledger, monkeypatch):
    """PR C: the stored snapshot is an explicit ``official`` block; the live gate/confidences and input dates sit in ``live``."""
    from global_routes import _official_snapshot_view
    universe = _register(ledger, 1)
    _drain(ledger, universe, lambda c: _result(c.ticker))
    monkeypatch.setenv("DECISION_LOGIC_VERSION", "v2")
    live = {"country": "SE", "exchange": "NASDAQ_STOCKHOLM", "ticker": "T000", "score": 0.99, "confidence": 0.1, "call": "HOLD_OR_WATCH",
            "analyzedAt": "2030-01-01T00:00:00+00:00", "evidence": {"status": "PASS"}, "decisionConfidence": 0.7,
            "evidenceConfidence": 1.0, "overallCalibratedConfidence": 0.665,
            "fundamentalEvidence": {"freshnessDetail": {"priceObservedAt": "2030-01-01", "latestOfficialPeriodEnd": "2029-09-26"}}}
    out = _official_snapshot_view(live)
    assert out["official"]["score"] == out["score"] == 0.5 and out["official"]["source"] == "stored scan snapshot"
    assert "evidenceStatus" in out["official"] and out["official"]["analyzedAt"] == out["analyzedAt"]
    assert out["live"]["evidenceStatus"] == "PASS" and out["live"]["overallCalibratedConfidence"] == 0.665
    assert out["live"]["priceObservedAt"] == "2030-01-01" and out["live"]["filingPeriodEnd"] == "2029-09-26"
    assert out["fieldSources"]["score"] == "stored" and out["fieldSources"]["overallCalibratedConfidence"] == "live"
    # nothing existing moved: the live run's numbers stay in the live block, the headline is still the stored snapshot
    assert out["decisionConfidence"] == 0.7 and out["evidence"] == {"status": "PASS"}
    monkeypatch.setenv("DECISION_LOGIC_VERSION", "v1")
    assert _official_snapshot_view(live) == live          # v1 untouched
