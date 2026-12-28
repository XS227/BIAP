import { formatValue, type ChartSpec } from './smb-charts-data.ts';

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
  else if (c.kind === 'hbars') { const m = Math.max(1e-9, ...c.values.map((v) => Math.abs(v ?? 0))); body = c.labels.map((l, i) => `<div style="margin:3px 0"><div style="display:flex;justify-content:space-between;font-size:11px"><span>${esc(l)}</span><b>${esc(formatValue(c.values[i], c.unit, c.currency))}</b></div><div style="background:#e2e8f0;height:8px;border-radius:4px"><div style="width:${Math.max(2, (Math.abs(c.values[i] ?? 0) / m) * 100)}%;height:8px;border-radius:4px;background:${c.colors?.[i] || '#2563eb'}"></div></div></div>`).join(''); }
  else if (c.kind === 'gauge') { const span = c.max - c.min; body = `<div style="display:flex;height:14px;border-radius:7px;overflow:hidden">${c.zones.map((z) => `<div style="flex:${(z.to - z.from) / span};background:${z.color}"></div>`).join('')}</div><div style="position:relative;height:14px"><div style="position:absolute;left:${((c.value - c.min) / span) * 100}%;width:3px;height:14px;background:#111"></div></div><div style="display:flex;font-size:10px">${c.zones.map((z) => `<span style="flex:${(z.to - z.from) / span};text-align:center">${esc(z.label)}</span>`).join('')}</div><b>${esc(c.caption)}</b>`; }
  else if (c.kind === 'heat') body = `<table><tr><th></th>${c.colLabels.map((l) => `<th>${esc(l)}</th>`).join('')}</tr>${c.rowLabels.map((r, i) => `<tr><td>${esc(r)}</td>${c.values[i].map((v) => `<td style="text-align:center;background:${v === null ? '#f1f5f9' : `rgba(37,99,235,${0.12 + 0.88 * Math.min(1, v / 100)})`};color:${v !== null && v > 55 ? '#fff' : '#111'}">${v === null ? '' : Math.round(v)}</td>`).join('')}</tr>`).join('')}</table>`;
  else { const m = Math.max(1, ...c.values); body = c.labels.map((l, i) => `<div style="margin:4px 0;font-size:11px">${esc(l)}: <b>${esc(formatValue(c.values[i], 'num'))}</b> <span style="color:#64748b">${esc(c.notes[i])}</span><div style="margin:0 auto;width:${Math.max(6, (c.values[i] / m) * 100)}%;height:14px;background:#2563eb;border-radius:3px"></div></div>`).join(''); }
  const note = (c as { note?: string }).note;
  return `<div class="card"><h3>${esc(c.title)}</h3>${body}${note ? `<p class="n">${esc(note)}</p>` : ''}</div>`;
}

export function reportHtml(args: { title: string; company?: string; sections: { title: string; rows: { label: string; value: string }[] }[]; charts: ChartSpec[]; notice: string; generated: string }): string {
  const sec = args.sections.map((s) => `<div class="card">${s.title ? `<h3>${esc(s.title)}</h3>` : ''}<table>${s.rows.map((r) => `<tr><td>${esc(r.label)}</td><td style="text-align:right"><b>${esc(r.value)}</b></td></tr>`).join('')}</table></div>`).join('');
  return `<html><head><meta charset="utf-8"/><style>body{font-family:Helvetica,Arial,sans-serif;font-size:12px;color:#111;padding:14px}h1{font-size:20px;margin:0}h3{font-size:13px;margin:0 0 6px}.card{border:1px solid #e2e8f0;border-radius:8px;padding:10px;margin:8px 0;page-break-inside:avoid}table{width:100%;border-collapse:collapse;font-size:11px}td,th{padding:2px 4px;border-bottom:1px solid #f1f5f9}th{text-align:left;color:#64748b}.n{color:#64748b;font-size:10px}</style></head><body><h1>${esc(args.title)}</h1><p class="n">${esc(args.company || '')} · ${esc(args.generated)}</p>${sec}${args.charts.map(chartHtml).join('')}<p class="n">${esc(args.notice)}</p></body></html>`;
}
