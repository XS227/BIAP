# My Company V2: company types and Publicly Listed companies (0.3.36)

Code: `analysis/global_markets/smb/{companies,listed,listed_map,store}.py`, routes `analysis/global_smb_listed_routes.py` (+ company routes in
`analysis/global_smb_routes.py`), tests `analysis/tests/test_smb_listed.py`, `analysis/tests/test_smb_companies_v2.py`.

## 1. Company types

Every company (profile) has `companyType`: `smb` (Small & Medium Business), `private` (Private Company, non-listed) or `listed` (Publicly Listed Company),
plus a free-text `sector` (max 60 characters). Create and update accept both (`POST /companies`, `PUT /companies/{id}`, `PUT /profile`).

* **Lazy migration.** A profile or index entry saved before 0.3.36 has no type and is read as `smb`. Nothing is rewritten on read; the type is stored the
  first time the owner sets it. All saved data is preserved.
* **Switching the type never deletes anything.** Datasets, history, the stored `public` section and the `listing` stay as they are. A company that is no
  longer `listed` keeps its stored public section (read-only, `GET /listed/public`) but it is not refreshed and cannot be linked/populated.
* **Independent profiles.** Each company is its own encrypted file with its own currency, settings, datasets, public section and history (up to 20 per account).
  A profile save that does not mention `companyType`, `sector`, `listing` or `refresh` keeps them.

## 2. Public / confidential separation

* Public data lives ONLY under the company file key `public` (never in `datasets`, never in another company). It holds official statements, market data,
  calculated ratios, sector comparison and public signals.
* Confidential internal data (everything in `datasets`) is never read by the public-data code, never passed to a market provider (only the public
  identifiers country / exchange / ticker / ISIN are), and never written into `public`. Official figures copied into modules are flagged
  `origin: "official"` (`source: "official"`); internal data is `origin: "internal"` (manual / csv / xlsx / json / pdf / accounting; an absent `origin` means internal).
* The global market code must never import the SMB package. `test_global_market_code_never_imports_the_smb_package` scans `analysis/global_markets/*.py`,
  its non-SMB sub-packages and `global_routes.py`.
* The advisor may combine both for MANAGEMENT analysis but labels the origin of each evidence item. Public agent signals are labelled
  "public signal - not management advice".

## 3. How the existing infrastructure is reused (no second database, no network)

| Need | Reused function / cache |
|---|---|
| Markets and exchanges | `country_packs.country_catalog()` (every enabled market, its exchanges and trading currency) |
| Search by name, ticker or ISIN | `global_routes.global_instruments()` called in-process (stored exchange lists only, ranked by the existing `_rank_instruments`) |
| Instrument identity | `global_routes._seed()` (re-resolves the instrument through the authoritative universe) |
| Prices, market cap, 1/3/6-month returns, 52-week range, volatility, drawdown, P/E P/B EV/EBITDA yield (provider values) | `service._evaluate()` under `request_mode.cache_only()` (`cached_market`, `cached_fundamentals`, `sector_reference`, `exchange_shares`) |
| Annual statements (all markets) | stored fundamentals snapshots `fundamentals/<C>/<X>/<TICKER>-<key>/{latest,history/<period>}.json` (layout of `cached_fundamentals.PersistentFundamentalsProvider`) |
| US filers: 10-12 years of annual statements + 10-Q quarters | the raw SEC companyfacts kept by `cached_sec_edgar` (`cache/sec-edgar/<sha256(url)>.json`), filtered with `SECEdgarFundamentalsProvider._annual_rows` |
| 1/3/5/10-year price performance and the monthly price series | stored daily history `history/<C>/<X>/<TICKER>/<provider>.json` (`history_store`) |
| Sector comparison | stored same-exchange scan sample `scan-cache/<C>/<X>.json` (peers' P/E, P/B, EV/EBITDA, yield, net margin) + `service._benchmark_sector` |
| Agent consensus and risk signal | `service._analysis_payload()` and `risk_agent.assess()` on the same evaluated company (read-only; Risk Agent only if its flag is on) |

Everything runs inside `user_request()` + `cache_only()`: a refresh re-reads what BIAP's own background jobs keep current and never calls an external
source. When a provider cannot serve, the item appears under `unavailable` with the reason. Refresh, populate and settings are the only writes, and only
into the caller's own company file.

## 4. API (all scoped to the active company, `X-BIAP-Company`; flag `SMB_MODULES_ENABLED`)

| Route | Result |
|---|---|
| `GET /listed/markets` | `{countries:[{country,name,exchanges:[{code,label,currency,mic}]}]}` |
| `GET /listed/search?country=&exchange=&q=` | `{results:[{ticker,name,isin,exchange,country,currency,sector?}], source, warnings}`; `q` >= 2 characters; without `exchange` all exchanges of the country |
| `PUT /listed/link {country,exchange,ticker,isin?,name?}` | `{listing}`; 422 unless `companyType` is `listed` or when the ticker is not in the stored list. Linking a different company clears the old public section |
| `POST /listed/refresh {scope:["statements","market"]}` | `{statements:{annual,quarterly}, market:{price,marketCap,performance[],historyPoints}, unavailable:[{item,reason}], retrievedAt}`; stores the public section and one history entry |
| `GET /listed/public` | the stored public section (below) + `autoRefresh`. With `autoRefresh` daily/weekly and the data older than 24 h / 7 days a read refreshes first (lazy: no timer or cron anywhere); a failing refresh never breaks the read (`autoRefresh.error`) |
| `GET /listed/history?years=3\|5\|10` | per-year analysis of the official annual statements, `requestedYears` vs `yearsAvailable`, notes when fewer |
| `POST /listed/populate {modules?, replace?, includeMarketValue?, years?}` | `{populated:[{module,rows,periodRange,origin,currency}], skipped:[{module,period?,reason}]}` |
| `PUT /listed/settings {autoRefresh: off\|daily\|weekly}` | `{autoRefresh, refresh}` |

`GET /listed/public` sections: `statements.annual[]` / `statements.quarterly[]` (each: `period`, `fiscalYear`, `periodType`, `currency`, `items`, `itemBasis`,
`kind`, `source{provider,type,url,documentId}`, `retrievedAt`, `filing{observedAt,documentId,url}`), `cashflowStatements[]`, `market` (`price`, `marketCap`,
52-week range, volatility, drawdown, 1/3/6-month returns, `performance{1y,3y,5y,10y,reasons}`, monthly `history[]`, `historyCoverage`), `ratios`
(`eps, pe, pb, evEbitda, dividendYield`), `sector{name, industry, source, comparison}`, `signals{agentConsensus, risk}`, `unavailable[]`, `provenanceLegend`.

### Kinds (what each figure is)

`official` (a tagged figure of a regulatory filing), `market` (a quote, market cap or return), `calculated` (computed here with the stated formula and inputs),
`provider` (a value reported by the filing or by the BIAP market layer, not recomputed), `estimated` (the public-data layer produces none; estimates exist only
in the forecast module and are labelled there), `manual` (your internal data; never in the public section) and `unavailable` (with the reason; never zero, never
estimated). A snapshot that carries no official source row is shown with `kind: "provider"` and is never copied into a module.

### Ratios

`eps`: the reported EPS of the latest official statement (`basis: provider`, `kind: official`), else net income / shares outstanding (`calculated`).
`pe`, `pb`, `evEbitda`, `dividendYield` are calculated here (price / EPS, market cap / total equity, (market cap + total debt - cash) / EBITDA, dividend per
share / price) only when the price and the statement are in the SAME currency; otherwise the BIAP market layer's own FX-aware value is shown as
`basis: provider`, otherwise the ratio is unavailable with the reason (missing inputs are named; zero or negative EPS / equity / EBITDA is "not meaningful").
Each ratio carries `inputs`, `period` and the price date.

### History analysis

Per fiscal year: revenue, net income, EPS, operating cash flow and growth; gross / operating / net margin, ROE, ROA (year-end balances), current ratio,
debt / equity, liabilities / assets, cash conversion, plus revenue CAGR. Growth needs the immediately preceding fiscal year; a gap means no growth figure, not 0.

## 5. Populate: the exact mapping (`listed_map.py`, version `listed-map-1`)

Only OFFICIAL annual statements are copied. A row is written only when every required field of the module is disclosed for that fiscal year; otherwise the
year is listed in `skipped` with the missing field. Nothing is zero-filled, estimated or taken from another year. The fiscal-year label is the calendar year in
which the fiscal year ends (period end 2026-09-30 -> `2026`); the exact period ends are stored in `official.periodEnds`.

| Module | Field | Statement item (snapshot field / US-GAAP tag) |
|---|---|---|
| risk (Financial Health) | current_assets, current_liabilities, retained_earnings, operating_income, total_assets, total_liabilities, total_equity (required) | `current_assets`, `current_liabilities`, `retained_earnings`, `operating_income`, `total_assets`, `total_liabilities`, `total_equity` |
| risk | revenue, gross_profit, net_income, interest_expense, total_debt, depreciation_amortization (optional) | same names (`depreciation_amortization` from the ESEF extraction / `DepreciationDepletionAndAmortization`) |
| risk | cash | `cash_and_equivalents` |
| risk | inventory, debt_service | not mapped (not part of the normalised items) |
| risk | market_value_equity | only with `includeMarketValue`: the market capitalisation, latest year only, same currency (market data, labelled) |
| kpi | period (fiscal year), revenue (required) | `revenue` |
| kpi | costs | `costs_and_expenses` = the disclosed total (`CostsAndExpenses`); absent for most filers, never derived as revenue - operating income |
| kpi | customers, target_revenue | never |
| cashflow (when the module exists) | operating_cf, investing_cf, financing_cf | `operating_cash_flow`, `investing_cash_flow` (US filers), `financing_cash_flow` (US filers) |
| cashflow | closing_cash (required) | `cash_and_equivalents` (balance-sheet cash and equivalents) |
| cashflow | opening_cash, cash_inflows, cash_outflows | never |
| pricing, unit_economics, campaign, governance, journey, voc, behavior | all | never: internal management metrics are not disclosed in public statements. They are reported as skipped |

US filers' statements come from the SEC companyfacts: revenue tags `RevenueFromContractWithCustomerExcludingAssessedTax`, `Revenues`, `SalesRevenueNet`,
`RevenueFromContractWithCustomerIncludingAssessedTax` (first present per period); flows must span a full year (340-390 days) so a fourth-quarter column inside a 10-K is
never read as the annual figure; equity follows the BIAP provider rule (NCI-inclusive total unless the balance-sheet identity favours the parent figure). Calculated
items are labelled in `itemBasis` and listed per dataset in `official.calculatedFields`: EBITDA, free cash flow, debt = current + non-current parts, and, for US filers
that omit the `Liabilities` tag, total liabilities = total assets - total equity (the same derivation the BIAP SEC provider applies).

Populated datasets: `origin: "official"`, `source: "official"`, `confirmed: true`, `currency` = the statements' currency, and `official{listing, retrievedAt,
mappingVersion, source, periods, periodEnds, calculatedFields, replacedInternal}`.

### Never overwrite internal data

If a module already holds internal rows (any dataset whose `origin` is not `official`), populate skips it ("internal data exists ... send replace=true").
`replace` accepts `true` (every selected module) or a list of module ids; only then are internal rows replaced (the previous file is kept as the store's `.bak`).
Re-populating replaces earlier official rows without asking. Currency: statements are never converted. If the statements' currency differs from the company's:
an empty company adopts the statement currency; a company with internal data refuses (change the company currency first).

## 6. Market coverage and what is unavailable

Markets: every enabled market of the registry (AE, AU, BE, BR, CA, CH, DE, DK, ES, FI, FR, GB, GR, HK, IE, IN, IR, IS, IT, JP, KR, NL, NO, NZ, PT, SA, SE, SG,
TR, US, ZA). What a company shows depends on what BIAP has stored for it:

* **Annual statements:** one to three stored snapshots per non-US company (the `history/` folder grows as the filing job runs); up to about 12 years for US
  filers whose SEC companyfacts are stored. Fewer than requested is reported in `history.notes`.
* **Quarterly:** only US 10-Q quarters (Q1-Q3; Q4 is inside the annual statement; 10-Q cash flows are year-to-date and not offered). For other markets an interim
  balance-sheet snapshot is listed as `periodType: "interim_balance_sheet"` when one exists; otherwise "quarterly/interim income statements are not stored".
* **Price performance:** 1/3/5/10-year changes need the stored daily history to reach back that far (currently about one year); otherwise null with the reason.
* **Market capitalisation / P/B / EV/EBITDA:** need a share count (filing or exchange); when absent the item says so.
* **Sector comparison:** needs a sector classification and the stored same-exchange peer sample (dated; >= 3 same-sector or >= 5 same-exchange peers).
* **Signals:** the Risk Agent signal appears only when its flag is enabled on the server.

Data directories read (all read-only): `fundamentals`, `market`, `history`, `universe`, `scan-cache`, `sector-reference`, `shares`, `fx`, `source-index`,
`cache/sec-edgar`, `cache/yahoo-fundamentals`, `cache/firds-lei`, `cache/india-nse`, `filings`. The raw ESEF packages (`cache/oam-esef`, present in the staging copy) are not parsed by this layer: EU/Nordic history
beyond the stored snapshots grows only as the existing filing backfill job stores more snapshots.

## 7. Tests

`test_smb_listed.py` (synthetic: mapping, ratios, performance, history, populate rules, lazy auto-refresh, public/confidential separation, tenant isolation; real
cached companies: US MLI and GGG, NO ABG, SE VOLV.B, DK NOVO.B, FI NOKIA, DE SIE, FR TTE, NL ASML, GB SHEL, compared with the stored official statements by an
independent reader; the real-data tests skip cleanly without the staging copy, run offline with the network guard installed and verify the staging copy was not
modified) and `test_smb_companies_v2.py` (types, lazy migration, switching keeps data, independent profiles, currencies, cross-account access).
