/** Pure helpers for the central import screen (node-testable). The server decides everything; these only format, count and build request bodies. */
export type ImportStatus = 'ready' | 'partial' | 'invalid' | 'empty';
export type PreviewModule = {
  module: string; sheet?: string; status: ImportStatus; recordCount: number; validCount: number; periods?: string[];
  missing?: { field: string; rows?: number; note?: string }[];
  invalid?: { row?: number; column?: string; message?: string }[];
  duplicates?: { period?: string; key?: string; rows?: number[] | number }[];
  willReplace?: { exists: boolean; existingRows?: number; existingPeriods?: string[]; overlapPeriods?: string[]; source?: string };
  unmatchedColumns?: string[];
};
export type PdfField = { field: string; value: number | string | null; found: boolean; source?: string };
export type ImportPreview = {
  kind: 'xlsx' | 'csv' | 'pdf';
  currency?: { detected?: string | null; profile?: string | null; match?: boolean | null };
  modules?: PreviewModule[]; unmatchedSheets?: string[]; warnings?: string[]; canImportAll?: boolean;
  extracted?: { module: string; rows?: Record<string, unknown>[]; fields: PdfField[]; requiresConfirmation?: boolean };
};
export type ImportCommitResult = { saved: { module: string; rowCount: number; replaced?: boolean }[]; skipped: { module: string; reason: string }[] };

export const STATUS_LABEL: Record<ImportStatus, { label: string; tone: 'good' | 'warn' | 'bad' | 'muted' }> = {
  ready: { label: 'Ready', tone: 'good' }, partial: { label: 'Partly valid', tone: 'warn' }, invalid: { label: 'Invalid', tone: 'bad' }, empty: { label: 'Empty', tone: 'muted' },
};
export function statusInfo(s: string): { label: string; tone: 'good' | 'warn' | 'bad' | 'muted' } { return STATUS_LABEL[s as ImportStatus] || { label: 'Unknown', tone: 'muted' }; }
/** Only modules with something valid can be approved. */
export function canApprove(m: PreviewModule): boolean { return (m.status === 'ready' || m.status === 'partial') && m.validCount > 0; }
export function existsAlready(m: PreviewModule): boolean { return !!m.willReplace?.exists; }

export type Selection = { approve: Record<string, boolean>; replace: Record<string, boolean> };
export const emptySelection = (): Selection => ({ approve: {}, replace: {} });
export function toggleApprove(sel: Selection, m: PreviewModule): Selection {
  if (!canApprove(m)) return sel;
  const on = !sel.approve[m.module];
  return { approve: { ...sel.approve, [m.module]: on }, replace: on ? sel.replace : { ...sel.replace, [m.module]: false } };
}
export function toggleReplace(sel: Selection, m: PreviewModule): Selection {
  if (!existsAlready(m)) return sel;
  return { ...sel, replace: { ...sel.replace, [m.module]: !sel.replace[m.module] } };
}
/** "Import all valid modules": approves ready modules only. It never ticks "replace". */
export function selectAllValid(preview: ImportPreview): Selection {
  const approve: Record<string, boolean> = {};
  for (const m of preview.modules || []) if (m.status === 'ready' && canApprove(m)) approve[m.module] = true;
  return { approve, replace: {} };
}
export function approvedModules(preview: ImportPreview, sel: Selection): string[] {
  return (preview.modules || []).filter((m) => sel.approve[m.module] && canApprove(m)).map((m) => m.module);
}
/** POST /import/commit body. `replace` only lists approved modules that already have data and whose switch the user turned on. */
export function buildCommitBody(filename: string, contentBase64: string, preview: ImportPreview, sel: Selection, rows?: Record<string, Record<string, unknown>[]>): Record<string, unknown> {
  const approve = approvedModules(preview, sel);
  const replace = (preview.modules || []).filter((m) => approve.includes(m.module) && existsAlready(m) && sel.replace[m.module]).map((m) => m.module);
  const body: Record<string, unknown> = { filename, contentBase64, approve, replace };
  if (rows) body.rows = rows;
  return body;
}
export function commitBlockers(preview: ImportPreview, sel: Selection): string[] {
  return approvedModules(preview, sel).length === 0 ? ['Approve at least one module to import.'] : [];
}
/** Modules approved that hold data already but whose "Replace existing data" switch is off: the server will skip them. */
export function willBeSkipped(preview: ImportPreview, sel: Selection): string[] {
  return (preview.modules || []).filter((m) => sel.approve[m.module] && canApprove(m) && existsAlready(m) && !sel.replace[m.module]).map((m) => m.module);
}

export type PreviewSummary = { detected: number; ready: number; partial: number; invalid: number; empty: number; validRecords: number; totalRecords: number; replacing: number };
export function summarize(preview: ImportPreview): PreviewSummary {
  const mods = preview.modules || [];
  return { detected: mods.length, ready: mods.filter((m) => m.status === 'ready').length, partial: mods.filter((m) => m.status === 'partial').length, invalid: mods.filter((m) => m.status === 'invalid').length,
    empty: mods.filter((m) => m.status === 'empty').length, validRecords: mods.reduce((a, m) => a + (m.validCount || 0), 0), totalRecords: mods.reduce((a, m) => a + (m.recordCount || 0), 0), replacing: mods.filter(existsAlready).length };
}
export function summaryLine(s: PreviewSummary): string {
  if (!s.detected) return 'No module data was recognised in this file.';
  return `${s.detected} module${s.detected === 1 ? '' : 's'} detected: ${s.ready} ready, ${s.partial} partly valid, ${s.invalid} invalid, ${s.empty} empty. ${s.validRecords} of ${s.totalRecords} records are valid.`;
}
export function invalidLines(m: PreviewModule, all = false, limit = 3): string[] {
  const list = (m.invalid || []).map((i) => `${i.row ? `Row ${i.row}` : 'File'}${i.column ? `, ${i.column}` : ''}: ${i.message || 'invalid value'}`);
  return all ? list : list.slice(0, limit);
}
export function missingLines(m: PreviewModule): string[] {
  return (m.missing || []).map((x) => `${x.field}${x.rows ? ` (${x.rows} row${x.rows === 1 ? '' : 's'})` : ''}${x.note ? `: ${x.note}` : ''}`);
}
export function duplicateLines(m: PreviewModule): string[] {
  return (m.duplicates || []).map((d) => `${d.period || d.key || 'duplicate'}${d.rows !== undefined ? ` (rows ${Array.isArray(d.rows) ? d.rows.join(', ') : d.rows})` : ''}`);
}
export function replaceWarning(m: PreviewModule): string | null {
  const w = m.willReplace;
  if (!w?.exists) return null;
  const parts = [`${w.existingRows ?? 'Some'} existing row${w.existingRows === 1 ? '' : 's'}`];
  if (w.existingPeriods?.length) parts.push(`periods ${w.existingPeriods.slice(0, 6).join(', ')}${w.existingPeriods.length > 6 ? '…' : ''}`);
  if (w.source) parts.push(`source: ${w.source}`);
  return `Existing data would be replaced (${parts.join('; ')}). Nothing is overwritten unless you turn on "Replace existing data".`;
}
export function currencyNote(c: ImportPreview['currency']): { text: string; mismatch: boolean } {
  if (!c || !c.detected) return { text: 'No currency was detected in the file. The company currency is used.', mismatch: false };
  if (c.match === false) return { text: `The file uses ${c.detected} but this company uses ${c.profile || 'another currency'}. Amounts are not converted. Fix the file or change the company currency first.`, mismatch: true };
  return { text: `Currency in the file: ${c.detected}${c.profile ? ` (company: ${c.profile})` : ''}.`, mismatch: false };
}

export function commitLines(r: ImportCommitResult): string[] {
  const out = (r.saved || []).map((s) => `Saved ${s.module}: ${s.rowCount} row${s.rowCount === 1 ? '' : 's'}${s.replaced ? ' (replaced the existing data)' : ''}`);
  for (const s of r.skipped || []) out.push(`Skipped ${s.module}: ${s.reason}`);
  if (!out.length) out.push('Nothing was saved.');
  return out;
}

// ---- files and base64
export type FileKind = 'xlsx' | 'csv' | 'pdf' | null;
export function fileKind(name: string): FileKind {
  const e = name.toLowerCase().split('.').pop() || '';
  return e === 'xlsx' ? 'xlsx' : e === 'csv' ? 'csv' : e === 'pdf' ? 'pdf' : null;
}
export function stripDataUrl(b64: string): string { return b64.replace(/^data:[^,]*,/, '').replace(/\s+/g, ''); }
export function looksLikeBase64(b64: string): boolean { return b64.length > 0 && b64.length % 4 === 0 && /^[A-Za-z0-9+/]+={0,2}$/.test(b64); }
export const MAX_IMPORT_BYTES = 8 * 1024 * 1024;
export function base64Bytes(b64: string): number { return Math.floor((b64.length * 3) / 4) - (b64.endsWith('==') ? 2 : b64.endsWith('=') ? 1 : 0); }
/** null = the file may be sent; otherwise a plain-language reason. */
export function fileProblem(name: string, expected: FileKind | 'any', b64: string): string | null {
  const k = fileKind(name);
  if (!k) return 'This file type is not supported. Use .xlsx, .csv or .pdf.';
  if (expected !== 'any' && k !== expected) return `Please choose a .${expected} file (you chose .${k}).`;
  const clean = stripDataUrl(b64);
  if (!clean) return 'The file is empty.';
  if (!looksLikeBase64(clean)) return 'The file could not be read.';
  if (base64Bytes(clean) > MAX_IMPORT_BYTES) return 'The file is larger than 8 MB. Split it or remove unused sheets.';
  return null;
}
const B64 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
export function bytesToBase64(bytes: Uint8Array): string {
  let out = '';
  for (let i = 0; i < bytes.length; i += 3) {
    const a = bytes[i], b = bytes[i + 1], c = bytes[i + 2];
    out += B64[a >> 2] + B64[((a & 3) << 4) | ((b ?? 0) >> 4)] + (b === undefined ? '=' : B64[((b & 15) << 2) | ((c ?? 0) >> 6)]) + (c === undefined ? '=' : B64[c & 63]);
  }
  return out;
}

// ---- PDF: extracted figures the user edits and confirms. A figure that was not found stays EMPTY (never 0).
export type PdfDraftRow = { field: string; value: string; found: boolean; source?: string };
export function pdfDraft(p: ImportPreview): PdfDraftRow[] {
  return (p.extracted?.fields || []).map((f) => ({ field: f.field, found: !!f.found && f.value !== null && f.value !== undefined && f.value !== '', value: f.found && f.value !== null && f.value !== undefined ? String(f.value) : '', source: f.source }));
}
export function setDraftValue(rows: PdfDraftRow[], field: string, value: string): PdfDraftRow[] { return rows.map((r) => (r.field === field ? { ...r, value } : r)); }
export function pdfFilled(rows: PdfDraftRow[]): PdfDraftRow[] { return rows.filter((r) => r.value.trim() !== ''); }
/** The one row sent as the `rows.<module>` override: only the figures with a value (empty fields are left out, never zero). */
export function pdfRowFromDraft(rows: PdfDraftRow[], base: Record<string, unknown> | undefined, extra: { period?: string; currency?: string }): Record<string, unknown> {
  const row: Record<string, unknown> = { ...(base || {}) };
  for (const r of rows) { const v = r.value.trim(); if (v === '') delete row[r.field]; else row[r.field] = v; }
  if (extra.period?.trim()) row.period = extra.period.trim();
  if (extra.currency?.trim()) row.currency = extra.currency.trim().toUpperCase();
  return row;
}
export function pdfBlockers(rows: PdfDraftRow[], confirmed: boolean, period: string): string[] {
  const out: string[] = [];
  if (pdfFilled(rows).length === 0) out.push('No figures were found or entered. Enter the figures yourself or choose another file.');
  if (!period.trim()) out.push('Enter the reporting period (for example 2025).');
  if (!confirmed) out.push('Tick the confirmation to save.');
  return out;
}
export function pdfCommitBody(filename: string, contentBase64: string, module: string, row: Record<string, unknown>, replace: boolean): Record<string, unknown> {
  return { filename, contentBase64, approve: [module], replace: replace ? [module] : [], rows: { [module]: [row] } };
}

/** Titles of detected sheets/modules (cash flow included). Unknown ids are made readable instead of shown raw. */
const IMPORT_TITLES: Record<string, string> = {
  kpi: 'KPI', risk: 'Financial Health', pricing: 'Pricing', unit_economics: 'Unit Economics', campaign: 'Campaign', governance: 'Governance',
  journey: 'Customer Journey', voc: 'Voice of Customer', behavior: 'Customer Behaviour', cashflow: 'Cash Flow',
};
export function importModuleTitle(id: string): string {
  return IMPORT_TITLES[id] || String(id || '').replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());
}
