import { useState } from 'react';
import { Pressable, View } from 'react-native';
import { router } from 'expo-router';
import { Brand } from '@/constants/theme';
import { SmbButton, SmbCard, SmbGrid, SmbRow, SmbText } from '@/components/smb-ui';
import { directionColor, directionWord, type Insight } from '@/lib/smb-charts-data';
import { CONFIRMED_LABEL, POSSIBLE_LABEL, insightView, rowChange, rowValue, type Item } from '@/lib/smb-insights-model';
export { rowChange, rowValue };

const SEV: Record<string, string> = { high: '#dc2626', medium: '#d97706', low: '#0ea5e9' };
const BASIS: Record<string, string> = { calculated: 'Calculated', estimated: 'Estimate', assumption: 'Assumption', official: 'Official', market: 'Market' };
const GREEN = '#16a34a', VIOLET = '#7c3aed';

const Bullets = ({ items, color }: { items: Item[]; color?: string }) => <>{items.map((f, i) => <View key={i} style={{ gap: 1 }}>
  <SmbText small color={color}>• {f.severity ? <SmbText small bold color={SEV[f.severity]}>{f.severity.toUpperCase()} </SmbText> : null}{f.text}{f.basis ? <SmbText small secondary> [{BASIS[f.basis] || f.basis}]</SmbText> : null}</SmbText>
  {f.detail ? <SmbText small secondary>   {f.detail}</SmbText> : null}
  {f.evidence.map((e, k) => <SmbText key={k} small secondary>   {e}</SmbText>)}
  {f.kpi ? <SmbText small secondary>   KPI to watch: {f.kpi}{f.direction ? ` (expected: ${f.direction})` : ''}</SmbText> : null}
  {f.limitations ? <SmbText small secondary>   Limitation: {f.limitations}</SmbText> : null}
</View>)}</>;

/** Management Intelligence: the eleven interpretation sections of one module (insights v2), parsed defensively by smb-insights-model. Confirmed calculations and possible explanations are visibly separate. Rule based; nothing here is invented. */
const NOT_ENOUGH = 'Not enough data to assess this yet (for example only one period or too few fields are saved). This is not the same as "no risk found": add more periods or fields.';

export function SmbInsights({ insight, title }: { insight: Insight | null; title?: string }) {
  const [open, setOpen] = useState<Record<string, boolean>>({ summary: true, findings: true, positive: true, risks: true, early: true, possible: true, compare: true, actions: true, missing: false, quality: true, limits: false });
  const tog = (k: string) => setOpen((o) => ({ ...o, [k]: !o[k] }));
  const v = insightView(insight);
  if (!insight || !v) return null;
  const cur = v.currency;
  if (!v.available) return <SmbCard tone={Brand.warning}><SmbText bold>Management interpretation{title ? `: ${title}` : ''}</SmbText><SmbText small>{v.reason || 'Not enough saved data for an interpretation of this module.'}</SmbText>
    <SmbText small secondary>Nothing is estimated: without data there is no interpretation.</SmbText></SmbCard>;
  const head = (k: string, label: string, n?: number) => <Pressable accessibilityRole="button" onPress={() => tog(k)}><SmbText bold>{open[k] ? '▾' : '▸'} {label}{n !== undefined ? ` (${n})` : ''}</SmbText></Pressable>;
  const badge = (text: string, color: string) => <SmbText small bold color={color}>{text}</SmbText>;
  const none = (t: string) => <SmbText small secondary>{t}</SmbText>;
  return <View style={{ gap: 10 }}>
    <SmbText bold>Management interpretation{title ? `: ${title}` : ''}</SmbText>
    {v.sample ? <SmbCard tone={VIOLET}><SmbText bold color={VIOLET}>SAMPLE DATA</SmbText><SmbText small>This interpretation reads fictional example figures, not your company.</SmbText></SmbCard> : null}
    <SmbCard>{head('summary', '1. Executive Summary')}{open.summary ? <>
      {v.executiveSummary ? <SmbText>{v.executiveSummary}</SmbText> : none('No summary is available for these data.')}
      <SmbText small secondary>{[v.periodLabel ? `Period: ${v.periodLabel}` : '', cur ? `Currency: ${cur}` : '', v.source ? `Source: ${v.source}` : ''].filter(Boolean).join(' · ')}</SmbText></> : null}</SmbCard>
    <SmbGrid>{[
      <SmbCard key="f" tone={GREEN}>{badge(CONFIRMED_LABEL, GREEN)}{head('findings', '2. Key Findings', v.keyFindings.length)}{open.findings ? (v.keyFindings.length ? <Bullets items={v.keyFindings} /> : none('No findings from the saved data.')) : null}</SmbCard>,
      <SmbCard key="p" tone={GREEN}>{badge(CONFIRMED_LABEL, GREEN)}{head('positive', '3. Positive Indicators', v.positive.length)}{open.positive ? (v.positive.length ? <Bullets items={v.positive} /> : none(v.status.positiveIndicators === 'not_enough_data' ? NOT_ENOUGH : 'None found by the rules in the saved data.')) : null}</SmbCard>,
      <SmbCard key="r" tone={v.risks.length ? SEV.medium : undefined}>{badge(CONFIRMED_LABEL, GREEN)}{head('risks', '4. Risk Indicators', v.risks.length)}{open.risks ? (v.risks.length ? <Bullets items={v.risks} /> : none(v.status.riskIndicators === 'not_enough_data' ? NOT_ENOUGH : 'No risk flagged by the rules. This is not a guarantee: the rules only see what you entered.')) : null}</SmbCard>,
      <SmbCard key="e">{badge(CONFIRMED_LABEL, GREEN)}{head('early', '5. Early Warning Signals', v.early.length)}{open.early ? (v.early.length ? <Bullets items={v.early} /> : none(v.status.earlyWarnings === 'not_enough_data' ? NOT_ENOUGH : 'No early warning signal found in the saved data.')) : null}</SmbCard>,
    ]}</SmbGrid>
    <SmbCard tone={VIOLET}>{badge(POSSIBLE_LABEL, VIOLET)}{head('possible', '6. Possible Explanations', v.possible.length)}{open.possible ? (v.possible.length ? <>
      <Bullets items={v.possible} color={undefined} />
      <SmbText small secondary>These are hypotheses to check, not findings. A pattern in the numbers does not show its cause (correlation is not causation).</SmbText></> : none('No possible explanation is offered for these data.')) : null}</SmbCard>
    <SmbCard tone={GREEN}>{badge(CONFIRMED_LABEL, GREEN)}{head('compare', '7. Period Comparison')}{open.compare ? (v.comparison.available ? <>
      {v.comparison.statement ? <SmbText small>{v.comparison.statement}</SmbText> : null}
      {v.comparison.rows.map((r, i) => <View key={i}>
        <SmbRow label={`${r.label}: ${rowValue(r.previous, r, cur)} → ${rowValue(r.current, r, cur)}`} value={`${rowChange(r)} · ${directionWord(r.direction)}`} color={directionColor(r.direction)} />
        {r.note ? <SmbText small secondary>   {r.note}</SmbText> : null}
      </View>)}
      <SmbText small secondary>Colour = better / worse for the business, not up / down. Rates are compared in percentage points (pp), amounts in relative %. Grey = neutral or unknown.</SmbText></>
      : none(v.comparison.reason || 'At least two periods of saved data are needed to compare.')) : null}</SmbCard>
    <SmbCard>{head('actions', '8. Recommended Actions', v.actions.length)}{open.actions ? (v.actions.length ? <>
      {(['short', 'long'] as const).some((h) => v.actions.some((x) => x.horizon === h)) ? (['short', 'long'] as const).map((h) => { const a = v.actions.filter((x) => x.horizon === h); return a.length ? <View key={h}><SmbText small bold>{h === 'short' ? 'Short term' : 'Longer term'}</SmbText><Bullets items={a} /></View> : null; }) : null}
      <Bullets items={v.actions.filter((x) => x.horizon !== 'short' && x.horizon !== 'long')} />
      <SmbText small secondary>Options to weigh, not instructions.</SmbText></> : none('No action is suggested by the rules for these data.')) : null}</SmbCard>
    <SmbCard>{head('missing', '9. Missing Information', v.missing.length)}{open.missing ? (v.missing.length ? v.missing.map((m, i) => <SmbText key={i} small>• {m.text}{m.detail ? `: ${m.detail}` : ''}</SmbText>) : none('Nothing required is missing.')) : null}
      {open.missing && v.improve.length ? <><SmbText small bold>Improve analysis</SmbText>{v.improve.map((m, i) => <SmbText key={i} small>• {m.text}{m.detail ? `: unlocks ${m.detail}` : ''}</SmbText>)}
        <SmbButton label="Enter more data" onPress={() => router.push('/smb-data' as never)} /></> : null}</SmbCard>
    <SmbCard>{head('quality', '10. Data Quality and Confidence')}{open.quality ? (v.quality ? <>
      <SmbText small>Quality: <SmbText small bold>{v.quality.level || 'not stated'}</SmbText>{v.quality.confidence ? <SmbText small> · Confidence: <SmbText small bold>{v.quality.confidence}</SmbText></SmbText> : null}</SmbText>
      {v.quality.factors.map((f, i) => <SmbText key={i} small secondary>• {f}</SmbText>)}</> : none('No data-quality assessment was returned for this module.')) : null}</SmbCard>
    <SmbCard>{head('limits', '11. Analysis Limitations', v.limitations.length)}{open.limits ? (v.limitations.length ? v.limitations.map((l, i) => <SmbText key={i} small secondary>• {l}</SmbText>) : none('No module-specific limitation was returned. Results only reflect what was entered.')) : null}</SmbCard>
  </View>;
}
