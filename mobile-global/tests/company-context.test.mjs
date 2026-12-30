import test from 'node:test';
import assert from 'node:assert/strict';
import { resolveContext, modulePlan, planText, LEGACY_TO_COMPANY_MODULE } from '../src/lib/company-context.ts';

const amzn = { country: 'US', exchange: 'NASDAQ', ticker: 'AMZN', currency: 'USD', name: 'Amazon.com Inc' };
const demo = { id: 'demo', name: 'Fjordbakeri AS (Demo)', companyType: 'smb', currency: 'NOK', demo: true };
const listedCo = { id: 'c2', name: 'Volvo test profile', companyType: 'listed', currency: 'SEK', demo: false, listing: { country: 'SE', exchange: 'NASDAQ_STOCKHOLM', ticker: 'VOLV B', isin: 'SE0000115446' } };

test('company choice reads My Company and marks the demo as fictional', () => {
  const c = resolveContext('company', amzn, demo);
  assert.equal(c.kind, 'company'); assert.match(c.label, /DEMO \(fictional\)/); assert.equal(c.instrument, null);
});
test('listed choice reads the Market issuer', () => {
  const c = resolveContext('listed', amzn, demo);
  assert.equal(c.kind, 'listed'); assert.equal(c.instrument.ticker, 'AMZN');
});
test('a listed-type company exposes its linked listing without converting the profile', () => {
  const c = resolveContext('listed', null, listedCo);
  assert.equal(c.kind, 'listed'); assert.equal(c.instrument.ticker, 'VOLV B'); assert.equal(c.instrument.currency, 'SEK'); assert.equal(c.company.id, 'c2');
});
test('nothing selected is explicit, not a guess', () => { assert.equal(resolveContext('listed', null, null).kind, 'none'); });
test('company choice with no company falls back to the listed issuer, then to none', () => {
  assert.equal(resolveContext('company', amzn, null).kind, 'listed');
  assert.equal(resolveContext('company', null, null).kind, 'none');
});
test('module plan: saved data opens, missing data asks only for that module, issuer-only modules say so', () => {
  const ctx = resolveContext('company', amzn, demo);
  assert.deepEqual(modulePlan('pricing', ctx, ['pricing', 'kpi']), { mode: 'company-open', companyModule: 'pricing' });
  assert.deepEqual(modulePlan('pricing', ctx, ['kpi']), { mode: 'company-enter', companyModule: 'pricing' });
  assert.deepEqual(modulePlan('sql', ctx, ['kpi']), { mode: 'company-analytics', kind: 'sql' });
  assert.deepEqual(modulePlan('eda', ctx, []), { mode: 'company-enter', companyModule: 'kpi' });
  for (const [k, kind] of [['anomaly', 'anomaly'], ['swot', 'strategy'], ['market-entry', 'strategy'], ['plan', 'strategy'], ['forecast', 'forecast'], ['eda', 'eda']]) assert.deepEqual(modulePlan(k, ctx, ['kpi']), { mode: 'company-analytics', kind }, k);
  assert.deepEqual(modulePlan('governance', ctx, ['governance']), { mode: 'company-open', companyModule: 'governance' });
  assert.deepEqual(modulePlan('crm', ctx, ['kpi']), { mode: 'company-unsupported' });
  assert.deepEqual(modulePlan('pricing', resolveContext('listed', amzn, demo), ['pricing']), { mode: 'issuer' });
});
test('every mapped module id exists on the server', async () => {
  const ids = ['kpi', 'risk', 'pricing', 'unit_economics', 'campaign', 'governance', 'journey', 'voc', 'behavior', 'cashflow'];
  for (const v of Object.values(LEGACY_TO_COMPANY_MODULE)) assert.ok(ids.includes(v), v);
});
test('texts never promise estimates', () => {
  const ctx = resolveContext('company', amzn, demo);
  for (const p of [{ mode: 'company-open', companyModule: 'kpi' }, { mode: 'company-enter', companyModule: 'kpi' }, { mode: 'company-analytics', kind: 'sql' }, { mode: 'company-unsupported' }]) assert.doesNotMatch(planText(p, ctx), /estimat|assum/i);
});
