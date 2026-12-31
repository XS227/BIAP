import { fx, roundHalfUp } from './smb-round.ts';
/** Pure helpers for the "Small business" screens (no React, no network). Tested in tests/smb-format.test.mjs. */

export type SmbColumn = { name: string; fa: string; kind: string; required: boolean; basic?: boolean; unlocks?: string | null; description: { en: string; fa: string }; example: unknown };
export type SmbModuleSpec = { id: string; title: { en: string; fa: string }; purpose: { en: string; fa: string }; minRows: number; anyOf: string[][]; columns: SmbColumn[] };
export type PdfField = { value: number; line: string; label: string; ambiguous?: boolean };
export type PdfProposal = { module: string; method: string; currency: string | null; scale: number | null; fields: Record<string, PdfField>; stillMissing: string[]; notes: string[]; confirmationRequired: boolean };

/** Rows typed in the form: one string per column. Empty strings are left out; the server parses and validates every value. */
export function buildRows(forms: Record<string, string>[]): Record<string, string>[] {
  return forms.map((f) => Object.fromEntries(Object.entries(f).map(([k, v]) => [k, String(v ?? '').trim()]).filter(([, v]) => v !== ''))).filter((r) => Object.keys(r).length > 0);
}

/** Fast local check before the server check: required columns empty in a row that has any input, and "any of" groups. */
export function localProblems(spec: SmbModuleSpec, rows: Record<string, string>[], filledElsewhere: string[] = []): string[] {
  const out: string[] = [];
  if (rows.length === 0) return ['Enter at least one row.'];
  const required = spec.columns.filter((c) => c.required && !filledElsewhere.includes(c.name)).map((c) => c.name);   // e.g. currency, taken from the company profile
  rows.forEach((r, i) => {
    for (const name of required) if (!r[name]) out.push(`Row ${i + 1}: ${readableField(name)} is required.`);
    for (const group of spec.anyOf) if (!group.some((g) => r[g])) out.push(`Row ${i + 1}: fill in at least one of: ${readableList(group)}.`);
  });
  for (const d of duplicateRows(rows)) out.push(`Row ${d} is an exact copy of an earlier row. Remove it.`);
  if (rows.length < spec.minRows) out.push(`This module needs at least ${spec.minRows} rows (you have ${rows.length}).`);
  return out;
}

/** PDF proposal -> editable table. Amounts are multiplied by the document's stated scale so the user sees exactly what will be saved. */
export function pdfToDraft(p: PdfProposal): { values: Record<string, string>; flags: Record<string, { line: string; ambiguous: boolean }>; scale: number; currency: string } {
  const scale = p.scale && p.scale > 0 ? p.scale : 1;
  const values: Record<string, string> = {};
  const flags: Record<string, { line: string; ambiguous: boolean }> = {};
  for (const [name, f] of Object.entries(p.fields || {})) {
    values[name] = String(Math.round(f.value * scale * 100) / 100);
    flags[name] = { line: f.line, ambiguous: Boolean(f.ambiguous) };
  }
  return { values, flags, scale, currency: p.currency || '' };
}

/** The single risk row sent after the user confirmed. Period and currency come from the user, never from guesses. */
export function confirmedPdfRow(values: Record<string, string>, period: string, currency: string): Record<string, string> {
  return { ...Object.fromEntries(Object.entries(values).map(([k, v]) => [k, v.trim()]).filter(([, v]) => v !== '')), period: period.trim(), currency: currency.trim().toUpperCase() };
}
export function pdfCanSave(row: Record<string, string>, required: string[], confirmed: boolean): string[] {
  const out: string[] = [];
  if (!confirmed) out.push('Tick the box to confirm that you checked the figures.');
  for (const name of required) if (!row[name]) out.push(`${readableField(name)} is required.`);
  return out;
}

export type Zone = 'safe' | 'grey' | 'distress' | null | undefined;
export function zoneKey(z: Zone): 'zoneSafe' | 'zoneGrey' | 'zoneDistress' | 'zoneUnknown' {
  return z === 'safe' ? 'zoneSafe' : z === 'grey' ? 'zoneGrey' : z === 'distress' ? 'zoneDistress' : 'zoneUnknown';
}
export function zoneColor(z: Zone): string { return z === 'safe' ? '#16a34a' : z === 'grey' ? '#d97706' : z === 'distress' ? '#dc2626' : '#64748b'; }

/** A ratio value for display: "ratio" and "pct" units as percent, "x" as a multiple, null as N/A (never 0 and never estimated). */
export function formatMetric(value: number | null | undefined, unit?: string): string {
  if (value === null || value === undefined || Number.isNaN(value)) return 'N/A';
  if (unit === 'ratio') return `${fx(value * 100, 1)} %`;
  if (unit === '%' || unit === 'pct') return `${fx(value, 1)} %`;
  if (unit === 'x') return `${fx(value, 2)}×`;
  return `${Math.abs(value) >= 1000 ? Math.round(value).toLocaleString('en-US') : String(roundHalfUp(value, 2))}${unit ? ` ${unit}` : ''}`;
}

export type Section = { title: string; rows: { label: string; value: string }[] };
const LABEL_KEYS = ['name', 'product', 'channel', 'stage', 'theme', 'cohort', 'period', 'id', 'item', 'title'];
const ACRONYMS = /\b(Ctr|Cpc|Cpm|Cpa|Roas|Cac|Arpu|Ltv|Kpi)\b/g;
function label(k: string) { return k.replace(/Pct$/, ' (%)').replace(/([A-Z])/g, ' $1').replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase()).replace(/\s+/g, ' ').trim().replace(ACRONYMS, (m) => m.toUpperCase()); }
const MONEY_KEYS = /^(revenue|spend|cpa|cpc|cpm|contribution|averagePrice|averageUnitCost|unitMargin|revenuePerCustomer|cac|arpu|ltv|target|current|costs)$/;
/** Per-customer / per-unit amounts keep two decimals at any size (a revenue per customer of 1 234.56 must not show as 1 235). */
const PER_UNIT = /^(revenuePerCustomer|cac|arpu|ltv|averagePrice|averageUnitCost|unitMargin|cpa|cpc|cpm)$/;
export const fmtPerUnit = (v: number): string => v.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
let CURRENCY = '';
/** Display rules by field name: "...Pct" is a percent, "roas" a multiple, money names carry the currency, everything else a plain number. */
function scalar(v: unknown, key = ''): string | null {
  if (v === null || v === undefined) return 'N/A';
  if (typeof v === 'number' && /Pct$/.test(key)) return formatMetric(v, '%');
  if (typeof v === 'number' && /^(roas|elasticity)$/.test(key)) return formatMetric(v, 'x');
  if (typeof v === 'number' && PER_UNIT.test(key) && CURRENCY) return `${fmtPerUnit(v)} ${CURRENCY}`;
  if (typeof v === 'number' && MONEY_KEYS.test(key) && CURRENCY) return `${formatMetric(v, '')} ${CURRENCY}`;
  if (typeof v === 'number') return formatMetric(v, '');
  if (typeof v === 'string' || typeof v === 'boolean') return String(v);
  return null;
}
/** Any module result other than "risk" -> sections of label/value rows. Lists of objects become one section per item; nested objects are skipped, never guessed. */
export function toSections(result: Record<string, any>, currency = ''): Section[] {
  CURRENCY = currency;
  const out: Section[] = [];
  const top: Section = { title: '', rows: [] };
  for (const [k, v] of Object.entries(result)) {
    if (['module', 'available', 'notice', 'source', 'inputRows', 'reason', 'missingColumns', 'improve', 'sample'].includes(k)) continue;
    if (Array.isArray(v)) {
      v.forEach((item, i) => {
        if (item && typeof item === 'object') {
          const title = String(LABEL_KEYS.map((lk) => (item as any)[lk]).find((x) => typeof x === 'string' || typeof x === 'number') ?? `${label(k)} ${i + 1}`);
          const rows: Section['rows'] = [];
          for (const [ik, iv] of Object.entries(item)) {
            if (LABEL_KEYS.includes(ik) && String(iv) === title) continue;
            if (ik === 'name' && iv && typeof iv === 'object') continue;
            const s = scalar(iv, ik);
            if (s !== null) rows.push({ label: label(ik), value: s });
          }
          const nameObj = (item as any).name;
          out.push({ title: nameObj && typeof nameObj === 'object' && nameObj.en ? String(nameObj.en) : title, rows: nameObj && typeof nameObj === 'object' && 'value' in item ? [{ label: 'Value', value: formatMetric((item as any).value, (item as any).unit) }, ...rows.filter((r) => !['Value', 'Unit'].includes(r.label))] : rows });
        } else {
          const s = scalar(item);
          if (s !== null) top.rows.push({ label: `${label(k)} ${i + 1}`, value: s });
        }
      });
    } else {
      const s = scalar(v, k);
      if (s !== null) top.rows.push({ label: label(k), value: s });
    }
  }
  return top.rows.length ? [top, ...out] : out;
}

export function errorText(status: number, body: any): 'notEnabled' | 'routeMissing' | 'notSignedIn' | 'storeNotReady' | 'serverError' | { detail: string } {
  if (status === 404) return body && typeof body.detail === 'string' ? 'notEnabled' : 'routeMissing';   // JSON 404 = the API has the modules off; a page without JSON = the address does not reach the API (web server route missing)
  if (status === 401 || status === 403) return 'notSignedIn';
  if (status === 503) return 'storeNotReady';
  if (status === 422 && body && typeof body.detail === 'string') return { detail: body.detail };
  return 'serverError';
}

export type Provider = { provider: string; status: string; auth: string; read: unknown; createDraft: unknown; post: unknown; live: unknown; note?: string };
const NORDIC = ['tripletex', 'fiken', 'fortnox', 'e-conomic'];
/** The four Nordic providers first (fixed order), then the rest. Status only: no provider can be connected from the app yet. */
export function providerRows(providers: Provider[]): { provider: string; auth: string; state: 'built' | 'planned' | 'none'; note: string; nordic: boolean }[] {
  const state = (p: Provider): 'built' | 'planned' | 'none' => /read-only client written/i.test(p.status) ? 'built' : p.read === 'planned' || /planned/i.test(String(p.read)) ? 'planned' : 'none';
  const rows = providers.filter((p) => p.provider !== 'sandbox').map((p) => ({ provider: p.provider, auth: p.auth, state: state(p), note: p.note || '', nordic: NORDIC.includes(p.provider) }));
  return [...NORDIC.map((n) => rows.find((r) => r.provider === n)).filter(Boolean) as typeof rows, ...rows.filter((r) => !r.nordic)];
}

/** Accounting import proposal -> editable text values (what will be saved is what the user sees). Values are never invented. */
export function proposalToDraft(fields: Record<string, number | string>): Record<string, string> {
  return Object.fromEntries(Object.entries(fields).map(([k, v]) => [k, typeof v === 'number' ? String(Math.round(v * 100) / 100) : String(v)]));
}
export function connectionState(c: { configured: boolean; connected: boolean; needsReconnect: boolean }): 'notSetUp' | 'ready' | 'connected' | 'reconnect' {
  return !c.configured ? 'notSetUp' : c.needsReconnect ? 'reconnect' : c.connected ? 'connected' : 'ready';
}
/** Fiken needs the company slug, the others do not. Period is a four-digit year. */
export function importProblems(provider: string, period: string, company: string): string[] {
  const out: string[] = [];
  if (!/^\d{4}$/.test(period.trim())) out.push('Enter the year as four digits, for example 2025.');
  if (provider === 'fiken' && !company.trim()) out.push('Enter the Fiken company slug.');
  return out;
}

/** Accepts https://host[:port][/path] (or http:// for a tunnel/LAN test); returns the clean base or null. */
export function cleanBase(raw: string): string | null {
  const v = raw.trim().replace(/\/+$/, '');
  return /^https?:\/\/[A-Za-z0-9.-]+(:\d{2,5})?(\/[A-Za-z0-9._~\-\/]*)?$/.test(v) ? v : null;
}



/** Test-server probe: turns one raw answer into an accurate, plain-English line. `jsonDetail` is the "detail" of a JSON body, if any. */
export function describeProbe(url: string, status: number, isJson: boolean, jsonDetail?: string, finalUrl?: string): string {
  const where = `${url} -> HTTP ${status}${finalUrl && finalUrl !== url ? ` (redirected to ${finalUrl})` : ''}`;
  if (status === 200 && isJson) return `Connected. ${where}`;
  if (status === 200) return `The address answered, but not with the BIAP API (the reply is not JSON). ${where}`;
  if (status === 401 || status === 403) return `The server was reached, but it did not accept the token (wrong, expired or cut off when pasted). ${where}`;
  if (status === 404 && isJson) return `The BIAP API was reached, but the small-business modules are switched off there. ${where}`;
  if (status === 404) return `The address does not lead to the test API (a web page answered, not the API). Check the address ends with /smb-test. ${where}`;
  if (status === 413 || status === 429) return `The server refused the request (too large or too many). ${where}`;
  if (status >= 500) return `The server was reached but failed (${status}). ${where}`;
  return `Unexpected answer. ${where}`;
}
export function describeNetworkFailure(url: string, message: string): string {
  return `Could not reach ${url} (${message || 'no answer'}). Check the address, the phone's internet and that the address starts with https://.`;
}


/** "current_assets" -> "Current assets": technical column names are never shown on their own. */
export function readableField(name: string): string { return name.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase()); }
export function readableList(names: string[]): string { return names.map(readableField).join(', '); }

/** Rows that are exactly the same twice (typed twice, or saved twice from a file): reported before saving. */
export function duplicateRows(rows: Record<string, string>[]): number[] {
  const seen = new Map<string, number>(); const out: number[] = [];
  rows.forEach((r, i) => { const k = JSON.stringify(Object.keys(r).sort().map((c) => [c, r[c]])); if (seen.has(k)) out.push(i + 1); else seen.set(k, i + 1); });
  return out;
}

// ---------------------------------------------------------------- Basic / Advanced entry, shared data, "Improve analysis"
/** Columns shown in the form. Basic Mode: only the basic fields (everything the module needs to start). Advanced adds the optional ones. The currency column is never typed when the company profile has it. */
export function visibleColumns(spec: SmbModuleSpec, advanced: boolean, profileCurrency: string | null | undefined): SmbColumn[] {
  return spec.columns.filter((c) => !(c.name === 'currency' && profileCurrency) && (advanced || c.basic || c.required));
}
export function advancedColumns(spec: SmbModuleSpec, profileCurrency: string | null | undefined): SmbColumn[] {
  return spec.columns.filter((c) => !(c.name === 'currency' && profileCurrency) && !(c.basic || c.required));
}
/** Number text for display while typing: thin-space thousands. The stored text has no separators (the server parses plain numbers). */
export function groupInput(v: string): string {
  const m = /^(-?)(\d+)(\.\d*)?$/.exec(v);
  return m ? `${m[1]}${m[2].replace(/\B(?=(\d{3})+(?!\d))/g, '\u00a0')}${m[3] || ''}` : v;
}
export function stripInput(v: string): string { return v.replace(/[\s\u00a0\u202f]/g, '').replace(',', '.'); }
export function isNumericKind(kind: string): boolean { return kind === 'number' || kind === 'int'; }

export type Suggestion = { field: string; value: number; from: string; fromPeriod: string; how: string; currency?: string | null };
export function suggestionText(s: Suggestion, moduleTitle: (id: string) => string): string {
  return `${readableField(s.field)}: ${groupInput(String(s.value))}${s.currency ? ` ${s.currency}` : ''} · from ${moduleTitle(s.from)}, period ${s.fromPeriod} (${s.how})`;
}
export type ImproveItem = { field: string; unlocks: string };
/** Plain lines for the "Improve analysis" section: only fields that are missing from every saved row and would add something. */
export function improveLines(items: ImproveItem[] | undefined): string[] {
  return (items || []).map((i) => `${readableField(i.field)} → adds ${i.unlocks}`);
}

/** Short plain-language help for the technical fields (shown when the user taps the field name). */
export const FIELD_HELP: Record<string, string> = {
  current_assets: 'Cash, money owed to you and stock that will turn into cash within a year. Example: 950 000.',
  current_liabilities: 'Bills and loan instalments due within a year. Example: 620 000.',
  retained_earnings: 'Profit kept in the company over the years (balance sheet, equity). Example: 410 000.',
  operating_income: 'Operating profit before interest and tax (EBIT). Example: 260 000.',
  total_assets: 'Everything the company owns (balance sheet total). Example: 2 100 000.',
  total_liabilities: 'Everything the company owes, short and long term. Example: 1 250 000.',
  total_equity: 'Book equity: what is left for the owners (assets minus liabilities in your accounts). Example: 850 000.',
  interest_expense: 'Interest paid on loans during the year. Example: 38 000.',
  debt_service: 'Interest plus loan instalments paid in the year. Example: 140 000.',
  unit_cost: 'What one unit costs you to make or buy (materials and direct labour). Example: 120.',
  competitor_price: 'The price a comparable competitor charges. Example: 690.',
  churned_customers: 'Customers who stopped buying in the period. Example: 18.',
  variable_cost: 'Costs that grow with sales in the period (materials, commissions). Example: 72 000.',
  marketing_spend: 'Sales and marketing spend in the period. Example: 24 000.',
  active_customers: 'Customers who bought in the period. Example: 420.',
  period_offset: '0 = the month the group started, 1 = one month later, and so on.',
  active_users: 'How many of the group were still active in that month. Example: 62.',
  scale_max: 'The top of your rating scale (5 if scores run 1 to 5). If empty, 5 is assumed.',
  opening_cash: 'Cash and bank balances at the start of the period. Example: 250 000.',
  closing_cash: 'Cash and bank balances at the end of the period. Example: 310 000. If opening, flows and closing do not add up, the app reports the difference and does not correct it.',
  cash_inflows: 'All money received in the period (customer payments, loans received, other). Example: 480 000.',
  cash_outflows: 'All money paid out in the period (suppliers, wages, tax, loan instalments). Example: 420 000.',
  operating_cf: 'Net cash from running the business (not accounting profit). Negative means the business used cash. Example: 55 000.',
  investing_cf: 'Net cash from buying or selling equipment, property or investments. Usually negative. Example: -20 000.',
  financing_cf: 'Net cash from loans, repayments, owner contributions and dividends. Example: 15 000.',
  direction: 'higher_better (default) or lower_better, for example no-show rate.',
};
/** Groups of the Financial health form (balance sheet short term, balance sheet totals, income). Other modules show one group. */
export const FIELD_GROUPS: Record<string, [string, string[]][]> = {
  risk: [['', ['period', 'currency']], ['Balance sheet: short term', ['current_assets', 'current_liabilities', 'cash', 'inventory']],
    ['Balance sheet: totals', ['total_assets', 'total_liabilities', 'total_equity', 'retained_earnings']],
    ['Income statement', ['revenue', 'gross_profit', 'operating_income', 'net_income', 'interest_expense', 'debt_service']]],
};
export function groupColumns(moduleId: string, cols: SmbColumn[]): { title: string; cols: SmbColumn[] }[] {
  const groups = FIELD_GROUPS[moduleId];
  if (!groups) return [{ title: '', cols }];
  const out = groups.map(([title, names]) => ({ title, cols: cols.filter((c) => names.includes(c.name)) })).filter((g) => g.cols.length);
  const used = new Set(out.flatMap((g) => g.cols.map((c) => c.name)));
  const rest = cols.filter((c) => !used.has(c.name));
  return rest.length ? [...out, { title: 'Other', cols: rest }] : out;
}

// ---------------------------------------------------------------- v0.3.33 entry helpers (agent D): period picker, numeric input, row titles, currency decision
/** Currencies of the BIAP markets (the server list in GET /profile is the source; this is the fallback while it loads). */
export const SMB_CURRENCIES = ['NOK', 'SEK', 'DKK', 'EUR', 'USD', 'GBP', 'ISK', 'CHF', 'PLN', 'CZK', 'HUF', 'RON', 'BGN', 'CAD', 'JPY'];

export type PeriodParts = { year: number; month: number | null };
/** "2025" -> {2025, null}; "2025-03" -> {2025, 3}; anything else (or month outside 1..12) -> null. */
export function parsePeriod(v: string | null | undefined): PeriodParts | null {
  const m = /^(\d{4})(?:-(\d{2}))?$/.exec(String(v ?? '').trim());
  if (!m) return null;
  const year = Number(m[1]);
  if (m[2] === undefined) return { year, month: null };
  const month = Number(m[2]);
  return month >= 1 && month <= 12 ? { year, month } : null;
}
/** The exact strings the server expects: "YYYY" or "YYYY-MM". */
export function formatPeriod(year: number, month: number | null): string {
  const y = String(Math.trunc(year)).padStart(4, '0');
  return month ? `${y}-${String(month).padStart(2, '0')}` : y;
}
const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
export function monthName(month: number): string { return MONTHS[month - 1] || ''; }
/** "2025-03" -> "March 2025"; "2025" -> "2025"; invalid or empty -> "". */
export function periodLabel(v: string | null | undefined): string {
  const p = parsePeriod(v);
  return !p ? '' : p.month ? `${monthName(p.month)} ${p.year}` : String(p.year);
}
/** Which parts a module's period field takes: financial health is a fiscal year; KPI accepts both; the others are months. */
export function periodGranularity(moduleId: string): 'year' | 'month' | 'both' {
  return moduleId === 'risk' ? 'year' : moduleId === 'kpi' || moduleId === 'cashflow' ? 'both' : 'month';
}
/** Stepping the year in the picker keeps the month; the result is always a valid period string. */
export function stepPeriodYear(v: string, delta: number, fallbackYear: number): string {
  const p = parsePeriod(v) || { year: fallbackYear, month: null };
  return formatPeriod(Math.min(2100, Math.max(1990, p.year + delta)), p.month);
}

/** Cleans what the user typed in a numeric field: digits, one decimal point, optional leading minus; spaces removed, comma read as the decimal point. Integer fields lose the decimals. */
export function sanitizeNumber(raw: string, integer = false): string {
  let v = String(raw ?? '').replace(/[\s\u00a0\u202f]/g, '').replace(',', '.');
  const neg = v.startsWith('-');
  v = v.replace(/[^0-9.]/g, '');
  const i = v.indexOf('.');
  if (i >= 0) v = v.slice(0, i + 1) + v.slice(i + 1).replace(/\./g, '');
  if (integer && i >= 0) v = v.slice(0, i);
  return (neg ? '-' : '') + v;
}
export function toggleSign(v: string): string { return v.startsWith('-') ? v.slice(1) : v === '' ? '-' : `-${v}`; }
export function keyboardFor(kind: string): 'decimal-pad' | 'number-pad' | 'default' { return kind === 'int' ? 'number-pad' : kind === 'number' ? 'decimal-pad' : 'default'; }

const TITLE_FIELDS: Record<string, string[]> = {
  pricing: ['product'], campaign: ['channel'], governance: ['kpi_name'], journey: ['stage'], voc: ['theme'], behavior: ['cohort'], unit_economics: [], kpi: [], risk: [], cashflow: [],
};
/** A meaningful row title from the row's own values (product, campaign/channel, KPI name, stage, theme, cohort, period); "New row" when nothing identifies it. Never "Row 1". */
export function rowTitle(moduleId: string, row: Record<string, string | number | null | undefined>): string {
  const get = (k: string) => String(row[k] ?? '').trim();
  const name = (TITLE_FIELDS[moduleId] || ['product', 'channel', 'kpi_name', 'stage', 'theme', 'cohort']).map(get).find((x) => x) || '';
  const period = get('period');
  const offset = get('period_offset');
  if (name && period) return `${name} · ${periodLabel(period) || period}`;
  if (name && offset && moduleId === 'behavior') return `${name} · month ${offset}`;
  if (name) return name;
  if (period) return periodLabel(period) || period;
  return 'New row';
}

/** Parses the conversion rate the user typed: a positive finite number (comma or point), else null. Never defaults to 1. */
export function parseRate(raw: string): number | null {
  const n = Number(String(raw ?? '').replace(/[\s\u00a0]/g, '').replace(',', '.'));
  return Number.isFinite(n) && n > 0 ? n : null;
}
/** Body for PUT /profile. The currency is only ever relabelled or converted after an explicit user choice. */
export function currencyPutBody(profile: { companyName?: string; market?: string }, currency: string, decision?: { action: 'relabel' } | { action: 'convert'; rate: string }):
  { body: Record<string, unknown> } | { error: string } {
  const body: Record<string, unknown> = { ...profile, currency };
  if (!decision) return { body };
  if (decision.action === 'relabel') return { body: { ...body, currencyAction: 'relabel' } };
  const rate = parseRate(decision.rate);
  if (rate === null) return { error: 'Type the exchange rate as a positive number, for example 0.092.' };
  return { body: { ...body, currencyAction: 'convert', rate } };
}
/** What the screen must do with a failed PUT /profile: only a 409 with needsDecision opens the confirmation; nothing is relabelled otherwise. */
export function currencyConflict(status: number, body: any): { datasets: string[] } | null {
  if (status !== 409 || !body || body.needsDecision !== true) return null;
  return { datasets: Array.isArray(body.datasets) ? body.datasets.map((d: any) => typeof d === 'string' ? d : String(d?.module ?? d?.id ?? '')).filter(Boolean) : [] };
}
export function describeCurrencyDecision(from: string | undefined, to: string): { relabel: string; convert: string } {
  return {
    relabel: `Relabel only: figures are NOT converted (${from || 'saved'} amounts will simply be called ${to})`,
    convert: `Convert with my rate: every saved amount is multiplied by the rate you type (1 ${from || 'old currency'} = ? ${to})`,
  };
}

export type ManageRow = { module: string; title: string; rows: number; source: string; savedOn: string; sample: boolean };
/** Rows of the "Manage data" list from GET /datasets (only modules that hold data). */
export function manageRows(datasets: Record<string, { rowCount?: number; source?: string; updatedAt?: string; savedAt?: string }> | undefined, titleOf: (id: string) => string): ManageRow[] {
  return Object.entries(datasets || {}).filter(([, d]) => (d?.rowCount ?? 0) > 0).map(([module, d]) => ({
    module, title: titleOf(module), rows: d.rowCount ?? 0, source: String(d.source || '—'), savedOn: String(d.updatedAt || d.savedAt || '').slice(0, 10), sample: d.source === 'demo',
  }));
}
