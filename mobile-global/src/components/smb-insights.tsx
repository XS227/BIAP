import { readableField } from '@/lib/smb-format';
import { useState } from 'react';
import { Pressable, View } from 'react-native';
import { router } from 'expo-router';
import { Brand } from '@/constants/theme';
import { SmbButton, SmbCard, SmbGrid, SmbRow, SmbText } from '@/components/smb-ui';
import { directionColor, directionWord, formatValue, unitOf, type Insight, type InsightEvidence, type InsightRow } from '@/lib/smb-charts-data';

const SEV: Record<string, string> = { high: '#dc2626', medium: '#d97706', low: '#0ea5e9' };
const BASIS: Record<string, string> = { calculated: 'Calculated', estimated: 'Estimate' };

const evidenceText = (e: InsightEvidence, cur?: string) => `${e.metric}: ${typeof e.value === 'number' ? formatValue(e.value, unitOf(e.unit), cur) : e.value ?? '—'}`;
export const rowValue = (v: number | null, r: InsightRow, cur?: string) => (v === null || v === undefined ? '—' : formatValue(v, unitOf(r.unit), cur));

/** Management Intelligence: the eight interpretation sections of one module, from GET /insights/{module}. Rule based and deterministic; nothing here is invented. */
export function SmbInsights({ insight, title }: { insight: Insight | null; title?: string }) {
  const [open, setOpen] = useState<Record<string, boolean>>({ summary: true, findings: true, positive: true, risks: true, compare: true, actions: true, missing: false, improve: false });
  const tog = (k: string) => setOpen((o) => ({ ...o, [k]: !o[k] }));
  if (!insight) return null;
  const cur = insight.currency || undefined;
  if (!insight.available) return <SmbCard tone={Brand.warning}><SmbText bold>Management interpretation{title ? `: ${title}` : ''}</SmbText><SmbText small>{insight.reason || 'Not enough saved data for an interpretation of this module.'}</SmbText>
    <SmbText small secondary>Nothing is estimated: without data there is no interpretation.</SmbText></SmbCard>;
  const head = (k: string, label: string, n?: number) => <Pressable accessibilityRole="button" onPress={() => tog(k)}><SmbText bold>{open[k] ? '▾' : '▸'} {label}{n !== undefined ? ` (${n})` : ''}</SmbText></Pressable>;
  return <View style={{ gap: 10 }}>
    <SmbText bold>Management interpretation{title ? `: ${title}` : ''}</SmbText>
    {insight.sample ? <SmbCard tone="#7c3aed"><SmbText bold color="#7c3aed">SAMPLE DATA</SmbText><SmbText small>This interpretation reads fictional example figures, not your company.</SmbText></SmbCard> : null}
    <SmbCard>{head('summary', 'Executive Summary')}{open.summary ? <>
      <SmbText>{insight.executiveSummary}</SmbText>
      <SmbText small secondary>{[insight.period?.label ? `Period: ${insight.period.label}` : '', cur ? `Currency: ${cur}` : '', insight.source ? `Source: ${insight.source}` : ''].filter(Boolean).join(' · ')}</SmbText></> : null}</SmbCard>
    <SmbGrid>{[
      <SmbCard key="f">{head('findings', 'Key Findings', insight.keyFindings.length)}{open.findings ? (insight.keyFindings.length ? insight.keyFindings.map((f, i) => <SmbText key={i} small>• {f.text} <SmbText small secondary>[{BASIS[f.basis] || f.basis}]</SmbText></SmbText>) : <SmbText small secondary>No findings from the saved data.</SmbText>) : null}</SmbCard>,
      <SmbCard key="p" tone={insight.positive.length ? DIR_GREEN : undefined}>{head('positive', 'Positive Indicators', insight.positive.length)}{open.positive ? (insight.positive.length ? insight.positive.map((f, i) => <View key={i}><SmbText small>• {f.text}</SmbText>{(f.evidence || []).map((e, k) => <SmbText key={k} small secondary>   {evidenceText(e, cur)}</SmbText>)}</View>) : <SmbText small secondary>None found by the rules in the saved data.</SmbText>) : null}</SmbCard>,
      <SmbCard key="r">{head('risks', 'Risk Indicators', insight.risks.length)}{open.risks ? (insight.risks.length ? insight.risks.map((f, i) => <View key={i}><SmbText small color={SEV[f.severity]} bold>{f.severity.toUpperCase()}</SmbText><SmbText small>{f.text}</SmbText>{(f.evidence || []).map((e, k) => <SmbText key={k} small secondary>   {evidenceText(e, cur)}</SmbText>)}</View>) : <SmbText small secondary>No risk flagged by the rules. This is not a guarantee: the rules only see what you entered.</SmbText>) : null}</SmbCard>,
    ]}</SmbGrid>
    <SmbCard>{head('compare', 'Period Comparison')}{open.compare ? (insight.periodComparison?.available && insight.periodComparison.rows.length ? <>
      {insight.periodComparison.rows.map((r, i) => <View key={i}>
        <SmbRow label={`${r.label}: ${rowValue(r.previous, r, cur)} → ${rowValue(r.current, r, cur)}`} value={`${r.changePct === null || r.changePct === undefined ? '—' : `${r.changePct > 0 ? '+' : ''}${formatValue(r.changePct, 'pct')}`} · ${directionWord(r.direction)}`} color={directionColor(r.direction)} />
      </View>)}
      <SmbText small secondary>Colour = better / worse for the business (a rise in costs, churn, CAC or debt is worse), not up / down. Grey = neutral or unknown.</SmbText></>
      : <SmbText small secondary>{insight.periodComparison?.reason || 'At least two periods of saved data are needed to compare.'}</SmbText>) : null}</SmbCard>
    <SmbCard>{head('actions', 'Recommended Actions', insight.actions.length)}{open.actions ? (insight.actions.length ? (['short', 'long'] as const).map((h) => { const a = insight.actions.filter((x) => x.horizon === h); return a.length ? <View key={h}><SmbText small bold>{h === 'short' ? 'Short term' : 'Longer term'}</SmbText>{a.map((x, i) => <SmbText key={i} small>{x.priority}. {x.text}</SmbText>)}</View> : null; })
      : <SmbText small secondary>No action is suggested by the rules for these data.</SmbText>) : null}
      {open.actions ? <SmbText small secondary>Options to weigh, not instructions.</SmbText> : null}</SmbCard>
    <SmbCard>{head('missing', 'Missing Information', insight.missingInformation.length)}{open.missing ? (insight.missingInformation.length ? insight.missingInformation.map((m, i) => <SmbText key={i} small>• {readableField(m.field)}: needed for {m.neededFor}</SmbText>) : <SmbText small secondary>Nothing required is missing.</SmbText>) : null}</SmbCard>
    <SmbCard>{head('improve', 'Improve Analysis', insight.improve.length)}{open.improve ? <>
      <SmbText small secondary>Optional details that would add more results. Nothing is estimated: a result that lacks its inputs stays empty.</SmbText>
      {insight.improve.map((m, i) => <SmbText key={i} small>• {readableField(m.field)}: unlocks {m.unlocks}</SmbText>)}
      <SmbButton label="Enter more data" onPress={() => router.push('/smb-data' as never)} /></> : null}</SmbCard>
    {(insight.limits || []).length ? <SmbText small secondary>Limits: {insight.limits.join(' ')}</SmbText> : null}
  </View>;
}
const DIR_GREEN = '#16a34a';
