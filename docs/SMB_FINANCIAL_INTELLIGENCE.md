# SMB financial intelligence and Cash Flow module (My Company V2, 0.3.36)

Code: `analysis/global_markets/smb/financial_intel.py`, `cashflow.py`, route `analysis/global_smb_fin_routes.py` (`GET /global/smb/financial-intel`, scoped to the calling company), additive block `financialIntelligence` in `POST /global/smb/compute/risk` through `financial_intel.attach(result, datasets, profile, public)`.

Everything is deterministic and rule based: no AI, no network. Missing inputs are never read as zero; a figure whose inputs are missing is `available: false` with the reason. Frozen BIAP research and the Risk Agent are read only (the Zmijewski link and band are imported from `global_markets/distress.py`; Altman Z'' is the existing `ratios.altman_private`).

## Labels on every metric

`{id, name, value|null, unit, basis, formula, inputs, period, currency, origin, available, reason?, previous?, change?}`

* basis `calculated`: formula on the figures shown under `inputs`. `estimated`: rests on an assumption or proxy named in the note (cash runway; debt service coverage when only EBIT is known). `provider`: passed through unchanged from the listed-company data, which names its own source.
* origin `internal` (entered by the user), `official` (copied from an official statement), `market` (market data).

## Model applicability (documented table, also returned as `modelApplicability.table`)

| Model | Applied to | NOT applied to | Inputs | Zones | Reference |
|---|---|---|---|---|---|
| Altman Z (1968, original) | publicly listed manufacturing companies with a market value of equity in the same currency as the statements | banks, insurers and other financial institutions; companies without a market price (SMB, private); non-manufacturers (use Z'') | current assets, current liabilities, retained earnings, EBIT, revenue, total assets, total liabilities, market value of equity | safe > 2.99, grey 1.81 to 2.99, distress < 1.81 | Altman (1968) |
| Altman Z'' (1995, non-manufacturers / private / emerging markets) | non-financial companies of every type; primary model for non-manufacturing and private companies (book equity) | banks, insurers and other financial institutions | the seven Financial Health statement fields | safe > 2.6, grey 1.1 to 2.6, distress < 1.1 | Altman, Hartzell and Peck (1995); `ratios.altman_private` |
| Zmijewski (1984) probit | non-financial companies of every type | banks, insurers and other financial institutions | net income, total assets, total liabilities, current assets, current liabilities | P < 20 % unlikely, 20 to 50 % watch band, >= 50 % likely | Zmijewski (1984); `distress.zmijewski_probability` / `zmijewski_band` |

Financial institution detection (`classify`): SIC 6000-6499 or 6700-6799; or sector/industry text (profile.sector, profile.industry, listing sector, public sector name/industry) containing bank, banking, insurance, insurer, reinsurance, financial, capital markets, broker, asset management, credit services, mortgage, securities, investment fund, pension fund or leasing; or, for a LISTED company without any sector text, total assets / equity >= 15x (same rule as the Risk Agent adapter; never applied to SMB or private companies). A match returns `applicable: false` with the reason and the evidence for all three models. The keyword rule is deliberately conservative (it also catches e.g. "financial consulting"); the evidence is shown so the user can see why.

Capital-intensive sectors (oil, gas, utilities, shipping, real estate...) get a note that the distress zone is less informative. Original Altman Z needs a market value of equity: the optional Financial Health field `market_value_equity`, or the market capitalisation in the listed company's `public` section; a different currency is never converted (unavailable with the reason).

## Metrics (latest fiscal year, previous year shown as `previous`/`change`)

Liquidity: current ratio = CA / CL; quick ratio = (CA - inventory) / CL; cash ratio = cash / CL. Working capital = CA - CL; working capital / revenue. Solvency: total liabilities / equity (equity must be positive); interest-bearing debt / equity (needs `total_debt`); liabilities / assets; equity ratio. Profitability: gross, operating (EBIT), net margin; EBITDA = EBIT + D&A and its margin (needs `depreciation_amortization`); ROA = NI / total assets; ROE = NI / equity (year-end balances, equity positive). Efficiency: asset turnover = revenue / total assets. Coverage: interest coverage = EBIT / interest expense; debt service coverage = (EBIT + D&A) / yearly debt service, or EBIT / debt service labelled `estimated` (proxy) when D&A is not entered.

New OPTIONAL Financial Health fields (never required; existing datasets stay valid; formulas in `modules.py`/`ratios.py` untouched): `depreciation_amortization`, `total_debt`, `market_value_equity` (listed only).

Cash flow analysis uses only the Cash Flow module (closing cash, net change, runway, split, free cash flow = operating + investing, warnings) plus cash conversion = operating cash flow of the year / net income of the same year (only when all 12 months or the yearly row exist).

## Listed-company extras

Read only from the company's `public` section (written by the listed-company module): EPS, P/E, P/B, EV/EBITDA, dividend yield (with the basis the provider gave), market capitalisation, price, share performance, sector comparison, and public signals (agent consensus, Risk Agent output) labelled "public signal - not management advice". No internal figure is copied into this block, nothing is written back to `public`, and an SMB or private company never reads `public`. When a listed company has no internal Financial Health data, the official annual statements of `public.statements.annual` feed the ratios (origin `official`).

## Cash Flow module (`cashflow`, tenth module)

Fields (period `YYYY-MM` or `YYYY`): `opening_cash`, `cash_inflows`, `cash_outflows`, `operating_cf`, `investing_cf`, `financing_cf`, `closing_cash`, optional `currency`. Minimum: period plus (`closing_cash` or `opening_cash` with net flows). Rules (also stated in every result):

* Net cash change = closing - opening; else inflows - outflows; else operating + investing + financing; else closing minus the previous consecutive closing.
* Reconciliation: when two or more routes exist they must agree within 1 currency unit; a mismatch is reported and never corrected. Opening should equal the previous closing (chain break warning).
* Runway = closing cash / average monthly net burn of the last 3 consecutive months, only when that average is negative; an estimate (a yearly row spreads its net over 12 months).
* Liquidity warnings: runway < 3 months (high) or < 6 (medium); negative closing cash (high); negative operating cash flow in the latest period (medium) or in 3 consecutive periods (high); closing below opening (medium); reconciliation mismatch and chain break (medium).
* Cash flow is never derived from accounting profit. The dashboard cash tile uses this module only.

Import: CSV, Excel (sheet names such as Kontantstrøm, Likviditet, Kassaflöde), JSON/manual and PDF review use the standard importer. Accounting connectors: none of the existing read-only connectors exposes a bank/cash balance endpoint, so a cash flow dataset is not filled from an accounting API in this version ("not available from this connector").
