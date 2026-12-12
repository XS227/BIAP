import test from 'node:test';
import assert from 'node:assert/strict';
const { cents, totals, approveBlockers, sortIssues, entryStatusLabel, fieldRows, changedFields, accountChoices } = await import('../src/lib/accounting-format.ts');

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

test('a VAT line offers the input-VAT account whatever its account type; other lines do not', () => {
  const accounts = { 2400: { name: 'Payable', type: 'liability' }, 2710: { name: 'Input VAT', type: 'liability' }, 6540: { name: 'Office supplies', type: 'expense' } };
  const vatCodes = { 1: { kind: 'input', account: '2710' }, 11: { kind: 'input', account: '2710' }, 0: { kind: 'none', account: null } };
  const codes = (kind, v = vatCodes) => accountChoices({ kind }, accounts, v).map(([c]) => c);
  assert.deepEqual(codes('vat'), ['2710', '6540']);
  assert.deepEqual(codes('expense'), ['6540']);
  assert.deepEqual(codes('vat', {}), ['6540']);
});
