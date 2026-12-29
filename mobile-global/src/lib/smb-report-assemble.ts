import { formatMetric, readableList, toSections } from './smb-format.ts';
import { managementChartsV2 } from './smb-charts-v2.ts';
import type { Insight } from './smb-charts-data.ts';
import type { ReportInput, ReportKind, ReportModule } from './smb-report-v2.ts';

type Any = Record<string, any>;
const zoneText = (z: unknown) => (z === 'safe' ? 'safe zone: a screening signal, not a guarantee' : z === 'distress' ? 'distress zone' : z === 'grey' || z === 'gray' ? 'grey zone' : String(z ?? ''));
/** Tables for the PDF: the same figures the Results screen shows. */
export function reportSections(result: Any | null, currency: string) {
  if (!result || result.available === false) return [];
  if (result.module === 'risk') return (result.years || []).map((y: any) => ({ title: `${y.period} · ${y.currency}`, rows: [{ label: 'Altman Z″ (screening signal)', value: y.altman?.available ? `${formatMetric(y.altman.value, '')} (${zoneText(y.altman.zone)})` : `N/A${y.altman?.missing?.length ? ` (needs: ${readableList(y.altman.missing)})` : ''}` },
    ...(y.ratios || []).map((r: any) => ({ label: r.name?.en || r.id, value: r.available === false ? `N/A${r.missing?.length ? ` (needs: ${readableList(r.missing)})` : ''}` : formatMetric(r.value, r.unit) }))] }));
  return toSections(result, currency);
}
const EMPTY = (id: string): Insight => ({ module: id, available: false, reason: 'No saved data for this module.', sample: false, currency: null, period: null, source: '', executiveSummary: '', keyFindings: [], positive: [], risks: [], periodComparison: { available: false, rows: [] }, actions: [], missingInformation: [], improve: [], limits: [] });

/** Pure: builds the report input from already-loaded server objects (so tests and the PDF use exactly what the screens use). */
export function assembleReportInput(a: { kind: ReportKind; selected?: string[]; notice: string; generated: string; specModules: { id: string; title: string }[]; insights: Record<string, Insight>; profile: Any; advisor?: Any | null; forecast?: Any | null; listed?: Any | null; compute: Record<string, Any>; datasets: Record<string, Any[]> }): ReportInput {
  const p = a.profile || {};
  const type = p.companyType === 'listed' || p.companyType === 'private' ? p.companyType : 'smb';
  const mods: ReportModule[] = [];
  for (const m of a.specModules) {
    if (a.kind === 'detailed' && a.selected && !a.selected.includes(m.id)) continue;
    const ins = a.insights[m.id] || null;
    const rm: ReportModule = { id: m.id, title: m.title, insight: ins || EMPTY(m.id) };
    const res = a.compute[m.id];
    if (ins?.available && res) {
      const rows = a.datasets[m.id] || []; const cur = String(rows.find((r) => r.currency)?.currency || ins.currency || p.currency || '');
      rm.sections = reportSections(res, cur); rm.charts = managementChartsV2(m.id, res, rows, { insight: ins }, cur || undefined); rm.currency = cur || undefined;
      if (m.id === 'risk' && res.financialIntelligence) rm.financialIntelligence = res.financialIntelligence;
    }
    mods.push(rm);
  }
  const avail = mods.filter((m) => m.insight?.available);
  return { kind: a.kind, generated: a.generated, notice: a.notice, sample: avail.some((m) => m.insight?.sample), currency: p.currency || avail.find((m) => m.insight?.currency)?.insight?.currency || undefined,
    company: { name: String(p.companyName || '').trim() || 'My Company', type, sector: p.sector || undefined, currency: p.currency || undefined, listing: type === 'listed' ? p.listing || null : null },
    modules: mods, selected: a.kind === 'detailed' ? a.selected : undefined, advisor: a.advisor && a.advisor.available === false ? null : a.advisor || null, forecast: a.forecast || null, listed: a.listed || null };
}
