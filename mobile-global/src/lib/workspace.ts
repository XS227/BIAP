import { useEffect, useSyncExternalStore } from 'react';

/** BIAP workspaces. Pure helpers first (testable in node), then a tiny shared store + hook. */
export type WorkspaceId = 'markets' | 'smb' | 'research';
export const WORKSPACE_IDS: WorkspaceId[] = ['markets', 'smb', 'research'];
export const WORKSPACE_KEY = 'biapWorkspace';

export type WorkspaceInfo = { id: WorkspaceId; title: string; allowed: boolean; reason?: string | null };

export const WORKSPACE_TEXT: Record<WorkspaceId, { title: string; sub: string; icon: string; home: string }> = {
  markets: { title: 'BIAP Markets', icon: '📈', home: '/', sub: 'Listed-market analysis: stocks, Portfolio and investment agents.' },
  smb: { title: 'BIAP My Company', icon: '🏪', home: '/smb-home', sub: 'Manage and analyse your own small or medium, non-listed company (SMB).' },
  research: { title: 'BIAP Research', icon: '🔬', home: '/research', sub: 'Research environment (FDA): formula, component and coefficient experiments and agent performance comparison. Authorised users only.' },
};

export const WORKSPACE_SHORT: Record<WorkspaceId, string> = { markets: 'Markets', smb: 'My Company', research: 'Research' };

export type SwitcherOption = { id: WorkspaceId; label: string; icon: string; active: boolean; enabled: boolean; note: string };
/** The three rows of the workspace menu. Research stays visible but disabled when the server does not allow it. */
export function switcherOptions(active: WorkspaceId, allowed: WorkspaceId[], list: WorkspaceInfo[] | null): SwitcherOption[] {
  return WORKSPACE_IDS.map((id) => {
    const enabled = allowed.includes(id);
    const reason = list?.find((w) => w.id === id)?.reason || (id === 'research' ? (list ? 'Authorised users only' : 'Could not be confirmed (server unreachable)') : '');
    return { id, label: WORKSPACE_SHORT[id], icon: WORKSPACE_TEXT[id].icon, active: id === active, enabled, note: enabled ? '' : reason };
  });
}

export function isWorkspaceId(v: unknown): v is WorkspaceId { return typeof v === 'string' && (WORKSPACE_IDS as string[]).includes(v); }

/** Stored value -> a valid workspace id or null (anything else, including old or tampered values, is ignored). */
export function parseStoredWorkspace(raw: unknown): WorkspaceId | null {
  if (typeof raw !== 'string') return null;
  const v = raw.trim();
  return isWorkspaceId(v) ? v : null;
}

/** Validates the GET /workspaces body. Unknown ids and malformed rows are dropped; a missing or malformed body gives null (= unknown). */
export function parseWorkspaceList(body: unknown): WorkspaceInfo[] | null {
  const arr = (body as { workspaces?: unknown } | null)?.workspaces;
  if (!Array.isArray(arr)) return null;
  const out: WorkspaceInfo[] = [];
  for (const w of arr) {
    const id = (w as { id?: unknown })?.id;
    if (!isWorkspaceId(id)) continue;
    out.push({ id, title: typeof (w as any).title === 'string' ? (w as any).title : WORKSPACE_TEXT[id].title, allowed: (w as any).allowed === true, reason: typeof (w as any).reason === 'string' ? (w as any).reason : null });
  }
  return out;
}

/** Workspaces the user may enter. Markets is always allowed. With a server list: exactly the entries with allowed === true.
 *  Without one (server unreachable): Markets and My Company only; Research is never shown without the server saying so. */
export function allowedWorkspaces(list: WorkspaceInfo[] | null): WorkspaceId[] {
  if (!list) return ['markets', 'smb'];
  const ok = list.filter((w) => w.allowed).map((w) => w.id);
  return ok.includes('markets') ? ok : ['markets', ...ok];
}

/** The workspace the app actually shows: the stored choice when it is allowed, otherwise Markets. */
export function resolveWorkspace(stored: WorkspaceId | null, allowed: WorkspaceId[]): WorkspaceId {
  return stored && allowed.includes(stored) ? stored : 'markets';
}

/** First launch = nothing valid stored yet. */
export function needsChoice(stored: WorkspaceId | null): boolean { return stored === null; }

export type TabSpec = { route: string; title: string; icon: string };
/** Visible bottom tabs per workspace (route names are expo-router file names). */
export function tabsFor(w: WorkspaceId): TabSpec[] {
  if (w === 'smb') return [
    { route: 'smb-home', title: 'Home', icon: '🏠' }, { route: 'smb-modules', title: 'Modules', icon: '🧩' }, { route: 'smb-import', title: 'Import Data', icon: '📥' },
    { route: 'smb-advisor', title: 'Business Advisor', icon: '🧭' }, { route: 'more', title: 'More', icon: '•••' }];
  if (w === 'research') return [{ route: 'research', title: 'Research', icon: '🔬' }, { route: 'more', title: 'More', icon: '•••' }];
  return [
    { route: 'index', title: 'Home', icon: '🏠' }, { route: 'market', title: 'Market', icon: '📈' }, { route: 'portfolio', title: 'Portfolio', icon: '💼' },
    { route: 'kiasha', title: 'Kiasha', icon: '🧠' }, { route: 'more', title: 'More', icon: '•••' }];
}
export function isTabVisible(w: WorkspaceId, route: string): boolean { return tabsFor(w).some((t) => t.route === route); }

// ---- shared store -------------------------------------------------------------------------------------------------
type State = { loaded: boolean; stored: WorkspaceId | null; list: WorkspaceInfo[] | null };
let state: State = { loaded: false, stored: null, list: null };
const subs = new Set<() => void>();
const set = (p: Partial<State>) => { state = { ...state, ...p }; subs.forEach((f) => f()); };
const storage = async () => (await import('@react-native-async-storage/async-storage')).default;

/** Reads the stored choice and asks the server which workspaces are allowed. Network failure leaves list = null (Research hidden). */
export async function refreshWorkspaces(): Promise<void> {
  let stored: WorkspaceId | null = null;
  try { stored = parseStoredWorkspace(await (await storage()).getItem(WORKSPACE_KEY)); } catch { stored = null; }
  set({ loaded: true, stored });
  try {
    const { fetchWorkspaces } = await import('./smb-api-dash');
    set({ list: await fetchWorkspaces() });
  } catch { set({ list: null }); }
}
export async function chooseWorkspace(id: WorkspaceId): Promise<boolean> {
  if (!allowedWorkspaces(state.list).includes(id)) return false;
  try { await (await storage()).setItem(WORKSPACE_KEY, id); } catch { return false; }
  set({ stored: id });
  return true;
}

export function useWorkspace() {
  const s = useSyncExternalStore((f) => { subs.add(f); return () => { subs.delete(f); }; }, () => state, () => state);
  useEffect(() => { if (!state.loaded) void refreshWorkspaces(); }, []);
  const allowed = allowedWorkspaces(s.list);
  return { loaded: s.loaded, stored: s.stored, list: s.list, allowed, workspace: resolveWorkspace(s.stored, allowed), needsChoice: s.loaded && needsChoice(s.stored), refresh: refreshWorkspaces, choose: chooseWorkspace };
}
