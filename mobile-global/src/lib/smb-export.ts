import { advisorViewModel, BASIS_COLOR, BASIS_LABEL, RELIABILITY_COLOR, RELIABILITY_LABEL } from './smb-advisor-format.ts';
import { directionColor, directionWord, formatValue, unitOf, type ChartSpec, type Insight } from './smb-charts-data.ts';

/** A printable report (HTML) of the results and charts, for "Export PDF". Pure: it only formats what it is given. */
const esc = (s: unknown) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c] as string));

function svgXY(c: Extract<ChartSpec, { kind: 'bars' | 'line' }>): string {
  const W = 520, Hh = 170, L = 46, B = 22;
  const vals = c.series.flatMap((s) => s.values).filter((v): v is number => v !== null);
  const lo = Math.min(0, ...vals), hi = Math.max(0, ...vals, lo + 1e-9);
  const y = (v: number) => 6 + ((hi - v) / (hi - lo || 1)) * (Hh - B - 6);
  const gw = (W - L) / Math.max(1, c.labels.length);
  const bw = Math.max(4, Math.min(28, (gw - 6) / c.series.length));
  let g = `<line x1="${L}" x2="${W}" y1="${y(0)}" y2="${y(0)}" stroke="#94a3b8"/>`;
  g += `<text x="2" y="12" font-size="9">${esc(formatValue(hi, c.unit, undefined, true))}</text><text x="2" y="${Hh - B}" font-size="9">${esc(formatValue(lo, c.unit, undefined, true))}</text>`;
  if (c.kind === 'bars') c.series.forEach((s, k) => s.values.forEach((v, i) => { if (v === null) return; const x = L + gw * i + (gw - bw * c.series.length) / 2 + bw * k; g += `<rect x="${x}" y="${y(Math.max(v, 0))}" width="${bw - 1}" height="${Math.max(1.5, Math.abs(y(v) - y(0)))}" fill="${s.color}"/>`; }));
  else c.series.forEach((s) => { const pts = s.values.map((v, i) => (v === null ? null : [L + gw * i + gw / 2, y(v)])).filter(Boolean) as number[][]; g += `<polyline fill="none" stroke="${s.color}" stroke-width="2.5" points="${pts.map((p) => p.join(',')).join(' ')}"/>${pts.map((p) => `<circle cx="${p[0]}" cy="${p[1]}" r="3" fill="${s.color}"/>`).join('')}`; });
  if (c.refLine) g += `<line x1="${L}" x2="${W}" y1="${y(c.refLine.value)}" y2="${y(c.refLine.value)}" stroke="#d97706" stroke-dasharray="4 3"/><text x="${W - 4}" y="${y(c.refLine.value) - 3}" font-size="9" text-anchor="end" fill="#d97706">${esc(c.refLine.label)}</text>`;
  c.labels.forEach((l, i) => { g += `<text x="${L + gw * i + gw / 2}" y="${Hh - 6}" font-size="9" text-anchor="middle">${esc(l)}</text>`; });
  const legend = c.series.map((s) => `<span style="margin-right:10px"><i style="display:inline-block;width:9px;height:9px;background:${s.color};border-radius:5px"></i> ${esc(s.name)}</span>`).join('');
  const table = `<table>${`<tr><th></th>${c.series.map((s) => `<th>${esc(s.name)}</th>`).join('')}</tr>`}${c.labels.map((l, i) => `<tr><td>${esc(l)}</td>${c.series.map((s) => `<td>${esc(formatValue(s.values[i], c.unit, c.currency))}</td>`).join('')}</tr>`).join('')}</table>`;
  return `<svg viewBox="0 0 ${W} ${Hh}" width="100%">${g}</svg><div style="font-size:10px">${legend}</div>${table}`;
}

export function chartHtml(c: ChartSpec): string {
  let body = '';
  if (c.kind === 'bars' || c.kind === 'line') body = svgXY(c);
  else if (c.kind === 'hbars') { const m = Math.max(1e-9, ...c.values.map((v) => Math.abs(v ?? 0)), c.ref ? Math.abs(c.ref.value) : 0); const refPct = c.ref ? (Math.abs(c.ref.value) / m) * 100 : null;
    body = (c.ref ? `<div style="font-size:10px;color:#b45309;font-weight:bold">| ${esc(c.ref.label)}</div>` : '') + c.labels.map((l, i) => `<div style="margin:3px 0"><div style="display:flex;justify-content:space-between;font-size:11px"><span>${esc(l)}</span><b>${esc(formatValue(c.values[i], c.unit, c.currency))}</b></div><div style="position:relative;background:#e2e8f0;height:8px;border-radius:4px"><div style="width:${Math.max(2, (Math.abs(c.values[i] ?? 0) / m) * 100)}%;height:8px;border-radius:4px;background:${c.colors?.[i] || ((c.values[i] ?? 0) < 0 ? '#dc2626' : '#2563eb')}"></div>${refPct !== null ? `<div style="position:absolute;top:-2px;left:${refPct}%;width:2px;height:12px;background:#d97706"></div>` : ''}</div></div>`).join(''); }
  else if (c.kind === 'gauge') { const span = c.max - c.min; body = `<div style="display:flex;height:14px;border-radius:7px;overflow:hidden">${c.zones.map((z) => `<div style="flex:${(z.to - z.from) / span};background:${z.color}"></div>`).join('')}</div><div style="position:relative;height:14px"><div style="position:absolute;left:${((c.value - c.min) / span) * 100}%;width:3px;height:14px;background:#111"></div></div><div style="display:flex;font-size:10px">${c.zones.map((z) => `<span style="flex:${(z.to - z.from) / span};text-align:center">${esc(z.label)}</span>`).join('')}</div><b>${esc(c.caption)}</b>`; }
  else if (c.kind === 'heat') body = `<table><tr><th></th>${c.colLabels.map((l) => `<th>${esc(l)}</th>`).join('')}</tr>${c.rowLabels.map((r, i) => `<tr><td>${esc(r)}</td>${c.values[i].map((v) => `<td style="text-align:center;background:${v === null ? '#f1f5f9' : `rgba(37,99,235,${0.12 + 0.88 * Math.min(1, v / 100)})`};color:${v !== null && v > 55 ? '#fff' : '#111'}">${v === null ? '' : Math.round(v)}</td>`).join('')}</tr>`).join('')}</table>`;
  else { const m = Math.max(1, ...c.values); body = c.labels.map((l, i) => `<div style="margin:4px 0;font-size:11px">${esc(l)}: <b>${esc(formatValue(c.values[i], 'num'))}</b> <span style="color:#64748b">${esc(c.notes[i])}</span><div style="margin:0 auto;width:${Math.max(6, (c.values[i] / m) * 100)}%;height:14px;background:#2563eb;border-radius:3px"></div></div>`).join(''); }
  const note = (c as { note?: string }).note;
  return `<div class="chart"><h3>${esc(c.title)}</h3>${body}${note ? `<p class="n">${esc(note)}</p>` : ''}</div>`;
}


const CSS = `@page{size:A4;margin:14mm 12mm 18mm 12mm}
body{font-family:Helvetica,Arial,sans-serif;font-size:12px;color:#111;margin:0;padding:6px;position:relative}
h1{font-size:20px;margin:0}h2{font-size:15px;margin:14px 0 6px;color:#1e3a8a;border-bottom:2px solid #dbeafe;padding-bottom:3px;break-after:avoid;page-break-after:avoid}h3{font-size:13px;margin:0 0 6px;break-after:avoid;page-break-after:avoid}
.card,.chart,.sec{border:1px solid #e2e8f0;border-radius:8px;padding:9px;margin:7px 0;page-break-inside:avoid;break-inside:avoid}
.summary{border:2px solid #2563eb;background:#eff6ff}
table{width:100%;table-layout:fixed;border-collapse:collapse;font-size:11px}thead{display:table-header-group}td,th{padding:2px 4px;border-bottom:1px solid #f1f5f9;vertical-align:top;overflow-wrap:anywhere;word-break:break-word}th{text-align:left;color:#64748b}tr{page-break-inside:avoid;break-inside:avoid}svg{max-width:100%;height:auto}p,li{overflow-wrap:anywhere}
.ev{font-size:9.5px;color:#475569;margin:1px 0 1px 10px}.b{display:inline-block;border-radius:4px;padding:0 5px;font-size:9.5px;font-weight:bold;color:#fff}.pg{page-break-before:always;break-before:page}
.n{color:#64748b;font-size:10px}.hdr{display:flex;align-items:center;gap:12px;border-bottom:3px solid #2563eb;padding-bottom:8px;margin-bottom:6px}.meta{font-size:10.5px;color:#475569;margin:2px 0}
.tag{display:inline-block;background:#7c3aed;color:#fff;border-radius:4px;padding:1px 6px;font-size:10px;font-weight:bold}.wm{position:fixed;top:42%;left:6%;width:88%;text-align:center;font-size:64px;font-weight:bold;color:rgba(124,58,237,0.10);transform:rotate(-24deg);z-index:0;pointer-events:none}
.foot{margin-top:10px;font-size:9px;color:#64748b;text-align:center}.mod{break-before:page;page-break-before:always}
.good{color:#15803d}.bad{color:#b91c1c}ul{margin:2px 0 2px 16px;padding:0}li{margin:1px 0}
@page{@bottom-center{content:"BIAP My Company  |  page " counter(page) " of " counter(pages);font-size:9px;color:#64748b}}`;

/** BIAP mark: inline SVG + word mark (no external image, so it prints offline). */
export const LOGO_SVG = `<svg width="38" height="38" viewBox="0 0 38 38" xmlns="http://www.w3.org/2000/svg"><rect width="38" height="38" rx="8" fill="#1d4ed8"/><path d="M9 28V12h8.2c3 0 4.8 1.5 4.8 3.9 0 1.7-.9 2.9-2.4 3.4 2 .4 3.2 1.8 3.2 3.8 0 2.8-2.1 4.9-5.5 4.9H9zm4-9.6h3.7c1.2 0 1.9-.6 1.9-1.6 0-1-.7-1.6-1.9-1.6H13v3.2zm0 6.6h4.2c1.3 0 2.1-.7 2.1-1.8s-.8-1.8-2.1-1.8H13V25z" fill="#fff"/><rect x="26" y="18" width="3" height="10" fill="#93c5fd"/><rect x="30.5" y="12" width="3" height="16" fill="#fff"/></svg>`;

const list = (xs: string[]) => (xs.length ? `<ul>${xs.map((x) => `<li>${x}</li>`).join('')}</ul>` : '');
const evText = (e: { metric: string; value: unknown; unit?: string | null }, cur?: string) => `${esc(e.metric)}: ${typeof e.value === 'number' ? esc(formatValue(e.value, unitOf(e.unit), cur)) : esc(e.value ?? '—')}`;

/** The eight Management Intelligence sections as printable HTML (Executive Summary is rendered separately on page 1). */
export function insightHtml(ins: Insight | null | undefined, opts: { withSummary?: boolean; heading?: string } = {}): string {
  if (!ins) return '';
  const h = opts.heading ? `<h2>${esc(opts.heading)}</h2>` : '';
  if (!ins.available) return `${h}<div class="sec"><h3>Management interpretation</h3><p>${esc(ins.reason || 'Not enough saved data for an interpretation.')}</p><p class="n">Nothing is estimated: without data there is no interpretation.</p></div>`;
  const cur = ins.currency || undefined;
  const sums = opts.withSummary ? `<div class="sec"><h3>Executive Summary</h3><p>${esc(ins.executiveSummary)}</p></div>` : '';
  const find = `<div class="sec"><h3>Key Findings</h3>${ins.keyFindings.length ? list(ins.keyFindings.map((f) => `${esc(f.text)} <span class="n">[${f.basis === 'estimated' ? 'Estimate' : 'Calculated'}]</span>`)) : '<p class="n">None.</p>'}</div>`;
  const pos = `<div class="sec"><h3>Positive Indicators</h3>${ins.positive.length ? list(ins.positive.map((f) => `<span class="good">${esc(f.text)}</span>${(f.evidence || []).length ? ` <span class="n">(${(f.evidence || []).map((e) => evText(e, cur)).join('; ')})</span>` : ''}`)) : '<p class="n">None found by the rules in the saved data.</p>'}</div>`;
  const risk = `<div class="sec"><h3>Risk Indicators</h3>${ins.risks.length ? list(ins.risks.map((f) => `<b class="bad">${esc(f.severity.toUpperCase())}</b> ${esc(f.text)}${(f.evidence || []).length ? ` <span class="n">(${(f.evidence || []).map((e) => evText(e, cur)).join('; ')})</span>` : ''}`)) : '<p class="n">No risk flagged by the rules. Not a guarantee: the rules only see what was entered.</p>'}</div>`;
  const pc = ins.periodComparison;
  const cmp = `<div class="sec"><h3>Period Comparison</h3>${pc?.available && pc.rows.length ? `<table><tr><th>Metric</th><th>Previous</th><th>Current</th><th>Change</th><th>Meaning</th></tr>${pc.rows.map((r) => {
    const f = (v: number | null) => (v === null || v === undefined ? '—' : formatValue(v, unitOf(r.unit), cur));
    return `<tr><td>${esc(r.label)}</td><td>${esc(f(r.previous))}</td><td>${esc(f(r.current))}</td><td>${r.changePct === null || r.changePct === undefined ? '—' : esc(`${r.changePct > 0 ? '+' : ''}${formatValue(r.changePct, 'pct')}`)}</td><td style="color:${directionColor(r.direction)};font-weight:bold">${esc(directionWord(r.direction))}</td></tr>`; }).join('')}</table><p class="n">Meaning = better or worse for the business (rising costs, churn, CAC or debt are worse), not up or down.</p>` : `<p class="n">${esc(pc?.reason || 'At least two periods are needed.')}</p>`}</div>`;
  const acts = `<div class="sec"><h3>Recommended Actions</h3>${ins.actions.length ? (['short', 'long'] as const).map((hz) => { const a = ins.actions.filter((x) => x.horizon === hz); return a.length ? `<p class="n"><b>${hz === 'short' ? 'Short term' : 'Longer term'}</b></p>${list(a.map((x) => `${esc(x.priority)}. ${esc(x.text)}`))}` : ''; }).join('') + '<p class="n">Options to weigh, not instructions.</p>' : '<p class="n">No action is suggested by the rules for these data.</p>'}</div>`;
  const miss = `<div class="sec"><h3>Missing Information</h3>${ins.missingInformation.length ? list(ins.missingInformation.map((m) => `${esc(m.field)} <span class="n">needed for ${esc(m.neededFor)}</span>`)) : '<p class="n">Nothing required is missing.</p>'}${ins.improve.length ? `<h3 style="margin-top:6px">Improve Analysis</h3>${list(ins.improve.map((m) => `${esc(m.field)} <span class="n">unlocks ${esc(m.unlocks)}</span>`))}` : ''}</div>`;
  const lim = (ins.limits || []).length ? `<div class="sec"><h3>Limits of this analysis</h3>${list(ins.limits.map(esc))}</div>` : '';
  return h + sums + find + pos + risk + cmp + acts + miss + lim;
}

export type ReportArgs = {
  title: string; company?: string; sections: { title: string; rows: { label: string; value: string }[] }[]; charts: ChartSpec[]; notice: string; generated: string;
  currency?: string; period?: string; sample?: boolean; insight?: Insight | null; limits?: string[]; summary?: string; advisor?: Record<string, any>; titleOf?: (id: string) => string;
};

function header(a: { title: string; company?: string; generated: string; currency?: string; period?: string; sample?: boolean }): string {
  const meta = [`Company: ${esc(a.company || 'My Company')}`, `Generated: ${esc(a.generated)}`, a.period ? `Analysis period: ${esc(a.period)}` : '', a.currency ? `Currency: ${esc(a.currency)}` : ''].filter(Boolean).join(' &middot; ');
  return `<div class="hdr">${LOGO_SVG}<div><h1>${esc(a.title)}</h1><div class="meta">${meta}</div>${a.sample ? '<div style="margin-top:3px"><span class="tag">DEMO / SAMPLE DATA</span> <span class="n">fictional figures, not a real company</span></div>' : ''}</div></div>`;
}
const keyTables = (sections: ReportArgs['sections']) => sections.map((s) => `<div class="card">${s.title ? `<h3>${esc(s.title)}</h3>` : ''}<table><colgroup><col style="width:66%"/><col style="width:34%"/></colgroup>${s.rows.map((r) => `<tr><td>${esc(r.label)}</td><td style="text-align:right"><b>${esc(r.value)}</b></td></tr>`).join('')}</table></div>`).join('');
const footer = (company: string, generated: string, sample?: boolean) => `<div class="foot">BIAP My Company &middot; ${esc(company || 'My Company')} &middot; ${esc(generated)}${sample ? ' &middot; DEMO / SAMPLE DATA' : ''}</div>`;
/** Final safety net: a printed report must never show these tokens. Sources already format missing values as an em dash; this only catches a stray. */
const clean = (html: string) => html.replace(/<table>((?:<colgroup>[\s\S]*?<\/colgroup>)?)(<tr><th[\s\S]*?<\/tr>)/g, '<table>$1<thead>$2</thead>').replace(/\bNaN\b/g, '&mdash;').replace(/\bundefined\b/g, '').replace(/>\s*null\s*</g, '>&mdash;<');
const wrap = (title: string, body: string) => `<!DOCTYPE html><html><head><meta charset="utf-8"/><title>${esc(title)}</title><style>${CSS}</style></head><body>${body}</body></html>`;

/** One module (or the advisor): header, Executive Summary FIRST, then tables, charts, management interpretation, actions and limits. Cards and charts never split across pages. */
export function reportHtml(args: ReportArgs): string {
  const ins = args.insight || null;
  const summary = ins?.available ? ins.executiveSummary : args.summary || '';
  const sample = Boolean(args.sample ?? ins?.sample);
  const currency = args.currency || ins?.currency || undefined;
  const period = args.period || ins?.period?.label || (ins?.period?.from && ins?.period?.to ? `${ins.period.from} to ${ins.period.to}` : undefined);
  const vm = args.advisor ? advisorViewModel(args.advisor, args.titleOf) : null;
  const exec = vm ? advisorExecutiveHtml(vm) : summary ? `<div class="card summary"><h3>Executive Summary</h3><p style="margin:0">${esc(summary)}</p></div>` : '';
  const limits = [...(args.limits || []), ...(ins?.limits || [])];
  const body = `${sample ? '<div class="wm">SAMPLE DATA</div>' : ''}${header({ title: args.title, company: args.company, generated: args.generated, currency, period, sample })}${exec}`
    + `${vm ? financialOverviewHtml(vm) : ''}${args.sections.length && !vm ? '<h2>Results</h2>' + keyTables(args.sections) : ''}${args.charts.length ? '<h2>Charts</h2>' + args.charts.map(chartHtml).join('') : ''}`
    + `${ins ? insightHtml(ins, { heading: 'Management interpretation' }) : ''}${vm ? advisorHtml(vm) : ''}`
    + `<div class="sec"><h3>Limits of this analysis</h3><ul>${[...limits.filter((l, i) => limits.indexOf(l) === i).map(esc), esc(args.notice)].map((x) => `<li>${x}</li>`).join('')}<li>Calculated figures come from the saved data with fixed formulas; estimates are labelled. Missing data is shown as a dash, never as zero.</li><li>No data left this device for AI analysis; the interpretation is produced by fixed rules.</li></ul></div>`
    + footer(args.company || '', args.generated, sample);
  return clean(wrap(args.title, body));
}

export type FullReportModule = { id: string; title: string; insight: Insight | null; sections?: ReportArgs['sections']; charts?: ChartSpec[] };
/** Comprehensive management report: all nine modules (modules without saved data are listed, not padded), Executive Summary and advisor on the first pages. */
export function fullReportHtml(args: { company?: string; generated: string; currency?: string; sample?: boolean; notice: string; modules: FullReportModule[]; advisorSections?: ReportArgs['sections']; advisorCharts?: ChartSpec[]; advisor?: Record<string, any>; titleOf?: (id: string) => string; period?: string }): string {
  const sample = Boolean(args.sample ?? args.modules.some((m) => m.insight?.sample));
  const done = args.modules.filter((m) => m.insight?.available);
  const none = args.modules.filter((m) => !m.insight?.available);
  const cur = args.currency || done.find((m) => m.insight?.currency)?.insight?.currency || undefined;
  const periods = done.map((m) => m.insight?.period?.label).filter(Boolean);
  const vm = args.advisor?.available ? advisorViewModel(args.advisor, args.titleOf) : null;
  const exec = (vm ? advisorExecutiveHtml(vm) : '') + `<div class="card summary"><h3>Executive Summary${vm ? ': modules' : ''}</h3>${done.length ? list(done.map((m) => `<b>${esc(m.title)}</b>: ${esc(m.insight?.executiveSummary)}`)) : '<p>No module has enough saved data for an interpretation yet.</p>'}${none.length ? `<p class="n">Not analysed (no saved data or not enough): ${none.map((m) => esc(m.title)).join(', ')}.</p>` : ''}</div>`;
  const mods = done.map((m, i) => `<div class="mod"><h2>${i + 1}. ${esc(m.title)}</h2>${m.insight?.sample ? '<p><span class="tag">SAMPLE</span></p>' : ''}${m.sections?.length ? keyTables(m.sections) : ''}${(m.charts || []).map(chartHtml).join('')}${insightHtml(m.insight, { withSummary: true })}</div>`).join('');
  const adv = vm ? `<div class="mod"><h2 style="margin-top:0">Business Advisor: all modules together</h2>${(args.advisorCharts || []).map(chartHtml).join('')}${advisorHtml(vm)}</div>` : args.advisorSections?.length ? `<div class="mod"><h2>Business Advisor: all modules together</h2>${keyTables(args.advisorSections)}${(args.advisorCharts || []).map(chartHtml).join('')}</div>` : '';
  const body = `${sample ? '<div class="wm">SAMPLE DATA</div>' : ''}${header({ title: 'BIAP My Company: Management Report', company: args.company, generated: args.generated, currency: cur, period: args.period || (periods.length ? [...new Set(periods)].join('; ') : undefined), sample })}${exec}${vm ? financialOverviewHtml(vm) : ''}${mods}${adv}`
    + `<div class="sec"><h3>Limits of this analysis</h3><ul><li>${esc(args.notice)}</li><li>Calculated figures come from the saved data with fixed formulas; estimates are labelled. Missing data is shown as a dash, never as zero.</li><li>Scenario simulations are not part of this report and never change saved data.</li><li>The interpretation is produced by fixed rules; no data was sent to an AI service.</li></ul></div>`
    + footer(args.company || '', args.generated, sample);
  return clean(wrap('BIAP My Company: Management Report', body));
}

// ------------------------------------------------------------------ Business Advisor blocks (from the pure view model; every statement shows its basis, every finding its evidence)
const basisTag = (b: string) => `<span class="b" style="background:${BASIS_COLOR[b] || '#64748b'}">${esc(BASIS_LABEL[b] || b)}</span>`;
const sevColor = (s: string) => (s === 'high' ? '#b91c1c' : s === 'medium' ? '#b45309' : '#475569');
const evList = (ev: string[]) => (ev.length ? ev.map((x) => `<div class="ev">Evidence: ${esc(x)}</div>`).join('') : '<div class="ev">Evidence: none recorded.</div>');
const findHtml = (f: Record<string, any>) => `<div class="card"><b style="color:${sevColor(f.severity)}">${esc(String(f.severity).toUpperCase())}</b> ${basisTag(f.basis)} <span class="n">${esc(f.kind)} · ${esc(f.domain)} · ${esc((f.modules || []).join(', '))}</span><div><b>${esc(f.title)}</b></div><div>${esc(f.detail)}</div>${f.rule ? `<div class="n">Rule: ${esc(f.rule)}</div>` : ''}${evList(f.evidence)}</div>`;

export function advisorExecutiveHtml(vm: Record<string, any>): string {
  return `<div class="card summary"><h3>Executive Summary: Business Advisor</h3><p style="margin:0 0 4px">${esc(vm.headline)}</p>${vm.attention.length ? '<ul>' + vm.attention.map((x: any) => `<li><b style="color:${sevColor(x.severity)}">${esc(String(x.severity).toUpperCase())}</b> ${esc(x.text)} ${basisTag(x.basis)}</li>`).join('') + '</ul>' : ''}${vm.cannotAssess.length ? `<p class="n"><b>Cannot assess</b> (data missing, not low risk): ${vm.cannotAssess.map(esc).join('; ')}.</p>` : ''}</div>`;
}
export function financialOverviewHtml(vm: Record<string, any>): string {
  const rows = (vm.metrics as any[]).filter((m) => ['kpi', 'risk', 'unit_economics', 'pricing'].includes(m.module));
  if (!rows.length) return '';
  return `<h2>Financial overview</h2><div class="card"><table><colgroup><col style="width:22%"/><col style="width:46%"/><col style="width:18%"/><col style="width:14%"/></colgroup><tr><th>Module</th><th>Figure</th><th style="text-align:right">Value</th><th>Basis</th></tr>${rows.map((m) => `<tr><td>${esc(m.title)}</td><td>${esc(m.name)}${m.adequacy ? ` <span class="n">data adequacy ${esc(m.adequacy)}</span>` : ''}</td><td style="text-align:right"><b>${esc(m.value)}</b></td><td>${basisTag(m.basis)}</td></tr>`).join('')}</table></div>`;
}
export function advisorHtml(vm: Record<string, any>): string {
  const rel = `<h3>Relationships between areas</h3><div class="card"><table><colgroup><col style="width:26%"/><col style="width:14%"/><col style="width:60%"/></colgroup><tr><th>Area</th><th>Assessment</th><th>Reading</th></tr>${(vm.relationships as any[]).map((r) => `<tr><td>${esc(r.title)}</td><td><b style="color:${r.status === 'cannot_assess' ? '#475569' : r.assessment === 'concern' ? '#b91c1c' : '#15803d'}">${esc(r.status === 'cannot_assess' ? 'Cannot assess' : r.assessment === 'concern' ? 'Watch' : r.assessment === 'ok' ? 'No flag' : 'Reading')}</b></td><td>${esc(r.statement)} ${basisTag(r.basis)}${r.evidence.map((x: string) => `<div class="ev">${esc(x)}</div>`).join('')}</td></tr>`).join('')}</table></div>`;
  const alerts = (title: string, list: any[]) => `<h3>${esc(title)}</h3>${list.length ? list.map(findHtml).join('') : '<p class="n">Nothing flagged by the rules. Not a guarantee: the rules only see what was entered.</p>'}`;
  const risks = `<h2>Risk alerts</h2>${alerts('Financial risks', vm.riskAlerts.financial)}${alerts('Operational risks', vm.riskAlerts.operational)}${vm.riskAlerts.cannotAssess.length ? `<div class="card"><b>Cannot assess (data missing; this is not low risk)</b>${list(vm.riskAlerts.cannotAssess.map(esc))}</div>` : ''}`;
  const conflicts = vm.conflicts.length ? `<h3>Conflicts and inconsistencies between modules</h3>${vm.conflicts.map(findHtml).join('')}` : '';
  const advisor = `<h2>Business Advisor recommendations</h2>${vm.findings.length ? vm.findings.map(findHtml).join('') : '<p class="n">No findings from the rules.</p>'}${rel}${conflicts}`;
  const plan = `<h2>Action plan</h2>${(vm.plans as any[]).map((p) => `<div class="card"><h3>${esc(p.title)}</h3>${p.items.length ? p.items.map((i: any) => `<div style="margin:3px 0"><b>${esc(i.priority)}. ${esc(i.action)}</b> ${basisTag(i.basis)}<div class="n">Because: ${esc(i.because)}</div>${evList(i.evidence)}<div class="n">Owner: ________________</div></div>`).join('') : '<p class="n">Nothing flagged for this horizon.</p>'}</div>`).join('')}<p class="n">Options to weigh, not instructions.</p>`;
  const scen = vm.scenarios.length ? `<h2>Scenarios (simulation)</h2>${(vm.scenarios as any[]).map((s) => `<div class="card"><b>${esc(s.title)}</b> <span class="tag">SIMULATION</span> ${basisTag('assumption')}<div>${esc(s.headline)}</div><div class="n">${esc(s.label)}. Nothing is saved.</div>${s.unavailable.length ? `<div class="n">Not simulated: ${s.unavailable.map(esc).join('; ')}</div>` : ''}${evList(s.evidence)}</div>`).join('')}` : '<h2>Scenarios (simulation)</h2><p class="n">No scenario can be simulated with the saved inputs.</p>';
  const f = vm.forecast;
  const fcast = `<h2>Forecast, assumptions and limitations</h2><div class="card">${f.available ? `<table><colgroup><col style="width:40%"/><col style="width:30%"/><col style="width:30%"/></colgroup><tr><th>Period</th><th>Estimate</th><th>Past variation range</th></tr>${f.rows.map((r: any) => `<tr><td>${esc(r.label)}</td><td><b>${esc(r.value)}</b></td><td>${esc(r.range)}</td></tr>`).join('')}</table>` : `<p><b>Forecast withheld.</b> ${esc(f.reason)}</p>`}${f.assumptions.length ? `<p class="n"><b>Assumptions</b></p>${list(f.assumptions.map(esc))}` : ''}${f.limitations.length ? `<p class="n"><b>Limitations</b></p>${list(f.limitations.map(esc))}` : ''}<p class="n">Cash flow: ${esc(f.cashFlow)}</p></div>`;
  const q = `<h2>Data quality and limitations</h2>${(vm.quality as any[]).map((x) => `<div class="card"><b>${esc(x.title)}</b> <span class="b" style="background:${RELIABILITY_COLOR[x.reliability] || '#64748b'}">Reliability: ${esc(RELIABILITY_LABEL[x.reliability] || x.reliability)}</span><div class="n">${esc(x.line)}</div><div class="n">${esc(x.shares)}</div>${list(x.limitations.map(esc))}</div>`).join('')}${vm.missing.length ? `<div class="card"><b>Missing information</b>${list(vm.missing.map(esc))}</div>` : ''}<p class="n">Reliability is based on rows, periods, completeness and the share of estimates and assumptions. It is not a statistical confidence.</p>`;
  return advisor + risks + plan + scen + fcast + q;
}
