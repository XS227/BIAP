"""Per-customer encrypted storage for SMB data.

* One file per customer under ``<data root>/smb/``; the file name is an HMAC of the user id, never the id itself.
* Each customer has their own key, derived (HKDF-SHA256) from a master key that lives in a file named by ``BIAP_SMB_MASTER_KEY_FILE``
  (outside the repository, mode 600). No key is generated or stored by the application; without the key the store refuses to work.
* Content is authenticated (Fernet): a modified file, a file moved to another customer, or the wrong key fails closed.
* Writes are atomic (temp file, fsync, replace) under an exclusive file lock; the previous version is kept as ``.bak``.
* Nothing is ever deleted except a dataset the owner asks to delete (the backup copy of that file is removed with it).
"""
from __future__ import annotations

import base64
import fcntl
import hashlib
import hmac
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

KEY_ENV = "BIAP_SMB_MASTER_KEY_FILE"
VERSION = 1


class StoreUnavailable(RuntimeError):
    """No usable master key: the store refuses to read or write."""


class StoreCorrupt(RuntimeError):
    """The customer's file failed authentication or does not belong to this customer."""


def _master(key_file: Optional[Path] = None) -> bytes:
    path = Path(key_file) if key_file else Path(os.environ.get(KEY_ENV, "") or "")
    if not str(path) or str(path) == ".":
        raise StoreUnavailable(f"{KEY_ENV} is not set")
    try:
        mode = path.stat().st_mode & 0o077
        raw = path.read_text().strip().encode()
    except OSError as exc:
        raise StoreUnavailable("master key file cannot be read") from exc
    if mode:
        raise StoreUnavailable("master key file must not be readable by group or others (chmod 600)")
    try:
        key = base64.urlsafe_b64decode(raw)
    except Exception as exc:                                                    # noqa: BLE001
        raise StoreUnavailable("master key file is not a valid key") from exc
    if len(key) != 32:
        raise StoreUnavailable("master key must be 32 bytes (url-safe base64)")
    return key


def generate_key_text() -> str:
    """For the one-time operator script: a new random master key, as text."""
    return base64.urlsafe_b64encode(os.urandom(32)).decode()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class CustomerStore:
    def __init__(self, root: Path, key_file: Optional[Path] = None) -> None:
        self.dir = Path(root) / "smb"
        self._key_file = key_file

    # -- keys and names
    def _user_key(self, user_id: str) -> tuple[Fernet, str]:
        master = _master(self._key_file)
        key = HKDF(algorithm=hashes.SHA256(), length=32, salt=b"biap-smb-store-v1", info=user_id.encode()).derive(master)
        tag = hmac.new(master, b"file:" + user_id.encode(), hashlib.sha256).hexdigest()[:40]
        return Fernet(base64.urlsafe_b64encode(key)), tag

    def _verify_key(self, *, create: bool) -> None:
        """A key marker proves the configured master key is the one this store was created with (a wrong or rotated key must not look like an empty store)."""
        master = _master(self._key_file)
        fernet = Fernet(base64.urlsafe_b64encode(HKDF(algorithm=hashes.SHA256(), length=32, salt=b"biap-smb-store-v1", info=b"keycheck").derive(master)))
        marker = self.dir / ".keycheck"
        if marker.exists():
            try:
                if fernet.decrypt(marker.read_bytes()) != b"biap-smb-keycheck":
                    raise InvalidToken
            except InvalidToken as exc:
                raise StoreCorrupt("the configured master key does not match this store") from exc
        elif self.dir.exists() and any(self.dir.glob("*.enc")):
            raise StoreCorrupt("key marker is missing from a store that already holds data")
        elif create:
            self.dir.mkdir(parents=True, exist_ok=True)
            os.chmod(self.dir, 0o700)
            marker.write_bytes(fernet.encrypt(b"biap-smb-keycheck"))
            os.chmod(marker, 0o600)

    def _check_user(self, user_id: str) -> str:
        if not isinstance(user_id, str) or not user_id or len(user_id) > 200 or not re.fullmatch(r"[\w.@:+-]+", user_id):
            raise ValueError("invalid user id")
        return user_id

    def path_for(self, user_id: str) -> Path:
        return self.dir / f"{self._user_key(self._check_user(user_id))[1]}.enc"

    # -- read / write
    def load(self, user_id: str) -> dict:
        fernet, tag = self._user_key(self._check_user(user_id))
        self._verify_key(create=False)
        path = self.dir / f"{tag}.enc"
        if not path.exists():
            return {"version": VERSION, "datasets": {}}
        try:
            data = json.loads(fernet.decrypt(path.read_bytes()))
        except (InvalidToken, ValueError) as exc:
            raise StoreCorrupt("customer file failed authentication") from exc
        if data.get("owner") != tag:
            raise StoreCorrupt("customer file belongs to another customer")
        return data

    def _write(self, user_id: str, data: dict) -> None:
        fernet, tag = self._user_key(user_id)
        self._verify_key(create=True)
        data = {**data, "version": VERSION, "owner": tag, "updatedAt": _now()}
        blob = fernet.encrypt(json.dumps(data, ensure_ascii=False, sort_keys=True).encode())
        self.dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.dir, 0o700)
        path = self.dir / f"{tag}.enc"
        fd, tmp = tempfile.mkstemp(dir=self.dir, prefix=".w-", suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(blob)
                fh.flush()
                os.fsync(fh.fileno())
            os.chmod(tmp, 0o600)
            if path.exists():
                backup = self.dir / f"{tag}.enc.bak"
                os.replace(path, backup)
                os.chmod(backup, 0o600)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    def _locked(self, user_id: str):
        self.dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.dir, 0o700)
        lock = open(self.dir / f"{self._user_key(user_id)[1]}.lock", "a+")
        fcntl.flock(lock, fcntl.LOCK_EX)
        return lock

    def put_dataset(self, user_id: str, module: str, rows: list[dict], *, source: str, confirmed: bool, extra: Optional[dict] = None) -> dict:
        self._check_user(user_id)
        lock = self._locked(user_id)
        try:
            data = self.load(user_id)
            entry = {"rows": rows, "source": source, "confirmed": bool(confirmed), "savedAt": _now(), **(extra or {})}
            data.setdefault("datasets", {})[module] = entry
            self._write(user_id, data)
            return {k: v for k, v in entry.items() if k != "rows"} | {"rowCount": len(rows)}
        finally:
            lock.close()

    def get_dataset(self, user_id: str, module: str) -> Optional[dict]:
        return self.load(user_id).get("datasets", {}).get(module)

    def list_datasets(self, user_id: str) -> dict:
        return {m: {k: v for k, v in d.items() if k != "rows"} | {"rowCount": len(d.get("rows") or [])}
                for m, d in self.load(user_id).get("datasets", {}).items()}

    def delete_dataset(self, user_id: str, module: str) -> bool:
        """Only the owner's explicit request."""
        lock = self._locked(self._check_user(user_id))
        try:
            data = self.load(user_id)
            if module not in data.get("datasets", {}):
                return False
            del data["datasets"][module]
            self._write(user_id, data)
            (self.dir / f"{self._user_key(user_id)[1]}.enc.bak").unlink(missing_ok=True)      # the deleted data must not survive in the backup
            return True
        finally:
            lock.close()


def migrate_shared_json(source: Path, store: CustomerStore, *, dry_run: bool = False) -> dict:
    """Copy each customer's dataset from the old shared JSON file ({user_id: dataset}) into their own encrypted file under the key ``legacy_business_dataset``.

    The source is opened read-only and never changed or deleted. Existing entries are not overwritten (idempotent). Returns counts only.
    """
    report = {"users": 0, "migrated": 0, "alreadyPresent": 0, "invalid": 0, "dryRun": dry_run}
    try:
        raw = json.loads(Path(source).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise StoreUnavailable("shared dataset file cannot be read") from exc
    if not isinstance(raw, dict):
        raise StoreUnavailable("shared dataset file has an unexpected shape")
    for user_id, dataset in raw.items():
        report["users"] += 1
        try:
            store._check_user(str(user_id))
        except ValueError:
            report["invalid"] += 1
            continue
        if not isinstance(dataset, dict) or not isinstance(dataset.get("rows"), list):
            report["invalid"] += 1
            continue
        if store.get_dataset(str(user_id), "legacy_business_dataset") is not None:
            report["alreadyPresent"] += 1
            continue
        if not dry_run:
            store.put_dataset(str(user_id), "legacy_business_dataset", dataset["rows"], source="shared-json-migration", confirmed=True,
                              extra={"name": str(dataset.get("name") or "")[:120], "columns": dataset.get("columns") or []})
            copy = store.get_dataset(str(user_id), "legacy_business_dataset")
            if not copy or copy["rows"] != dataset["rows"]:
                raise StoreCorrupt("migration read-back differs from the source")
        report["migrated"] += 1
    return report
