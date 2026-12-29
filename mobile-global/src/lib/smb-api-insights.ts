import { GLOBAL_API_BASE } from '@/lib/global-api';
import { authFetch } from '@/lib/auth-session';
import { describeNetworkFailure, errorText, formatMetric, toSections } from '@/lib/smb-format';
import { smbCompute, smbGetDataset, smbGetProfile, smbSpec } from '@/lib/smb-api';
import { chartsFor, type ChartSpec } from '@/lib/smb-charts-data';
import type { FullReportModule } from '@/lib/smb-export';
import { smbText, type SmbLang } from '@/lib/smb-i18n';
import { activeCompanyHeaders } from '@/lib/smb-company-active';
import { getSmbTestServer } from '@/lib/smb-test-server';
import type { Insight, ScenarioChanges, ScenarioResult } from '@/lib/smb-charts-data';

/** Management Intelligence and What-if calls. Same transport as smb-api.ts (test-server override included). All server-side, rule based; nothing is sent to an AI service and nothing is saved. */
const BASE = `${GLOBAL_API_BASE}/global/smb`;

async function send(path: string, init: RequestInit): Promise<Response> {
  const t = await getSmbTestServer();
  const headers = { ...(await activeCompanyHeaders(path)), ...(init.headers as Record<string, string> | undefined) };   // X-BIAP-Company: the active company's own data only
  if (!t) return authFetch(`${BASE}${path}`, { ...init, headers });
  return fetch(`${t.base}/global/smb${path}`, { ...init, headers: { ...headers, Authorization: `Bearer ${t.token}` } });
}

export class SmbInsightError extends Error { constructor(message: string, public status: number) { super(message); } }

async function call<T>(path: string, init: RequestInit = {}, lang: SmbLang = 'en'): Promise<T> {
  const stop = new AbortController();
  const timer = setTimeout(() => stop.abort(), 60000);
  let r: Response;
  try {
    r = await send(path, { ...init, headers: { 'Content-Type': 'application/json', Accept: 'application/json', ...(init.headers || {}) }, signal: stop.signal });
  } catch (e) {
    const t = await getSmbTestServer();
    throw new SmbInsightError(t ? describeNetworkFailure(`${t.base}/global/smb${path}`, e instanceof Error ? e.message : '') : smbText(lang, 'network'), 0);
  } finally { clearTimeout(timer); }
  const body = await r.json().catch(() => ({}));
  if (!r.ok) { const e = errorText(r.status, body); throw new SmbInsightError(typeof e === 'string' ? smbText(lang, e) : e.detail, r.status); }
  return body as T;
}

export const smbInsight = (module: string, lang: SmbLang = 'en') => call<Insight>(`/insights/${encodeURIComponent(module)}`, {}, lang);
export const smbInsights = (lang: SmbLang = 'en') => call<{ insights: Record<string, Insight>; available: string[] }>('/insights', {}, lang);
/** Simulation only: the server computes it from saved data and stores nothing. */
export const smbScenario = (changes: ScenarioChanges, lang: SmbLang = 'en') => call<ScenarioResult>('/scenario', { method: 'POST', body: JSON.stringify({ changes }) }, lang);

// ---- Report building (screens only; the HTML itself is built by the pure functions in smb-export.ts) ----

const zoneText = (z: unknown) => (z === 'safe' ? 'safe zone: a screening signal, not a guarantee' : z === 'distress' ? 'distress zone' : z === 'grey' || z === 'gray' ? 'grey zone' : String(z ?? ''));
/** Tables for the PDF: the same figures the Results screen shows. */
export function reportSections(result: Record<string, any> | null, currency: string) {
  if (!result || result.available === false) return [];
  if (result.module === 'risk') return (result.years || []).map((y: any) => ({ title: `${y.period} · ${y.currency}`, rows: [{ label: 'Altman Z″ (screening signal)', value: y.altman?.available ? `${formatMetric(y.altman.value, '')} (${zoneText(y.altman.zone)})` : '—' },
    ...(y.ratios || []).filter((r: any) => r.available).map((r: any) => ({ label: r.name?.en || r.id, value: formatMetric(r.value, r.unit) }))] }));
  return toSections(result, currency);
}

/** Company name from the profile, or null when none is saved (the report then says "My Company"). */
export async function reportCompanyName(lang: SmbLang = 'en'): Promise<string | null> { try { return (await smbGetProfile(lang)).profile?.companyName?.trim() || null; } catch { return null; } }

/** Every module that has saved data: insight + results tables + charts. Modules without data come back with insight.available=false so the report lists them as not analysed. */
export async function loadFullReportModules(lang: SmbLang = 'en'): Promise<{ modules: FullReportModule[]; sample: boolean; currency?: string }> {
  const [sp, all] = await Promise.all([smbSpec(lang), smbInsights(lang)]);
  const mods: FullReportModule[] = [];
  for (const m of sp.modules) {
    const ins = all.insights?.[m.id] || null;
    let sections: FullReportModule['sections'] = [], charts: ChartSpec[] = [];
    if (ins?.available) {
      try {
        const [res, ds] = await Promise.all([smbCompute(m.id, lang), smbGetDataset(m.id, lang)]);
        const cur = String((ds.rows || []).find((r) => r.currency)?.currency || ins.currency || '');
        sections = reportSections(res, cur); charts = chartsFor(m.id, res, ds.rows || [], { insight: ins });
      } catch { /* the interpretation is still printed; tables and charts are left out rather than guessed */ }
    }
    mods.push({ id: m.id, title: m.title.en, insight: ins || { module: m.id, available: false, reason: 'No saved data for this module.', sample: false, currency: null, period: null, source: '', executiveSummary: '', keyFindings: [], positive: [], risks: [], periodComparison: { available: false, rows: [] }, actions: [], missingInformation: [], improve: [], limits: [] }, sections, charts });
  }
  const avail = mods.filter((m) => m.insight?.available);
  return { modules: mods, sample: avail.some((m) => m.insight?.sample), currency: avail.find((m) => m.insight?.currency)?.insight?.currency || undefined };
}
