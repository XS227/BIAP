# BIAP Global – SMB Beta 0.3.38 (unified, staging only)

Branch `feat/smb-nordic-20261228`. Test package `com.biap.global.smbtest`. **Not merged to main, not deployed to production, not a public release.**
`app.json` stays 0.3.28 / versionCode 31. Frozen research agents, Freeze data, registered studies and the Altman / Risk Agent formulas and thresholds are untouched.

## 1. The second SMB version was found

The 0.3.37 report said only one SMB line existed in git. A second line lives in the other clone `/home/ubuntu/BIAP` (same remote), on these branches:

| Branch | What it is | Status in 0.3.38 |
|---|---|---|
| `feat/android-qa-round1-20261230` (includes `integ/markets-smb-v2-20261229`, `integ/markets-smb-20261229`) | Markets + SMB integration line. Already contained My Company V2 (0.3.36) and added Markets work (marketViews, FFO/TTM, evidence view, portfolio exposure, price-history chart, analysis paths, shared company context, `net-failure`) and its own Issue #187 round-1 fixes | **Merged** (commit `25433dfc`) |
| `feat/smb-revenue-reuse` | Confirmed customer revenue reused across SMB modules, with currency and conflict checks (one entry, no re-typing) | **Merged** (commit `991a4632`) |
| `feat/accounting-agent-141-20261211`, `feat/accounting-agent-independent` | Accounting agent (PR #180) | Already an ancestor of the SMB line |
| `feat/experimental-risk-models-20261218` | New experimental failure-risk models | **Not merged, stays local and separate** (not approved; models live outside the repo) |
| `feat/financial-sector-signals` | 508 commits behind main, stale | Not merged |

The earlier unanswered question (where are the marketViews / FFO / TTM changes) is answered: they are in the second line and are now in this branch.

Conflicts (4 files) were both-sides fixes of the same #187 items: `insights.py`, `smb-insights.tsx`, `global-api.ts`, `app.config.js`. Resolution: keep the assessable-rules status (server) and their `riskEmptyText`/`earlyEmptyText` (screen); keep my transport classes plus their classifier for a bare "connection closed"; 45 s search timeout with one retry; version 0.3.38.
`versionCode` is **43**: the second line already used 41 (0.3.38) and 42 (0.3.39) for other test builds, and a lower code cannot be installed over a higher one. The version name is 0.3.38 as requested.

## 2. Comparison: which improvement from which version

| Improvement | Line A (SMB V2: 0.3.36–0.3.37) | Line B (Markets+SMB integration) | Merged | Tested | Open |
|---|---|---|---|---|---|
| My Company V2: company types, cash flow, financial intelligence, insights v2, forecast v2, advisor v2, listed integration, PDF v2 | yes | inherited (0.3.36 merged into it) | yes | `test_smb_*` (≈190), live e2e | – |
| Not-enough-data vs none-found (single period) | yes (`assessable`) | yes (`_no_rule_could_run`, `riskEmptyText`) | both kept, same behaviour | `test_smb_issue187_values`, `test_smb_risk_state_round1`, mobile `insight-risk-state` | – |
| Per-customer precision (2 decimals) | yes (`fmtPerUnit`) | partly (`smb-format`) | yes | mobile `smb-format` | – |
| Transport failure ≠ data problem; TLS/DNS/timeout classes | yes (`classifyTransport`, 45 s + 1 retry) | yes (`net-failure.ts`, test-server card) | both kept | mobile `global-api`, `net-failure` | Android device not available |
| Shared company context across modules (listed vs My Company) | partial (switcher) | yes (`company-context`, module screen) | yes | `company-context.test.mjs` | – |
| SQL / EDA / Anomaly / Strategy / Forecast / Governance for a company without a stock | **no** (listed only) | governance, KPI, pricing etc. mapped; SQL/EDA/anomaly marked "issuers only" | **new in 0.3.38** (`company_analytics.py`, `smb-analytics` screen, forecast and governance routed) | `test_smb_company_analytics` (24), live e2e, UI flow v3 | – |
| One entry reused across modules (annual revenue, currency checked) | no | no (separate branch `feat/smb-revenue-reuse`) | **yes** | `test_smb_basic_mode` (14, incl. convert/relabel) | – |
| Pricing without quantity | no | yes | yes | `test_smb_pricing_optional_quantity` | – |
| Markets: marketViews, FFO/TTM, evidence view, portfolio exposure, price chart, SEC CapEx/total-debt fixes | no | yes | yes | Python suite (`test_markets_*`, `test_global_sec_*`), mobile `markets-*` | – |
| Accounting agent (read only, 4 providers) | yes (PR #180 ancestor) | yes | yes | `test_smb_connections`, `test_smb_connectors`, `test_accounting_*` | live connection untested (no credentials on the test server) |
| Experimental bankruptcy / risk models (new coefficients) | no | no | **deliberately not merged** | – | needs approval |
| Frozen Altman / Risk Agent formulas | unchanged | unchanged | unchanged | frozen-formula tests in the suite | – |

## 3. What is new in 0.3.38

1. **Company twins of the Markets-side modules** (`analysis/global_markets/smb/company_analytics.py`, routes `/global/smb/analytics/{catalog,query,eda,anomalies,strategy}`; read only, flag-gated like the rest of `/global/smb`):
   - **SQL / Data Query**: a read-only `SELECT … FROM table [WHERE … AND …] [ORDER BY …] [LIMIT n]` over the saved rows, parsed and run in Python (the text never reaches a database). Anything else (`;`, comments, `DROP`, `UPDATE`, `JOIN`, unknown table/column) is refused with a clear message. COUNT/SUM/AVG/MIN/MAX skip missing values and report how many; missing is never 0.
   - **EDA**: counts, missing, min/median/mean/max/std, first→last change, correlation of revenue/costs/customers (needs ≥ 6 periods; labelled "not a cause").
   - **Anomaly detection**: modified z-score of month-over-month change (≥ 3.5 medium, ≥ 5 high) plus a materiality floor of 5 percentage points; needs ≥ 7 consecutive months, otherwise "not enough data" (not "none found"). The rule is labelled **not frozen**; it is not one of the research formulas.
   - **Strategy (SWOT)**: from the company's own insights and advisor (positives, risks, early warnings, recommendations); no outside data and no AI service; competitors/market are stated as not assessed.
   - **Forecast** and **Governance** open the existing My Company forecast / governance analysis from the Markets module screens.
2. **One company selector everywhere**: the module hub and each module screen show the same company switcher (create, edit, switch, persist). With "My company" selected, no stock is needed; the hub marks the modules that read the company's own figures.
3. **One entry, many modules**: confirmed revenue reuse (merged branch) plus the existing per-company shared fields. Currency conversion keeps the label of reused figures honest.
4. **Market search on the real mobile path** (`deploy/staging-smb/market_tls_matrix.py`): the app's exact URL (`?q=…&limit=100&offset=0`), certificate validation ON, TLS 1.2-only and TLS 1.3 clients, the 13 refresh-scope markets (NL, DK, FI, NO, IT, FR, SE, DE ×2, ES, GB, US ×2), each by ticker, name fragment and ISIN taken from that market's own list: 104 requests, 0 failures, slowest 0.26 s. US instruments carry no ISIN, so ISIN search is not offered there (probe skipped, stated).
5. **Fjordbakeri** (12 months, all ten modules) is run through every module, every analytics view, forecast, advisor, scenario and Excel export; it is labelled sample everywhere and never appears in a real company.

## 4. Tests

Python: **3389 passed, 19 skipped (18 OCR + 1 LibreOffice), 0 failed**. Mobile: `tsc` clean, **286/286**. Live end-to-end on the staging server over HTTPS: **219/219**. UI flow v3 (headless Chrome, new screens): **10/10**. Market matrix: **104/104** requests, TLS 1.2 and 1.3. Added: `test_smb_company_analytics.py` (24), convert/relabel reuse test, live checks (`live_e2e.py` +20), UI flow v3 (10), mobile `company-context` / analytics format tests; `npm run test:api` now runs every mobile test file.

## 5. Not done / open

- Accounting: live connection to Tripletex / Fiken / Fortnox / e-conomic is **not tested** (no credentials on the test server; names of the variables only: `BIAP_TRIPLETEX_CONSUMER_TOKEN`; `BIAP_FIKEN_CLIENT_ID/_SECRET/_REDIRECT_URI`; `BIAP_FORTNOX_CLIENT_ID/_SECRET/_REDIRECT_URI`; `BIAP_ECONOMIC_APP_SECRET_TOKEN/_PUBLIC_TOKEN/_REDIRECT_URI`). Manual, CSV, Excel and PDF (after confirmation) are tested through the same agents.
- The TLS error `SSLHandshakeException: connection closed` seen on Android is not reproducible from the server side (certificate chain, TLS 1.2/1.3, SNI, 30 sequential and 25 parallel handshakes and the 13-market matrix are clean). Port 443 is a shared SNI router; a root check of its stream log at the failure time is still needed. No Android device was available.
- The SQL screen is a restricted query language, not a database console; no joins.
- Experimental models stay separate and off; external AI is not used.
- Strategy has no competitor or market-size data (stated on screen).
- Possible flake: `test_smb_demo_company::test_generation_is_deterministic_and_the_workbook_is_byte_stable` failed once in a full run (a zip timestamp second boundary) and passes when re-run alone.
