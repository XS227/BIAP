# SMB / Nordic module: step 0 findings (read-only survey, 2026-12-28)

No research data, labels or results are used anywhere in this work. This note describes only code that exists in the repository.

## Global markets (exact lists)

**Country packs** (`analysis/global_markets/country_packs.py`, `COUNTRY_PACKS`): 31 packs: AE, AU, BE, BR, CA, CH, DE, DK, ES, FI, FR, GB, GR, HK,
IE, IN, IR, IS, IT, JP, KR, NL, NO, NZ, PT, SA, SE, SG, TR, US, ZA. `IR` is the Iranian pack and is excluded from the Global agents
(`agent_scope.py`, `EXCLUDED_COUNTRIES`).

**All four Nordic markets exist as packs:** SE (Nasdaq Stockholm, SEK), NO (Euronext Oslo Børs, NOK), DK (Nasdaq Copenhagen, DKK),
FI (Nasdaq Helsinki, EUR). Iceland (IS, ISK) also exists.

**The "12 markets"** are the 12 exchange keys in `INVESTMENT_MODE_MARKETS` (`analysis/global_markets/investment_mode.py`), the frozen research-paper scope:
US:NASDAQ, US:NYSE, GB:LSE, IT:EURONEXT_MILAN, SE:NASDAQ_STOCKHOLM, NO:EURONEXT_OSLO, DE:XETRA, DE:FRANKFURT, FR:EURONEXT_PARIS,
NL:EURONEXT_AMSTERDAM, FI:NASDAQ_HELSINKI, ES:BME_MADRID. **DK is not one of the 12** (hidden unless `BIAP_INVESTMENT_SCOPE=all`), although the
price-refresh job still refreshes `DK:NASDAQ_COPENHAGEN` (`deploy/price-refresh/biap-global-price-refresh`, EU group of 11 exchanges + US group of 2).
So SE, NO and FI are in the 12; DK is a supported country but outside the 12.

## What the Global app already has for modules
* Module guides: `mobile-global/src/lib/help-guides.ts`; payload logic is client side in `mobile-global/src/lib/global-module-data.ts`
  (`PRIVATE_REQUIRED = journey, voc, behavior, crm, pricing, unit`; `PRIVATE_PREFERRED = campaign, business-kpi, governance, market-entry, plan, mbr`).
  There is no typed column schema and no Global Python route for these modules; user data is a generic `{name, columns, rows}` dataset.
* User datasets live on the Iranian server (`/business/dataset`, `analysis/business_dataset_store.py`): one shared, unencrypted JSON file keyed by user id.
* Altman Z'': `analysis/global_markets/risk_agent.py` `altman_signal` (book equity, no market value needed), inputs are `GlobalCompany` fields.
* PDF: `pdf_statements.py` (rule based, issuer annual reports). OCR: only in the accounting agent (PR #180, merged on this branch, flag off).
* No LLM call is used by any of the import or computation paths touched here.

## Reusable from the Iranian BIAP (language-neutral logic only)
`analysis/private_analytics.py`: dataset class with column aliases, `needs_private_data` pattern (lists exactly the missing columns), campaign (CPA, ROAS),
pricing (log-log elasticity), unit economics (CAC, ARPU, LTV), funnel, VOC aggregation, governance on a KPI register. `analysis/excel_business_import.py`
(openpyxl, first sheet). Not reusable: Persian aliases and notices, Jalali periods, rial samples, CODAL/TSETMC listed-company modules, shared unencrypted stores.
The Iranian side has no true manual-entry form for company data (paste/CSV/XLSX only) and no private-company Altman Z''.
