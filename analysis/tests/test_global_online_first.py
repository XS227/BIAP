"""BIAP_GLOBAL_ONLINE_FIRST: raw-source caches must not persist to disk."""
from global_markets import source_cache as sc


def test_bulk_json_not_persisted_when_online_first(tmp_path, monkeypatch):
    monkeypatch.setenv("BIAP_GLOBAL_ONLINE_FIRST", "1")
    target = tmp_path / "cache" / "x.json"
    sc.write_bulk_json(target, {"a": 1})
    assert not target.exists() and not target.parent.exists()
    assert sc.read_json(target) == {"a": 1}  # served from bounded memo


def test_bulk_json_persisted_by_default(tmp_path, monkeypatch):
    monkeypatch.delenv("BIAP_GLOBAL_ONLINE_FIRST", raising=False)
    target = tmp_path / "cache" / "y.json"
    sc.write_bulk_json(target, {"b": 2})
    assert sc.read_json(target) == {"b": 2} and target.exists()


def test_memo_is_bounded(tmp_path, monkeypatch):
    monkeypatch.setenv("BIAP_GLOBAL_ONLINE_FIRST", "1")
    root = tmp_path / "bulk"
    for i in range(sc._MEMO_MAX_ENTRIES + 20):
        sc.write_bulk_json(root / f"{i}.json", {"i": i})
    assert len(sc._memo) <= sc._MEMO_MAX_ENTRIES
    assert not root.exists()


def test_bulk_text_not_persisted_when_online_first(tmp_path, monkeypatch):
    monkeypatch.setenv("BIAP_GLOBAL_ONLINE_FIRST", "1")
    target = tmp_path / "universe" / "z.json"
    sc.write_bulk_text(target, "{}")
    assert not target.parent.exists()
    monkeypatch.delenv("BIAP_GLOBAL_ONLINE_FIRST")
    sc.write_bulk_text(target, "{}")
    assert target.read_text() == "{}"


def test_issuer_drop_sync_skips_when_online_first(monkeypatch, capsys):
    from global_markets import issuer_drop_sync
    monkeypatch.setenv("BIAP_GLOBAL_ONLINE_FIRST", "1")
    assert issuer_drop_sync.main() == 0
    assert "skipped" in capsys.readouterr().out


def test_ambient_online_first_env_does_not_leak_into_tests():
    """conftest pins persistence mode; the flag must read as off unless a test sets it."""
    import os
    from global_markets import source_cache

    assert "BIAP_GLOBAL_ONLINE_FIRST" not in os.environ
    assert source_cache.online_first() is False


def test_lvmh_bundled_snapshot_has_retained_earnings_and_the_equity_lines_add_up():
    from global_markets.issuer_drop_sync import _bundled_record
    from global_markets.models import GlobalCompany
    seed = GlobalCompany(country="FR", exchange="EURONEXT_PARIS", mic_code="XPAR", currency="EUR", ticker="MC", name="LVMH")
    values = _bundled_record(seed)["fundamentals"]
    # LVMH 31 Dec 2025: share capital 149 + LVMH shares -759 + translation -442 + revaluation 1,751 + other reserves 55,894
    # + net profit 10,878 = equity Group share 67,472 (within 1 rounding); + minority interests 1,477 = equity 68,949.
    assert abs((149 - 759 - 442 + 1_751 + 55_894 + 10_878) - 67_472) <= 1      # rounding in the published millions
    assert 67_472 + 1_477 == values["total_equity"] / 1_000_000
    assert values["retained_earnings"] == (55_894 + 10_878) * 1_000_000


def test_lvmh_retained_earnings_is_marked_approximate_in_record_and_altman_reason():
    from dataclasses import replace
    from global_markets.issuer_drop_sync import _bundled_record
    from global_markets.models import GlobalCompany
    from global_markets.risk_agent import altman_signal
    seed = GlobalCompany(country="FR", exchange="EURONEXT_PARIS", mic_code="XPAR", currency="EUR", ticker="MC", name="LVMH")
    record = _bundled_record(seed)
    note = record["rawProviderFields"]["retained_earnings_approximate"]
    assert note == "approximate: other reserves + net profit group share (no retained earnings line)"
    v = record["fundamentals"]
    company = replace(seed, raw_provider_fields=dict(record["rawProviderFields"]), **{
        k: v[k] for k in ("total_assets", "total_liabilities", "total_equity", "retained_earnings", "operating_income",
                          "current_assets", "current_liabilities")})
    signal = altman_signal(company)
    assert signal["available"] and note in signal["reason"]
    plain = altman_signal(replace(company, raw_provider_fields={}))
    assert "approximate" not in plain["reason"]
