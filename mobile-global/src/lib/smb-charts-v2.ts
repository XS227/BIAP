import { PALETTE, DIR, formatValue, managementCharts, type Card, type CardsSpec, type ChartSpec, type Insight, type MgmtChart, type MgmtContext, type RiskCell, type Series, type Unit } from './smb-charts-data.ts';
import { contextualDirections, dedupCharts, splitMixedUnits } from './smb-semantics.ts';
import { insightView, type InsightView } from './smb-insights-model.ts';

/** Charts v2 builders (0.3.36). Pure: every value comes from the objects passed in (server results, saved rows, insights, advisor, public data); a missing input produces no chart, never a made-up value. */
type Row = Record<string, any>;
const num = (v: unknown): number | null => { if (v === null || v === undefined || v === '') return null; const n = Number(v); return Number.isFinite(n) ? n : null; };
const ok = (v: (number | null)[]) => v.some((x) => x !== null);
const sortedBy = (rows: Row[], key: string) => [...rows].sort((a, b) => String(a[key]).localeCompare(String(b[key]), undefined, { numeric: true }));
const SCREENING = 'Screening signal, not a guarantee.';

// ------------------------------------------------------------------ financial health gauges
type Zone = { from: number; to: number; color: string; label: string };
const gauge = (id: string, title: string, value: number, min: number, max: number, zones: Zone[], caption: string): ChartSpec => ({ kind: 'gauge', id, title, value, min, max, zones, caption });
/** Liquidity (current ratio) and solvency (equity ratio) bands for the latest year. The bands are display bands stated in the caption (BIAP screening bands, not a prediction); values are the server's ratios. */
export function healthGauges(result: Row): ChartSpec[] {
  const out: ChartSpec[] = [];
  const ys: Row[] = [...(result?.years || [])].sort((a, b) => String(a.period).localeCompare(String(b.period)));
  const y = ys[ys.length - 1]; if (!y) return out;
  const ratio = (id: string): number | null => { const r = (y.ratios || []).find((x: Row) => x.id === id); return r?.available ? num(r.value) : null; };
  const cr = ratio('current_ratio');
  if (cr !== null) { const max = Math.max(3, Math.ceil(cr + 0.5)), min = Math.min(0, Math.floor(cr));
    out.push(gauge('risk-gauge-liq', `Liquidity: current ratio (${y.period})`, cr, min, max, [{ from: min, to: 1, color: DIR.worse, label: 'Weak' }, { from: 1, to: 1.5, color: '#d97706', label: 'Watch' }, { from: 1.5, to: max, color: DIR.better, label: 'Healthy' }],
      `Current ratio ${formatValue(cr, 'x')}. BIAP screening bands: below 1.0× weak, 1.0–1.5× watch, above 1.5× healthy. ${SCREENING}`)); }
  const eq = ratio('equity_ratio');
  if (eq !== null) { const v = eq * 100; const min = Math.min(0, Math.floor(v / 10) * 10), max = 100;
    out.push(gauge('risk-gauge-solv', `Solvency: equity ratio (${y.period})`, v, min, max, [{ from: min, to: 20, color: DIR.worse, label: 'Thin' }, { from: 20, to: 40, color: '#d97706', label: 'Moderate' }, { from: 40, to: max, color: DIR.better, label: 'Strong' }],
      `Equity ratio ${formatValue(v, 'pct')}. BIAP screening bands: below 20 % thin, 20–40 % moderate, above 40 % strong. ${SCREENING}`)); }
  return out;
}
/** Bankruptcy models are not applied to specialised financial institutions; when the server says "not applicable" the Z″ gauge is replaced by the reason. */
export function distressApplicability(result: Row): { applicable: boolean; reason?: string } {
  const a = result?.financialIntelligence?.altman ?? result?.financialIntelligence?.altmanZ ?? result?.financialIntelligence?.altman_z;
  if (a && typeof a === 'object' && a.applicable === false) return { applicable: false, reason: String(a.reason || 'Not applicable to this type of company.') };
  return { applicable: true };
}

// ------------------------------------------------------------------ cash flow charts (module `cashflow`)
export function cashflowCharts(result: Row, rows: Row[], currency?: string): MgmtChart[] {
  const out: MgmtChart[] = []; if (!result || result.available === false || !rows.length) return out;
  const rs = sortedBy(rows.filter((r) => r.period), 'period'); const labels = rs.map((r) => String(r.period));
  const col = (k: string) => rs.map((r) => num(r[k]));
  const inf = col('cash_inflows'), outf = col('cash_outflows').map((v) => (v === null ? null : Math.abs(v)));
  if (ok(inf) || ok(outf)) out.push({ kind: 'bars', id: 'cf-flows', title: 'Cash inflows and outflows', unit: 'money', currency, labels, series: [{ name: 'Inflows', color: DIR.better, values: inf }, { name: 'Outflows', color: PALETTE[1], values: outf }], note: 'Outflows are drawn as positive amounts. A period without a figure is marked missing, not zero.' });
  const op = col('operating_cf'), inv = col('investing_cf'), fin = col('financing_cf');
  if (ok(op) || ok(inv) || ok(fin)) out.push({ kind: 'bars', id: 'cf-split', title: 'Operating, investing and financing cash flow', unit: 'money', currency, labels, series: [{ name: 'Operating', color: PALETTE[0], values: op }, { name: 'Investing', color: PALETTE[4], values: inv }, { name: 'Financing', color: PALETTE[5], values: fin }].filter((s) => ok(s.values)) });
  const open = col('opening_cash'), close = col('closing_cash');
  if (ok(open) || ok(close)) out.push({ kind: 'line', id: 'cf-balance', title: 'Opening and closing cash', unit: 'money', currency, labels, series: [{ name: 'Opening cash', color: PALETTE[5], values: open }, { name: 'Closing cash', color: PALETTE[0], values: close }].filter((s) => ok(s.values)), refLine: [...open, ...close].some((v) => v !== null && v < 0) ? { value: 0, label: 'Zero cash' } : undefined });
  const rw = (result.metrics || []).find((m: Row) => /runway/i.test(String(m.id || m.name?.en || ''))); const rv = num(rw?.value ?? result.runwayMonths);
  if (rv !== null) out.push({ kind: 'cards', id: 'cf-runway', title: 'Cash runway', cards: [{ label: 'Cash runway', value: rv, unit: 'num', text: `Cash runway: ${formatValue(rv, 'num')} months at the average net cash burn (calculated; only shown when the average net cash flow is negative)` }], note: 'Runway = closing cash / average monthly net burn. It is not a forecast of when cash will run out.' });
  return out;
}

// ------------------------------------------------------------------ risk heatmap (modules x indicators)
const RANK: Record<string, number> = { na: -1, none: 0, low: 1, medium: 2, high: 3 };
/** "Complete" only when the module's input is complete AND nothing is listed as missing; an empty missing list alone proves nothing. */
const complete = (v: InsightView): RiskCell => {
  const c = (v.quality?.completeness || '').toLowerCase();
  if (c === 'complete' && !v.missing.length) return { severity: 'none', text: 'Complete' };
  if (c === 'incomplete') return { severity: 'medium', text: 'Incomplete' };
  if (c === 'partial' || v.missing.length) return { severity: 'low', text: v.missing.length ? `Partial (${v.missing.length} missing)` : 'Partial' };
  return { severity: 'na', text: 'Not stated' };
};
const maxSev = (xs: (string | undefined)[]): RiskCell['severity'] => { let best: RiskCell['severity'] = 'none'; for (const x of xs) { const s = (x === 'high' || x === 'medium' || x === 'low' ? x : 'none') as RiskCell['severity']; if (RANK[s] > RANK[best]) best = s; } return best; };
const word = (s: RiskCell['severity']) => (s === 'high' ? 'High' : s === 'medium' ? 'Medium' : s === 'low' ? 'Low' : s === 'none' ? 'None flagged' : 'No data');
/** Modules x indicators. Severity colours always come with a text label; a module without data is "No data" (grey), never "low risk". */
export function riskHeatmap(insights: Record<string, Insight | Row | null | undefined>, titleOf: (id: string) => string, advisor?: Row | null): ChartSpec | null {
  const ids = Object.keys(insights); if (!ids.length) return null;
  const cols = ['Risk indicators', 'Early warnings', 'Analytical support', 'Input completeness', 'Advisor alerts'];
  const adv: Row[] = [...(advisor?.findings || []), ...(advisor?.riskAlerts?.financial || []), ...(advisor?.riskAlerts?.operational || [])];
  const cells: RiskCell[][] = [];
  const rowLabels: string[] = [];
  for (const id of ids) {
    const v: InsightView | null = insightView(insights[id]); rowLabels.push(titleOf(id));
    if (!v || !v.available) { cells.push(cols.map(() => ({ severity: 'na', text: 'No data' }))); continue; }
    const rs = maxSev(v.risks.map((r) => r.severity || 'medium'));
    const ew = v.early.length ? maxSev(v.early.map((r) => r.severity || 'medium')) : 'none';
    const lvl = (v.quality?.support || v.quality?.confidence || v.quality?.level || '').toLowerCase();
    const dq: RiskCell = !lvl ? { severity: 'na', text: 'Not stated' } : /low|weak|poor/.test(lvl) ? { severity: 'medium', text: 'Low support' } : /mod|medium|fair/.test(lvl) ? { severity: 'low', text: 'Moderate' } : { severity: 'none', text: 'High support' };
    const av = adv.filter((f) => (f.modules || []).includes(id)); const as = maxSev(av.map((f) => String(f.severity)));
    cells.push([{ severity: rs, text: v.risks.length ? `${word(rs)} (${v.risks.length})` : word('none') }, { severity: ew, text: v.early.length ? `${word(ew)} (${v.early.length})` : word('none') }, dq,
      complete(v), { severity: as, text: av.length ? `${word(as)} (${av.length})` : word('none') }]);
  }
  return { kind: 'riskheat', id: 'risk-heatmap', title: 'Risk heatmap: modules and indicators', rowLabels, colLabels: cols, cells, note: 'Colour and text show the highest severity found by the rules. "No data" means the module cannot be assessed; it does not mean low risk.' };
}

// ------------------------------------------------------------------ company vs sector (listed companies, public data)
/** Reads public.sector.comparison in a tolerant way: an array of {metric, company, sector, unit} or an object keyed by metric. One chart per unit (never two units on an axis). */
export function sectorComparisonCharts(pub: Row | null | undefined, currency?: string): ChartSpec[] {
  const sec = pub?.sector; const cmp = sec?.comparison; if (!cmp || typeof cmp !== 'object') return [];
  const list: Row[] = Array.isArray(cmp) ? cmp : Array.isArray(cmp.metrics) ? cmp.metrics : Object.entries(cmp).filter(([, v]) => v && typeof v === 'object').map(([k, v]) => ({ metric: k, ...(v as Row) }));
  const pts = list.map((m) => ({ label: String(m.label || m.metric || m.name || m.id || '').replace(/_/g, ' '), company: num(m.company ?? m.companyValue ?? m.value), sector: num(m.sector ?? m.sectorMedian ?? m.median ?? m.sectorValue), unit: String(m.unit || '') }))
    .filter((m) => m.label && (m.company !== null || m.sector !== null));
  if (!pts.length) return [];
  const unitOfPt = (u: string): Unit => (/pct|%/i.test(u) ? 'pct' : /^x|×|ratio/i.test(u) ? 'x' : /^[A-Z]{3}$/.test(u) || /money|amount/i.test(u) ? 'money' : 'num');
  const groups = new Map<Unit, typeof pts>(); for (const p of pts) { const u = unitOfPt(p.unit); groups.set(u, [...(groups.get(u) || []), p]); }
  const src = [sec.name ? `Sector: ${sec.name}` : '', sec.source ? `Source: ${sec.source}` : '', sec.asOf ? `As of ${sec.asOf}` : ''].filter(Boolean).join(' · ');
  return [...groups.entries()].map(([unit, g]) => ({ kind: 'bars', id: `sector-${unit}`, title: `Company vs sector: ${unit === 'pct' ? 'rates (%)' : unit === 'x' ? 'ratios (×)' : unit === 'money' ? 'amounts' : 'figures'}`, unit, currency: unit === 'money' ? currency : undefined, labels: g.map((p) => p.label),
    series: [{ name: 'Company', color: PALETTE[0], values: g.map((p) => p.company) }, { name: 'Sector median', color: PALETTE[5], values: g.map((p) => p.sector) }],
    note: `Public data (listed company vs sector reference). ${src}${src ? '. ' : ''}A missing company or sector value is not zero.` } as ChartSpec));
}

// ------------------------------------------------------------------ forecast charts from forecast v2 (CONTRACT: series.<name>.{status, points[{period,base,low,high}], scenarios})
export function forecastCharts(fc: Row | null | undefined, currency?: string): ChartSpec[] {
  const out: ChartSpec[] = []; const S = fc?.series; if (!S || typeof S !== 'object') return out;
  const names: Record<string, [string, Unit]> = { revenue: ['Revenue', 'money'], costs: ['Costs', 'money'], profit: ['Revenue minus entered costs', 'money'], cashflow: ['Net cash flow', 'money'], customers: ['Customers', 'num'] };
  for (const [k, [title, unit]] of Object.entries(names)) {
    const s = S[k]; if (!s || s.status !== 'available' || !Array.isArray(s.points) || !s.points.length) continue;
    const pts: Row[] = s.points; const labels = pts.map((p) => String(p.period));
    const series: Series[] = [{ name: 'Base (estimate)', color: PALETTE[0], values: pts.map((p) => num(p.base)), estimated: true }, { name: 'Low', color: PALETTE[5], values: pts.map((p) => num(p.low)), estimated: true }, { name: 'High', color: PALETTE[5], values: pts.map((p) => num(p.high)), estimated: true }];
    const sc = s.scenarios; if (sc && Array.isArray(sc.best) && Array.isArray(sc.worst)) { const pick = (a: Row[]) => labels.map((_, i) => num(typeof a[i] === 'object' ? a[i]?.value ?? a[i]?.base : a[i])); series.push({ name: 'Best scenario', color: DIR.better, values: pick(sc.best), estimated: true }, { name: 'Worst scenario', color: DIR.worse, values: pick(sc.worst), estimated: true }); }
    out.push({ kind: 'line', id: `fc-${k}`, title: `Forecast: ${title} (${fc.horizon ?? labels.length} months)`, unit, currency: unit === 'money' ? currency : undefined, labels, series: series.filter((x) => ok(x.values)),
      note: `Estimate (${String(s.method || 'method not stated')}); reliability: ${String(s.reliability || 'indicative')}. The range comes from past forecast errors; it is not a confidence level. Simulation, not saved data.` });
  }
  return out;
}

// ------------------------------------------------------------------ the module chart set, v2
const KPI_REV = /^revenue$/i, KPI_COST = /^costs$/i;
/** Cards: when both Revenue and Costs cards carry a change, a cost increase below revenue growth is not red (shared rule with the insight table). */
export function contextCards(c: CardsSpec): CardsSpec {
  const rev = c.cards.find((k) => KPI_REV.test(k.label)), cost = c.cards.find((k) => KPI_COST.test(k.label));
  if (!rev || !cost || rev.changePct == null || cost.changePct == null) return c;
  const rows = contextualDirections([{ label: 'Revenue', previous: null, current: null, change: null, changePct: rev.changePct, direction: 'better' }, { label: 'Costs', previous: null, current: null, change: null, changePct: cost.changePct, direction: cost.direction || 'unknown' }]);
  const dir = rows[1].direction; if (dir === cost.direction) return c;
  return { ...c, cards: c.cards.map((k): Card => (k === cost ? { ...k, direction: dir, text: `${k.text ?? ''}${rows[1].note ? `; ${rows[1].note}` : ''}` } : k)) };
}

/** What the Results screen and the PDF draw for a module: v1 charts + v2 additions, then de-duplicated, with one unit per axis. */
export function managementChartsV2(moduleId: string, result: Row, rows: Row[], ctx?: MgmtContext, currency?: string): MgmtChart[] {
  if (!result || result.available === false) return [];
  let out: MgmtChart[] = managementCharts(moduleId, result, rows, ctx, currency).map((c) => (c.kind === 'cards' ? contextCards(c) : c));
  const cur = currency || String(rows.find((r) => r.currency)?.currency || '') || undefined;
  if (moduleId === 'risk') {
    const app = distressApplicability(result);
    if (!app.applicable) out = out.filter((c) => c.id !== 'risk-gauge' && c.id !== 'risk-zyear').concat({ kind: 'table', id: 'risk-na', title: 'Altman / Zmijewski distress models', columns: ['Status', 'Reason'], rows: [['Not applicable', app.reason || '']], note: 'These models are not applied to banks, insurers or other specialised financial institutions.' });
    const g = healthGauges(result); const at = out.findIndex((c) => c.id === 'risk-gauge');
    out.splice(at >= 0 ? at + 1 : 1, 0, ...g);
  }
  if (moduleId === 'cashflow') out.push(...cashflowCharts(result, rows, cur));
  return dedupCharts(out.flatMap((c) => (c.kind === 'bars' || c.kind === 'line' ? (splitMixedUnits(c) as MgmtChart[]) : [c])));
}
