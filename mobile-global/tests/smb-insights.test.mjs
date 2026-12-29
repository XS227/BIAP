// Run: node --experimental-strip-types --no-warnings --test tests/smb-insights.test.mjs
// Insight/scenario JSON below is a SYNTHETIC test fixture crafted from the v0.3.33 contract (not real company data).
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const C = await import('../src/lib/smb-charts-data.ts');
const X = await import('../src/lib/smb-export.ts');
const F = JSON.parse(readFileSync(new URL('./fixtures/results.json', import.meta.url), 'utf8'));

const ins = (o = {}) => ({ module: 'kpi', available: true, sample: false, currency: 'NOK', period: { from: '2025-01', to: '2025-03', label: '2025-01 to 2025-03' }, source: 'manual',
  executiveSummary: 'SYNTHETIC: Revenue rose and costs rose faster.', keyFindings: [{ text: 'Revenue grew 10 %', basis: 'calculated' }, { text: 'Next quarter looks flat', basis: 'estimated' }],
  positive: [{ text: 'Margin is stable', evidence: [{ metric: 'Margin', value: 22.5, unit: 'pct' }] }], risks: [{ text: 'Costs grew faster than revenue', severity: 'high', evidence: [{ metric: 'Costs growth', value: 14, unit: 'pct' }] }],
  periodComparison: { available: true, rows: [
    { label: 'Revenue', previous: 1000000, current: 1100000, change: 100000, changePct: 10, unit: 'NOK', direction: 'better' },
    { label: 'Costs', previous: 700000, current: 800000, change: 100000, changePct: 14.29, unit: 'NOK', direction: 'worse' },
    { label: 'Churn rate', previous: 5, current: 4, change: -1, changePct: -20, unit: 'pct', direction: 'better' },
    { label: 'Customers', previous: 100, current: 100, change: 0, changePct: 0, unit: 'num', direction: 'neutral' },
    { label: 'Cash ratio', previous: null, current: 1.2, change: null, changePct: null, unit: 'x', direction: 'unknown' }] },
  actions: [{ priority: 1, text: 'Review cost lines', horizon: 'short' }, { priority: 2, text: 'Plan pricing review', horizon: 'long' }],
  missingInformation: [{ field: 'customers', neededFor: 'revenue per customer' }], improve: [{ field: 'target_revenue', unlocks: 'target attainment' }], limits: ['Two periods only.'], ...o });

test('direction colours follow meaning, not sign', () => {
  assert.equal(C.directionColor('better'), C.DIR.better); assert.equal(C.directionColor('worse'), C.DIR.worse);
  assert.equal(C.directionColor('neutral'), C.DIR.neutral); assert.equal(C.directionColor('unknown'), C.DIR.unknown); assert.equal(C.directionColor(undefined), C.DIR.unknown);
  assert.equal(C.directionOfChange('Costs', 100, 120), 'worse'); assert.equal(C.directionOfChange('Churn rate', 5, 4), 'better');
  assert.equal(C.directionOfChange('Customer acquisition cost (CAC)', 10, 12), 'worse'); assert.equal(C.directionOfChange('Total debt', 50, 40), 'better');
  assert.equal(C.directionOfChange('Revenue', 100, 120), 'better'); assert.equal(C.directionOfChange('Revenue', null, 120), 'unknown'); assert.equal(C.directionOfChange('Revenue', 5, 5), 'neutral');
});

test('insight change bars: negative churn change is green, rising costs red, from the server direction', () => {
  const ch = C.insightCharts(ins()).find((c) => c.id === 'insight-changes');
  const col = (l) => ch.colors[ch.labels.findIndex((x) => x.startsWith(l))];
  assert.equal(col('Revenue'), C.DIR.better); assert.equal(col('Costs'), C.DIR.worse); assert.equal(col('Customers'), C.DIR.neutral);
  const pp = C.insightCharts(ins()).find((c) => c.id === 'insight-pp');   // 0.3.36: rates change in percentage points and live in their own chart
  assert.equal(pp.colors[pp.labels.indexOf('Churn rate')], C.DIR.better); assert.equal(pp.unit, 'pp'); assert.equal(pp.values[pp.labels.indexOf('Churn rate')], -1);
  assert.ok(!ch.labels.some((l) => l.startsWith('Cash ratio')), 'unknown change (no previous value) is not drawn');
  const pc = C.insightCharts(ins()).find((c) => c.id === 'insight-period');
  assert.deepEqual(pc.labels, ['Revenue', 'Costs']); assert.deepEqual(pc.series[1].values, [1100000, 800000]);
  assert.deepEqual(C.insightCharts(ins({ periodComparison: { available: false, reason: 'x', rows: [] } })), []);
});

test('risk gauge: real thresholds, screening-signal caption, safe zone never called safe-from-bankruptcy', () => {
  const g = C.chartsFor('risk', F.risk.result, F.risk.rows).find((c) => c.id === 'risk-gauge');
  assert.match(g.caption, /screening signal, not a guarantee/i); assert.match(g.caption, /distress zone below 1\.1/); assert.match(g.caption, /safe zone above 2\.6/);
  assert.ok(!g.zones.some((z) => /^safe$/i.test(z.label)));
  const html = X.chartHtml(g); assert.doesNotMatch(html, /guarantee(d)? (of )?(solvency|survival)/i);
});

test('liquidity chart is current/quick/cash ratio by year', () => {
  const liq = C.chartsFor('risk', F.risk.result, F.risk.rows).find((c) => c.id === 'risk-liq'); assert.ok(liq); assert.equal(liq.kind, 'line');
});

test('campaign ROAS: no break-even given means no profitable colouring and no reference line; with break-even there is a line, still no profit claim', () => {
  const none = C.chartsFor('campaign', F.campaign.result, F.campaign.rows).find((c) => c.id === 'camp-roas');
  assert.equal(none.ref, undefined); assert.ok(none.colors.every((c) => c === C.DIR.neutral)); assert.match(none.note, /not a guarantee of profit/); assert.doesNotMatch(none.note, /earned more than it cost/);
  const withBe = C.chartsFor('campaign', F.campaign.result, F.campaign.rows, { breakEvenRoas: 2 }).find((c) => c.id === 'camp-roas');
  assert.equal(withBe.ref.value, 2); withBe.values.forEach((v, i) => assert.equal(withBe.colors[i], v >= 2 ? C.DIR.better : C.DIR.worse)); assert.match(withBe.note, /not a guarantee of profit/);
  const fromIns = C.chartsFor('campaign', F.campaign.result, F.campaign.rows, { insight: ins({ module: 'campaign', positive: [{ text: 't', evidence: [{ metric: 'Break-even ROAS', value: 1.8, unit: 'x' }] }] }) }).find((c) => c.id === 'camp-roas');
  assert.equal(fromIns.ref.value, 1.8);
  assert.match(X.chartHtml(withBe), /Break-even ROAS 2\.00×/);
});

test('kpi: trend, profitability, target vs actual, period comparison and change bars come from the saved rows', () => {
  const cs = C.chartsFor('kpi', F.kpi.result, F.kpi.rows); const by = (id) => cs.find((c) => c.id === id);
  const rs = [...F.kpi.rows].sort((a, b) => String(a.period).localeCompare(String(b.period)));
  assert.deepEqual(by('kpi-trend').series[0].values, rs.map((r) => Number(r.revenue)));
  assert.deepEqual(by('kpi-profit').series[0].values, rs.map((r) => Number(r.revenue) - Number(r.costs)));
  assert.deepEqual(by('kpi-target-actual').series[1].values, rs.map((r) => Number(r.target_revenue)));
  const a = rs[rs.length - 2], b = rs[rs.length - 1];
  assert.deepEqual(by('kpi-period-compare').series[1].values.slice(0, 2), [Number(b.revenue), Number(b.costs)]);
  const ch = by('kpi-changes'); const ci = ch.labels.findIndex((l) => l.startsWith('Costs'));
  assert.equal(ch.colors[ci], Number(b.costs) > Number(a.costs) ? C.DIR.worse : C.DIR.better, 'costs rising is worse');
  assert.ok(C.chartsFor('kpi', F.kpi.result, F.kpi.rows.slice(0, 1)).every((c) => c.id !== 'kpi-changes'), 'one period: no comparison');
});

test('governance progress has the 100 % target reference line', () => { assert.equal(C.chartsFor('governance', F.governance.result, F.governance.rows).find((c) => c.id === 'gov-att').ref.value, 100); });

test('scenario input parsing never turns blank into zero', () => {
  assert.equal(C.parseScenarioNumber(''), null); assert.equal(C.parseScenarioNumber('  '), null); assert.equal(C.parseScenarioNumber('-3,5'), -3.5); assert.equal(C.parseScenarioNumber('+10'), 10);
  assert.equal(C.parseScenarioNumber('1 000'), 1000); assert.equal(C.parseScenarioNumber('abc'), 'invalid'); assert.equal(C.parseScenarioNumber('1e5'), 'invalid');
  const r = C.scenarioRequest({ priceChangePct: '5', volumeChangePct: '', costChangePct: 'x', debtChange: '-100 000' });
  assert.deepEqual(r.changes, { priceChangePct: 5, debtChange: -100000 }); assert.deepEqual(r.invalid, ['Cost change']);
});

test('scenario chart: simulation title, direction colours, rows without a baseline skipped', () => {
  const r = { simulation: true, label: 'Simulation: not your real data', assumptions: ['a'], baseline: {}, scenario: {}, unavailable: [], unchanged: 'saved data was not modified',
    delta: [{ metric: 'Profit', baseline: 100, scenario: 120, change: 20, unit: 'NOK', direction: 'better' }, { metric: 'Debt', baseline: 50, scenario: 60, change: 10, unit: 'NOK', direction: 'worse' }, { metric: 'Cash', baseline: null, scenario: 5, change: null, unit: 'NOK', direction: 'unknown' }] };
  const c = C.scenarioChart(r); assert.match(c.title, /^Simulation/); assert.deepEqual(c.colors, [C.DIR.better, C.DIR.worse]); assert.equal(C.scenarioChart({ ...r, delta: [] }), null);
});

const ARGS = { title: 'BIAP My Company: KPI', company: 'Fjordbakeri AS', sections: [{ title: 'Key figures', rows: [{ label: 'Revenue', value: '1 100 000 NOK' }] }], notice: 'Not advice.', generated: '2026-12-29' };

test('PDF: logo, company, date, period, currency, executive summary BEFORE the first chart and table, 8 sections, page rules', () => {
  const charts = C.chartsFor('kpi', F.kpi.result, F.kpi.rows);
  const html = X.reportHtml({ ...ARGS, charts, insight: ins() });
  assert.match(html, /<svg[^>]*width="38"/); assert.ok(html.includes('Fjordbakeri AS') && html.includes('2026-12-29') && html.includes('2025-01 to 2025-03') && html.includes('Currency: NOK'));
  const e = html.indexOf('Executive Summary'); assert.ok(e > 0 && e < html.indexOf('class="chart"') && e < html.indexOf('<h2>Results</h2>'), 'summary first');
  for (const s of ['Key Findings', 'Positive Indicators', 'Risk Indicators', 'Period Comparison', 'Recommended Actions', 'Missing Information', 'Improve Analysis', 'Limits of this analysis']) assert.ok(html.includes(s), s);
  assert.match(html, /\.card,\.chart,\.sec\{[^}]*page-break-inside:avoid;break-inside:avoid/); assert.match(html, /<div class="chart">/); assert.match(html, /counter\(page\)/);
  assert.ok(html.includes('class="foot"')); assert.ok(!html.includes('SAMPLE DATA'), 'real data is not labelled sample');
  assert.match(html, /color:#15803d|color:#16a34a/, 'better is green'); assert.ok(html.includes('#b91c1c') || html.includes('#dc2626'));
});

test('PDF: sample data is labelled DEMO / SAMPLE with a watermark', () => {
  const html = X.reportHtml({ ...ARGS, charts: [], insight: ins({ sample: true }) });
  assert.ok(html.includes('DEMO / SAMPLE DATA') && html.includes('class="wm"'));
});

test('PDF: no undefined / NaN / null text even with missing pieces', () => {
  const bad = ins({ executiveSummary: undefined, keyFindings: [{ text: null, basis: 'calculated' }], currency: null, period: null, periodComparison: { available: true, rows: [{ label: 'X', previous: null, current: null, change: null, changePct: null, unit: null, direction: 'unknown' }] } });
  for (const html of [X.reportHtml({ ...ARGS, company: undefined, charts: C.chartsFor('kpi', F.kpi.result, F.kpi.rows), insight: bad }), X.reportHtml({ ...ARGS, sections: [], charts: [] }), X.reportHtml({ ...ARGS, charts: [], insight: { ...ins(), available: false, reason: 'No data' } })]) {
    assert.doesNotMatch(html, /undefined|NaN|>\s*null\s*</); assert.ok(html.includes('My Company'));
  }
  assert.doesNotMatch(X.reportHtml({ ...ARGS, charts: Object.keys(F).flatMap((m) => C.chartsFor(m, F[m].result, F[m].rows)), insight: ins() }), /undefined|NaN/);
});

test('PDF: escapes insight text', () => {
  const html = X.reportHtml({ ...ARGS, charts: [], insight: ins({ executiveSummary: '<script>x</script>' }) });
  assert.ok(!html.includes('<script>x') && html.includes('&lt;script&gt;'));
});

test('full management report: all nine modules, summary first, unanalysed modules listed not padded', () => {
  const ids = ['risk', 'kpi', 'campaign', 'pricing', 'unit_economics', 'journey', 'behavior', 'voc', 'governance'];
  const modules = ids.map((id, i) => ({ id, title: `Module ${id}`, insight: i < 7 ? ins({ module: id, executiveSummary: `SYNTHETIC summary ${id}` }) : { ...ins(), available: false, reason: 'No saved data' }, charts: i === 1 ? C.chartsFor('kpi', F.kpi.result, F.kpi.rows) : [] }));
  const html = X.fullReportHtml({ ...ARGS, modules, advisorSections: [{ title: 'Summary', rows: [{ label: 'Modules used', value: '7 of 9' }] }], advisorCharts: [] });
  for (const id of ids.slice(0, 7)) assert.ok(html.includes(`SYNTHETIC summary ${id}`));
  assert.ok(html.indexOf('Executive Summary') < html.indexOf('<div class="mod">')); assert.match(html, /Not analysed[^<]*Module governance/);
  assert.equal((html.match(/<div class="mod">/g) || []).length, 8, '7 modules + advisor, no empty pages for modules without data');
  assert.match(html, /\.mod\{break-before:page/); assert.doesNotMatch(html, /undefined|NaN/);
  const empty = X.fullReportHtml({ ...ARGS, modules: modules.map((m) => ({ ...m, insight: { ...ins(), available: false } })) }); assert.match(empty, /No module has enough saved data/);
});

test('PDF charts never split: every chart card carries the avoid rule', () => {
  const html = X.reportHtml({ ...ARGS, charts: C.chartsFor('kpi', F.kpi.result, F.kpi.rows) });
  assert.match(html, /\.chart[,{]/); assert.ok((html.match(/<div class="chart">/g) || []).length >= 3);
});
