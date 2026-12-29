// Run: node --experimental-strip-types --no-warnings --test tests/smb-import.test.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { statusInfo, canApprove, toggleApprove, toggleReplace, selectAllValid, buildCommitBody, emptySelection, summarize, summaryLine, invalidLines, missingLines, duplicateLines, replaceWarning, currencyNote, commitLines, fileKind, fileProblem, bytesToBase64, stripDataUrl, pdfDraft, setDraftValue, pdfRowFromDraft, pdfBlockers, pdfCommitBody, willBeSkipped, commitBlockers } from '../src/lib/smb-import-format.ts';

const mod = (module, status, o = {}) => ({ module, status, recordCount: 12, validCount: status === 'invalid' ? 0 : status === 'empty' ? 0 : 12, ...o });
const preview = { kind: 'xlsx', currency: { detected: 'NOK', profile: 'NOK', match: true }, canImportAll: true, modules: [
  mod('kpi', 'ready'), mod('risk', 'ready', { willReplace: { exists: true, existingRows: 3, existingPeriods: ['2024'], overlapPeriods: ['2024'], source: 'manual' } }),
  mod('pricing', 'partial', { validCount: 9 }), mod('campaign', 'invalid'), mod('voc', 'empty')] };

test('status labels and approvability', () => {
  assert.equal(statusInfo('ready').label, 'Ready'); assert.equal(statusInfo('partial').tone, 'warn'); assert.equal(statusInfo('zzz').label, 'Unknown');
  assert.equal(canApprove(preview.modules[0]), true); assert.equal(canApprove(preview.modules[3]), false); assert.equal(canApprove(preview.modules[4]), false);
});
test('select all valid approves ready modules only and never replaces', () => {
  const s = selectAllValid(preview);
  assert.deepEqual(Object.keys(s.approve).sort(), ['kpi', 'risk']); assert.deepEqual(s.replace, {});
  const b = buildCommitBody('a.xlsx', 'QQ==', preview, s);
  assert.deepEqual(b.approve.sort(), ['kpi', 'risk']); assert.deepEqual(b.replace, []);
  assert.deepEqual(willBeSkipped(preview, s), ['risk']);
});
test('replace needs the switch, existing data and approval; invalid modules cannot be approved', () => {
  let s = emptySelection();
  s = toggleApprove(s, preview.modules[3]); assert.deepEqual(s.approve, {});
  s = toggleReplace(s, preview.modules[0]); assert.deepEqual(s.replace, {});      // no existing data: no switch
  s = toggleReplace(s, preview.modules[1]);                                       // switched on, but not approved
  assert.deepEqual(buildCommitBody('a.xlsx', 'QQ==', preview, s).replace, []);
  s = toggleApprove(s, preview.modules[1]);
  assert.deepEqual(buildCommitBody('a.xlsx', 'QQ==', preview, s).replace, ['risk']);
  s = toggleApprove(s, preview.modules[1]);                                       // un-approve clears replace
  assert.equal(s.replace.risk, false);
  assert.equal(commitBlockers(preview, s).length, 1);
});
test('summary counts and lines', () => {
  const s = summarize(preview);
  assert.deepEqual([s.detected, s.ready, s.partial, s.invalid, s.empty, s.validRecords, s.totalRecords, s.replacing], [5, 2, 1, 1, 1, 33, 60, 1]);
  assert.match(summaryLine(s), /5 modules detected/); assert.match(summaryLine(summarize({ kind: 'csv', modules: [] })), /No module data/);
});
test('detail lines', () => {
  const m = mod('kpi', 'partial', { invalid: [1, 2, 3, 4].map((i) => ({ row: i, column: 'revenue', message: 'not a number' })), missing: [{ field: 'costs', rows: 2, note: 'empty' }], duplicates: [{ period: '2025-03', rows: [4, 9] }] });
  assert.equal(invalidLines(m).length, 3); assert.equal(invalidLines(m, true).length, 4); assert.equal(invalidLines(m)[0], 'Row 1, revenue: not a number');
  assert.deepEqual(missingLines(m), ['costs (2 rows): empty']); assert.deepEqual(duplicateLines(m), ['2025-03 (rows 4, 9)']);
  assert.match(replaceWarning(preview.modules[1]), /3 existing rows.*2024.*manual.*Replace existing data/); assert.equal(replaceWarning(preview.modules[0]), null);
});
test('currency mismatch warning', () => {
  assert.equal(currencyNote({ detected: 'SEK', profile: 'NOK', match: false }).mismatch, true);
  assert.equal(currencyNote({ detected: 'NOK', profile: 'NOK', match: true }).mismatch, false);
  assert.match(currencyNote(undefined).text, /No currency/);
});
test('commit result is shown exactly', () => {
  assert.deepEqual(commitLines({ saved: [{ module: 'kpi', rowCount: 12, replaced: false }], skipped: [{ module: 'risk', reason: 'existing data – replace not approved' }] }), ['Saved kpi: 12 rows', 'Skipped risk: existing data – replace not approved']);
  assert.deepEqual(commitLines({ saved: [], skipped: [] }), ['Nothing was saved.']);
});
test('file checks and base64', () => {
  assert.equal(fileKind('A.XLSX'), 'xlsx'); assert.equal(fileKind('x.docx'), null);
  assert.match(fileProblem('x.docx', 'any', 'QQ=='), /not supported/); assert.match(fileProblem('x.csv', 'pdf', 'QQ=='), /\.pdf/);
  assert.equal(fileProblem('x.csv', 'csv', 'QQ=='), null); assert.match(fileProblem('x.csv', 'csv', ''), /empty/); assert.match(fileProblem('x.csv', 'csv', '%%%'), /could not be read/);
  assert.match(fileProblem('x.csv', 'csv', 'A'.repeat(12 * 1024 * 1024)), /8 MB/);
  assert.equal(stripDataUrl('data:text/csv;base64,QU\nJD'), 'QUJD');
  for (const s of ['', 'a', 'ab', 'abc', 'abcd', 'hello world!']) assert.equal(bytesToBase64(new TextEncoder().encode(s)), Buffer.from(s).toString('base64'));
  const all = Uint8Array.from({ length: 256 }, (_, i) => i); assert.equal(bytesToBase64(all), Buffer.from(all).toString('base64'));
});
test('PDF: not-found fields stay empty, never zero; confirmation is required', () => {
  const p = { kind: 'pdf', extracted: { module: 'risk', rows: [{ currency: 'NOK' }], requiresConfirmation: true, fields: [{ field: 'revenue', value: 1200000, found: true, source: 'line 4' }, { field: 'equity', value: null, found: false }, { field: 'debt', value: 0, found: false }] } };
  let d = pdfDraft(p);
  assert.deepEqual(d.map((r) => r.value), ['1200000', '', '']); assert.equal(d[1].found, false);
  assert.match(pdfBlockers(d, false, '').join(' '), /period.*confirmation/);
  d = setDraftValue(d, 'equity', '350000');
  const row = pdfRowFromDraft(d, p.extracted.rows[0], { period: '2025', currency: 'nok' });
  assert.deepEqual(row, { currency: 'NOK', revenue: '1200000', equity: '350000', period: '2025' }); assert.ok(!('debt' in row));
  assert.deepEqual(pdfBlockers(d, true, '2025'), []);
  assert.match(pdfBlockers(pdfDraft({ kind: 'pdf', extracted: { module: 'risk', fields: [{ field: 'a', value: null, found: false }] } }), true, '2025')[0], /No figures/);
  const b = pdfCommitBody('f.pdf', 'QQ==', 'risk', row, false);
  assert.deepEqual([b.approve, b.replace, Object.keys(b.rows)], [['risk'], [], ['risk']]);
});
