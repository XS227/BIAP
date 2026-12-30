// Run: node --experimental-strip-types --no-warnings --test tests/smb-listed.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import * as L from '../src/lib/smb-listed-format.ts';
import { parseCompanies, typeSwitchText, createBody, updateBody, validateCompanyDraft, parseCompanyType, companyTypeLabel, COMPANY_TYPES } from '../src/lib/smb-company-format.ts';
import { moduleCardsFrom, SMB_MODULE_CARDS } from '../src/lib/smb-dash-format.ts';
import { importModuleTitle } from '../src/lib/smb-import-format.ts';
import { periodGranularity, FIELD_HELP } from '../src/lib/smb-format.ts';

test('company types: lazy default SMB, parse listing, switch text keeps data', () => {
  const l = parseCompanies({ companies: [{ id: 'a', name: 'Old' }, { id: 'b', name: 'L', companyType: 'listed', sector: 'Energy', listing: { country: 'NO', exchange: 'XOSL', ticker: 'EQNR' }, refresh: { autoRefresh: 'weekly' } }, { id: 'c', companyType: 'bogus' }], active: 'a' });
  assert.equal(l.companies[0].companyType, 'smb'); assert.equal(l.companies[1].companyType, 'listed'); assert.equal(l.companies[1].listing.ticker, 'EQNR'); assert.equal(l.companies[1].autoRefresh, 'weekly'); assert.equal(l.companies[2].companyType, 'smb');
  assert.equal(parseCompanyType('private'), 'private'); assert.equal(COMPANY_TYPES.length, 3); assert.match(companyTypeLabel('private'), /Non-listed/);
  assert.match(typeSwitchText('smb', 'listed'), /All saved data.*kept/); assert.match(typeSwitchText('listed', 'smb'), /no longer refreshed/);
  assert.equal(createBody({ name: 'A', currency: 'NOK', industry: '', country: 'NO', companyType: 'listed', sector: ' Oil ' }).companyType, 'listed');
  assert.equal(createBody({ name: 'A', currency: 'NOK', industry: '', country: 'NO' }).companyType, 'smb');
  assert.equal(updateBody({ name: 'A', currency: 'NOK', industry: '', country: 'NO', companyType: 'private', sector: 'x' }).companyType, 'private');
  assert.equal(validateCompanyDraft({ name: 'A', currency: 'NOK', industry: '', country: 'NO', sector: 'x'.repeat(61) }).length, 1);
});

test('markets, search validation, link body', () => {
  const m = L.parseMarkets({ countries: [{ country: 'NO', name: 'Norway', exchanges: [{ code: 'XOSL', label: 'Oslo Bors', currency: 'NOK' }] }, { bad: 1 }] });
  assert.equal(m.length, 1); assert.equal(L.exchangesOf(m, 'NO')[0].code, 'XOSL'); assert.deepEqual(L.exchangesOf(m, 'SE'), []);
  assert.match(L.searchProblem('', '', 'ab'), /country/); assert.match(L.searchProblem('NO', '', 'ab'), /exchange/); assert.match(L.searchProblem('NO', 'X', 'a'), /2 characters/); assert.equal(L.searchProblem('NO', 'X', 'ab'), null);
  assert.equal(L.looksLikeIsin('no0010096985'), true); assert.equal(L.looksLikeIsin('EQNR'), false);
  assert.deepEqual(L.linkBody({ ticker: 'EQNR', name: 'Equinor' }, 'NO', 'XOSL'), { country: 'NO', exchange: 'XOSL', ticker: 'EQNR', name: 'Equinor' });
});

test('missing values are never zero; provenance line always names source, period, retrieval date, currency', () => {
  assert.equal(L.fmtNumber(null), 'Not available'); assert.equal(L.fmtMoney(undefined), 'Not available'); assert.equal(L.fmtPct(NaN), 'Not available'); assert.equal(L.fmtNumber(0), '0');
  assert.equal(L.fmtMoney(1_500_000_000, 'NOK'), '1.5 bn NOK'); assert.equal(L.fmtPct(12.34, true), '+12.3%');
  const line = L.provLine(L.provOf({ source: 'SEC EDGAR', period: 'FY2025', retrievedAt: '2026-12-01T10:00:00Z', currency: 'USD' }, 'official'));
  assert.equal(line, 'Source: SEC EDGAR · Period: FY2025 · Retrieved: 2026-12-01 · Currency: USD');
  assert.match(L.provLine({ kind: 'official' }), /Source: not given · Period: not given · Retrieved: not given · Currency: not given/);
  assert.equal(L.provKind('manual'), 'internal'); assert.equal(L.provKind('provider'), 'market'); assert.equal(L.provKind('zzz'), 'unavailable'); assert.equal(L.PROV_ORDER.length, 6);
});

test('statements are newest first with key items first', () => {
  const c = L.statementCards([{ period: '2023', items: { netIncome: 5, revenue: 100, odd_item: null }, currency: 'EUR', source: 'ESEF', retrievedAt: '2026-01-02' }, { period: '2024', items: { revenue: 120 }, currency: 'EUR' }]);
  assert.equal(c[0].period, '2024'); assert.equal(c[1].lines[0].label, 'Revenue'); assert.equal(c[1].lines[0].value, '100 EUR'); assert.equal(c[1].lines[2].value, 'Not available'); assert.equal(c[1].prov.kind, 'official');
  assert.deepEqual(L.statementCounts({ statements: { annual: [1, 2], quarterly: [] }, cashflowStatements: [1] }), { annual: 2, quarterly: 0, cashflow: 1 });
});

test('market rows: price, cap, performance, ratios with provenance; unavailable keeps the reason', () => {
  const rows = L.marketRows({ market: { price: { value: 250.5, asOf: '2026-12-28', currency: 'NOK', source: 'Oslo', kind: 'market', retrievedAt: '2026-12-29' }, marketCap: { value: 8e11, currency: 'NOK' }, performance: { '1y': 5.2, '3y': null } },
    ratios: { eps: { value: 3.1, basis: 'calculated', inputs: { netIncome: 100 } }, pe: { value: 12, basis: 'provider' }, pb: { unavailable: true, reason: 'No equity' } } });
  assert.equal(rows[0].prov.kind, 'market'); assert.equal(rows[0].value, '250.5 NOK'); assert.equal(rows[1].value, '800 bn NOK');
  assert.equal(rows.find((r) => r.label === 'Performance 1 year').value, '+5.2%'); assert.equal(rows.find((r) => r.label === 'Performance 3 year').prov.kind, 'unavailable');
  assert.equal(rows.find((r) => r.label === 'Performance 10 year').value, 'Not available');
  const eps = rows.find((r) => r.label === 'EPS'); assert.equal(eps.prov.kind, 'calculated'); assert.match(eps.note, /Net income 100/);
  assert.equal(rows.find((r) => r.label === 'P/E').prov.kind, 'market'); assert.equal(rows.find((r) => r.label === 'P/E').value, '12x');
  const pb = rows.find((r) => r.label === 'P/B'); assert.equal(pb.value, 'Not available'); assert.equal(pb.note, 'No equity');
  assert.equal(rows.find((r) => r.label === 'EV/EBITDA').prov.kind, 'unavailable');
});

test('history shows available vs requested years and never pads', () => {
  const h = L.historySummary({ yearsAvailable: 3, years: [{ period: '2023', revenueGrowthPct: 4.5, netMarginPct: null, revenue: 12_000_000, currency: 'EUR' }, { period: '2024', revenueGrowthPct: 6 }], notes: ['Only 3 years filed.'] }, 10);
  assert.equal(h.short, true); assert.match(h.line, /3 of 10 requested years/); assert.equal(h.rows[0].period, '2024'); assert.equal(h.rows[1].cells[0].value, '4.5%'); assert.equal(h.rows[1].cells[1].value, 'Not available'); assert.equal(h.rows[1].cells[2].value, '12 m EUR'); assert.deepEqual(h.notes, ['Only 3 years filed.']);
  assert.match(L.historySummary({}, 5).line, /No annual statements/); assert.equal(L.historySummary({ yearsAvailable: 5, years: [] }, 5).short, false);
});

test('public signals are labelled and separate', () => {
  assert.match(L.SIGNAL_TITLE, /Public signal – not management advice, not mixed with your internal data/);
  const s = L.signalLines({ signals: { agentConsensus: { verdict: 'neutral', score: 0.5, raw: { x: 1 } }, risk: { band: 'low' } } });
  assert.equal(s.consensus.length, 2); assert.equal(s.risk[0].value, 'low'); assert.deepEqual(L.signalLines({}), { consensus: [], risk: [] });
});

test('populate: only risk, kpi and cashflow; explicit replace consent; internal metrics are never filled', () => {
  assert.deepEqual(L.POPULATE_MODULES.map((m) => m.id), ['risk', 'kpi', 'cashflow']);
  assert.deepEqual(L.populateBody(['risk', 'unit_economics', 'campaign', 'cashflow'], { risk: true, cashflow: false, campaign: true }), { modules: ['risk', 'cashflow'], replace: ['risk'] });
  assert.deepEqual(L.populateBody(['kpi'], {}), { modules: ['kpi'], replace: [] });
  assert.equal(L.populateBlockers([]).length, 1); assert.equal(L.populateBlockers(['unit_economics']).length, 1); assert.equal(L.populateBlockers(['kpi']).length, 0);
  const t = L.populateConfirmText(['risk', 'kpi'], { risk: true });
  assert.match(t, /REPLACE existing data in: Financial Health/); assert.match(t, /Existing internal data in KPI is kept/); assert.match(t, /Customer acquisition cost, retention/);
  const r = L.populateResultLines({ populated: [{ module: 'risk', rows: 3, range: '2022-2024' }], skipped: [{ module: 'kpi', reason: 'has internal data' }] });
  assert.deepEqual(r, { done: ['risk: 3 row(s), 2022-2024'], skipped: ['kpi: has internal data'] });
  assert.deepEqual(L.AUTO_REFRESH.map((a) => a.id), ['off', 'daily', 'weekly']);
});

test('refresh report and dashboard card', () => {
  const r = L.refreshSummary({ statements: { annual: 5, quarterly: 8 }, market: { updated: true, asOf: '2026-12-28' }, unavailable: [{ item: 'quarterly', reason: 'Not filed' }], retrievedAt: '2026-12-29T01:00:00Z' });
  assert.equal(r[0], 'Statements: 5 annual, 8 quarterly.'); assert.match(r[2], /Not available: quarterly – Not filed/);
  const pub = { statements: { annual: [{ period: '2024', retrievedAt: '2026-12-01' }], quarterly: [] }, market: { price: { value: 10, currency: 'EUR', retrievedAt: '2026-12-29' } } };
  assert.equal(L.lastRetrieved(pub), '2026-12-29'); const c = L.listedCardLines(pub); assert.equal(c[0].value, '10 EUR'); assert.equal(c[1].value, 'Not available'); assert.equal(c[3].value, '2026-12-29');
  assert.equal(L.listedCardLines({})[3].value, 'Never'); assert.match(L.listingLine(null), /Not linked/);
});

test('ten modules, data-driven with cashflow fallback', () => {
  assert.equal(SMB_MODULE_CARDS.length, 10); assert.ok(SMB_MODULE_CARDS.some((m) => m.id === 'cashflow' && m.title === 'Cash Flow'));
  assert.equal(moduleCardsFrom(null, null).length, 10);
  const c = moduleCardsFrom([{ id: 'risk' }, { id: 'cashflow' }, { id: 'newmod', title: 'New thing' }], [{ id: 'kpi', title: { en: 'KPI' } }]);
  assert.deepEqual(c.map((x) => x.id), ['risk', 'cashflow', 'newmod', 'kpi']); assert.equal(c[2].title, 'New thing');
  assert.equal(importModuleTitle('cashflow'), 'Cash Flow'); assert.equal(importModuleTitle('unit_economics'), 'Unit Economics'); assert.equal(importModuleTitle('some_new'), 'Some new');
  assert.equal(periodGranularity('cashflow'), 'both'); assert.ok(FIELD_HELP.closing_cash && FIELD_HELP.operating_cf);
});

test('screens are registered and the listed screen never touches internal data', () => {
  assert.match(readFileSync('src/components/app-tabs.tsx', 'utf8'), /name="smb-listed"/); assert.match(readFileSync('src/components/app-tabs.web.tsx', 'utf8'), /name="smb-listed"/);
  const scr = readFileSync('src/app/smb-listed.tsx', 'utf8');
  assert.doesNotMatch(scr, /smbGetDataset|smbPutRows|smbCompute|smbList\b/); assert.match(scr, /SIGNAL_TITLE/); assert.match(scr, /Replace existing/);
  assert.match(readFileSync('src/lib/smb-api-v2.ts', 'utf8'), /\/listed\/populate/);
});

test('provenance source: the server may send an object (provider, type, document id); it is shown as a readable label, never "not given"', () => {
  assert.equal(L.sourceLabel('SEC EDGAR'), 'SEC EDGAR');
  assert.equal(L.sourceLabel({ provider: 'sec-edgar-xbrl-cached', type: 'official_regulatory_xbrl', documentId: 'CIK0000089439' }), 'sec-edgar-xbrl-cached (CIK0000089439)');
  assert.equal(L.sourceLabel({ type: 'official_regulatory_xbrl' }), 'official regulatory xbrl');
  assert.equal(L.sourceLabel(null), undefined);
  assert.match(L.provLine(L.provOf({ kind: 'official', source: { provider: 'x' }, period: '2025-12-27', retrievedAt: '2026-10-28T10:00:00Z', currency: 'USD' }, 'official')), /Source: x · Period: 2025-12-27 · Retrieved: 2026-10-28 · Currency: USD/);
});

test('per-customer amounts keep two decimals at any size (Issue #187)', async () => {
  const F = await import('../src/lib/smb-format.ts');
  assert.equal(F.fmtPerUnit(433.4065934), '433.41');
  assert.equal(F.fmtPerUnit(1234.5678), '1,234.57');
  const s = F.toSections({ module: 'kpi', periods: [{ period: '2026-11', revenue: 197200, revenuePerCustomer: 1234.5678 }] }, 'NOK');
  assert.ok(JSON.stringify(s).includes('1,234.57 NOK'));
});

import * as an from '../src/lib/smb-analytics-format.ts';
test('analytics text: missing is a dash, never zero; correlation not computed says why', () => {
  assert.equal(an.cell(null), '—'); assert.equal(an.cell(''), '—'); assert.equal(an.cell(0), '0'); assert.equal(an.cell(12.5), '12.5');
  assert.match(an.corrLine({ a: 'revenue', b: 'costs', n: 4, correlation: null }), /not computed/);
  assert.match(an.corrLine({ a: 'revenue', b: 'costs', n: 12, correlation: 0.98, note: 'Association between the two columns over the saved periods, not a cause.' }), /not a cause/);
  assert.equal(an.isKind('sql'), true); assert.equal(an.isKind('x'), false);
  assert.match(an.anomalyLine({ severity: 'high', text: 'Revenue moved +40%' }), /^High/);
});
