import { useCallback, useState } from 'react';
import { TextInput, View } from 'react-native';
import { router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { Brand } from '@/constants/theme';
import { SmbBadge, SmbButton, SmbCard, SmbChip, SmbRow, SmbScreen, SmbText, smbStyles, useSmbColors, useSmbLang } from '@/components/smb-ui';
import { SmbCompanyBar } from '@/components/smb-company-bar';
import { useCompanies } from '@/lib/smb-company';
import { smbAnalyticsAnomalies, smbAnalyticsCatalog, smbAnalyticsEda, smbAnalyticsQuery, smbAnalyticsStrategy } from '@/lib/smb-api-v2';
import { KIND_INTRO, KIND_TITLE, SWOT_EMPTY, SWOT_TITLE, anomalyLine, cell, colLine, corrLine, isKind, rowLine } from '@/lib/smb-analytics-format';

/** SQL, EDA, anomaly detection and strategy for the ACTIVE My Company (no stock needed). Read only: nothing here changes the saved data. */
export default function SmbAnalyticsScreen() {
  const lang = useSmbLang();
  const colors = useSmbColors();
  const { kind: raw } = useLocalSearchParams<{ kind?: string }>();
  const kind = isKind(raw) ? raw : 'eda';
  const { active, version } = useCompanies();
  const [data, setData] = useState<Record<string, any> | null>(null);
  const [cat, setCat] = useState<Record<string, any> | null>(null);
  const [sql, setSql] = useState('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');

  const load = useCallback(async () => {
    setBusy(true); setMsg(''); setData(null);
    try {
      if (kind === 'sql') { const c = await smbAnalyticsCatalog(lang); setCat(c); setSql((s) => s || c.presets?.[0]?.sql || ''); }
      else if (kind === 'eda') setData(await smbAnalyticsEda(lang));
      else if (kind === 'anomaly') setData(await smbAnalyticsAnomalies(lang));
      else setData(await smbAnalyticsStrategy(lang));
    } catch (e) { setMsg(e instanceof Error ? e.message : 'Could not load this analysis. Check the connection and try again.'); }
    finally { setBusy(false); }
  }, [kind, lang, active?.id, version]);   // eslint-disable-line react-hooks/exhaustive-deps
  useFocusEffect(useCallback(() => { void load(); }, [load]));

  const run = async () => {
    setBusy(true); setMsg('');
    try { setData(await smbAnalyticsQuery(sql, lang)); } catch (e) { setData(null); setMsg(e instanceof Error ? e.message : 'The query failed.'); } finally { setBusy(false); }
  };
  const noData = (d: Record<string, any> | null) => d && d.available === false;

  return <SmbScreen title={KIND_TITLE[kind]} lang={lang} busy={busy}>
    <SmbCompanyBar />
    {active?.demo ? <SmbBadge label="DEMO — fictional company" color={Brand.warning} /> : null}
    <SmbText secondary small>{KIND_INTRO[kind]}</SmbText>
    {msg ? <SmbCard tone={Brand.warning}><SmbText small>{msg}</SmbText></SmbCard> : null}
    {noData(kind === 'sql' ? cat : data) ? <SmbCard><SmbText small>{(kind === 'sql' ? cat : data)!.message || 'No saved data for this company yet.'}</SmbText>
      <SmbButton label="Enter or import data" onPress={() => router.push('/smb-data' as never)} /></SmbCard> : null}

    {kind === 'sql' && cat?.available ? <>
      <SmbCard><SmbText bold>Tables</SmbText>{(cat.tables as any[]).map((t) => <SmbRow key={t.name} label={`${t.name} (${t.rowCount} rows)`} value={t.columns.map((c: any) => c.name).join(', ')} />)}</SmbCard>
      <View style={smbStyles.rowWrap}>{(cat.presets as any[]).map((p) => <SmbChip key={p.title} label={p.title} on={sql === p.sql} onPress={() => setSql(p.sql)} />)}</View>
      <TextInput value={sql} onChangeText={setSql} multiline autoCapitalize="none" autoCorrect={false} accessibilityLabel="Query" style={[smbStyles.input, { borderColor: colors.backgroundSelected, color: colors.text, minHeight: 70 }]} />
      <SmbButton label="Run query" onPress={() => void run()} disabled={!sql.trim() || busy} />
      {data?.available ? <SmbCard><SmbText bold>{`Result (${data.rows.length} of ${data.matchedRows} matching rows)`}</SmbText>
        {(data.rows as unknown[][]).map((r, i) => <SmbText key={i} small>{rowLine(data.columns, r)}</SmbText>)}
        {data.truncated ? <SmbText secondary small>{`Showing the first ${data.limit} rows.`}</SmbText> : null}
        {data.missingSkipped && Object.keys(data.missingSkipped).length ? <SmbText secondary small>{`Missing values skipped: ${Object.entries(data.missingSkipped).map(([k, v]) => `${k} ${v}`).join(', ')} (never counted as zero).`}</SmbText> : null}
        {data.sample ? <SmbBadge label="SAMPLE DATA" color={Brand.warning} /> : null}</SmbCard> : data?.available === false ? <SmbCard><SmbText small>{data.message}</SmbText></SmbCard> : null}
    </> : null}

    {kind === 'eda' && data?.available ? <>
      {(data.tables as any[]).map((t) => <SmbCard key={t.name}><SmbText bold>{`${t.title} — ${t.rows} rows`}</SmbText>{(t.columns as any[]).map((c) => <SmbText key={c.name} small>{colLine(c)}</SmbText>)}</SmbCard>)}
      {(data.correlations as any[]).length ? <SmbCard><SmbText bold>How figures move together</SmbText>{(data.correlations as any[]).map((p, i) => <SmbText key={i} small>{corrLine(p)}</SmbText>)}</SmbCard> : null}
    </> : null}

    {kind === 'anomaly' && data?.available ? <>
      <SmbCard tone={data.status === 'flagged' ? Brand.warning : undefined}><SmbText bold>{data.message}</SmbText></SmbCard>
      {(data.anomalies as any[]).length ? <SmbCard>{(data.anomalies as any[]).map((a, i) => <SmbText key={i} small>{anomalyLine(a)}</SmbText>)}</SmbCard> : null}
      {(data.dataQuality as any[]).length ? <SmbCard><SmbText bold>Data quality</SmbText>{(data.dataQuality as any[]).map((q, i) => <SmbText key={i} small>{q.text}</SmbText>)}</SmbCard> : null}
      {(data.notChecked as any[]).length ? <SmbCard><SmbText bold>Not checked (not enough data)</SmbText>{(data.notChecked as any[]).map((n, i) => <SmbText key={i} secondary small>{`${n.label}: ${n.reason}`}</SmbText>)}</SmbCard> : null}
      <SmbText secondary small>{`Rule: ${data.rule.name}, flagged from ${data.rule.flagMedium} (high from ${data.rule.flagHigh}). ${data.rule.note}`}</SmbText>
    </> : null}

    {kind === 'strategy' && data?.available ? <>
      {(['strengths', 'weaknesses', 'opportunities', 'threats'] as const).map((k) => <SmbCard key={k}><SmbText bold>{SWOT_TITLE[k]}</SmbText>
        {(data.swot[k] as string[]).length ? (data.swot[k] as string[]).map((t, i) => <SmbText key={i} small>{`• ${t}`}</SmbText>) : <SmbText secondary small>{SWOT_EMPTY[data.status[k]] || SWOT_EMPTY.none_found}</SmbText>}</SmbCard>)}
      {(['shortTerm', 'mediumTerm', 'longTerm'] as const).some((h) => (data.options?.[h] || []).length) ? <SmbCard><SmbText bold>Options by horizon</SmbText>
        {([['shortTerm', 'Short term'], ['mediumTerm', 'Medium term'], ['longTerm', 'Long term']] as const).map(([h, t]) => (data.options?.[h] || []).length ? <View key={h}><SmbText small bold>{t}</SmbText>{(data.options[h] as string[]).map((x, i) => <SmbText key={i} small>{`• ${x}`}</SmbText>)}</View> : null)}</SmbCard> : null}
      <SmbText secondary small>{data.limits}</SmbText>
    </> : null}
    {data?.available && data.sample ? <SmbBadge label="SAMPLE DATA — not real figures" color={Brand.warning} /> : null}
    {data?.available || cat?.available ? <SmbText secondary small>{(data || cat)!.note}</SmbText> : null}
  </SmbScreen>;
}
