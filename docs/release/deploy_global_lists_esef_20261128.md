# Deploy plan: PR #132, PR #133 and PR3 (written 2026-11-28, NOT executed)

## When
Any day, **09:00-12:30 UTC**: outside the restart windows (22:45-02:00, 17:00-19:10, 21:15-22:15), the weekday price refresh
(17:00-22:45) and the German benchmark job (about 12:55). About 40 minutes with PR3, most of it waiting for jobs and the 30-minute check.

## 0. Merge (GitHub)
1. #132, wait for CI. 2. #133. 3. PR3: change its base to `main`, wait for CI, merge.
The three merge without conflicts. After each merge check that the "Deploy backend" run is **skipped** (`deploy/deploy-scope.sh` gives
`deploy=false`). If another PR was merged in between, rerun the tests on the final commit. To leave PR3 out, stop after step 2 and skip section 4.

## 1. Release
```
cd /home/ubuntu/biap-global/BIAP
date -u; git log -1 --oneline; git status --short          # tracked files must be clean
curl -s http://127.0.0.1:8091/global/status | python3 -c 'import sys,json;d=json.load(sys.stdin);print({k:v for k,v in d.items() if k.endswith("AgentEnabled") or k=="decisionAccuracyEnabled"})'
git rev-parse HEAD                                          # note as PREV (today 60bdab1)
cp -a /var/lib/biap-global/universe /var/lib/biap-global/backup-pre-universe-refresh-$(date -u +%Y%m%dT%H%M%SZ)
git fetch origin main && git checkout --detach origin/main
sudo deploy/restart-global-prod.sh $(git rev-parse --short HEAD)
```
The script backs up fundamentals and scan-cache to `/var/backups`, runs the tests and restarts. If the tests fail it does not restart:
run `git checkout --detach PREV` at once, so no job reads the new tree.
Flags stay as they are; `.env.global` is not edited.

## 2. List job: install, run once by hand, enable
Run immediately after the restart. Until it finishes, IN/BSE has no usable list (`/global/instruments/IN/BSE` answers 503).
```
sudo install -m 644 deploy/systemd/biap-global-universe-refresh.service deploy/systemd/biap-global-universe-refresh.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl start biap-global-universe-refresh.service        # waits about 7 minutes
systemctl show biap-global-universe-refresh.service -p Result -p ExecMainStatus
journalctl -u biap-global-universe-refresh --since "-20min" --no-pager | grep -E "UNIVERSE_SYNC (warning|failed|complete)"
```
Pass: `Result=success`, `failed_without_list=0`, `saved` at least 30 of 35. Warnings are expected for GB/LSE (and seen once for NZ/NZX).
Only after a pass:
```
sudo systemctl enable --now biap-global-universe-refresh.timer
systemctl list-timers biap-global-universe-refresh.timer --no-pager
```

## 3. Checks (127.0.0.1:8091)
| # | Check | Pass |
|---|---|---|
| a | `/health` commit | the deployed sha |
| b | `/global/status` flags | same as in step 1 |
| c | 3 concurrent `GET /global/instruments/DE/FRANKFURT?limit=500` (first thing after the restart) | each 200 under 1 s |
| d | `systemctl show biap-global -p MemoryPeak` right after c | under 300 MB (staging 109 MB) |
| e | POST `/global/risk` US NASDAQ AAPL; DE XETRA SAP | 200 under 1 s; LOW preliminary / LOW not_calibrated, as on 28 Nov |
| f | POST `/global/risk` JP TSE_JP 5243; an Iranian ticker | 422 (if still listed); 404 |
| g | POST `/global/risk` DE FRANKFURT `NOSUCHTICKER` | 200, `dataNotYetAvailable: true`, under 1 s |
| h | after the job: `GET /global/instruments/IN/BSE?limit=5` | 200 |
| i | POST `/global/analyze` AAPL | 200 |
| j | `journalctl -u biap-global --since "-15min" --no-pager \| grep -ciE "traceback\|error\| 5[0-9][0-9] "` | 0 (do not call IN/BSE before the job) |
| k | after 30 minutes: j again, `NRestarts`, `MemoryPeak` | 0 errors, 0 restarts |

## 4. PR3 only: re-read the stored filings (after section 3 passes)
```
cd /home/ubuntu/biap-global/BIAP/analysis
run() { env BIAP_GLOBAL_DATA_DIR=/var/lib/biap-global DECISION_LOGIC_VERSION=v2 PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 \
        .venv-global/bin/python -m global_markets.esef_reread "$@"; }
run                      # dry run, about 5 minutes
run --apply              # prints the backup directory and the rollback command: keep both
```
Pass for the dry run: about 155 snapshots (staging 2026-11-28), `errors=0`. A very different number: stop and report.
After `--apply` (no restart needed):
| Check | Pass |
|---|---|
| POST `/global/risk` IT EURONEXT_MILAN ENEL / ENI / PRY / TRN; FR EURONEXT_PARIS AIR | MEDIUM / LOW / LOW / MEDIUM; MEDIUM |
| a second `run` | `snapshots_changed=0` |
| checks e, j | unchanged, 0 errors |

## Rollback (each part can be undone alone; do them in this order)
```
# R: snapshots (no restart)
cp -a <backup dir printed by --apply>/fundamentals/. /var/lib/biap-global/fundamentals/
# timer and job
sudo systemctl disable --now biap-global-universe-refresh.timer
sudo systemctl stop biap-global-universe-refresh.service
cp -a /var/lib/biap-global/backup-pre-universe-refresh-<stamp>/. /var/lib/biap-global/universe/     # only if the new lists are wrong
# code
cd /home/ubuntu/biap-global/BIAP && git checkout --detach PREV && sudo systemctl restart biap-global.service
curl -s http://127.0.0.1:8091/health
```
Rollback triggers: any check a-j fails, the service restarts by itself, or memory passes 500 MB.
After a code rollback the old list behaviour (download inside requests) is back.

## Known effects
- The first scan after the job applies about six weeks of listing changes at once.
- The new job does not refresh Iran's stored lists. Users see no difference: until now requests returned the stored copy too.
- With PR3, scores of companies with a held-for-sale group can change at their next analysis.
