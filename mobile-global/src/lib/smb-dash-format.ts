import { fx, roundHalfUp } from './smb-round.ts';
/** Pure helpers for the My Company dashboard and module pages. A missing value is never shown as 0. */
export type ModuleCard = { id: string; icon: string; title: string; blurb: string };
export const SMB_MODULE_CARDS: ModuleCard[] = [
  { id: 'kpi', icon: '🎯', title: 'KPI', blurb: 'Revenue, costs, profit and margin per period, with targets.' },
  { id: 'risk', icon: '🩺', title: 'Financial Health', blurb: 'Altman Z″ screening signal and balance-sheet ratios.' },
  { id: 'pricing', icon: '🏷️', title: 'Pricing', blurb: 'Unit margin, contribution and price versus competitors.' },
  { id: 'unit_economics', icon: '🧮', title: 'Unit Economics', blurb: 'CAC, churn, LTV and payback per customer.' },
  { id: 'campaign', icon: '📣', title: 'Campaign', blurb: 'Spend, ROAS, CPA and conversion per channel.' },
  { id: 'governance', icon: '🧭', title: 'Governance', blurb: 'KPI register: owners, targets and status.' },
  { id: 'journey', icon: '🛤️', title: 'Customer Journey', blurb: 'Stage-by-stage drop-off and conversion.' },
  { id: 'voc', icon: '💬', title: 'Voice of Customer', blurb: 'Satisfaction, feedback themes and trends.' },
  { id: 'behavior', icon: '🔁', title: 'Customer Behaviour', blurb: 'Cohort retention over time.' },
  { id: 'cashflow', icon: '💵', title: 'Cash Flow', blurb: 'Opening and closing cash, operating, investing and financing flows, runway.' },
];
export function moduleCard(id: string): ModuleCard | undefined { return SMB_MODULE_CARDS.find((m) => m.id === id); }

type SpecLike = { id: string; title?: { en?: string }; purpose?: { en?: string } };
/** The module cards follow what the server returns (dashboard modules first, then the spec), so a new module appears without an app change. Known modules keep their card text; unknown ones use the spec title/purpose and a neutral icon. Falls back to the built-in list when nothing was loaded. */
export function moduleCardsFrom(dash?: { id: string; title?: string | null }[] | null, spec?: SpecLike[] | null): ModuleCard[] {
  const ids: string[] = [];
  for (const m of dash || []) if (m && typeof m.id === 'string' && !ids.includes(m.id)) ids.push(m.id);
  for (const m of spec || []) if (m && typeof m.id === 'string' && !ids.includes(m.id)) ids.push(m.id);
  if (!ids.length) return SMB_MODULE_CARDS;
  return ids.map((id) => {
    const known = moduleCard(id);
    if (known) return known;
    const sp = (spec || []).find((x) => x.id === id); const d = (dash || []).find((x) => x.id === id);
    return { id, icon: '📄', title: sp?.title?.en || d?.title || id.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase()), blurb: sp?.purpose?.en || '' };
  });
}

export type DashTileLike = { value: number | null; unit?: string; period?: string | null; reason?: string | null } | undefined | null;
const NO_DATA_FALLBACK = 'Not enough saved data.';

/** value text + a small caption. A null/undefined/non-finite value is "No data" with the reason (never 0, never an estimate). */
export function tileText(t: DashTileLike, currency?: string | null): { value: string; note: string; hasValue: boolean } {
  if (!t || typeof t.value !== 'number' || !Number.isFinite(t.value)) return { value: 'No data', note: (t && t.reason) || NO_DATA_FALLBACK, hasValue: false };
  const unit = t.unit || '';
  const pct = unit === '%' || unit === 'percent';
  const body = pct ? `${fx(t.value, 1)}%` : Math.abs(t.value) >= 1000 ? Math.round(t.value).toLocaleString('en-US') : String(roundHalfUp(t.value, 2));
  const cur = !pct && (unit === 'currency' || unit === '' || unit === currency) ? (currency || '') : (!pct ? unit : '');
  return { value: cur ? `${body} ${cur}` : body, note: t.period || '', hasValue: true };
}

export type CardStatus = { label: string; analysed: boolean };
export function cardStatus(m: { status?: string; savedAt?: string | null; headline?: string | null } | undefined): CardStatus {
  if (!m || m.status !== 'analysed') return { label: 'No data yet', analysed: false };
  const d = m.savedAt ? String(m.savedAt).slice(0, 10) : '';
  return { label: d ? `Last analysis ${d}` : 'Analysed', analysed: true };
}

export function severityRank(s: string): number { return s === 'high' ? 0 : s === 'medium' ? 1 : 2; }
export function sortAlerts<T extends { severity: string }>(a: T[]): T[] { return [...a].sort((x, y) => severityRank(x.severity) - severityRank(y.severity)); }
