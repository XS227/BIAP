# Test files for the My Company screens (synthetic company "Fjordbakeri AS", NOK)

Download on the phone (public repo, synthetic data only), e.g. open in Chrome and save:
`https://raw.githubusercontent.com/XS227/BIAP/feat/smb-nordic-20261228/docs/smb/samples/<file>`
Files: `risk.csv`, `kpi.csv`, `BIAP_SMB_templates.xlsx` (one sheet per module, first sheet is read for Risk), `sample_accounts_2025.pdf` (Norwegian annual-accounts text with a text layer).

## Risk (risk.csv, or type the same by hand; two years)
| Field | 2025 | 2024 |
|---|---|---|
| current_assets | 950000 | 880000 |
| current_liabilities | 620000 | 600000 |
| retained_earnings | 410000 | 330000 |
| operating_income | 260000 | 210000 |
| total_assets | 2100000 | 1980000 |
| total_liabilities | 1250000 | 1210000 |
| total_equity | 850000 | 770000 |
| revenue | 3400000 | 3050000 |
| gross_profit | 1500000 | 1350000 |
| net_income | 190000 | 150000 |
| interest_expense | 38000 | 41000 |
| cash / inventory / debt_service | 260000 / 180000 / 140000 | 220000 / 170000 / 140000 |

**Expected result (calculated by the module on exactly these figures):**
* Altman Z″: **2025 = 3.21 (safe)**, 2024 = 2.85 (safe). Zones: safe above 2.6, distress below 1.1.
* 2025 ratios: current 1.53, quick 1.24, cash 0.42, gross margin 44.1 %, operating margin 7.7 %, net margin 5.6 %, equity ratio 40.5 %, liabilities/assets 59.5 %, debt/equity 1.47, interest cover 6.84, EBIT/debt service 1.86.
* 2024 ratios: current 1.47, quick 1.18, cash 0.37, gross margin 44.3 %, operating margin 6.9 %, net margin 4.9 %, equity ratio 38.9 %, debt/equity 1.57, interest cover 5.12, EBIT/debt service 1.50.

## KPI (kpi.csv)
period, revenue, costs, customers, target_revenue: 2026-01 180000 / 132000 / 420 / 175000; 2026-02 186500 / 136000 / 431 / 175000; 2026-03 197200 / 140500 / 455 / 180000.
**Expected:** margin 26.67 % → 27.08 % → 28.75 %; growth – → 3.61 % → 5.74 %; revenue per customer 428.6 → 432.7 → 433.4; target attainment 102.9 % → 106.6 % → 109.6 %.

## PDF
`sample_accounts_2025.pdf`: the app must show 12 proposed figures (all of the above for 2025 incl. revenue, net income, cash, inventory), each with its source line, and calculate **nothing** until you tick the confirmation. Confirm → Z″ = 3.21 as above.

## Error tests
Type "abc" in a number field, or delete a column in the CSV: the field/row must be marked and nothing saved.
