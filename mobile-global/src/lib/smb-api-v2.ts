import { call } from '@/lib/smb-api';
import type { SmbLang } from '@/lib/smb-i18n';

/** My Company V2 client: listed-company integration and forecasts. Shared file: shapes are in CONTRACT_0336 (only the lead edits this file).
 *  All of these use the active company (X-BIAP-Company header) through `call`. */
export type CompanyType = 'smb' | 'private' | 'listed';
export type Listing = { country: string; exchange: string; ticker: string; isin?: string; name?: string; currency?: string };
export type ListedHit = { ticker: string; name: string; isin?: string; exchange: string; country: string; currency?: string; sector?: string };
export type Provenance = { kind: 'official' | 'market' | 'manual' | 'calculated' | 'estimated'; source: string; period?: string; retrievedAt?: string; currency?: string };

export const smbListedMarkets = (lang: SmbLang = 'en') => call<{ countries: { country: string; name: string; exchanges: { code: string; label: string; currency?: string }[] }[] }>('/listed/markets', {}, lang);
export const smbListedSearch = (p: { country: string; exchange: string; q: string }, lang: SmbLang = 'en') =>
  call<{ results: ListedHit[]; source?: string; warnings?: string[] }>(`/listed/search?country=${encodeURIComponent(p.country)}&exchange=${encodeURIComponent(p.exchange)}&q=${encodeURIComponent(p.q)}`, {}, lang);
export const smbListedLink = (l: Listing, lang: SmbLang = 'en') => call<{ listing: Listing }>('/listed/link', { method: 'PUT', body: JSON.stringify(l) }, lang);
export const smbListedRefresh = (scope: ('statements' | 'market')[] = ['statements', 'market'], lang: SmbLang = 'en') =>
  call<Record<string, any>>('/listed/refresh', { method: 'POST', body: JSON.stringify({ scope }) }, lang);
export const smbListedPublic = (lang: SmbLang = 'en') => call<Record<string, any>>('/listed/public', {}, lang);
export const smbListedHistory = (years: 3 | 5 | 10, lang: SmbLang = 'en') => call<Record<string, any>>(`/listed/history?years=${years}`, {}, lang);
export const smbListedPopulate = (body: { modules?: string[]; replace?: string[] }, lang: SmbLang = 'en') =>
  call<{ populated: any[]; skipped: any[] }>('/listed/populate', { method: 'POST', body: JSON.stringify(body) }, lang);
export const smbListedSettings = (autoRefresh: 'off' | 'daily' | 'weekly', lang: SmbLang = 'en') =>
  call<{ autoRefresh: string }>('/listed/settings', { method: 'PUT', body: JSON.stringify({ autoRefresh }) }, lang);
export const smbForecast = (horizon: 3 | 6 | 12, lang: SmbLang = 'en') => call<Record<string, any>>(`/forecast?horizon=${horizon}`, {}, lang);

/** Company twins of the Markets-side modules (SQL / EDA / anomaly / strategy), read only, on the active company's saved data. */
export const smbAnalyticsCatalog = (lang: SmbLang = 'en') => call<Record<string, any>>('/analytics/catalog', {}, lang);
export const smbAnalyticsQuery = (sql: string, lang: SmbLang = 'en') => call<Record<string, any>>('/analytics/query', { method: 'POST', body: JSON.stringify({ sql }) }, lang);
export const smbAnalyticsEda = (lang: SmbLang = 'en') => call<Record<string, any>>('/analytics/eda', {}, lang);
export const smbAnalyticsAnomalies = (lang: SmbLang = 'en') => call<Record<string, any>>('/analytics/anomalies', {}, lang);
export const smbAnalyticsStrategy = (lang: SmbLang = 'en') => call<Record<string, any>>('/analytics/strategy', {}, lang);
