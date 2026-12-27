import test from 'node:test';
import assert from 'node:assert/strict';
const { cents, totals, approveBlockers, sortIssues, entryStatusLabel, fieldRows, changedFields, accountChoices, netSuggestion, errorMessage, vatGrossError } = await import('../src/lib/accounting-format.ts');

const entry = (over = {}) => ({ id: 'je_1', docId: 'd', status: 'draft', period: '2026-11', version: 1, balanced: true, openLines: [], problems: [], reasoning: '', debitTotal: '1250.00', creditTotal: '1250.00',
  lines: [{ side: 'debit', account: '6540', amount: '1000.00', vatCode: '1', reasoning: 'r', kind: 'expense' }, { side: 'debit', account: '2710', amount: '250.00', vatCode: '1', reasoning: 'r', kind: 'vat' }, { side: 'credit', account: '2400', amount: '1250.00', vatCode: null, reasoning: 'r', kind: 'payable' }], ...over });

test('cents are exact', () => { assert.equal(cents('0.10') + cents('0.20'), cents('0.30')); assert.equal(cents('1,5'), 150); assert.equal(cents('x'), null); });
test('totals balance in cents', () => { assert.deepEqual(totals(entry().lines), { debit: 125000, credit: 125000, balanced: true }); assert.equal(totals([{ side: 'debit', amount: '1' }]).balanced, false); });
test('approve is allowed only for a balanced, fully-accounted draft', () => {
  assert.deepEqual(approveBlockers(entry(), 'needs_review'), []);
  assert.match(approveBlockers(entry({ lines: entry().lines.map((l, i) => i === 0 ? { ...l, account: null } : l) }), 'ok').join(' '), /Line 1: choose an account/);
  assert.match(approveBlockers(entry({ lines: entry().lines.map((l, i) => i === 0 ? { ...l, amount: '999.00' } : l) }), 'ok').join(' '), /Not balanced/);
  assert.match(approveBlockers(entry(), 'blocked').join(' '), /blocked/);
  assert.match(approveBlockers(entry({ status: 'approved' }), 'ok').join(' '), /approved/);
});
test('errors are listed before warnings', () => { assert.deepEqual(sortIssues([{ severity: 'info' }, { severity: 'error' }, { severity: 'warn' }]).map((i) => i.severity), ['error', 'warn', 'info']); });
test('status labels are honest', () => { assert.match(entryStatusLabel('approved'), /BIAP ledger/); assert.match(entryStatusLabel('submitted_draft'), /sandbox/); });

test('missing required fields are flagged and nothing is filled in', () => {
  const inv = { invoiceId: 'INV-1', supplier: { orgNumber: '912345602' }, totals: { gross: '1250.00' }, userEntered: ['invoiceId'] };
  const rows = fieldRows(inv, [{ severity: 'error', code: 'missing_field', field: 'supplier.name', message: 'm' }, { severity: 'warn', code: 'no_lines', field: 'lines', message: 'm' }]);
  const name = rows.find((r) => r.path === 'supplier.name');
  assert.deepEqual([name.value, name.missing], ['', true]);
  assert.equal(rows.find((r) => r.path === 'invoiceId').typed, true);
  assert.equal(rows.find((r) => r.path === 'totals.gross').value, '1250.00');
  assert.equal(rows.filter((r) => r.missing).length, 1);
});
test('only real changes are sent', () => {
  const rows = [{ path: 'supplier.name', value: '' }, { path: 'invoiceId', value: 'INV-1' }, { path: 'currency', value: 'NOK' }];
  assert.deepEqual(changedFields(rows, { 'supplier.name': '  Test Supplier AS ', invoiceId: 'INV-1', currency: '   ' }), { 'supplier.name': 'Test Supplier AS' });
  assert.deepEqual(changedFields(rows, {}), {});
});

const accounts = { 2400: { name: 'Payable', type: 'liability' }, 2710: { name: 'Input VAT', type: 'liability' }, 6800: { name: 'Kontorrekvisita', type: 'expense' }, 6420: { name: 'Leie datasystemer', type: 'expense' } };
const vat = { 1: { kind: 'input', verified: true }, 12: { kind: 'input', verified: false } };
const codes = (kind, q = '') => accountChoices({ kind }, accounts, vat, '2710', q).map(([c]) => c);
test('the picker offers the full chart; the input-VAT account comes first on a VAT line', () => {
  assert.deepEqual(codes('vat'), ['2710', '2400', '6420', '6800']);
  assert.deepEqual(codes('expense'), ['6420', '6800', '2400', '2710']);
});
test('the picker searches number and name', () => { assert.deepEqual(codes('expense', 'rekvi'), ['6800']); assert.deepEqual(codes('vat', '27'), ['2710']); assert.deepEqual(codes('vat', 'zzz'), []); });
test('net is only suggested when gross and VAT are known and net is not', () => {
  assert.deepEqual(netSuggestion({ totals: { gross: '750.00', vat: '150.00' } }), { net: '600.00', gross: '750.00', vat: '150.00' });
  assert.equal(netSuggestion({ totals: { gross: '750.00', vat: '150.00', net: '600.00' } }), null);
  assert.equal(netSuggestion({ totals: { gross: '750.00' } }), null);
  assert.equal(netSuggestion({}), null);
});
test('approval is disabled without a VAT code, with an unverified one, or before the fixed-asset review', () => {
  const withVat = (patch) => entry({ lines: entry().lines.map((l, i) => i === 1 ? { ...l, ...patch } : l) });
  assert.match(approveBlockers(withVat({ vatCode: null }), 'ok', vat).join(' '), /choose a VAT code/);
  assert.match(approveBlockers(withVat({ vatCode: '12' }), 'ok', vat).join(' '), /UNVERIFIED/);
  assert.deepEqual(approveBlockers(withVat({ vatCode: '1' }), 'ok', vat), []);
  const asset = (patch) => entry({ lines: entry().lines.map((l, i) => i === 0 ? { ...l, account: '1250', assetReview: 'check', ...patch } : l) });
  assert.match(approveBlockers(asset({}), 'ok').join(' '), /fixed asset/);
  assert.deepEqual(approveBlockers(asset({ assetReviewed: '1250' }), 'ok'), []);
});

test('errors are told apart: expired access, missing document, module off, extraction notes', () => {
  assert.match(errorMessage(401, {}, true), /test build has expired or was replaced \(HTTP 401\)/);
  assert.match(errorMessage(401, {}, false), /Sign in again/);
  assert.equal(errorMessage(404, { detail: 'document not found' }, true), 'document not found (HTTP 404)');
  assert.match(errorMessage(404, { detail: 'Not Found' }, true), /not enabled/);
  assert.equal(errorMessage(422, { detail: { message: 'nothing could be extracted', notes: ['OCR found no text'] } }, true), 'nothing could be extracted · OCR found no text');
  assert.equal(errorMessage(500, {}, true), 'HTTP 500');
});

test('no net is suggested when the VAT cannot be right', () => {
  assert.equal(netSuggestion({ totals: { gross: '1200.00', vat: '1200.00' } }), null);
  assert.equal(netSuggestion({ totals: { gross: '1500.00', vat: '500.00' } }), null);
  assert.deepEqual(netSuggestion({ totals: { gross: '1500.00', vat: '300.00' } }), { net: '1200.00', gross: '1500.00', vat: '300.00' });
});

test('no net suggestion when VAT >= gross or the result would be 0 or less; the error is shown instead', () => {
  for (const totals of [{ gross: '1200.00', vat: '1200.00' }, { gross: '1200.00', vat: '1500.00' }, { gross: '0.00', vat: '0.00' }, { gross: '-1500.00', vat: '-300.00' }]) {
    assert.equal(netSuggestion({ totals }), null, JSON.stringify(totals));
  }
  assert.equal(vatGrossError({ totals: { gross: '1200.00', vat: '1200.00' } }), 'VAT cannot equal or exceed gross');
  assert.equal(vatGrossError({ totals: { gross: '1200.00', vat: '1500.00' } }), 'VAT cannot equal or exceed gross');
  assert.equal(vatGrossError({ totals: { gross: '1500.00', vat: '300.00' } }), null);
  assert.equal(vatGrossError({ totals: { gross: '100.00', vat: '0.00' } }), null);
});
