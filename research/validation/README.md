# BIAP full agent validation (pipeline, work in progress)

Read-only on production. Staging = offline server (`tools/staging_offline_server.py`, outbound network blocked) on a COPY of `/var/lib/biap-global` (copied 2026-12-05/06 by rsync + sqlite backup API; excludes backup-*, logs, playwright).
- `run-staging.sh`: staging server, port 8197, `MemoryMax=2G`, production flags copied by name.
- `valrun.py <country> <exchange>`: re-analysis of every instrument of one market (`/global/analyze`, `/global/risk`, `/global/performance` on staging), resumable, respects restricted windows (22:30-02:00, 05:00-05:15, weekday EU/US refresh windows).
- `driver.sh`: runs the 12 markets one after another.
- `valcheck.py`: independent checker. Verdicts PASS / FAIL / NOT_APPLICABLE / INSUFFICIENT_DATA with error classes OK, MISSING_DATA, NOT_APPLICABLE_MODEL, CALC_ERROR, AGENT_FAILURE, MISSING_RESULT_WITH_INPUTS, INCONSISTENT.

Reference formulas (written from the literature / owner-approved specs): Altman Z'' (1995); Zmijewski (1984) in two published parameterisations (rounded textbook form and Table-3 estimates); Risk D2 rules (docs/agents/risk_d2_20261127.md) re-derived from model values; Performance composite and mid-rank percentiles re-derived from the stored peer file; decision-agent figures recomputed from the company statement fields.
