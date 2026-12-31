import { formatValue, unitOf, type Insight, type InsightRow } from './smb-charts-data.ts';
import { changeLabel, contextualDirections, efficiencyStatement, type ContextRow } from './smb-semantics.ts';

/** Insights v2 (0.3.36) parsed defensively into one view model used by the screen AND the PDF, so both show the same text and figures.
 *  A missing or malformed key just omits its section: nothing here prints "undefined", "NaN" or an invented value. Old (0.3.35) keys are read as a fallback. */
export type EvidenceLine = string;
export type Item = { text: string; detail?: string; severity?: 'high' | 'medium' | 'low'; basis?: string; evidence: EvidenceLine[]; horizon?: string; kpi?: string; direction?: string; limitations?: string };
export type Quality = { level: string | null; confidence: string | null; factors: string[]; completeness: string | null; source: string | null; support: string | null };
/** Three separate labels (never one blended "confidence"): how much was entered, where it came from, and how much the calculations can support. */
export function qualityDimensions(q: Quality | null | undefined): string {
  if (!q) return '';
  return [q.completeness ? `Input completeness: ${q.completeness}` : '', q.source ? `Source reliability: ${q.source}` : '', q.support ? `Analytical support: ${q.support}` : ''].filter(Boolean).join(' · ');
}
export type InsightView = {
  /** Server section status: populated | none_found | not_enough_data | none_triggered | none_suggested | none. "Nothing found" is only said when the rules could assess; otherwise "not enough data". */
  status: Record<string, string>;
  module: string; available: boolean; reason: string; sample: boolean; currency?: string; periodLabel: string; source: string; executiveSummary: string;
  keyFindings: Item[]; positive: Item[]; risks: Item[]; early: Item[]; possible: Item[];
  comparison: { available: boolean; reason: string; rows: ContextRow[]; statement: string | null; previousLabel?: string; currentLabel?: string };
  actions: Item[]; missing: Item[]; improve: Item[]; quality: Quality | null; limitations: string[]; hasV2: boolean;
  /** Server section states (populated | none_found | not_enough_data | none_triggered ...) and how many early-warning rules could run. Older servers: empty. */
  riskStatus: string; earlyStatus: string; ruleCoverage: { rules: number; checked: number; triggered: number; notEnoughData: number } | null;
};
type Any = Record<string, any>;
const str = (v: unknown): string => (typeof v === 'string' ? v.trim() : typeof v === 'number' && Number.isFinite(v) ? String(v) : '');
const arr = (v: unknown): unknown[] => (Array.isArray(v) ? v : []);
const sev = (v: unknown): Item['severity'] | undefined => { const s = String(v ?? '').toLowerCase(); return s === 'high' || s === 'critical' ? 'high' : s === 'medium' || s === 'moderate' ? 'medium' : s === 'low' || s === 'info' ? 'low' : undefined; };

export function evidenceLine(e: unknown, currency?: string): string {
  if (typeof e === 'string') return e.trim();
  if (!e || typeof e !== 'object') return '';
  const x = e as Any; const metric = str(x.metric) || str(x.name) || str(x.label); const v = x.value;
  let val = '';
  if (typeof v === 'number' && Number.isFinite(v)) { const u = unitOf(str(x.unit)); const known = /^(pct|%|percent|x|×|money)$/i.test(str(x.unit)) || /^[A-Z]{3}$/.test(str(x.unit)); val = formatValue(v, u, currency || (/^[A-Z]{3}$/.test(str(x.unit)) ? str(x.unit) : undefined)); if (!known && str(x.unit)) val += ` ${str(x.unit)}`; }
  else if (typeof v === 'string') val = v.trim();
  if (!metric && !val) return '';
  const tail = [str(x.period), str(x.basis), str(x.origin)].filter(Boolean).join(', ');
  return `${metric}${metric && val ? ': ' : ''}${val}${tail ? ` (${tail})` : ''}${str(x.calculation) ? `; ${str(x.calculation)}` : ''}`;
}
export function itemOf(x: unknown, currency?: string): Item | null {
  if (typeof x === 'string') return x.trim() ? { text: x.trim(), evidence: [] } : null;
  if (!x || typeof x !== 'object') return null;
  const o = x as Any;
  const text = str(o.text) || str(o.title) || str(o.action) || str(o.message) || str(o.finding) || str(o.statement) || str(o.explanation);
  if (!text) return null;
  const detail = str(o.detail) || str(o.rationale) || str(o.because) || (str(o.title) && str(o.text) ? str(o.text) : '');
  return { text, detail: detail && detail !== text ? detail : undefined, severity: sev(o.severity ?? o.level), basis: str(o.basis) || undefined,
    evidence: arr(o.evidence).map((e) => evidenceLine(e, currency)).filter(Boolean), horizon: str(o.horizon) || undefined, kpi: str(o.kpi) || undefined, direction: str(o.expectedDirection) || undefined, limitations: str(o.limitations) || undefined };
}
const items = (v: unknown, cur?: string) => arr(v).map((x) => itemOf(x, cur)).filter((x): x is Item => x !== null);

export function insightView(raw: Insight | Any | null | undefined): InsightView | null {
  if (!raw || typeof raw !== 'object') return null;
  const r = raw as Any; const cur = str(r.currency) || undefined;
  const pcRaw = (r.periodComparison || {}) as Any;
  const rows = contextualDirections(arr(pcRaw.rows).filter((x): x is InsightRow => Boolean(x) && typeof x === 'object' && typeof (x as Any).label === 'string'));
  const v2 = ['positiveIndicators', 'riskIndicators', 'earlyWarnings', 'possibleExplanations', 'recommendedActions', 'dataQuality', 'limitations'].some((k) => r[k] !== undefined);
  const dq = r.dataQuality && typeof r.dataQuality === 'object' ? (r.dataQuality as Any) : null;
  const possible = items(r.possibleExplanations ?? (Array.isArray(r.possible) ? r.possible : undefined), cur);
  const actions = items(r.recommendedActions ?? r.actions, cur);
  const missing = arr(r.missingInformation).map((m): Item | null => { if (m && typeof m === 'object' && str((m as Any).field)) { const o = m as Any; return { text: str(o.field).replace(/_/g, ' '), detail: str(o.neededFor) || str(o.why) || str(o.reason) || undefined, evidence: [] }; } return itemOf(m, cur); }).filter((x): x is Item => x !== null);
  return {
    module: str(r.module), available: r.available === true, reason: str(r.reason), sample: Boolean(r.sample), currency: cur,
    periodLabel: str((r.period as Any | null)?.label) || (str((r.period as Any | null)?.from) && str((r.period as Any | null)?.to) ? `${str((r.period as Any).from)} to ${str((r.period as Any).to)}` : ''), source: str(r.source),
    status: Object.fromEntries(Object.entries((r.sectionStatus && typeof r.sectionStatus === 'object' ? r.sectionStatus : {}) as Record<string, unknown>).map(([k, v]) => [k, str(v)])),
    executiveSummary: str(r.executiveSummary) || str(r.headline),
    keyFindings: items(r.keyFindings, cur), positive: items(r.positiveIndicators ?? r.positive, cur), risks: items(r.riskIndicators ?? r.risks, cur), early: items(r.earlyWarnings, cur), possible,
    comparison: { available: pcRaw.available === true && rows.length > 0, reason: str(pcRaw.reason), rows, statement: efficiencyStatement(rows), previousLabel: str(pcRaw.previousLabel) || undefined, currentLabel: str(pcRaw.currentLabel) || undefined },
    actions, missing,
    improve: arr(r.improve).map((m): Item | null => (m && typeof m === 'object' && str((m as Any).field) ? { text: str((m as Any).field).replace(/_/g, ' '), detail: str((m as Any).unlocks) || undefined, evidence: [] } : itemOf(m, cur))).filter((x): x is Item => x !== null),
    quality: dq ? { level: str(dq.level) || null, confidence: str(dq.confidence) || null, completeness: str(dq.dimensions?.inputCompleteness?.label) || null, source: str(dq.dimensions?.sourceReliability?.label) || null, support: str(dq.dimensions?.analyticalSupport?.label) || null, factors: arr(dq.factors).map((f) => (typeof f === 'string' ? f.trim() : itemOf(f, cur)?.text || '')).filter(Boolean) } : null,
    limitations: arr(r.limitations ?? r.limits).map((x) => (typeof x === 'string' ? x.trim() : itemOf(x, cur)?.text || '')).filter(Boolean), hasV2: v2,
    riskStatus: str((r.sectionStatus as Any | undefined)?.riskIndicators), earlyStatus: str((r.sectionStatus as Any | undefined)?.earlyWarnings),
    ruleCoverage: r.ruleCoverage && typeof r.ruleCoverage === 'object' ? { rules: Number(r.ruleCoverage.rules) || 0, checked: Number(r.ruleCoverage.checked) || 0, triggered: Number(r.ruleCoverage.triggered) || 0, notEnoughData: Number(r.ruleCoverage.notEnoughData) || 0 } : null,
  };
}
/** Number of sections of the eleven that have content (used by tests and the "nothing to show" state). */
export function sectionCounts(v: InsightView): Record<string, number> {
  return { summary: v.executiveSummary ? 1 : 0, findings: v.keyFindings.length, positive: v.positive.length, risks: v.risks.length, early: v.early.length, possible: v.possible.length, comparison: v.comparison.rows.length,
    actions: v.actions.length, missing: v.missing.length, quality: v.quality ? 1 : 0, limitations: v.limitations.length };
}
export const POSSIBLE_LABEL = 'Possible explanation – not confirmed';
export const CONFIRMED_LABEL = 'Confirmed calculation';

export const rowValue = (v: number | null, r: InsightRow, cur?: string) => (v === null || v === undefined ? '—' : formatValue(v, unitOf(r.unit), cur));
/** Change text of one comparison row: rates (shares in %) in percentage points ("pp"), everything else in relative %. Screen and PDF both use this. */
export const rowChange = (r: InsightRow): string => { const c = changeLabel(r.unit, r.previous, r.current); return c.kind === 'none' ? (r.changePct === null || r.changePct === undefined ? '—' : `${r.changePct > 0 ? '+' : ''}${formatValue(r.changePct, 'pct')}`) : c.text; };

/** Empty-state text of the Risk card. "No risk found" is only said when rules actually ran; otherwise it is insufficient data, never a green all-clear. */
export function riskEmptyText(v: Pick<InsightView, 'risks' | 'riskStatus' | 'ruleCoverage' | 'missing'>): { text: string; level: 'none' | 'insufficient' } {
  if (v.risks.length) return { text: '', level: 'none' };
  const c = v.ruleCoverage;
  if (v.riskStatus === 'not_enough_data' || (c && c.rules > 0 && c.checked === 0)) {
    const need = v.missing.length ? ` Missing: ${v.missing.slice(0, 3).map((m) => m.text).join('; ')}.` : '';
    return { text: `Not enough data to judge risk yet: none of the ${c?.rules ?? ''} risk rules could run on what is saved. This is not a clean result.${need}`.replace('  ', ' '), level: 'insufficient' };
  }
  const checked = c && c.rules > 0 ? ` ${c.checked} of ${c.rules} rules could run and none triggered${c.notEnoughData ? `; ${c.notEnoughData} lacked data` : ''}.` : '';
  return { text: `No risk flagged by the rules.${checked} This is not a guarantee: the rules only see what you entered.`, level: 'none' };
}
export function earlyEmptyText(v: Pick<InsightView, 'early' | 'earlyStatus' | 'ruleCoverage'>): string {
  if (v.early.length) return '';
  if (v.earlyStatus === 'not_enough_data') return 'Not enough periods or fields to check early-warning rules yet. This is not a clean result.';
  return 'No early warning signal found in the saved data.';
}
