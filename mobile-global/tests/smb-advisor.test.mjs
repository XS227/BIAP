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
