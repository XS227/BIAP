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
export function approveBlockers(e: Entry, docStatus: string): string[] {
  const why: string[] = [];
  if (e.status !== 'draft') why.push(`Entry is ${e.status}.`);
  if (docStatus === 'blocked') why.push('The document is blocked by validation errors.');
  e.lines.forEach((l, i) => { if (!l.account) why.push(`Line ${i + 1}: choose an account.`); });
  const t = totals(e.lines);
  if (!t.balanced) why.push(`Not balanced: debit ${(t.debit / 100).toFixed(2)} vs credit ${(t.credit / 100).toFixed(2)}.`);
  if (!e.period) why.push('Accounting period missing.');
  return why;
}

export const sortIssues = (issues: Issue[]) => [...issues].sort((a, b) => 'error warn info'.indexOf(a.severity) - 'error warn info'.indexOf(b.severity));
export const STATUS_LABEL: Record<string, string> = { ok: 'Ready for review', needs_review: 'Needs your attention', blocked: 'Blocked' };
export const entryStatusLabel = (s: string) => ({ draft: 'Draft – not approved', approved: 'Approved in BIAP ledger', submitted_draft: 'Draft sent to provider (sandbox)', rejected: 'Rejected' } as Record<string, string>)[s] || s;
