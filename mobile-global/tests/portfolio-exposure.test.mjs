import test from 'node:test';
import assert from 'node:assert/strict';
const { portfolioExposure, exposureLines } = await import('../src/lib/portfolio-exposure.ts');

const alloc = [
  { ticker: 'AAA', country: 'US', currency: 'USD', weight_pct: 30, sector: 'Technology' },
  { ticker: 'BBB', country: 'SE', currency: 'SEK', weight_pct: 25, sector: 'Industrials' },
  { ticker: 'CCC', country: 'SE', currency: 'SEK', weight_pct: 20, sector: null },
  { ticker: 'DDD', country: 'GB', currency: 'GBP', weight_pct: 10, sector: 'Technology' },
];

test('exposure sums by country, currency and sector, with unclassified kept visible', () => {
  const e = portfolioExposure(alloc, 15);
  assert.equal(e.invested, 85); assert.equal(e.cash, 15); assert.equal(e.positions, 4);
  assert.deepEqual(e.byCountry.map((r) => [r.label, r.weightPct]), [['SE', 45], ['US', 30], ['GB', 10]]);
  assert.deepEqual(e.byCurrency[0], { label: 'SEK', weightPct: 45 });
  assert.deepEqual(e.bySector.map((r) => [r.label, r.weightPct]), [['Technology', 40], ['Industrials', 25], ['Unclassified', 20]]);
  assert.equal(e.unclassifiedPct, 20); assert.deepEqual(e.largest, { ticker: 'AAA', weightPct: 30 });
  assert.ok(e.warnings.some((w) => /20\.0% has no sector classification, so sector concentration is understated/.test(w)));
  const expected = 1 / ([30, 25, 20, 10].map((w) => (w / 85) ** 2).reduce((a, b) => a + b, 0));
  assert.ok(Math.abs(e.effectivePositions - expected) < 1e-9);
});

test('limits are reported, never corrected; no limit means no breach warning', () => {
  const e = portfolioExposure(alloc, 15, { maxPositionPct: 25, maxCountryPct: 40 });
  assert.ok(e.warnings.some((w) => /AAA is 30\.0%, above the 25% position limit/.test(w)));
  assert.ok(e.warnings.some((w) => /SE is 45\.0% of the portfolio by country, above the 40% country limit/.test(w)));
  assert.ok(!e.warnings.some((w) => /by sector/.test(w)), 'no sector limit given, so no sector breach');
  assert.ok(!portfolioExposure(alloc, 15).warnings.some((w) => /limit|above/.test(w)));
  assert.equal(e.byCountry[0].weightPct, 45);
});

test('empty, zero-weight and missing values give no summary and never throw', () => {
  assert.equal(portfolioExposure([], 100), null); assert.equal(portfolioExposure(undefined, null), null);
  assert.equal(portfolioExposure([{ ticker: 'X', weight_pct: 0 }, { ticker: 'Y', weight_pct: Number.NaN }], 100), null);
  const e = portfolioExposure([{ ticker: 'X', weight_pct: 50 }], undefined);
  assert.equal(e.cash, 50); assert.equal(e.byCountry[0].label, 'Unknown'); assert.equal(e.byCurrency[0].label, 'Unknown');
  assert.deepEqual(exposureLines(null), []);
  assert.match(exposureLines(portfolioExposure(alloc, 15)).join('\n'), /Invested 85\.0% • Cash 15\.0% • 4 positions/);
});

test('each limit is checked on its own dimension; at the limit is not a breach; Unclassified is never a sector breach', () => {
  const a = [{ ticker: 'A', country: 'US', currency: 'USD', weight_pct: 30, sector: 'Tech' }, { ticker: 'B', country: 'SE', currency: 'SEK', weight_pct: 30, sector: 'Tech' }, { ticker: 'C', country: 'SE', currency: 'SEK', weight_pct: 20, sector: null }];
  const at = portfolioExposure(a, 20, { maxPositionPct: 30, maxCountryPct: 50, maxSectorPct: 60 });
  assert.ok(!at.warnings.some((w) => /limit/.test(w)), 'exactly at the limit is allowed');
  const over = portfolioExposure(a, 20, { maxPositionPct: 29.9, maxCountryPct: 49, maxSectorPct: 59 });
  assert.equal(over.warnings.filter((w) => /limit/.test(w)).length, 3);
  assert.ok(over.warnings.some((w) => /Tech is 60\.0% of the portfolio by sector, above the 59% sector limit/.test(w)));
  const nulls = portfolioExposure(a, 20, { maxPositionPct: null, maxCountryPct: undefined });
  assert.ok(!nulls.warnings.some((w) => /limit/.test(w)));
  const mostlyUnclassified = portfolioExposure([{ ticker: 'X', country: 'US', currency: 'USD', weight_pct: 80, sector: null }], 20, { maxSectorPct: 10 });
  assert.ok(!mostlyUnclassified.warnings.some((w) => /sector limit/.test(w)));
  assert.ok(mostlyUnclassified.warnings.some((w) => /no sector classification/.test(w)));
});
