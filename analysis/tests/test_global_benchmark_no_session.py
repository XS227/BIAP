"""A rejected DE benchmark refresh on a day with no new trading session is UNCHANGED (exit 0), a rejection with a newer session available stays a failure."""
from datetime import datetime, timezone

from global_markets import benchmark_refresh as br


def utc(*a):
    return datetime(*a, tzinfo=timezone.utc)


def test_holiday_and_weekend_after_a_refresh_have_no_newer_session():
    cached = utc(2026, 12, 24, 6, 28).isoformat()            # refreshed on Dec 24 before the holidays, Dec 23 was the last session
    for now in (utc(2026, 12, 25, 6, 28), utc(2026, 12, 26, 6, 28), utc(2026, 12, 27, 6, 28)):
        assert br.no_newer_session("DE", "XETRA", cached, now) is True


def test_a_newer_session_makes_a_failed_refresh_a_real_failure():
    # refreshed Sunday night; Monday 22:11 the Monday session is complete and published -> missing file is an outage
    assert br.no_newer_session("DE", "XETRA", utc(2026, 12, 20, 22, 11).isoformat(), utc(2026, 12, 21, 22, 11)) is False
    assert br.no_newer_session("DE", "XETRA", None, utc(2026, 12, 21, 22, 11)) is False
    assert br.no_newer_session("US", "NASDAQ", utc(2026, 12, 20).isoformat(), utc(2026, 12, 21)) is False     # unknown venue: never silenced


def test_refresh_reports_unchanged_only_when_previous_rows_exist(tmp_path, monkeypatch):
    monkeypatch.setenv("BIAP_GLOBAL_DATA_DIR", str(tmp_path))
    path = br._scan_cache_path("DE", "XETRA")
    path.parent.mkdir(parents=True, exist_ok=True)
    br.write_json_atomic(path, {"cachedAt": utc(2026, 12, 24, 6, 28).isoformat(), "payload": {"deepResults": [{"ticker": "A"}] * 150}})
    bad = lambda **kw: {"status": "INSUFFICIENT_MARKET_COVERAGE", "deepResults": [], "screeningCoveragePct": 0.0}          # noqa: E731
    out = br.refresh_benchmark("DE", "XETRA", scan=bad, now=utc(2026, 12, 27, 6, 28))
    assert out["status"] == "UNCHANGED"
    # the module reads the clock through last_completed_session(now): pass the same instant to prove the UNCHANGED branch
    monkeypatch.setattr(br, "no_newer_session", lambda *a, **k: True)
    out = br.refresh_benchmark("DE", "XETRA", scan=bad, now=utc(2026, 12, 27, 6, 28))
    assert out["status"] == "UNCHANGED" and out["replaced"] is False and out["previousRows"] == 150
    monkeypatch.setattr(br, "no_newer_session", lambda *a, **k: False)
    assert br.refresh_benchmark("DE", "XETRA", scan=bad, now=utc(2026, 12, 27, 6, 28))["status"] == "REJECTED"
