# BIAP full agent validation (pipeline, work in progress)

Read-only on production. Staging = offline server (`tools/staging_offline_server.py`, outbound network blocked) on a COPY of `/var/lib/biap-global` (copied 2026-12-05/06 by rsync + sqlite backup API; excludes backup-*, logs, playwright).
- `run-staging.sh`: staging server, port 8197, `MemoryMax=2G`, production flags copied by name.
- `valrun.py <country> <exchange>`: re-analysis of every instrument of one market (`/global/analyze`, `/global/risk`, `/global/performance` on staging), resumable, respects restricted windows (22:30-02:00, 05:00-05:15, weekday EU/US refresh windows).
- `driver.sh`: runs the 12 markets one after another.
- `valcheck.py`: independent checker. Verdicts PASS / FAIL / NOT_APPLICABLE / INSUFFICIENT_DATA with error classes OK, MISSING_DATA, NOT_APPLICABLE_MODEL, CALC_ERROR, AGENT_FAILURE, MISSING_RESULT_WITH_INPUTS, INCONSISTENT.

Reference formulas (written from the literature / owner-approved specs): Altman Z'' (1995); Zmijewski (1984) in two published parameterisations (rounded textbook form and Table-3 estimates); Risk D2 rules (docs/agents/risk_d2_20261127.md) re-derived from model values; Performance composite and mid-rank percentiles re-derived from the stored peer file; decision-agent figures recomputed from the company statement fields.

## After-fix run (2026-12-06)
Staging code = origin/main (PRs O, P, R, S, T, U merged) + PR N (#160) + PR Q (#163), offline, on the copied data. Steps:
1. `recover_us.py`: SEC recovery for 415 US instruments with no stored statements (64 recovered); `recover_eps.py`: refresh of 188 profitable US issuers without EPS (93 got EPS).
2. `python -m global_markets.esef_reread --apply` on the staging copy twice (103 + 104 snapshots gain retained earnings from stored original ESEF filings).
3. `valrun2.py` / `driver2.sh` (all 12 markets), `valrun3.py` / `driver3.sh` (8 affected markets again after PR S/T/U).
4. `valcheck.py` (independent checker), `indep_validate.py` (132-instrument sample against SEC XBRL, stored original ESEF facts, Yahoo prices and FX), `valreport2.py` (workbook, csv, sha256).
