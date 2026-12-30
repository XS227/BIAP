// Run: node --experimental-strip-types --no-warnings --test tests/smb-format.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const F = await import('../src/lib/smb-format.ts');
const I = await import('../src/lib/smb-i18n.ts');

const riskSpec = { id: 'risk', title: { en: 'Risk', fa: 'ریسک' }, purpose: { en: '', fa: '' }, minRows: 1, anyOf: [['total_liabilities', 'total_equity']],
  columns: [{ name: 'period', required: true }, { name: 'currency', required: true }, { name: 'total_assets', required: true }, { name: 'total_liabilities', required: false }, { name: 'total_equity', required: false }] };

test('buildRows trims, drops empty cells and empty rows; values stay strings for the server to parse', () => {
  assert.deepEqual(F.buildRows([{ period: ' 2025 ', total_assets: '1 234,50', currency: '' }, {}, { period: '', x: ' ' }]), [{ period: '2025', total_assets: '1 234,50' }]);
});
test('localProblems lists required columns, any-of groups and min rows per row', () => {
  assert.deepEqual(F.localProblems(riskSpec, []), ['Enter at least one row.']);
  const p = F.localProblems(riskSpec, [{ period: '2025', total_assets: '10' }]).join(' | ');
  assert.match(p, /Row 1: Currency is required/); assert.match(p, /at least one of: Total liabilities, Total equity/);
  assert.deepEqual(F.localProblems(riskSpec, [{ period: '2025', currency: 'NOK', total_assets: '10', total_equity: '4' }]), []);
});
test('PDF proposal: amounts are scaled, the source line is kept, ambiguous lines are flagged, nothing is invented', () => {
  const d = F.pdfToDraft({ module: 'risk', method: 'text-layer', currency: 'NOK', scale: 1000, notes: [], stillMissing: ['retained_earnings'], confirmationRequired: true,
    fields: { total_assets: { value: 2100, line: 'Sum eiendeler 2 100 1 980', label: 'sum eiendeler', ambiguous: true }, revenue: { value: 950.5, line: 'Salgsinntekt 950,5', label: 'salgsinntekt' } } });
  assert.equal(d.values.total_assets, '2100000'); assert.equal(d.values.revenue, '950500'); assert.equal(d.currency, 'NOK');
  assert.equal(d.flags.total_assets.ambiguous, true); assert.equal(d.flags.revenue.ambiguous, false); assert.match(d.flags.total_assets.line, /Sum eiendeler/);
  assert.equal('retained_earnings' in d.values, false);
  assert.equal(F.pdfToDraft({ fields: {}, scale: null, currency: null }).scale, 1);
});
test('PDF cannot be saved before the user ticks the confirmation and every required figure is present', () => {
  const row = F.confirmedPdfRow({ total_assets: ' 100 ', total_equity: '' }, ' 2025 ', 'nok');
  assert.deepEqual(row, { total_assets: '100', period: '2025', currency: 'NOK' });
  assert.match(F.pdfCanSave(row, ['total_assets'], false).join(' '), /confirm/);
  assert.deepEqual(F.pdfCanSave(row, ['total_assets'], true), []);
  assert.match(F.pdfCanSave(row, ['total_assets', 'revenue'], true).join(' '), /Revenue is required/);
});
test('zones and metric formatting', () => {
  assert.equal(F.zoneKey('safe'), 'zoneSafe'); assert.equal(F.zoneKey('grey'), 'zoneGrey'); assert.equal(F.zoneKey('distress'), 'zoneDistress'); assert.equal(F.zoneKey(null), 'zoneUnknown');
  assert.notEqual(F.zoneColor('safe'), F.zoneColor('distress'));
  assert.equal(F.formatMetric(0.1234, 'ratio'), '12.3 %'); assert.equal(F.formatMetric(1.5, 'x'), '1.50×'); assert.equal(F.formatMetric(null, 'x'), 'N/A'); assert.equal(F.formatMetric(12.3456, '%'), '12.3 %');
});
test('toSections: lists of objects become sections; nested objects and bookkeeping keys are skipped', () => {
  const s = F.toSections({ module: 'kpi', available: true, notice: { en: 'x' }, inputRows: 2, periods: [{ period: '2025', revenue: 1200000, growthPct: null, nested: { a: 1 } }] });
  assert.equal(s.length, 1); assert.equal(s[0].title, '2025');
  assert.deepEqual(s[0].rows.map((r) => r.label), ['Revenue', 'Growth (%)']); assert.equal(s[0].rows[1].value, 'N/A');
  const u = F.toSections({ module: 'unit_economics', metrics: [{ id: 'cac', name: { en: 'Customer acquisition cost', fa: 'x' }, value: 120, unit: 'NOK' }] });
  assert.equal(u[0].title, 'Customer acquisition cost'); assert.equal(u[0].rows[0].value, '120 NOK');
});
test('server errors map to honest messages', () => {
  assert.equal(F.errorText(404, { detail: 'Not Found' }), 'notEnabled'); assert.equal(F.errorText(401, {}), 'notSignedIn'); assert.equal(F.errorText(503, {}), 'storeNotReady');
  assert.deepEqual(F.errorText(422, { detail: 'bad file' }), { detail: 'bad file' }); assert.equal(F.errorText(500, {}), 'serverError');
});
test('accounting providers: the four Nordic ones come first, status only, sandbox hidden, "built" only for a read-only client', () => {
  const rows = F.providerRows([
    { provider: 'sandbox', status: 'implemented (mock)', auth: 'none', read: true }, { provider: 'xero', status: 'not implemented', auth: 'OAuth 2.0', read: 'planned' },
    { provider: 'e-conomic', status: 'not implemented', auth: 'x', read: 'planned' }, { provider: 'fortnox', status: 'not implemented', auth: 'OAuth 2.0', read: 'planned' },
    { provider: 'fiken', status: 'read-only client written (mock-tested)', auth: 'OAuth 2.0', read: 'mock-tested' }, { provider: 'tripletex', status: 'read-only client written (mock-tested)', auth: 'token', read: 'mock-tested' }]);
  assert.deepEqual(rows.map((r) => r.provider), ['tripletex', 'fiken', 'fortnox', 'e-conomic', 'xero']);
  assert.deepEqual(rows.map((r) => r.state), ['built', 'built', 'planned', 'planned', 'planned']);
});
test('i18n: English is complete, no/sv/da/fi fall back to English, and the keys are known', () => {
  for (const l of ['no', 'sv', 'da', 'fi']) assert.equal(I.smbText(l, 'save'), I.smbText('en', 'save'));
  assert.equal(I.smbMissingKeys('en').length, 0); assert.ok(I.smbMissingKeys('no').length > 50);
  assert.match(I.smbText('en', 'notice'), /Not investment, tax, legal or credit advice/);
});
test('screens: no AI call, no secrets, register routes, accounting screen is status only', () => {
  const files = ['src/app/smb-data.tsx', 'src/app/smb-results.tsx', 'src/app/smb-accounting.tsx', 'src/lib/smb-api.ts', 'src/lib/smb-format.ts', 'src/components/smb-ui.tsx'];
  for (const f of files) { const src = readFileSync(f, 'utf8'); assert.doesNotMatch(src, /anthropic|openai|ai-analysis|\/ai\//i, f); assert.doesNotMatch(src, /(api[_-]?key|secret|password)\s*[:=]/i, f); }
  const acc = readFileSync('src/app/smb-accounting.tsx', 'utf8');
  assert.doesNotMatch(acc, /invoice|payment|voucher|journal/i); assert.match(acc, /accNever/);        // posting/paying is never offered
  assert.match(acc, /confirmed/); assert.match(readFileSync('src/lib/smb-api.ts', 'utf8'), /source: 'accounting', confirmed: true/);
  assert.match(readFileSync('src/app/smb-data.tsx', 'utf8'), /confirmed: true/);
  assert.match(readFileSync('src/lib/smb-api.ts', 'utf8'), /global\/smb/);
  const more = readFileSync('src/app/more.tsx', 'utf8'); assert.match(more, /smbOn\?\[/);        // rows exist only when the server flag is on
});

test('accounting import: proposal becomes editable text, connection states and import inputs are checked', () => {
  assert.deepEqual(F.proposalToDraft({ period: '2025', currency: 'NOK', revenue: 1200000.456, costs: 900000 }), { period: '2025', currency: 'NOK', revenue: '1200000.46', costs: '900000' });
  assert.equal(F.connectionState({ configured: false, connected: false, needsReconnect: false }), 'notSetUp');
  assert.equal(F.connectionState({ configured: true, connected: false, needsReconnect: false }), 'ready');
  assert.equal(F.connectionState({ configured: true, connected: true, needsReconnect: false }), 'connected');
  assert.equal(F.connectionState({ configured: true, connected: false, needsReconnect: true }), 'reconnect');
  assert.deepEqual(F.importProblems('fortnox', '2025', ''), []);
  assert.equal(F.importProblems('fiken', '2025', '').length, 1); assert.equal(F.importProblems('fiken', '25', 'x').length, 1);
});

test('test-server address check: http(s) host only, no credentials or odd characters', () => {
  assert.equal(F.cleanBase(' https://test.example.org/ '), 'https://test.example.org');
  assert.equal(F.cleanBase('http://10.0.0.5:8301'), 'http://10.0.0.5:8301');
  assert.equal(F.cleanBase('https://user:pw@host'), null);
  assert.equal(F.cleanBase('ftp://host'), null);
  assert.equal(F.cleanBase('https://host/a b'), null);
});

test('404 from the API (modules off) differs from a 404 page that never reached the API', () => {
  assert.equal(F.errorText(404, { detail: 'Not Found' }), 'notEnabled');
  assert.equal(F.errorText(404, {}), 'routeMissing');
  assert.ok(I.smbText('en', 'routeMissing').includes('address'));
});

test('probe wording is accurate for every kind of answer', () => {
  const u = 'https://x.test/smb-test/global/smb/spec';
  assert.match(F.describeProbe(u, 200, true), /^Connected/);
  assert.match(F.describeProbe(u, 200, false), /not with the BIAP API/);
  assert.match(F.describeProbe(u, 401, true), /did not accept the token/);
  assert.match(F.describeProbe(u, 404, true, 'Not Found'), /switched off/);
  assert.match(F.describeProbe(u, 404, false), /does not lead to the test API/);
  assert.match(F.describeProbe(u, 404, false, undefined, 'https://x.test/global/smb/spec'), /redirected to https:\/\/x.test\/global/);
  assert.match(F.describeNetworkFailure(u, 'Network request failed'), /Could not reach/);
});

test('duplicate rows are reported with their row number; percent/multiple/money fields are formatted by name', () => {
  assert.deepEqual(F.duplicateRows([{ period: '2025', revenue: '1' }, { period: '2024', revenue: '1' }, { revenue: '1', period: '2025' }]), [3]);
  const s = F.toSections({ module: 'campaign', channels: [{ channel: 'Google Ads', spend: 8000, ctrPct: 2.5, roas: 4.5 }] }, 'NOK');
  const m = Object.fromEntries(s[0].rows.map((r) => [r.label, r.value]));
  assert.equal(m['CTR (%)'], '2.5 %'); assert.equal(m['ROAS'], '4.50×'); assert.match(m['Spend'], /8.*000.* NOK|8000 NOK/);
  assert.equal(F.readableList(['current_assets', 'total_equity']), 'Current assets, Total equity');
});

test('Basic Mode shows only basic fields; Advanced adds the optional ones; currency is hidden when the profile has it', async () => {
  const f = await import('../src/lib/smb-format.ts');
  const col = (name, required, basic) => ({ name, fa: name, kind: 'number', required, basic, description: { en: '', fa: '' }, example: null });
  const spec = { id: 'risk', title: { en: 'r', fa: 'r' }, purpose: { en: '', fa: '' }, minRows: 1, anyOf: [], columns: [col('period', true, true), col('currency', true, false), col('total_assets', true, true), col('cash', false, false)] };
  assert.deepEqual(f.visibleColumns(spec, false, 'NOK').map((c) => c.name), ['period', 'total_assets']);
  assert.deepEqual(f.visibleColumns(spec, false, null).map((c) => c.name), ['period', 'currency', 'total_assets']);
  assert.deepEqual(f.visibleColumns(spec, true, 'NOK').map((c) => c.name), ['period', 'total_assets', 'cash']);
  assert.deepEqual(f.advancedColumns(spec, 'NOK').map((c) => c.name), ['cash']);
  assert.deepEqual(f.localProblems(spec, [{ period: '2025', total_assets: '5' }], ['currency']), []);
  assert.ok(f.localProblems(spec, [{ period: '2025', total_assets: '5' }]).some((p) => /Currency/.test(p)));
});

test('thousands separators while typing; stored text stays plain; improve lines and suggestions are readable', async () => {
  const f = await import('../src/lib/smb-format.ts');
  assert.equal(f.groupInput('1234567'), '1\u00a0234\u00a0567');
  assert.equal(f.groupInput('-1234.5'), '-1\u00a0234.5');
  assert.equal(f.groupInput('abc'), 'abc');
  assert.equal(f.stripInput('1\u00a0234\u00a0567,5'), '1234567.5');
  assert.deepEqual(f.improveLines([{ field: 'clicks', unlocks: 'CPC, CTR and conversion rate' }]), ['Clicks → adds CPC, CTR and conversion rate']);
  assert.deepEqual(f.improveLines(undefined), []);
  const t = f.suggestionText({ field: 'revenue', value: 180000, from: 'kpi', fromPeriod: '2026-01', how: 'same period', currency: 'NOK' }, () => 'KPI');
  assert.match(t, /Revenue: 180\u00a0000 NOK · from KPI, period 2026-01 \(same period\)/);
  assert.deepEqual(f.groupColumns('risk', [col0('period'), col0('total_assets'), col0('cash')]).map((g) => g.title), ['', 'Balance sheet: short term', 'Balance sheet: totals']);
});
function col0(name) { return { name, fa: name, kind: 'number', required: false, description: { en: '', fa: '' }, example: null }; }

// ---- v0.3.33 entry helpers
test('period parsing and formatting keep the server strings YYYY / YYYY-MM', () => {
  assert.deepEqual(F.parsePeriod('2025'), { year: 2025, month: null });
  assert.deepEqual(F.parsePeriod(' 2025-03 '), { year: 2025, month: 3 });
  assert.equal(F.parsePeriod('2025-13'), null); assert.equal(F.parsePeriod('25-01'), null); assert.equal(F.parsePeriod(''), null);
  assert.equal(F.formatPeriod(2025, null), '2025'); assert.equal(F.formatPeriod(2025, 3), '2025-03'); assert.equal(F.formatPeriod(2026, 12), '2026-12');
  assert.equal(F.periodLabel('2025-03'), 'March 2025'); assert.equal(F.periodLabel('2025'), '2025'); assert.equal(F.periodLabel('x'), '');
  assert.equal(F.periodGranularity('risk'), 'year'); assert.equal(F.periodGranularity('kpi'), 'both'); assert.equal(F.periodGranularity('campaign'), 'month');
  assert.equal(F.stepPeriodYear('2025-03', 1, 2026), '2026-03'); assert.equal(F.stepPeriodYear('', -1, 2026), '2025');
});
test('numeric input sanitising', () => {
  assert.equal(F.sanitizeNumber('1 234,5'), '1234.5'); assert.equal(F.sanitizeNumber('12abc3'), '123');
  assert.equal(F.sanitizeNumber('1.2.3'), '1.23'); assert.equal(F.sanitizeNumber('-45'), '-45'); assert.equal(F.sanitizeNumber('4-5'), '45');
  assert.equal(F.sanitizeNumber('12.9', true), '12'); assert.equal(F.sanitizeNumber('', false), '');
  assert.equal(F.toggleSign('5'), '-5'); assert.equal(F.toggleSign('-5'), '5'); assert.equal(F.toggleSign(''), '-');
  assert.equal(F.groupInput('1234567.5'), '1\u00a0234\u00a0567.5'); assert.equal(F.stripInput(F.groupInput('1234567')), '1234567');
  assert.equal(F.keyboardFor('int'), 'number-pad'); assert.equal(F.keyboardFor('number'), 'decimal-pad'); assert.equal(F.keyboardFor('text'), 'default');
});
test('row titles come from the row values, never "Row 1"', () => {
  assert.equal(F.rowTitle('pricing', { product: 'Sourdough' }), 'Sourdough');
  assert.equal(F.rowTitle('campaign', { channel: 'Facebook', period: '2026-01' }), 'Facebook · January 2026');
  assert.equal(F.rowTitle('kpi', { period: '2026-02', revenue: '5' }), 'February 2026');
  assert.equal(F.rowTitle('governance', { kpi_name: 'NPS' }), 'NPS');
  assert.equal(F.rowTitle('journey', { stage: 'Checkout' }), 'Checkout');
  assert.equal(F.rowTitle('voc', { theme: 'Price' }), 'Price');
  assert.equal(F.rowTitle('behavior', { cohort: '2026-01', period_offset: '2' }), '2026-01 · month 2');
  assert.equal(F.rowTitle('risk', {}), 'New row'); assert.equal(F.rowTitle('pricing', { product: '  ' }), 'New row');
});
test('currency decision logic: relabel/convert only with an explicit choice and a valid rate', () => {
  assert.ok(F.SMB_CURRENCIES.includes('ISK') && F.SMB_CURRENCIES.includes('CHF') && F.SMB_CURRENCIES.includes('USD') && F.SMB_CURRENCIES.includes('GBP') && F.SMB_CURRENCIES.length === 15);
  assert.deepEqual(F.currencyPutBody({ companyName: 'A' }, 'EUR'), { body: { companyName: 'A', currency: 'EUR' } });
  assert.deepEqual(F.currencyPutBody({}, 'EUR', { action: 'relabel' }), { body: { currency: 'EUR', currencyAction: 'relabel' } });
  assert.deepEqual(F.currencyPutBody({}, 'EUR', { action: 'convert', rate: '0,092' }), { body: { currency: 'EUR', currencyAction: 'convert', rate: 0.092 } });
  for (const bad of ['', '0', '-1', 'abc']) assert.ok('error' in F.currencyPutBody({}, 'EUR', { action: 'convert', rate: bad }));
  assert.equal(F.parseRate('1.5'), 1.5); assert.equal(F.parseRate('0'), null);
  assert.deepEqual(F.currencyConflict(409, { needsDecision: true, datasets: ['kpi', { module: 'risk' }] }), { datasets: ['kpi', 'risk'] });
  assert.equal(F.currencyConflict(409, { detail: 'x' }), null); assert.equal(F.currencyConflict(422, { needsDecision: true }), null); assert.equal(F.currencyConflict(409, null), null);
  assert.match(F.describeCurrencyDecision('NOK', 'EUR').relabel, /NOT converted/);
});
test('manage data rows list only modules with data and flag samples', () => {
  const r = F.manageRows({ kpi: { rowCount: 2, source: 'demo', updatedAt: '2026-01-02T10:00:00' }, risk: { rowCount: 0 }, pricing: { rowCount: 1, source: 'manual' } }, (id) => id.toUpperCase());
  assert.deepEqual(r.map((x) => [x.module, x.title, x.rows, x.sample, x.savedOn]), [['kpi', 'KPI', 2, true, '2026-01-02'], ['pricing', 'PRICING', 1, false, '']]);
});
