import test from 'node:test';
import assert from 'node:assert/strict';
import { insightView, riskEmptyText, earlyEmptyText } from '../src/lib/smb-insights-model.ts';

const base = { module: 'kpi', available: true, periodComparison: { available: false, rows: [] }, riskIndicators: [], earlyWarnings: [] };

test('two periods with every rule lacking data is NOT shown as "no risk found"', () => {
  const v = insightView({ ...base, sectionStatus: { riskIndicators: 'not_enough_data', earlyWarnings: 'not_enough_data' }, ruleCoverage: { rules: 4, checked: 0, triggered: 0, notEnoughData: 4 } });
  const r = riskEmptyText(v);
  assert.equal(r.level, 'insufficient'); assert.match(r.text, /Not enough data to judge risk/); assert.match(r.text, /not a clean result/);
  assert.doesNotMatch(r.text, /^No risk flagged/);
  assert.match(earlyEmptyText(v), /Not enough periods or fields/);
});
test('rules that ran and found nothing say how many ran', () => {
  const v = insightView({ ...base, sectionStatus: { riskIndicators: 'none_found', earlyWarnings: 'none_triggered' }, ruleCoverage: { rules: 4, checked: 3, triggered: 0, notEnoughData: 1 } });
  const r = riskEmptyText(v);
  assert.equal(r.level, 'none'); assert.match(r.text, /3 of 4 rules could run and none triggered; 1 lacked data/);
});
test('an older server without the new fields keeps the previous wording', () => {
  const v = insightView({ ...base });
  assert.match(riskEmptyText(v).text, /^No risk flagged by the rules\./);
  assert.equal(earlyEmptyText(v), 'No early warning signal found in the saved data.');
});
test('real risks are listed, with no empty-state text', () => {
  const v = insightView({ ...base, riskIndicators: [{ text: 'Costs grew faster than revenue', severity: 'medium' }] });
  assert.equal(riskEmptyText(v).text, ''); assert.equal(v.risks.length, 1);
});
