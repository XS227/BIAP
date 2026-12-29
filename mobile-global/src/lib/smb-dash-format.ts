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
];
export function moduleCard(id: string): ModuleCard | undefined { return SMB_MODULE_CARDS.find((m) => m.id === id); }

export type DashTileLike = { value: number | null; unit?: string; period?: string | null; reason?: string | null } | undefined | null;
const NO_DATA_FALLBACK = 'Not enough saved data.';

/** value text + a small caption. A null/undefined/non-finite value is "No data" with the reason (never 0, never an estimate). */
export function tileText(t: DashTileLike, currency?: string | null): { value: string; note: string; hasValue: boolean } {
  if (!t || typeof t.value !== 'number' || !Number.isFinite(t.value)) return { value: 'No data', note: (t && t.reason) || NO_DATA_FALLBACK, hasValue: false };
  const unit = t.unit || '';
  const pct = unit === '%' || unit === 'percent';
  const body = pct ? `${t.value.toFixed(1)}%` : Math.abs(t.value) >= 1000 ? Math.round(t.value).toLocaleString('en-US') : String(Math.round(t.value * 100) / 100);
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
