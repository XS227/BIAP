// PDF report for a listed company: the same lines the stock screen shows, in the same words, so the report can never say more than the app.
// Pure (no React, no expo) so node can test it. Nothing here computes or estimates a value.
import type { ChartSpec } from './smb-charts-data.ts';
import { breakdownLines, freshnessLines, governanceLines, metricsAuditLines, peerTableLines, ttmLines, type MarketViews } from './markets-views.ts';
import type { PriceChartModel } from './markets-charts-data.ts';

export type ReportSection = { title: string; rows: { label: string; value: string }[] };
type Interim = Parameters<typeof ttmLines>[0];
type Stored = Parameters<typeof freshnessLines>[1];

const lines = (title: string, items: string[]): ReportSection | null => (items.length ? { title, rows: items.map((label) => ({ label, value: '' })) } : null);

export function stockReportSections(a: { decisionRows: ReadonlyArray<ReadonlyArray<string>>; views?: MarketViews; stored?: Stored; interim?: Interim; hasInvestmentRanking: boolean; warnings?: string[] }): ReportSection[] {
  const out: Array<ReportSection | null> = [
    lines('Warnings and data age', [...(a.warnings || []), ...freshnessLines(a.views, a.stored)]),
    a.decisionRows.length ? { title: 'Decision', rows: a.decisionRows.map((r) => ({ label: r[0] ?? '', value: r[1] ?? '' })) } : null,
    lines('How the score is built', breakdownLines(a.views)),
    lines('Peer comparison', peerTableLines(a.views)),
    lines('How each ratio is calculated', metricsAuditLines(a.views)),
    lines('Latest quarter and trailing twelve months (unaudited)', a.interim ? ttmLines(a.interim) : []),
    lines('Agent 8 governance', governanceLines(a.views, a.hasInvestmentRanking)),
  ];
  return out.filter((s): s is ReportSection => s !== null);
}

/** The stored daily closes as a line chart. No chart when the history is unavailable; a stale end stays in the note. */
export function stockReportCharts(model: PriceChartModel | null): ChartSpec[] {
  if (!model) return [];
  const note = [model.stale ? `Stale: the last stored close is ${model.last.date}.` : '', `Source: ${model.source}.`, ...model.notes].filter(Boolean).join(' ');
  return [{ kind: 'line', id: 'price-history', title: `Daily close${model.currency ? ` (${model.currency})` : ''}, ${model.first.date} to ${model.last.date}`, unit: 'num',
    labels: model.columns.map((c) => c.date), series: [{ name: 'Close', color: '#2563eb', values: model.columns.map((c) => c.close) }], note }];
}
