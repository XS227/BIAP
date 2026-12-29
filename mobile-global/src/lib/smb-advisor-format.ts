/** Pure helpers for the Business Advisor screen and its PDF report (no React, no network). */
export type Section = { title: string; rows: { label: string; value: string }[] };

export const SEVERITY_LABEL: Record<string, string> = { high: 'High', medium: 'Medium', low: 'Low', info: 'Note' };
export function severityColor(s: string): string { return s === 'high' ? '#dc2626' : s === 'medium' ? '#d97706' : s === 'low' ? '#0ea5e9' : '#64748b'; }
export const BASIS_LABEL: Record<string, string> = { calculated: 'Calculated', estimated: 'Estimate' };

function money(v: number | null | undefined, unit: string, currency?: string): string {
  if (v === null || v === undefined) return '—';
  if (unit === 'ratio') return `${(v * 100).toFixed(1)} %`;
  if (unit === '%') return `${v.toFixed(1)} %`;
  if (unit === 'x') return `${v.toFixed(2)}×`;
  const n = Math.abs(v) >= 1000 ? Math.round(v).toLocaleString('en-US').replace(/,/g, '\u00a0') : String(Math.round(v * 100) / 100);
  return unit === 'money' && currency ? `${n} ${currency}` : unit === 'periods' ? `${n} periods` : n;
}
export const metricText = (m: Record<string, any>, currency?: string) => money(m.value, m.unit, currency);

/** Sections for the PDF report: summary, priorities, plan, figures (calculated vs estimate), forecast, data quality and gaps. Everything comes from the advisor result. */
export function advisorSections(a: Record<string, any>, titleOf: (id: string) => string = (id) => id): Section[] {
  const out: Section[] = [];
  out.push({ title: 'Summary', rows: [
    { label: 'Modules used', value: `${a.overall?.modules ?? 0} of 9 (${a.overall?.level ?? ''})` },
    { label: 'Findings', value: ['high', 'medium', 'low'].map((k) => `${SEVERITY_LABEL[k]}: ${a.counts?.[k] ?? 0}`).join(' · ') },
    ...(a.sample ? [{ label: 'Data', value: 'SAMPLE (fictional)' }] : []),
  ] });
  if ((a.findings || []).length) out.push({ title: 'Priorities and conflicts between modules', rows: a.findings.map((f: any, i: number) => ({ label: `${i + 1}. [${SEVERITY_LABEL[f.severity]}] ${f.title}`, value: BASIS_LABEL[f.basis] || f.basis })) });
  const plan = (h: string, title: string) => { const r = (a.recommendations || []).filter((x: any) => x.horizon === h); if (r.length) out.push({ title, rows: r.map((x: any) => ({ label: `${x.priority}. ${x.action}`, value: SEVERITY_LABEL[x.severity] })) }); };
  plan('short', 'Action plan: short term (next 1–3 months)'); plan('long', 'Action plan: longer term');
  const ms = a.metrics || [];
  const fig = (basis: string, title: string) => { const r = ms.filter((m: any) => m.basis === basis); if (r.length) out.push({ title, rows: r.map((m: any) => ({ label: `${m.name}${m.adequacy ? ` — data adequacy: ${m.adequacy.level} (${m.adequacy.periods} periods)` : ''}`, value: metricText(m, a.currency) })) }); };
  fig('calculated', 'Calculated figures (direct formulas on your data)'); fig('estimated', 'Estimates (rest on assumptions)');
  const fc = a.forecast;
  out.push({ title: 'Forecast', rows: fc?.available
    ? [...fc.revenue.points.map((p: any) => ({ label: `Revenue ${p.period} (estimate, range ${metricText({ value: p.low, unit: 'money' }, a.currency)} to ${metricText({ value: p.high, unit: 'money' }, a.currency)})`, value: metricText({ value: p.value, unit: 'money' }, a.currency) })), { label: 'Data adequacy', value: `${fc.adequacy.level} (${fc.months} months)` }]
    : [{ label: 'Withheld', value: String(fc?.reason || '') }, { label: 'Cash flow', value: String(a.cashFlow?.reason || '') }] });
  out.push({ title: 'Data quality', rows: (a.dataQuality || []).map((q: any) => ({ label: `${titleOf(q.module)}: ${q.rows} rows, ${q.completenessPct ?? '—'} % filled${q.limitations?.length ? ` — ${q.limitations.join('; ')}` : ''}`, value: String(q.source || '') })) });
  if ((a.modulesMissing || []).length) out.push({ title: 'Data gaps', rows: a.modulesMissing.map((m: any) => ({ label: titleOf(m.module), value: `adds ${m.adds}` })) });
  return out;
}
