import test from 'node:test';
import assert from 'node:assert/strict';
const { chartSpecs, showTable, showCharts, DISPLAY_MODES } = await import('../src/lib/markets-charts-data.ts');

const analysis = {
  signals: [{ agent: 'fundamental', vote: 0.7, confidence: 0.8 }, { agent: 'comparison', vote: 0, confidence: 0.25 }, { agent: 'risk', vote: -0.2, confidence: 0.6 }],
  company: { return_1m_pct: 2.5, return_3m_pct: null, return_6m_pct: -4, volatility_annualized_pct: 28.4, max_drawdown_pct: 18, net_margin_pct: 10.8, revenue_yoy_pct: null },
  marketViews: { comparison: { scope: 'SECTOR', ownPe: 35, sectorMedianPe: 30, comparedMetric: 'P/E', peerCount: 14 } },
};

test('agent votes: an abstaining agent is listed as unavailable, never plotted as neutral', () => {
  const votes = chartSpecs(analysis).find((c) => c.id === 'agent-votes');
  assert.deepEqual(votes.data.map((d) => d.label), ['fundamental', 'risk']);
  assert.deepEqual(votes.unavailable, ['comparison']);
  assert.equal(votes.min, -1); assert.equal(votes.max, 1);
  assert.equal(votes.data[1].tone, 'negative');
});

test('missing values are dropped, never drawn as zero', () => {
  const returns = chartSpecs(analysis).find((c) => c.id === 'returns');
  assert.deepEqual(returns.data.map((d) => d.label), ['1M', '6M']);
  assert.deepEqual(returns.unavailable, ['3M']);
  const ratios = chartSpecs(analysis).find((c) => c.id === 'ratios');
  assert.deepEqual(ratios.unavailable, ['Revenue growth YoY']);
});

test('drawdown is shown as a historical loss with a no-guarantee note; valuation only with a stated sector benchmark', () => {
  const risk = chartSpecs(analysis).find((c) => c.id === 'risk');
  assert.equal(risk.data.find((d) => d.label.startsWith('Max drawdown')).value, -18);
  assert.match(risk.note, /not a limit on future losses/);
  const val = chartSpecs(analysis).find((c) => c.id === 'valuation');
  assert.deepEqual(val.data.map((d) => d.value), [35, 30]);
  assert.match(val.note, /14 peers; median only/);
  const noBench = chartSpecs({ ...analysis, marketViews: { comparison: { scope: 'MARKET_WIDE_CONTEXT_ONLY', ownPe: 35 } } });
  assert.equal(noBench.find((c) => c.id === 'valuation'), undefined);
});

test('nothing to plot gives no charts, and display modes are table / charts / both', () => {
  assert.deepEqual(chartSpecs(undefined), []);
  assert.deepEqual(chartSpecs({ signals: [], company: {} }), []);
  assert.deepEqual(DISPLAY_MODES, ['table', 'charts', 'both']);
  assert.deepEqual(DISPLAY_MODES.map((m) => [showTable(m), showCharts(m)]), [[true, false], [false, true], [true, true]]);
});

test('price chart model keeps real stored closes, states a stale end and returns nothing without verified history', async () => {
  const { priceChartModel } = await import('../src/lib/markets-charts-data.ts');
  const pts = Array.from({ length: 300 }, (_, i) => ({ date: `d${String(i).padStart(3, '0')}`, close: 100 + i }));
  const m = priceChartModel({ status: 'AVAILABLE', points: pts, currency: 'USD', source: 'yahoo-public-chart-global', stale: true, note: 'Stored history ends d299.', adjustment: 'raw close' }, 50);
  assert.equal(m.columns.length, 50); assert.equal(m.last.close, 399); assert.ok(m.columns.every((c) => pts.some((p) => p.date === c.date && p.close === c.close)));
  assert.equal(m.min, m.columns[0].close); assert.equal(m.max, 399); assert.equal(m.columns.at(-1).ratio, 1); assert.equal(m.columns[0].ratio, 0);
  assert.ok(m.stale && m.notes.some((t) => /Thinned from 300 to 50 stored points \(actual closes kept, none averaged\)/.test(t)) && m.notes.includes('Stored history ends d299.'));
  assert.ok(Math.abs(m.changePct - ((399 / m.first.close) - 1) * 100) < 1e-9);
  const small = priceChartModel({ status: 'AVAILABLE', points: [{ date: 'a', close: 5 }, { date: 'b', close: 5 }] });
  assert.equal(small.columns[0].ratio, 0); assert.equal(small.changePct, 0);
  assert.equal(priceChartModel(undefined), null); assert.equal(priceChartModel({ status: 'UNAVAILABLE', points: [] }), null);
  assert.equal(priceChartModel({ status: 'AVAILABLE', points: [{ date: 'a', close: 5 }] }), null);
  assert.equal(priceChartModel({ status: 'AVAILABLE', points: [{ date: 'a', close: -1 }, { date: 'b', close: Number.NaN }, { date: 'c', close: 7 }] }), null);
});
