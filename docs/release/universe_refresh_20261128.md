# Exchange lists: daily refresh, no download inside a request (2026-11-28)

Not deployed. Nothing below has been run on production.

## What was wrong
- With `BIAP_GLOBAL_ONLINE_FIRST=1` a downloaded list was kept in memory only, and the code then re-read the **old** disk file: every
  request downloaded the list again and returned the old one.
- The stored lists were 27-57 days old: the only scheduled refresh (`biap-global-source-sync.timer`) is disabled, `ONLINE_FIRST`
  discarded list writes, and `universe_sync` covers the six background countries only.
- `/global/risk` could download a whole list (unknown ticker, or a stored list the code rejects such as IN/BSE with schema 23).

## What changes
- Instrument lists are written to disk also under `ONLINE_FIRST` (company filings and prices are unaffected).
- No API request downloads a list. A missing list gives 503 `data not yet available` on `/global/instruments`.
- `/global/risk` answers 200 "data not yet available" (no level) for a ticker that is not in the stored list.
- New job `universe_sync --all-markets` with `biap-global-universe-refresh.timer`, daily 05:00 UTC. It refreshes **lists only**, for the
  35 configured exchanges outside the agents' excluded countries (Iran is left out: its three stored lists stay as they are). Scans and
  filing jobs keep the six-country allowlist.
- A market that fails but has a usable stored list is logged as `UNIVERSE_SYNC warning` with the list's age. The unit fails only when a
  market has no usable stored list, or when no list was saved.
- Scheduled scans keep refreshing a stale list as before, and now the result is stored.

## Staging measurement (copy of the stored lists, 3 concurrent `GET /global/instruments/DE/FRANKFURT?limit=500`, 2 rounds)
| | peak memory | memory after | seconds per request | outbound lookups per round |
|---|---:|---:|---|---:|
| main (60bdab1) | 558 MB | 250 MB | 9.8 - 15.0 | 6 |
| this change, same old list | 109 MB | 105 MB | 0.10 - 0.31 | 0 |
| this change, list from the job | 106 MB | 103 MB | 0.11 - 0.32 | 0 |

First job run on a staging copy (before Iran was left out): 37 of 38 exchanges refreshed in 433 s, peak 449 MB, count changes between -6.2% and +3.7%. GB/LSE failed:
`api.londonstockexchange.com` resolved to no address from the server that day; it keeps its list of 2026-10-19.

Second run, after leaving Iran out and changing the exit rule: 33 of 35 saved, exit code 0, peak 451 MB, Iranian list files unchanged.
Warnings: GB/LSE (same address problem, list of 2026-10-19) and NZ/NZX (incomplete crawl, 176 of 177, list of 2026-10-14).

## Deploy (needs approval, outside the restart windows)
Run the job right after the restart: until then IN/BSE has no usable stored list.

```
cd /home/ubuntu/biap-global/BIAP
sudo deploy/restart-global-prod.sh <sha>
sudo install -m 644 deploy/systemd/biap-global-universe-refresh.service deploy/systemd/biap-global-universe-refresh.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl start biap-global-universe-refresh.service      # about 7 minutes; exit 1 only if a market has no list
journalctl -u biap-global-universe-refresh --since "-15min" --no-pager | grep UNIVERSE_SYNC
sudo systemctl enable --now biap-global-universe-refresh.timer
```

The first scan after the refresh sees about six weeks of listing changes at once (new tickers added, delisted ones leave the universe).

## Rollback
```
sudo systemctl disable --now biap-global-universe-refresh.timer
git checkout <previous sha> && sudo deploy/restart-global-prod.sh <previous sha>
```
The refreshed list files stay on disk and are readable by the previous code. Copy `/var/lib/biap-global/universe` before the first run
if the old lists should be restorable.

## Follow-ups (not in this change)
1. Precompute the market ranking outside `/global/analyze` (hourly first call takes several seconds).
2. systemd `MemoryHigh`/`MemoryMax` for `biap-global.service`.
3. `source_cache.read_json` reads a stale disk file before the newer in-memory copy, so under `ONLINE_FIRST` other raw sources
   (e.g. SEC company facts) can be downloaded again on each call.
4. A guard that rejects a refreshed list much smaller than the stored one.
5. Alerting when the refresh unit fails or a list is older than two days.
