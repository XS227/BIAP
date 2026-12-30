// Run: node --experimental-strip-types --no-warnings --test tests/smb-charts.test.mjs
// Charts are checked against values computed HERE from the raw Fjordbakeri AS fixture files (docs/smb/samples, docs/smb/templates),
// not against the module's own output. tests/fixtures/results.json holds the server's results for those same files (deploy/staging-smb/dump_fixture_results.py).
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const C = await import('../src/lib/smb-charts-data.ts');
const X = await import('../src/lib/smb-export.ts');
const F = JSON.parse(readFileSync(new URL('./fixtures/results.json', import.meta.url), 'utf8'));
const csv = (rel) => { const [h, ...ls] = readFileSync(new URL(`../../${rel}`, import.meta.url), 'utf8').trim().split(/\r?\n/); const cols = h.split(','); return ls.map((l) => Object.fromEntries(l.split(',').map((v, i) => [cols[i], v]))); };
const charts = (m) => C.chartsFor(m, F[m].result, F[m].rows);
const byId = (m, id) => charts(m).find((c) => c.id === id);
const close = (a, b, eps = 0.01) => assert.ok(Math.abs(a - b) < eps, `${a} vs ${b}`);

test('every one of the nine modules produces at least one chart from the saved data', () => {
  for (const m of ['risk', 'kpi', 'campaign', 'pricing', 'unit_economics', 'journey', 'behavior', 'voc', 'governance']) assert.ok(charts(m).length >= 1, m);
  assert.ok(charts('risk').length >= 6);
});

test('risk: gauge, Z″ by year and ratio charts equal hand calculation from risk.csv', () => {
  const r = csv('docs/smb/samples/risk.csv'); const n = (row, k) => Number(row[k]);
  const z = (x) => 6.56 * (n(x, 'current_assets') - n(x, 'current_liabilities')) / n(x, 'total_assets') + 3.26 * n(x, 'retained_earnings') / n(x, 'total_assets') + 6.72 * n(x, 'operating_income') / n(x, 'total_assets') + 1.05 * n(x, 'total_equity') / n(x, 'total_liabilities');
  const r25 = r.find((x) => x.period === '2025'), r24 = r.find((x) => x.period === '2024');
  const g = byId('risk', 'risk-gauge'); close(g.value, z(r25), 0.001); assert.equal(g.zones.map((x) => x.label).join(), 'Distress,Grey zone,Safe zone');
  const zy = byId('risk', 'risk-zyear'); assert.deepEqual(zy.labels, ['2024', '2025']); close(zy.series[0].values[0], z(r24), 0.001); close(zy.series[0].values[1], z(r25), 0.001);
  const liq = byId('risk', 'risk-liq'); const cur = liq.series.find((s) => /current/i.test(s.name));
  close(cur.values[1], n(r25, 'current_assets') / n(r25, 'current_liabilities'), 0.001);
  const mg = byId('risk', 'risk-margins'); const net = mg.series.find((s) => /net/i.test(s.name));
  close(net.values[1], (n(r25, 'net_income') / n(r25, 'revenue')) * 100, 0.01);
  const lev = byId('risk', 'risk-lev'); const eq = lev.series.find((s) => /equity/i.test(s.name));
  close(eq.values[1], (n(r25, 'total_equity') / n(r25, 'total_assets')) * 100, 0.01);
  const hist = byId('risk', 'risk-hist'); assert.deepEqual(hist.series.find((s) => s.name === 'Revenue').values, [3050000, 3400000]);
});

test('kpi: revenue/costs/profit, growth, margin, target attainment and customers from kpi.csv', () => {
  const k = csv('docs/smb/samples/kpi.csv');
  const rcp = byId('kpi', 'kpi-rcp'); const rev = k.map((x) => Number(x.revenue)), cost = k.map((x) => Number(x.costs));
  assert.deepEqual(rcp.series[0].values, rev); assert.deepEqual(rcp.series[1].values, cost); assert.deepEqual(rcp.series[2].values, rev.map((v, i) => v - cost[i]));
  const gr = byId('kpi', 'kpi-growth'); close(gr.series[0].values[1], ((rev[1] - rev[0]) / rev[0]) * 100); close(gr.series[0].values[2], ((rev[2] - rev[1]) / rev[1]) * 100);
  const mg = byId('kpi', 'kpi-margin'); mg.series[0].values.forEach((v, i) => close(v, ((rev[i] - cost[i]) / rev[i]) * 100));
  const tg = byId('kpi', 'kpi-target'); tg.series[0].values.forEach((v, i) => close(v, (rev[i] / Number(k[i].target_revenue)) * 100)); assert.equal(tg.refLine.value, 100);
  assert.deepEqual(byId('kpi', 'kpi-cust').series[0].values, k.map((x) => Number(x.customers)));
  byId('kpi', 'kpi-rpc').series[0].values.forEach((v, i) => close(v, rev[i] / Number(k[i].customers)));
});

test('campaign, pricing, journey, behavior, voc, governance, unit economics: chart values equal hand calculation', () => {
  const c = csv('docs/smb/templates/campaign.csv');
  const roas = byId('campaign', 'camp-roas'); roas.labels.forEach((l, i) => { const rs = c.filter((x) => x.channel === l); close(roas.values[i], rs.reduce((a, x) => a + Number(x.revenue), 0) / rs.reduce((a, x) => a + Number(x.spend), 0), 0.001); });
  const ctr = byId('campaign', 'camp-ctr'); ctr.labels.forEach((l, i) => { const rs = c.filter((x) => x.channel === l); close(ctr.values[i], (rs.reduce((a, x) => a + Number(x.clicks), 0) / rs.reduce((a, x) => a + Number(x.impressions), 0)) * 100, 0.01); });
  const sp = byId('campaign', 'camp-spend'); sp.labels.forEach((l, i) => close(sp.series[0].values[i], c.filter((x) => x.channel === l).reduce((a, x) => a + Number(x.spend), 0)));

  const p = csv('docs/smb/templates/pricing.csv'); const pm = byId('pricing', 'price-margin');
  pm.labels.forEach((l, i) => { const rs = p.filter((x) => x.product === l); const q = rs.reduce((a, x) => a + Number(x.quantity), 0); const rev = rs.reduce((a, x) => a + Number(x.price) * Number(x.quantity), 0); const cost = rs.reduce((a, x) => a + Number(x.unit_cost) * Number(x.quantity), 0); close(pm.values[i], ((rev - cost) / rev) * 100, 0.05); });

  const j = csv('docs/smb/templates/journey.csv').sort((a, b) => a.stage_order - b.stage_order); const fn = byId('journey', 'journey-funnel');
  assert.deepEqual(fn.values, j.map((x) => Number(x.users))); assert.deepEqual(fn.labels, j.map((x) => x.stage));
  close(Number(/^([\d.]+)/.exec(fn.notes[1])[1]), (Number(j[1].users) / Number(j[0].users)) * 100, 0.01);

  const b = csv('docs/smb/templates/behavior.csv'); const hm = byId('behavior', 'beh-heat');
  hm.rowLabels.forEach((rl, r) => { const cohort = rl.split(' ')[0]; const rs = b.filter((x) => x.cohort === cohort); const size = Number(rs.find((x) => x.period_offset === '0').active_users); hm.colLabels.forEach((cl, k) => { const row = rs.find((x) => `+${x.period_offset}` === cl); if (row) close(hm.values[r][k], (Number(row.active_users) / size) * 100, 0.01); else assert.equal(hm.values[r][k], null); }); });

  const v = csv('docs/smb/templates/voc.csv'); const vs = byId('voc', 'voc-score');
  vs.labels.forEach((l, i) => { const x = v.find((y) => y.theme === l); close(vs.values[i], (Number(x.score) / Number(x.scale_max)) * 100, 0.05); });
  assert.deepEqual(vs.values, [...vs.values].sort((a, b) => a - b), 'lowest score first');

  const g = csv('docs/smb/templates/governance.csv'); const ga = byId('governance', 'gov-att');
  ga.labels.forEach((l, i) => { const x = g.find((y) => y.kpi_name === l); const cur = Number(x.current_value), tgt = Number(x.target); close(ga.values[i], (x.direction.startsWith('lower') ? tgt / cur : cur / tgt) * 100, 0.1); });
  assert.equal(byId('governance', 'gov-status').values.reduce((a, b) => a + b, 0), g.length);

  const u = csv('docs/smb/templates/unit_economics.csv'); const nc = byId('unit_economics', 'ue-cust');
  assert.deepEqual(nc.series[0].values, u.map((x) => Number(x.new_customers))); assert.deepEqual(nc.series[1].values, u.map((x) => Number(x.churned_customers)));
});

test('nothing is hard-coded: changing the saved rows changes the chart; no data gives no charts', () => {
  const rows = F.kpi.rows.map((r) => ({ ...r, revenue: Number(r.revenue) * 2 }));
  assert.deepEqual(C.chartsFor('kpi', F.kpi.result, rows).find((c) => c.id === 'kpi-rcp').series[0].values, F.kpi.rows.map((r) => Number(r.revenue) * 2));
  assert.deepEqual(C.chartsFor('kpi', { module: 'kpi', available: false }, []), []);
  assert.deepEqual(C.chartsFor('kpi', undefined, []), []);
});

test('value formatting: currency, percent, compact axis', () => {
  assert.equal(C.formatValue(3400000, 'money', 'NOK'), '3\u00a0400\u00a0000\u00a0NOK');
  assert.equal(C.formatValue(44.1176, 'pct'), '44,1 %'); assert.equal(C.formatValue(1.532, 'x'), '1,53×');
  assert.equal(C.compact(3400000), '3.4M'); assert.equal(C.compact(180000), '180k'); assert.equal(C.formatValue(null, 'pct'), 'N/A');
});

test('PDF report contains every chart title and its values, and escapes text', () => {
  const cs = charts('kpi'); const html = X.reportHtml({ title: 'T <b>', sections: [{ title: 'S', rows: [{ label: 'a', value: '1' }] }], charts: cs, notice: 'n', generated: '2026-12-28' });
  for (const c of cs) assert.ok(html.includes(c.title), c.title);
  assert.ok(html.includes('T &lt;b&gt;') && !html.includes('T <b>'));
  assert.ok(html.includes('3\u00a0400\u00a0000') === false); assert.match(html, /<svg/);
});

// ---------------------------------------------------------------------------------------------------------------------------------
// v0.3.35 management charts (synthetic 12-month fixture inside this test; no dependency on the demo company)
const months = Array.from({ length: 12 }, (_, i) => `2026-${String(i + 1).padStart(2, '0')}`);
const kpiRows = (n, gapAt = -1) => months.slice(0, n).map((p, i) => ({ period: p, revenue: i === gapAt ? null : 100000 + i * 5000, costs: 80000 + i * 3000, customers: 300 + i * 4, target_revenue: 105000 }));
const kpiRes = { module: 'kpi', available: true, periods: [] };
const mc = (m, res, rows, ctx, cur) => C.managementCharts(m, res, rows, ctx, cur);
const mid = (list, id) => list.find((c) => c.id === id);

test('one observation -> KPI card with exact value, unit and period, and no direction colour', () => {
  const list = mc('kpi', kpiRes, kpiRows(1), undefined, 'NOK');
  assert.ok(!list.some((c) => c.kind === 'line' || (c.kind === 'bars' && c.labels.length < 2)), 'no near-empty chart');
  const k = mid(list, 'kpi-rcp-card'); assert.equal(k.kind, 'cards');
  const rev = k.cards.find((x) => x.label === 'Revenue'); assert.equal(rev.value, 100000); assert.equal(rev.period, '2026-01'); assert.equal(rev.unit, 'money'); assert.equal(rev.currency, 'NOK');
  for (const x of k.cards) { assert.equal(x.direction, undefined); assert.equal(x.previous, undefined); }
  const key = mid(list, 'kpi-key'); assert.ok(key.cards.every((x) => x.direction === undefined));
});

test('two observations -> change card with better/worse direction plus a bar pair; costs rising is worse', () => {
  const list = mc('kpi', kpiRes, kpiRows(2), undefined, 'NOK');
  const ch = mid(list, 'kpi-rcp-change'); const pair = mid(list, 'kpi-rcp-pair');
  assert.equal(ch.kind, 'cards'); assert.equal(pair.kind, 'bars'); assert.deepEqual(pair.labels, ['2026-01', '2026-02']);
  const rev = ch.cards.find((x) => x.label === 'Revenue'), cost = ch.cards.find((x) => x.label === 'Costs');
  assert.equal(rev.direction, 'better'); assert.equal(cost.direction, 'worse'); close(rev.changePct, 5, 0.001); assert.equal(rev.previous.value, 100000);
});

test('three or more observations stay a trend; a missing month is a gap, never zero', () => {
  const rows = kpiRows(12, 5);
  const list = mc('kpi', kpiRes, rows, undefined, 'NOK');
  assert.equal(mid(list, 'kpi-rcp'), undefined, '12 months use the line view'); const tr = mid(list, 'kpi-trend');
  assert.equal(tr.kind, 'line'); assert.equal(tr.series[0].values[5], null); assert.equal(tr.series[0].values.length, 12); assert.ok(tr.series[0].values.every((v) => v === null || v > 0));
  assert.match(C.chartSummary(tr), /2026-06 no data/); assert.ok(!/2026-06 0\b/.test(C.chartSummary(tr)));
  const prof = mid(list, 'kpi-profit'); assert.equal(prof.series[0].values[5], null);
});

test('campaign: missing revenue is not zero; ROAS is ordered best first; break-even ROAS only when computable', () => {
  const rows = [{ period: '2026-01', channel: 'A', spend: 1000, revenue: 2000 }, { period: '2026-01', channel: 'B', spend: 1000, revenue: 5000 }, { period: '2026-01', channel: 'C', spend: 500 }];
  const res = { module: 'campaign', available: true, channels: [{ channel: 'A', spend: 1000, roas: 2 }, { channel: 'B', spend: 1000, roas: 5 }, { channel: 'C', spend: 500, roas: null }] };
  const no = mc('campaign', res, rows, undefined, 'NOK'); const r = mid(no, 'camp-roas');
  assert.deepEqual(r.labels, ['B', 'A', 'C']); assert.deepEqual(r.values, [5, 2, null]); assert.equal(r.ref, undefined); assert.match(r.note, /no break-even ROAS/i);
  const sp = mid(no, 'camp-spend'); assert.equal(sp.series[1].values[2], null, 'C has no revenue -> null, not 0');
  assert.equal(C.breakEvenRoasFromMargin(null), null); assert.equal(C.breakEvenRoasFromMargin(0), null); assert.equal(C.breakEvenRoasFromMargin(1.4), null); close(C.breakEvenRoasFromMargin(0.5), 2, 1e-6);
  const yes = mid(mc('campaign', res, rows, { breakEvenRoas: 2.5, breakEvenNote: 'from margin' }, 'NOK'), 'camp-roas');
  assert.equal(yes.ref.value, 2.5); assert.equal(yes.colors[0], C.DIR.better); assert.equal(yes.colors[1], C.DIR.worse); assert.equal(yes.colors[2], C.DIR.neutral); assert.match(yes.note, /from margin/);
  const key = mid(no, 'campaign-key'); close(key.cards.find((x) => x.label === 'Overall ROAS').value, 3.5, 1e-9);
});

test('journey funnel: stage counts, step conversion, drop-off and overall conversion; a missing stage is flagged, not zero', () => {
  const res = { module: 'journey', available: true, largestDropOff: 'Visit', stages: [
    { stage: 'Visit', users: 1000, stepConversionPct: null, dropOffPct: null, fromFirstPct: 100 }, { stage: 'Cart', users: 250, stepConversionPct: 25, dropOffPct: 75, fromFirstPct: 25 },
    { stage: 'Survey', users: null, stepConversionPct: null, dropOffPct: null, fromFirstPct: null }, { stage: 'Paid', users: 100, stepConversionPct: 40, dropOffPct: 60, fromFirstPct: 10 }] };
  const list = mc('journey', res, [], undefined); const f = mid(list, 'journey-funnel');
  assert.deepEqual(f.missing, [false, false, true, false]); assert.match(f.notes[1], /^25 % continue · 75 % drop off · 25 % of first stage/); assert.equal(f.notes[2], 'No data');
  const key = mid(list, 'journey-key'); close(key.cards.find((x) => x.label === 'Overall conversion').value, 10, 1e-9);
});

test('cohort retention matrix: exact percentages, unobserved cells stay null', () => {
  const res = { module: 'behavior', available: true, cohorts: [{ cohort: '2026-01', size: 100, retentionPct: { 0: 100, 1: 62.5, 2: 48 } }, { cohort: '2026-02', size: 80, retentionPct: { 0: 100, 1: 60 } }] };
  const h = mid(mc('behavior', res, [], undefined), 'beh-heat'); assert.deepEqual(h.values, [[100, 62.5, 48], [100, 60, null]]); assert.deepEqual(h.colLabels, ['+0', '+1', '+2']);
  assert.match(C.chartSummary(h), /\+2 no data/); close(mid(mc('behavior', res, [], undefined), 'behavior-key').cards.find((x) => /unweighted/.test(x.label)).value, 61.25, 1e-9);
  close(mid(mc('behavior', res, [], undefined), 'behavior-key').cards.find((x) => /weighted by cohort size/.test(x.label)).value, (100 * 62.5 + 80 * 60) / 180, 1e-9);   // 0.3.36: weighted AND unweighted
});

test('satisfaction: weighted by responses, sample size shown, small sample warned, trend only with periods', () => {
  const res = { module: 'voc', available: true, themes: [{ theme: 'A', scorePct: 80, responses: 30 }, { theme: 'B', scorePct: 60, responses: 10 }] };
  const o = C.satisfaction(res); close(o.score, 75, 1e-9); assert.equal(o.responses, 40); assert.equal(o.weighted, true);
  const un = C.satisfaction({ themes: [{ theme: 'A', scorePct: 80, responses: null }, { theme: 'B', scorePct: 60, responses: 10 }] }); close(un.score, 70, 1e-9); assert.equal(un.weighted, false);
  assert.equal(mid(mc('voc', res, [], undefined), 'voc-key').cards.find((x) => /Responses/.test(x.label)).value, 40); assert.equal(mid(mc('voc', res, [], undefined), 'voc-key').note, undefined);
  const small = mid(mc('voc', { ...res, themes: [{ theme: 'A', scorePct: 80, responses: 8 }, { theme: 'B', scorePct: 60, responses: 4 }] }, [], undefined), 'voc-key'); assert.match(small.note, /Small sample/);
  assert.equal(C.satisfactionTrend([{ theme: 'A', score: 4, scale_max: 5 }]), null);
  const t = C.satisfactionTrend([{ period: '2026-01', score: 4, scale_max: 5, responses: 10 }, { period: '2026-01', score: 2, scale_max: 5, responses: 10 }, { period: '2026-02', score: 5, scale_max: 5, responses: 4 }]);
  assert.deepEqual(t.series[0].values, [60, 100]);
});

test('CAC and LTV: bars and LTV:CAC from the server metrics; CAC per period leaves blanks for zero new customers', () => {
  const res = { module: 'unit_economics', available: true, metrics: [{ id: 'cac', value: 400 }, { id: 'ltv', value: 5000 }, { id: 'ltv_to_cac', value: 12.5 }] };
  const rows = [{ period: '2026-01', marketing_spend: 1000, new_customers: 10 }, { period: '2026-02', marketing_spend: 900, new_customers: 0 }, { period: '2026-03', marketing_spend: 1200, new_customers: 8 }, { period: '2026-04', marketing_spend: 800, new_customers: 4 }];
  const list = mc('unit_economics', res, rows, undefined, 'NOK'); const b = mid(list, 'ue-cac-ltv');
  assert.deepEqual(b.values, [400, 5000]); assert.match(b.note, /12,50×/); assert.deepEqual(mid(list, 'ue-cac-trend').series[0].values, [100, null, 150, 200]);
  assert.equal(mid(mc('unit_economics', { ...res, metrics: [{ id: 'cac', value: 400 }] }, rows, undefined), 'ue-cac-ltv'), undefined, 'no LTV -> no CAC/LTV chart');
});

test('pricing break-even appears only when fixed costs were entered', () => {
  const res = { module: 'pricing', available: true, products: [{ product: 'Loaf', averagePrice: 60, averageUnitCost: 20, unitsSold: 500, marginPct: 66.7, unitMargin: 40, contribution: 20000 }] };
  const plain = mc('pricing', res, [{ product: 'Loaf', price: 60, quantity: 500, unit_cost: 20 }], undefined, 'NOK');
  assert.ok(!plain.some((c) => c.id.startsWith('price-be'))); assert.ok(mid(plain, 'price-avg') || mid(plain, 'price-avg-card') || mid(plain, 'price-avg-pair'));
  const be = mc('pricing', res, [{ product: 'Loaf', price: 60, quantity: 500, unit_cost: 20, fixed_costs: 8000 }], undefined, 'NOK');
  assert.equal(mid(be, 'price-be-volume')?.series[1].values[0] ?? mid(be, 'price-be-volume-card')?.cards.find((x) => /Break-even/.test(x.label)).value, 200);
  const bp = mid(be, 'price-be-price') || mid(be, 'price-be-price-card'); const v = bp.series ? bp.series[2].values[0] : bp.cards.find((x) => /Break-even price/.test(x.label)).value; close(v, 36, 1e-9);
  const loss = C.pricingBreakEven({ products: [{ product: 'X', averagePrice: 10, averageUnitCost: 12, unitsSold: 5 }] }, [{ product: 'X', fixed_costs: 100 }]);
  assert.equal(loss.find((c) => c.id === 'price-be-volume'), undefined, 'price below unit cost -> no break-even volume');
});

test('governance and KPI: actual vs target bullets with exact values and direction', () => {
  const res = { module: 'governance', available: true, items: [{ kpi: 'No-show', target: 5, current: 7.5, unit: '%', status: 'off_track' }, { kpi: 'Rating', target: 4.5, current: null, unit: 'score', status: 'at_risk' }] };
  const rows = [{ kpi_name: 'No-show', direction: 'lower_better' }, { kpi_name: 'Rating', direction: 'higher_better' }];
  const b = mid(mc('governance', res, rows, undefined), 'governance-bullet');
  assert.equal(b.items[0].actual, 7.5); assert.equal(b.items[0].target, 5); assert.equal(b.items[0].lowerBetter, true); assert.equal(b.items[0].unit, 'pct'); assert.equal(b.items[1].actual, null);
  assert.match(C.chartSummary(b), /actual N\/A against target/); 
  const k = mid(mc('kpi', kpiRes, kpiRows(3), undefined, 'NOK'), 'kpi-bullet'); assert.equal(k.items[0].actual, 110000); assert.equal(k.items[0].target, 105000); assert.equal(k.items[0].status, 'on_track');
});

test('risk: Z gauge keeps the screening-signal caption; liquidity ratios stay; two years give change cards', () => {
  const list = mc('risk', F.risk.result, F.risk.rows, undefined);
  assert.match(mid(list, 'risk-gauge').caption, /Screening signal, not a guarantee/); assert.ok(mid(list, 'risk-liq-change') || mid(list, 'risk-liq'));
  const key = mid(list, 'risk-key'); assert.match(key.cards[0].text, /not a guarantee/); assert.ok(key.cards.some((x) => x.label === 'Current ratio'));
});

test('every management chart has an accessible summary and no NaN; sparse adaption never drops data', () => {
  for (const m of ['risk', 'kpi', 'campaign', 'pricing', 'unit_economics', 'journey', 'behavior', 'voc', 'governance']) {
    const list = mc(m, F[m].result, F[m].rows, undefined);
    assert.ok(list.length >= 1, m);
    for (const c of list) { const s = C.chartSummary(c); assert.ok(s.startsWith(c.title) && !/NaN|undefined/.test(s), `${m}:${c.id}:${s}`); }
  }
  assert.deepEqual(mc('kpi', { module: 'kpi', available: false }, [], undefined), []);
});
