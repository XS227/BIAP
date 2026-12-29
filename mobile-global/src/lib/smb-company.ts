import { useCallback, useEffect, useSyncExternalStore } from 'react';
import { smbActivateCompany, smbCreateCompany, smbDeleteCompany, smbListCompanies, smbUpdateCompany } from '@/lib/smb-api';
import { getActiveCompany, peekActiveCompany, setActiveCompany, subscribeCompany, companyVersion } from '@/lib/smb-company-active';
import { resolveActive, type CompaniesBody, type CompanyEntry } from '@/lib/smb-company-format';

export { getActiveCompany, setActiveCompany };

/** Company list shared by every screen (kept in memory; the server is the source of truth). */
let list: CompaniesBody | null = null;
let loading = false;
let error = '';
const subs = new Set<() => void>();
let snap: { list: CompaniesBody | null; loading: boolean; error: string; v: number } = { list, loading, error, v: 0 };
const publish = () => { snap = { list, loading, error, v: snap.v + 1 }; subs.forEach((f) => f()); };

/** Reads the list and checks the stored company still exists (otherwise falls back to the server's active/main one). */
export async function refreshCompanies(): Promise<CompaniesBody | null> {
  loading = true; error = ''; publish();
  try {
    const body = await smbListCompanies();
    list = body;
    const stored = await getActiveCompany();
    const next = resolveActive(stored, body);
    if (next !== stored) await setActiveCompany(next);
  } catch (e) { error = e instanceof Error ? e.message : 'Could not load your companies.'; }
  loading = false; publish();
  return list;
}
export async function switchCompany(id: string): Promise<void> {
  try { await smbActivateCompany(id); } catch { /* the header decides the scope; the server-side "active" marker is only a hint */ }
  await setActiveCompany(id);
}
export async function createCompany(body: Record<string, string>): Promise<CompanyEntry> {
  const c = await smbCreateCompany(body); await refreshCompanies(); return c;
}
export async function updateCompany(id: string, body: Record<string, string>): Promise<CompanyEntry> {
  const c = await smbUpdateCompany(id, body); await refreshCompanies(); return c;
}
export async function removeCompany(id: string): Promise<void> {
  await smbDeleteCompany(id);
  if (peekActiveCompany() === id) await setActiveCompany(null);   // never keep pointing at a deleted company
  await refreshCompanies();
}

/** Active company + list. `version` changes whenever the active company changes: put it in the dependencies of every load effect. */
export function useCompanies() {
  const s = useSyncExternalStore((f) => { subs.add(f); return () => { subs.delete(f); }; }, () => snap, () => snap);
  const activeKey = useSyncExternalStore(subscribeCompany, () => `${companyVersion()}:${peekActiveCompany() ?? ''}`, () => '0:');
  useEffect(() => { void getActiveCompany(); if (!list && !loading) void refreshCompanies(); }, []);   // eslint-disable-line react-hooks/exhaustive-deps
  const activeId = peekActiveCompany() ?? s.list?.active ?? null;
  const active = s.list?.companies.find((c) => c.id === activeId) || null;
  const refresh = useCallback(() => refreshCompanies(), []);
  return { list: s.list, companies: s.list?.companies || [], active, activeId, isDemo: !!active?.demo, loading: s.loading, error: s.error, version: Number(activeKey.split(':')[0]), refresh, switchTo: switchCompany };
}
/** Just the change counter, for screens that only need to reload. */
export function useCompanyVersion(): number {
  const k = useSyncExternalStore(subscribeCompany, () => `${companyVersion()}`, () => '0');
  useEffect(() => { void getActiveCompany(); }, []);
  return Number(k);
}
