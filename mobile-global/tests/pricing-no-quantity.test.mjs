import test from 'node:test';
import assert from 'node:assert/strict';
import { toSections } from '../src/lib/smb-format.ts';
import { managementChartsV2 } from '../src/lib/smb-charts-v2.ts';

const result = { module: 'pricing', available: true, products: [
  { product: 'Bread', observations: 2, unitsSold: null, revenue: null, averagePrice: 46, averageUnitCost: 30, unitMargin: 16, marginPct: 34.78, contribution: null, priceVsCompetitorPct: null, elasticity: null, elasticityNote: 'Needs the quantity sold at each price.', quantityNote: 'No quantity entered for this product: prices and margins are simple averages of your rows; revenue, units, contribution and elasticity are not calculated.' },
] };

test('pricing without quantity renders sections with N/A and never throws', () => {
  const s = toSections(result, 'NOK');
  const text = JSON.stringify(s);
  assert.ok(s.length >= 1); assert.match(text, /N\/A/); assert.doesNotMatch(text, /NaN|undefined|null/);
});
test('pricing charts handle missing revenue and units without throwing', () => {
  const charts = managementChartsV2('pricing', result, [{ product: 'Bread', price: 45, unit_cost: 30 }], { insight: null }, 'NOK');
  assert.ok(Array.isArray(charts));
  assert.doesNotMatch(JSON.stringify(charts), /NaN/);
});
