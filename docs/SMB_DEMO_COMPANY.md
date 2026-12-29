# Demo company: Fjordbakeri AS (Demo)

A **fictional** Norwegian bakery and food producer (industry "Bakery / food production", country NO, currency NOK, amounts excluding VAT). Nothing in it is real.
It gives a user one complete, internally consistent data set for all nine SMB modules, so every screen, calculation, chart, advisor finding and export can be tried without typing data.

Source: `analysis/global_markets/smb/demo_company.py` (deterministic, no randomness or clock; the workbook is byte-stable). Period: **2025-01 to 2025-12** (12 consecutive months; Financial Health holds fiscal years 2025 and 2024).

## How it is kept apart from real data
The demo is simply one more company with id `demo`: it has its own encrypted file and key, so nothing is copied or shared between it and a real company.

* `POST /global/smb/demo/company/load` creates it (if absent) and fills all nine modules (`source = demo`, `sample = true`, confirmed). If it already exists it is replaced by the original data. Other companies are never touched.
* `POST /global/smb/demo/company/reset` does the same for an existing demo company (404 if there is none).
* `DELETE /global/smb/demo/company?confirm=true` removes only the demo company.
* Real figures cannot be saved into the demo company (409), and the demo company has no accounting connection (409).
* Results and exports on the demo company are labelled sample data.
* `GET /global/smb/demo/workbook.xlsx` downloads the complete data set as ONE workbook: one sheet per module (sheet name = module id, header row = the field names of the data guide) plus a `README` sheet. It is the same layout the central importer reads, so the workbook can also be imported into a real company as a template of your own figures.

## What each module contains
| Module (sheet) | Rows | Content |
|---|---|---|
| `kpi` | 12 | Monthly revenue (sums to 3,400,000), operating costs (sum 3,140,000), customers served, revenue target (sum 3,500,000). Seasonal: quiet Jan/Feb, Easter lift in April, Christmas peak in December. |
| `risk` (Financial Health) | 2 | Fiscal 2025 and 2024 balance sheet and income figures (the existing Fjordbakeri AS fixture): cash about one month of costs, current ratio 1.5. |
| `pricing` | 14 | 12 products/price points, sourdough loaf at six price steps (54 to 68 NOK) so elasticity can be fitted, competitor prices, unit costs. Sum of price x quantity = 2025 revenue. |
| `unit_economics` | 12 | Monthly marketing spend, new and churned customers, active customers (rolled forward month by month), revenue and variable cost. |
| `campaign` | 48 | 4 channels x 12 months: Google Ads, Instagram, Facebook, Email newsletter with spend, impressions, clicks, conversions and attributed revenue. |
| `governance` | 11 | KPI register with owners, targets, current values, cadence and direction (one KPI without an owner). |
| `journey` | 6 | Web/shop visit to repeat buyer; ends in the year's first orders (= new customers). |
| `voc` | 9 | Customer survey themes (score 1-5, responses). |
| `behavior` | 78 | 12 monthly sign-up cohorts, retention by month since sign-up. |

## Consistency rules (tested in `tests/test_smb_demo_company.py`)
* KPI revenue per month = unit economics revenue; the 12 months sum to the 2025 revenue in Financial Health, KPI costs sum to revenue minus EBIT.
* Unit economics variable cost sums to revenue minus gross profit; its marketing spend equals the campaign spend of the same month.
* KPI customers = active customers at month start + new customers; active customers roll forward (start + new - churned).
* Pricing revenue (price x quantity) = 2025 revenue; cost (unit cost x quantity) = cost of goods.
* Cohort sizes = new customers of the month; journey "First order paid" = new customers of the year; retention never increases.
* Campaign revenue never exceeds KPI revenue of the month. Every row passes the normal importer validation.

## Built-in findings for the Business Advisor
Facebook ROAS below 1 (and falling) while Google Ads and Email perform; sourdough price rises that cut volume (elastic) while "Price and value" is the lowest survey theme; cash buffer about one month; churn above target; a weak checkout step; revenue slightly below budget; a KPI without an owner.
