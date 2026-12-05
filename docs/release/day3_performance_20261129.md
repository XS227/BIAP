# Day 3: enable the Performance agent in production (prepared 2026-11-29, NOT done)

Scope: one flag, `PERFORMANCE_AGENT_ENABLED`, in `/home/ubuntu/biap-global/BIAP/analysis/.env.global` (read by `biap-global.service` through `EnvironmentFile`). The Decision Accuracy and Risk flags stay as they are. The agent is advisory and read-only: it computes a level from stored statements on request and changes no score, tier, call or ledger. Iranian listings answer 404.

## Before Day 3
1. **The Risk deploy is done** (`docs/release/deploy_global_lists_esef_20261128.md`, PR #132, #133 and optionally #134). #132 is required: without it a Performance request can download an exchange list.
   In that plan the command `git fetch origin main && git checkout --detach origin/main` is **wrong** in the production tree: it only fetches `feat/biap-global` by default, so `origin/main` stays old. Use
   `git fetch origin +refs/heads/main:refs/remotes/origin/main && git checkout --detach origin/main` and check `git merge-base --is-ancestor <previous commit> HEAD`.
2. The universe job has succeeded once (`systemctl show biap-global-universe-refresh.service -p Result` = `success`).
3. **Owner decision:** release PR #131 first or not. It adds a guard that gives no level for impossible statement values (41 rows below) and `deploy/enable-global-agent.sh performance`, which runs these steps with automatic rollback. #131 merges cleanly on top of #132-#134 (trial merge only; not tested together).
4. **Owner decision:** the Germany limit below (almost no DETERIORATING there).

## State verified on 2026-11-29 02:17 UTC (nothing changed)
- `/health` commit `60bdab1`; `/global/status`: `decisionAccuracyEnabled: true`, `riskAgentEnabled: true`, `performanceAgentEnabled: false`.
- `POST /global/performance` answers 404. `.env.global` has no `PERFORMANCE_AGENT_ENABLED` line, is owned by `ubuntu`, mode 600.
- Staging: local merge of main (`60bdab1`) + #132 (`f74b6a1`) + #133 (`ebc1441`) + #134 (`c0f6b63`), a copy of the production data, the stored-filing re-read applied (155 snapshots), flag on, outbound network blocked. The universe job was not run on this copy: stored lists as of 2026-11-28.

## Who sees it
The app code has the Performance card and shows it only when `/global/status.performanceAgentEnabled` is true (app unit tests 46/46). The published APK (`BIAP-Global-latest.apk`, 0.3.24, 2026-11-04) contains **none** of the agent screens, so installed users see no change. Showing the card needs a new app build and publication, which is a separate approval.

## When
After the release above, outside 22:45-02:00 UTC and the refresh windows (EU about 17:00-19:10, US about 21:15-22:15 UTC); 09:00-12:30 UTC suits, avoiding the German benchmark job (about 12:55). The restart drops requests in flight for a few seconds (one worker).

## Steps (run as `ubuntu`)
```
cd /home/ubuntu/biap-global/BIAP/analysis
curl -s http://127.0.0.1:8091/health                       # note the commit; it must be the released one
# 1. back up the env file
cp -p .env.global .env.global.bak-$(date -u +%Y%m%dT%H%M%SZ)-performance
grep -c '^PERFORMANCE_AGENT_ENABLED=' .env.global          # expect 0; if not, stop
# 2. add the flag (the leading newline protects against a file without a final newline)
printf '\nPERFORMANCE_AGENT_ENABLED=1\n' >> .env.global
# 3. restart
date -u +%FT%TZ | tee /tmp/day3-start
sudo systemctl restart biap-global.service
# 4. wait until healthy (max 60 s); same commit as before
for i in $(seq 1 30); do curl -fsS http://127.0.0.1:8091/health && break; sleep 2; done
```
With #131 released, steps 1-4 are replaced by `deploy/enable-global-agent.sh performance`; run checks b, c, d and h below as well.

## Checks
Run a to d in this order (c must come before `/global/analyze`, which uses more memory).
```
B=http://127.0.0.1:8091
# a) only this flag changed
curl -s $B/global/status | python3 -c 'import sys,json;d=json.load(sys.stdin);print({k:v for k,v in d.items() if "gent" in k or "ccuracy" in k})'
# b) sample stocks
python3 - <<'PY'
import json, time, urllib.request, urllib.error
def call(body):
    req = urllib.request.Request('http://127.0.0.1:8091/global/performance', json.dumps(body).encode(), {'content-type': 'application/json'})
    t = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=30) as r: code, raw = r.status, r.read()
    except urllib.error.HTTPError as e: code, raw = e.code, e.read()
    return code, json.loads(raw), time.monotonic() - t
for c, e, t in [('US','NASDAQ','AAPL'), ('DE','XETRA','SAP'), ('DE','XETRA','SIE'), ('IT','EURONEXT_MILAN','ENEL'), ('IT','EURONEXT_MILAN','ENI'),
                ('JP','TSE_JP','7203'), ('JP','TSE_JP','5243'), ('IR','TSE','X'), ('DE','FRANKFURT','NOSUCHTICKER')]:
    code, d, dt = call({'country': c, 'exchange': e, 'ticker': t}); rel = d.get('relative') or {}
    print(f"{c}:{t:13} {code} {dt:.2f}s abs={d.get('absoluteLevel')} rel={rel.get('level')} scope={rel.get('scope')} status={d.get('status')} "
          f"nya={d.get('dataNotYetAvailable')} {d.get('detail', '')}")
PY
# c) three concurrent Frankfurt requests, then memory
for t in SAP SIE NOSUCHTICKER; do curl -s -o /dev/null -w "$t %{http_code} %{time_total}s\n" -X POST $B/global/performance \
  -H 'content-type: application/json' -d "{\"country\":\"DE\",\"exchange\":\"FRANKFURT\",\"ticker\":\"$t\"}" & done; wait
systemctl show biap-global -p MemoryPeak -p MemoryCurrent -p NRestarts
# d) no list file written by the requests (do not run across 05:00 UTC, when the universe job writes)
find /var/lib/biap-global/universe -type f -newermt "$(cat /tmp/day3-start)" | wc -l
# e) the other agents are unchanged
curl -s -o /dev/null -w "%{http_code}\n" -X POST $B/global/risk -H 'content-type: application/json' -d '{"country":"US","exchange":"NASDAQ","ticker":"AAPL"}'
curl -s -o /dev/null -w "%{http_code}\n" "$B/global/accuracy/summary?horizon=1"
# f) the rest of Global is unaffected
curl -s -o /dev/null -w "%{http_code}\n" -X POST $B/global/analyze -H 'content-type: application/json' -d '{"country":"US","exchange":"NASDAQ","ticker":"AAPL"}'
# g) journal since the restart: no traceback, no 5xx
journalctl -u biap-global --since "-15min" --no-pager | grep -ciE "traceback|error| 5[0-9][0-9] "
```

| Check | Pass |
|---|---|
| a | `decisionAccuracyEnabled`, `riskAgentEnabled`, `performanceAgentEnabled` all True |
| b | the table below; every answer under 1 s (staging 0.01-0.2 s) |
| c | each answer under 1 s; `MemoryPeak` under 300 MB (staging peak 108 MB with 3 Frankfurt requests, 145 MB mixed, 137 MB over 240 requests); `NRestarts=0` |
| d | 0 (if not 0, check whether a scan or the universe job ran in those minutes: they may write lists) |
| e | 200 and 200 |
| f | 200 |
| g | 0 |
| h | after 30 minutes: g with `--since "-30min"` still 0, `NRestarts=0`, `MemoryPeak` under 500 MB |

Expected for b (staging 2026-11-29). A level may differ only if a stored statement or the stock's sector in the list changed; check the reasons before treating it as a failure.

| Stock | HTTP | absolute | relative | scope | status |
|---|---|---|---|---|---|
| US AAPL | 200 | STRONG | STRONG (80th percentile) | sector+market | OK |
| DE SAP | 200 | STRONG | STRONG (81st) | sector+market | OK |
| DE SIE | 200 | STRONG | STRONG (82nd) | sector+market | OK |
| IT ENEL | 200 | DETERIORATING (net margin -4.0 pp, net income -32%) | DETERIORATING | sector | OK |
| IT ENI | 200 | STABLE | STABLE (54th) | sector | OK |
| JP 7203 | 200 | none | none | - | INSUFFICIENT_DATA, data not yet available |
| JP 5243 | 422 | | | | not a supported operating-company equity |
| IR (any) | 404 | | | | country excluded |
| DE FRANKFURT NOSUCHTICKER | 400 | | | | not listed (Risk answers 200 "data not yet available" instead) |

Cache-only: on staging, with the network blocked and every attempt logged, the sample requests, the concurrency runs and 240 mixed requests made **0 outbound attempts** and the sample requests wrote **0 data files**.

## Re-measured on 2026-12-05 (production `3265790`, PR A and PR B deployed)
Measured in-process against the production tree and data (cache-only route function, outbound blocked, flag on in the process only; no file written):
- The Before-Day-3 items are done: #132, #133, #134, #131, #136, #139 (prices) and #140 (statements) are released; the universe job succeeded; the German prior-year limit is accepted (known limit 1).
- AAPL now stores the FY2026 filing (period end 2026-09-26). Table for check b: every row unchanged (AAPL, SAP, SIE STRONG/STRONG; ENEL DETERIORATING; ENI STABLE; 7203 INSUFFICIENT_DATA; 5243 422; Iran 404; NOSUCHTICKER 400), each answer 0.02-0.10 s.
- The 12-market distribution (7,629 listings, all 200) is identical to the table below: S/St/W/D 1508/1297/1785/1219 absolute, 1194/2390/926/1211 relative, 1,820 without a level. The refreshed US snapshots mostly carry the filings that were already stored.
- The "Peer reference" note below (no rebuild needed) was true on 2026-11-29. On 2026-12-05 stored US snapshots are newer than the 2026-11-25 peer file; compare a rebuild before relying on percentile edges.

## Expected distribution (staging, 12 covered markets, 7,629 listings, all answered 200)
S = STRONG, St = STABLE, W = WEAK, D = DETERIORATING. "n/a" = financial institution.

| Market | Listings | Absolute S / St / W / D | none | Relative S / St / W / D | none | none: n/a / not yet / too little |
|---|---:|---|---:|---|---:|---|
| US NASDAQ | 3015 | 372 / 284 / 1046 / 577 | 736 | 384 / 954 / 325 / 573 | 779 | 509 / 205 / 22 |
| US NYSE | 1790 | 477 / 269 / 188 / 258 | 598 | 279 / 487 / 165 / 258 | 601 | 395 / 195 / 8 |
| GB LSE | 527 | 120 / 109 / 104 / 79 | 115 | 97 / 152 / 69 / 77 | 132 | 79 / 17 / 19 |
| IT Milan | 193 | 54 / 47 / 18 / 31 | 43 | 35 / 67 / 16 / 31 | 44 | 31 / 6 / 6 |
| SE Stockholm | 401 | 108 / 98 / 60 / 81 | 54 | 78 / 129 / 59 / 81 | 54 | 51 / 0 / 3 |
| NO Oslo | 144 | 43 / 21 / 18 / 46 | 16 | 27 / 41 / 13 / 46 | 17 | 14 / 0 / 2 |
| DE XETRA | 411 | 79 / 136 / 118 / **8** | 70 | 78 / 157 / 92 / **8** | 76 | 51 / 10 / 9 |
| DE Frankfurt | 501 | 90 / 160 / 141 / **10** | 100 | 94 / 178 / 108 / **10** | 111 | 64 / 13 / 23 |
| FR Paris | 294 | 67 / 87 / 42 / 63 | 35 | 55 / 101 / 37 / 62 | 39 | 24 / 5 / 6 |
| NL Amsterdam | 97 | 21 / 21 / 18 / 18 | 19 | 16 / 31 / 12 / 18 | 20 | 17 / 0 / 2 |
| FI Helsinki | 147 | 43 / 38 / 24 / 24 | 18 | 24 / 62 / 19 / 24 | 18 | 15 / 2 / 1 |
| ES Madrid | 109 | 34 / 27 / 8 / 24 | 16 | 27 / 31 / 11 / 23 | 17 | 11 / 2 / 3 |
| **Total** | **7629** | **1508 / 1297 / 1785 / 1219** | **1820** | **1194 / 2390 / 926 / 1211** | **1908** | **1261 / 455 / 104** |

76% of listings have an absolute level. Every market has all four levels.

## Known limits (not fixed by this plan)
1. **Germany:** DETERIORATING is 2% of rows with a level, 19-36% elsewhere. The prior-year net margin is stored for only 6% (XETRA) and 9% (Frankfurt) of them, so the two profit trend signals can rarely fire; a deteriorating German company shows STABLE or WEAK (or STRONG). Also, 619 rows with a level have no statement period date, all German (about 83% of German rows with a level).
2. 88 rows have an absolute level but no relative level (too few peers). The app then shows the absolute word, greyed, in the "vs sector" slot (`mobile-global/src/components/agent-sections.tsx`, `PerformanceAgentSection`).
3. 41 rows have a level although the values are impossible by #131's rule (37 with net income above 5x total assets, 4 with negative revenue): 29 WEAK, 9 DETERIORATING, 3 STABLE; 23 on NASDAQ, 15 on LSE. With #131 they would get no level (estimate: its rule applied to the staging rows).
4. 147 DETERIORATING rows have 4 or 5 static points: two trend signals override a strong level (as designed).
5. 12 levels rest on statements ending before December 2024.
6. Market-wide fallback is used for 792 of 2,236 NASDAQ and 653 of 1,189 NYSE relative levels.
7. A "data not yet available" answer shows in the app as "Not enough data" (the reason line says it).
8. An unlisted ticker answers 400; the app shows "Temporarily unavailable".

## Peer reference (`performance_peers_20261125b.json`)
Built 2026-11-25 (4 days old). The newest stored statement was fetched 2026-10-28, and no production snapshot file is newer than the build. **#134 needs no rebuild:** the agent does not use current assets, current liabilities or retained earnings, and a rebuild before and after the re-read gives identical peer arrays. A rebuild from today's data differs from the shipped file by one issuer and a few values (the inventory hash differs, so the 25 November input copy was not identical); it changes 0 absolute and 2 of 7,629 relative levels. Rebuild when stored statements are refreshed again.

## Watch
Repeat check h after 30 minutes, after the same day's price refresh and the next morning: 0 errors, 0 restarts, `MemoryPeak` under 500 MB.

## Rollback (under one minute, no data change)
Triggers: any check a-g fails, a 5xx or traceback, the service restarts by itself, or memory passes 500 MB.
```
cd /home/ubuntu/biap-global/BIAP/analysis
sed -i '/^PERFORMANCE_AGENT_ENABLED=/d' .env.global      # or: cp -p .env.global.bak-<stamp>-performance .env.global
sudo systemctl restart biap-global.service
for i in $(seq 1 30); do curl -fsS http://127.0.0.1:8091/health && break; sleep 2; done
curl -s -o /dev/null -w "%{http_code}\n" -X POST http://127.0.0.1:8091/global/performance -H 'content-type: application/json' -d '{"country":"US","exchange":"NASDAQ","ticker":"AAPL"}'     # 404 again
```
With #131 released: `deploy/enable-global-agent.sh --rollback performance`. An app that has the screens hides the card by itself.

## Not part of Day 3
A new app build, a peer rebuild, the Germany prior-year extraction, the app label for a missing relative level, and any change to scores, tiers or calls. Each needs its own approval.
