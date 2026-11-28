"""One-off job: re-read stored ESEF filings with today's parser and fill the balance-sheet fields stored snapshots lack.

Usage (no network is used; only stored files are read):
    python -m global_markets.esef_reread                 # dry run: report what would change, write nothing
    python -m global_markets.esef_reread --apply         # back up every file first, then write

Scope (owner decision 2026-11-28): ``current_assets``, ``current_liabilities`` and ``retained_earnings`` of
``fundamentals/<country>/<exchange>/<issuer>/latest.json`` for European listings. Only EMPTY fields are filled; a stored value is
never changed. A filing is used only when its total assets and reporting currency equal the stored ones, so values of another
period or statement are never mixed in. The write is deliberate also under ``BIAP_GLOBAL_ONLINE_FIRST``.

Rollback: ``cp -a <backup dir>/fundamentals/. $BIAP_GLOBAL_DATA_DIR/fundamentals/`` (the command is printed after ``--apply``).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

from .cached_esef import CachedESEFFundamentalsProvider
from .esef import ESEFFundamentalsProvider
from .oam_esef import OAMHttp
from .source_cache import data_root, write_bytes_atomic

FIELDS = ("current_assets", "current_liabilities", "retained_earnings")
COUNTRIES = ("BE", "DE", "DK", "ES", "FI", "FR", "GB", "GR", "IE", "IS", "IT", "NL", "NO", "PT", "SE")
SAME_STATEMENT_TOLERANCE = 0.0005
MARKER = "esef_reread"


def _read_json(path: Path) -> Optional[dict]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _stored_filings(payload: dict, esef: CachedESEFFundamentalsProvider) -> Iterator[tuple[str, list]]:
    """(label, facts) of every raw filing kept on disk for this snapshot; national OAM package first."""
    raw = payload.get("raw_provider_fields") or {}
    document = raw.get("oam_document_id")
    if document:
        package = _read_json(OAMHttp.cache_dir() / "packages" / (hashlib.sha256(str(document).encode()).hexdigest() + ".json"))
        if package and isinstance(package.get("facts"), list):
            yield f"oam:{document}", package["facts"]
    url = raw.get("esef_json_url")
    if url:
        cached = _read_json(esef._cache_path(str(url), None))
        if cached and isinstance(cached.get("payload"), dict):
            facts = esef._facts(cached["payload"])
            if facts:
                yield f"esef:{url}", facts


def _same_statement(stored: dict, parsed: dict) -> bool:
    have, got = stored.get("total_assets"), parsed.get("total_assets")
    if not have or got is None or abs(got - have) > SAME_STATEMENT_TOLERANCE * abs(have):
        return False
    currency, parsed_currency = stored.get("reporting_currency"), parsed.get("reporting_currency")
    return not (currency and parsed_currency and str(currency).upper() != str(parsed_currency).upper())


def plan_snapshot(payload: dict, esef: Optional[CachedESEFFundamentalsProvider] = None) -> tuple[str, Optional[dict]]:
    """(status, change) for one stored snapshot; ``change`` is ``{"filing", "values", "methods"}`` or None."""
    stored = payload.get("fundamentals") if isinstance(payload.get("fundamentals"), dict) else {}
    missing = [name for name in FIELDS if stored.get(name) is None]
    if not missing:
        return "complete", None
    try:
        period_end = date.fromisoformat(str(payload.get("filingPeriodEnd"))[:10])
    except ValueError:
        return "no_period", None
    esef = esef or CachedESEFFundamentalsProvider(timeout=5)
    parser = ESEFFundamentalsProvider(timeout=5)
    country = str((payload.get("identity") or {}).get("country") or "").upper()
    status = "no_stored_filing"
    for label, facts in _stored_filings(payload, esef):
        parsed = parser.normalized_fields(facts, period_end, derive_net_income=country == "GB")
        if not _same_statement(stored, parsed):
            status = "filing_does_not_match_stored_statement"
            continue
        values = {name: parsed.get(name) for name in missing if parsed.get(name) is not None}
        if not values:
            return "nothing_to_add", None
        meta = parsed.get("__normalization_meta__") or {}
        return "change", {"filing": label, "values": values, "methods": {name: meta.get(f"{name}_method") for name in values}}
    return status, None


def _updated(payload: dict, change: dict, now: str) -> dict:
    result = {**payload, "fundamentals": {**payload["fundamentals"], **change["values"]}}
    contract = payload.get("evidenceContract")
    if isinstance(contract, dict) and isinstance(contract.get("values"), dict):
        result["evidenceContract"] = {**contract, "values": {**contract["values"],
                                      **{k: v for k, v in change["values"].items() if k in contract["values"]}}}
    result["raw_provider_fields"] = {**(payload.get("raw_provider_fields") or {}),
                                     MARKER: {"at": now, "filing": change["filing"], "fields": change["methods"]}}
    return result


def run(*, apply: bool, countries: tuple[str, ...] = COUNTRIES, backup_dir: Optional[Path] = None) -> dict:
    root = data_root()
    base = root / "fundamentals"
    now = datetime.now(timezone.utc)
    backup = backup_dir or root / f"backup-pre-esef-reread-{now.strftime('%Y%m%dT%H%M%SZ')}"
    if apply and backup.exists():
        raise SystemExit(f"backup directory already exists: {backup}")
    esef = CachedESEFFundamentalsProvider(timeout=5)
    statuses: Counter = Counter()
    changes: list[dict] = []
    errors: list[str] = []
    for country in countries:
        for path in sorted((base / country).glob("*/*/latest.json")):
            try:
                payload = _read_json(path)
                if payload is None:
                    raise ValueError("unreadable snapshot")
                status, change = plan_snapshot(payload, esef)
                statuses[status] += 1
                if change is None:
                    continue
                if apply:
                    target = backup / path.relative_to(root)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(path, target)
                    text = json.dumps(_updated(payload, change, now.isoformat()), ensure_ascii=False, separators=(",", ":"))
                    write_bytes_atomic(path, text.encode("utf-8"))
                identity = payload.get("identity") or {}
                changes.append({"path": str(path.relative_to(root)), "country": country, "exchange": identity.get("exchange"),
                                "ticker": identity.get("ticker"), **change})
            except Exception as exc:                       # one bad file must not stop the run; it is reported
                errors.append(f"{path.relative_to(root)}: {type(exc).__name__}: {str(exc)[:160]}")
    report = {"applied": apply, "at": now.isoformat(), "statuses": dict(statuses), "changes": changes, "errors": errors,
              "backup": str(backup) if apply and changes else None}
    if apply and changes:
        write_bytes_atomic(backup / "report.json", json.dumps(report, ensure_ascii=False, indent=1).encode("utf-8"))
    return report


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--apply", action="store_true", help="write the changes (default: dry run)")
    parser.add_argument("--countries", default=",".join(COUNTRIES), help="comma separated; European countries only")
    args = parser.parse_args(argv)
    countries = tuple(c.strip().upper() for c in args.countries.split(",") if c.strip())
    if not set(countries) <= set(COUNTRIES):
        parser.error(f"countries must be among {','.join(COUNTRIES)}")
    report = run(apply=args.apply, countries=countries)
    fields = Counter(name for change in report["changes"] for name in change["values"])
    per_country = Counter(change["country"] for change in report["changes"])
    print(f"ESEF_REREAD {'applied' if args.apply else 'dry-run'} snapshots_changed={len(report['changes'])} "
          f"fields={dict(fields)} countries={dict(sorted(per_country.items()))} statuses={report['statuses']} errors={len(report['errors'])}")
    for line in report["errors"][:20]:
        print(f"ESEF_REREAD error {line}")
    if report["backup"]:
        print(f"ESEF_REREAD backup {report['backup']}")
        print(f"ESEF_REREAD rollback: cp -a {report['backup']}/fundamentals/. {data_root()}/fundamentals/")
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
