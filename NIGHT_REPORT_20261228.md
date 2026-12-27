# Night report 2026-12-28: SMB / Nordic modules and market-data fixes

Branch `feat/smb-nordic-20261228` (from `main` f5b5a8a9). Nothing merged, deployed, restarted or released; no timers changed; no secret read or committed; no Anthropic call added; no research data, labels or results in the repository.
Feature flag `SMB_MODULES_ENABLED` is **off by default**; the accounting agent flag stays off.

## Test results (Python venv, whole `analysis/tests`)
**2761 passed, 18 skipped, 0 failed** (run on the final code of step 6; the baseline of `main` alone was not counted separately). New test files: `test_smb_core.py` 53, `test_smb_store_routes.py` 16,
`test_smb_connectors.py` 13, `test_global_http_retry.py` 6, `test_global_benchmark_no_session.py` 3, plus 3 new evaluator tests (14 in that file). Mobile tests/`tsc` were not run (no mobile code was changed; `node_modules` is not installed in this worktree).

## What was done (commits on the branch)
| Step | Commit | Result |
|---|---|---|
| merge | `c3f087e5` | PR #180 branch (accounting agent, flag off) merged cleanly into this branch. |
| 0 | `fe8b45c9` | Survey; `docs/SMB_NORDIC_STEP0_FINDINGS.md`. All four of SE, NO, DK, FI exist as country packs. The "12 markets" (`investment_mode.py`) are US:NASDAQ, US:NYSE, GB:LSE, IT:EURONEXT_MILAN, SE:NASDAQ_STOCKHOLM, NO:EURONEXT_OSLO, DE:XETRA, DE:FRANKFURT, FR:EURONEXT_PARIS, NL:EURONEXT_AMSTERDAM, FI:NASDAQ_HELSINKI, ES:BME_MADRID: **DK is not among them** (DK is a supported country and is price-refreshed, 13 exchanges in the refresh jobs). 31 country packs in total. |
| 1 | `618c1ff3` | Fixed data contract for 9 modules (kpi, risk, pricing, unit_economics, campaign, governance, journey, voc, behavior): English column names with Persian equivalents, `docs/SMB_DATA_GUIDE.md` (EN+FA), CSV template per module and one Excel workbook (`docs/smb/templates/`), generated from one source (a test fails if they drift). |
| 2 | `ee703c74` | Importer: manual rows, CSV (delimiter and cp1252/UTF-8 detection, Nordic headers), Excel (first sheet or the sheet named like the module; values only, formulas never evaluated), PDF by fixed rules (text layer, else the existing Tesseract OCR from PR #180 if installed). Numbers like `1 234,50`, `1.234,50`, `(120)`; ambiguous `1,234`/`1.234` are refused, not guessed. PDF figures are proposals with their source line, flagged `ambiguous` where columns could not be told apart, and **never saved or calculated until the user confirms**. No LLM. |
| 3 | `fb65dab0` | Private-company Altman Z'' (book equity, no market value; equals `risk_agent.altman_signal` on the same figures, tested), liquidity (current, quick, cash), margins, leverage, interest coverage, EBIT/debt service; calculators for the other 8 modules. A missing input switches off only what needs it and names it. |
| 4 | `e69828d1` | Per-customer encrypted store (Fernet, per-customer HKDF key from a master key file outside the repo, HMAC file names, atomic writes, key marker so a wrong key fails closed), `scripts/smb_migrate_datasets.py` (dry run by default; copies the shared JSON into encrypted per-customer files, never changes or deletes the source, idempotent), `scripts/smb_generate_key.py`, routes `/global/smb/*` (flag, token required, tenant isolation). Docs: `docs/SMB_STORAGE.md`. |
| 5 | `f1d0d437` | Read-only Tripletex and Fiken clients (`accounting/readers.py`): GET only, test hosts / allow-listed test companies only, credentials in memory only and redacted, OAuth state check. Mock-tested. Plan for Fortnox and e-conomic in `docs/ACCOUNTING_CONNECTORS_PLAN.md`. |
| 6 | `7479439c` | Market-data fixes (below). |

## Step 6: causes and fixes
* **US ReadTimeout.** Cause: `api.nasdaq.com` screener accepts the connection and sends no bytes. Reproduced from this server with plain `curl` (60 s, 0 bytes, over HTTP/1.1; HTTP/2 gets an immediate internal error), and by the manual run (below). The code made one single attempt with a 45 s timeout. It has failed every night since at least 2026-12-21. This looks like the provider blocking or tarpitting this server's address range, which code cannot fix. Fix in code: `global_markets/http_retry.py` (connect and read timeouts, at most 2 retries with 5 s / 15 s jittered backoff on timeout/connection/5xx; never retried on 403/429), used by the US screener and the Nasdaq Nordic client. Expect no improvement for US until the block is lifted or another source/route is chosen (decision below).
* **DK / FI / SE ReadTimeout.** Same single-attempt weakness; this endpoint is intermittent (all three worked in the manual runs tonight), so the retry should recover most failures. Not proven until deployed and observed over several nights.
* **DE benchmark REJECTED.** Cause: Deutsche Börse's delayed file service has no consolidated daily file on days without a Xetra session (Dec 25 holiday, Dec 26/27 weekend), the Twelve Data fallback then returns coverage 0, validation rejects the scan, and the old benchmark is (correctly) kept, but the job exits 1. Fix: `no_newer_session()` in `benchmark_refresh.py`: a rejection when the cached refresh is already newer than the close of the last completed session is reported `UNCHANGED`, exit 0, previous rows kept. A rejection with a newer session available (for example Monday 2026-12-21 22:11) stays a failure. Not fixed: that Monday outage itself (cause not visible in the logs).
* **performance-evaluator exit 2.** Cause: its TSETMC relay host was unreachable (network unreachable at 10:10, HTTP errors at 16:23); each pending row retried the dead host (374 requests for a few instruments). It is the Iranian Kiasha evaluator, not the Global one. Fix in `performance_evaluator.py`: transient errors are retried with backoff (2 s / 6 s), one failed request per instrument per run, a circuit breaker after 3 consecutive failing instruments, and a distinct exit code 3 "upstream unavailable" (observations stay pending). The relay outage itself is infrastructure and is not fixed by code.
* Timers and units were not changed. The fixes are on this branch only: **none of them is active on the server until deployed.**

## Manual runs (deployed code, once each, 60 s apart, no deploy/restart)
Run with the deployed, unchanged driver (`market_driver.py`, the same call the timers make; public endpoints only, no env file sourced), 21:34 to 21:46 UTC:

| Market | Result |
|---|---|
| US:NASDAQ | **ERROR** `Nasdaq full screener failed: ReadTimeout` after 45.8 s (same as every night). US:NYSE not run: it uses the same screener call. |
| SE:NASDAQ_STOCKHOLM | **DONE**, 227.5 s, coverage 100 %, ranking eligible, 2 recommendations. |
| DK:NASDAQ_COPENHAGEN | **DONE**, 112.2 s, coverage 100 %, ranking eligible, 1 recommendation. |
| FI:NASDAQ_HELSINKI | **DONE**, 123.9 s, coverage 99.32 %, ranking eligible, 0 recommendations (`NO_RECOMMENDATION`). |

So the Nordic failures are intermittent upstream slowness (they failed at 17:0x on Dec 24 and 25 and worked tonight): the retry fix addresses exactly that. Only the US screener is persistently down for this server.
Not run manually, deliberately: DE:XETRA (no trading session today, the result would be the same and uses licensed-feed quota), performance-evaluator (its upstream host is unreachable; a run would repeat the failure).

## What is NOT done or not verified
* No mobile UI for the SMB modules (not in the brief): only API, data contract, storage and calculations exist. `mobile-global` still talks to the old `/business/*` routes on the Iranian server.
* Tripletex and Fiken clients have **never been run against a real sandbox** (no credentials). Fiken's OAuth URLs and field names are unverified; Tripletex has no OAuth (consumer + employee token) so "OAuth" in the brief could not be followed for it. The balance-sheet mapping uses Norwegian NS 4102 ranges only; SE/DK/FI charts need their own tables. Fortnox and e-conomic: plan only.
* PDF/OCR: OCR works only where Tesseract is installed (the PR #180 tests that need it are among the 18 skipped); PDF statements with unusual layouts will give partial proposals by design.
* The migration script was only tested on synthetic files, not run on `/var/lib/biap/business_datasets.json`.
* Altman Z'' is a screening signal on entered figures; it is not calibrated on small Nordic companies (stated in the output).

## Decisions I need from you
1. **Nasdaq blocks/tarpits this server (US screener).** Options: ask Nasdaq/hosting about the address block, route this one call through another egress, or replace the US stage-1 source. Which?
2. DK is outside the frozen 12-market investment scope: keep it refreshed but hidden, or add it?
3. May I enable `SMB_MODULES_ENABLED` and create the master key on **staging only** (the key lives outside the repo; losing it loses the data), and run the migration dry run on a copy of the shared JSON?
4. Sandbox credentials for Tripletex (consumer + test employee token) and a Fiken developer app + test company; approval to register for Fortnox and e-conomic.
5. Do you want the mobile screens (manual form, file upload, PDF review step) next?
6. Deploy of the step-6 fixes: when, and who restarts the units (I did not).
7. The 2026-12-21 DE benchmark failure on a trading day remains unexplained.

---
# Update 2026-12-27 (late): US price source and Denmark

Nothing merged, deployed or restarted; no timer touched. The registered returns script (`research/paper_portfolio_returns.py`), the frozen snapshot and the tags were not changed.

## A. US price refresh: facts (read-only)
* Last successful US refresh found: **2026-12-16** (`scan-cache/US/NASDAQ.json` 21:50 UTC, `NYSE.json` 22:13 UTC, source "Nasdaq official full Stock Screener (2026-12-16)"). The journal only reaches back to 2026-12-20 and the status files keep just the last run, so 17 to 20 Dec cannot be told apart; the first logged failure is 21 Dec. Daily snapshots still carry `priceDate` 2026-12-16 for US on 26 Dec.
* One plain request to the screener endpoint on 2026-12-27 22:17 UTC: **no HTTP status, timeout after 60 s, 0 bytes** (same as the nightly runs). Nothing was done to get around the block.
* The paper-portfolio evaluation does not use this source: entry and exit closes, dividends and benchmarks come from Yahoo. Only BIAP's own stored US prices (ledger, daily snapshot) are stale. The registered plan has horizons 1m (20 Nov), 3m (20 Jan 2027), 6m (20 Apr 2027); no 31 Dec evaluation is registered.

## B. Alternatives for US prices (written only; nothing implemented; terms come from third-party summaries and must be checked on each provider's official page)
| Option | What it is | Cost / limits (as reported) | Licence point to check |
|---|---|---|---|
| Keep Nasdaq screener, fix the route | Same source as now (free, official screener for all NASDAQ/NYSE rows) | Free; needs the block lifted (contact Nasdaq/hosting, other egress) | Public web API with no stated licence; unattended use may be what is being blocked |
| Twelve Data | Already used by BIAP as the DE benchmark fallback | Free tier about 800 requests/day (a full US universe of ~6,000 symbols does not fit; needs a paid plan) | Free tier reported non-commercial |
| Financial Modeling Prep | EOD and bulk prices | Free about 250 calls/day, paid from about 22 USD/month | Free tier reported non-commercial |
| Alpha Vantage | EOD per symbol | Free about 25 requests/day, far too few for the universe | Free tier reported non-commercial |
| Polygon.io (renamed Massive in Oct 2025) | Grouped daily bars for the whole market in one call | Plans differ between sources; free tier unclear | Commercial terms quoted separately |
| Tiingo EOD | 100,000+ US equities and ETFs, split/dividend adjusted | Commercial plan needed (price not found) | Official docs: Basic/Power internal and personal use only; Commercial = internal commercial use; no redistribution |
| Stooq bulk files | Daily CSV bundles, no key | Free, daily hit quota | Terms not found; reuse rights unclear |
| Nasdaq Data Link / Nasdaq Basic | Consolidated end-of-day products | By quote from Nasdaq sales | Licensed; the cleanest option for a product |
| Yahoo chart endpoint | Already used by the research scripts only | Free, unofficial | Not a licensed feed; fine for research, not for the product |

Recommendation (not done): for the product, a paid/licensed end-of-day feed that returns the whole market in one call (Polygon/Massive grouped daily, FMP bulk, or Nasdaq) is the only design that fits the rate limits and the licence. First ask Nasdaq/hosting whether the block is deliberate. Whatever is chosen, the stage-1 provider interface already exists, so this is one new provider class plus a flag, to be decided by you.

## C. Denmark in the investment scope (done)
* `INVESTMENT_MODE_MARKETS` now has 13 entries: the 12 old ones, unchanged, plus `DK:NASDAQ_COPENHAGEN`. **Nothing was removed.** The "12" is not enforced by any code; it was only a count in comments, docs and one test, so nothing blocked this.
* The registered paper scope is kept as a separate constant `PAPER_SCOPE_20261019` (the old 12). `scripts/freeze_research_snapshot.py` now reads it, so rebuilding the frozen paper can never pick up Denmark by accident. The daily-snapshot cron uses a pinned runner clone and is unaffected until that clone is updated. `scripts/paper_portfolio.py` has its own country list (10) and is unchanged.
* Effect once deployed: Denmark takes part in investment-mode decisions as its own market (no peer pooling with other markets); it was already price-refreshed and has a cache. Its decisions appear only after the next scan. Mobile and docs that say "12 markets" (for example `docs/PHASE1_REPORT.md`, a dated report) were left as they are.
* Tests: new tests for the frozen paper scope, Denmark in scope by default and ranked alone, and the freeze script using the paper scope; `test_research_scripts` now checks the paper scope. Full suite after the change: 2763 passed, 18 skipped, 0 failed.

---
# Update 2026-12-27 (night): mobile screens for small companies

Built in `mobile-global`, on this branch only; nothing merged, deployed or released; `SMB_MODULES_ENABLED` is still off. No AI/Anthropic call (a test checks the new files).

**Where:** More shows three new rows only when the server answers `/global/smb/spec` (flag on and signed in). With the flag off they do not appear, so users never meet a dead screen.
1. **My Company: Enter data** (`smb-data`): choose one of the 9 modules, then (a) type rows (fields come from the server's data contract: required marks, examples, descriptions; "Check the figures" runs a dry run first, "Save" only after it passes), (b) upload CSV/Excel (dry run shows problems before saving), (c) for the Risk module, read a PDF statement: figures are shown with the exact source line, amounts are already multiplied by the stated scale (thousands/millions), two-column lines are flagged, missing figures can be typed; period and currency are entered by the user; **Save stays disabled until the user ticks "I have checked these figures"** and the request carries `confirmed: true`.
2. **My Company: Results** (`smb-results`): per saved module, recalculated by the server for the signed-in user only. Risk shows Altman Z″ per year with zone (safe / grey / distress), its components note and missing inputs, 11 ratios and the year-on-year change; the other modules show their metrics as label/value cards; "needs more rows" and "needs data" are explained.
3. **My Company: Accounting link** (`smb-accounting`): status only. Lists Tripletex, Fiken, Fortnox, e-conomic first, then the other providers, with the sign-in method and the state ("read-only client built, tested with simulated answers only", "planned", "not built"). The Connect button is disabled; there is no sign-in flow and no POST. Posting/paying shows "Never".

**Texts:** `src/lib/smb-i18n.ts`: English complete (about 100 keys); `no`, `sv`, `da`, `fi` tables exist but are empty and fall back to English, so a translator only adds keys. There is no language switch in the UI yet (always English); the helper `smbMissingKeys('no')` lists what is open. Persian text from the server (`fa` fields) is not shown in these screens.

**Checks run** (after `npm ci --ignore-scripts` in this worktree; `node_modules` is not tracked):
* `tsc --noEmit`: 0 errors.
* `npm run test:api`: 103 tests, 103 pass (10 are new in `tests/smb-format.test.mjs`, added to the script).
* `expo export --platform web`: the bundle builds with the three new routes (registered in both tab layouts; the existing route test covers that).
* Not run: a real device or emulator, and no call against a running server. The screens were never opened on a screen, so layout, keyboard behaviour and the file/PDF pickers on Android are **untested**; the API shapes were taken from the server code and its tests.

**Not done / decisions:** language switch and Norwegian/Swedish/Danish translations; template download buttons (the CSV/Excel templates exist on the server at `/global/smb/templates/*`); deleting a dataset from the app (route exists); an owner decision on whether the rows should be hidden behind the flag (current choice) or always visible.
