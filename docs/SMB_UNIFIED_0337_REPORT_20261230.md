# BIAP Global – unified SMB build 0.3.37 (versionCode 40) and Issue #187 round 1

Test line only (`com.biap.global.smbtest`). No merge to main, no stable release, no production deployment. `app.json` (0.3.28 / 31), frozen research, tags and scientific formulas are untouched.

## 1. What "the two SMB versions" are in the repository
Only one SMB line exists in git (`feat/smb-nordic-20261228`). The other sources of agent work are:

| Source | State | Decision |
|---|---|---|
| `feat/smb-nordic-20261228` (My Company V2, 0.3.36) | complete, tested | base of the unified build |
| `main` (#182 Nordic vendor quotes, #184 resource limits, #185 SQLite close) | newer than the SMB branch by 7 commits | **merged into the SMB branch** (clean, no conflicts, full suite green) |
| Accounting & ERP agent, PR #180 (`feat/accounting-agent-141-20261211`) | already an ancestor of the SMB branch | nothing to merge; invoice/VAT/OCR tests run in the suite |
| `feat/experimental-risk-models-20261218` (experimental models, optimised coefficients) | not approved, staging-only, models outside the repository, local branch | **not merged on purpose**: experimental coefficients stay separate from validated models until approved |
| `feat/financial-sector-signals` | 508 commits behind main, one commit (ROE / equity-to-assets for financial issuers) | not merged: stale; the SMB financial model rules already exclude banks and insurers from bankruptcy models |

If a second SMB version exists outside git (another machine, another branch name), it was not visible here; tell me where it is and I will compare it with the same table.

## 2. Agent improvements: merged, tested, incomplete
| Agent / improvement | In SMB branch | SMB (non-listed) | Listed | Tests | Status |
|---|---|---|---|---|---|
| Financial health: Altman Z″, Zmijewski, liquidity, solvency, profitability, DSCR, interest coverage, working capital, ROA/ROE | yes | yes (private-company variants) | yes | 21 + 16 profile tests, hand-computed | merged, tested |
| Model applicability (no bankruptcy models for banks / insurers) | yes | yes | yes | in financial_intel tests | merged, tested |
| Risk assessment, existing Risk Agent output (read-only) | yes | n/a (needs market data) | yes, when `RISK_AGENT_ENABLED` | listed tests | merged; shown only for listed |
| Early warning signals (rule list, every rule reported) | yes | yes | yes | insights v2 (17) | merged, tested |
| Management interpretation, 11 sections, confirmed vs possible | yes | yes | yes | insights v2, Issue #187 values (5) | merged, tested |
| Cohort retention (pp, relative, weighted/unweighted, eligible cohorts) | yes | yes | n/a | cohort (5) | merged, tested |
| Cash flow agent (runway, warnings, no profit substitution) | yes | yes | official statements populate it | 20 | merged, tested |
| Forecast 3/6/12 months with backtest, intervals, break-even, sensitivity | yes | yes | yes | 22 + 5 mobile | merged, tested |
| Scenario analysis (never saved) | yes | yes | yes | forecast + unified route tests | merged, tested |
| Business Advisor v2 (9 components, coordination, 4 horizons) | yes | yes | yes | 14 + 6 route tests | merged, tested |
| Input routes: manual, CSV, Excel, PDF (confirmed), accounting (confirmed) | yes | yes | n/a | `test_smb_unified_agents.py` (6): same numbers whatever the route | merged, tested |
| Accounting APIs: Fiken, Fortnox, e-conomic, Tripletex (read-only) | yes | yes | n/a | mock-only tests; **no live credentials on the test server** | merged; live connection untested |
| Experimental / optimised-coefficient models | no | – | – | – | **incomplete by design**: awaiting approval, kept apart |
| External AI interpretation | no | – | – | – | **not implemented**: needs explicit consent flow |
| Cash balances from accounting connectors | no | – | – | – | incomplete: no connector exposes them |

## 3. Issue #187
### P0 connectivity (market search)
Findings (read-only checks against the live server):
- TLS is healthy from here: chain valid (Let's Encrypt YE2 -> Root YE -> ISRG X2 -> X1, 4 certificates sent), TLS 1.2 and 1.3, SNI works, 30 sequential and 25 parallel handshakes all succeeded, post-quantum ClientHello also works. No certificate validation is disabled anywhere.
- All 39 configured exchanges answered a search in 0.01–2.3 s (script `deploy/staging-smb/market_matrix.py`; includes AMZN, AAPL, Ford, Volvo, Shell, Equinor, Nokia, Novo, Siemens, Total, ASML).
- The **first** US/NASDAQ search after idle took **27.7 s**, longer than the app's old 25 s timeout. That explains "hangs" on ordinary equities; the same query is 0.15 s when warm.
- Port 443 is an nginx `stream` SNI router shared with other services; its logs are root-only, so a server-side `SSLHandshakeException: connection closed` could **not** be confirmed or ruled out from here. A root check is needed: `grep` the phone's source address in `/var/log/nginx/stream-access.log` around the failure time for `status=502` or `dur=0`.
Changes: market search timeout 25 s -> 45 s with one bounded retry; transport errors are classified (TLS, DNS, timeout, offline, other) and shown in plain wording as a connection problem, never as an empty result, never as missing data, never as a request for private data; the technical text is kept for reporting. Tests: 2 new (TLS classification and retry count, empty result is not an error).
Not done: Android device test over Wi-Fi and mobile (no device here).

### P1 shared company context
Already in place (0.3.35/0.3.36) and re-tested end to end: create/edit/switch company, persistence, separate Fjordbakeri demo (12 months, all ten modules, never overwrites real data), listed issuer selected directly with its own company type, per-company encrypted data, tenant isolation, honest connector status. Pricing works from the fields that exist (unit cost and competitor price optional; missing ones listed as missing information).
Not done: a single company selector across the Markets-side modules (SQL, EDA, Anomaly, Governance, Forecast, Strategy). Those screens are outside My Company and were not changed.

### P2 management interpretation
Screenshot values reproduced by hand-calculation test: revenue 186 500 -> 197 200 (+5.74 %), costs 136 000 -> 140 500 (+3.31 %), customers 431 -> 455, margin on entered costs 27.08 % -> 28.75 % = **+1.7 percentage points**, revenue minus entered costs +12.28 %. Changes: per-customer amounts keep two decimals at any size; single-period (or too short) data now reports "not enough data" instead of "no risk / none found"; texts name "costs you entered, not accounting profit". Frozen Altman / Risk Agent formulas and thresholds untouched.

## 4. Tests (final)
- Python **3131 passed, 19 skipped, 0 failed** (18 OCR, 1 LibreOffice).
- Mobile tsc clean, **231/231**.
- Live end-to-end over HTTPS on the staging server **199/199**.
- UI flow for the new screens: **12/12**.

## 5. Known limitations
As in the 0.3.36 report, plus: stream-router logs not readable by this account; no Android device test; experimental models and external AI excluded; no live accounting credentials.
