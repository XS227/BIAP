/** Pure helpers for multiple company profiles (node-testable; no React, no storage). */
export const COMPANY_KEY = 'biapSmbCompany';
export const COMPANY_HEADER = 'X-BIAP-Company';

export type CompanyType = 'smb' | 'private' | 'listed';
export type CompanyListing = { country: string; exchange: string; ticker: string; isin?: string; name?: string; currency?: string };
export type CompanyEntry = { id: string; name: string; industry: string; country: string; currency: string; demo: boolean; createdAt?: string; companyType: CompanyType; sector: string; listing?: CompanyListing | null; autoRefresh?: 'off' | 'daily' | 'weekly' };

/** The three company types. Existing profiles without a type read as SMB until the owner edits them (the server migrates lazily; nothing is rewritten silently). */
export const COMPANY_TYPES: { id: CompanyType; label: string; short: string; blurb: string }[] = [
  { id: 'smb', label: 'Small & Medium Business (SMB)', short: 'SMB', blurb: 'Your own management figures, typed or imported.' },
  { id: 'private', label: 'Private company (Non-listed)', short: 'Private', blurb: 'A non-listed company: management figures and annual accounts you supply.' },
  { id: 'listed', label: 'Publicly Listed Company', short: 'Listed', blurb: 'Adds official financial statements and market data from BIAP Global, next to your confidential internal data.' },
];
export function parseCompanyType(v: unknown): CompanyType { return v === 'private' || v === 'listed' ? v : 'smb'; }
export function companyTypeLabel(t: CompanyType | string | undefined | null): string { return COMPANY_TYPES.find((x) => x.id === t)?.label || COMPANY_TYPES[0].label; }
export function companyTypeShort(t: CompanyType | string | undefined | null): string { return COMPANY_TYPES.find((x) => x.id === t)?.short || 'SMB'; }
export function typeBadgeColor(t: CompanyType | string | undefined | null): string { return t === 'listed' ? '#7c3aed' : t === 'private' ? '#0ea5e9' : '#64748b'; }
/** Text of the confirmation shown before a company's type is changed. */
export function typeSwitchText(from: CompanyType, to: CompanyType): string {
  const base = `Change the company type from "${companyTypeLabel(from)}" to "${companyTypeLabel(to)}"? All saved data, results, reports, connections and history of this company are kept. Only the available features change.`;
  if (from === 'listed' && to !== 'listed') return `${base} Public data already retrieved for the listed company stays stored but is no longer refreshed.`;
  if (to === 'listed') return `${base} You can then link the company to a stock exchange listing. Your confidential internal data is never mixed into public market data.`;
  return base;
}
export function isListed(c: { companyType?: string } | null | undefined): boolean { return c?.companyType === 'listed'; }
export type CompaniesBody = { companies: CompanyEntry[]; active: string | null; max: number; currencies: string[]; countries: string[] };

/** Paths that use the real user (not a company scope): the header is never sent for them. */
export function isCompanyScoped(path: string): boolean {
  const p = path.split('?')[0];
  return !(p === '/companies' || p.startsWith('/companies/') || p === '/workspaces' || p.startsWith('/demo/company') || p === '/demo/workbook.xlsx');
}
/** Header for one call: only for scoped paths and only when a company id is stored. */
export function companyHeaders(id: string | null | undefined, path: string): Record<string, string> {
  const v = typeof id === 'string' ? id.trim() : '';
  return v && isCompanyScoped(path) ? { [COMPANY_HEADER]: v } : {};
}
export function parseStoredCompany(raw: unknown): string | null {
  if (typeof raw !== 'string') return null;
  const v = raw.trim();
  return /^[A-Za-z0-9_-]{1,64}$/.test(v) ? v : null;
}

const str = (v: unknown, d = '') => (typeof v === 'string' ? v : d);
export function parseCompanies(body: unknown): CompaniesBody | null {
  const b = body as any;
  if (!b || !Array.isArray(b.companies)) return null;
  const companies: CompanyEntry[] = [];
  for (const c of b.companies) {
    if (!c || typeof c.id !== 'string' || !c.id) continue;
    const l = c.listing && typeof c.listing === 'object' && typeof c.listing.ticker === 'string' ? c.listing : null;
    companies.push({ id: c.id, name: str(c.name, c.id), industry: str(c.industry), country: str(c.country), currency: str(c.currency), demo: c.demo === true, createdAt: typeof c.createdAt === 'string' ? c.createdAt : undefined,
      companyType: parseCompanyType(c.companyType), sector: str(c.sector), autoRefresh: ['daily', 'weekly'].includes(c.refresh?.autoRefresh) ? c.refresh.autoRefresh : 'off', listing: l ? { country: str(l.country), exchange: str(l.exchange), ticker: l.ticker, isin: typeof l.isin === 'string' ? l.isin : undefined, name: typeof l.name === 'string' ? l.name : undefined, currency: typeof l.currency === 'string' ? l.currency : undefined } : null });
  }
  return { companies, active: typeof b.active === 'string' ? b.active : null, max: typeof b.max === 'number' ? b.max : 20,
    currencies: Array.isArray(b.currencies) ? b.currencies.filter((x: unknown) => typeof x === 'string') : [], countries: Array.isArray(b.countries) ? b.countries.filter((x: unknown) => typeof x === 'string') : [] };
}

/** The company the app should use: the stored one when the server still lists it, otherwise the server's active one, otherwise the first (main). */
export function resolveActive(stored: string | null, list: CompaniesBody | null): string | null {
  if (!list || !list.companies.length) return stored;
  if (stored && list.companies.some((c) => c.id === stored)) return stored;
  if (list.active && list.companies.some((c) => c.id === list.active)) return list.active;
  return list.companies[0].id;
}
export function isMainCompany(c: CompanyEntry, list: CompanyEntry[]): boolean { return !c.demo && list.find((x) => !x.demo)?.id === c.id; }
export function canDeleteCompany(c: CompanyEntry, list: CompanyEntry[]): boolean { return !c.demo && !isMainCompany(c, list); }
export function hasDemo(list: CompanyEntry[] | null | undefined): boolean { return !!list?.some((c) => c.demo); }
export function companyLabel(c: CompanyEntry | undefined | null): string { return c ? (c.demo ? `${c.name} · DEMO` : c.name) : 'My company'; }

export const COUNTRY_NAMES: Record<string, string> = { NO: 'Norway', SE: 'Sweden', DK: 'Denmark', FI: 'Finland', IS: 'Iceland', DE: 'Germany', GB: 'United Kingdom', US: 'United States', NL: 'Netherlands', PL: 'Poland' };
const NORDIC = ['NO', 'SE', 'DK', 'FI'];
export function countryOptions(fromApi: string[] | undefined): string[] {
  const rest = (fromApi || []).filter((c) => /^[A-Z]{2}$/.test(c) && !NORDIC.includes(c));
  return [...NORDIC, ...rest];
}
export function countryLabel(code: string): string { return COUNTRY_NAMES[code] ? `${code} ${COUNTRY_NAMES[code]}` : code; }

export type CompanyDraft = { name: string; currency: string; industry: string; country: string; companyType?: CompanyType; sector?: string };
export function validateCompanyDraft(d: CompanyDraft, requireCurrency = true): string[] {
  const out: string[] = [];
  if (!d.name.trim()) out.push('Enter a company name.');
  else if (d.name.trim().length > 80) out.push('The company name can have at most 80 characters.');
  if (requireCurrency && !/^[A-Z]{3}$/.test(d.currency)) out.push('Choose a currency. It cannot be changed silently later.');
  if (d.industry.trim().length > 60) out.push('The industry can have at most 60 characters.');
  if (d.country && !/^[A-Z]{2}$/.test(d.country)) out.push('Choose a country.');
  if ((d.sector || '').trim().length > 60) out.push('The sector can have at most 60 characters.');
  return out;
}
export function createBody(d: CompanyDraft): Record<string, string> {
  const b: Record<string, string> = { name: d.name.trim(), currency: d.currency };
  if (d.industry.trim()) b.industry = d.industry.trim();
  if (d.country) b.country = d.country;
  b.companyType = d.companyType || 'smb';
  if ((d.sector || '').trim()) b.sector = (d.sector || '').trim();
  return b;
}
export function updateBody(d: CompanyDraft): Record<string, string> {
  const b: Record<string, string> = { name: d.name.trim(), industry: d.industry.trim(), country: d.country };
  if (d.companyType) b.companyType = d.companyType;
  if (d.sector !== undefined) b.sector = d.sector.trim();
  return b;
}
export function deleteWarning(c: CompanyEntry): string {
  return `Delete "${c.name}"? Only this company's data is deleted (its figures, results, reports, accounting connections and history). Your other companies are not touched. This cannot be undone.`;
}
export const DEMO_LOAD_TEXT = 'This creates a separate demo company (Fjordbakeri AS, fictional) with 12 months of sample data for all analysis modules. It never touches or mixes with your real company data.';
export const DEMO_RESET_TEXT = 'Reset the demo company to its original sample data? Your real companies are not touched.';
export const DEMO_REMOVE_TEXT = 'Remove the demo company and all its sample data? Your real companies are not touched.';
