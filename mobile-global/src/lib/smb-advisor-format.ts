/** Pure helpers for the Business Advisor screen and its PDF report (no React, no network). */
export type Section = { title: string; rows: { label: string; value: string }[] };

export const SEVERITY_LABEL: Record<string, string> = { high: 'High', medium: 'Medium', low: 'Low', info: 'Note' };
export function severityColor(s: string): string { return s === 'high' ? '#dc2626' : s === 'medium' ? '#d97706' : s === 'low' ? '#0ea5e9' : '#64748b'; }
export const BASIS_LABEL: Record<string, string> = { calculated: 'Calculated', estimated: 'Estimate', assumption: 'Assumption' };
export const BASIS_COLOR: Record<string, string> = { calculated: '#15803d', estimated: '#b45309', assumption: '#7c3aed' };

function money(v: number | null | undefined, unit: string, currency?: string): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—';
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

// ------------------------------------------------------------------ view model: one formatted reading shared by the screen and the PDF (pure, no network)
export const HORIZON_LABEL: Record<string, string> = { short: 'Short term (next 1–3 months)', medium: 'Medium term (3–12 months)', long: 'Long term (over 12 months)' };
export const RELIABILITY_LABEL: Record<string, string> = { low: 'Low', fair: 'Fair', good: 'Good' };
export const RELIABILITY_COLOR: Record<string, string> = { low: '#dc2626', fair: '#d97706', good: '#15803d' };

/** One evidence entry as a single readable line: module, metric, exact value with unit, period, basis, formula, source. Missing values print as a dash, never as zero. */
export function evidenceText(e: Record<string, any>, currency?: string, titleOf: (id: string) => string = (id) => id): string {
  const v = typeof e.value === 'number' ? metricText({ value: e.value, unit: e.unit || '' }, currency) : e.value === null || e.value === undefined || e.value === '' ? '—' : String(e.value);
  const meta = [e.period ? `period ${e.period}` : 'no single period', BASIS_LABEL[e.basis] || e.basis, e.calculation, e.source].filter(Boolean).join(' · ');
  return `${titleOf(e.module)}: ${e.metric} = ${v} (${meta})`;
}

type Vm = Record<string, any>;
export function advisorViewModel(a: Vm, titleOf: (id: string) => string = (id) => id): Vm {
  const cur: string | undefined = a.currency || undefined;
  const ev = (list?: Vm[]) => (list || []).map((e) => evidenceText(e, cur, titleOf));
  const find = (f: Vm) => ({ id: f.id, severity: f.severity, kind: f.kind, domain: f.domain || 'operational', title: f.title, detail: f.detail || '', basis: f.basis, rule: f.rule || '', modules: (f.modules || []).map(titleOf), evidence: ev(f.evidence) });
  const es = a.executiveSummary || {};
  const horizons: [string, string][] = [['short', 'planShortTerm'], ['medium', 'planMedium'], ['long', 'planLong']];
  const recs: Vm[] = a.recommendations || [];
  const fc = a.forecasts?.revenueProfit || a.forecast || {};
  const fcAssump: string[] = a.forecasts?.assumptions || fc.assumptions || [];
  return {
    sample: Boolean(a.sample), notice: String(a.notice || ''), currency: cur,
    headline: String(es.headline || `${a.overall?.modules ?? 0} of 9 modules analysed.`),
    summaryText: String(es.text || ''),
    attention: (es.attention || []).map((x: Vm) => ({ text: x.text, severity: x.severity, basis: x.basis, evidence: ev(x.evidence) })),
    positive: (es.positive || []).map((x: Vm) => ({ text: x.text, basis: x.basis, evidence: ev(x.evidence) })),
    cannotAssess: (es.cannotAssess || []) as string[],
    scenarioNote: String(es.scenarioNote || ''),
    findings: (a.findings || []).map(find),
    keyFindings: (a.keyFindings || []).map((k: Vm) => ({ id: k.id, severity: k.severity, text: k.text, basis: k.basis, evidence: ev(k.evidence) })),
    relationships: (a.relationships || []).map((r: Vm) => ({ id: r.id, title: r.title, status: r.status, assessment: r.assessment || '', statement: r.statement, basis: r.basis, evidence: ev(r.evidence) })),
    riskAlerts: { financial: (a.riskAlerts?.financial || []).map(find), operational: (a.riskAlerts?.operational || []).map(find), cannotAssess: (a.riskAlerts?.cannotAssess || []).map((c: Vm) => `${c.area}: ${c.text}`) },
    conflicts: (a.conflicts || []).map(find),
    plans: horizons.map(([h, key]) => ({ horizon: h, title: HORIZON_LABEL[h], items: ((a[key] as Vm[] | undefined) || recs.filter((r) => r.horizon === h)).map((r: Vm) => ({ priority: r.priority, action: r.action, because: r.because, severity: r.severity, basis: r.basis, evidence: ev(r.evidence) })) })),
    scenarios: (a.scenarios || []).map((s: Vm) => ({ id: s.id, title: s.title, label: s.label || 'Simulation: not your real data', headline: s.headline?.text || '', direction: s.headline?.direction || 'unknown', assumptions: (s.assumptions || []) as string[],
      unavailable: (s.unavailable || []).map((u: Vm) => `${u.what}: ${u.why}`), evidence: ev(s.evidence), basis: s.basis || 'assumption' })),
    forecast: { available: Boolean(fc.available), reason: String(fc.reason || ''), cashFlow: String(a.cashFlow?.reason || ''),
      rows: fc.available ? (fc.revenue?.points || []).map((p: Vm) => ({ label: `Revenue ${p.period} (estimate)`, value: metricText({ value: p.value, unit: 'money' }, cur), range: `${metricText({ value: p.low, unit: 'money' }, cur)} to ${metricText({ value: p.high, unit: 'money' }, cur)}` })) : [],
      assumptions: fcAssump, limitations: (a.forecasts?.limitations || fc.limitations || []).filter(Boolean) as string[] },
    quality: (a.dataQuality || []).map((q: Vm) => ({ module: q.module, title: titleOf(q.module), line: `${q.rows} rows · ${q.periods?.length ? `${q.periods.length} periods` : 'no period column'} · ${q.completenessPct ?? '—'} % of fields filled · source ${q.source || '—'}`,
      reliability: q.reliability?.level || 'low', shares: q.shares ? `calculated ${q.shares.calculated} % · estimated ${q.shares.estimated} % · assumption ${q.shares.assumption} %` : 'no statements yet', limitations: (q.limitations || []) as string[] })),
    metrics: (a.metrics || []).map((m: Vm) => ({ module: m.module, title: titleOf(m.module), name: m.name, value: metricText(m, cur), basis: m.basis, adequacy: m.adequacy ? `${m.adequacy.level} (${m.adequacy.periods} periods)` : '' })),
    missing: (a.missingInformation || []).map((m: Vm) => (m.field && m.kind !== 'relationship' ? `${m.module ? titleOf(m.module) + ': ' : ''}${m.field}, needed for ${m.neededFor}` : m.kind === 'module' ? `${titleOf(m.module)}: adds ${m.neededFor}` : `${m.field}: ${m.neededFor}`)),
  };
}
