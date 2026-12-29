// Run: node --experimental-strip-types --no-warnings --test tests/smb-company.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { isCompanyScoped, companyHeaders, parseStoredCompany, parseCompanies, resolveActive, canDeleteCompany, isMainCompany, hasDemo, countryOptions, validateCompanyDraft, createBody, updateBody, deleteWarning, companyLabel } from '../src/lib/smb-company-format.ts';

const body = { companies: [{ id: 'main', name: 'My Co', industry: 'Retail', country: 'NO', currency: 'NOK', demo: false }, { id: 'c1', name: 'Second', currency: 'SEK' }, { id: 'demo', name: 'Fjordbakeri AS (Demo)', demo: true, currency: 'NOK' }, { nope: 1 }], active: 'c1', max: 20, currencies: ['NOK', 'SEK'], countries: ['NO', 'SE', 'DK', 'FI', 'DE'] };

test('header only on scoped routes and only with an id', () => {
  assert.deepEqual(companyHeaders('c1', '/datasets'), { 'X-BIAP-Company': 'c1' });
  for (const p of ['/companies', '/companies/c1/activate', '/workspaces', '/demo/company/load', '/demo/company?confirm=true', '/demo/workbook.xlsx']) assert.deepEqual(companyHeaders('c1', p), {}, p);
  assert.equal(isCompanyScoped('/demo/kpi'), true); assert.equal(isCompanyScoped('/import/preview'), true);
  assert.deepEqual(companyHeaders(null, '/datasets'), {}); assert.deepEqual(companyHeaders('  ', '/datasets'), {});
});
test('stored id parsing rejects junk', () => {
  assert.equal(parseStoredCompany('c1'), 'c1'); assert.equal(parseStoredCompany('a b'), null); assert.equal(parseStoredCompany(5), null); assert.equal(parseStoredCompany(''), null);
});
test('parse companies and resolve the active one', () => {
  const l = parseCompanies(body);
  assert.equal(l.companies.length, 3); assert.equal(l.companies[1].industry, ''); assert.equal(l.companies[2].demo, true); assert.equal(parseCompanies({}), null);
  assert.equal(resolveActive('demo', l), 'demo'); assert.equal(resolveActive('gone', l), 'c1'); assert.equal(resolveActive(null, { ...l, active: null }), 'main'); assert.equal(resolveActive('x', null), 'x');
});
test('delete rules: not main, not demo (demo has its own action)', () => {
  const l = parseCompanies(body).companies;
  assert.equal(isMainCompany(l[0], l), true); assert.equal(canDeleteCompany(l[0], l), false); assert.equal(canDeleteCompany(l[1], l), true); assert.equal(canDeleteCompany(l[2], l), false);
  assert.equal(hasDemo(l), true); assert.equal(hasDemo(l.slice(0, 2)), false);
  assert.match(deleteWarning(l[1]), /Only this company's data is deleted/); assert.equal(companyLabel(l[2]), 'Fjordbakeri AS (Demo) · DEMO');
});
test('drafts, countries and request bodies', () => {
  assert.deepEqual(countryOptions(['DE', 'NO', 'xx', 'SE']).slice(0, 5), ['NO', 'SE', 'DK', 'FI', 'DE']);
  assert.equal(validateCompanyDraft({ name: ' ', currency: '', industry: '', country: '' }).length, 2);
  assert.deepEqual(validateCompanyDraft({ name: 'A', currency: 'NOK', industry: '', country: 'NO' }), []);
  assert.deepEqual(createBody({ name: ' A ', currency: 'NOK', industry: '', country: 'NO' }), { name: 'A', currency: 'NOK', country: 'NO', companyType: 'smb' });
  assert.deepEqual(updateBody({ name: 'A', currency: 'NOK', industry: 'Bakery', country: 'NO' }), { name: 'A', industry: 'Bakery', country: 'NO' });
});

import { readFileSync } from 'node:fs';
test('every smb API helper sends the company header; tabs and company screens exist', () => {
  for (const f of ['smb-api.ts', 'smb-api-dash.ts', 'smb-api-insights.ts']) assert.match(readFileSync(`src/lib/${f}`, 'utf8'), /activeCompanyHeaders\(path\)/, f);
  for (const f of ['smb-import.tsx', 'smb-modules.tsx', 'smb-companies.tsx']) assert.ok(readFileSync(`src/app/${f}`, 'utf8').length > 500, f);
  assert.match(readFileSync('src/lib/smb-company-active.ts', 'utf8'), /biapSmbCompany|COMPANY_KEY/);
  assert.equal(readFileSync('src/lib/smb-company-format.ts', 'utf8').includes("'biapSmbCompany'"), true);
});
