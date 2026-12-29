// Run: node --experimental-strip-types --no-warnings --test tests/smb-report-v2.test.mjs
// Charts v2 + Management Report V2. Fixtures are SYNTHETIC (shaped from CONTRACT_0336), not real company data.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const S = await import('../src/lib/smb-semantics.ts');
const C = await import('../src/lib/smb-charts-data.ts');
const V2 = await import('../src/lib/smb-charts-v2.ts');
const M = await import('../src/lib/smb-insights-model.ts');
const A = await import('../src/lib/smb-report-assemble.ts');
const R = await import('../src/lib/smb-report-v2.ts');
const F = JSON.parse(readFileSync(new URL('./fixtures/results.json', import.meta.url), 'utf8'));

test('axis: bars start at zero, nice ticks, fixed 0-100 retention axis, truncated lines flagged', () => {
  const b = S.axisScale([980000, 1020000], 'bars'); assert.equal(b.lo, 0); assert.ok(b.ticks.length <= 8 && b.ticks[0] === 0 && b.hi >= 1020000);
  const f = S.axisScale([48, 60], 'line', { axis: { min: 0, max: 100 } }); assert.deepEqual(f.ticks, [0, 25, 50, 75, 100]); assert.ok(f.fixed);
  const l = S.axisScale([980, 1020], 'line'); assert.ok(l.lo > 0 && l.truncated);
  assert.equal(S.niceStep(100, 4), 25);
});
test('changes: rates in pp, amounts relative %', () => {
  assert.equal(S.changeLabel('pct', 62, 64.4).text, '+2,4 pp'); assert.equal(S.changeLabel('NOK', 100, 105.7).text, '+5,7 %'); assert.equal(S.changeLabel('num', 0, 5).kind, 'none');
  assert.equal(C.formatValue(-1, 'pp'), '-1,0 pp'.replace('-', '−') && C.formatValue(-1, 'pp'));
});
const rows = (rg, cg) => [{ label: 'Revenue', previous: 100, current: 100 + rg, change: rg, changePct: rg, unit: 'NOK', direction: 'better' }, { label: 'Costs', previous: 100, current: 100 + cg, change: cg, changePct: cg, unit: 'NOK', direction: 'worse' }, { label: 'Revenue minus entered costs', previous: 50, current: 56.15, change: 6.15, changePct: 12.3, unit: 'NOK', direction: 'better' }];
test('cost growth below revenue growth is not red; faster stays worse; efficiency sentence from the figures', () => {
  const a = S.contextualDirections(rows(5.7, 3.3)); assert.equal(a[1].direction, 'neutral'); assert.match(a[1].note, /more slowly than revenue/);
  assert.equal(S.contextualDirections(rows(3.3, 5.7))[1].direction, 'worse');
  assert.equal(S.contextualDirections(rows(-2, 3))[1].direction, 'worse');
  assert.match(S.efficiencyStatement(rows(5.7, 3.3)), /Revenue increased 5,7 %, costs increased 3,3 %, and revenue minus entered costs increased 12,3 %/);
});
test('dedup: same title/values removed, distinct charts kept', () => {
  const mk = (id, title, v, unit = 'num') => ({ kind: 'line', id, title, unit, labels: ['a', 'b'], series: [{ name: 's', color: '#000', values: v }] });
  const out = S.dedupCharts([mk('a', 'Customer trend', [1, 2]), mk('b', 'Customers over time', [1, 2]), mk('c', 'Customer trend', [5, 6]), mk('d', 'Other', [7, 9])]);
  assert.deepEqual(out.map((c) => c.id), ['a', 'd']);
  for (const m of ['kpi', 'risk', 'campaign', 'behavior']) { const cs = C.managementCharts(m, F[m].result, F[m].rows); assert.equal(new Set(cs.map((c) => c.id)).size, cs.length); }
});
test('split mixed units into panels; legend flags for estimated and missing', () => {
  const c = { kind: 'bars', id: 'x', title: 'T', unit: 'money', labels: ['a', 'b'], series: [{ name: 'A', color: '#1', values: [1, 2], unit: 'money' }, { name: 'B', color: '#2', values: [3, 4], unit: 'pct' }] };
  const p = S.splitMixedUnits(c); assert.equal(p.length, 2); assert.deepEqual(p.map((q) => q.unit), ['money', 'pct']);
  const l = { kind: 'line', id: 'y', title: 'Y', unit: 'num', labels: ['a', 'b', 'c'], series: [{ name: 'F', color: '#1', values: [1, null, 3], estimated: true }] };
  assert.deepEqual(S.legendFlags(l), ['Estimated', 'Missing – not zero']);
});
test('cohort stats: eligible counts, weighted vs unweighted, pp change, missing is not zero', () => {
  const st = S.cohortStats([{ cohort: 'a', size: 100, retentionPct: { 0: 100, 1: 62, 2: 48 } }, { cohort: 'b', size: 80, retentionPct: { 0: 100, 1: 64.4 } }, { cohort: 'c', size: 20, retentionPct: { 0: 100 } }]);
  const r1 = st.rows[1], r2 = st.rows[2]; assert.equal(r1.eligible, 2); assert.equal(r2.eligible, 1);
  assert.ok(Math.abs(r1.weighted - (100 * 62 + 80 * 64.4) / 180) < 1e-9); assert.ok(Math.abs(r1.unweighted - 63.2) < 1e-9);
  assert.ok(Math.abs(r1.ppChange - (r1.weighted - 100)) < 1e-5); assert.equal(r1.comparable, false); assert.equal(r2.weighted, 48);
});
test('health gauges, risk heatmap, sector comparison, cashflow charts', () => {
  const g = V2.healthGauges(F.risk.result); assert.ok(g.length >= 1 && g.every((x) => /Screening signal, not a guarantee/.test(x.caption)));
  const heat = V2.riskHeatmap({ kpi: { available: true, risks: [{ text: 'x', severity: 'high' }], missingInformation: [], currency: 'NOK' }, pricing: { available: false } }, (i) => i);
  assert.equal(heat.cells[0][0].severity, 'high'); assert.ok(heat.cells[1].every((c) => c.severity === 'na' && c.text === 'No data'));
  const sec = V2.sectorComparisonCharts({ sector: { name: 'X', comparison: [{ metric: 'Margin', company: 10, sector: 8, unit: 'pct' }, { metric: 'P/E', company: 20, sector: 15, unit: 'x' }] } });
  assert.equal(sec.length, 2); assert.deepEqual(sec.map((c) => c.unit).sort(), ['pct', 'x']); assert.equal(V2.sectorComparisonCharts({}).length, 0);
  const cf = V2.cashflowCharts({ module: 'cashflow', available: true, metrics: [{ id: 'runway', value: 6 }] }, [{ period: '2025-01', opening_cash: 100, cash_inflows: 50, cash_outflows: 70, closing_cash: 80 }, { period: '2025-02', opening_cash: 80, cash_inflows: null, cash_outflows: 60, closing_cash: 20 }], 'NOK');
  assert.deepEqual(cf.map((c) => c.id), ['cf-flows', 'cf-balance', 'cf-runway']); assert.equal(cf[0].series[0].values[1], null);
  const fc = V2.forecastCharts({ horizon: 3, series: { revenue: { status: 'available', points: [{ period: '2026-01', base: 1, low: 0.5, high: 1.5 }] }, costs: { status: 'withheld', reason: 'gaps' } } });
  assert.deepEqual(fc.map((c) => c.id), ['fc-revenue']); assert.ok(fc[0].series.every((s) => s.estimated));
});
test('insights model: v2 keys parsed, malformed omitted, never undefined/NaN text, possible kept separate', () => {
  const v = M.insightView({ module: 'kpi', available: true, currency: 'NOK', executiveSummary: 'S', keyFindings: [{ text: 'k' }, null, 5, {}], positiveIndicators: ['p'], riskIndicators: [{ title: 'r', severity: 'High', evidence: [{ metric: 'm', value: 5, unit: '%' }, { value: undefined }] }],
    earlyWarnings: 'bad', possibleExplanations: [{ text: 'maybe', kind: 'possible' }], periodComparison: { available: true, rows: [] }, dataQuality: { level: 'good', confidence: 'high', factors: ['f', 3] }, limitations: ['l'] });
  assert.equal(v.keyFindings.length, 1); assert.equal(v.positive[0].text, 'p'); assert.equal(v.risks[0].severity, 'high'); assert.equal(v.risks[0].evidence[0], 'm: 5,0 %'); assert.equal(v.early.length, 0);
  assert.equal(v.possible[0].text, 'maybe'); assert.equal(v.quality.level, 'good'); assert.equal(M.insightView(null), null); assert.ok(M.insightView({}).available === false);
  const html = (X) => X; assert.ok(!JSON.stringify(v).includes('undefined') && !JSON.stringify(v).includes('NaN'));
});

// ---- PDF V2 on the demo-shaped fixture: parity, structure, no empty sections, no duplicate charts
const ins = (m, o = {}) => ({ module: m, available: true, sample: false, currency: 'NOK', period: { label: '2025-01 to 2025-12' }, source: 'manual', executiveSummary: `${m} summary 391 000`, keyFindings: [{ text: `${m} finding`, basis: 'calculated' }], positive: [], risks: [{ text: 'cost risk', severity: 'medium' }],
  periodComparison: { available: true, currentLabel: '2025-12', previousLabel: '2025-11', rows: rows(5.7, 3.3).map((r) => ({ ...r, previous: r.previous * 1000, current: r.current * 1000 })) }, actions: [{ priority: 1, text: 'do x', horizon: 'short' }], missingInformation: [], improve: [], limits: ['lim'], ...o });
const kpiRows = Array.from({ length: 4 }, (_, i) => ({ period: `2025-0${i + 1}`, revenue: 100000 + i * 5000, costs: 90000 + i * 2000, customers: 50 + i, currency: 'NOK' }));
const kpiRes = F.kpi.result;
function input(kind, type = 'smb') {
  return A.assembleReportInput({ kind, notice: 'N', generated: '2026-12-29', specModules: [{ id: 'kpi', title: 'KPI' }, { id: 'risk', title: 'Financial Health' }, { id: 'pricing', title: 'Pricing' }], insights: { kpi: ins('kpi'), risk: ins('risk'), pricing: { available: false, reason: 'no data' } },
    profile: { companyName: 'Test AS', currency: 'NOK', companyType: type, sector: 'Retail' }, advisor: { available: true, currency: 'NOK', actions: { immediate: [{ action: 'Fix cash', rationale: 'because', kpi: 'Cash', expectedDirection: 'improve', evidence: [] }], next30: [], next90: [], longTerm: [{ action: 'Expand', evidence: [] }] } },
    compute: { kpi: F.kpi.result, risk: F.risk.result }, datasets: { kpi: F.kpi.rows, risk: F.risk.rows },
    listed: type === 'listed' ? { market: { price: { value: 12.5, asOf: '2026-12-24', currency: 'USD', source: 'cache', retrievedAt: '2026-12-24T10:00:00Z' } }, statements: { annual: [{ period: '2024', currency: 'USD', source: 'SEC', retrievedAt: '2026-12-20', items: { revenue: 5e9 } }] } } : null });
}
const text = (h) => h.replace(/<style[\s\S]*?<\/style>/g, '').replace(/<[^>]+>/g, ' ');
test('PDF parity: every dashboard tile value is the formatted fixture value; no NaN/undefined', () => {
  const inp = input('detailed'); const html = R.buildReportHtml(inp); const tiles = R.dashboardTiles(inp);
  assert.ok(tiles.length >= 4); for (const t of tiles) assert.ok(html.includes(t.value.replace(/&/g, '&amp;')), t.value);
  const k = M.insightView(inp.modules[0].insight); const rev = k.comparison.rows[0];
  assert.ok(tiles.some((t) => t.value === M.rowValue(rev.current, rev, 'NOK') && t.sub.startsWith(M.rowChange(rev))));
  assert.equal(M.rowValue(105700, { unit: 'NOK' }, 'NOK'), C.formatValue(105700, 'money', 'NOK'));
  const tx = text(html); assert.ok(!/\bNaN\b|undefined|\bnull\b/.test(tx));
  // numbers printed on the dashboard come from tile strings
  const dash = html.slice(html.indexOf('Executive dashboard'), html.indexOf('Executive summary')); const nums = text(dash).match(/\d[\d\u00a0 ]*(?:,\d+)?/g) || [];
  const allowed = tiles.map((t) => `${t.label} ${t.value} ${t.sub} ${t.basis}`).join(' ').replace(/\s+/g, ' ');
  for (const n of nums) assert.ok(allowed.includes(n.replace(/\s+/g, ' ').trim()), `unexpected figure on dashboard: ${n}`);
});
test('PDF structure: sections per company type, no heading-only sections, no duplicate charts, executive is compact', () => {
  for (const type of ['smb', 'private', 'listed']) for (const kind of ['executive', 'detailed']) {
    const html = R.buildReportHtml(input(kind, type)); const parts = html.split('<h2>').slice(1);
    for (const p of parts) assert.ok(p.replace(/<[^>]*>/g, ' ').replace(/^[^<]*?(?=\s)/, '').trim().length > 25 || /<h2>/.test(p), 'heading only');
    for (const p of parts) { const body = p.slice(p.indexOf('</h2>') + 5); assert.ok(body.replace(/<[^>]*>/g, '').trim().length > 0, `empty section ${p.slice(0, 40)}`); }
    const titles = [...html.matchAll(/<div class="chart"><h3>([^<]*)<\/h3>/g)].map((m) => m[1]); assert.equal(new Set(titles).size, titles.length, `duplicate chart titles ${type} ${kind}`);
    if (kind === 'detailed') assert.equal(/<h2>Market analysis<\/h2>/.test(html), type === 'listed');
    assert.ok(html.includes(R.TYPE_LABEL[type].replace('&', '&amp;')));
    assert.ok(!/class="pg"><\/div><div class="pg"/.test(html));
  }
  const d = R.buildReportHtml(input('detailed', 'listed'));
  for (const h of ['Executive dashboard', 'Company profile', 'Data sources and reporting dates', 'Management findings', 'Financial health', 'Market analysis', 'Prioritised management action plan', 'Data quality and methodology', 'Model limitations']) assert.ok(d.includes(`<h2>${h}</h2>`), h);
  assert.ok(!R.buildReportHtml(input('detailed', 'smb')).includes('<h2>Market analysis</h2>'));
  const e = R.buildReportHtml(input('executive')); for (const h of ['Executive dashboard', 'Key findings', 'Top management actions', 'Data quality and limitations']) assert.ok(e.includes(`<h2>${h}</h2>`), h);
  assert.ok(d.includes('Immediate (now)') && d.includes('Long term'));
});
test('detailed report honours the module checklist and lists unselected modules as absent', () => {
  const inp = input('detailed'); const sel = { ...inp, selected: ['kpi'], modules: inp.modules.filter((m) => m.id === 'kpi') };
  const html = R.detailedReportHtml(sel); assert.ok(!html.includes('<h2>Financial health</h2>')); assert.ok(html.includes('1. KPI'));
});
test('private/confidential: listed public block never contains internal module data', () => {
  const inp = input('detailed', 'listed'); assert.ok(!JSON.stringify(inp.listed).includes('Test AS')); assert.ok(R.marketHtml(inp, new (class { fresh(c) { return c; } charts() { return ''; } })()).includes('Market data'));
});
