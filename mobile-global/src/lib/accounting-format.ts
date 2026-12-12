import type { Entry, Issue } from '@/lib/accounting-api';

/** Money as integer cents so debit/credit sums are exact (no float drift). */
export function cents(v: string | number | null | undefined): number | null {
  if (v == null || v === '') return null;
  const n = Number(String(v).replace(',', '.'));
  return Number.isFinite(n) ? Math.round(n * 100) : null;
}

export function totals(lines: { side: string; amount: string }[]) {
  let d = 0, c = 0;
  for (const l of lines) { const a = cents(l.amount); if (a == null) continue; if (l.side === 'debit') d += a; else c += a; }
  return { debit: d, credit: c, balanced: d === c && d > 0 };
}

/** Why the Approve button is disabled. Empty list = the user may approve. The server repeats every check. */
export function approveBlockers(e: Entry, docStatus: string, vatCodes?: ChartVatCodes): string[] {
  const why: string[] = [];
  if (e.status !== 'draft') why.push(`Entry is ${e.status}.`);
  if (docStatus === 'blocked') why.push('The document is blocked by validation errors.');
  e.lines.forEach((l, i) => {
    if (!l.account) why.push(`Line ${i + 1}: choose an account.`);
    if (l.kind === 'vat' && !l.vatCode) why.push(`Line ${i + 1}: choose a VAT code.`);
    if (l.vatCode && vatCodes && vatCodes[l.vatCode]?.verified !== true) why.push(`Line ${i + 1}: VAT code ${l.vatCode} is UNVERIFIED.`);
    if (l.assetReview && l.assetReviewed !== l.account) why.push(`Line ${i + 1}: accountant review of a possible fixed asset.`);
  });
  const t = totals(e.lines);
  if (!t.balanced) why.push(`Not balanced: debit ${(t.debit / 100).toFixed(2)} vs credit ${(t.credit / 100).toFixed(2)}.`);
  if (!e.period) why.push('Accounting period missing.');
  return why;
}

export type ChartAccounts = Record<string, { name: string; type: string; capitalCandidate?: boolean }>;
export type ChartVatCodes = Record<string, { kind?: string; account?: string | null; rate?: number; verified?: boolean }>;
export type ChartDefaults = { inputVatAccount?: string; fixedAssetAccount?: string };

/** The whole chart for one line, filtered by the search text. The likely accounts come first: on a VAT line the tenant's input-VAT
 *  account(s) whatever their account type, otherwise expense and asset accounts. */
export function accountChoices(line: { kind?: string }, accounts: ChartAccounts, vatCodes: ChartVatCodes = {}, inputVatAccount?: string, query = ''): [string, { name: string; type: string }][] {
  const vat = [inputVatAccount, ...Object.values(vatCodes).filter((v) => v.kind === 'input').map((v) => v.account)];
  const first = (code: string, type: string) => line.kind === 'vat' ? vat.includes(code) : type === 'expense' || type === 'asset';
  const q = query.trim().toLowerCase();
  return Object.entries(accounts).filter(([c, a]) => !q || c.includes(q) || a.name.toLowerCase().includes(q))
    .sort(([c1, a1], [c2, a2]) => Number(first(c2, a2.type)) - Number(first(c1, a1.type)) || c1.localeCompare(c2));
}

/** VAT is part of the gross amount, so it can never be as large as the gross. */
export function vatGrossError(invoice: any): string | null {
  const gross = cents(invoice?.totals?.gross), vat = cents(invoice?.totals?.vat);
  return gross != null && vat != null && vat !== 0 && Math.abs(vat) >= Math.abs(gross) ? 'VAT cannot equal or exceed gross' : null;
}

/** "net = gross - VAT" when the net amount was not read. A suggestion the person confirms with one tap; it is never filled in. */
export function netSuggestion(invoice: any): { net: string; gross: string; vat: string } | null {
  const t = invoice?.totals || {};
  const gross = cents(t.gross), vat = cents(t.vat);
  // never suggest a net that no supported rate could give (25.5 % is the highest), e.g. 0 when VAT was read as the whole amount
  if (cents(t.net) != null || gross == null || vat == null || gross - vat <= 0 || Math.abs(vat) > Math.abs(gross - vat) * 0.255 + 2) return null;
  return { net: ((gross - vat) / 100).toFixed(2), gross: (gross / 100).toFixed(2), vat: (vat / 100).toFixed(2) };
}

/** What the person is told when a request fails. 401 is not "module disabled", and a missing document is not either. */
export function errorMessage(status: number, body: any, testBuild: boolean): string {
  if (status === 401) return testBuild ? 'Access for this test build has expired or was replaced (HTTP 401). Install the latest test build.' : 'Your login has expired (HTTP 401). Sign in again.';
  const d = body?.detail;
  if (status === 404) return typeof d === 'string' && d !== 'Not Found' ? `${d} (HTTP 404)` : 'The Accounting module is not enabled on this server.';
  if (typeof d === 'string') return d;
  return [d?.message || `HTTP ${status}`, ...(d?.notes || [])].join(' · ');
}

/** Header fields a person may type (mirrors the server's /field-spec). */
export const EDITABLE_FIELDS: [string, string][] = [
  ['supplier.name', 'Supplier name'], ['supplier.orgNumber', 'Organisation number'], ['supplier.country', 'Supplier country'], ['invoiceId', 'Invoice number'],
  ['issueDate', 'Issue date'], ['dueDate', 'Due date'], ['currency', 'Currency'], ['totals.net', 'Net amount'], ['totals.vat', 'VAT amount'], ['totals.gross', 'Gross amount (to pay)'],
];
const getPath = (o: any, path: string): string => { let v = o; for (const k of path.split('.')) v = v == null ? undefined : v[k]; return v == null ? '' : String(v); };

/** Every editable field with its extracted value; `missing` = the server reported a required field as not found (shown highlighted). */
export function fieldRows(invoice: any, issues: Issue[]) {
  const missing = new Set(issues.filter((i) => i.code === 'missing_field' && i.field).map((i) => i.field as string));
  return EDITABLE_FIELDS.map(([path, label]) => ({ path, label, value: getPath(invoice || {}, path), missing: missing.has(path), typed: ((invoice || {}).userEntered || []).includes(path) }));
}

/** Only values the person actually changed (non-empty, different from the extracted value). */
export function changedFields(rows: { path: string; value: string }[], edits: Record<string, string>): Record<string, string> {
  const out: Record<string, string> = {};
  for (const r of rows) { const v = (edits[r.path] ?? '').trim(); if (v && v !== r.value) out[r.path] = v; }
  return out;
}

export const sortIssues = (issues: Issue[]) => [...issues].sort((a, b) => 'error warn info'.indexOf(a.severity) - 'error warn info'.indexOf(b.severity));
export const STATUS_LABEL: Record<string, string> = { ok: 'Ready for review', needs_review: 'Needs your attention', blocked: 'Blocked' };
export const entryStatusLabel = (s: string) => ({ draft: 'Draft – not approved', approved: 'Approved in BIAP ledger', submitted_draft: 'Draft sent to provider (sandbox)', rejected: 'Rejected' } as Record<string, string>)[s] || s;
