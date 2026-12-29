# BIAP Global – My Company V2 (SMB Beta 0.3.36, versionCode 39)

Test line only (`com.biap.global.smbtest`). Production, `app.json` (0.3.28 / 31), frozen research, tags and scientific formulas are untouched. No merge, no public release.

## What is new
1. **Company types** SMB / Private (non-listed) / Publicly Listed on create and edit. Old profiles read as SMB without rewriting any file; switching type never deletes data. Several independent profiles (own data, currency, history, key).
2. **Listed companies** (`listed.py`, `listed_map.py`, `/global/smb/listed/*`): country/exchange, search by name/ticker/ISIN over the existing BIAP registry (no second database), annual and quarterly statements from the stored official snapshots (US: SEC companyfacts, up to 12 annual + 10-Q), prices, market cap, ratios, sector comparison, agent signals, 3/5/10-year history with honest "unavailable + reason", manual refresh and lazy auto-refresh (no background timer), populate of risk/kpi/cashflow as `official` rows. Every dataset carries kind, source, period, retrieval date and currency. Public data and internal data live in separate sections and never mix.
3. **Ten modules** (nine + Cash Flow) with 11-section insights (`insights-v2`), confirmed vs possible explanations, contextual cross-metric reading (revenue vs entered costs), data quality and confidence.
4. **Cohorts** (`cohort.py`): pp and relative change, weighted and unweighted averages, eligible cohorts per period, churn/retention trend; missing is never zero.
5. **Financial intelligence** (`financial_intel.py`): Altman Z / Z″, Zmijewski, liquidity/solvency/profitability, DSCR, interest coverage, working capital, ROA/ROE/asset turnover, applicability rules (no bankruptcy models for banks/insurers), listed extras, read-only Risk Agent output. Kept apart from investment advice.
6. **Cash flow** (`cashflow.py`): opening/closing, inflows/outflows, operating/investing/financing, runway, warnings; profit never substitutes cash.
7. **Business Advisor v2**: nine components, coordination layer (relationships, conflicts, ranked priorities with the ranking formula), four action horizons with rationale/KPI/limitations/direction, deterministic; external AI not available (consent required, not implemented).
8. **Forecasts** 3/6/12 months (`forecast.py`): naive/linear/damped/seasonal, backtested (WAPE), intervals, best/base/worst, break-even, sensitivity; fewer than 12 months is indicative only; saved data is never overwritten.
9. **Charts and PDF v2**: semantic colours, gauges, risk heatmap, company-vs-sector, estimated/missing marking; Executive Report (4 pages) and Detailed Management Report.

## Tests (final run)
- Python: **3111 passed, 19 skipped, 0 failed**. Skips: 18 OCR (tesseract/zbar/OCR tools) and 1 LibreOffice (not installed).
- Per V2 module: cash flow 20, financial intelligence 21, forecast 22, advisor v2 14, insights v2 17, cohorts 5, listed 31 (14 need the staging copy of the market caches), company types 8, synthetic profiles A–F 16 (formulas recomputed by hand, type switching, multiple profiles, tenant isolation, public/internal isolation, invalid data, forecast reliability).
- Mobile: tsc clean, **228/228**.
- Live end-to-end over HTTPS against the staging server: **199/199** (company types, ten modules, insights v2, forecast 3/6/12, financial intelligence, advisor v2, Excel, isolation between accounts, nine real listed companies).
- Headless-Chrome UI flow for the new screens: **12/12**.
- Real listed companies checked against the stored official statements by an independent reader: US MLI, GGG; NO ABG; SE VOLV.B; DK NOVO.B; FI NOKIA; DE SIE; FR TTE; NL ASML; GB SHEL.

## Known limitations
- Non-US companies have 1–3 stored annual statements; quarterly statements only for US 10-Q. 3/5/10-year price performance is unavailable (stored price history is about one year); market cap / P/B / EV/EBITDA need a stored share count, dividend yield needs a stored dividend per share. All shown as unavailable with the reason.
- Only 733 of about 4,500 US issuers have raw SEC facts in the staging copy; others fall back to two snapshot years.
- ESEF/OAM caches were not copied to staging; EU/Nordic depth grows only with the existing backfill job.
- Risk Agent signal appears only when `RISK_AGENT_ENABLED` is on.
- Populate never writes customers, CAC, marketing, retention, inventory, debt service or opening cash.
- No live accounting credentials on the test server (names only are needed); no accounting connector exposes cash balances.
- No device/Fold testing, no Excel/LibreOffice opening test, English only; web preview tab bar overflows at phone width (APK uses native tabs).
- Break-even pricing needs a fixed-costs field that does not exist.
- Sample PDFs for the SMB and private types use the fictional Fjordbakeri demo data; the listed sample uses real public MLI data.
