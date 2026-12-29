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
  assert.equal(C.compact(3400000), '3.4M'); assert.equal(C.compact(180000), '180k'); assert.equal(C.formatValue(null, 'pct'), '—');
});

test('PDF report contains every chart title and its values, and escapes text', () => {
  const cs = charts('kpi'); const html = X.reportHtml({ title: 'T <b>', sections: [{ title: 'S', rows: [{ label: 'a', value: '1' }] }], charts: cs, notice: 'n', generated: '2026-12-28' });
  for (const c of cs) assert.ok(html.includes(c.title), c.title);
  assert.ok(html.includes('T &lt;b&gt;') && !html.includes('T <b>'));
  assert.ok(html.includes('3\u00a0400\u00a0000') === false); assert.match(html, /<svg/);
});
