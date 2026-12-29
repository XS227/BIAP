import { GLOBAL_API_BASE } from '@/lib/global-api';
import { authFetch } from '@/lib/auth-session';
import { describeNetworkFailure, errorText, type PdfProposal, type SmbModuleSpec } from '@/lib/smb-format';
import { smbText, type SmbLang } from '@/lib/smb-i18n';
import { getSmbTestServer } from '@/lib/smb-test-server';

const BASE = `${GLOBAL_API_BASE}/global/smb`;

/** Normal builds: the signed-in session and the normal server. Test builds with a saved test server: that server and its test token only (the real session is never sent there). */
async function send(path: string, init: RequestInit): Promise<Response> {
  const t = await getSmbTestServer();
  if (!t) return authFetch(`${BASE}${path}`, init);
  return fetch(`${t.base}/global/smb${path}`, { ...init, headers: { ...(init.headers as Record<string, string>), Authorization: `Bearer ${t.token}` } });
}

/** Thrown for every failed call; ``message`` is already user-readable (English; other languages use smbText keys). */
export class SmbError extends Error { constructor(message: string, public status: number, public body?: any) { super(message); } }

async function call<T>(path: string, init: RequestInit = {}, lang: SmbLang = 'en'): Promise<T> {
  const stop = new AbortController();
  const timer = setTimeout(() => stop.abort(), 90000);                      // PDF reading can run OCR; never spin for ever
  let r: Response;
  try {
    r = await send(path, { ...init, headers: { 'Content-Type': 'application/json', Accept: 'application/json', ...(init.headers || {}) }, signal: stop.signal });
  } catch (e) {
    const t = await getSmbTestServer();
    throw new SmbError(t ? describeNetworkFailure(`${t.base}/global/smb${path}`, e instanceof Error ? e.message : '') : smbText(lang, 'network'), 0);
  } finally { clearTimeout(timer); }
  const body = await r.json().catch(() => ({}));
  if (!r.ok) {
    const e = errorText(r.status, body);
    const t = await getSmbTestServer();
    const tail = t ? ` [HTTP ${r.status} ${t.base}/global/smb${path}${r.url && !r.url.startsWith(`${t.base}/global/smb${path}`) ? ` -> ${r.url}` : ''}]` : '';
    throw new SmbError((typeof e === 'string' ? smbText(lang, e) : e.detail) + tail, r.status, body);
  }
  return body as T;
}

export type SmbSpec = { modules: SmbModuleSpec[]; notice: { en: string; fa: string }; markets: string[] };
export type DatasetSummary = { rowCount: number; source?: string; confirmed?: boolean; updatedAt?: string; [k: string]: unknown };
export type PutResult = { module: string; source: string; ok: boolean; rowCount: number; issues: { row?: number; column?: string; message?: string; [k: string]: unknown }[]; missingColumns: string[]; unknownColumns: string[]; saved: boolean };

export const smbSpec = (lang: SmbLang = 'en') => call<SmbSpec>('/spec', {}, lang);
/** True when the server has the flag on and the user is signed in; false otherwise (the More rows stay hidden). */
export async function smbAvailable(): Promise<boolean> { try { await smbSpec(); return true; } catch { return false; } }
export const smbList = (lang: SmbLang = 'en') => call<{ datasets: Record<string, DatasetSummary> }>('/datasets', {}, lang);
export const smbPutRows = (module: string, rows: Record<string, string>[], opts: { dryRun?: boolean; source?: 'manual' | 'pdf' | 'accounting' | 'demo'; confirmed?: boolean } = {}, lang: SmbLang = 'en') =>
  call<PutResult>(`/datasets/${encodeURIComponent(module)}`, { method: 'PUT', body: JSON.stringify({ rows, source: opts.source || 'manual', confirmed: Boolean(opts.confirmed), dryRun: Boolean(opts.dryRun) }) }, lang);
export const smbPutFile = (module: string, filename: string, contentBase64: string, dryRun: boolean, lang: SmbLang = 'en') =>
  call<PutResult>(`/datasets/${encodeURIComponent(module)}`, { method: 'PUT', body: JSON.stringify({ filename, contentBase64, dryRun }) }, lang);
export const smbExtractPdf = (contentBase64: string, lang: SmbLang = 'en') => call<PdfProposal>('/pdf/extract', { method: 'POST', body: JSON.stringify({ contentBase64 }) }, lang);
export const smbCompute = (module: string, lang: SmbLang = 'en') => call<Record<string, any>>(`/compute/${encodeURIComponent(module)}`, { method: 'POST' }, lang);
export type SavedDataset = { module: string; rows: Record<string, any>[]; source?: string; savedAt?: string; confirmed?: boolean };
/** The rows the user saved (used to edit them and to draw the charts: nothing else feeds the charts). */
export const smbGetDataset = (module: string, lang: SmbLang = 'en') => call<SavedDataset>(`/datasets/${encodeURIComponent(module)}`, {}, lang);
/** The fictional demo rows of one module (the Fjordbakeri AS fixtures). Not saved until the user saves them. */
export const smbDemo = (module: string, lang: SmbLang = 'en') => call<{ module: string; label: string; rows: Record<string, any>[]; notes?: string }>(`/demo/${encodeURIComponent(module)}`, {}, lang);
export const smbExportXlsx = (lang: SmbLang = 'en') => call<{ filename: string; contentBase64: string }>('/export/xlsx', { method: 'POST', body: '{}' }, lang);
export const smbDelete = (module: string, lang: SmbLang = 'en') => call<{ deleted: boolean }>(`/datasets/${encodeURIComponent(module)}`, { method: 'DELETE' }, lang);

/** Accounting providers: reuses the accounting module's status route (404 when that module is off). */
export async function smbAccountingStatus(lang: SmbLang = 'en'): Promise<{ providers: any[]; note?: string } | null> {
  try {
    const t = await getSmbTestServer();
    const r = t ? await fetch(`${t.base}/global/accounting/status`, { headers: { Accept: 'application/json', Authorization: `Bearer ${t.token}` } }) : await authFetch(`${GLOBAL_API_BASE}/global/accounting/status`, { headers: { Accept: 'application/json' } });
    if (!r.ok) return null;
    return await r.json();
  } catch { return null; }
}

export type ConnectionRow = { provider: string; label: string; kind: 'oauth2' | 'grant' | 'token'; country: string; configured: boolean; connected: boolean; needsReconnect: boolean; connectedAt?: string | null; expiresAt?: number | null; readOnly: boolean; lastSyncAt?: string | null; company?: { id: string; name?: string } | string | null; sandbox?: { available: boolean; note: string }; credentialsMissing?: string[] };
export type CompanyChoice = { id: string; name: string; orgNumber?: string | null };
export type Proposal = { module: string; fields: Record<string, number | string>; stillMissing: string[]; confirmationRequired: boolean; note?: string; provider?: string; accountsRead?: number; balancesRead?: number };
export const smbConnections = (lang: SmbLang = 'en') => call<{ connections: ConnectionRow[]; notConnectedSystems?: { provider: string; label?: string; status: string; note?: string }[]; note: string }>('/connections', {}, lang);
export const smbConnectStart = (provider: string, employeeToken?: string, lang: SmbLang = 'en') =>
  call<{ authorizeUrl?: string; connected?: boolean }>(`/connections/${encodeURIComponent(provider)}/start`, { method: 'POST', body: JSON.stringify({ employeeToken: employeeToken || null }) }, lang);
export const smbImport = (provider: string, module: 'risk' | 'kpi', period: string, company?: string, lang: SmbLang = 'en') =>
  call<Proposal>(`/connections/${encodeURIComponent(provider)}/import`, { method: 'POST', body: JSON.stringify({ module, period, company: company || null }) }, lang);
export const smbDisconnect = (provider: string, lang: SmbLang = 'en') => call<{ deleted: boolean; note: string }>(`/connections/${encodeURIComponent(provider)}`, { method: 'DELETE' }, lang);
export const smbSaveAccounting = (module: string, rows: Record<string, string>[], lang: SmbLang = 'en') => smbPutRows(module, rows, { source: 'accounting', confirmed: true }, lang);

export const smbCompanies = (provider: string, lang: SmbLang = 'en') => call<{ companies: CompanyChoice[] }>(`/connections/${encodeURIComponent(provider)}/companies`, {}, lang);
export const smbSelectCompany = (provider: string, company: string, lang: SmbLang = 'en') => call<{ ok?: boolean }>(`/connections/${encodeURIComponent(provider)}/select`, { method: 'POST', body: JSON.stringify({ company }) }, lang);
export const smbSync = (provider: string, module: 'risk' | 'kpi', period: string, lang: SmbLang = 'en') => call<Proposal>(`/connections/${encodeURIComponent(provider)}/sync`, { method: 'POST', body: JSON.stringify({ module, period }) }, lang);
export type SmbProfile = { companyName?: string; currency?: string; market?: string; currencyAction?: 'relabel' | 'convert'; rate?: number };
export const smbGetProfile = (lang: SmbLang = 'en') => call<{ profile: SmbProfile; currencies: string[]; markets: string[] }>('/profile', {}, lang);
export const smbPutProfile = (p: SmbProfile & { currency: string }, lang: SmbLang = 'en') => call<{ profile: SmbProfile; note?: string }>('/profile', { method: 'PUT', body: JSON.stringify(p) }, lang);
/** Values already saved for this company that the module may reuse for a period (same definition, period and currency). Suggestions only: the user applies them. */
export const smbSuggestions = (module: string, period: string, lang: SmbLang = 'en') =>
  call<{ suggestions: import('@/lib/smb-format').Suggestion[] }>(`/suggestions/${encodeURIComponent(module)}?period=${encodeURIComponent(period)}`, {}, lang);
/** BIAP Business Advisor: integrated, rule-based reading of the saved modules. Nothing is stored; no AI service is called. */
export const smbAdvisor = (lang: SmbLang = 'en') => call<Record<string, any>>('/advisor', {}, lang);
export const smbAdvisorXlsx = (lang: SmbLang = 'en') => call<{ filename: string; contentBase64: string }>('/advisor/export/xlsx', { method: 'POST', body: '{}' }, lang);
