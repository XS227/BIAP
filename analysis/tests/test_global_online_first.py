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


def _fresh_memo(monkeypatch, max_bytes=1000):
    monkeypatch.setenv("BIAP_GLOBAL_ONLINE_FIRST", "1")
    monkeypatch.setattr(sc, "_memo", {})
    monkeypatch.setattr(sc, "_MEMO_MAX_BYTES", max_bytes)


def test_memo_total_size_is_capped_oldest_first(tmp_path, monkeypatch):
    _fresh_memo(monkeypatch)
    for i in range(5):
        sc.write_bulk_text(tmp_path / f"{i}.txt", "x" * 400)
    assert sum(entry[2] for entry in sc._memo.values()) <= 1000
    assert str(tmp_path / "4.txt") in sc._memo and str(tmp_path / "0.txt") not in sc._memo


def test_an_entry_larger_than_the_whole_budget_is_not_kept(tmp_path, monkeypatch):
    _fresh_memo(monkeypatch)
    sc.write_bulk_json(tmp_path / "big.json", {"rows": ["y" * 200] * 10})
    assert not sc._memo


def test_large_entries_expire_after_the_short_ttl(tmp_path, monkeypatch):
    _fresh_memo(monkeypatch, max_bytes=50_000_000)
    monkeypatch.setattr(sc, "_MEMO_LARGE_BYTES", 100)
    sc.write_bulk_text(tmp_path / "large.txt", "z" * 500)
    sc.write_bulk_text(tmp_path / "small.txt", "z" * 10)
    now = sc.time.time()
    monkeypatch.setattr(sc.time, "time", lambda: now + sc._MEMO_LARGE_TTL_SECONDS + 5)
    assert sc.read_json(tmp_path / "large.txt") is None          # expired
    assert sc.read_json(tmp_path / "small.txt") == "z" * 10      # small entry keeps the long TTL
