# My Company (SMB) test report, 2026-12-28 (APK 0.3.31 test line)

Data used: the existing Fjordbakeri AS fixtures only (`docs/smb/samples`: risk.csv, kpi.csv, BIAP_SMB_templates.xlsx, sample_accounts_2025.pdf; `docs/smb/templates/*.csv` for the other seven modules). No replacement financial data was created; demo data = the same files (copies in `analysis/global_markets/smb/demo/`, a test checks they are byte-identical).

## Automated results
| Suite | Result |
|---|---|
| Python, whole repo | **2819 passed, 18 skipped, 0 failed** (includes 27 new fixture end-to-end tests, 7 new accounting mock tests) |
| Mobile (node tests) + `tsc` | **115 / 115 pass**, `tsc` 0 errors; web export builds |
| Live end-to-end against the test server over public HTTPS (`deploy/staging-smb/live_e2e.py`, throw-away user, cleaned afterwards) | **40 / 40 pass** |
| Charts vs hand calculation (`mobile-global/tests/smb-charts.test.mjs`) | 7 tests pass; expected values are computed in the test from the raw CSV files |

Expected values were calculated independently from the raw figures, e.g. Altman Z″ 2025 = 6.56·(950000−620000)/2100000 + 3.26·410000/2100000 + 6.72·260000/2100000 + 1.05·850000/1250000 = **3.2133**, 2024 = **2.8519**; current ratio 950000/620000; KPI margin (rev−costs)/rev; growth; target attainment; campaign ROAS/CTR/CPA; journey step conversion; cohort retention = active/size; VOC score %; governance attainment. No mismatch between module output and hand calculation was found, so no module needed a fix.

## What was tested and works
* **Manual entry**, **CSV**, **Excel**, **PDF extraction** (12 figures with their source lines, nothing saved before confirmation, refused without confirmation, Z″ 3.2133 after confirming): all give the same result.
* **All nine modules** calculate: Financial health (risk), KPI, Pricing, Unit economics, Campaign, Governance, Customer journey, Voice of customer, Cohort retention.
* **Charts for all nine modules from the saved rows** (changing a saved value changes the chart; no data → no charts). Table / Charts / Both is asked after the calculation. Rendered in a headless browser at phone width (checked: Risk, KPI, cohort retention, data screen); layout adapts to 1/2/3 columns on tablets and unfolded foldables.
* **Persistence:** save → read back → recalculate; saving **replaces** the module's rows (it never appends); two users never see each other's data; exact duplicate rows are refused with the row number; saved rows can be loaded back for editing ("Edit saved data").
* **Export:** Excel (server, native Excel charts, sheets per module, formula-safe text) and PDF (on the phone, charts as drawings plus value tables).
* **Authentication:** no token / wrong signature / expired / garbage token → 401; valid → 200 (also through the public route).
* **Mobile fixes:** ratio labels wrap instead of overflowing, percent and currency formatting by field type, readable field names instead of `current_assets`, Load demo data for every module, delete saved data.

## Not verified / limits (honest list)
* The APK was **not run on a physical phone** by me. Screens were checked in a headless browser (web build) only; the PDF/Excel **sharing dialogs** and the file pickers on Android are untested. The Excel charts were checked as chart objects, not opened in Excel.
* Charts are drawn with plain views (no native chart library): good for tapping a column to read values, less polished than a chart library.
* Pricing elasticity stays empty with the fixture (needs ≥ 6 observations at ≥ 4 prices): shown as such, not invented.
* Language switch and no/sv/da translations are not built (English only).

## Accounting connections: separate report
**Working in code and tested with mocks only (no real provider was contacted):** connect button, provider-specific authentication (OAuth with state for Fiken and Fortnox, grant-token flow for e-conomic, employee token for Tripletex), company list and selection, import/sync of financial figures as a proposal that the user must confirm, last synchronization date, disconnect, status and error handling (not set up 503 with variable names, provider outage 502, refused token → reconnect flag, not connected 409). Read-only: no posting or payment code exists.
**No live connection is shown or simulated.** On the test server all four providers report "not set up". Missing, by variable name only (never values):
| Provider | Missing on the server | Also needed from the provider |
|---|---|---|
| Tripletex (NO) | `BIAP_TRIPLETEX_CONSUMER_TOKEN` | Consumer token from Tripletex; customers create an employee token; code accepts the test host only until approved |
| Fiken (NO) | `BIAP_FIKEN_CLIENT_ID`, `BIAP_FIKEN_CLIENT_SECRET`, `BIAP_FIKEN_REDIRECT_URI` | App registration; authorize/token URLs unverified; optional allow-list `BIAP_FIKEN_TEST_COMPANY_SLUGS` |
| Fortnox (SE) | `BIAP_FORTNOX_CLIENT_ID`, `BIAP_FORTNOX_CLIENT_SECRET`, `BIAP_FORTNOX_REDIRECT_URI` | Developer account / test tenant; scopes grant read **and** write (only GET is coded) |
| e-conomic (DK) | `BIAP_ECONOMIC_APP_SECRET_TOKEN`, `BIAP_ECONOMIC_APP_PUBLIC_TOKEN`, `BIAP_ECONOMIC_REDIRECT_URI` | App public/secret token (partner approval); demo agreement token |
Redirect URL pattern: `https://biap.dadashi.no/global-api/global/smb/connections/<provider>/callback` for the main site; the test route is `https://biap.dadashi.no/smb-test/global/smb/connections/<provider>/callback`. Company endpoints (Tripletex whoAmI, Fortnox companyinformation, e-conomic self) follow public documentation and are unverified until a sandbox exists.

## Versions
Main app (`app.json`) stays 0.3.28 / 31 because the public release manifest is tied to it (a test checks this). The test line "BIAP Global Test" (`com.biap.global.smbtest`) is 0.3.31 / 34 and installs next to the main app.

## APK
Build `90ee72ea-0229-4c3b-9f41-fa0f3f82afa3`, package `com.biap.global.smbtest`, 0.3.31 (34), same signing certificate as 0.3.29/0.3.30 (`f64f6891…25be`) so it updates them in place. Link: https://expo.dev/artifacts/eas/JkHmIM0MWsu-oWCu4jiUkr_sr6b_g7xmMFqXhNqzgPg.apk . Copy kept at `~/biap-smb-staging/downloads/BIAP-Global-Test-0.3.31-b1d0759a73624111.apk` (needs root to place under the site's download folder). Connect it with More → My Company: test server → `https://biap.dadashi.no/smb-test` + token (`cat ~/biap-smb-staging/secrets/tester.token`). The test user currently holds the nine fixture datasets.
