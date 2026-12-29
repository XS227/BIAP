/** Pure helpers for the forecast / what-if screen (no React, no network). Tested in tests/smb-forecast.test.mjs. Values come from the server unchanged; nothing is re-computed here. */

export type FcPoint = { period: string; base: number; low: number; high: number };
export type FcSeries = { id: string; label: string; status: 'available' | 'withheld'; reason?: string; method?: string | null; methodLabel?: string; months?: number; reliability?: 'indicative' | 'moderate' | 'good' | null;
  history?: { period: string; value: number }[]; points: FcPoint[]; scenarios: { best: { period: string; value: number }[]; base: { period: string; value: number }[]; worst: { period: string; value: number }[] };
  backtest?: { origins: number; n: number; mape: number | null; wape: number; naiveWape: number | null; intervalCoverage: number } | null; assumptions: string[]; limitations: string[]; intervalNote?: string;
  projectedClosingCash?: { points: { period: string; value: number }[]; note: string } };
export type FcResponse = { horizon: number; label: string; sample?: boolean; currency?: string | null; series: Record<string, FcSeries>; breakEven: Record<string, any>; sensitivity: { driver: string; deltaPct: number; effect: number | null; unit: string; metric?: string; basis?: string; note?: string }[]; notes: string[] };

export const HORIZONS: (3 | 6 | 12)[] = [3, 6, 12];
export const SERIES_ORDER = ['revenue', 'costs', 'profit', 'cashflow', 'customers'] as const;
export const FORECAST_LABEL = 'Simulation / forecast – not actual data';
export const RELIABILITY_LABEL: Record<string, string> = { indicative: 'Indicative only', moderate: 'Moderate reliability', good: 'Good reliability' };
export const RELIABILITY_COLOR: Record<string, string> = { indicative: '#d97706', moderate: '#2563eb', good: '#16a34a' };
export const WITHHELD_COLOR = '#64748b';

const group = (v: number, d: number) => v.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d }).replace(/,/g, '\u00a0');

/** One number as shown: customers as counts with at most one decimal, money with the currency code. */
export function fmtValue(v: number | null | undefined, sid: string, currency?: string | null): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—';
  if (sid === 'customers') return group(v, Number.isInteger(v) ? 0 : 1);
  return `${group(v, Math.abs(v) < 100 && !Number.isInteger(v) ? 2 : 0)}${currency ? `\u00a0${currency}` : ''}`;
}

export function badge(s: FcSeries): { label: string; color: string } {
  if (s.status !== 'available' || !s.reliability) return { label: 'Withheld', color: WITHHELD_COLOR };
  return { label: RELIABILITY_LABEL[s.reliability] || s.reliability, color: RELIABILITY_COLOR[s.reliability] || WITHHELD_COLOR };
}

/** Plain-language withheld reason: the server's reason, with what to do about it. */
export function withheldText(s: FcSeries): string {
  const why = s.reason || 'No reason given.';
  if (/no monthly cash data/i.test(why)) return `${why} Enter monthly figures in the Cash flow module to get a cash-flow forecast.`;
  if (/at least 6|fewer than 3/i.test(why)) return `${why} Add more months of data; a forecast is never made from very little history.`;
  if (/not consecutive|more than once|not a month|rows without a period/i.test(why)) return `${why} Fix the months in the data and save again.`;
  return why;
}

export type ChartRow = { period: string; kind: 'history' | 'forecast'; value?: number; low?: number; high?: number };
/** History (last ``keep`` months) followed by the forecast points with their interval. */
export function chartRows(s: FcSeries, keep = 12): ChartRow[] {
  if (s.status !== 'available') return [];
  const h = (s.history || []).slice(-keep).map((p): ChartRow => ({ period: p.period, kind: 'history', value: p.value }));
  return [...h, ...s.points.map((p): ChartRow => ({ period: p.period, kind: 'forecast', value: p.base, low: p.low, high: p.high }))];
}

/** Axis range covering every value and band end, never below zero for counts and money that cannot be negative; null when there is nothing to draw. */
export function axisRange(rows: ChartRow[]): { min: number; max: number } | null {
  const v = rows.flatMap((r) => [r.value, r.low, r.high]).filter((x): x is number => typeof x === 'number');
  if (!v.length) return null;
  let min = Math.min(...v), max = Math.max(...v);
  if (min === max) { min -= 1; max += 1; }
  const pad = (max - min) * 0.05;
  return { min: min >= 0 && min - pad < 0 ? 0 : min - pad, max: max + pad };
}

/** Best / base / worst per month; best and worst are the interval ends (for costs the lower end is best). */
export function scenarioRows(s: FcSeries, currency?: string | null): { period: string; best: string; base: string; worst: string }[] {
  if (s.status !== 'available') return [];
  return s.scenarios.base.map((b, i) => ({ period: b.period, best: fmtValue(s.scenarios.best[i]?.value, s.id, currency), base: fmtValue(b.value, s.id, currency), worst: fmtValue(s.scenarios.worst[i]?.value, s.id, currency) }));
}

export function intervalText(p: FcPoint, sid: string, currency?: string | null): string {
  return `${fmtValue(p.base, sid, currency)} (range ${fmtValue(p.low, sid, currency)} to ${fmtValue(p.high, sid, currency)}; not a confidence level)`;
}

export function backtestText(s: FcSeries): string {
  const b = s.backtest;
  if (!b) return 'No backtest.';
  const naive = b.naiveWape === null ? 'n/a' : `${b.naiveWape} %`;
  return `Backtest: ${b.n} past forecasts over ${b.origins} origins; weighted error ${b.wape} % against ${naive} for the naive benchmark; ${Math.round(b.intervalCoverage * 100)} % of past outcomes fell inside the range.`;
}

export function breakEvenLines(be: Record<string, any> | null | undefined, currency?: string | null): string[] {
  if (!be) return [];
  if (be.unavailable) return [`Break-even is unavailable: ${be.reason || 'inputs are missing'}`];
  const m = (v: number | null | undefined) => fmtValue(v, 'money', currency);
  const out = [`Break-even volume: ${group(be.breakEvenUnits, 1)} units per month (${m(be.breakEvenRevenue)} revenue per month).`,
    `Price ${m(be.price)}, unit cost ${m(be.unitCost)}, contribution per unit ${m(be.contributionPerUnit)}, fixed costs ${m(be.fixedCosts)} per month (${be.fixedCostsBasis}: ${be.fixedCostsSource}).`];
  if (typeof be.marginOfSafetyPct === 'number') out.push(`Margin of safety against ${be.currentRevenueNote || 'current revenue'}: ${be.marginOfSafetyPct} %.`);
  return [...out, ...(be.limitations || [])];
}

export function sensitivityLine(r: FcResponse['sensitivity'][number]): string {
  const d = `${r.deltaPct > 0 ? '+' : ''}${r.deltaPct} % ${r.driver}`;
  if (r.effect === null || r.effect === undefined) return `${d}: not available – ${r.note || 'input missing'}`;
  return `${d}: ${r.effect > 0 ? '+' : ''}${group(r.effect, 0)} ${r.unit} ${r.metric || 'profit'}`;
}
