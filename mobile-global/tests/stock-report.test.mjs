import test from 'node:test';
import assert from 'node:assert/strict';
const R = await import('../src/lib/stock-report.ts');
const { priceChartModel } = await import('../src/lib/markets-charts-data.ts');

const views = {
  freshness: { price: { ageDays: 75, limitDays: 7 }, statements: { periodAgeDays: 100, limitDays: 550, periodEnd: '2025-12-31', kind: 'annual' } },
  governance: { role: 'r', thresholds: { accept: 0.55, review: 0.35 } },
};

test('report sections: warnings first, empty sections left out, nothing invented', () => {
  const s = R.stockReportSections({ decisionRows: [['Investment tier', 'HOLD']], views, hasInvestmentRanking: true, warnings: ['Stored BLOCK stays until the next scan'] });
  assert.equal(s[0].title, 'Warnings and data age'); assert.match(s[0].rows[0].label, /Stored BLOCK/);
  assert.ok(s[0].rows.some((r) => /75 days old/.test(r.label)), 'stale price age is in the report');
  assert.deepEqual(s.find((x) => x.title === 'Decision').rows, [{ label: 'Investment tier', value: 'HOLD' }]);
  assert.ok(!s.some((x) => x.rows.length === 0));
  assert.ok(!s.some((x) => /Peer comparison|Latest quarter/.test(x.title)), 'no peer table or TTM data, so those sections are absent');
});

test('no data at all gives no empty headings', () => {
  for (const x of R.stockReportSections({ decisionRows: [], hasInvestmentRanking: false })) assert.ok(x.rows.length > 0, x.title);
});

test('price chart: none without history; stale end and source are stated in the note', () => {
  assert.deepEqual(R.stockReportCharts(null), []);
  const pts = Array.from({ length: 10 }, (_, i) => ({ date: `2026-10-${String(i + 1).padStart(2, '0')}`, close: 100 + i }));
  const model = priceChartModel({ status: 'AVAILABLE', points: pts, currency: 'USD', stale: true, source: 'yahoo-public-chart-global' });
  const [c] = R.stockReportCharts(model);
  assert.equal(c.kind, 'line'); assert.equal(c.labels.length, 10); assert.deepEqual(c.series[0].values, pts.map((p) => p.close));
  assert.match(c.note, /Stale: the last stored close is 2026-10-10/); assert.match(c.note, /yahoo-public-chart-global/);
  assert.match(c.title, /USD/);
});
