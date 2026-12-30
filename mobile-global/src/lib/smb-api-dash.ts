import { GLOBAL_API_BASE, globalBaseReady } from '@/lib/global-api';
import { authFetch } from '@/lib/auth-session';
import { describeNetworkFailure, errorText } from '@/lib/smb-format';
import { smbText, type SmbLang } from '@/lib/smb-i18n';
import { activeCompanyHeaders } from '@/lib/smb-company-active';
import { getSmbTestServer } from '@/lib/smb-test-server';
import { parseWorkspaceList, type WorkspaceInfo } from '@/lib/workspace';

const base = () => `${GLOBAL_API_BASE}/global/smb`;   // read at call time: a test build may switch the server
async function send(path: string, init: RequestInit): Promise<Response> {
  await globalBaseReady;
  const t = await getSmbTestServer();
  const headers = { ...(await activeCompanyHeaders(path)), ...(init.headers as Record<string, string> | undefined) };   // X-BIAP-Company: the active company's own data only
  if (!t) return authFetch(`${base()}${path}`, { ...init, headers });
  return fetch(`${t.base}/global/smb${path}`, { ...init, headers: { ...headers, Authorization: `Bearer ${t.token}` } });
}
export class DashError extends Error { constructor(message: string, public status: number) { super(message); } }
async function call<T>(path: string, lang: SmbLang = 'en'): Promise<T> {
  const stop = new AbortController();
  const timer = setTimeout(() => stop.abort(), 30000);
  let r: Response;
  try { r = await send(path, { headers: { Accept: 'application/json' }, signal: stop.signal }); }
  catch (e) { const t = await getSmbTestServer(); throw new DashError(t ? describeNetworkFailure(`${t.base}/global/smb${path}`, e instanceof Error ? e.message : '') : smbText(lang, 'network'), 0); }
  finally { clearTimeout(timer); }
  const body = await r.json().catch(() => ({}));
  if (!r.ok) { const e = errorText(r.status, body); throw new DashError(typeof e === 'string' ? smbText(lang, e) : e.detail, r.status); }
  return body as T;
}

/** Workspaces the server allows for this user. Throws when unreachable (the caller then hides Research). */
export async function fetchWorkspaces(): Promise<WorkspaceInfo[]> {
  const list = parseWorkspaceList(await call<unknown>('/workspaces'));
  if (!list) throw new DashError('Unexpected workspace list', 0);
  return list;
}

export type DashTile = { value: number | null; unit?: string; period?: string | null; from?: string | null; reason?: string | null; extra?: Record<string, unknown> };
export type DashModule = { id: string; title?: string | null; status: 'no_data' | 'analysed'; savedAt?: string | null; source?: string | null; headline?: string | null };
export type Dashboard = { currency?: string | null; sample?: boolean; tiles: Record<string, DashTile>; alerts: { severity: string; text: string; module?: string }[]; modules: DashModule[] };
export const smbDashboard = (lang: SmbLang = 'en') => call<Dashboard>('/dashboard', lang);
export const smbInsight = (module: string, lang: SmbLang = 'en') => call<Record<string, any>>(`/insights/${encodeURIComponent(module)}`, lang);
