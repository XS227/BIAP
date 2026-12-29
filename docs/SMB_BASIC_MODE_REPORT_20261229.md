# My Company: Basic / Advanced entry and shared data layer (test build 0.3.32)

Branch `feat/smb-nordic-20261228`. Test build only (`com.biap.global.smbtest`). No scientific formula, threshold or model was changed; the frozen research Risk Agent,
Agent 9, Freeze/OSF data and production were not touched.

## What the formulas really need (checked against `analysis/global_markets/smb/modules.py` and `ratios.py`)

| Module | Required by the calculation | Basic Mode shows | Differs from the suggested list |
|---|---|---|---|
| KPI | period, revenue | period, revenue, costs | One period is now enough (margin); growth needs two. |
| Financial health | period, currency + 7 balance-sheet/income figures for Altman Z″ | the same 8 (currency comes from the company profile) | **Z″ needs seven financial variables, not six**: current assets, current liabilities, retained earnings, operating income, total assets, total liabilities, **total equity**. Equity is not guessed as assets minus liabilities. |
| Pricing | product, price, quantity | + unit cost | Unit cost stays optional: without it, only price and revenue are shown. |
| Unit economics | period, revenue, active customers | + marketing spend, new customers | "Revenue and unit cost" cannot give CAC/ARPU/LTV. ARPU needs revenue + active customers; CAC needs spend + new customers; LTV, LTV:CAC and payback also need churned customers and variable cost. |
| Campaign | channel, spend, and revenue or conversions | channel, spend, revenue | CTR, CPC, CPM, CPA, conversion rate appear only when impressions/clicks/conversions exist. Revenue minus spend is never shown as profit. |
| Governance | KPI name, target | name, current value, target | Owner is now optional; status no longer depends on it. |
| Customer journey | stage, users (2 stages) | stage, users | |
| Voice of customer | theme, score | theme, score | Text feedback is not analysed (scores only). |
| Customer behaviour | cohort, period offset, active users | same | Period 0 row is the "initial customers". |

Schema changes only make fields optional or lower a row minimum; every calculation with the full data gives the same numbers as before (unit-economics LTV, LTV:CAC and payback are re-checked by hand in `test_smb_basic_mode.py`).

## Shared data layer

* Raw inputs (typed or imported), stored data (the encrypted per-user store), derived metrics (always computed, never typed: growth, margins, ROAS, CPC, CPM, CTR, CPA, conversion rate, CAC, ARPU, LTV, ratios, Z″) and optional advanced inputs are separate. Nothing a metric can be computed from is asked again.
* Company profile (`GET/PUT /global/smb/profile`): currency (NOK/SEK/DKK/EUR), market, name; asked once. Currency fills Financial health rows, CSV, Excel and PDF flows when the data does not state one.
* Reuse (`GET /global/smb/suggestions/{module}?period=`): revenue is offered from KPI, Financial health or Unit economics only for the same period and company currency, or a year from the 12 saved KPI months. The form shows the source module, period and how it was derived; the user taps to apply. Costs, customers and spend are not shared (different definitions).
* Sample data is saved with source `demo`, labelled everywhere, refused (409) over real data, never offered to real data, marked in the Excel summary. Saving real data replaces it.
* "Improve analysis": the results screen lists, in an expandable section, only optional fields that no saved row has, with what each adds. A missing value is never zero and never estimated.

## UI

Basic is the default; Advanced (collapsed) adds the optional fields. Financial health fields are grouped; tapping ⓘ shows a plain explanation with an example; numbers show thousands separators while typing; delete asks for confirmation; the layout stays 1/2/3 columns by width. Saved-data edit, charts, PDF and Excel export are unchanged.

## Tests

| Suite | Result |
|---|---|
| Python, whole repo | 2830 passed, 18 skipped, 0 failed |
| New `test_smb_basic_mode.py` (11 tests): Basic rows for all nine modules, hand-computed values, profile currency, suggestions, sample separation, tenant isolation | pass |
| Mobile unit tests + `tsc` | 117/117, 0 type errors |
| Live end to end through the public HTTPS path (`live_e2e.py`) | 60/60 (the earlier 40 + 20 Basic Mode checks) |
| Real clicks and typing in headless Chrome (`deploy/staging-smb/ui/flow.mjs`) | 32/32: currency chip, Basic default, Advanced reveal, typing with separators, check/save, Z″ 2025 = 3.2133 from Basic fields, suggestion with source and period, delete confirmation, sample banner, Improve analysis |

Basic and Advanced were both exercised for every module through the API (Advanced = the full fixtures from the earlier suite). In the browser UI the Basic→save→results path was driven for Financial health, KPI and Unit economics; the other six modules were driven through the API only.

## Not tested

Physical Android phone (file pickers, share dialogs for PDF/Excel, keyboard behaviour), Excel opened in Excel, foldable hardware, live accounting systems (credentials missing, see the earlier report), languages other than English.

## APK

EAS build `74eb2227-57b9-4579-9a31-23854f58ed90`, package `com.biap.global.smbtest`, version 0.3.32 (versionCode 35), signer certificate SHA-256 `f64f6891af71337adbf3e64da82c40044f1baf53897c48a8a946c1a0df7425be` (the same as 0.3.29 to 0.3.31, so it updates them in place). Downloaded and checked: HTTP 200, 129,858,448 bytes, zip intact, v2 signature block present. The signature maths were not verified (no `apksigner` on the server). Direct link: https://expo.dev/artifacts/eas/f_RhMdeYJou-FKKKHCRw7mmRvFjAb4q3ikq_3rlGdQ0.apk
