// Run: node --experimental-strip-types --no-warnings --test tests/smb-forecast.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
const F = await import('../src/lib/smb-forecast-format.ts');

const series = { id: 'revenue', label: 'Revenue', status: 'available', method: 'linear', methodLabel: 'linear trend', months: 12, reliability: 'moderate',
  history: [{ period: '2025-11', value: 100 }, { period: '2025-12', value: 110 }],
  points: [{ period: '2026-01', base: 120, low: 110, high: 130 }, { period: '2026-02', base: 130, low: 115, high: 145 }],
  scenarios: { best: [{ period: '2026-01', value: 130 }, { period: '2026-02', value: 145 }], base: [{ period: '2026-01', value: 120 }, { period: '2026-02', value: 130 }], worst: [{ period: '2026-01', value: 110 }, { period: '2026-02', value: 115 }] },
  backtest: { origins: 6, n: 20, mape: 4, wape: 4.2, naiveWape: 9.9, intervalCoverage: 0.85 }, assumptions: [], limitations: [] };

test('module loads (the client helper imports the shared api layer lazily enough for node)', () => { assert.ok(F, 'format module must load'); });

test('badge and withheld text', () => {
  if (!F) return;
  assert.deepEqual(F.badge(series), { label: 'Moderate reliability', color: '#2563eb' });
  assert.equal(F.badge({ ...series, reliability: 'indicative' }).label, 'Indicative only');
  assert.equal(F.badge({ status: 'withheld', points: [] }).label, 'Withheld');
  assert.match(F.withheldText({ status: 'withheld', reason: 'withheld: no monthly cash data (x).', points: [] }), /Cash flow module/);
  assert.match(F.withheldText({ status: 'withheld', reason: 'A forecast needs at least 6 consecutive months; there are 4.', points: [] }), /Add more months/);
});

test('chart rows: history then forecast with interval; axis covers band and never invents values', () => {
  if (!F) return;
  const rows = F.chartRows(series);
  assert.deepEqual(rows.map((r) => r.kind), ['history', 'history', 'forecast', 'forecast']);
  assert.equal(rows[3].low, 115); assert.equal(rows[3].high, 145);
  const ax = F.axisRange(rows);
  assert.ok(ax.min <= 100 && ax.max >= 145 && ax.min >= 0);
  assert.equal(F.axisRange([]), null);
  assert.deepEqual(F.chartRows({ ...series, status: 'withheld' }), []);
});

test('best/base/worst rows and number display', () => {
  if (!F) return;
  const r = F.scenarioRows(series, 'NOK');
  assert.equal(r[1].period, '2026-02'); assert.equal(r[1].best, '145\u00a0NOK'); assert.equal(r[1].worst, '115\u00a0NOK');
  assert.equal(F.fmtValue(null, 'revenue'), '—');
  assert.equal(F.fmtValue(12.5, 'customers'), '12.5');
  assert.match(F.intervalText(series.points[0], 'revenue', 'NOK'), /not a confidence level/);
});

test('break-even and sensitivity text', () => {
  if (!F) return;
  assert.match(F.breakEvenLines({ unavailable: true, reason: 'Break-even needs x.' })[0], /unavailable: Break-even needs x/);
  const l = F.breakEvenLines({ unavailable: false, breakEvenUnits: 85.7, breakEvenRevenue: 12857.14, price: 150, unitCost: 80, contributionPerUnit: 70, fixedCosts: 6000, fixedCostsBasis: 'assumption', fixedCostsSource: 'entered by you', marginOfSafetyPct: 25, limitations: ['L'] }, 'NOK');
  assert.match(l[0], /85\.7 units per month/); assert.equal(l[l.length - 1], 'L');
  assert.equal(F.sensitivityLine({ driver: 'price', deltaPct: 10, effect: 120, unit: 'NOK per month', metric: 'profit' }), '+10 % price: +120 NOK per month profit');
  assert.match(F.sensitivityLine({ driver: 'churn', deltaPct: -10, effect: null, unit: 'u', note: 'needs data' }), /not available – needs data/);
  assert.equal(F.FORECAST_LABEL, 'Simulation / forecast – not actual data');
});
