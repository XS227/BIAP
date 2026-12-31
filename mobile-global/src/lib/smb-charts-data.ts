/** Pure chart descriptions built from the user's SAVED rows and the server's calculation result. No numbers are invented here:
 *  every value is read from `rows` (what the user saved) or `result` (what the server calculated from them). */
import { changeLabel, cohortStats, contextualDirections, dedupCharts, isRate, serverCohortStats } from './smb-semantics.ts';
import { fx, roundHalfUp } from './smb-round.ts';
export type Unit = 'money' | 'pct' | 'num' | 'x' | 'pp';
export type Series = { name: string; color: string; values: (number | null)[]; /** drawn dashed / hatched: the values are estimates (forecast, assumption), not calculated from saved data */ estimated?: boolean; /** only used by splitMixedUnits: a series with its own unit */ unit?: Unit };
export type RiskCell = { severity: 'high' | 'medium' | 'low' | 'none' | 'na'; text: string };
export type RiskHeatSpec = { kind: 'riskheat'; id: string; title: string; rowLabels: string[]; colLabels: string[]; cells: RiskCell[][]; note?: string };
export type TableSpec = { kind: 'table'; id: string; title: string; columns: string[]; rows: string[][]; note?: string };
export type ChartSpec =
  | RiskHeatSpec
  | TableSpec
  | { kind: 'bars'; id: string; title: string; unit: Unit; currency?: string; labels: string[]; series: Series[]; refLine?: { value: number; label: string }; axis?: { min: number; max: number }; note?: string }
  | { kind: 'line'; id: string; title: string; unit: Unit; currency?: string; labels: string[]; series: Series[]; refLine?: { value: number; label: string }; axis?: { min: number; max: number }; note?: string }
  | { kind: 'hbars'; id: string; title: string; unit: Unit; currency?: string; labels: string[]; values: (number | null)[]; colors?: string[]; ref?: { value: number; label: string }; note?: string }
  | { kind: 'gauge'; id: string; title: string; value: number; min: number; max: number; zones: { from: number; to: number; color: string; label: string }[]; caption: string }
  | { kind: 'heat'; id: string; title: string; rowLabels: string[]; colLabels: string[]; values: (number | null)[][]; note?: string }
  | { kind: 'funnel'; id: string; title: string; labels: string[]; values: number[]; notes: string[]; missing?: boolean[] };

export const PALETTE = ['#2563eb', '#f59e0b', '#16a34a', '#dc2626', '#7c3aed', '#0ea5e9'];
type Row = Record<string, any>;
const num = (v: unknown): number | null => { if (v === null || v === undefined || v === '') return null; const n = Number(v); return Number.isFinite(n) ? n : null; };
const sorted = (rows: Row[], key: string) => [...rows].sort((a, b) => String(a[key]).localeCompare(String(b[key]), undefined, { numeric: true }));
const ok = (values: (number | null)[]) => values.some((v) => v !== null);

/** Compact label for axes ("1.2M", "340k"); full grouped number for read-outs. */
export function compact(v: number): string {
  const a = Math.abs(v);
  if (a >= 1e9) return `${fx(v / 1e9, 1)}B`;
  if (a >= 1e6) return `${fx(v / 1e6, a >= 1e7 ? 0 : 1)}M`;
  if (a >= 1e4) return `${Math.round(v / 1e3)}k`;
  if (a >= 1e3) return `${fx(v / 1e3, 1)}k`;
  return String(roundHalfUp(v, 2));
}
export function groupDigits(n: number, decimals = 0): string {
  const f = fx(Math.abs(n), decimals); const [i, d] = f.split('.');
  return `${n < 0 ? '−' : ''}${i.replace(/\B(?=(\d{3})+(?!\d))/g, '\u00a0')}${d ? `,${d}` : ''}`;
}
export function formatValue(v: number | null | undefined, unit: Unit, currency?: string, short = false): string {
  if (v === null || v === undefined || Number.isNaN(v)) return 'N/A';
  if (unit === 'pct') return `${groupDigits(v, 1)} %`;
  if (unit === 'pp') return `${v > 0 ? '+' : ''}${groupDigits(v, 1)} pp`;
  if (unit === 'x') return `${groupDigits(v, 2)}×`;
  if (unit === 'money') return `${short ? compact(v) : groupDigits(v)}${currency ? `\u00a0${currency}` : ''}`;
  return short ? compact(v) : groupDigits(v, Math.abs(v) < 100 && !Number.isInteger(v) ? 2 : 0);
}

const field = (name: string) => name.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());
/** Readable text for a column name (used instead of raw names like "current_assets"). */
export function fieldLabel(name: string, spec?: { columns?: { name: string; label?: string }[] }): string {
  return spec?.columns?.find((c) => c.name === name)?.label || field(name);
}

export function chartsFor(moduleId: string, result: Row, rows: Row[], ctx?: ChartContext): ChartSpec[] {
  const out: ChartSpec[] = [];
  const cur = String(rows.find((r) => r.currency)?.currency || '') || undefined;
  if (!result || result.available === false) return out;
  if (moduleId === 'kpi') {
    const rs = sorted(rows, 'period'); const labels = rs.map((r) => String(r.period));
    const rev = rs.map((r) => num(r.revenue)), cost = rs.map((r) => num(r.costs));
    const profit = rev.map((v, i) => (v !== null && cost[i] !== null ? v - (cost[i] as number) : null));
    if (ok(rev)) out.push({ kind: 'bars', id: 'kpi-rcp', title: 'Revenue, costs and profit', unit: 'money', currency: cur, labels, series: [{ name: 'Revenue', color: PALETTE[0], values: rev }, { name: 'Costs', color: PALETTE[1], values: cost }, { name: 'Profit', color: PALETTE[2], values: profit }] });
    const ps: Row[] = result.periods || [];
    const pl = ps.map((p) => String(p.period));
    if (ps.some((p) => p.growthPct !== null && p.growthPct !== undefined)) out.push({ kind: 'line', id: 'kpi-growth', title: 'Revenue growth', unit: 'pct', labels: pl, series: [{ name: 'Growth vs previous period', color: PALETTE[0], values: ps.map((p) => num(p.growthPct)) }] });
    if (ps.some((p) => p.marginPct !== null && p.marginPct !== undefined)) out.push({ kind: 'line', id: 'kpi-margin', title: 'Profit margin', unit: 'pct', labels: pl, series: [{ name: 'Margin', color: PALETTE[2], values: ps.map((p) => num(p.marginPct)) }] });
    if (ps.some((p) => p.targetAttainmentPct !== null && p.targetAttainmentPct !== undefined)) out.push({ kind: 'bars', id: 'kpi-target', title: 'Target attainment', unit: 'pct', labels: pl, series: [{ name: 'Revenue vs target', color: PALETTE[4], values: ps.map((p) => num(p.targetAttainmentPct)) }], refLine: { value: 100, label: 'Target' } });
    const cust = rs.map((r) => num(r.customers));
    if (ok(cust)) out.push({ kind: 'line', id: 'kpi-cust', title: 'Customer trend', unit: 'num', labels, series: [{ name: 'Customers', color: PALETTE[5], values: cust }] });
    const rpc = ps.map((p) => num(p.revenuePerCustomer));
    if (ok(rpc)) out.push({ kind: 'line', id: 'kpi-rpc', title: 'Revenue per customer', unit: 'money', currency: cur, labels: pl, series: [{ name: 'Revenue per customer', color: PALETTE[1], values: rpc }] });
  }
  if (moduleId === 'kpi') {
    const rs = sorted(rows, 'period'); const labels = rs.map((r) => String(r.period));
    const rev = rs.map((r) => num(r.revenue)), cost = rs.map((r) => num(r.costs));
    const profit = rev.map((v, i) => (v !== null && cost[i] !== null ? v - (cost[i] as number) : null));
    if (ok(rev) && ok(cost)) out.push({ kind: 'line', id: 'kpi-trend', title: 'Revenue and cost trend', unit: 'money', currency: cur, labels, series: [{ name: 'Revenue', color: PALETTE[0], values: rev }, { name: 'Costs', color: PALETTE[1], values: cost }] });
    if (ok(profit)) out.push({ kind: 'bars', id: 'kpi-profit', title: 'Profitability (revenue minus costs)', unit: 'money', currency: cur, labels, series: [{ name: 'Profit', color: PALETTE[2], values: profit }], note: 'Calculated from the saved revenue and costs; a negative bar is a loss.' });
    const tg = rs.map((r) => num(r.target_revenue));
    if (ok(tg) && ok(rev)) out.push({ kind: 'bars', id: 'kpi-target-actual', title: 'Revenue: target and actual', unit: 'money', currency: cur, labels, series: [{ name: 'Actual', color: PALETTE[0], values: rev }, { name: 'Target', color: PALETTE[4], values: tg }] });
    if (rs.length >= 2) {
      const a = rs[rs.length - 2], b = rs[rs.length - 1];
      const m = (k: string) => [num(a[k]), num(b[k])];
      const pr = (r: Row) => (num(r.revenue) !== null && num(r.costs) !== null ? (num(r.revenue) as number) - (num(r.costs) as number) : null);
      const items: { label: string; metric: string; prev: number | null; cur: number | null }[] = [
        { label: 'Revenue', metric: 'revenue', prev: m('revenue')[0], cur: m('revenue')[1] }, { label: 'Costs', metric: 'costs', prev: m('costs')[0], cur: m('costs')[1] }, { label: 'Profit', metric: 'profit', prev: pr(a), cur: pr(b) }];
      const ch = changeBars(`Change ${String(a.period)} to ${String(b.period)} (green = better, red = worse)`, 'kpi-changes', items.map((x) => ({ label: x.label, metric: x.metric, previous: x.prev, current: x.cur })));
      if (ch) out.push(ch);
      if (items.every((x) => x.prev !== null && x.cur !== null)) out.push({ kind: 'bars', id: 'kpi-period-compare', title: `Period comparison: ${String(a.period)} vs ${String(b.period)}`, unit: 'money', currency: cur, labels: items.map((x) => x.label),
        series: [{ name: String(a.period), color: PALETTE[5], values: items.map((x) => x.prev) }, { name: String(b.period), color: PALETTE[0], values: items.map((x) => x.cur) }] });
    }
  }
  if (moduleId === 'risk') {
    const ys: Row[] = [...(result.years || [])].sort((a, b) => String(a.period).localeCompare(String(b.period)));
    const latest = ys[ys.length - 1];
    const z = latest?.altman;
    if (z?.available && typeof z.value === 'number') {
      const lo = z.thresholds?.distressBelow ?? 1.1, hi = z.thresholds?.safeAbove ?? 2.6;
      const max = Math.max(hi + 2, Math.ceil(z.value + 0.5)), min = Math.min(0, Math.floor(z.value - 0.5));
      out.push({ kind: 'gauge', id: 'risk-gauge', title: `Altman Z″ risk gauge (${latest.period})`, value: z.value, min, max,
        zones: [{ from: min, to: lo, color: '#dc2626', label: 'Distress' }, { from: lo, to: hi, color: '#d97706', label: 'Grey zone' }, { from: hi, to: max, color: '#16a34a', label: 'Safe zone' }],
        caption: `Z″ = ${fx(z.value, 2)} · distress zone below ${lo}, safe zone above ${hi}. Screening signal, not a guarantee: the safe zone does not rule out bankruptcy.` });
    }
    const labels = ys.map((y) => String(y.period)); const rs = sorted(rows, 'period');
    const zs = ys.map((y) => (y.altman?.available ? num(y.altman.value) : null));
    if (ys.length > 1 && ok(zs)) out.push({ kind: 'bars', id: 'risk-zyear', title: 'Altman Z″ by year', unit: 'num', labels, series: [{ name: 'Z″', color: PALETTE[4], values: zs }], refLine: { value: z?.thresholds?.safeAbove ?? 2.6, label: 'Safe-zone threshold' }, note: 'Screening signal, not a guarantee.' });
    const get = (k: string) => rs.map((r) => num(r[k]));
    const hist: Series[] = ([['revenue', 'Revenue', 0], ['gross_profit', 'Gross profit', 5], ['operating_income', 'Operating income', 1], ['net_income', 'Net income', 2]] as [string, string, number][])
      .map(([k, n, c]) => ({ name: n, color: PALETTE[c], values: get(k) })).filter((s) => ok(s.values));
    if (hist.length) out.push({ kind: 'bars', id: 'risk-hist', title: 'Historical financial performance', unit: 'money', currency: cur, labels: rs.map((r) => String(r.period)), series: hist });
    const bs: Series[] = ([['total_assets', 'Assets', 0], ['total_liabilities', 'Liabilities', 3], ['total_equity', 'Equity', 2]] as [string, string, number][])
      .map(([k, n, c]) => ({ name: n, color: PALETTE[c], values: get(k) })).filter((s) => ok(s.values));
    if (bs.length) out.push({ kind: 'bars', id: 'risk-bs', title: 'Assets, liabilities and equity', unit: 'money', currency: cur, labels: rs.map((r) => String(r.period)), series: bs });
    const ratioIds = (ids: string[]) => ids.map((id) => ({ id, series: ys.map((y) => { const r = (y.ratios || []).find((x: Row) => x.id === id); return r?.available ? num(r.value) : null; }), meta: (latest?.ratios || []).find((x: Row) => x.id === id) })).filter((x) => ok(x.series));
    const group = (id: string, title: string, ids: string[], unit: Unit, scale: number, refLine?: { value: number; label: string }) => {
      const rr = ratioIds(ids); if (!rr.length) return;
      out.push({ kind: 'line', id, title, unit, labels, series: rr.map((x, i) => ({ name: x.meta?.name?.en || x.id, color: PALETTE[i % PALETTE.length], values: x.series.map((v) => (v === null ? null : v * scale)) })), refLine });
    };
    group('risk-liq', 'Liquidity ratios', ['current_ratio', 'quick_ratio', 'cash_ratio'], 'x', 1, { value: 1, label: 'Ratio 1.0×: short-term assets cover short-term liabilities' });
    group('risk-margins', 'Profit margins', ['gross_margin', 'operating_margin', 'net_margin'], 'pct', 100);
    group('risk-lev', 'Leverage', ['equity_ratio', 'liabilities_to_assets'], 'pct', 100);
    group('risk-cover', 'Coverage', ['interest_coverage', 'ebit_to_debt_service'], 'x', 1);
  }
  if (moduleId === 'campaign') {
    const ch: Row[] = result.channels || []; const labels = ch.map((c) => String(c.channel));
    const rs = rows; const by = (k: string) => labels.map((l) => { const v = rs.filter((r) => String(r.channel) === l).map((r) => num(r[k])).filter((x): x is number => x !== null); return v.length ? v.reduce((a, b) => a + b, 0) : null; });
    out.push({ kind: 'bars', id: 'camp-spend', title: 'Spend vs revenue by channel', unit: 'money', currency: cur, labels, series: [{ name: 'Spend', color: PALETTE[1], values: by('spend') }, { name: 'Revenue', color: PALETTE[0], values: by('revenue') }] });
    const be = breakEvenRoas(ctx, result);
    const ord = ch.map((_, i) => i).sort((a, b) => (num(ch[b].roas) ?? -Infinity) - (num(ch[a].roas) ?? -Infinity));   // best channel first, channels without ROAS last
    out.push({ kind: 'hbars', id: 'camp-roas', title: 'Return on ad spend (ROAS), best channel first', unit: 'x', labels: ord.map((i) => labels[i]), values: ord.map((i) => num(ch[i].roas)),
      colors: ord.map((i) => (be !== null && num(ch[i].roas) !== null ? ((num(ch[i].roas) as number) >= be ? DIR.better : DIR.worse) : DIR.neutral)), ref: be !== null ? { value: be, label: `Break-even ROAS ${be.toFixed(2)}×` } : undefined,
      note: be !== null ? 'Above the break-even line the channel covered its direct costs; ROAS above 1 or above break-even is not a guarantee of profit (other costs are not included).' : 'ROAS is revenue per unit of ad spend. ROAS above 1 is not a guarantee of profit; no break-even ROAS is available for these data.' });
    out.push({ kind: 'hbars', id: 'camp-cpa', title: 'Cost per conversion', unit: 'money', currency: cur, labels, values: ch.map((c) => num(c.cpa)) });
    out.push({ kind: 'hbars', id: 'camp-ctr', title: 'Click-through rate', unit: 'pct', labels, values: ch.map((c) => num(c.ctrPct)) });
    const periods = [...new Set(rs.map((r) => String(r.period)))].sort();
    if (periods.length > 1) out.push({ kind: 'line', id: 'camp-trend', title: 'Revenue per period', unit: 'money', currency: cur, labels: periods, series: labels.map((l, i) => ({ name: l, color: PALETTE[i % PALETTE.length], values: periods.map((p) => { const v = rs.filter((r) => String(r.period) === p && String(r.channel) === l).map((r) => num(r.revenue)).filter((x): x is number => x !== null); return v.length ? v.reduce((a, b) => a + b, 0) : null; }) })) });
  }
  if (moduleId === 'pricing') {
    const ps: Row[] = result.products || []; const labels = ps.map((p) => String(p.product));
    out.push({ kind: 'bars', id: 'price-avg', title: 'Average price, unit cost and unit margin', unit: 'money', currency: cur, labels, series: [{ name: 'Price', color: PALETTE[0], values: ps.map((p) => num(p.averagePrice)) }, { name: 'Unit cost', color: PALETTE[1], values: ps.map((p) => num(p.averageUnitCost)) }, { name: 'Unit margin', color: PALETTE[2], values: ps.map((p) => num(p.unitMargin)) }] });
    out.push({ kind: 'hbars', id: 'price-margin', title: 'Margin per product', unit: 'pct', labels, values: ps.map((p) => num(p.marginPct)) });
    if (ps.some((p) => p.priceVsCompetitorPct !== null && p.priceVsCompetitorPct !== undefined)) out.push({ kind: 'hbars', id: 'price-comp', title: 'Price vs competitor', unit: 'pct', labels, values: ps.map((p) => num(p.priceVsCompetitorPct)), colors: ps.map((p) => ((num(p.priceVsCompetitorPct) || 0) > 0 ? '#d97706' : '#16a34a')), note: 'Negative = cheaper than the competitor.' });
    out.push({ kind: 'hbars', id: 'price-contrib', title: 'Contribution (revenue minus variable cost)', unit: 'money', currency: cur, labels, values: ps.map((p) => num(p.contribution)) });
    const el = ps.filter((p) => num(p.elasticity) !== null);
    if (el.length) out.push({ kind: 'hbars', id: 'price-elast', title: 'Price elasticity', unit: 'num', labels: el.map((p) => String(p.product)), values: el.map((p) => num(p.elasticity)), note: 'Below −1: demand falls faster than the price rises.' });
  }
  if (moduleId === 'unit_economics') {
    const rs = sorted(rows, 'period'); const labels = rs.map((r) => String(r.period));
    out.push({ kind: 'bars', id: 'ue-cust', title: 'Customers: new vs churned', unit: 'num', labels, series: [{ name: 'New', color: PALETTE[2], values: rs.map((r) => num(r.new_customers)) }, { name: 'Churned', color: PALETTE[3], values: rs.map((r) => num(r.churned_customers)) }] });
    out.push({ kind: 'line', id: 'ue-active', title: 'Active customers', unit: 'num', labels, series: [{ name: 'Active', color: PALETTE[0], values: rs.map((r) => num(r.active_customers)) }] });
    const rev = rs.map((r) => num(r.revenue)), mk = rs.map((r) => num(r.marketing_spend));
    if (ok(rev)) out.push({ kind: 'bars', id: 'ue-rev', title: 'Revenue and marketing spend', unit: 'money', currency: cur, labels, series: [{ name: 'Revenue', color: PALETTE[0], values: rev }, { name: 'Marketing', color: PALETTE[1], values: mk }] });
    const ms: Row[] = (result.metrics || []).filter((m: Row) => typeof m.value === 'number' && (m.unit === '%' || m.unit === 'pct'));
    if (ms.length) out.push({ kind: 'hbars', id: 'ue-pct', title: 'Rates', unit: 'pct', labels: ms.map((m) => m.name?.en || m.id), values: ms.map((m) => m.value) });
  }
  if (moduleId === 'journey') {
    const st: Row[] = result.stages || [];
    out.push({ kind: 'funnel', id: 'journey-funnel', title: 'Customer journey funnel', labels: st.map((s) => String(s.stage)), values: st.map((s) => num(s.users) || 0),
      missing: st.map((s) => num(s.users) === null),
      notes: st.map((s, i) => (num(s.users) === null ? 'No data' : i === 0 ? 'Start' : `${s.stepConversionPct ?? 'N/A'} % continue · ${s.dropOffPct ?? 'N/A'} % drop off${s.fromFirstPct != null ? ` · ${s.fromFirstPct} % of first stage` : ''}`)) });
  }
  if (moduleId === 'behavior') {
    const cs: Row[] = result.cohorts || [];
    const offs = [...new Set(cs.flatMap((c) => Object.keys(c.retentionPct || {}).map(Number)))].sort((a, b) => a - b);
    out.push({ kind: 'heat', id: 'beh-heat', title: 'Cohort retention', rowLabels: cs.map((c) => `${c.cohort} (${c.size})`), colLabels: offs.map((o) => `+${o}`), values: cs.map((c) => offs.map((o) => num((c.retentionPct || {})[String(o)]))), note: 'Share of each cohort still active. Empty = not observed yet.' });
    const st = serverCohortStats(result.analysis) ?? cohortStats(cs.map((c) => ({ cohort: String(c.cohort), size: num(c.size), retentionPct: c.retentionPct || {} })));
    const labels = st.rows.map((r) => `+${r.offset}`);
    out.push({ kind: 'line', id: 'beh-curve', title: 'Retention by period: weighted and unweighted average', unit: 'pct', labels, axis: { min: 0, max: 100 },
      series: [{ name: 'Weighted average (by cohort size)', color: PALETTE[0], values: st.rows.map((r) => r.weighted) }, { name: 'Unweighted average (mean of cohorts)', color: PALETTE[1], values: st.rows.map((r) => r.unweighted) }],
      note: 'Fixed 0–100 % axis. Only cohorts that have reached a period count for it; a period that is not yet observed is never treated as zero.' });
    if (st.rows.length) out.push({ kind: 'table', id: 'beh-stats', title: `Retention statistics (${st.totalCohorts} cohorts)`, columns: ['Period', 'Eligible cohorts', 'Weighted', 'Unweighted', 'Change (pp)', 'Churn'],
      rows: st.rows.map((r) => [`+${r.offset}`, `${r.eligible} of ${st.totalCohorts}`, formatValue(r.weighted, 'pct'), formatValue(r.unweighted, 'pct'), r.ppChange === null ? '—' : `${formatValue(r.ppChange, 'pp')}${r.comparable ? '' : ' *'}`, formatValue(r.churn, 'pct')]),
      note: 'Change = weighted retention versus the previous period, in percentage points (pp), like-for-like (only cohorts observed in both periods). * = not like-for-like.' });
  }
  if (moduleId === 'voc') {
    const th: Row[] = [...(result.themes || [])].sort((a, b) => (num(a.scorePct) ?? 0) - (num(b.scorePct) ?? 0));
    out.push({ kind: 'hbars', id: 'voc-score', title: 'Customer feedback score by theme', unit: 'pct', labels: th.map((t) => String(t.theme)), values: th.map((t) => num(t.scorePct)), colors: th.map((t) => ((num(t.scorePct) ?? 0) < 70 ? '#dc2626' : (num(t.scorePct) ?? 0) < 85 ? '#d97706' : '#16a34a')), note: result.lowestTheme ? `Lowest: ${result.lowestTheme}` : undefined });
    out.push({ kind: 'hbars', id: 'voc-n', title: 'Responses per theme', unit: 'num', labels: th.map((t) => String(t.theme)), values: th.map((t) => num(t.responses)) });
  }
  if (moduleId === 'governance') {
    const it: Row[] = result.items || [];
    const cnt = (s: string) => it.filter((x) => x.status === s).length;
    out.push({ kind: 'hbars', id: 'gov-status', title: 'KPI status', unit: 'num', labels: ['On track', 'At risk', 'Off track'], values: [cnt('on_track'), cnt('at_risk'), cnt('off_track')], colors: ['#16a34a', '#d97706', '#dc2626'] });
    const dir = (k: string) => String(rows.find((r) => String(r.kpi_name) === k)?.direction || 'higher').toLowerCase();
    const att = it.map((x) => { const c = num(x.current), t = num(x.target); if (c === null || t === null || t === 0) return null; const lower = dir(String(x.kpi)).startsWith('l'); return lower ? (c === 0 ? 200 : (t / c) * 100) : (c / t) * 100; });
    out.push({ kind: 'hbars', id: 'gov-att', title: 'Progress towards target', unit: 'pct', ref: { value: 100, label: 'Target 100 %' }, labels: it.map((x) => String(x.kpi)), values: att.map((v) => (v === null ? null : Math.round(v * 10) / 10)), colors: it.map((x) => (x.status === 'off_track' ? '#dc2626' : x.status === 'at_risk' ? '#d97706' : '#16a34a')), note: '100 % = target reached (for "lower is better" KPIs the ratio is inverted).' });
  }
  if (ctx?.insight) { const ic = insightCharts(ctx.insight); for (const c of ic) if (!out.some((o) => o.id === c.id)) out.push(c); }
  return out.filter((c) => (c.kind === 'bars' || c.kind === 'line' ? c.series.some((s) => ok(s.values)) : c.kind === 'hbars' ? ok(c.values) : true));
}

/** The advisor's forecast as a line chart: history, the straight-line projection and the range of past variation. Values come only from the advisor result. */
export function forecastChart(fc: Record<string, any> | null | undefined, currency?: string): ChartSpec | null {
  if (!fc || !fc.available || !fc.revenue?.points) return null;
  const hist: { period: string; revenue: number }[] = fc.history || [];
  const pts: { period: string; value: number; low: number; high: number }[] = fc.revenue.points;
  const labels = [...hist.map((h) => h.period), ...pts.map((p) => p.period)];
  const pad = (xs: number[], front: boolean): (number | null)[] => front ? [...xs, ...pts.map(() => null)] : [...hist.map(() => null), ...xs];
  return { kind: 'line', id: 'advisor-forecast', title: 'Monthly revenue: history and straight-line forecast', unit: 'money', currency, labels, note: 'Estimate. The range is the typical deviation of past months around the line, not a confidence level.',
    series: [{ name: 'Revenue (calculated)', color: PALETTE[0], values: pad(hist.map((h) => h.revenue), true) }, { name: 'Forecast (estimate)', color: PALETTE[1], values: pad(pts.map((p) => p.value), false), estimated: true },
      { name: 'Low', color: PALETTE[5], values: pad(pts.map((p) => p.low), false), estimated: true }, { name: 'High', color: PALETTE[5], values: pad(pts.map((p) => p.high), false), estimated: true }] };
}


// ---------------------------------------------------------------------------------------------------------------------------------
// v0.3.33: direction semantics, insights and what-if types, extra charts. Every number is read from the server's results; nothing is estimated here.
export type Direction = 'better' | 'worse' | 'neutral' | 'unknown';
/** Colours mean "better / worse", never "up / down". */
export const DIR = { better: '#16a34a', worse: '#dc2626', neutral: '#64748b', unknown: '#94a3b8' } as const;
export const directionColor = (d: string | null | undefined): string => (d === 'better' ? DIR.better : d === 'worse' ? DIR.worse : d === 'neutral' ? DIR.neutral : DIR.unknown);
export const directionWord = (d: string | null | undefined): string => (d === 'better' ? 'Better' : d === 'worse' ? 'Worse' : d === 'neutral' ? 'Neutral' : 'Unknown');
const RISE_BAD = /cost|expense|churn|cac\b|acquisition cost|debt|liabilit|cpa|cpc|complaint|payback|drop.?off|leverage|overdue/i;
/** True when a rise in this metric is worse (costs, churn, CAC, debt). Used only when the server did not supply a direction. */
export const risesIsWorse = (metric: string): boolean => RISE_BAD.test(String(metric));
export function directionOfChange(metric: string, previous: number | null, current: number | null): Direction {
  if (previous === null || current === null || previous === current) return previous === null || current === null ? 'unknown' : 'neutral';
  const up = current > previous; return risesIsWorse(metric) ? (up ? 'worse' : 'better') : (up ? 'better' : 'worse');
}

export type InsightEvidence = { metric: string; value: number | string | null; unit?: string | null };
export type InsightRow = { label: string; previous: number | null; current: number | null; change: number | null; changePct: number | null; unit?: string | null; direction: Direction };
export type Insight = {
  module: string; available: boolean; reason?: string; sample: boolean; currency: string | null; period: { from?: string | null; to?: string | null; label?: string | null } | null; source: string;
  executiveSummary: string; keyFindings: { text: string; basis: 'calculated' | 'estimated' }[]; positive: { text: string; evidence?: InsightEvidence[] }[];
  risks: { text: string; severity: 'high' | 'medium' | 'low'; evidence?: InsightEvidence[] }[];
  periodComparison: { available: boolean; reason?: string; rows: InsightRow[]; previousLabel?: string; currentLabel?: string };
  actions: { priority: number; text: string; horizon: 'short' | 'long' }[]; missingInformation: { field: string; neededFor: string }[]; improve: { field: string; unlocks: string }[]; limits: string[];
  /** Insights v2 (0.3.36), all optional and parsed defensively by smb-insights-model.ts */
  positiveIndicators?: unknown; riskIndicators?: unknown; earlyWarnings?: unknown; possibleExplanations?: unknown; recommendedActions?: unknown; dataQuality?: unknown; limitations?: unknown; confirmed?: unknown; possible?: unknown;
};
export type ScenarioChanges = { priceChangePct?: number; volumeChangePct?: number; costChangePct?: number; adBudgetChangePct?: number; marginChangePct?: number; cashChange?: number; debtChange?: number };
export type ScenarioResult = {
  simulation: boolean; label: string; assumptions: string[]; baseline: Record<string, any>; scenario: Record<string, any>;
  delta: { metric: string; baseline: number | null; scenario: number | null; change: number | null; unit?: string | null; direction: Direction }[]; unavailable: { what: string; why: string }[]; unchanged: string;
};
export type ChartContext = { insight?: Insight | null; breakEvenRoas?: number | null };

/** Break-even ROAS only when the server provides it (context, result or insight evidence). Never computed or assumed here. */
export function breakEvenRoas(ctx: ChartContext | undefined, result?: Row): number | null {
  const direct = num(ctx?.breakEvenRoas) ?? num(result?.breakEvenRoas);
  if (direct !== null && direct > 0) return direct;
  for (const e of [...(ctx?.insight?.positive || []), ...(ctx?.insight?.risks || [])].flatMap((x) => x.evidence || [])) {
    if (/break.?even\s*roas/i.test(e.metric)) { const v = num(e.value); if (v !== null && v > 0) return v; }
  }
  return null;
}

export const unitOf = (u: string | null | undefined): Unit => { const x = String(u ?? '').toLowerCase(); return x === 'pct' || x === '%' || x === 'percent' ? 'pct' : x === 'x' || x === '×' || x === 'ratio_x' ? 'x' : x === 'money' || /^[A-Z]{3}$/.test(String(u ?? '')) ? 'money' : 'num'; };

/** Horizontal change bars: width = size of the % change, colour = better/worse by the metric's real meaning, arrow = direction of the number. */
export function changeBars(title: string, id: string, items: { label: string; metric?: string; previous: number | null; current: number | null; changePct?: number | null; direction?: Direction }[]): ChartSpec | null {
  const rows = items.map((x) => {
    const pct = x.changePct ?? (x.previous !== null && x.current !== null && x.previous !== 0 ? ((x.current - x.previous) / Math.abs(x.previous)) * 100 : null);
    const dir = x.direction ?? directionOfChange(x.metric || x.label, x.previous, x.current);
    return { label: `${x.label}${pct === null ? '' : pct > 0 ? ' ▲' : pct < 0 ? ' ▼' : ''}`, pct, dir };
  }).filter((r) => r.pct !== null);
  if (!rows.length) return null;
  return { kind: 'hbars', id, title, unit: 'pct', labels: rows.map((r) => r.label), values: rows.map((r) => r.pct), colors: rows.map((r) => directionColor(r.dir)),
    note: 'Colour shows whether the change is better or worse for the business (a rise in costs, churn, CAC or debt is worse). Grey = neutral or unknown.' };
}

/** Charts from /insights/{module}: period comparison (same-unit rows only) and signed change bars coloured by the server's `direction`. */
export function insightCharts(ins: Insight | null | undefined): ChartSpec[] {
  const out: ChartSpec[] = [];
  const pc = ins?.periodComparison; if (!ins || !pc?.available || !pc.rows?.length) return out;
  const cur = ins.currency || undefined;
  const rows = contextualDirections(pc.rows);   // cost growth below revenue growth is not red
  const money = rows.filter((r) => unitOf(r.unit) === 'money' && num(r.previous) !== null && num(r.current) !== null);
  if (money.length >= 1) out.push({ kind: 'bars', id: 'insight-period', title: `Period comparison${ins.period?.label ? ` (${ins.period.label})` : ''}`, unit: 'money', currency: cur, labels: money.map((r) => r.label),
    series: [{ name: pc.previousLabel ? String(pc.previousLabel) : 'Previous', color: PALETTE[5], values: money.map((r) => num(r.previous)) }, { name: pc.currentLabel ? String(pc.currentLabel) : 'Current', color: PALETTE[0], values: money.map((r) => num(r.current)) }] });
  // relative change (%) only for amounts and counts; rates (shares in %) change in percentage points and are drawn separately and labelled "pp"
  const rel = rows.filter((r) => !isRate(r.unit)), rate = rows.filter((r) => isRate(r.unit) && num(r.previous) !== null && num(r.current) !== null);
  const ch = changeBars('Relative change vs previous period, % (green = better, red = worse)', 'insight-changes', rel.map((r) => ({ label: r.label, previous: num(r.previous), current: num(r.current), changePct: num(r.changePct), direction: r.direction || 'unknown' })));
  if (ch) out.push(ch);
  if (rate.length) out.push({ kind: 'hbars', id: 'insight-pp', title: 'Change in rates, percentage points (pp)', unit: 'pp', labels: rate.map((r) => r.label), values: rate.map((r) => changeLabel('pct', num(r.previous), num(r.current)).value), colors: rate.map((r) => directionColor(r.direction)),
    note: 'Rates are compared as percentage-point (pp) differences, not as relative %. Colour = better or worse for the business.' });
  return out;
}

/** Scenario deltas as change bars (coloured by the server's direction). Simulation values only; never mixed with real data. */
export function scenarioChart(r: ScenarioResult | null | undefined): ChartSpec | null {
  if (!r?.delta?.length) return null;
  const rows = r.delta.filter((d) => d.baseline !== null && d.scenario !== null && d.baseline !== 0);
  return changeBars('Simulation: change vs baseline (green = better, red = worse)', 'scenario-delta', rows.map((d) => ({ label: d.metric, previous: d.baseline, current: d.scenario, direction: d.direction })));
}

export const SCENARIO_FIELDS: { key: keyof ScenarioChanges; label: string; unit: 'pct' | 'money'; hint: string }[] = [
  { key: 'priceChangePct', label: 'Product price change', unit: 'pct', hint: 'e.g. 5 or -3' },
  { key: 'volumeChangePct', label: 'Sales volume change', unit: 'pct', hint: 'e.g. 10' },
  { key: 'costChangePct', label: 'Cost change', unit: 'pct', hint: 'e.g. 4' },
  { key: 'adBudgetChangePct', label: 'Advertising budget change', unit: 'pct', hint: 'e.g. -20' },
  { key: 'marginChangePct', label: 'Profit margin change (percentage points)', unit: 'pct', hint: 'e.g. 2' },
  { key: 'cashChange', label: 'Cash change (amount)', unit: 'money', hint: 'e.g. 50000 or -20000' },
  { key: 'debtChange', label: 'Debt change (amount)', unit: 'money', hint: 'e.g. -100000' },
];
/** "5", "-3,5", "+10", "1 000" -> number; "" -> null (field left out); anything else -> 'invalid'. */
export function parseScenarioNumber(text: string): number | null | 'invalid' {
  const t = String(text ?? '').replace(/[\s\u00a0]/g, '').replace('−', '-').replace(',', '.');
  if (t === '') return null;
  if (!/^[+-]?\d+(\.\d+)?$/.test(t)) return 'invalid';
  const n = Number(t); return Number.isFinite(n) ? n : 'invalid';
}
/** Only the fields the user filled in are sent; blank means "no change", never zero-as-data. */
export function scenarioRequest(inputs: Record<string, string>): { changes: ScenarioChanges; invalid: string[] } {
  const changes: Record<string, number> = {}; const invalid: string[] = [];
  for (const f of SCENARIO_FIELDS) { const v = parseScenarioNumber(inputs[f.key] ?? ''); if (v === 'invalid') invalid.push(f.label); else if (v !== null) changes[f.key] = v; }
  return { changes: changes as ScenarioChanges, invalid };
}


// ---------------------------------------------------------------------------------------------------------------------------------
// v0.3.35: management charts. Chart type follows the data that is actually available; missing values are never drawn as zero.
// These specs are used by the Results screen. `chartsFor` above keeps its shape for the advisor and the PDF exports.
export type Card = { label: string; value: number | null; unit: Unit; currency?: string; period?: string; previous?: { value: number; period?: string }; changePct?: number | null; direction?: Direction; text?: string };
export type CardsSpec = { kind: 'cards'; id: string; title: string; cards: Card[]; note?: string };
export type BulletItem = { label: string; actual: number | null; target: number | null; unit: Unit; currency?: string; status: 'on_track' | 'at_risk' | 'off_track' | 'unknown'; lowerBetter: boolean; period?: string };
export type BulletSpec = { kind: 'bullet'; id: string; title: string; items: BulletItem[]; note?: string };
export type MgmtChart = ChartSpec | CardsSpec | BulletSpec;
export type MgmtContext = ChartContext & { breakEvenNote?: string | null };

const NEUTRAL_NAME = /spend|marketing|price|target|forecast|^low$|^high$|assets|active|responses|^new$/i;
const changePctOf = (prev: number | null, cur: number | null): number | null => (prev !== null && cur !== null && prev !== 0 ? ((cur - prev) / Math.abs(prev)) * 100 : null);
const cardText = (c: Card): string => `${c.label}: ${formatValue(c.value, c.unit, c.currency)}${c.period ? ` (${c.period})` : ''}${c.previous ? `, previous ${formatValue(c.previous.value, c.unit, c.currency)}${c.previous.period ? ` (${c.previous.period})` : ''}` : ''}${c.direction && c.direction !== 'unknown' ? `, ${directionWord(c.direction).toLowerCase()}` : ''}`;
const card = (c: Card): Card => ({ ...c, text: c.text ?? cardText(c) });
/** A card with an optional comparison: direction (better/worse) exists only when a previous value exists. */
function cmpCard(label: string, unit: Unit, cur: number | null, period: string | undefined, prev: number | null, prevPeriod: string | undefined, currency?: string, neutral = false): Card {
  const hasCmp = cur !== null && prev !== null;
  return card({ label, value: cur, unit, currency, period, previous: hasCmp ? { value: prev as number, period: prevPeriod } : undefined, changePct: hasCmp ? changePctOf(prev, cur) : undefined,
    direction: hasCmp ? (neutral || NEUTRAL_NAME.test(label) ? 'neutral' : directionOfChange(label, prev, cur)) : undefined });
}

/** Observation rule: 0 observations -> nothing; 1 -> KPI card (no direction colour, nothing to compare); 2 -> change card plus a simple bar pair; 3 or more -> the chart itself. */
export function adaptSparse(spec: MgmtChart): MgmtChart[] {
  if (spec.kind !== 'bars' && spec.kind !== 'line') return [spec];
  const idx = spec.labels.map((_, i) => i).filter((i) => spec.series.some((s) => s.values[i] !== null && s.values[i] !== undefined));
  if (idx.length === 0 || idx.length >= 3) return [spec];
  const series = spec.series.filter((s) => idx.some((i) => s.values[i] !== null && s.values[i] !== undefined));
  if (idx.length === 1) {
    const i = idx[0];
    return [{ kind: 'cards', id: `${spec.id}-card`, title: spec.title, note: 'Only one observation is saved, so there is nothing to compare yet. Add another period to see a trend.',
      cards: series.map((s) => card({ label: s.name, value: s.values[i], unit: spec.unit, currency: spec.currency, period: spec.labels[i] })) }];
  }
  const [a, b] = idx;
  const cards = series.filter((s) => s.values[a] !== null && s.values[b] !== null).map((s) => cmpCard(s.name, spec.unit, s.values[b], spec.labels[b], s.values[a], spec.labels[a], spec.currency));
  const out: MgmtChart[] = [];
  if (cards.length) out.push({ kind: 'cards', id: `${spec.id}-change`, title: `${spec.title}: change`, cards, note: 'Colour shows better or worse for the business, not up or down. Two observations are shown as a change, not as a trend.' });
  out.push({ kind: 'bars', id: `${spec.id}-pair`, title: spec.title, unit: spec.unit, currency: spec.currency, labels: [spec.labels[a], spec.labels[b]], refLine: spec.refLine, note: spec.note,
    series: series.map((s) => ({ ...s, values: [s.values[a] ?? null, s.values[b] ?? null] })) });
  return out;
}

/** Accessible one-paragraph description of a chart (screen readers, and the text under each chart). Exact values, units and periods; missing values are named, never zero. */
export function chartSummary(spec: MgmtChart): string {
  const miss = 'no data';
  if (spec.kind === 'cards') return `${spec.title}. ${spec.cards.map((c) => c.text || cardText(c)).join('; ')}.`;
  if (spec.kind === 'bullet') return `${spec.title}. ${spec.items.map((b) => `${b.label}: actual ${formatValue(b.actual, b.unit, b.currency)} against target ${formatValue(b.target, b.unit, b.currency)}${b.status !== 'unknown' ? `, ${b.status.replace('_', ' ')}` : ''}`).join('; ')}.`;
  if (spec.kind === 'bars' || spec.kind === 'line') return `${spec.title}. ${spec.series.map((s) => `${s.name}: ${spec.labels.map((l, i) => `${l} ${s.values[i] === null || s.values[i] === undefined ? miss : formatValue(s.values[i], spec.unit, spec.currency)}`).join(', ')}`).join('. ')}.${spec.refLine ? ` Reference ${spec.refLine.label}: ${formatValue(spec.refLine.value, spec.unit, spec.currency)}.` : ''}`;
  if (spec.kind === 'hbars') return `${spec.title}. ${spec.labels.map((l, i) => `${l}: ${spec.values[i] === null ? miss : formatValue(spec.values[i], spec.unit, spec.currency)}`).join('; ')}.${spec.ref ? ` Reference ${spec.ref.label}.` : ''}`;
  if (spec.kind === 'gauge') return `${spec.title}. ${spec.caption}`;
  if (spec.kind === 'riskheat') return `${spec.title}. ${spec.rowLabels.map((r, i) => `${r}: ${spec.colLabels.map((c, k) => `${c} ${spec.cells[i][k].text}`).join(', ')}`).join('. ')}.`;
  if (spec.kind === 'table') return `${spec.title}. ${spec.rows.map((r) => r.join(', ')).join('. ')}.`;
  if (spec.kind === 'heat') return `${spec.title}. ${spec.rowLabels.map((r, i) => `${r}: ${spec.colLabels.map((c, k) => `${c} ${spec.values[i][k] === null ? miss : formatValue(spec.values[i][k], 'pct')}`).join(', ')}`).join('. ')}.`;
  return `${spec.title}. ${spec.labels.map((l, i) => `${l}: ${spec.missing?.[i] ? miss : formatValue(spec.values[i], 'num')}, ${spec.notes[i]}`).join('; ')}.`;
}

type Obs = { period: string; row: Row };
const ordered = (rows: Row[], key = 'period'): Row[] => sorted(rows.filter((r) => r[key] !== undefined && r[key] !== null && r[key] !== ''), key);
/** Latest row where `has` holds and the closest earlier row where it also holds. */
function lastTwo(rows: Row[], has: (r: Row) => boolean): { cur?: Row; prev?: Row } {
  const rs = ordered(rows).filter(has); return { cur: rs[rs.length - 1], prev: rs[rs.length - 2] };
}
const profitOf = (r: Row): number | null => (num(r.revenue) !== null && num(r.costs) !== null ? (num(r.revenue) as number) - (num(r.costs) as number) : null);
const sumNonNull = (xs: (number | null)[]): number | null => { const v = xs.filter((x): x is number => x !== null); return v.length ? v.reduce((a, b) => a + b, 0) : null; };

/** Break-even ROAS from a contribution margin (0 < margin <= 1): revenue per unit of ad spend needed to cover variable costs. Null when it cannot be computed. */
export function breakEvenRoasFromMargin(margin: unknown): number | null {
  const m = num(margin); return m !== null && m > 0 && m <= 1 ? Math.round((1 / m) * 10000) / 10000 : null;
}

/** Headline figures of a module (latest period, with a comparison only when a previous period exists). */
export function keyFigures(moduleId: string, result: Row, rows: Row[], currency?: string): CardsSpec | null {
  if (!result || result.available === false) return null;
  const cur = currency || String(rows.find((r) => r.currency)?.currency || '') || undefined;
  const cards: Card[] = []; let note: string | undefined;
  if (moduleId === 'kpi') {
    const { cur: a, prev: b } = lastTwo(rows, (r) => num(r.revenue) !== null);
    if (a) {
      cards.push(cmpCard('Revenue', 'money', num(a.revenue), String(a.period), b ? num(b.revenue) : null, b ? String(b.period) : undefined, cur));
      if (num(a.costs) !== null) cards.push(cmpCard('Costs', 'money', num(a.costs), String(a.period), b ? num(b.costs) : null, b ? String(b.period) : undefined, cur));
      const p = profitOf(a); if (p !== null) cards.push(cmpCard('Profit', 'money', p, String(a.period), b ? profitOf(b) : null, b ? String(b.period) : undefined, cur));
      const mg = (r: Row | undefined) => (r && profitOf(r) !== null && num(r.revenue) ? ((profitOf(r) as number) / (num(r.revenue) as number)) * 100 : null);
      if (mg(a) !== null) cards.push(cmpCard('Profit margin', 'pct', mg(a), String(a.period), mg(b), b ? String(b.period) : undefined));
    }
  } else if (moduleId === 'risk') {
    const ys: Row[] = [...(result.years || [])].sort((x, y) => String(x.period).localeCompare(String(y.period)));
    const a = ys[ys.length - 1], b = ys[ys.length - 2];
    const ratio = (y: Row | undefined, id: string, scale = 1): number | null => { const r = (y?.ratios || []).find((x: Row) => x.id === id); return r?.available ? (num(r.value) === null ? null : (num(r.value) as number) * scale) : null; };
    if (a) {
      const z = (y: Row | undefined) => (y?.altman?.available ? num(y.altman.value) : null);
      const zc = cmpCard('Altman Z″', 'num', z(a), String(a.period), z(b), b ? String(b.period) : undefined, undefined, false);
      if (z(a) !== null) zc.text = `${zc.text}; screening signal, not a guarantee`; cards.push(zc);
      for (const [id, label, unit, scale] of [['current_ratio', 'Current ratio', 'x', 1], ['net_margin', 'Net margin', 'pct', 100], ['equity_ratio', 'Equity ratio', 'pct', 100], ['interest_coverage', 'Interest coverage', 'x', 1]] as [string, string, Unit, number][])
        if (ratio(a, id, scale) !== null) cards.push(cmpCard(label, unit, ratio(a, id, scale), String(a.period), ratio(b, id, scale), b ? String(b.period) : undefined));
      note = 'Z″ is a screening signal, not a guarantee: the safe zone does not rule out bankruptcy.';
    }
  } else if (moduleId === 'pricing') {
    const ps: Row[] = result.products || [];
    const best = [...ps].filter((p) => num(p.marginPct) !== null).sort((x, y) => (num(y.marginPct) as number) - (num(x.marginPct) as number));
    const contrib = sumNonNull(ps.map((p) => num(p.contribution)));
    if (contrib !== null) cards.push(card({ label: 'Total contribution', value: contrib, unit: 'money', currency: cur }));
    if (best.length) { cards.push(card({ label: `Highest margin: ${best[0].product}`, value: num(best[0].marginPct), unit: 'pct' })); if (best.length > 1) cards.push(card({ label: `Lowest margin: ${best[best.length - 1].product}`, value: num(best[best.length - 1].marginPct), unit: 'pct' })); }
  } else if (moduleId === 'unit_economics') {
    const m = (id: string) => (result.metrics || []).find((x: Row) => x.id === id);
    const add = (id: string, label: string, unit: Unit, scale = 1, currencyOn = false) => { const v = num(m(id)?.value); if (v !== null) cards.push(card({ label, value: v * scale, unit, currency: currencyOn ? cur : undefined })); };
    add('cac', 'CAC', 'money', 1, true); add('ltv', 'LTV', 'money', 1, true); add('ltv_to_cac', 'LTV : CAC', 'x'); add('churn_rate', 'Churn per period', 'pct', 100); add('payback_periods', 'CAC payback (periods)', 'num');
    note = 'Calculated from the saved rows. LTV is margin based and an estimate of future value, not a promise.';
  } else if (moduleId === 'campaign') {
    const withRev = rows.filter((r) => num(r.revenue) !== null && num(r.spend) !== null);
    const sp = sumNonNull(rows.map((r) => num(r.spend))), rv = sumNonNull(rows.map((r) => num(r.revenue)));
    if (sp !== null) cards.push(card({ label: 'Total spend', value: sp, unit: 'money', currency: cur }));
    if (rv !== null) cards.push(card({ label: 'Attributed revenue', value: rv, unit: 'money', currency: cur }));
    const s2 = sumNonNull(withRev.map((r) => num(r.spend))); if (s2 && rv !== null) cards.push(card({ label: 'Overall ROAS', value: (sumNonNull(withRev.map((r) => num(r.revenue))) as number) / s2, unit: 'x' }));
    note = 'ROAS counts only rows with both spend and revenue. ROAS above 1 is not a guarantee of profit.';
  } else if (moduleId === 'governance') {
    const it: Row[] = result.items || [];
    const n = (s: string) => it.filter((x) => x.status === s).length;
    cards.push(card({ label: 'KPIs tracked', value: it.length, unit: 'num' }), card({ label: 'On track', value: n('on_track'), unit: 'num', direction: 'better' }), card({ label: 'At risk', value: n('at_risk'), unit: 'num', direction: 'neutral' }), card({ label: 'Off track', value: n('off_track'), unit: 'num', direction: 'worse' }));
  } else if (moduleId === 'journey') {
    const st: Row[] = result.stages || []; const known = st.filter((s) => num(s.users) !== null);
    if (known.length >= 2) {
      const f = known[0], l = known[known.length - 1];
      cards.push(card({ label: `Reached: ${f.stage}`, value: num(f.users), unit: 'num' }), card({ label: `Reached: ${l.stage}`, value: num(l.users), unit: 'num' }), card({ label: 'Overall conversion', value: num(f.users) ? ((num(l.users) as number) / (num(f.users) as number)) * 100 : null, unit: 'pct' }));
      if (result.largestDropOff) cards.push(card({ label: 'Largest drop-off after', value: null, unit: 'num', text: `Largest drop-off after: ${result.largestDropOff}` }));
    }
  } else if (moduleId === 'voc') {
    const o = satisfaction(result);
    if (o.score !== null) cards.push(card({ label: o.weighted ? 'Satisfaction (weighted by responses)' : 'Satisfaction (simple average of themes)', value: o.score, unit: 'pct' }));
    if (o.responses !== null) cards.push(card({ label: 'Responses (sample size)', value: o.responses, unit: 'num' }));
    note = o.responses !== null && o.responses < 30 ? 'Small sample (fewer than 30 responses): treat the scores as a rough indication only.' : undefined;
  } else if (moduleId === 'behavior') {
    const cs: Row[] = result.cohorts || [];
    const at = (o: string) => { const v = cs.map((c) => num((c.retentionPct || {})[o])).filter((x): x is number => x !== null); return v.length ? v.reduce((x, y) => x + y, 0) / v.length : null; };
    cards.push(card({ label: 'Cohorts', value: cs.length, unit: 'num' }), card({ label: 'Customers in cohorts', value: sumNonNull(cs.map((c) => num(c.size))), unit: 'num' }));
    const stc = serverCohortStats(result.analysis) ?? cohortStats(cs.map((c) => ({ cohort: String(c.cohort), size: num(c.size), retentionPct: c.retentionPct || {} })));
    const r1 = stc.rows.find((r) => r.offset === 1);
    if (r1 && (r1.weighted !== null || r1.unweighted !== null)) cards.push(card({ label: 'Retention at +1 period (weighted by cohort size)', value: r1.weighted, unit: 'pct' }), card({ label: 'Retention at +1 period (unweighted mean)', value: r1.unweighted, unit: 'pct' }));
  }
  const kept = cards.filter((c) => c.value !== null || c.text);
  return kept.length ? { kind: 'cards', id: `${moduleId}-key`, title: 'Key figures', cards: kept, note } : null;
}

/** Overall satisfaction from the server's themes: weighted by responses when every theme has them, otherwise a simple mean (and says so). */
export function satisfaction(result: Row): { score: number | null; responses: number | null; weighted: boolean } {
  const th = ((result?.themes || []) as Row[]).filter((t) => num(t.scorePct) !== null);
  if (!th.length) return { score: null, responses: null, weighted: false };
  const allResp = th.every((t) => num(t.responses) !== null && (num(t.responses) as number) > 0);
  if (allResp) { const n = th.reduce((a, t) => a + (num(t.responses) as number), 0); return { score: th.reduce((a, t) => a + (num(t.scorePct) as number) * (num(t.responses) as number), 0) / n, responses: n, weighted: true }; }
  return { score: th.reduce((a, t) => a + (num(t.scorePct) as number), 0) / th.length, responses: sumNonNull(th.map((t) => num(t.responses))), weighted: false };
}

/** Satisfaction score per period (only when the saved rows carry a period). Each period is weighted by its responses when they exist. */
export function satisfactionTrend(rows: Row[]): ChartSpec | null {
  const withP = rows.filter((r) => r.period !== undefined && r.period !== null && r.period !== '' && num(r.score) !== null);
  const periods = [...new Set(withP.map((r) => String(r.period)))].sort();
  if (periods.length < 1) return null;
  const vals = periods.map((p) => {
    const rs = withP.filter((r) => String(r.period) === p); const pct = (r: Row) => ((num(r.score) as number) / (num(r.scale_max) ?? 5)) * 100;
    const w = rs.every((r) => num(r.responses) !== null && (num(r.responses) as number) > 0);
    return w ? rs.reduce((a, r) => a + pct(r) * (num(r.responses) as number), 0) / rs.reduce((a, r) => a + (num(r.responses) as number), 0) : rs.reduce((a, r) => a + pct(r), 0) / rs.length;
  });
  return { kind: 'line', id: 'voc-trend', title: 'Customer satisfaction score by period', unit: 'pct', labels: periods, series: [{ name: 'Satisfaction', color: PALETTE[2], values: vals }], note: 'Score as a share of the scale maximum; periods are weighted by responses when they are given.' };
}

/** Actual against target with exact values. Direction (higher or lower is better) comes from the saved KPI row. */
export function targetBullets(moduleId: string, result: Row, rows: Row[], currency?: string): BulletSpec | null {
  const items: BulletItem[] = [];
  if (moduleId === 'governance') {
    for (const x of (result.items || []) as Row[]) {
      const dir = String(rows.find((r) => String(r.kpi_name) === String(x.kpi))?.direction || 'higher').toLowerCase();
      const u = unitOf(x.unit);
      items.push({ label: String(x.kpi), actual: num(x.current), target: num(x.target), unit: u, currency: u === 'money' ? currency : undefined, lowerBetter: dir.startsWith('l'), period: undefined,
        status: x.status === 'on_track' || x.status === 'at_risk' || x.status === 'off_track' ? x.status : 'unknown' });
    }
  } else if (moduleId === 'kpi') {
    const { cur } = lastTwo(rows, (r) => num(r.revenue) !== null && num(r.target_revenue) !== null);
    if (cur) { const a = num(cur.revenue) as number, t = num(cur.target_revenue) as number;
      items.push({ label: 'Revenue vs target', actual: a, target: t, unit: 'money', currency, lowerBetter: false, period: String(cur.period), status: t === 0 ? 'unknown' : a / t >= 1 ? 'on_track' : a / t >= 0.9 ? 'at_risk' : 'off_track' }); }
  }
  return items.length ? { kind: 'bullet', id: `${moduleId}-bullet`, title: 'Actual versus target', items, note: 'Bar = actual, marker = target. Status is the server\'s for governance KPIs; for revenue: reached, within 10 %, or further below the target.' } : null;
}

/** Break-even volume and price per product, ONLY for products whose saved rows carry fixed costs (`fixed_costs`); otherwise nothing is drawn and nothing is assumed. */
export function pricingBreakEven(result: Row, rows: Row[], currency?: string): ChartSpec[] {
  const ps: Row[] = result?.products || []; const labels: string[] = []; const vol: (number | null)[] = [], sold: (number | null)[] = [], bePrice: (number | null)[] = [], price: (number | null)[] = [], cost: (number | null)[] = [];
  for (const p of ps) {
    const fx = rows.filter((r) => String(r.product) === String(p.product)).map((r) => num(r.fixed_costs)).filter((x): x is number => x !== null);
    const F = fx.length ? fx[fx.length - 1] : null; const ap = num(p.averagePrice), uc = num(p.averageUnitCost), q = num(p.unitsSold);
    if (F === null || F < 0 || ap === null || uc === null) continue;
    labels.push(String(p.product)); price.push(ap); cost.push(uc); sold.push(q);
    vol.push(ap > uc ? Math.ceil(F / (ap - uc)) : null);
    bePrice.push(q !== null && q > 0 ? uc + F / q : null);
  }
  if (!labels.length) return [];
  const out: ChartSpec[] = [];
  if (vol.some((v) => v !== null)) out.push({ kind: 'bars', id: 'price-be-volume', title: 'Units sold vs break-even volume', unit: 'num', labels, series: [{ name: 'Units sold', color: PALETTE[0], values: sold }, { name: 'Break-even volume', color: PALETTE[1], values: vol }], note: 'Break-even volume = fixed costs / (average price - average unit cost). Empty = price is not above unit cost, so no break-even exists.' });
  out.push({ kind: 'bars', id: 'price-be-price', title: 'Price, unit cost and break-even price', unit: 'money', currency, labels, series: [{ name: 'Average price', color: PALETTE[0], values: price }, { name: 'Unit cost', color: PALETTE[1], values: cost }, { name: 'Break-even price', color: PALETTE[3], values: bePrice }], note: 'Break-even price = unit cost + fixed costs / units sold at the current volume.' });
  return out;
}

/** CAC and LTV side by side, plus CAC per period (marketing spend / new customers) when those columns exist. All from saved rows or the server's metrics. */
export function cacLtvCharts(result: Row, rows: Row[], currency?: string): ChartSpec[] {
  const out: ChartSpec[] = []; const m = (id: string) => num(((result?.metrics || []) as Row[]).find((x) => x.id === id)?.value);
  const cac = m('cac'), ltv = m('ltv'), ratio = m('ltv_to_cac');
  if (cac !== null && ltv !== null) out.push({ kind: 'hbars', id: 'ue-cac-ltv', title: 'Acquisition cost (CAC) and lifetime value (LTV)', unit: 'money', currency, labels: ['CAC', 'LTV'], values: [cac, ltv], colors: [DIR.neutral, DIR.better],
    note: ratio !== null ? `LTV : CAC = ${formatValue(ratio, 'x')}. About 3× or more is a common rule of thumb, not a guarantee. LTV is margin based and estimated.` : 'LTV : CAC is not available for these data.' });
  const rs = ordered(rows); const labels = rs.map((r) => String(r.period));
  const per = rs.map((r) => (num(r.marketing_spend) !== null && num(r.new_customers) !== null && (num(r.new_customers) as number) > 0 ? (num(r.marketing_spend) as number) / (num(r.new_customers) as number) : null));
  if (per.some((v) => v !== null)) out.push({ kind: 'line', id: 'ue-cac-trend', title: 'CAC per period (marketing spend / new customers)', unit: 'money', currency, labels, series: [{ name: 'CAC', color: PALETTE[1], values: per }], note: 'A lower CAC is better. Periods without new customers have no CAC and are left blank.' });
  return out;
}

/** The set of charts the Results screen draws for a module: key figures, then the charts that fit the available data. */
export function managementCharts(moduleId: string, result: Row, rows: Row[], ctx?: MgmtContext, currency?: string): MgmtChart[] {
  if (!result || result.available === false) return [];
  const cur = currency || String(rows.find((r) => r.currency)?.currency || '') || undefined;
  let base: ChartSpec[] = chartsFor(moduleId, result, rows, ctx).map((c) => ((c.kind === 'bars' || c.kind === 'line' || c.kind === 'hbars') && c.unit === 'money' && !c.currency && cur ? { ...c, currency: cur } : c));
  const periods = new Set(rows.filter((r) => num(r.revenue) !== null).map((r) => String(r.period))).size;
  if (moduleId === 'kpi') base = base.filter((c) => (periods > 6 ? c.id !== 'kpi-rcp' : c.id !== 'kpi-trend' && c.id !== 'kpi-profit'));
  if (moduleId === 'governance') base = base.filter((c) => c.id !== 'gov-att');
  if (moduleId === 'campaign' && ctx?.breakEvenNote) base = base.map((c) => (c.id === 'camp-roas' && c.kind === 'hbars' && c.ref ? { ...c, note: `${c.note ?? ''} ${ctx.breakEvenNote}`.trim() } : c));
  const extra: MgmtChart[] = [];
  const bl = targetBullets(moduleId, result, rows, cur); if (bl) extra.push(bl);
  if (moduleId === 'pricing') extra.push(...pricingBreakEven(result, rows, cur));
  if (moduleId === 'unit_economics') extra.push(...cacLtvCharts(result, rows, cur));
  if (moduleId === 'voc') { const t = satisfactionTrend(rows); if (t) extra.push(t); }
  const all: MgmtChart[] = [...base, ...extra].flatMap((c) => adaptSparse(c));
  const uniq = dedupCharts(all);
  const key = keyFigures(moduleId, result, rows, cur);
  return key ? [key, ...uniq] : uniq;
}

/** Narrows a management chart to the classic kinds (bars, line, hbars, gauge, heat, funnel) that the PDF renderer draws. */
export function isClassicChart(c: MgmtChart): c is ChartSpec { return c.kind !== 'cards' && c.kind !== 'bullet'; }
