import test from 'node:test';
import assert from 'node:assert/strict';
const { cents, totals, approveBlockers, sortIssues, entryStatusLabel } = await import('../src/lib/accounting-format.ts');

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
