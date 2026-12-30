/** Pure text helpers for the company analytics screen (SQL, EDA, anomaly, strategy). No network, no app imports. */
export const KINDS = ['sql', 'eda', 'anomaly', 'strategy'] as const;
export type AnalyticsKind = typeof KINDS[number];
export const KIND_TITLE: Record<AnalyticsKind, string> = { sql: 'Data Query (SQL)', eda: 'EDA Explorer', anomaly: 'Anomaly Detection', strategy: 'Strategy (SWOT)' };
export const KIND_INTRO: Record<AnalyticsKind, string> = {
  sql: 'Read-only queries over the figures you saved for this company. Write SELECT … FROM table [WHERE …] [ORDER BY …] [LIMIT n]. The text is run by BIAP itself, never by a database.',
  eda: 'Counts, missing values, ranges, averages and trends for every saved column, and how revenue, costs and customers move together.',
  anomaly: 'Looks for months that move unusually compared with the same company’s normal monthly movement. Needs at least 7 consecutive months.',
  strategy: 'Strengths, weaknesses, opportunities and threats read from your own saved figures by fixed rules. No outside data and no AI service.',
};

export const isKind = (v: unknown): v is AnalyticsKind => typeof v === 'string' && (KINDS as readonly string[]).includes(v);

/** One cell of a query result: missing stays visibly missing, never 0. */
export function cell(v: unknown): string {
  if (v === null || v === undefined || v === '') return '—';
  if (typeof v === 'number') return Number.isInteger(v) ? String(v) : v.toFixed(Math.abs(v) >= 100 ? 2 : 4).replace(/\.?0+$/, '');
  return String(v);
}
export const rowLine = (cols: string[], row: unknown[]) => cols.map((c, i) => `${c}: ${cell(row[i])}`).join('  ·  ');

export function colLine(c: Record<string, any>): string {
  if (c.type === 'text') return `${c.name}: ${c.n} filled, ${c.missing} missing, ${c.distinct} distinct`;
  if (c.type === 'period') return `${c.name}: ${c.first ?? '—'} to ${c.last ?? '—'} (${c.n} filled, ${c.missing} missing)`;
  if (!c.n) return `${c.name}: no values (${c.missing} missing)`;
  const trend = c.firstToLastPct === undefined ? '' : `, first→last ${c.firstToLastPct > 0 ? '+' : ''}${c.firstToLastPct}%`;
  return `${c.name}: n ${c.n}, min ${cell(c.min)}, median ${cell(c.median)}, mean ${cell(c.mean)}, max ${cell(c.max)}${trend}${c.missing ? `, ${c.missing} missing` : ''}`;
}
export function corrLine(p: Record<string, any>): string {
  return p.correlation === null || p.correlation === undefined ? `${p.a} ↔ ${p.b}: not computed (${p.n} periods with both values; at least 6 needed).` : `${p.a} ↔ ${p.b}: ${p.correlation} over ${p.n} periods. ${p.note}`;
}
export const anomalyLine = (a: Record<string, any>) => `${a.severity === 'high' ? 'High' : 'Medium'} · ${a.text}`;
export const SWOT_TITLE: Record<string, string> = { strengths: 'Strengths', weaknesses: 'Weaknesses', opportunities: 'Opportunities', threats: 'Threats' };
export const SWOT_EMPTY: Record<string, string> = {
  populated: '', none_found: 'Nothing found by the rules in the saved data (this is not a guarantee).', not_enough_data: 'Not enough saved data to judge this part.',
};
