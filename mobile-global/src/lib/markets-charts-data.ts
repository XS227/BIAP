// Pure chart descriptions for the stock screen. Every value is read from the analysis the server returned; a missing value is
// dropped from the chart (never plotted as zero) and the chart says which values were not available.
import type { GlobalAnalysis } from '@/lib/global-api';

export type BarDatum = { label: string; value: number; display: string; tone: 'positive' | 'negative' | 'neutral' };
export type ChartSpec = { id: string; title: string; kind: 'bars'; min: number; max: number; data: BarDatum[]; unavailable: string[]; note?: string };
export type DisplayMode = 'table' | 'charts' | 'both';
export const DISPLAY_MODES: DisplayMode[] = ['table', 'charts', 'both'];
export const showTable = (m: DisplayMode) => m === 'table' || m === 'both';
export const showCharts = (m: DisplayMode) => m === 'charts' || m === 'both';

const finite = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const tone = (v: number): BarDatum['tone'] => (v > 0 ? 'positive' : v < 0 ? 'negative' : 'neutral');

function build(id: string, title: string, rows: Array<[string, unknown, (v: number) => string]>, extra: Partial<ChartSpec> = {}): ChartSpec | null {
  const data: BarDatum[] = [];
  const unavailable: string[] = [];
  for (const [label, value, fmt] of rows) {
    if (finite(value)) data.push({ label, value, display: fmt(value), tone: tone(value) });
    else unavailable.push(label);
  }
  if (!data.length) return null;
  const lo = Math.min(0, ...data.map((d) => d.value));
  const hi = Math.max(0, ...data.map((d) => d.value));
  return { id, title, kind: 'bars', min: extra.min ?? lo, max: extra.max ?? hi, data, unavailable, note: extra.note };
}

const pct = (v: number) => `${v.toFixed(1)}%`;

export function chartSpecs(a?: GlobalAnalysis | null): ChartSpec[] {
  if (!a) return [];
  const company = (a.company || {}) as Record<string, unknown>;
  const out: Array<ChartSpec | null> = [];
  // 1. Agent votes (-1..+1). Abstaining agents (confidence <= 0.25 and vote 0) are listed as unavailable, not plotted as neutral.
  const signals = Array.isArray(a.signals) ? a.signals : [];
  out.push(build('agent-votes', 'Agent votes (-1 to +1)', signals.map((s): [string, unknown, (v: number) => string] => [
    String(s.agent), (s.confidence ?? 0) <= 0.25 && !s.vote ? null : s.vote, (v) => v.toFixed(2)]), { min: -1, max: 1,
    note: 'An agent with no usable data is listed as not available, not shown as neutral.' }));
  // 2. Returns
  out.push(build('returns', 'Price returns', [['1M', company.return_1m_pct, pct], ['3M', company.return_3m_pct, pct], ['6M', company.return_6m_pct, pct]]));
  // 3. Risk indicators (percent, positive magnitudes; drawdown shown as a loss)
  out.push(build('risk', 'Risk indicators', [['Volatility (annualized)', company.volatility_annualized_pct, pct], ['Max drawdown (historical)', finite(company.max_drawdown_pct) ? -Math.abs(company.max_drawdown_pct as number) : null, pct]],
    { note: 'Historical figures; not a limit on future losses.' }));
  // 4. Valuation vs the peer median (only when the server states a sector benchmark)
  const cmp = a.marketViews?.comparison;
  if (cmp && cmp.scope === 'SECTOR' && finite(cmp.ownPe) && finite(cmp.sectorMedianPe)) {
    out.push(build('valuation', `${cmp.comparedMetric || 'P/E'}: company vs sector median`, [['Company', cmp.ownPe, (v) => v.toFixed(1)], ['Sector median', cmp.sectorMedianPe, (v) => v.toFixed(1)]],
      { note: `${cmp.peerCount ?? 'Unknown number of'} peers; median only.` }));
  }
  // 5. Financial ratios
  out.push(build('ratios', 'Financial ratios', [['Net margin', company.net_margin_pct, pct], ['Revenue growth YoY', company.revenue_yoy_pct, pct]]));
  return out.filter((c): c is ChartSpec => c !== null);
}

export type PricePoint = { date: string; close: number };
export type PriceChartModel = {
  columns: Array<PricePoint & { ratio: number }>; min: number; max: number; first: PricePoint; last: PricePoint; changePct: number | null;
  currency: string; source: string; notes: string[]; stale: boolean;
};

/** Price chart from the stored closes only. Long histories are thinned by keeping real points (the last of each bucket), never by
 *  averaging or interpolating; a stale end is stated, and an unavailable history gives no chart. */
export function priceChartModel(history: NonNullable<GlobalAnalysis['marketViews']>['priceHistory'] | undefined, maxColumns = 120): PriceChartModel | null {
  if (!history || history.status !== 'AVAILABLE' || !Array.isArray(history.points)) return null;
  const pts = history.points.filter((p) => p && typeof p.date === 'string' && finite(p.close) && p.close > 0);
  if (pts.length < 2) return null;
  const n = Math.max(2, Math.floor(maxColumns));
  const keep: PricePoint[] = [];
  if (pts.length <= n) keep.push(...pts);
  else {
    for (let i = 0; i < n; i++) keep.push(pts[Math.round(((i + 1) * pts.length) / n) - 1]);
  }
  const closes = keep.map((p) => p.close);
  const min = Math.min(...closes), max = Math.max(...closes);
  const span = max - min || 1;
  const first = keep[0], last = keep[keep.length - 1];
  const notes = [history.note, history.adjustment, history.sourceNote].filter((t): t is string => Boolean(t));
  if (keep.length < pts.length) notes.push(`Thinned from ${pts.length} to ${keep.length} stored points (actual closes kept, none averaged).`);
  return { columns: keep.map((p) => ({ ...p, ratio: (p.close - min) / span })), min, max, first, last,
    changePct: first.close ? ((last.close / first.close) - 1) * 100 : null, currency: history.currency || '', source: history.source || 'stored history', notes, stale: Boolean(history.stale) };
}
