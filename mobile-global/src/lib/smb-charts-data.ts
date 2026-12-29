/** Pure chart descriptions built from the user's SAVED rows and the server's calculation result. No numbers are invented here:
 *  every value is read from `rows` (what the user saved) or `result` (what the server calculated from them). */
export type Unit = 'money' | 'pct' | 'num' | 'x';
export type Series = { name: string; color: string; values: (number | null)[] };
export type ChartSpec =
  | { kind: 'bars'; id: string; title: string; unit: Unit; currency?: string; labels: string[]; series: Series[]; refLine?: { value: number; label: string }; note?: string }
  | { kind: 'line'; id: string; title: string; unit: Unit; currency?: string; labels: string[]; series: Series[]; refLine?: { value: number; label: string }; note?: string }
  | { kind: 'hbars'; id: string; title: string; unit: Unit; currency?: string; labels: string[]; values: (number | null)[]; colors?: string[]; note?: string }
  | { kind: 'gauge'; id: string; title: string; value: number; min: number; max: number; zones: { from: number; to: number; color: string; label: string }[]; caption: string }
  | { kind: 'heat'; id: string; title: string; rowLabels: string[]; colLabels: string[]; values: (number | null)[][]; note?: string }
  | { kind: 'funnel'; id: string; title: string; labels: string[]; values: number[]; notes: string[] };

export const PALETTE = ['#2563eb', '#f59e0b', '#16a34a', '#dc2626', '#7c3aed', '#0ea5e9'];
type Row = Record<string, any>;
const num = (v: unknown): number | null => { if (v === null || v === undefined || v === '') return null; const n = Number(v); return Number.isFinite(n) ? n : null; };
const sorted = (rows: Row[], key: string) => [...rows].sort((a, b) => String(a[key]).localeCompare(String(b[key]), undefined, { numeric: true }));
const ok = (values: (number | null)[]) => values.some((v) => v !== null);

/** Compact label for axes ("1.2M", "340k"); full grouped number for read-outs. */
export function compact(v: number): string {
  const a = Math.abs(v);
  if (a >= 1e9) return `${(v / 1e9).toFixed(1)}B`;
  if (a >= 1e6) return `${(v / 1e6).toFixed(a >= 1e7 ? 0 : 1)}M`;
  if (a >= 1e4) return `${Math.round(v / 1e3)}k`;
  if (a >= 1e3) return `${(v / 1e3).toFixed(1)}k`;
  return String(Math.round(v * 100) / 100);
}
export function groupDigits(n: number, decimals = 0): string {
  const f = Math.abs(n).toFixed(decimals); const [i, d] = f.split('.');
  return `${n < 0 ? '−' : ''}${i.replace(/\B(?=(\d{3})+(?!\d))/g, '\u00a0')}${d ? `,${d}` : ''}`;
}
export function formatValue(v: number | null | undefined, unit: Unit, currency?: string, short = false): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—';
  if (unit === 'pct') return `${groupDigits(v, 1)} %`;
  if (unit === 'x') return `${groupDigits(v, 2)}×`;
  if (unit === 'money') return `${short ? compact(v) : groupDigits(v)}${currency ? `\u00a0${currency}` : ''}`;
  return short ? compact(v) : groupDigits(v, Math.abs(v) < 100 && !Number.isInteger(v) ? 2 : 0);
}

const field = (name: string) => name.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());
/** Readable text for a column name (used instead of raw names like "current_assets"). */
export function fieldLabel(name: string, spec?: { columns?: { name: string; label?: string }[] }): string {
  return spec?.columns?.find((c) => c.name === name)?.label || field(name);
}

export function chartsFor(moduleId: string, result: Row, rows: Row[]): ChartSpec[] {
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
  if (moduleId === 'risk') {
    const ys: Row[] = [...(result.years || [])].sort((a, b) => String(a.period).localeCompare(String(b.period)));
    const latest = ys[ys.length - 1];
    const z = latest?.altman;
    if (z?.available && typeof z.value === 'number') {
      const lo = z.thresholds?.distressBelow ?? 1.1, hi = z.thresholds?.safeAbove ?? 2.6;
      const max = Math.max(hi + 2, Math.ceil(z.value + 0.5)), min = Math.min(0, Math.floor(z.value - 0.5));
      out.push({ kind: 'gauge', id: 'risk-gauge', title: `Altman Z″ risk gauge (${latest.period})`, value: z.value, min, max,
        zones: [{ from: min, to: lo, color: '#dc2626', label: 'Distress' }, { from: lo, to: hi, color: '#d97706', label: 'Grey zone' }, { from: hi, to: max, color: '#16a34a', label: 'Safe' }],
        caption: `Z″ = ${z.value.toFixed(2)} · distress below ${lo}, safe above ${hi}` });
    }
    const labels = ys.map((y) => String(y.period)); const rs = sorted(rows, 'period');
    const zs = ys.map((y) => (y.altman?.available ? num(y.altman.value) : null));
    if (ys.length > 1 && ok(zs)) out.push({ kind: 'bars', id: 'risk-zyear', title: 'Altman Z″ by year', unit: 'num', labels, series: [{ name: 'Z″', color: PALETTE[4], values: zs }], refLine: { value: z?.thresholds?.safeAbove ?? 2.6, label: 'Safe above' } });
    const get = (k: string) => rs.map((r) => num(r[k]));
    const hist: Series[] = ([['revenue', 'Revenue', 0], ['gross_profit', 'Gross profit', 5], ['operating_income', 'Operating income', 1], ['net_income', 'Net income', 2]] as [string, string, number][])
      .map(([k, n, c]) => ({ name: n, color: PALETTE[c], values: get(k) })).filter((s) => ok(s.values));
    if (hist.length) out.push({ kind: 'bars', id: 'risk-hist', title: 'Historical financial performance', unit: 'money', currency: cur, labels: rs.map((r) => String(r.period)), series: hist });
    const bs: Series[] = ([['total_assets', 'Assets', 0], ['total_liabilities', 'Liabilities', 3], ['total_equity', 'Equity', 2]] as [string, string, number][])
      .map(([k, n, c]) => ({ name: n, color: PALETTE[c], values: get(k) })).filter((s) => ok(s.values));
    if (bs.length) out.push({ kind: 'bars', id: 'risk-bs', title: 'Assets, liabilities and equity', unit: 'money', currency: cur, labels: rs.map((r) => String(r.period)), series: bs });
    const ratioIds = (ids: string[]) => ids.map((id) => ({ id, series: ys.map((y) => { const r = (y.ratios || []).find((x: Row) => x.id === id); return r?.available ? num(r.value) : null; }), meta: (latest?.ratios || []).find((x: Row) => x.id === id) })).filter((x) => ok(x.series));
    const group = (id: string, title: string, ids: string[], unit: Unit, scale: number) => {
      const rr = ratioIds(ids); if (!rr.length) return;
      out.push({ kind: 'line', id, title, unit, labels, series: rr.map((x, i) => ({ name: x.meta?.name?.en || x.id, color: PALETTE[i % PALETTE.length], values: x.series.map((v) => (v === null ? null : v * scale)) })) });
    };
    group('risk-liq', 'Liquidity ratios', ['current_ratio', 'quick_ratio', 'cash_ratio'], 'x', 1);
    group('risk-margins', 'Profit margins', ['gross_margin', 'operating_margin', 'net_margin'], 'pct', 100);
    group('risk-lev', 'Leverage', ['equity_ratio', 'liabilities_to_assets'], 'pct', 100);
    group('risk-cover', 'Coverage', ['interest_coverage', 'ebit_to_debt_service'], 'x', 1);
  }
  if (moduleId === 'campaign') {
    const ch: Row[] = result.channels || []; const labels = ch.map((c) => String(c.channel));
    const rs = rows; const by = (k: string) => labels.map((l) => rs.filter((r) => String(r.channel) === l).reduce((a, r) => a + (num(r[k]) || 0), 0));
    out.push({ kind: 'bars', id: 'camp-spend', title: 'Spend vs revenue by channel', unit: 'money', currency: cur, labels, series: [{ name: 'Spend', color: PALETTE[1], values: by('spend') }, { name: 'Revenue', color: PALETTE[0], values: by('revenue') }] });
    out.push({ kind: 'hbars', id: 'camp-roas', title: 'Return on ad spend (ROAS)', unit: 'x', labels, values: ch.map((c) => num(c.roas)), colors: ch.map((c) => (num(c.roas) !== null && (num(c.roas) as number) >= 1 ? '#16a34a' : '#dc2626')), note: 'Above 1× the channel earned more than it cost.' });
    out.push({ kind: 'hbars', id: 'camp-cpa', title: 'Cost per conversion', unit: 'money', currency: cur, labels, values: ch.map((c) => num(c.cpa)) });
    out.push({ kind: 'hbars', id: 'camp-ctr', title: 'Click-through rate', unit: 'pct', labels, values: ch.map((c) => num(c.ctrPct)) });
    const periods = [...new Set(rs.map((r) => String(r.period)))].sort();
    if (periods.length > 1) out.push({ kind: 'line', id: 'camp-trend', title: 'Revenue per period', unit: 'money', currency: cur, labels: periods, series: labels.map((l, i) => ({ name: l, color: PALETTE[i % PALETTE.length], values: periods.map((p) => rs.filter((r) => String(r.period) === p && String(r.channel) === l).reduce((a, r) => a + (num(r.revenue) || 0), 0)) })) });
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
      notes: st.map((s, i) => (i === 0 ? 'Start' : `${s.stepConversionPct ?? '—'} % continue · ${s.dropOffPct ?? '—'} % drop off`)) });
  }
  if (moduleId === 'behavior') {
    const cs: Row[] = result.cohorts || [];
    const offs = [...new Set(cs.flatMap((c) => Object.keys(c.retentionPct || {}).map(Number)))].sort((a, b) => a - b);
    out.push({ kind: 'heat', id: 'beh-heat', title: 'Cohort retention', rowLabels: cs.map((c) => `${c.cohort} (${c.size})`), colLabels: offs.map((o) => `+${o}`), values: cs.map((c) => offs.map((o) => num((c.retentionPct || {})[String(o)]))), note: 'Share of each cohort still active. Empty = not observed yet.' });
    const avg = offs.map((o) => { const v = cs.map((c) => num((c.retentionPct || {})[String(o)])).filter((x) => x !== null) as number[]; return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null; });
    out.push({ kind: 'line', id: 'beh-curve', title: 'Average retention curve', unit: 'pct', labels: offs.map((o) => `+${o}`), series: [{ name: 'Average retention', color: PALETTE[0], values: avg }] });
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
    out.push({ kind: 'hbars', id: 'gov-att', title: 'Progress towards target', unit: 'pct', labels: it.map((x) => String(x.kpi)), values: att.map((v) => (v === null ? null : Math.round(v * 10) / 10)), colors: it.map((x) => (x.status === 'off_track' ? '#dc2626' : x.status === 'at_risk' ? '#d97706' : '#16a34a')), note: '100 % = target reached (for "lower is better" KPIs the ratio is inverted).' });
  }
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
    series: [{ name: 'Revenue (calculated)', color: PALETTE[0], values: pad(hist.map((h) => h.revenue), true) }, { name: 'Forecast (estimate)', color: PALETTE[1], values: pad(pts.map((p) => p.value), false) },
      { name: 'Low', color: PALETTE[5], values: pad(pts.map((p) => p.low), false) }, { name: 'High', color: PALETTE[5], values: pad(pts.map((p) => p.high), false) }] };
}
