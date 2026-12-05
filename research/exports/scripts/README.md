# Export scripts (PILOT, 2026-12-05)
- `collect.py <stop-HHMM>`: read-only. Copies the analysis-ledger sqlite files, reads the stored scan result per instrument and calls the cache-only POST /global/risk and /global/performance on 127.0.0.1:8091. Resumable (`rows.jsonl`). Known defect: the stop-time check is wrong for times after 12:00 UTC (the 2026-12-05 run did not stop at 22:30).
- `build.py <rows.jsonl> <out-dir> <date> <commit>`: writes the xlsx, csv and sha256 files.
Run with the production venv python under `systemd-run -p MemoryMax=2G`, outside the restricted windows.
