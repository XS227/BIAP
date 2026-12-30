import { GLOBAL_API_BASE, globalBaseReady } from '@/lib/global-api';
import { authFetch } from '@/lib/auth-session';
import { errorMessage } from '@/lib/accounting-format';

export type Issue = { severity: 'error' | 'warn' | 'info'; code: string; field: string | null; message: string };
export type EntryLine = { side: 'debit' | 'credit'; account: string | null; amount: string; vatCode: string | null; text?: string | null; reasoning: string; kind: string; assetReview?: string; assetReviewed?: string; usefulLifeYears?: number; expenseAccount?: string | null };
export type Entry = { id: string; docId: string; status: 'draft' | 'approved' | 'submitted_draft' | 'rejected'; period: string | null; version: number; lines: EntryLine[]; debitTotal: string; creditTotal: string; balanced: boolean; openLines: number[]; problems: string[]; reasoning: string; external?: { provider: string; draftId: string } | null };
export type Doc = { id: string; status: 'ok' | 'needs_review' | 'blocked'; invoice: any; validation: { status: string; issues: Issue[] }; differences: { field: string; kept: { source: string; value: string }; other: { source: string; value: string } }[]; sources: string[]; entries: Entry[]; notes?: string[]; duplicateOfExisting?: boolean; extraction?: { status: string; missing: string[] }; approval?: { eligible: boolean; reasons: string[] } };
export type DocRow = { id: string; status: string; invoiceId: string | null; supplier: string | null; gross: string | null; currency: string | null; issueDate: string | null };
export type Advice = { answer: string; citations: { standard: string; ref: string }[]; confidence: 'high' | 'medium' | 'low' | 'unsure'; usedData: string[]; posted: false };

/** Test builds only: a separate accounting API (staging) and a fixed test token, so the real login/session is never sent there. Unset in normal builds. */
const ACCOUNTING_BASE = (process.env.EXPO_PUBLIC_ACCOUNTING_API_BASE || '').replace(/\/$/, '');
const TEST_TOKEN = process.env.EXPO_PUBLIC_ACCOUNTING_TEST_TOKEN || '';
export const ACCOUNTING_TEST_BUILD = Boolean(ACCOUNTING_BASE && TEST_TOKEN);
const base = () => `${ACCOUNTING_BASE || GLOBAL_API_BASE}/global/accounting`;

async function call<T>(path: string, init: RequestInit = {}): Promise<T> {
  await globalBaseReady;
  const headers = { 'Content-Type': 'application/json', Accept: 'application/json', ...(init.headers || {}) };
  const stop = new AbortController();
  const timer = setTimeout(() => stop.abort(), 90000);                       // uploads run OCR; never spin for ever
  let r: Response;
  try {
    const req = { ...init, signal: stop.signal };
    r = ACCOUNTING_TEST_BUILD ? await fetch(`${base()}${path}`, { ...req, headers: { ...headers, Authorization: `Bearer ${TEST_TOKEN}` } }) : await authFetch(`${base()}${path}`, { ...req, headers });
  } catch {
    throw new Error(stop.signal.aborted ? 'The accounting server did not answer in time. Try again.' : 'Could not reach the accounting server. Check the connection and try again.');
  } finally { clearTimeout(timer); }
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(errorMessage(r.status, body, ACCOUNTING_TEST_BUILD));
  return body as T;
}

export const accountingStatus = () => call<{ providers: any[]; ocrAvailable: boolean; imageBarcodeDecoder: boolean; note: string }>('/status');
export const listDocuments = () => call<{ documents: DocRow[] }>('/documents');
export const getDocument = (id: string) => call<Doc>(`/documents/${encodeURIComponent(id)}`);
export const uploadDocument = (filename: string, contentBase64: string | null, qrPayloads: string[] = []) =>
  call<Doc>('/documents', { method: 'POST', body: JSON.stringify({ filename, contentBase64, qrPayloads }) });
export const completeFields = (id: string, fields: Record<string, string>) => call<Doc>(`/documents/${encodeURIComponent(id)}/fields`, { method: 'PUT', body: JSON.stringify({ fields }) });
export const reproposeEntry = (docId: string) => call<Doc>(`/documents/${encodeURIComponent(docId)}/propose`, { method: 'POST' });
export const editEntry = (id: string, lines: EntryLine[]) => call<Entry>(`/entries/${id}`, { method: 'PUT', body: JSON.stringify({ lines }) });
export const approveEntry = (id: string, expectedVersion: number) => call<Entry>(`/entries/${id}/approve`, { method: 'POST', body: JSON.stringify({ confirm: true, expectedVersion }) });
export const rejectEntry = (id: string) => call<Entry>(`/entries/${id}/reject`, { method: 'POST' });
export const submitDraft = (id: string, idempotencyKey: string) => call<any>(`/entries/${id}/submit`, { method: 'POST', body: JSON.stringify({ provider: 'sandbox', idempotencyKey, externalApproval: true }) });
export const getChart = () => call<{ accounts: Record<string, { name: string; type: string; capitalCandidate?: boolean }>; vatCodes?: Record<string, { kind?: string; account?: string | null; rate?: number; verified?: boolean }>; inputVatAccount?: string; fixedAssetAccount?: string; isSample?: boolean }>('/chart');
export const askAdvisor = (question: string) => call<Advice>('/advisor', { method: 'POST', body: JSON.stringify({ question }) });
export const getAudit = () => call<{ verified: boolean; log: { seq: number; ts: string; actor: string; action: string; subject: string }[] }>('/audit');
