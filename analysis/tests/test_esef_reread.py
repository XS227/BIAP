"""One-off re-read of stored ESEF filings: fills only empty balance-sheet fields from the same statement, with backup and rollback."""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from global_markets import esef_reread, offline_guard

INST, DUR = "2026-01-01T00:00:00", "2025-01-01T00:00:00/2026-01-01T00:00:00"
DOC = "1INFO:test"


def fact(concept, value, period=INST):
    return {"value": str(value), "dimensions": {"concept": f"ifrs-full:{concept}", "entity": "scheme:LEI", "period": period,
                                                "unit": "iso4217:EUR"}}


FACTS = [fact("Revenue", 1000, DUR), fact("Assets", 900), fact("Equity", 400), fact("Liabilities", 500),
         fact("CurrentAssets", 300), fact("CurrentLiabilities", 200), fact("RetainedEarnings", 150)]


@pytest.fixture()
def data(tmp_path, monkeypatch) -> Path:
    monkeypatch.setenv("BIAP_GLOBAL_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("BIAP_GLOBAL_ONLINE_FIRST", "1")      # production setting: the job must store anyway
    package = tmp_path / "cache" / "oam-esef" / "packages" / (hashlib.sha256(DOC.encode()).hexdigest() + ".json")
    package.parent.mkdir(parents=True)
    package.write_text(json.dumps({"schemaVersion": 4, "facts": FACTS}), encoding="utf-8")
    return tmp_path


def snapshot(root: Path, ticker="AAA", country="IT", **fundamentals) -> Path:
    values = {"reporting_currency": "EUR", "total_assets": 900.0, "total_equity": 400.0, "current_assets": None,
              "current_liabilities": None, "retained_earnings": None, **fundamentals}
    payload = {"schemaVersion": 11, "fetchedAt": "2026-10-28T00:00:00+00:00", "filingPeriodEnd": "2025-12-31",
               "identity": {"country": country, "exchange": "X", "ticker": ticker}, "fundamentals": values,
               "raw_provider_fields": {"oam_document_id": DOC}, "evidenceContract": {"values": {"current_assets": None}}}
    path = root / "fundamentals" / country / "X" / f"{ticker}-1" / "latest.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_dry_run_reports_and_writes_nothing(data, capsys):
    path = snapshot(data)
    before = path.read_bytes()
    assert esef_reread.main([]) == 0
    assert path.read_bytes() == before and not list(data.glob("backup-*"))
    assert "dry-run snapshots_changed=1" in capsys.readouterr().out


def test_apply_fills_empty_fields_backs_up_and_rolls_back(data):
    path = snapshot(data)
    before = path.read_bytes()
    offline_guard.install()
    try:
        report = esef_reread.run(apply=True)
    finally:
        offline_guard.uninstall()
    after = json.loads(path.read_text(encoding="utf-8"))
    assert after["fundamentals"]["current_assets"] == 300 and after["fundamentals"]["current_liabilities"] == 200
    assert after["fundamentals"]["retained_earnings"] == 150 and after["evidenceContract"]["values"]["current_assets"] == 300
    assert after["fetchedAt"] == "2026-10-28T00:00:00+00:00"                      # freshness is not faked
    assert after["raw_provider_fields"]["esef_reread"]["filing"] == f"oam:{DOC}"
    backup = Path(report["backup"])
    assert (backup / "report.json").exists()
    shutil.copytree(backup / "fundamentals", data / "fundamentals", dirs_exist_ok=True)      # the documented rollback
    assert path.read_bytes() == before


def test_a_stored_value_is_never_changed(data):
    path = snapshot(data, current_assets=111.0)
    esef_reread.run(apply=True)
    after = json.loads(path.read_text(encoding="utf-8"))["fundamentals"]
    assert after["current_assets"] == 111.0 and after["current_liabilities"] == 200


@pytest.mark.parametrize("override", [{"total_assets": 950.0}, {"total_assets": None}, {"reporting_currency": "SEK"}])
def test_a_filing_that_is_not_the_stored_statement_is_not_used(data, override):
    path = snapshot(data, **override)
    before = path.read_bytes()
    report = esef_reread.run(apply=True)
    assert path.read_bytes() == before and report["changes"] == []
    assert report["statuses"] == {"filing_does_not_match_stored_statement": 1}


def test_second_run_changes_nothing_and_other_countries_are_ignored(data):
    snapshot(data)
    iran = snapshot(data, country="IR")
    before = iran.read_bytes()
    assert len(esef_reread.run(apply=True)["changes"]) == 1
    assert esef_reread.run(apply=False)["changes"] == [] and iran.read_bytes() == before
    with pytest.raises(SystemExit):
        esef_reread.main(["--countries", "IR"])
