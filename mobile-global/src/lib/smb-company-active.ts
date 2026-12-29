import { COMPANY_KEY, companyHeaders, parseStoredCompany } from './smb-company-format.ts';

/** The active company id (persisted in AsyncStorage `biapSmbCompany`) and a version counter that screens use to reload. No API calls here, so smb-api*.ts can import it safely. */
let activeId: string | null | undefined;          // undefined = not read from storage yet
let version = 0;
const subs = new Set<() => void>();
const notify = () => subs.forEach((f) => f());
const storage = async () => (await import('@react-native-async-storage/async-storage')).default;

export async function getActiveCompany(): Promise<string | null> {
  if (activeId !== undefined) return activeId;
  try { activeId = parseStoredCompany(await (await storage()).getItem(COMPANY_KEY)); } catch { activeId = null; }
  if (activeId !== undefined) notify();
  return activeId ?? null;
}
/** Switch company: persists the id and bumps the version so every screen reloads and drops the previous company's data. */
export async function setActiveCompany(id: string | null): Promise<void> {
  const next = id ? parseStoredCompany(id) : null;
  if (next === (activeId ?? null) && activeId !== undefined) return;
  activeId = next; version += 1;
  try { const s = await storage(); if (next) await s.setItem(COMPANY_KEY, next); else await s.removeItem(COMPANY_KEY); } catch { /* the in-memory choice still applies */ }
  notify();
}
/** Headers every smb API helper adds (empty for the unscoped routes or when no company is chosen). */
export async function activeCompanyHeaders(path: string): Promise<Record<string, string>> { return companyHeaders(await getActiveCompany(), path); }
export const companyVersion = () => version;
export const peekActiveCompany = () => activeId ?? null;
export function subscribeCompany(f: () => void): () => void { subs.add(f); return () => { subs.delete(f); }; }
