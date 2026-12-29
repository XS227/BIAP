// Run: node --experimental-strip-types --no-warnings --test tests/smb-advisor.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const A = await import('../src/lib/smb-advisor-format.ts');
const C = await import('../src/lib/smb-charts-data.ts');

const fc = { available: true, months: 8, adequacy: { level: 'fair', periods: 8 }, history: [{ period: '2026-01', revenue: 100 }, { period: '2026-02', revenue: 110 }],
  revenue: { points: [{ period: '2026-03', value: 120, low: 115, high: 125 }, { period: '2026-04', value: 130, low: 125, high: 135 }] } };

test('forecast chart uses only advisor values and leaves gaps instead of inventing points', () => {
  const c = C.forecastChart(fc, 'NOK');
  assert.deepEqual(c.labels, ['2026-01', '2026-02', '2026-03', '2026-04']);
  assert.deepEqual(c.series[0].values, [100, 110, null, null]);
  assert.deepEqual(c.series[1].values, [null, null, 120, 130]);
  assert.deepEqual(c.series[2].values, [null, null, 115, 125]);
  assert.match(c.note, /not a confidence level/);
  assert.equal(C.forecastChart({ available: false, reason: 'x' }), null);
  assert.equal(C.forecastChart(null), null);
});

test('severity and basis labels, number display', () => {
  assert.equal(A.severityColor('high'), '#dc2626'); assert.equal(A.BASIS_LABEL.estimated, 'Estimate');
  assert.equal(A.metricText({ value: 0.4048, unit: 'ratio' }), '40.5 %');
  assert.equal(A.metricText({ value: 3.85, unit: 'x' }), '3.85×');
  assert.equal(A.metricText({ value: 5802.6, unit: 'money' }, 'NOK'), '5\u00a0803 NOK');
  assert.equal(A.metricText({ value: null, unit: 'x' }), '—');
});

test('PDF sections separate calculated from estimated, show data adequacy, and state withheld forecasts', () => {
  const a = { currency: 'NOK', sample: false, overall: { modules: 3, level: 'limited' }, counts: { high: 1, medium: 0, low: 0 }, notice: 'n',
    findings: [{ id: 'f', severity: 'high', title: 'T', basis: 'calculated' }], recommendations: [{ priority: 1, horizon: 'short', action: 'Do', severity: 'high' }],
    metrics: [{ id: 'cac', name: 'CAC', value: 400, unit: 'money', basis: 'calculated' }, { id: 'ltv', name: 'LTV', value: 5000, unit: 'money', basis: 'estimated', adequacy: { level: 'very limited', periods: 2 } }],
    forecast: { available: false, reason: 'needs 6 months' }, cashFlow: { reason: 'needs cash' }, dataQuality: [{ module: 'kpi', rows: 3, completenessPct: 100, source: 'csv', limitations: [] }], modulesMissing: [{ module: 'voc', adds: 'x' }] };
  const s = A.advisorSections(a, (id) => id.toUpperCase());
  const titles = s.map((x) => x.title);
  assert.ok(titles.includes('Calculated figures (direct formulas on your data)') && titles.includes('Estimates (rest on assumptions)'));
  const est = s.find((x) => x.title.startsWith('Estimates'));
  assert.match(est.rows[0].label, /data adequacy: very limited \(2 periods\)/);
  assert.doesNotMatch(JSON.stringify(s), /confidence \d|% confidence/i);
  assert.equal(s.find((x) => x.title === 'Forecast').rows[0].label, 'Withheld');
  assert.match(s.find((x) => x.title === 'Data quality').rows[0].label, /^KPI: 3 rows/);
});

test('advisor screen: registered, no AI call or secrets, offers PDF and Excel', () => {
  const src = readFileSync('src/app/smb-advisor.tsx', 'utf8');
  assert.doesNotMatch(src, /anthropic|openai|ai-analysis|\/ai\//i);
  assert.match(src, /smbAdvisorXlsx/); assert.match(src, /reportHtml/);
  assert.match(readFileSync('src/components/app-tabs.tsx', 'utf8'), /smb-advisor/);
  assert.match(readFileSync('src/components/app-tabs.web.tsx', 'utf8'), /smb-advisor/);
  assert.match(readFileSync('src/app/more.tsx', 'utf8'), /smb-advisor/);
});

// ---------------------------------------------------------------- v0.3.35: central advisor, evidence, PDF structure
// advisor JSON below is real output of analysis/global_markets/smb/advisor.py on the Fjordbakeri AS test fixtures (and a one-module "thin" case).
const X = await import('../src/lib/smb-export.ts');
const FJ = JSON.parse(readFileSync(new URL('./fixtures/smb-advisor-fjordbakeri.json', import.meta.url), 'utf8'));
const THIN = JSON.parse(readFileSync(new URL('./fixtures/smb-advisor-thin.json', import.meta.url), 'utf8'));
const TITLES = { kpi: 'KPI', risk: 'Financial health', pricing: 'Pricing', unit_economics: 'Unit economics', campaign: 'Campaign', governance: 'Governance', journey: 'Customer journey', voc: 'Voice of customer', behavior: 'Customer behaviour' };
const titleOf = (id) => TITLES[id] || id;

test('view model: evidence lines carry value, unit, period, basis, formula and source; missing is a dash', () => {
  const vm = A.advisorViewModel(FJ, titleOf);
  assert.ok(vm.findings.length && vm.findings.every((f) => f.evidence.length || f.id === 'few_modules'));
  const line = vm.findings.find((f) => f.id === 'governance_off').evidence[0];
  assert.match(line, /^Governance: .* = .* \(.*(Calculated|Estimate|Assumption).*saved data\)$/);
  assert.equal(A.evidenceText({ module: 'kpi', metric: 'x', value: null, unit: '%', basis: 'calculated', source: 'saved data' }), 'kpi: x = — (no single period · Calculated · saved data)');
  assert.equal(A.evidenceText({ module: 'campaign', metric: 'ROAS', value: 3.25, unit: 'x', period: '2026-03', basis: 'estimated', calculation: 'f', source: 'demo' }), 'campaign: ROAS = 3.25× (period 2026-03 · Estimate · f · demo)');
  assert.deepEqual(vm.plans.map((p) => p.horizon), ['short', 'medium', 'long']);
  assert.ok(vm.plans[1].items.length > 0, 'medium plan present');
  assert.ok(vm.plans.flatMap((p) => p.items).every((i) => i.evidence.length > 0), 'every recommendation has evidence');
  assert.equal(vm.relationships.length, 6); assert.ok(vm.scenarios.length >= 3 && vm.scenarios.every((s) => /Simulation/.test(s.label)));
  assert.ok(vm.quality.every((q) => ['low', 'fair', 'good'].includes(q.reliability)));
  assert.doesNotMatch(JSON.stringify(vm), /undefined|NaN|\bnull\b/);
});

test('thin data: relationships say cannot assess instead of reading missing data as no risk', () => {
  const vm = A.advisorViewModel(THIN, titleOf);
  assert.equal(vm.relationships.filter((r) => r.status === 'cannot_assess').length, 6);
  assert.equal(vm.riskAlerts.cannotAssess.length, 6); assert.equal(vm.scenarios.length, 0);
  assert.match(vm.summaryText, /Cannot assess/);
  const html = X.reportHtml({ title: 'BIAP Business Advisor report', company: 'X', sections: [], charts: [], notice: 'n', generated: '2026-12-29', advisor: THIN, titleOf });
  assert.match(html, /Cannot assess/); assert.doesNotMatch(html, /undefined|NaN|>null</);
  assert.match(html, /No scenario can be simulated/);
});

const fullHtml = (adv = FJ, sample = false) => X.fullReportHtml({ company: 'Fjordbakeri AS', generated: '2026-12-29', currency: 'NOK', sample, notice: 'Decision support.', period: '2026-01 to 2026-03',
  modules: [{ id: 'kpi', title: 'KPI', insight: { module: 'kpi', available: true, sample, currency: 'NOK', period: { label: '2026-03' }, executiveSummary: 'Revenue 142 000 NOK.', keyFindings: [], positive: [], risks: [], periodComparison: { available: false, rows: [], reason: 'one period' }, actions: [], missingInformation: [], improve: [], limits: [] }, sections: [{ title: 'Key figures', rows: [{ label: 'Revenue', value: '142 000 NOK' }] }], charts: [] }],
  advisor: adv, titleOf, advisorSections: A.advisorSections(adv, titleOf), advisorCharts: [] });

test('management PDF: sections in order, DEMO label, no undefined/NaN/null, fixed tables with repeating headers, page-break rules', () => {
  const html = fullHtml(FJ, true);
  const order = ['BIAP My Company: Management Report', 'Executive Summary: Business Advisor', 'Financial overview', '1. KPI', 'Business Advisor recommendations', 'Relationships between areas', 'Risk alerts', 'Action plan',
    'Scenarios (simulation)', 'Forecast, assumptions and limitations', 'Data quality and limitations'];
  let at = -1;
  for (const h of order) { const i = html.indexOf(h); assert.ok(i > at, `section "${h}" missing or out of order (at ${i} after ${at})`); at = i; }
  assert.match(html, /Company: Fjordbakeri AS/); assert.match(html, /Currency: NOK/); assert.match(html, /Analysis period: 2026-01 to 2026-03/); assert.match(html, /DEMO \/ SAMPLE DATA/);
  assert.match(html, /Short term \(next 1–3 months\)/); assert.match(html, /Medium term \(3–12 months\)/); assert.match(html, /Long term \(over 12 months\)/);
  assert.match(html, /Evidence: /); assert.match(html, /Owner: _+/); assert.match(html, /Forecast withheld/);
  assert.doesNotMatch(html, /undefined|NaN|\bnull\b/);
  assert.match(html, /table\{[^}]*table-layout:fixed/); assert.match(html, /thead\{display:table-header-group\}/); assert.match(html, /@page\{size:A4/); assert.match(html, /counter\(page\)/);
  assert.match(html, /\.card,\.chart,\.sec\{[^}]*page-break-inside:avoid/); assert.match(html, /tr\{page-break-inside:avoid/); assert.match(html, /overflow-wrap:anywhere/);
  // every table with a header row has it inside <thead> so it repeats on each page
  const tables = html.match(/<table>[\s\S]*?<\/table>/g) || [];
  assert.ok(tables.length >= 3);
  for (const t of tables) if (/<th/.test(t)) assert.match(t, /^<table>(<colgroup>[\s\S]*?<\/colgroup>)?<thead>/, 'header row must be in thead');
  assert.doesNotMatch(html, /<script/i);
});

test('management PDF: escapes advisor text and states the real data case without a DEMO label', () => {
  const evil = { ...FJ, findings: [{ ...FJ.findings[0], title: '<img src=x onerror=alert(1)>' }], recommendations: [], riskAlerts: { financial: [], operational: [], cannotAssess: [] }, planShortTerm: [], planMedium: [], planLong: [], conflicts: [] };
  const html = fullHtml(evil, false);
  assert.doesNotMatch(html, /<img src=x/); assert.match(html, /&lt;img src=x/); assert.doesNotMatch(html, /DEMO \/ SAMPLE DATA/);
  assert.match(html, /Nothing flagged for this horizon/);
});

test('advisor screen shows medium plan, scenarios, evidence, reliability and basis badges, and avoids horizontal overflow patterns', () => {
  const src = readFileSync('src/app/smb-advisor.tsx', 'utf8');
  for (const needle of ['Scenarios (simulation)', 'horizons.map', 'Evidence', 'Reliability', 'BASIS_COLOR', 'Relationships between areas', 'Cannot assess', 'Risk alerts']) assert.ok(src.includes(needle), needle);
  assert.doesNotMatch(src, /width:\s*\d{3,}|horizontal/);                            // no fixed wide widths and no sideways scroll; cards go through SmbGrid (1 column on phones, 2 when unfolded)
  const ui = readFileSync('src/components/smb-ui.tsx', 'utf8');
  assert.match(ui, /smbColumns/); assert.match(ui, /minWidth: 0/);
});

// ------------------------------------------------------------------ Advisor v2 (0.3.36)
const V2 = JSON.parse(readFileSync(new URL('./fixtures/smb-advisor-v2.json', import.meta.url), 'utf8'));
const V2THIN = JSON.parse(readFileSync(new URL('./fixtures/smb-advisor-v2-thin.json', import.meta.url), 'utf8'));

test('v2: components view has status badges, findings with basis and origin, and evidence lines with origin', () => {
  const cv = A.componentsView(V2);
  assert.equal(cv.length, 9);
  assert.ok(cv.every((c) => ['Assessed', 'Cannot assess'].includes(c.statusLabel)));
  const f = cv.find((c) => c.id === 'cash_flow_liquidity').findings[0];
  assert.ok(f.originLabel && f.basis && f.evidence.length && /Internal data/.test(f.evidence[0]));
  const thin = A.componentsView(V2THIN).filter((c) => c.status === 'cannot_assess');
  assert.ok(thin.length >= 5 && thin.every((c) => c.reason && c.findings.length === 0));
});

test('v2: coordination shows ranked priorities with the reason, conflicts with a status, and the formula', () => {
  const co = A.coordinationView(V2);
  assert.ok(co.priorities.length > 0 && co.priorities[0].rank === 1 && /^Rank 1: severity/.test(co.priorities[0].why));
  assert.ok(co.conflicts.some((x) => x.status === 'detected' && x.statusLabel === 'Conflict detected' && x.evidence.length > 0));
  assert.equal(co.detected, co.conflicts.filter((x) => x.status === 'detected').length);
  assert.match(co.rankFormula, /severity .* breadth .* evidence quality/);
  const thin = A.coordinationView(V2THIN);
  assert.ok(thin.conflicts.every((x) => x.status !== 'detected') && thin.conflicts.some((x) => x.statusLabel === 'Cannot assess' && /Cannot assess/.test(x.statement)));
});

test('v2: four action horizons with action, rationale, KPI, limitations, direction and evidence', () => {
  const hs = A.actionHorizons(V2);
  assert.deepEqual(hs.map((h) => h.horizon), ['immediate', 'next30', 'next90', 'longTerm']);
  assert.deepEqual(hs.map((h) => h.title), ['Immediate', 'Next 30 days', 'Next 90 days', 'Long term']);
  for (const h of hs) { assert.ok(h.items.length > 0, h.horizon); for (const x of h.items) { assert.ok(x.action && x.rationale && x.kpi && x.limitations && x.evidence.length > 0 && /^Expected direction: /.test(x.directionLabel)); } }
});

test('v2: public context is labelled, investment-style wording is absent, external AI is stated as not enabled', () => {
  const p = A.publicContextView(V2);
  assert.match(p.label, /not an investment recommendation/);
  assert.ok(p.rows.some((r) => r.value === '[investment-style wording withheld]'));
  assert.equal(A.publicContextView(V2THIN), null);
  assert.match(A.externalAiNote(V2), /not enabled \(requires explicit consent\)/);
  assert.match(A.externalAiNote({}), /requires explicit consent/);
  const all = JSON.stringify([A.componentsView(V2), A.coordinationView(V2), A.actionHorizons(V2)]);
  assert.ok(!/\b(buy|sell|hold|outperform|target price)\b/i.test(all));
});

test('v2: PDF sections include the four horizons and components, with basis labels and no undefined/NaN', () => {
  const secs = A.advisorSections(V2, (id) => id);
  const titles = secs.map((s) => s.title);
  assert.ok(titles.includes('Action plan: Immediate') && titles.includes('Action plan: Long term') && titles.includes('Analytical components'));
  assert.ok(!/undefined|NaN|null/.test(JSON.stringify(secs)));
  assert.equal(A.BASIS_LABEL.official, 'Official');
  assert.equal(A.BASIS_LABEL.market, 'Market data');
});

test('v2: screen renders components, coordination, four horizons, public context and the external AI note without overflow patterns', () => {
  const src = readFileSync(new URL('../src/app/smb-advisor.tsx', import.meta.url), 'utf8');
  for (const k of ['componentsView', 'coordinationView', 'actionHorizons', 'publicContextView', 'externalAiNote', 'Analytical components', 'Management priorities (ranked)', 'Conflicting signals', 'Prioritised action plan', 'KPI to watch', 'Limitations:']) assert.ok(src.includes(k), k);
  assert.ok(!/numberOfLines=\{1\}|whiteSpace:\s*'nowrap'|width:\s*\d{3,}/.test(src));
  assert.ok(!/fetch\(|anthropic|openai/i.test(src));
});
