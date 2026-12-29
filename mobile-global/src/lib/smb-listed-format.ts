/** Pure helpers for the Publicly Listed Company screen (node-testable; no React, no network).
 *  The server shapes are in CONTRACT_0336 (GET /listed/*). Everything here is tolerant: a missing value is "Not available", never 0, never invented. */

export type ProvKind = 'official' | 'market' | 'internal' | 'calculated' | 'estimated' | 'unavailable';
export const PROV_ORDER: ProvKind[] = ['official', 'market', 'internal', 'calculated', 'estimated', 'unavailable'];
export const PROVENANCE: Record<ProvKind, { label: string; color: string; meaning: string }> = {
  official: { label: 'Official', color: '#16a34a', meaning: 'From a filed financial statement (annual or quarterly report).' },
  market: { label: 'Market', color: '#0ea5e9', meaning: 'Market data: prices, market capitalisation, provider ratios.' },
  internal: { label: 'Internal (manual)', color: '#7c3aed', meaning: 'Confidential figures you entered or imported. Never mixed into public data.' },
  calculated: { label: 'Calculated', color: '#0d9488', meaning: 'Worked out by BIAP from the inputs shown, with a stated formula.' },
  estimated: { label: 'Estimated', color: '#f59e0b', meaning: 'An estimate or assumption. Treat as indicative.' },
  unavailable: { label: 'Not available', color: '#64748b', meaning: 'Not disclosed or not found. Never shown as zero.' },
};
/** Maps any server label to one of the six kinds. */
export function provKind(raw: unknown): ProvKind {
  const k = String(raw ?? '').toLowerCase();
  if (k === 'official') return 'official';
  if (k === 'market' || k === 'provider') return 'market';
  if (k === 'manual' || k === 'internal' || k === 'csv' || k === 'xlsx' || k === 'json' || k === 'pdf' || k === 'accounting') return 'internal';
  if (k === 'calculated') return 'calculated';
  if (k === 'estimated' || k === 'assumption') return 'estimated';
  return 'unavailable';
}

// ---------------------------------------------------------------- markets and search
export type MarketCountry = { country: string; name: string; exchanges: { code: string; label: string; currency?: string }[] };
export function parseMarkets(body: any): MarketCountry[] {
  const out: MarketCountry[] = [];
  for (const c of Array.isArray(body?.countries) ? body.countries : []) {
    if (!c || typeof c.country !== 'string') continue;
    const exchanges = (Array.isArray(c.exchanges) ? c.exchanges : []).filter((e: any) => e && typeof e.code === 'string').map((e: any) => ({ code: e.code, label: typeof e.label === 'string' ? e.label : e.code, currency: typeof e.currency === 'string' ? e.currency : undefined }));
    out.push({ country: c.country, name: typeof c.name === 'string' ? c.name : c.country, exchanges });
  }
  return out;
}
export function exchangesOf(markets: MarketCountry[], country: string) { return markets.find((m) => m.country === country)?.exchanges || []; }
/** Search needs at least 2 non-blank characters (name, ticker or ISIN). */
export function searchProblem(country: string, exchange: string, q: string): string | null {
  if (!country) return 'Choose a country first.';
  if (!exchange) return 'Choose a stock exchange.';
  if (q.trim().length < 2) return 'Type at least 2 characters of the company name, ticker or ISIN.';
  return null;
}
export function looksLikeIsin(q: string): boolean { return /^[A-Z]{2}[A-Z0-9]{9}[0-9]$/.test(q.trim().toUpperCase()); }
export function hitLine(h: { ticker: string; name: string; isin?: string; exchange?: string; currency?: string; sector?: string }): string {
  return [h.name, h.ticker, h.isin, h.exchange, h.currency, h.sector].filter(Boolean).join(' · ');
}
export function linkBody(h: { ticker: string; name?: string; isin?: string }, country: string, exchange: string): { country: string; exchange: string; ticker: string; isin?: string; name?: string } {
  const b: { country: string; exchange: string; ticker: string; isin?: string; name?: string } = { country, exchange, ticker: h.ticker };
  if (h.isin) b.isin = h.isin; if (h.name) b.name = h.name;
  return b;
}

// ---------------------------------------------------------------- number formatting
export const NOT_AVAILABLE = 'Not available';
const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
export function fmtNumber(v: unknown, digits = 2): string {
  if (!fin(v)) return NOT_AVAILABLE;
  const r = Math.round(v * 10 ** digits) / 10 ** digits;
  return r.toLocaleString('en-US', { maximumFractionDigits: digits, minimumFractionDigits: 0 });
}
/** Large amounts in thousands/millions/billions with the currency; small ones in full. */
export function fmtMoney(v: unknown, currency?: string | null): string {
  if (!fin(v)) return NOT_AVAILABLE;
  const a = Math.abs(v); const sign = v < 0 ? '-' : '';
  const cur = currency ? ` ${currency}` : '';
  if (a >= 1e12) return `${sign}${fmtNumber(a / 1e12)} tn${cur}`;
  if (a >= 1e9) return `${sign}${fmtNumber(a / 1e9)} bn${cur}`;
  if (a >= 1e6) return `${sign}${fmtNumber(a / 1e6)} m${cur}`;
  return `${fmtNumber(v)}${cur}`;
}
/** Value already in percent (12.3 => "12.3%"). */
export function fmtPct(v: unknown, signed = false): string {
  if (!fin(v)) return NOT_AVAILABLE;
  return `${signed && v > 0 ? '+' : ''}${fmtNumber(v, 1)}%`;
}
export function fmtDate(v: unknown): string { return typeof v === 'string' && v ? v.slice(0, 10) : 'date not given'; }

// ---------------------------------------------------------------- provenance line
/** The server gives `source` either as a text or as an object {provider, type, url, documentId}; show a readable label. */
export function sourceLabel(v: any): string | undefined {
  if (typeof v === 'string') return v || undefined;
  if (v && typeof v === 'object') { const t = [v.provider, v.name, v.type].find((x: unknown) => typeof x === 'string' && x); const id = typeof v.documentId === 'string' && v.documentId ? ` (${v.documentId})` : ''; return t ? String(t).replace(/_/g, ' ') + id : undefined; }
  return undefined;
}
export type Prov = { kind: ProvKind; source?: string; period?: string; retrievedAt?: string; currency?: string };
export function provOf(ds: any, fallbackKind: ProvKind): Prov {
  return { kind: ds?.kind ? provKind(ds.kind) : fallbackKind, source: sourceLabel(ds?.source), period: typeof ds?.period === 'string' ? ds.period : (typeof ds?.asOf === 'string' ? ds.asOf : undefined),
    retrievedAt: typeof ds?.retrievedAt === 'string' ? ds.retrievedAt : undefined, currency: typeof ds?.currency === 'string' ? ds.currency : undefined };
}
/** "Source: X · Period: 2025 · Retrieved: 2026-12-01 · Currency: EUR": every imported dataset shows all four, "not given" when the server did not say. */
export function provLine(p: Prov): string {
  return [`Source: ${p.source || 'not given'}`, `Period: ${p.period || 'not given'}`, `Retrieved: ${p.retrievedAt ? fmtDate(p.retrievedAt) : 'not given'}`, `Currency: ${p.currency || 'not given'}`].join(' · ');
}

// ---------------------------------------------------------------- statements
export type StatementKind = 'annual' | 'quarterly';
const ITEM_LABELS: Record<string, string> = {
  revenue: 'Revenue', totalRevenue: 'Revenue', sales: 'Revenue', grossProfit: 'Gross profit', operatingIncome: 'Operating income', ebit: 'Operating income (EBIT)', ebitda: 'EBITDA',
  netIncome: 'Net income', totalAssets: 'Total assets', totalLiabilities: 'Total liabilities', totalEquity: 'Total equity', currentAssets: 'Current assets', currentLiabilities: 'Current liabilities',
  cash: 'Cash', inventory: 'Inventory', longTermDebt: 'Long-term debt', totalDebt: 'Total debt', interestExpense: 'Interest expense', operatingCashFlow: 'Operating cash flow',
  investingCashFlow: 'Investing cash flow', financingCashFlow: 'Financing cash flow', capex: 'Capital expenditure', eps: 'EPS', dividends: 'Dividends', retainedEarnings: 'Retained earnings',
};
export function itemLabel(key: string): string {
  if (ITEM_LABELS[key]) return ITEM_LABELS[key];
  const spaced = key.replace(/_/g, ' ').replace(/([a-z0-9])([A-Z])/g, '$1 $2').trim().toLowerCase();
  return spaced ? spaced[0].toUpperCase() + spaced.slice(1) : key;
}
const KEY_ITEMS = ['revenue', 'totalRevenue', 'sales', 'operatingIncome', 'ebit', 'netIncome', 'totalAssets', 'totalLiabilities', 'totalEquity', 'cash', 'operatingCashFlow'];
export type StatementCard = { period: string; prov: Prov; lines: { label: string; value: string }[]; moreCount: number; filing?: string };
/** Newest period first. Shows the key items first, then the rest up to `limit`; items that are not numbers read "Not available". */
export function statementCards(list: any, limit = 8): StatementCard[] {
  const rows: any[] = Array.isArray(list) ? list.filter((x) => x && typeof x === 'object') : [];
  const sorted = [...rows].sort((a, b) => String(b.period || '').localeCompare(String(a.period || '')));
  return sorted.map((s) => {
    const items: Record<string, unknown> = s.items && typeof s.items === 'object' ? s.items : {};
    const keys = Object.keys(items);
    const ordered = [...KEY_ITEMS.filter((k) => keys.includes(k)), ...keys.filter((k) => !KEY_ITEMS.includes(k))];
    const cur = typeof s.currency === 'string' ? s.currency : undefined;
    const lines = ordered.slice(0, limit).map((k) => ({ label: itemLabel(k), value: fmtMoney(items[k], /eps|ratio|margin/i.test(k) ? undefined : cur) }));
    return { period: String(s.period || 'period not given'), prov: provOf({ ...s, kind: s.kind || 'official' }, 'official'), lines, moreCount: Math.max(0, ordered.length - limit), filing: typeof s.filing === 'string' ? s.filing : (s.filing && typeof s.filing.url === 'string' ? s.filing.url : undefined) };
  });
}
export function statementCounts(pub: any): { annual: number; quarterly: number; cashflow: number } {
  return { annual: pub?.statements?.annual?.length || 0, quarterly: pub?.statements?.quarterly?.length || 0, cashflow: pub?.cashflowStatements?.length || 0 };
}

// ---------------------------------------------------------------- market data
export type MarketRow = { label: string; value: string; prov: Prov; note?: string };
const RATIO_LABELS: [string, string][] = [['eps', 'EPS'], ['pe', 'P/E'], ['pb', 'P/B'], ['evEbitda', 'EV/EBITDA'], ['dividendYield', 'Dividend yield']];
export function ratioRows(ratios: any): MarketRow[] {
  return RATIO_LABELS.map(([k, label]) => {
    const r = ratios?.[k];
    if (!r || r.unavailable || !fin(r.value)) return { label, value: NOT_AVAILABLE, prov: { kind: 'unavailable' as ProvKind }, note: r?.reason || 'Not available from the data retrieved.' };
    const kind: ProvKind = r.basis === 'provider' ? 'market' : r.basis === 'estimated' ? 'estimated' : 'calculated';
    const isPct = k === 'dividendYield';
    const inputs = r.inputs && typeof r.inputs === 'object' ? Object.entries(r.inputs).map(([a, b]) => `${itemLabel(a)} ${fin(b) ? fmtNumber(b) : String(b)}`).join(', ') : '';
    return { label, value: isPct ? fmtPct(r.value) : (k === 'pe' || k === 'pb' || k === 'evEbitda') ? `${fmtNumber(r.value, 2)}x` : fmtNumber(r.value, 2),
      prov: { kind, source: kind === 'market' ? 'Market data provider' : 'BIAP calculation', period: typeof r.period === 'string' ? r.period : undefined }, note: inputs ? `Inputs: ${inputs}` : undefined };
  });
}
export function marketRows(pub: any): MarketRow[] {
  const m = pub?.market || {}; const out: MarketRow[] = [];
  const one = (label: string, ds: any) => {
    if (!ds || !fin(ds.value)) { out.push({ label, value: NOT_AVAILABLE, prov: { kind: 'unavailable' }, note: 'Not available from the data retrieved.' }); return; }
    out.push({ label, value: label === 'Market capitalisation' ? fmtMoney(ds.value, ds.currency) : `${fmtNumber(ds.value, 2)}${ds.currency ? ` ${ds.currency}` : ''}`, prov: provOf({ ...ds, kind: ds.kind || 'market' }, 'market') });
  };
  one('Price', m.price); one('Market capitalisation', m.marketCap);
  const perf = m.performance || {};
  for (const y of ['1y', '3y', '5y', '10y']) {
    const v = perf[y];
    out.push(fin(v) ? { label: `Performance ${y.replace('y', ' year')}`, value: fmtPct(v, true), prov: { kind: 'calculated', source: 'BIAP price history', retrievedAt: m.price?.retrievedAt, currency: m.price?.currency } }
      : { label: `Performance ${y.replace('y', ' year')}`, value: NOT_AVAILABLE, prov: { kind: 'unavailable' }, note: 'Not enough price history.' });
  }
  return [...out, ...ratioRows(pub?.ratios)];
}

// ---------------------------------------------------------------- history 3/5/10
export const HISTORY_YEARS: (3 | 5 | 10)[] = [3, 5, 10];
export type HistorySummary = { requested: number; available: number; line: string; short: boolean; notes: string[]; rows: { period: string; cells: { label: string; value: string }[] }[] };
const PCT_KEY = /(pct|percent)$/i;
/** Plain numbers are shown as numbers; only keys ending in Pct/Percent (or {value, unit:'%'} objects) get a % sign: nothing is guessed. */
function histCell(key: string, v: unknown, cur?: string): { label: string; value: string } | null {
  if (v && typeof v === 'object' && !Array.isArray(v) && 'value' in (v as any)) {
    const o = v as any;
    if (!fin(o.value)) return { label: itemLabel(key), value: NOT_AVAILABLE };
    return { label: itemLabel(key), value: o.unit === '%' || o.unit === 'percent' ? fmtPct(o.value) : fmtNumber(o.value) };
  }
  if (v === null) return { label: itemLabel(key.replace(PCT_KEY, '')), value: NOT_AVAILABLE };
  if (!fin(v)) return null;
  if (PCT_KEY.test(key)) return { label: itemLabel(key.replace(PCT_KEY, '')) + ' (%)', value: fmtPct(v) };
  return { label: itemLabel(key), value: Math.abs(v) >= 1000 ? fmtMoney(v, cur) : fmtNumber(v) };
}
export function historySummary(h: any, requested: number): HistorySummary {
  const list: any[] = [h?.years, h?.rows, h?.perYear, h?.items].find((x) => Array.isArray(x)) || [];
  const available = fin(h?.yearsAvailable) ? h.yearsAvailable : list.length;
  const notes: string[] = Array.isArray(h?.notes) ? h.notes.filter((n: unknown) => typeof n === 'string') : typeof h?.notes === 'string' ? [h.notes] : [];
  const short = available < requested;
  const line = available === 0 ? `No annual statements available for the ${requested}-year view.` : short ? `${available} of ${requested} requested years available. Only the years that exist are analysed.` : `${available} years available (requested ${requested}).`;
  const rows = [...list].sort((a, b) => String(b?.period ?? b?.year ?? '').localeCompare(String(a?.period ?? a?.year ?? ''))).map((r) => {
    const cur = typeof r?.currency === 'string' ? r.currency : (typeof h?.currency === 'string' ? h.currency : undefined);
    const cells = Object.entries(r || {}).filter(([k]) => !['period', 'year', 'currency', 'source', 'kind', 'retrievedAt'].includes(k)).map(([k, v]) => histCell(k, v, cur)).filter(Boolean) as { label: string; value: string }[];
    return { period: String(r?.period ?? r?.year ?? 'period not given'), cells };
  });
  return { requested, available, line, short, notes, rows };
}

// ---------------------------------------------------------------- public signals (separate box)
export const SIGNAL_TITLE = 'Public signal – not management advice, not mixed with your internal data';
export type SignalLine = { label: string; value: string };
function flat(o: any, prefix = '', depth = 0, out: SignalLine[] = []): SignalLine[] {
  if (o == null || out.length >= 12) return out;
  if (typeof o !== 'object') { out.push({ label: prefix || 'Value', value: String(o) }); return out; }
  for (const [k, v] of Object.entries(o)) {
    if (/^(raw|debug|inputs)$/.test(k)) continue;
    if (v == null) continue;
    if (typeof v === 'object') { if (depth < 1 && !Array.isArray(v)) flat(v, itemLabel(k), depth + 1, out); continue; }
    out.push({ label: prefix ? `${prefix}: ${itemLabel(k)}` : itemLabel(k), value: fin(v) ? fmtNumber(v) : String(v) });
    if (out.length >= 12) break;
  }
  return out;
}
export function signalLines(pub: any): { consensus: SignalLine[]; risk: SignalLine[] } {
  return { consensus: flat(pub?.signals?.agentConsensus), risk: flat(pub?.signals?.risk) };
}

// ---------------------------------------------------------------- populate (update modules from official statements)
export const POPULATE_MODULES: { id: string; label: string; what: string }[] = [
  { id: 'risk', label: 'Financial Health', what: 'Balance-sheet and income-statement figures from the annual statements.' },
  { id: 'kpi', label: 'KPI', what: 'Revenue and costs, only where the statement discloses them.' },
  { id: 'cashflow', label: 'Cash Flow', what: 'Annual cash-flow rows from the cash-flow statement.' },
];
export const NEVER_FILLED_TEXT = 'Customer acquisition cost, retention, churn, marketing performance, pricing, customer journey, customer feedback and your KPI register are internal figures. Companies do not disclose them in official statements, so BIAP never fills them from public data and never estimates them. Enter them yourself or import them.';
export const POPULATE_NOTE = 'Official figures are copied into your modules and labelled "Official". Your own (internal) data is never overwritten unless you switch on "Replace" for that module.';
export function populateBody(modules: string[], replace: Record<string, boolean>): { modules: string[]; replace: string[] } {
  const ok = POPULATE_MODULES.map((m) => m.id);
  const mods = modules.filter((m) => ok.includes(m));
  return { modules: mods, replace: mods.filter((m) => replace[m]) };
}
export function populateBlockers(modules: string[]): string[] { return modules.some((m) => POPULATE_MODULES.some((x) => x.id === m)) ? [] : ['Choose at least one module.']; }
/** Wording of the confirm dialog: names every module and says explicitly which ones are replaced. */
export function populateConfirmText(modules: string[], replace: Record<string, boolean>): string {
  const name = (id: string) => POPULATE_MODULES.find((m) => m.id === id)?.label || id;
  const rep = modules.filter((m) => replace[m]).map(name);
  const keep = modules.filter((m) => !replace[m]).map(name);
  return `Copy official annual figures into: ${modules.map(name).join(', ')}.\n${rep.length ? `REPLACE existing data in: ${rep.join(', ')} (you agreed).\n` : ''}${keep.length ? `Existing internal data in ${keep.join(', ')} is kept; those modules are skipped if they already hold your data.\n` : ''}${NEVER_FILLED_TEXT}`;
}
export function populateResultLines(r: any): { done: string[]; skipped: string[] } {
  const done = (Array.isArray(r?.populated) ? r.populated : []).map((p: any) => {
    const range = typeof p?.range === 'string' ? p.range : typeof p?.periodRange === 'string' ? p.periodRange : p?.from && p?.to ? `${p.from} to ${p.to}` : '';
    return `${String(p?.module || '')}: ${fin(p?.rows) ? p.rows : '?'} row(s)${range ? `, ${range}` : ''}`;
  });
  const skipped = (Array.isArray(r?.skipped) ? r.skipped : []).map((p: any) => `${String(p?.module || '')}: ${String(p?.reason || 'skipped')}`);
  return { done, skipped };
}

// ---------------------------------------------------------------- refresh
export const AUTO_REFRESH: { id: 'off' | 'daily' | 'weekly'; label: string }[] = [{ id: 'off', label: 'Off' }, { id: 'daily', label: 'Daily' }, { id: 'weekly', label: 'Weekly' }];
export const AUTO_REFRESH_NOTE = 'When on, data older than the interval is refreshed the next time you open this company. There is no background service.';
export function refreshSummary(r: any): string[] {
  const out: string[] = [];
  const s = r?.statements; const m = r?.market;
  if (s) out.push(`Statements: ${fin(s.annual) ? s.annual : 0} annual, ${fin(s.quarterly) ? s.quarterly : 0} quarterly.`);
  if (m && typeof m === 'object') out.push(`Market data: ${m.updated === false ? 'not updated' : 'updated'}${m.asOf ? ` (as of ${fmtDate(m.asOf)})` : ''}.`);
  for (const u of Array.isArray(r?.unavailable) ? r.unavailable : []) out.push(`Not available: ${String(u?.item || '?')} – ${String(u?.reason || 'reason not given')}`);
  if (r?.retrievedAt) out.push(`Retrieved ${fmtDate(r.retrievedAt)}.`);
  return out;
}
export function lastRetrieved(pub: any): string {
  const dates: string[] = [];
  for (const k of ['annual', 'quarterly']) for (const s of pub?.statements?.[k] || []) if (typeof s?.retrievedAt === 'string') dates.push(s.retrievedAt);
  for (const k of ['price', 'marketCap']) if (typeof pub?.market?.[k]?.retrievedAt === 'string') dates.push(pub.market[k].retrievedAt);
  return dates.sort().pop() || '';
}
/** The compact numbers for the dashboard card. */
export function listedCardLines(pub: any): { label: string; value: string }[] {
  const m = pub?.market || {}; const c = statementCounts(pub);
  const last = lastRetrieved(pub);
  return [
    { label: 'Price', value: fin(m.price?.value) ? `${fmtNumber(m.price.value)} ${m.price.currency || ''}`.trim() : NOT_AVAILABLE },
    { label: 'Market capitalisation', value: fin(m.marketCap?.value) ? fmtMoney(m.marketCap.value, m.marketCap.currency) : NOT_AVAILABLE },
    { label: 'Official statements', value: `${c.annual} annual · ${c.quarterly} quarterly` },
    { label: 'Last retrieved', value: last ? fmtDate(last) : 'Never' },
  ];
}
export function listingLine(l: { name?: string; ticker?: string; exchange?: string; country?: string; isin?: string; currency?: string } | null | undefined): string {
  return l && l.ticker ? [l.name, l.ticker, l.exchange, l.country, l.isin, l.currency].filter(Boolean).join(' · ') : 'Not linked to a listing yet.';
}
