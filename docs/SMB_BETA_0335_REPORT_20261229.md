# BIAP Global – SMB Beta 0.3.35 (versionCode 38)

Baseline 0.3.34 (`ea29c818`). Branch `feat/smb-nordic-20261228`. Test line only: package `com.biap.global.smbtest`, beta update channel, staging server. Nothing merged or published; production, frozen Risk Agent, Agent 9, research formulas, OSF and frozen datasets untouched.

## What was added
1. **Central Import Data** (`import_plan.py`, `global_smb_import_routes.py`, `smb-import.tsx`): one Excel workbook with up to nine module sheets is detected automatically (sheet name incl. Norwegian synonyms, header score, periods, currency), previewed (detected modules, valid records, missing fields, invalid values, duplicate periods, existing records that would be replaced) and committed per module. Existing data is never overwritten without an explicit per-module `replace`. CSV is the same flow for one module. PDF statements are extracted for review only: unfound figures stay empty, the user confirms before anything is saved. Corrupt/oversized/formula files give a clean 422. Details: `docs/SMB_CENTRAL_IMPORT.md`.
2. **Complete demo company** "Fjordbakeri AS (Demo)": 12 consecutive months (2025-01..12), all nine modules, internally consistent (`demo_company.py`), one-click *Load Complete Demo Company*, *Reset demo data*, *Remove demo company*, and a downloadable Excel workbook (`GET /demo/workbook.xlsx`, round-trips through the importer). The demo is its own company: it cannot receive real data and real companies are never touched. Details: `docs/SMB_DEMO_COMPANY.md`.
3. **Multiple companies** (`companies.py`, `global_smb_scope.py`, `smb-companies.tsx`, `smb-company-bar.tsx`): each company has its own encrypted file and key (currency, industry, country, data, results, history, accounting connections). Header `X-BIAP-Company`; unknown or foreign ids are 404; account isolation tested. The first company keeps the bare user id, so earlier data stays where it was.
4. **Business Advisor** as a central engine: executive summary, key findings, financial/operational risk alerts, conflicts, short/medium/long plans, forecasts (>= 6 months only, cash-flow withheld), Simulation scenarios, missing information, reliability per module, relationships (six pairs, "cannot assess" when data is missing). Every finding/recommendation carries evidence (module, metric, value, period, calculated/estimated/assumption, calculation, source). Rules only; no external AI.
5. **Charts for all nine modules** (single observation -> KPI card, gaps instead of zeros, targets bullets, CAC/LTV, funnel, cohort heat-map, satisfaction, ROAS ranking, Z'' gauge with "screening signal"). Phone and Fold-width layouts.
6. **Reports**: PDF (branding, company, period, executive summary first, financial overview, all modules, advisor, risk alerts, action plan, forecast assumptions, limitations, DEMO label; page-break rules) and Excel (Executive Dashboard first; Business Advisor and Action Plan sheets; per-module Data/Results; native charts; conditional formatting; currency and percent formats).
7. **My Company navigation**: Home, Modules, Import Data, Business Advisor, More. Markets navigation and the Workspace Switcher are unchanged.
8. **Accounting**: read-only integrations unchanged; states shown as Connected / Not connected / Not configured, per company; nothing simulated; no tokens exposed.

## Tests
- Python (whole repo): 2956 passed, 19 skipped, 0 failed.
- Mobile: `tsc --noEmit` clean; `npm run test:api` 193/193.
- Live API check against the staging server over HTTPS (`deploy/staging-smb/live_e2e.py`): 120/120 (includes company creation, complete demo, nine-module workbook import, replace-consent rules, invalid file, isolation between companies and between two accounts, advisor on 12 months, Excel).
- Browser flow (headless Chrome, `deploy/staging-smb/ui/flow.mjs`): 58 checks in the full run plus the final removal check run separately (the long run was cut off by its own timeout at the last step).

## The skipped Python tests (not passed, not run)
All 18 older skips are environment skips, none is hidden failure: the server has no `tesseract` (eng+nor) and no `zbar`.
- `test_accounting_ocr.py`: 12 (tesseract 8, zbar 4, incl. QR/barcode and OCR of scanned invoices)
- `test_accounting_amounts.py`: 2 (OCR tools)
- `test_accounting_owner_rules.py`: 4 (OCR tools, one parametrised test x4)
The 19th skip is new: `test_smb_excel_report.py` "opens in a spreadsheet application" needs LibreOffice (not installed). Workbooks were instead validated as zip/XML, re-loaded with openpyxl without warnings, and checked for sheet order, charts, formats and widths.

## Not tested / limitations
- Physical phone and Samsung Fold hardware; native tab labels on 360 dp; Android file pickers (Excel/CSV/PDF) and sharing; real expo-print on a device.
- Excel files were never opened in Excel or LibreOffice (no soffice). PDF checked via headless Chrome only; the page-number footer uses `@page` margin boxes that Android WebView may not draw. The full PDF is long (KPI prints one card per period).
- Real accounting systems (no credentials on the server): Tripletex needs `BIAP_TRIPLETEX_CONSUMER_TOKEN`; Fiken `BIAP_FIKEN_CLIENT_ID/_SECRET/_REDIRECT_URI`; Fortnox `BIAP_FORTNOX_CLIENT_ID/_SECRET/_REDIRECT_URI`; e-conomic `BIAP_ECONOMIC_APP_SECRET_TOKEN/_PUBLIC_TOKEN/_REDIRECT_URI`. Visma, other systems and SIpress API have no verified API and are shown as Not connected.
- Pricing break-even needs a `fixed_costs` column that the module field list does not have, so that chart never appears (no formula or field change was made).
- The older per-module demo rows can still be saved into a real company when that module is empty (kept for backward compatibility; the dashboard/advisor label it as sample and never mix it with real data).
- Import of real-world workbooks from accounting systems, very large workbooks near the caps, scanned PDFs (no OCR), other languages (English only), Research workspace for an authorised user.
- The web preview tab bar (used only for browser testing) overflows at phone width; the Android build uses native tabs.
- Beta update download link still needs an admin to place the APK and `BIAP-Global-beta-latest.name` on the server (root).

## APK
EAS build d16cf78f-c7fd-4aa0-910f-a2605c720f51, version 0.3.35, versionCode 38, commit 837a22bd. Link: https://expo.dev/artifacts/eas/EtaxAKOfoqTKylUKkkCPqwuJNRxnKFrlvM9jPCxYgTg.apk (zip integrity checked; signature maths not verified, no apksigner on the server).
