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
