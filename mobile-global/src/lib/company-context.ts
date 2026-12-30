/** One analysis context across the older Global modules (EDA, SQL, KPI, Pricing, Governance ...) and My Company.
 *  The user picks WHICH company the module reads: the listed issuer chosen in Market, or the active My Company (SMB / private / listed-linked / demo).
 *  Pure functions: no network, no storage. Provenance is kept: a listed issuer's public facts and a company's own figures are never merged into one dataset. */

export type ContextChoice = 'listed' | 'company';
export type ListedPick = { country: string; exchange: string; ticker: string; currency: string; name: string; isin?: string | null } | null;
export type CompanyPick = { id: string; name: string; companyType: 'smb' | 'private' | 'listed'; currency: string; demo: boolean; listing?: { country: string; exchange: string; ticker: string; isin?: string; name?: string; currency?: string } | null } | null;

export type ResolvedContext =
  | { kind: 'none'; label: string; source: string; instrument: null; company: null }
  | { kind: 'listed'; label: string; source: string; instrument: NonNullable<ListedPick>; company: CompanyPick }
  | { kind: 'company'; label: string; source: string; instrument: null; company: NonNullable<CompanyPick> };

/** Old module key -> My Company module id, only where both mean the same thing. EDA/SQL/anomaly/SWOT/market-entry have no company-data twin and stay issuer-based. */
export const LEGACY_TO_COMPANY_MODULE: Record<string, string> = {
  'business-kpi': 'kpi', 'kpi-extract': 'kpi', dashboard: 'kpi', governance: 'governance', pricing: 'pricing', unit: 'unit_economics', campaign: 'campaign',
  journey: 'journey', voc: 'voc', behavior: 'behavior', 'financial-model': 'risk', scenario: 'kpi', mbr: 'kpi', 'executive-report': 'kpi', report: 'kpi',
};

/** Markets-side modules that have a company-data twin computed on the saved company figures (read only): key -> kind of /global/smb/analytics/*. 'forecast' opens the My Company forecast. */
export const LEGACY_TO_ANALYTICS: Record<string, string> = {
  sql: 'sql', eda: 'eda', anomaly: 'anomaly', swot: 'strategy', 'market-entry': 'strategy', plan: 'strategy', forecast: 'forecast',
};

const label = (l: NonNullable<ListedPick>) => `${l.name || l.ticker} (${l.ticker}) · ${l.exchange} · ${l.currency}`;

/** The company a module reads. A listed-type company with a stored listing exposes that listing as its issuer, so the public data can be read without converting the profile. */
export function resolveContext(choice: ContextChoice, listed: ListedPick, company: CompanyPick): ResolvedContext {
  if (choice === 'company' && company) {
    const tag = company.demo ? ' · DEMO (fictional)' : '';
    return { kind: 'company', label: `${company.name}${tag}`, source: company.companyType === 'listed' ? 'Your own figures (public issuer data is kept separate)' : 'Figures you entered, imported or connected', instrument: null, company };
  }
  if (listed) return { kind: 'listed', label: label(listed), source: 'Official and market providers (public issuer data)', instrument: listed, company };
  if (company?.companyType === 'listed' && company.listing?.ticker) {
    const l = company.listing;
    const inst = { country: l.country, exchange: l.exchange, ticker: l.ticker, currency: l.currency || company.currency, name: l.name || company.name, isin: l.isin || null };
    return { kind: 'listed', label: label(inst), source: 'Official and market providers (linked listing of your company)', instrument: inst, company };
  }
  if (company) return resolveContext('company', listed, company);
  return { kind: 'none', label: 'No company selected', source: '', instrument: null, company: null };
}

/** What the screen should offer for this module with this context. `saved` = My Company module ids that have confirmed saved data. */
export type ModulePlan =
  | { mode: 'issuer' }                                              // public issuer data (the module's normal path)
  | { mode: 'company-open'; companyModule: string }                 // saved company data exists: open its analysis
  | { mode: 'company-enter'; companyModule: string }                // module maps to a company module but nothing is saved yet
  | { mode: 'company-analytics'; kind: string }                    // computed from the saved company figures (SQL, EDA, anomaly, strategy, forecast)
  | { mode: 'company-unsupported' };                                // this module reads issuers only
export function modulePlan(key: string, ctx: ResolvedContext, saved: readonly string[]): ModulePlan {
  if (ctx.kind !== 'company') return { mode: 'issuer' };
  const kind = LEGACY_TO_ANALYTICS[key];
  if (kind) return saved.length ? { mode: 'company-analytics', kind } : { mode: 'company-enter', companyModule: 'kpi' };
  const m = LEGACY_TO_COMPANY_MODULE[key];
  if (!m) return { mode: 'company-unsupported' };
  return saved.includes(m) ? { mode: 'company-open', companyModule: m } : { mode: 'company-enter', companyModule: m };
}

export function planText(plan: ModulePlan, ctx: ResolvedContext): string {
  const who = ctx.kind === 'company' ? ctx.company.name : '';
  switch (plan.mode) {
    case 'company-open': return `${who}: saved figures exist for this analysis. Open it to see the calculation, charts and management insight.`;
    case 'company-enter': return `${who}: no saved figures for this analysis yet. Enter them manually, import Excel/CSV (PDF where supported) or connect accounting; only the fields this analysis needs are asked for.`;
    case 'company-analytics': return `${who}: calculated from the figures you saved for this company. Public issuer data is not mixed in.`;
    case 'company-unsupported': return 'This analysis reads listed issuers. Pick a listed issuer in Market, or use one of the My Company analyses.';
    default: return '';
  }
}
