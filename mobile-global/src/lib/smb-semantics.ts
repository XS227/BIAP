import type { Direction, InsightRow, MgmtChart, ChartSpec, Series, Unit } from './smb-charts-data.ts';
import { fx } from './smb-round.ts';

/** Pure helpers for Charts v2: axis scales, change labels (pp vs relative %), contextual cost/revenue direction, chart de-duplication, mixed-unit splitting, legend flags and cohort statistics.
 *  Nothing here invents values: every number is derived from the numbers it is given. */
const num = (v: unknown): number | null => { if (v === null || v === undefined || v === '') return null; const n = Number(v); return Number.isFinite(n) ? n : null; };
const round = (v: number, d = 10) => Math.round(v * 10 ** d) / 10 ** d;

// ------------------------------------------------------------------ axis scales
/** A "nice" tick step (1, 2, 2.5, 5 x 10^n) giving about `target` intervals over `span`. */
export function niceStep(span: number, target = 4): number {
  if (!(span > 0) || !Number.isFinite(span)) return 1;
  const raw = span / target, mag = 10 ** Math.floor(Math.log10(raw)), n = raw / mag;
  return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10) * mag;
}
export type Scale = { lo: number; hi: number; step: number; ticks: number[]; /** a line axis that does not start at zero (the chart says so) */ truncated: boolean; fixed: boolean };
const mkTicks = (lo: number, hi: number, step: number): number[] => { const t: number[] = []; for (let v = lo; v <= hi + step * 1e-9 && t.length < 12; v += step) t.push(round(v)); return t; };
/** Bars ALWAYS start at zero (a truncated baseline would exaggerate differences). Lines may zoom in on their values but then `truncated` is set so the chart can say so. A fixed axis (retention 0–100 %) is used as given. */
export function axisScale(values: number[], kind: 'bars' | 'line', opts: { axis?: { min: number; max: number }; ref?: number } = {}): Scale {
  if (opts.axis && opts.axis.max > opts.axis.min) { const step = niceStep(opts.axis.max - opts.axis.min, 4); return { lo: opts.axis.min, hi: opts.axis.max, step, ticks: mkTicks(opts.axis.min, opts.axis.max, step), truncated: false, fixed: true }; }
  const vs = [...values]; if (opts.ref !== undefined && Number.isFinite(opts.ref)) vs.push(opts.ref);
  if (!vs.length) return { lo: 0, hi: 1, step: 0.25, ticks: [0, 0.25, 0.5, 0.75, 1], truncated: false, fixed: false };
  const mn = Math.min(...vs), mx = Math.max(...vs);
  let lo: number, hi: number;
  if (kind === 'bars') { lo = Math.min(0, mn); hi = Math.max(0, mx); if (hi === lo) hi = lo + 1; }
  else { const pad = (mx - mn || Math.abs(mx) * 0.1 || 1) * 0.15; lo = mn - pad; hi = mx + pad; if (mn >= 0 && lo < 0) lo = 0; }
  const step = niceStep(hi - lo, 4);
  lo = round(Math.floor(lo / step + 1e-9) * step); hi = round(Math.ceil(hi / step - 1e-9) * step);
  if (hi === lo) hi = lo + step;
  return { lo, hi, step, ticks: mkTicks(lo, hi, step), truncated: kind === 'line' && lo > 0, fixed: false };
}

// ------------------------------------------------------------------ change labels
export const isRate = (unit: string | null | undefined): boolean => { const u = String(unit ?? '').toLowerCase(); return u === 'pct' || u === '%' || u === 'percent' || u === 'pp'; };
const sgn = (v: number) => (v > 0 ? '+' : v < 0 ? '−' : '');
const f1 = (v: number) => fx(Math.abs(v), 1).replace('.', ',');
/** A change between two values. For rates (shares in %) the absolute difference is in percentage points ("pp"); for everything else it is the relative change in %. Never mixes the two. */
export function changeLabel(unit: string | null | undefined, prev: number | null | undefined, cur: number | null | undefined): { kind: 'pp' | 'rel' | 'none'; value: number | null; text: string; relative: number | null } {
  const p = num(prev), c = num(cur);
  if (p === null || c === null) return { kind: 'none', value: null, text: '—', relative: null };
  if (isRate(unit)) { const d = round(c - p, 6); return { kind: 'pp', value: d, text: `${sgn(round(d, 1))}${f1(d)} pp`, relative: p !== 0 ? ((c - p) / Math.abs(p)) * 100 : null }; }
  if (p === 0) return { kind: 'none', value: null, text: '—', relative: null };
  const r = ((c - p) / Math.abs(p)) * 100; return { kind: 'rel', value: r, text: `${sgn(round(r, 1))}${f1(r)} %`, relative: r };
}

// ------------------------------------------------------------------ contextual direction (cost growth vs revenue growth)
export type ContextRow = InsightRow & { note?: string };
const isRevenue = (l: string) => /^(total\s+)?(revenue|sales|turnover)$/i.test(l.trim());
const isCosts = (l: string) => /^(total\s+)?(costs?|expenses|operating costs?|entered costs?)$/i.test(l.trim());
const isMarginResult = (l: string) => /revenue minus|profit$|^profit/i.test(l.trim());
const pctOf = (r: InsightRow): number | null => num(r.changePct) ?? (num(r.previous) !== null && num(r.current) !== null && num(r.previous) !== 0 ? (((num(r.current) as number) - (num(r.previous) as number)) / Math.abs(num(r.previous) as number)) * 100 : null);
/** Costs rising is not automatically bad: when revenue grew and costs grew SLOWER, the cost row is neutral (not red) and carries an explanatory note. Costs growing faster than revenue (or revenue falling while costs rise) stay worse. */
export function contextualDirections(rows: InsightRow[]): ContextRow[] {
  const rev = rows.find((r) => isRevenue(r.label)), cost = rows.find((r) => isCosts(r.label));
  const rg = rev ? pctOf(rev) : null, cg = cost ? pctOf(cost) : null;
  return rows.map((r) => {
    if (r !== cost || rg === null || cg === null) return { ...r };
    if (cg > 0 && rg > 0 && cg < rg) return { ...r, direction: 'neutral' as Direction, note: `Costs grew ${changeLabel('num', 1, 1 + cg / 100).text} while revenue grew ${changeLabel('num', 1, 1 + rg / 100).text}: costs grew more slowly than revenue, which can mean better operating efficiency (the costs entered may be incomplete).` };
    if (cg > 0 && rg > 0 && cg >= rg) return { ...r, direction: 'worse' as Direction, note: `Costs grew as fast as or faster than revenue (${changeLabel('num', 1, 1 + cg / 100).text} vs ${changeLabel('num', 1, 1 + rg / 100).text}).` };
    return { ...r };
  });
}
/** One calculated sentence comparing revenue, costs and revenue-minus-costs growth. Null when the rows do not carry the three figures. */
export function efficiencyStatement(rows: InsightRow[]): string | null {
  const rev = rows.find((r) => isRevenue(r.label)), cost = rows.find((r) => isCosts(r.label)), res = rows.find((r) => isMarginResult(r.label) && /revenue minus/i.test(r.label));
  const rg = rev ? pctOf(rev) : null, cg = cost ? pctOf(cost) : null, pg = res ? pctOf(res) : null;
  if (rg === null || cg === null) return null;
  const w = (x: number) => (x > 0 ? 'increased' : x < 0 ? 'decreased' : 'was unchanged');
  const a = (x: number) => (x === 0 ? '' : ` ${f1(x)} %`);
  let s = `Revenue ${w(rg)}${a(rg)}, costs ${w(cg)}${a(cg)}`;
  if (pg !== null) s += `, and revenue minus entered costs ${w(pg)}${a(pg)}`;
  s += '.';
  if (rg > 0 && cg >= 0 && cg < rg) s += ' Cost growth below revenue growth can represent improved operating efficiency; the costs entered may be incomplete.';
  else if (cg > rg && cg > 0) s += ' Costs grew faster than revenue.';
  return s;
}

// ------------------------------------------------------------------ de-duplication
const normTitle = (t: string) => t.toLowerCase().replace(/\(.*?\)/g, '').replace(/[^a-z0-9]+/g, ' ').trim();
const r4 = (v: number) => (Math.round(v * 1e4) / 1e4).toFixed(4);
function valueSig(c: MgmtChart): string | null {
  if (c.kind === 'bars' || c.kind === 'line') { const v = c.series.flatMap((s) => s.values).filter((x): x is number => x !== null).map(r4).sort(); return v.length >= 2 ? `${c.unit}|${v.join(',')}` : null; }
  if (c.kind === 'hbars') { const v = c.values.filter((x): x is number => x !== null).map(r4).sort(); return v.length >= 2 ? `${c.unit}|${v.join(',')}` : null; }
  if (c.kind === 'heat') { const v = c.values.flat().filter((x): x is number => x !== null).map(r4).join(','); return v ? `heat|${v}` : null; }
  if (c.kind === 'funnel') return `funnel|${c.values.join(',')}`;
  if (c.kind === 'gauge') return `gauge|${r4(c.value)}|${c.title}`;
  if (c.kind === 'table') return `table|${c.rows.map((r) => r.join('|')).join('/')}`;
  if (c.kind === 'riskheat') return `risk|${c.cells.flat().map((x) => x.text).join('/')}`;
  return null;
}
/** Removes charts that show the same thing twice: same id, the same title+kind+unit, or exactly the same set of plotted values in the same unit (e.g. the customer trend repeated). Cards: a card with the same label, value and period is shown once. Order is kept; the first one wins. */
export function dedupCharts<T extends MgmtChart>(charts: T[]): T[] {
  const ids = new Set<string>(), titles = new Set<string>(), sigs = new Set<string>(), cardKeys = new Set<string>(); const out: T[] = [];
  for (const c of charts) {
    if (ids.has(c.id)) continue;
    if (c.kind === 'cards') {
      const cards = c.cards.filter((k) => { const key = `${k.label}|${k.value}|${k.unit}|${k.period ?? ''}`; if (cardKeys.has(key)) return false; cardKeys.add(key); return true; });
      if (!cards.length) continue; ids.add(c.id); out.push(cards.length === c.cards.length ? c : { ...c, cards }); continue;
    }
    const tk = `${c.kind}|${normTitle(c.title)}|${(c as { unit?: string }).unit ?? ''}`; const sig = valueSig(c);
    if (titles.has(tk) || (sig !== null && sigs.has(sig))) continue;
    ids.add(c.id); titles.add(tk); if (sig !== null) sigs.add(sig); out.push(c);
  }
  return out;
}

// ------------------------------------------------------------------ one unit per axis
/** A chart whose series carry different units is split into one chart (panel) per unit; a chart without per-series units is returned unchanged. */
export function splitMixedUnits(c: ChartSpec): ChartSpec[] {
  if ((c.kind !== 'bars' && c.kind !== 'line')) return [c];
  const units = [...new Set(c.series.map((s) => s.unit ?? c.unit))];
  if (units.length <= 1) return [c];
  return units.map((u) => ({ ...c, id: `${c.id}-${u}`, title: `${c.title} (${u === 'pct' ? '%' : u === 'money' ? 'amounts' : u === 'x' ? 'ratio ×' : u === 'pp' ? 'pp' : 'counts'})`, unit: u, series: c.series.filter((s) => (s.unit ?? c.unit) === u).map((s) => ({ ...s, unit: undefined })) }));
}

// ------------------------------------------------------------------ legend flags
export type LegendFlag = 'Estimated' | 'Missing – not zero';
/** Which special markings a chart needs in its legend: estimated series are dashed/hatched; a missing value (null) is never drawn as zero but marked. */
export function legendFlags(c: MgmtChart): LegendFlag[] {
  const out: LegendFlag[] = [];
  if (c.kind === 'bars' || c.kind === 'line') {
    if (c.series.some((s) => s.estimated)) out.push('Estimated');
    const n = c.labels.length;
    const hasMissing = c.series.some((s) => { const first = s.values.findIndex((v) => v !== null && v !== undefined), last = s.values.length - 1 - [...s.values].reverse().findIndex((v) => v !== null && v !== undefined); return first >= 0 && s.values.slice(first, Math.max(first, last) + 1).some((v) => v === null || v === undefined); }) || (c.kind === 'bars' && c.series.length === 1 && c.series[0].values.length === n && c.series[0].values.some((v) => v === null) && c.series[0].values.some((v) => v !== null));
    if (hasMissing) out.push('Missing – not zero');
  } else if (c.kind === 'hbars') { if (c.values.some((v) => v === null) && c.values.some((v) => v !== null)) out.push('Missing – not zero'); }
  else if (c.kind === 'heat') { if (c.values.flat().some((v) => v === null)) out.push('Missing – not zero'); }
  else if (c.kind === 'riskheat') { if (c.cells.flat().some((x) => x.severity === 'na')) out.push('Missing – not zero'); }
  return out;
}

// ------------------------------------------------------------------ cohort statistics
export type CohortIn = { cohort: string; size: number | null; retentionPct: Record<string, number | null | undefined> };
export type CohortRow = { offset: number; eligible: number; weighted: number | null; unweighted: number | null; churn: number | null; ppChange: number | null; relChange: number | null; comparable: boolean };
/** Retention by period since the cohort start. A cohort is ELIGIBLE for a period only when that period has been observed; a missing observation is never zero. Weighted = by cohort size, unweighted = plain mean of the cohorts.
 *  The change versus the previous period is in percentage points (pp) and, separately, relative; it is flagged not comparable when a different number of cohorts is eligible. */
export function cohortStats(cohorts: CohortIn[]): { rows: CohortRow[]; totalCohorts: number } {
  const offs = [...new Set(cohorts.flatMap((c) => Object.keys(c.retentionPct || {}).map(Number)))].filter(Number.isFinite).sort((a, b) => a - b);
  const rows: CohortRow[] = [];
  for (const o of offs) {
    const el = cohorts.map((c) => ({ size: num(c.size), r: num((c.retentionPct || {})[String(o)]) })).filter((x): x is { size: number | null; r: number } => x.r !== null);
    const sized = el.filter((x) => x.size !== null && (x.size as number) > 0) as { size: number; r: number }[];
    const weighted = sized.length ? sized.reduce((a, x) => a + x.size * x.r, 0) / sized.reduce((a, x) => a + x.size, 0) : null;
    const unweighted = el.length ? el.reduce((a, x) => a + x.r, 0) / el.length : null;
    const prev = rows[rows.length - 1];
    const ch = prev && weighted !== null && prev.weighted !== null ? changeLabel('pct', prev.weighted, weighted) : null;
    rows.push({ offset: o, eligible: el.length, weighted, unweighted, churn: weighted === null ? null : 100 - weighted, ppChange: ch ? ch.value : null, relChange: ch ? ch.relative : null, comparable: !prev || prev.eligible === el.length });
  }
  return { rows, totalCohorts: cohorts.length };
}
/** Retention rows from the server's cohort engine (modules.behavior -> ``analysis``): the same numbers the Excel export and the insights use, so the app does not
 *  re-derive them. Changes are like-for-like (only cohorts observed in both periods), in percentage points. */
export function serverCohortStats(analysis: any): { rows: CohortRow[]; totalCohorts: number } | null {
  const ps = Array.isArray(analysis?.periods) ? analysis.periods : null;
  if (!ps) return null;
  const ch = new Map<number, any>((Array.isArray(analysis.periodChanges) ? analysis.periodChanges : []).map((c: any) => [Number(c.toOffset), c]));
  const rows: CohortRow[] = ps.map((p: any) => {
    const c = ch.get(Number(p.offset));
    const w = num(p.weightedAvgPct);
    return { offset: Number(p.offset), eligible: Number(p.eligibleCohorts) || 0, weighted: w, unweighted: num(p.unweightedAvgPct), churn: w === null ? null : 100 - w,
      ppChange: c ? num(c.weighted?.pp) : null, relChange: c ? num(c.weighted?.relPct) : null, comparable: true };
  });
  return { rows, totalCohorts: Array.isArray(analysis.cohorts) ? analysis.cohorts.length : 0 };
}
export type { Series, Unit };
