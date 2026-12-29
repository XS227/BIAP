"""Small persistent cache for verified BIAP Global source indexes.

The cache is intentionally file-based so provider sync jobs can run separately
from the API process. Writes are atomic and stay outside the Git checkout.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any, Optional


def data_root() -> Path:
    return Path(os.environ.get("BIAP_GLOBAL_DATA_DIR", "/var/lib/biap-global")).expanduser()


def source_index_path(name: str) -> Path:
    safe = "".join(ch for ch in name if ch.isalnum() or ch in {"-", "_"})
    if not safe:
        raise ValueError("invalid source index name")
    return data_root() / "source-index" / f"{safe}.json"


def online_first() -> bool:
    """True when raw company-source data must not be persisted to disk.

    Set BIAP_GLOBAL_ONLINE_FIRST=1 (staging first). Existing files are still
    read; only NEW bulk writes are redirected to a bounded in-process memo.
    """
    return os.environ.get("BIAP_GLOBAL_ONLINE_FIRST", "").strip().lower() in {"1", "true", "yes", "on"}


# Bounded, short-lived in-process memo used instead of disk when online_first(). Bounded by entry count AND by size:
# raw SEC/ESEF payloads reach 8-47 MB each and, once parsed, take several times that in memory (the 450 MB service peak
# of 2026-12-05). Large entries expire quickly; an entry bigger than the whole budget is not kept at all.
_MEMO_MAX_ENTRIES = 64
_MEMO_TTL_SECONDS = 900
_MEMO_MAX_BYTES = int(float(os.environ.get("BIAP_GLOBAL_MEMO_MAX_MB", "64")) * 1024 * 1024)
_MEMO_LARGE_BYTES = 4 * 1024 * 1024
_MEMO_LARGE_TTL_SECONDS = 120
_memo: dict[str, tuple[float, Any, int]] = {}


def _memo_size(payload: Any) -> int:
    if isinstance(payload, str):
        return len(payload)
    if isinstance(payload, (bytes, bytearray)):
        return len(payload)
    try:
        return len(json.dumps(payload, separators=(",", ":")))
    except (TypeError, ValueError):
        return _MEMO_MAX_BYTES + 1                      # not measurable: do not keep it


def _memo_alive(entry: tuple[float, Any, int], now: float) -> bool:
    ttl = _MEMO_LARGE_TTL_SECONDS if entry[2] > _MEMO_LARGE_BYTES else _MEMO_TTL_SECONDS
    return now - entry[0] <= ttl


def _memo_put(path: Path, payload: Any) -> None:
    now = time.time()
    size = _memo_size(payload)
    for key in [k for k, entry in _memo.items() if not _memo_alive(entry, now)]:
        _memo.pop(key, None)
    _memo.pop(str(path), None)
    if size > _MEMO_MAX_BYTES:
        return
    while _memo and (len(_memo) >= _MEMO_MAX_ENTRIES or sum(e[2] for e in _memo.values()) + size > _MEMO_MAX_BYTES):
        _memo.pop(min(_memo, key=lambda k: _memo[k][0]), None)
    _memo[str(path)] = (now, payload, size)


def write_bulk_json(path: Path, payload: Any) -> None:
    """Persist raw-source JSON, or memoize it in memory when online-first."""
    if online_first():
        _memo_put(path, payload)
    else:
        write_json_atomic(path, payload)


def write_bulk_text(path: Path, text: str) -> None:
    """Atomic text write for raw-source data; memoized only when online-first."""
    if online_first():
        _memo_put(path, text)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, path)


def read_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        hit = _memo.get(str(path))
        if hit is not None and _memo_alive(hit, time.time()):
            return hit[1]
        return default


def write_json_atomic(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # A unique temp name per write: concurrent workers share cache keys, and a
    # fixed "<name>.tmp" let two writers clobber each other. The temp file is
    # removed if the write fails, so no zero-byte orphans accumulate.
    fd, name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False, sort_keys=True))
        os.chmod(name, 0o664)
        os.replace(name, path)
    except BaseException:
        try:
            os.unlink(name)
        except OSError:
            pass
        raise


def sha256_bytes(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def filing_path(country: str, source_id: str, suffix: str = ".bin") -> Path:
    country = country.strip().upper()
    safe_id = "".join(ch for ch in source_id if ch.isalnum() or ch in {"-", "_", "."})
    if not country or not safe_id:
        raise ValueError("invalid filing path")
    return data_root() / "filings" / country / f"{safe_id}{suffix}"


def write_bytes_atomic(path: Path, body: bytes) -> None:
    """Atomic binary write with a unique temp name, removed if the write fails."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(body)
        os.chmod(name, 0o664)
        os.replace(name, path)
    except BaseException:
        try:
            os.unlink(name)
        except OSError:
            pass
        raise


# Regenerable raw-source caches are capped; the oldest entries are evicted first.
# Analysis ledgers, fundamentals, history and databases never live in these dirs.
CACHE_MIN_AGE_SECONDS = 3600
CACHE_ORPHAN_AGE_SECONDS = 2 * 3600
CACHE_CHECK_INTERVAL_SECONDS = 300
_last_budget_check: dict[str, float] = {}


def enforce_cache_budget(
    directory: Path,
    max_bytes: Optional[int] = None,
    *,
    env_var: str = "BIAP_CACHE_MAX_MB",
    default_mb: int = 4096,
    suffixes: tuple[str, ...] = (".json",),
    force: bool = False,
) -> int:
    """Evict the oldest cache files so ``directory`` stays under its byte budget.

    Throttled to one scan per directory per few minutes. Only regular,
    non-symlink files directly inside ``directory`` are considered; files
    younger than an hour are kept (they may be in use) and stale ``*.tmp``
    orphans from killed writers are removed. Returns the bytes freed.
    """
    key = str(directory)
    now = time.time()
    if not force and now - _last_budget_check.get(key, 0.0) < CACHE_CHECK_INTERVAL_SECONDS:
        return 0
    _last_budget_check[key] = now
    if max_bytes is None:
        try:
            max_bytes = int(float(os.environ.get(env_var, default_mb)) * 1024 * 1024)
        except ValueError:
            max_bytes = default_mb * 1024 * 1024
    entries: list[tuple[float, int, str]] = []
    total = freed = 0
    try:
        scan = list(os.scandir(directory))
    except OSError:
        return 0
    for entry in scan:
        try:
            if entry.is_symlink() or not entry.is_file(follow_symlinks=False):
                continue
            st = entry.stat(follow_symlinks=False)
        except OSError:
            continue
        if entry.name.endswith(".tmp"):
            if now - st.st_mtime > CACHE_ORPHAN_AGE_SECONDS:
                try:
                    os.unlink(entry.path)
                    freed += st.st_size
                except OSError:
                    pass
            continue
        if not entry.name.endswith(suffixes):
            continue
        total += st.st_size
        entries.append((st.st_mtime, st.st_size, entry.path))
    if total <= max_bytes:
        return freed
    for mtime, size, path in sorted(entries):
        if total <= max_bytes:
            break
        if now - mtime < CACHE_MIN_AGE_SECONDS:
            continue
        try:
            os.unlink(path)
        except OSError:
            continue
        total -= size
        freed += size
    return freed
