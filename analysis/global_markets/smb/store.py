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
import time
import re
import tempfile
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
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


# Monetary fields per module (explicit list). Counts, percentages, scores, periods, quantities and text are never converted.
# Governance values are monetary only on rows whose own ``unit`` is the old currency code.
MONETARY_FIELDS: dict[str, tuple] = {
    "kpi": ("revenue", "costs", "target_revenue"),
    "risk": ("current_assets", "current_liabilities", "retained_earnings", "operating_income", "total_assets", "total_liabilities", "total_equity",
             "revenue", "gross_profit", "net_income", "interest_expense", "cash", "inventory", "debt_service"),
    "pricing": ("price", "unit_cost", "competitor_price"),
    "unit_economics": ("marketing_spend", "revenue", "variable_cost"),
    "campaign": ("spend", "revenue"),
    "governance": (),
    "journey": (), "voc": (), "behavior": (),
}
RATE_MAX = 1e9


class CurrencyChangeError(ValueError):
    """Invalid conversion request (no changes are made)."""


def _convert_value(value, rate: Decimal):
    if value is None or isinstance(value, bool) or not isinstance(value, (int, float)):
        return value
    return float((Decimal(str(value)) * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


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
            # A later edit to the company profile must not relabel historic revenue.
            if module in ("kpi", "unit_economics"):
                entry["savedCurrency"] = (data.get("profile") or {}).get("currency")
            data.setdefault("datasets", {})[module] = entry
            self._write(user_id, data)
            return {k: v for k, v in entry.items() if k != "rows"} | {"rowCount": len(rows)}
        finally:
            lock.close()

    def get_profile(self, user_id: str) -> dict:
        return dict(self.load(user_id).get("profile") or {})

    def put_profile(self, user_id: str, profile: dict) -> dict:
        self._check_user(user_id)
        lock = self._locked(user_id)
        try:
            data = self.load(user_id)
            data["profile"] = dict(profile)
            self._write(user_id, data)
            return dict(profile)
        finally:
            lock.close()

    def merge_profile(self, user_id: str, updates: dict, *, remove: tuple = ()) -> dict:
        """Merges ``updates`` into the stored profile under the company lock (keys not mentioned are kept; ``remove`` drops keys). Returns the new profile."""
        self._check_user(user_id)
        lock = self._locked(user_id)
        try:
            data = self.load(user_id)
            prof = {**(data.get("profile") or {}), **{k: v for k, v in updates.items() if v is not None}}
            for k in remove:
                prof.pop(k, None)
            data["profile"] = prof
            self._write(user_id, data)
            return dict(prof)
        finally:
            lock.close()

    # -- public section (listed companies). ONLY official/market/calculated public data lives here, under its own key, never inside ``datasets``.
    def get_public(self, user_id: str) -> dict:
        return dict(self.load(user_id).get("public") or {})

    def put_public(self, user_id: str, public: dict, *, profile_updates: Optional[dict] = None) -> dict:
        """Replaces the company's public section (and, in the same locked write, merges ``profile_updates`` into the profile, e.g. refresh bookkeeping)."""
        self._check_user(user_id)
        lock = self._locked(user_id)
        try:
            data = self.load(user_id)
            data["public"] = dict(public)
            if profile_updates:
                data["profile"] = {**(data.get("profile") or {}), **profile_updates}
            self._write(user_id, data)
            return dict(public)
        finally:
            lock.close()

    def change_currency(self, user_id: str, profile: dict, *, action: str, rate: Optional[float] = None) -> dict:
        """Saves ``profile`` (carrying the new currency) and, in the same locked write, relabels or converts every saved dataset of THIS customer.

        relabel: the currency label of every dataset changes; no figure is changed. convert: monetary fields (``MONETARY_FIELDS``) are multiplied by the
        rate the user typed and rounded to 2 decimals; the dataset records ``convertedFrom``. Nothing is written if validation fails.
        """
        self._check_user(user_id)
        new = profile.get("currency")
        if action not in ("relabel", "convert"):
            raise CurrencyChangeError("unknown currency action")
        dec = None
        if action == "convert":
            if isinstance(rate, bool) or not isinstance(rate, (int, float)) or not (0 < float(rate) <= RATE_MAX) or rate != rate:
                raise CurrencyChangeError("a positive conversion rate typed by the user is required")
            dec = Decimal(str(rate))
        lock = self._locked(user_id)
        try:
            data = self.load(user_id)
            old = (data.get("profile") or {}).get("currency")
            changed = []
            for module, ds in (data.get("datasets") or {}).items():
                prev = ds.get("currency") or old
                if prev == new:
                    continue
                if action == "convert":
                    rows = []
                    for r in ds.get("rows") or []:
                        r = dict(r)
                        for f in MONETARY_FIELDS.get(module, ()):
                            if f in r:
                                r[f] = _convert_value(r[f], dec)
                        if module == "governance" and str(r.get("unit") or "").upper() == str(prev or "").upper() and prev:
                            for f in ("target", "current_value"):
                                r[f] = _convert_value(r.get(f), dec)
                            r["unit"] = new
                        if "currency" in r and r["currency"]:
                            r["currency"] = new
                        rows.append(r)
                    ds["rows"] = rows
                    ds["convertedFrom"] = {"currency": prev, "rate": float(rate), "at": _now()}
                else:
                    ds["rows"] = [({**r, "currency": new} if r.get("currency") else r) for r in ds.get("rows") or []]
                    ds["relabelledFrom"] = {"currency": prev, "at": _now()}
                ds["currency"] = new
                if action == "convert" and "savedCurrency" in ds:
                    ds["savedCurrency"] = new         # figures really were multiplied by the typed rate; a relabel keeps the old saved currency, so reuse stays blocked
                changed.append(module)
            data["profile"] = dict(profile)
            self._write(user_id, data)
            return {"profile": dict(profile), "action": action, "datasets": changed, "figuresConverted": action == "convert",
                    "note": ("Figures were multiplied by the rate you entered; no other rate was used." if action == "convert"
                             else "Labels changed to the new currency. The figures were NOT converted.")}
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


    # -- accounting connections (tokens). Same file, same per-customer key: a token is never stored anywhere else.
    def put_connection(self, user_id: str, provider: str, record: dict) -> None:
        self._check_user(user_id)
        lock = self._locked(user_id)
        try:
            data = self.load(user_id)
            data.setdefault("connections", {})[provider] = {**record, "updatedAt": _now()}
            self._write(user_id, data)
        finally:
            lock.close()

    def get_connection(self, user_id: str, provider: str) -> Optional[dict]:
        return self.load(user_id).get("connections", {}).get(provider)

    def list_connections(self, user_id: str) -> dict:
        """Never returns a token: only what the app may show."""
        keep = ("connectedAt", "updatedAt", "expiresAt", "scope", "company", "needsReconnect", "lastSyncAt")
        return {p: {k: v for k, v in rec.items() if k in keep} for p, rec in self.load(user_id).get("connections", {}).items()}

    def delete_connection(self, user_id: str, provider: str) -> bool:
        lock = self._locked(self._check_user(user_id))
        try:
            data = self.load(user_id)
            if provider not in data.get("connections", {}):
                return False
            del data["connections"][provider]
            self._write(user_id, data)
            return True
        finally:
            lock.close()

    # -- OAuth state: single use, 10 minutes, bound to the user who started the flow (the callback has no login header)
    def _state_fernet(self) -> Fernet:
        master = _master(self._key_file)
        return Fernet(base64.urlsafe_b64encode(HKDF(algorithm=hashes.SHA256(), length=32, salt=b"biap-smb-store-v1", info=b"oauth-state").derive(master)))

    def _state_path(self, state: str) -> Path:
        tag = hmac.new(_master(self._key_file), b"state:" + state.encode(), hashlib.sha256).hexdigest()[:40]
        return self.dir / "oauth-state" / f"{tag}.enc"

    def new_state(self, user_id: str, provider: str, ttl: int = 600) -> str:
        self._check_user(user_id)
        self._verify_key(create=True)
        state = base64.urlsafe_b64encode(os.urandom(24)).decode().rstrip("=")
        path = self._state_path(state)
        path.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(path.parent, 0o700)
        for old in path.parent.glob("*.enc"):                       # expired states are removed on the next start
            try:
                if time.time() - old.stat().st_mtime > ttl * 2:
                    old.unlink()
            except OSError:
                pass
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(self._state_fernet().encrypt(json.dumps({"user": user_id, "provider": provider, "exp": time.time() + ttl}).encode()))
        return state

    def pop_state(self, state: str, provider: str) -> Optional[str]:
        """-> user id, or None (unknown, expired, used or for another provider). The state is consumed either way."""
        if not state or len(state) > 100:
            return None
        path = self._state_path(state)
        if not path.exists():
            return None
        try:
            rec = json.loads(self._state_fernet().decrypt(path.read_bytes()))
        except (InvalidToken, ValueError):
            rec = None
        try:
            path.unlink()
        except OSError:
            pass
        if not rec or rec.get("provider") != provider or float(rec.get("exp", 0)) < time.time():
            return None
        return rec.get("user")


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
