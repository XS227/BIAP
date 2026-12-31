import { CSS, LOGO_SVG, chartHtml, clean, esc, footer, insightHtml, keyTables, list } from './smb-export.ts';
import { directionColor, formatValue, unitOf, type Card, type ChartSpec, type Insight, type MgmtChart } from './smb-charts-data.ts';
import { forecastCharts, riskHeatmap, sectorComparisonCharts } from './smb-charts-v2.ts';
import { CONFIRMED_LABEL, POSSIBLE_LABEL, evidenceLine, insightView, itemOf, rowChange, rowValue, type InsightView, type Item } from './smb-insights-model.ts';
import { changeLabel, dedupCharts } from './smb-semantics.ts';

/** Management Report V2 (0.3.36). Pure HTML builders: every figure is printed from the SAME data objects and the SAME formatters the screens use (formatValue, rowValue, rowChange, chart specs); nothing is recomputed here.
 *  Two options: 'executive' (cover, dashboard, key findings, financial health, top actions, data quality: about 3-5 pages) and 'detailed' (all selected modules and all required sections). A section without content is left out, never printed as a bare heading. */
type Any = Record<string, any>;
export type ReportKind = 'executive' | 'detailed';
export type CompanyType = 'smb' | 'private' | 'listed';
export const TYPE_LABEL: Record<CompanyType, string> = { smb: 'Small & Medium Business (SMB)', private: 'Private Company (Non-listed)', listed: 'Publicly Listed Company' };
export type ReportModule = { id: string; title: string; insight: Insight | null; sections?: { title: string; rows: { label: string; value: string }[] }[]; charts?: MgmtChart[]; currency?: string; /** risk module only: result.financialIntelligence of the same compute call the screen shows */ financialIntelligence?: Any };
export type ReportInput = {
  kind: ReportKind; generated: string; notice: string; sample?: boolean; currency?: string;
  company: { name: string; type?: CompanyType; sector?: string; currency?: string; listing?: { country?: string; exchange?: string; ticker?: string; isin?: string; name?: string } | null };
  modules: ReportModule[]; selected?: string[]; advisor?: Any | null; forecast?: Any | null; listed?: Any | null; titleOf?: (id: string) => string;
};

const str = (v: unknown) => (typeof v === 'string' ? v.trim() : typeof v === 'number' && Number.isFinite(v) ? String(v) : '');
const arr = (v: unknown): any[] => (Array.isArray(v) ? v : []);
const num = (v: unknown): number | null => { if (v === null || v === undefined || v === '') return null; const n = Number(v); return Number.isFinite(n) ? n : null; };

export const REPORT_CSS = `${CSS}
.cover{height:252mm;display:flex;flex-direction:column;justify-content:center;border-left:8px solid #1d4ed8;padding-left:22px;break-after:page;page-break-after:always;overflow:hidden}
.cover h1{font-size:30px;margin:14px 0 4px;color:#1e3a8a}.cover .sub{font-size:15px;color:#334155;margin:2px 0}.cover .meta2{margin-top:26px;font-size:12px;color:#475569;line-height:1.7}
.tiles{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0}.tile{flex:1 1 23%;min-width:118px;border:1px solid #e2e8f0;border-radius:8px;padding:6px 8px;break-inside:avoid;page-break-inside:avoid}
.tile .l{font-size:9.5px;color:#64748b}.tile .v{font-size:15px;font-weight:bold;margin:1px 0}.tile .s{font-size:9.5px}
.sec{margin:5px 0;padding:7px}h2{margin:10px 0 4px}h3{margin:0 0 4px}.chart{margin:5px 0;padding:7px}svg{max-height:200px}
.lg{font-size:9.5px;color:#475569;margin:2px 0}.lg b{display:inline-block;border-radius:3px;padding:0 4px;color:#fff;margin-right:3px}
.two{display:flex;gap:8px}.two>div{flex:1;min-width:0}.small{font-size:10px}`;

// ------------------------------------------------------------------ small pieces
const tag = (text: string, color: string) => `<span class="b" style="background:${color}">${esc(text)}</span>`;
export const ORIGIN: Record<string, { label: string; color: string }> = { official: { label: 'Official statement', color: '#1d4ed8' }, market: { label: 'Market data', color: '#0f766e' }, manual: { label: 'Your internal data', color: '#7c3aed' }, calculated: { label: 'Calculated', color: '#15803d' }, estimated: { label: 'Estimated', color: '#b45309' }, unavailable: { label: 'Not available', color: '#64748b' } };
const legend = (keys: string[]) => `<p class="lg">${keys.map((k) => tag(ORIGIN[k].label, ORIGIN[k].color)).join(' ')}</p>`;
/** A section is printed only when it has real content. */
const section = (title: string, body: string) => (body.replace(/<[^>]*>/g, '').trim().length > 0 ? `<h2>${esc(title)}</h2>${body}` : '');

export type Tile = { label: string; value: string; sub: string; color: string; basis: string };
const tileHtml = (t: Tile) => `<div class="tile"><div class="l">${esc(t.label)}</div><div class="v">${esc(t.value)}</div><div class="s" style="color:${t.color}">${esc(t.sub)}</div><div class="s n">${esc(t.basis)}</div></div>`;
const cardTile = (k: Card, module: string): Tile | null => {
  if (k.value === null || k.value === undefined) return null;
  const ch = k.previous ? changeLabel(k.unit, k.previous.value, k.value) : null;
  return { label: k.label, value: formatValue(k.value, k.unit, k.currency), color: k.direction ? directionColor(k.direction) : '#475569',
    sub: [k.period ? k.period : '', ch && ch.kind !== 'none' ? `${ch.text} vs ${formatValue(k.previous!.value, k.unit, k.currency, true)}${k.previous!.period ? ` (${k.previous!.period})` : ''}` : ''].filter(Boolean).join(' · ') || ' ', basis: `Calculated · ${module}` };
};
const KPI_TILES = /^(revenue|revenue minus entered costs|profit margin|customers)$/i;

/** Executive dashboard tiles. Each value is a formatted number from the same data the screens show: the KPI period-comparison rows (insights), the key-figure cards and the gauge charts of the modules, and the public market data of a listed company. */
export function dashboardTiles(input: ReportInput): Tile[] {
  const tiles: Tile[] = []; const mod = (id: string) => input.modules.find((m) => m.id === id);
  const kv = insightView(mod('kpi')?.insight);
  if (kv?.comparison.available) for (const r of kv.comparison.rows.filter((x) => KPI_TILES.test(x.label)).slice(0, 4)) {
    if (r.current === null || r.current === undefined) continue;
    tiles.push({ label: `${r.label}${kv.comparison.currentLabel ? ` (${kv.comparison.currentLabel})` : ''}`, value: rowValue(r.current, r, kv.currency), color: directionColor(r.direction), sub: r.previous === null || r.previous === undefined ? 'no previous period' : `${rowChange(r)} vs ${rowValue(r.previous, r, kv.currency)}`, basis: 'Calculated · KPI' });
  }
  for (const m of input.modules) for (const c of (m.charts || []) as MgmtChart[]) {
    if (c.kind === 'gauge' && /^risk-gauge/.test(c.id)) tiles.push({ label: c.title.replace(/\s*\(\d{4}.*\)$/, ''), value: c.id === 'risk-gauge-solv' ? formatValue(c.value, 'pct') : c.id === 'risk-gauge-liq' ? formatValue(c.value, 'x') : formatValue(c.value, 'num'), color: c.zones.find((z) => c.value >= z.from && c.value < z.to)?.color || '#475569', sub: c.zones.find((z) => c.value >= z.from && c.value <= z.to)?.label || '', basis: 'Calculated · screening signal, not a guarantee' });
  }
  const want: [string, RegExp][] = [['cashflow', /closing cash|cash runway|net cash/i], ['behavior', /weighted by cohort size/i], ['unit_economics', /^(ltv : cac|churn)/i]];
  for (const [id, re] of want) for (const c of (mod(id)?.charts || []) as MgmtChart[]) if (c.kind === 'cards') for (const k of c.cards.filter((x) => re.test(x.label)).slice(0, 2)) { const t = cardTile(k, mod(id)!.title); if (t) tiles.push(t); }
  const cf = (mod('cashflow')?.charts || []).find((c) => c.kind === 'line' && c.id === 'cf-balance') as Extract<ChartSpec, { kind: 'line' }> | undefined;
  const closing = cf?.series.find((s) => /closing/i.test(s.name)); const li = closing ? [...closing.values].map((v, i) => [v, i] as const).filter(([v]) => v !== null).pop() : undefined;
  if (cf && closing && li) tiles.push({ label: `Closing cash (${cf.labels[li[1]]})`, value: formatValue(li[0], 'money', cf.currency), color: '#475569', sub: ' ', basis: 'Calculated · Cash Flow' });
  const pub = input.listed;
  if (pub && input.company.type === 'listed') {
    const p = pub.market?.price, mc = pub.market?.marketCap;
    if (num(p?.value) !== null) tiles.push({ label: 'Share price', value: formatValue(num(p.value), 'money', str(p.currency) || undefined), color: '#0f766e', sub: [str(p.asOf), srcOf(p.source)].filter(Boolean).join(' · ') || ' ', basis: 'Market data' });
    if (num(mc?.value) !== null) tiles.push({ label: 'Market capitalisation', value: formatValue(num(mc.value), 'money', str(mc.currency) || undefined, true), color: '#0f766e', sub: [str(mc.asOf), srcOf(mc.source)].filter(Boolean).join(' · ') || ' ', basis: 'Market data' });
  }
  const seen = new Set<string>(); return tiles.filter((t) => (seen.has(`${t.label}|${t.value}`) ? false : (seen.add(`${t.label}|${t.value}`), true)));
}

// ------------------------------------------------------------------ chart de-duplication across the whole report
class Printer {
  private done: MgmtChart[] = [];
  /** Only charts not already printed elsewhere in this report (same id, title or plotted values). */
  fresh(charts: MgmtChart[]): MgmtChart[] {
    const merged = dedupCharts([...this.done, ...charts]); const out = merged.slice(this.done.length); this.done = merged; return out;
  }
  charts(charts: MgmtChart[], pick?: (c: MgmtChart) => boolean): string {
    const f = this.fresh(charts.filter((c) => c.kind !== 'cards' && c.kind !== 'bullet' && (!pick || pick(c))));
    return f.map((c) => chartHtml(c as ChartSpec)).join('');
  }
  /** All key-figure cards of the given charts in ONE block (a module has several small card groups after sparse-data adaptation). */
  cards(charts: MgmtChart[], title = 'Key figures', max = 99): string {
    const f = this.fresh(charts.filter((c) => c.kind === 'cards'));
    const tiles = f.flatMap((c) => (c.kind === 'cards' ? c.cards.map((k) => cardTile(k, '')).filter((t): t is Tile => t !== null).map((t) => tileHtml({ ...t, basis: 'Calculated' })) : [])).slice(0, max);
    const notes = [...new Set(f.map((c) => (c.kind === 'cards' ? c.note : undefined)).filter(Boolean))] as string[];
    return tiles.length ? `<div class="sec"><h3>${esc(title)}</h3><div class="tiles">${tiles.join('')}</div>${notes.length ? `<p class="n">${notes.map(esc).join(' ')}</p>` : ''}</div>` : '';
  }
}

// ------------------------------------------------------------------ advisor v2 (defensive)
export type Horizon = { key: 'immediate' | 'next30' | 'next90' | 'longTerm'; title: string; items: Item[] };
const HZ: [Horizon['key'], string][] = [['immediate', 'Immediate (now)'], ['next30', 'Next 30 days'], ['next90', 'Next 90 days'], ['longTerm', 'Long term']];
/** Four horizons from advisor v2 `actions`; falls back to the 0.3.35 plan (short/medium/long) and then to the module insights' recommended actions. */
export function actionHorizons(adv: Any | null | undefined, views: InsightView[]): Horizon[] {
  const a = adv?.actions; let h: Horizon[];
  if (a && typeof a === 'object' && !Array.isArray(a) && HZ.some(([k]) => Array.isArray(a[k]))) h = HZ.map(([k, t]) => ({ key: k, title: t, items: arr(a[k]).map((x) => itemOf(x, adv?.currency)).filter((x): x is Item => x !== null) }));
  else if (adv && (arr(adv.planShortTerm).length || arr(adv.planMedium).length || arr(adv.planLong).length)) {
    const m = (xs: any[]) => xs.map((x) => itemOf(x, adv.currency)).filter((x): x is Item => x !== null);
    h = [{ key: 'immediate', title: HZ[0][1], items: [] }, { key: 'next30', title: HZ[1][1], items: m(arr(adv.planShortTerm)) }, { key: 'next90', title: HZ[2][1], items: m(arr(adv.planMedium)) }, { key: 'longTerm', title: HZ[3][1], items: m(arr(adv.planLong)) }];
  } else h = [{ key: 'immediate', title: HZ[0][1], items: [] }, { key: 'next30', title: HZ[1][1], items: views.flatMap((v) => v.actions.filter((x) => x.horizon === 'short')) }, { key: 'next90', title: HZ[2][1], items: [] }, { key: 'longTerm', title: HZ[3][1], items: views.flatMap((v) => v.actions.filter((x) => x.horizon !== 'short')) }];
  const seen = new Set<string>();
  return h.map((x) => ({ ...x, items: x.items.filter((i) => (seen.has(i.text) ? false : (seen.add(i.text), true))) }));
}
const itemsHtml = (xs: Item[], max = 99, ev = 3) => (xs.length ? list(xs.slice(0, max).map((i) => `${i.severity ? `<b style="color:${i.severity === 'high' ? '#b91c1c' : i.severity === 'medium' ? '#b45309' : '#475569'}">${esc(i.severity.toUpperCase())}</b> ` : ''}${esc(i.text)}${i.basis ? ` ${tag(i.basis, ORIGIN[i.basis]?.color || '#64748b')}` : ''}${ev && i.detail ? `<div class="n">${esc(i.detail)}</div>` : ''}${i.evidence.slice(0, ev).map((e) => `<div class="ev">${esc(e)}</div>`).join('')}${ev && i.kpi ? `<div class="ev">KPI to watch: ${esc(i.kpi)}${i.direction ? ` (expected: ${esc(i.direction)})` : ''}</div>` : ''}${ev && i.limitations ? `<div class="ev">Limitation: ${esc(i.limitations)}</div>` : ''}${ev && i.detail ? '' : ''}`)) : '');
export function actionPlanHtml(hs: Horizon[], max = 99, ev = 3): string {
  return hs.filter((h) => h.items.length).map((h) => `<div class="sec"><h3>${esc(h.title)}</h3>${itemsHtml(h.items, max, ev)}</div>`).join('') + (hs.some((h) => h.items.length) ? '<p class="n">Options to weigh, not instructions. Each action is derived by fixed rules from the data entered; the evidence lines show which figures it rests on.</p>' : '');
}
/** Ranked management priorities and conflicting signals from the advisor coordination layer (v2). */
export function coordinationHtml(adv: Any | null | undefined): string {
  const co = adv?.coordination && typeof adv.coordination === 'object' ? adv.coordination : adv || {};
  const pri = arr(co.priorities ?? co.managementPriorities).map((x) => itemOf(x, adv?.currency)).filter((x): x is Item => x !== null);
  const con = arr(co.conflictingSignals ?? co.conflicts ?? adv?.conflicts).map((x) => itemOf(x, adv?.currency)).filter((x): x is Item => x !== null);
  const rel = arr(co.relationships ?? adv?.relationships).map((x) => itemOf(x, adv?.currency)).filter((x): x is Item => x !== null);
  return (pri.length ? `<div class="sec"><h3>Management priorities (ranked)</h3>${itemsHtml(pri, 6)}</div>` : '') + (con.length ? `<div class="sec"><h3>Conflicting signals</h3>${itemsHtml(con, 6)}</div>` : '') + (rel.length ? `<div class="sec"><h3>Relationships between areas</h3>${itemsHtml(rel, 6)}</div>` : '');
}
export function componentsHtml(adv: Any | null | undefined): string {
  const cs = arr(adv?.components).filter((c) => c && typeof c === 'object' && str(c.title));
  if (!cs.length) return '';
  return `<div class="sec"><h3>Analytical components</h3><table><tr><th>Component</th><th>Status</th><th>Findings</th></tr>${cs.map((c) => `<tr><td>${esc(c.title)}</td><td>${c.status === 'cannot_assess' ? '<b>Cannot assess</b> (data missing; not low risk)' : esc(str(c.status) || '—')}</td><td>${arr(c.findings).map((f) => itemOf(f, adv?.currency)?.text).filter(Boolean).slice(0, 3).map((t) => esc(t)).join('<br/>') || '—'}</td></tr>`).join('')}</table></div>`;
}

// ------------------------------------------------------------------ financial health, market, forecast, data quality
type Flat = { name: string; value: string; basis: string; formula: string; period: string };
/** Flattens the `financialIntelligence` block (metric objects {value|null, unit, basis, formula, period, available}) into table rows. Applicability notes are kept. */
export function flattenFinIntel(fi: Any | null | undefined): { rows: Flat[]; notes: string[] } {
  const rows: Flat[] = [], notes: string[] = [];
  const walk = (o: any, path: string[], depth: number) => {
    if (!o || typeof o !== 'object' || depth > 3) return;
    if (o.applicable === false) { notes.push(`${path.join(' › ')}: not applicable${str(o.reason) ? ` – ${str(o.reason)}` : ''}${str(o.reference) ? ` (${str(o.reference)})` : ''}`); return; }
    if ('value' in o && (typeof o.value === 'number' || o.value === null)) {
      const unit = unitOf(str(o.unit)); const v = o.value === null || o.available === false ? `Not available${str(o.reason) ? ` (${str(o.reason)})` : ''}` : formatValue(o.value, unit, /^[A-Z]{3}$/.test(str(o.unit)) ? str(o.unit) : undefined);
      rows.push({ name: str(o.label) || str(o.name) || path[path.length - 1].replace(/_/g, ' '), value: v, basis: str(o.basis), formula: str(o.formula), period: str(o.period) }); return;
    }
    if (Array.isArray(o)) { o.forEach((x, i) => walk(x, [...path, String(x?.id || x?.name || i)], depth + 1)); return; }
    for (const [k, v] of Object.entries(o)) if (v && typeof v === 'object') walk(v, [...path, k], depth + 1);
  };
  if (fi && typeof fi === 'object') walk(fi, [], 0);
  return { rows: rows.slice(0, 30), notes };
}
export function healthHtml(input: ReportInput, P: Printer, detail: boolean): string {
  const risk = input.modules.find((m) => m.id === 'risk'); if (!risk || !risk.insight?.available) return '';
  const ch = (risk.charts || []) as MgmtChart[];
  const gauges = ch.filter((c) => c.kind === 'gauge'); const rest = detail ? ch.filter((c) => c.kind !== 'gauge' && c.kind !== 'cards') : ch.filter((c) => c.id === 'risk-zyear' || c.id === 'risk-na');
  const v = insightView(risk.insight);
  return P.cards(ch, 'Financial health: key figures', detail ? 99 : 6) + `<div class="two">${P.fresh(gauges).map((g) => `<div>${chartHtml(g as ChartSpec)}</div>`).join('')}</div>` + P.charts(rest)
    + (v?.risks.length ? `<div class="sec"><h3>Risk indicators ${tag(CONFIRMED_LABEL, '#15803d')}</h3>${itemsHtml(v.risks, detail ? 8 : 3)}</div>` : '')
    + (detail && risk.financialIntelligence ? (() => { const f = flattenFinIntel(risk.financialIntelligence); return (f.rows.length ? `<div class="sec"><h3>Financial intelligence (calculated or provider figures)</h3><table><tr><th>Metric</th><th>Value</th><th>Basis</th><th>Period</th><th>Formula</th></tr>${f.rows.map((r) => `<tr><td>${esc(r.name)}</td><td>${esc(r.value)}</td><td>${esc(r.basis || '—')}</td><td>${esc(r.period || '—')}</td><td class="small">${esc(r.formula || '—')}</td></tr>`).join('')}</table></div>` : '') + (f.notes.length ? `<div class="sec"><h3>Model applicability</h3>${list(f.notes.map(esc))}</div>` : ''); })() : '')
    + '<p class="n">Z″ and the liquidity and solvency bands are screening signals, not a guarantee against bankruptcy.</p>';
}
const srcOf = (v: any): string => (typeof v === 'string' ? v : v && typeof v === 'object' ? [v.provider, v.name, v.type].find((x: unknown) => typeof x === 'string' && x)?.toString().replace(/_/g, ' ') || '' : '');
const provenance = (x: Any | undefined | null) => (x && typeof x === 'object' ? [srcOf(x.source) ? `Source: ${srcOf(x.source)}` : '', str(x.period) ? `Period: ${str(x.period)}` : str(x.asOf) ? `As of: ${str(x.asOf)}` : '', str(x.retrievedAt) ? `Retrieved: ${str(x.retrievedAt).slice(0, 10)}` : '', str(x.currency) ? `Currency: ${str(x.currency)}` : ''].filter(Boolean).join(' · ') : '');
const STMT_KEYS = ['revenue', 'operating_income', 'net_income', 'total_assets', 'total_liabilities', 'total_equity', 'operating_cash_flow', 'cash'];
/** Public market analysis of a listed company. Official statements, market data, calculated ratios and public signals are kept apart and each dataset prints source, period, retrieval date and currency. */
export function marketHtml(input: ReportInput, P: Printer, compact = false): string {
  const pub = input.listed; if (!pub || input.company.type !== 'listed') return '';
  const parts: string[] = [];
  const m = pub.market || {};
  const rowsM: string[] = [];
  const add = (label: string, x: Any | undefined, short = false) => { if (x && num(x.value) !== null) rowsM.push(`<tr><td>${esc(label)}</td><td><b>${esc(formatValue(num(x.value), 'money', str(x.currency) || undefined, short))}</b></td><td class="small">${esc(provenance(x) || '—')}</td></tr>`); };
  add('Share price', m.price); add('Market capitalisation', m.marketCap, true);
  const perf = m.performance && typeof m.performance === 'object' ? Object.entries(m.performance).filter(([, v]) => num(v) !== null).map(([k, v]) => `<tr><td>Share performance ${esc(k)}</td><td><b>${esc(formatValue(num(v), 'pct'))}</b></td><td class="small">Market data${str(m.price?.asOf) ? `, as of ${esc(str(m.price.asOf))}` : ''}</td></tr>`) : [];
  if (rowsM.length || perf.length) parts.push(`<div class="sec"><h3>Market data ${tag(ORIGIN.market.label, ORIGIN.market.color)}</h3><table><tr><th>Item</th><th>Value</th><th>Provenance</th></tr>${rowsM.join('')}${perf.join('')}</table></div>`);
  const ann: Any[] = arr(pub.statements?.annual).slice(0, 5);
  if (ann.length) parts.push(`<div class="sec"><h3>Official annual statements ${tag(ORIGIN.official.label, ORIGIN.official.color)}</h3><table><tr><th>Period</th>${STMT_KEYS.map((k) => `<th>${esc(k.replace(/_/g, ' '))}</th>`).join('')}</tr>${ann.map((s) => `<tr><td>${esc(str(s.period))}</td>${STMT_KEYS.map((k) => `<td>${num(s.items?.[k]) === null ? 'Not available' : esc(formatValue(num(s.items[k]), 'money', undefined, true))}</td>`).join('')}</tr>`).join('')}</table><p class="n">A missing item is not zero.</p>${list(ann.map((s) => esc(`${str(s.period)}: ${provenance(s) || 'provenance not stated'}`)))}</div>`);
  const ratios = pub.ratios && typeof pub.ratios === 'object' ? Object.entries(pub.ratios) : [];
  if (ratios.length) parts.push(`<div class="sec"><h3>Valuation ratios</h3><table><tr><th>Ratio</th><th>Value</th><th>Basis</th></tr>${ratios.map(([k, r]: [string, any]) => `<tr><td>${esc(k.toUpperCase() === 'EPS' || k === 'pe' || k === 'pb' ? ({ eps: 'EPS', pe: 'P/E', pb: 'P/B' } as Any)[k] : ({ evEbitda: 'EV/EBITDA', dividendYield: 'Dividend yield' } as Any)[k] || k)}</td><td>${r?.unavailable || num(r?.value) === null ? `Not available${str(r?.reason) ? ` (${esc(str(r.reason))})` : ''}` : `<b>${esc(formatValue(num(r.value), k === 'dividendYield' ? 'pct' : k === 'eps' ? 'money' : 'x'))}</b>`}</td><td>${r?.basis ? tag(r.basis === 'calculated' ? 'Calculated' : 'Provider figure', r.basis === 'calculated' ? '#15803d' : '#475569') : ''}${str(r?.period) ? ` <span class="n">${esc(str(r.period))}</span>` : ''}</td></tr>`).join('')}</table></div>`);
  if (!compact) parts.push(P.charts(sectorComparisonCharts(pub, str(m.price?.currency) || undefined)));
  const sig = pub.signals; if (sig && typeof sig === 'object') { const lines = Object.entries(sig).map(([k, v]: [string, any]) => { const t = typeof v === 'string' ? v : str(v?.summary) || str(v?.label) || str(v?.verdict) || str(v?.band) || str(v?.status); return t ? `${esc(k.replace(/([A-Z])/g, ' $1').toLowerCase())}: ${esc(t)}` : ''; }).filter(Boolean); if (lines.length) parts.push(`<div class="sec"><h3>Public signals (kept separate)</h3>${list(lines)}<p class="n">Public signal – not management advice, not an investment recommendation. Internal company data is never part of public signals.</p></div>`); }
  const un = arr(pub.unavailable); if (un.length) parts.push(`<div class="sec"><h3>Not available ${tag(ORIGIN.unavailable.label, ORIGIN.unavailable.color)}</h3>${list(un.map((u) => esc(typeof u === 'string' ? u : `${str(u?.item)}${str(u?.reason) ? `: ${str(u.reason)}` : ''}`)))}</div>`);
  return parts.some((p) => p.trim()) ? legend(['official', 'market', 'manual', 'calculated', 'estimated', 'unavailable']) + parts.join('') : '';
}
export function forecastHtml(input: ReportInput, P: Printer, detail: boolean): string {
  const fc = input.forecast; const S = fc?.series; if (!S || typeof S !== 'object') return '';
  const rows = Object.entries(S).filter(([, s]: [string, any]) => s && typeof s === 'object').map(([k, s]: [string, any]) => `<tr><td>${esc(k)}</td><td>${s.status === 'available' ? 'Available' : `<b>Withheld</b>: ${esc(str(s.reason) || 'not enough reliable history')}`}</td><td>${esc(str(s.reliability) || '—')}</td><td>${esc(str(s.method) || '—')}</td><td>${num(s.backtest?.mape) === null ? '—' : esc(formatValue(num(s.backtest.mape), 'pct'))}</td></tr>`).join('');
  if (!rows) return '';
  const asm = [...new Set(Object.values(S).flatMap((s: any) => arr(s?.assumptions).map(str)).filter(Boolean))], lim = [...new Set(Object.values(S).flatMap((s: any) => arr(s?.limitations).map(str)).filter(Boolean))];
  const be = fc?.breakEven; const sens = arr(fc?.sensitivity);
  return `<p class="n">Forecasts are ${tag(ORIGIN.estimated.label, ORIGIN.estimated.color)} simulations from your own history; they never change saved data. Horizon: ${esc(String(fc?.horizon ?? '—'))} months.</p>`
    + `<div class="sec"><h3>Forecast series</h3><table><tr><th>Series</th><th>Status</th><th>Reliability</th><th>Method</th><th>Backtest error (MAPE)</th></tr>${rows}</table></div>`
    + P.charts(forecastCharts(fc, input.currency), (c) => detail || c.id === 'fc-revenue' || c.id === 'fc-cashflow')
    + (be && !be.unavailable && typeof be === 'object' ? `<div class="sec"><h3>Break-even</h3>${list(Object.entries(be).filter(([, v]) => typeof v === 'number' || typeof v === 'string').map(([k, v]) => `${esc(k.replace(/([A-Z])/g, ' $1').toLowerCase())}: ${esc(typeof v === 'number' ? formatValue(v, 'num') : String(v))}`))}</div>` : be?.unavailable ? `<p class="n">Break-even: not available${str(be.reason) ? ` (${esc(str(be.reason))})` : ''}.</p>` : '')
    + (detail && sens.length ? `<div class="sec"><h3>Sensitivity (what-if, simulation)</h3><table><tr><th>Driver</th><th>Change</th><th>Effect</th></tr>${sens.map((s: any) => `<tr><td>${esc(str(s.driver))}</td><td>${num(s.deltaPct) === null ? '—' : esc(formatValue(num(s.deltaPct), 'pct'))}</td><td>${num(s.effect) === null ? '—' : esc(formatValue(num(s.effect), unitOf(str(s.unit)), input.currency))}</td></tr>`).join('')}</table></div>` : '')
    + (asm.length ? `<div class="sec"><h3>Assumptions</h3>${list(asm.map(esc))}</div>` : '') + (lim.length ? `<div class="sec"><h3>Forecast limitations</h3>${list(lim.map(esc))}</div>` : '') + (arr(fc?.notes).length ? `<p class="n">${arr(fc?.notes).map((n) => esc(str(n))).join(' ')}</p>` : '');
}
export function sourcesHtml(input: ReportInput): string {
  const rows: string[] = [];
  for (const m of input.modules) { const v = insightView(m.insight); if (!v?.available) continue; rows.push(`<tr><td>${esc(m.title)}</td><td>${esc(v.source || '—')}</td><td>${esc(v.periodLabel || '—')}</td><td>${esc(v.currency || '—')}</td><td>${esc(v.quality?.level || '—')}</td></tr>`); }
  const pub = input.listed; if (pub && input.company.type === 'listed') {
    for (const s of arr(pub.statements?.annual).slice(0, 3)) rows.push(`<tr><td>Official annual statement</td><td>${esc(srcOf(s.source) || '—')}</td><td>${esc(str(s.period) || '—')} · retrieved ${esc(str(s.retrievedAt).slice(0, 10) || '—')}</td><td>${esc(str(s.currency) || '—')}</td><td>Official</td></tr>`);
    const p = pub.market?.price; if (p) rows.push(`<tr><td>Market price</td><td>${esc(srcOf(p.source) || '—')}</td><td>as of ${esc(str(p.asOf) || '—')} · retrieved ${esc(str(p.retrievedAt).slice(0, 10) || '—')}</td><td>${esc(str(p.currency) || '—')}</td><td>Market</td></tr>`);
  }
  return rows.length ? `<div class="sec"><table><tr><th>Data</th><th>Source</th><th>Reporting period / date</th><th>Currency</th><th>Quality / kind</th></tr>${rows.join('')}</table><p class="n">Generated ${esc(input.generated)}. Internal data you entered and public data are labelled separately; internal data is never mixed into public datasets.</p></div>` : '';
}
export function qualityHtml(views: { title: string; v: InsightView }[], detail: boolean): string {
  const q = views.filter((x) => x.v.available);
  const rows = q.map(({ title, v }) => `<tr><td>${esc(title)}</td><td>${esc(v.quality?.level || 'not stated')}</td><td>${esc(v.quality?.completeness || '—')}</td><td>${esc(v.quality?.source || '—')}</td><td>${esc(v.quality?.support || v.quality?.confidence || '—')}</td><td class="small">${esc((v.quality?.factors || []).slice(0, detail ? 6 : 2).join('; ') || '—')}</td></tr>`).join('');
  const miss = [...new Set(q.flatMap(({ title, v }) => v.missing.map((m) => `${title}: ${m.text}`)))];
  return (rows ? `<div class="sec"><table><tr><th>Module</th><th>Quality</th><th>Input completeness</th><th>Source reliability</th><th>Analytical support</th><th>Factors</th></tr>${rows}</table></div>` : '') + (miss.length ? `<div class="sec"><h3>Missing information</h3>${list(miss.slice(0, detail ? 30 : 8).map(esc))}</div>` : '');
}
export const METHODOLOGY = ['Every figure is calculated with fixed formulas from the data entered or imported; there is no external AI and no data leaves the company workspace for the interpretation.', 'Labels: Official statement, Market data, Your internal data, Calculated, Estimated, Not available. A missing value is shown as missing, never as zero.', 'Findings combine several metrics (for example revenue growth against cost growth); possible explanations are hypotheses and are labelled as such.', 'Forecasts are deterministic simulations (trend and seasonal methods chosen by a back-test on your own history); the range shows past forecast error, not a confidence level.'];
export const LIMITATIONS = ['Results only reflect the data entered or retrieved; entered costs may be incomplete, so revenue minus entered costs is not an accounting profit.', 'Z″, liquidity and solvency bands are screening signals, not a guarantee. Bankruptcy models are not applied to banks, insurers and other specialised financial institutions.', 'Customer acquisition cost, retention, marketing performance and similar internal metrics are shown only when you entered them; they are not available from public filings and are never estimated for listed companies.', 'Correlation is not causation: possible explanations are not confirmed causes. Recommendations are options to weigh, not instructions, and not investment advice.', 'Public data is shown as retrieved from the provider on the stated date and may be delayed or restated.'];

// ------------------------------------------------------------------ the two reports
const cover = (input: ReportInput, title: string, sub: string, cur?: string, period?: string) => `<div class="cover">${LOGO_SVG}<h1>${esc(title)}</h1><div class="sub">${esc(input.company.name || 'My Company')}</div><div class="sub">${esc(TYPE_LABEL[input.company.type || 'smb'])}${input.company.sector ? ` · ${esc(input.company.sector)}` : ''}</div>
  <div class="meta2">${esc(sub)}<br/>Generated: ${esc(input.generated)}${period ? `<br/>Analysis period: ${esc(period)}` : ''}${cur ? `<br/>Currency: ${esc(cur)}` : ''}<br/>Modules analysed: ${input.modules.filter((m) => m.insight?.available).length} of ${input.modules.length}</div>${input.sample ? '<div style="margin-top:14px"><span class="tag">DEMO / SAMPLE DATA</span> <span class="n">fictional figures, not a real company</span></div>' : ''}
  <p class="n" style="margin-top:28px;max-width:420px">${esc(input.notice)}</p></div>`;

function context(input: ReportInput) {
  const views = input.modules.map((m) => ({ id: m.id, title: m.title, v: insightView(m.insight) as InsightView })).filter((x) => x.v);
  const done = views.filter((x) => x.v.available);
  const period = [...new Set(done.map((x) => x.v.periodLabel).filter(Boolean))].join('; ') || undefined;
  const cur = input.currency || done.find((x) => x.v.currency)?.v.currency || input.company.currency || undefined;
  return { views, done, period, cur };
}
const findingsHtml = (input: ReportInput, done: { id: string; title: string; v: InsightView }[], max: number, ev = 3) => {
  const adv = arr(input.advisor?.keyFindings).concat(arr(input.advisor?.findings)).map((x) => itemOf(x, input.advisor?.currency)).filter((x): x is Item => x !== null);
  const pri = adv.filter((f) => f.severity === 'high' || f.severity === 'medium').slice(0, max);
  const fromMods = done.flatMap(({ title, v }) => [...v.risks.slice(0, 1), ...v.positive.slice(0, 1)].map((i) => ({ ...i, text: `${title}: ${i.text}` })));
  const stmt = done.map(({ title, v }) => (v.comparison.statement ? `<b>${esc(title)}</b>: ${esc(v.comparison.statement)}` : '')).filter(Boolean);
  return (stmt.length ? `<div class="sec"><h3>Context: revenue, costs and results together ${tag(CONFIRMED_LABEL, '#15803d')}</h3>${list(stmt)}</div>` : '') + (pri.length ? `<div class="sec"><h3>Priority findings</h3>${itemsHtml(pri, max, ev)}</div>` : '')
    + (fromMods.length ? `<div class="sec"><h3>Findings by module</h3>${itemsHtml(fromMods.slice(0, max), max, 0)}</div>` : '');
};

export function executiveReportHtml(input: ReportInput): string {
  const { views, done, period, cur } = context(input); const P = new Printer();
  const hs = actionHorizons(input.advisor, done.map((x) => x.v));
  const tiles = dashboardTiles(input);
  const heat = riskHeatmap(Object.fromEntries(input.modules.filter((m) => m.insight).map((m) => [m.id, m.insight])), (id) => input.modules.find((m) => m.id === id)?.title || id, input.advisor);
  const ex = done.map(({ title, v }) => (v.executiveSummary ? `<b>${esc(title)}</b>: ${esc(v.executiveSummary)}` : '')).filter(Boolean);
  const body = cover(input, 'Executive Report', 'Management intelligence summary', cur, period)
    + section('Executive dashboard', (tiles.length ? `<div class="tiles">${tiles.map(tileHtml).join('')}</div>` : '') + (ex.length ? `<div class="sec summary"><h3>Executive summary</h3>${list(ex)}</div>` : '') + (heat ? P.charts([heat]) : ''))
    + section('Key findings', findingsHtml(input, done, 4, 0))
    + section('Financial health', healthHtml(input, P, false))
    + (input.company.type === 'listed' ? section('Market position', ((): string => { return marketHtml({ ...input, listed: input.listed ? { ...input.listed, statements: undefined, ratios: undefined, signals: undefined } : null }, P, true); })()) : '')
    + section('Top management actions', actionPlanHtml(hs, 3, 0))
    + section('Data quality and limitations', qualityHtml(views.map((x) => ({ title: x.title, v: x.v })), false) + `<div class="sec"><h3>Model limitations</h3>${list(LIMITATIONS.slice(0, 4).map(esc))}</div>`)
    + footer(input.company.name, input.generated, input.sample);
  return clean(`<!DOCTYPE html><html><head><meta charset="utf-8"/><title>${esc(`${input.company.name} – Executive Report`)}</title><style>${REPORT_CSS}</style></head><body>${input.sample ? '<div class="wm">SAMPLE DATA</div>' : ''}${body}</body></html>`);
}

/** Detailed Management Report: all selected modules. `selected` (module ids) limits the module appendix; modules without saved data are listed as not analysed. */
export function detailedReportHtml(input: ReportInput): string {
  const sel = new Set(input.selected && input.selected.length ? input.selected : input.modules.map((m) => m.id));
  const mods = input.modules.filter((m) => sel.has(m.id));
  const scoped: ReportInput = { ...input, modules: mods };
  const { views, done, period, cur } = context(scoped); const P = new Printer();
  const hs = actionHorizons(input.advisor, done.map((x) => x.v));
  const heat = riskHeatmap(Object.fromEntries(mods.filter((m) => m.insight).map((m) => [m.id, m.insight])), (id) => mods.find((m) => m.id === id)?.title || id, input.advisor);
  const tiles = dashboardTiles(scoped);
  const none = views.filter((x) => !x.v.available);
  const ex = done.map(({ title, v }) => (v.executiveSummary ? `<b>${esc(title)}</b>: ${esc(v.executiveSummary)}` : '')).filter(Boolean);
  const co = input.company; const lst = co.listing;
  const profile = `<div class="sec"><table><colgroup><col style="width:30%"/><col/></colgroup><tr><td>Company</td><td><b>${esc(co.name || 'My Company')}</b></td></tr><tr><td>Company type</td><td><b>${esc(TYPE_LABEL[co.type || 'smb'])}</b></td></tr>${co.sector ? `<tr><td>Sector</td><td>${esc(co.sector)}</td></tr>` : ''}${cur ? `<tr><td>Reporting currency</td><td>${esc(cur)}</td></tr>` : ''}${lst && (lst.ticker || lst.exchange) ? `<tr><td>Listing</td><td>${esc([lst.name, lst.ticker, lst.exchange, lst.country, lst.isin ? `ISIN ${lst.isin}` : ''].filter(Boolean).join(' · '))}</td></tr>` : ''}<tr><td>Modules in this report</td><td>${esc(mods.map((m) => m.title).join(', ') || '—')}</td></tr>${none.length ? `<tr><td>Not analysed</td><td>${esc(none.map((x) => x.title).join(', '))} <span class="n">(no saved data or not enough)</span></td></tr>` : ''}</table></div>`;
  const CUST = ['unit_economics', 'campaign', 'journey', 'voc', 'behavior'];
  const custMods = mods.filter((m) => CUST.includes(m.id) && m.insight?.available);
  const cust = custMods.map((m) => { const v = insightView(m.insight)!; return `<h3 style="margin-top:6px">${esc(m.title)}</h3>${v.executiveSummary ? `<p>${esc(v.executiveSummary)}</p>` : ''}${P.cards((m.charts || []) as MgmtChart[], 'Key figures')}${P.charts((m.charts || []) as MgmtChart[])}`; }).join('')
    + (input.company.type === 'listed' && !custMods.length ? '<p class="n">No internal customer or marketing data was entered. Customer acquisition, retention and marketing performance are not disclosed in public filings and are not estimated.</p>' : '');
  const cashM = mods.find((m) => m.id === 'cashflow' && m.insight?.available);
  const cash = cashM ? (() => { const v = insightView(cashM.insight)!; return (v.executiveSummary ? `<p>${esc(v.executiveSummary)}</p>` : '') + P.cards((cashM.charts || []) as MgmtChart[], 'Cash flow: key figures') + P.charts((cashM.charts || []) as MgmtChart[]) + (v.risks.length ? `<div class="sec"><h3>Liquidity warnings</h3>${itemsHtml(v.risks)}</div>` : ''); })() : '';
  const used = new Set(['risk', 'cashflow', ...CUST]);
  const appendix = mods.filter((m) => m.insight?.available).map((m, i) => {
    const sectionsHtml = m.sections?.length && !used.has(m.id) ? keyTables(m.sections) : '';
    const rest = used.has(m.id) ? (m.id === 'risk' ? [] : []) : (m.charts || []);
    return `<h2>${i + 1}. ${esc(m.title)}</h2>${m.insight?.sample ? '<p><span class="tag">SAMPLE</span></p>' : ''}${sectionsHtml}${P.cards(rest as MgmtChart[])}${P.charts(rest as MgmtChart[])}${insightHtml(m.insight, { withSummary: true })}`;
  }).join('');
  const body = cover(input, 'Management Report', 'Detailed Management Report', cur, period)
    + section('Executive dashboard', (tiles.length ? `<div class="tiles">${tiles.map(tileHtml).join('')}</div>` : '') + (ex.length ? `<div class="sec summary"><h3>Executive summary</h3>${list(ex)}</div>` : '') + (heat ? P.charts([heat]) : ''))
    + section('Company profile', profile)
    + section('Data sources and reporting dates', sourcesHtml(scoped))
    + section('Management findings', findingsHtml(input, done, 12) + componentsHtml(input.advisor) + coordinationHtml(input.advisor))
    + section('Financial health', healthHtml(scoped, P, true))
    + (input.company.type === 'listed' ? section('Market analysis', marketHtml(input, P)) : '')
    + section('Customer and marketing analysis', cust)
    + section('Cash flow analysis', cash)
    + section('Forecasts and selected scenarios', forecastHtml(scoped, P, true))
    + section('Prioritised management action plan', actionPlanHtml(hs))
    + (appendix ? `<div class="pg"></div>` + section('Module detail', '<p class="n">Per-module tables, charts and the eleven interpretation sections. Figures already shown above are not repeated.</p>') + appendix : '')
    + section('Data quality and methodology', qualityHtml(views.map((x) => ({ title: x.title, v: x.v })), true) + `<div class="sec"><h3>Methodology</h3>${list(METHODOLOGY.map(esc))}</div>`)
    + section('Model limitations', `<div class="sec">${list([...LIMITATIONS, ...new Set(done.flatMap((x) => x.v.limitations))].map(esc))}</div>`)
    + footer(input.company.name, input.generated, input.sample);
  return clean(`<!DOCTYPE html><html><head><meta charset="utf-8"/><title>${esc(`${input.company.name} – Detailed Management Report`)}</title><style>${REPORT_CSS}</style></head><body>${input.sample ? '<div class="wm">SAMPLE DATA</div>' : ''}${body}</body></html>`);
}
export const buildReportHtml = (input: ReportInput): string => (input.kind === 'executive' ? executiveReportHtml(input) : detailedReportHtml(input));
export { evidenceLine, POSSIBLE_LABEL };
