import { useCallback, useEffect, useMemo, useState } from 'react';
import { useCompanyVersion } from '@/lib/smb-company';
import { Platform, Pressable, View } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import * as FileSystem from 'expo-file-system/legacy';
import * as Print from 'expo-print';
import * as Sharing from 'expo-sharing';
import { Brand } from '@/constants/theme';
import { SmbButton, SmbCard, SmbChip, SmbGrid, SmbRow, SmbScreen, SmbText, smbStyles, useSmbLang } from '@/components/smb-ui';
import { SmbChart } from '@/components/smb-charts';
import { SmbInsights } from '@/components/smb-insights';
import { loadReportInput, reportCompanyName, reportSections, smbInsight } from '@/lib/smb-api-insights';
import { managementChartsV2 } from '@/lib/smb-charts-v2';
import { buildReportHtml, type ReportKind } from '@/lib/smb-report-v2';
import { smbAdvisor, smbCompute, smbExportXlsx, smbGetDataset, smbGetProfile, smbList, smbSpec, type DatasetSummary } from '@/lib/smb-api';
import { formatMetric, improveLines, readableList, toSections, zoneColor, zoneKey, type SmbModuleSpec } from '@/lib/smb-format';
import { breakEvenRoasFromMargin, isClassicChart as isClassic, type Insight, type MgmtChart } from '@/lib/smb-charts-data';
import { reportHtml } from '@/lib/smb-export';
import { smbText } from '@/lib/smb-i18n';

type View3 = 'table' | 'charts' | 'both';
const VIEW_KEY = 'smbResultsView';

/** My Company > Results: all nine modules. After the calculation the user chooses Table, Charts or Both; charts draw only the saved rows and the server's results. */
export default function SmbResultsScreen() {
  const lang = useSmbLang();
  const t = (k: Parameters<typeof smbText>[1]) => smbText(lang, k);
  const [specs, setSpecs] = useState<SmbModuleSpec[]>([]);
  const [datasets, setDatasets] = useState<Record<string, DatasetSummary>>({});
  const [moduleId, setModuleId] = useState('risk');
  const [result, setResult] = useState<Record<string, any> | null>(null);
  const [rows, setRows] = useState<Record<string, any>[]>([]);
  const [view, setView] = useState<View3 | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [improveOpen, setImproveOpen] = useState(false);
  const [insight, setInsight] = useState<Insight | null>(null);
  const [beRoas, setBeRoas] = useState<{ value: number; note: string } | null>(null);   // campaign only: from the saved unit-economics contribution margin, when that module has data
  const [profileCurrency, setProfileCurrency] = useState('');
  const [checklist, setChecklist] = useState<string[] | null>(null);   // Detailed Management Report: modules to include (null = checklist closed)
  const companyVersion = useCompanyVersion();
  // another company became active: the previous company's results must not stay on screen
  useEffect(() => { setResult(null); setRows([]); setInsight(null); setBeRoas(null); setDatasets({}); setMsg(''); }, [companyVersion]);
  useFocusEffect(useCallback(() => { smbGetProfile().then((r) => setProfileCurrency(r.profile?.currency || '')).catch(() => undefined); }, []));
  const params = useLocalSearchParams<{ view?: string; module?: string }>();   // deep links: /smb-results?module=kpi&view=both

  const calc = useCallback(async (id: string, has: boolean) => {
    setResult(null); setRows([]); setMsg(''); setInsight(null); setBeRoas(null);
    if (!has) return;
    setBusy(true);
    try { const [r, d] = await Promise.all([smbCompute(id, lang), smbGetDataset(id, lang)]); setResult(r); setRows(d.rows || []); smbInsight(id, lang).then(setInsight).catch(() => setInsight(null));
      if (id === 'campaign') smbCompute('unit_economics', lang).then((u) => { const cm = (u?.metrics || []).find((m: any) => m.id === 'contribution_margin')?.value; const v = breakEvenRoasFromMargin(cm); if (v !== null) setBeRoas({ value: v, note: `Break-even ROAS = 1 / contribution margin (${(cm * 100).toFixed(1)} %) from your Unit Economics data; it ignores fixed costs.` }); }).catch(() => undefined); } catch (e) { setMsg(e instanceof Error ? e.message : t('serverError')); } finally { setBusy(false); }
  }, [lang]);   // eslint-disable-line react-hooks/exhaustive-deps
  useFocusEffect(useCallback(() => {
    (async () => {
      try {
        const stored = (['table', 'charts', 'both'].includes(String(params.view)) ? params.view : await AsyncStorage.getItem(VIEW_KEY)) as View3 | null; if (stored) setView(stored);
        const [sp, ds] = await Promise.all([smbSpec(lang), smbList(lang)]);
        setSpecs(sp.modules); setDatasets(ds.datasets);
        const want = params.module && ds.datasets[String(params.module)] ? String(params.module) : moduleId;
        const first = ds.datasets[want] ? want : Object.keys(ds.datasets)[0] || want;
        setModuleId(first); await calc(first, Boolean(ds.datasets[first]));
      } catch (e) { setMsg(e instanceof Error ? e.message : t('serverError')); }
    })();
  }, [lang, companyVersion]));   // eslint-disable-line react-hooks/exhaustive-deps

  const pick = (v: View3) => { setView(v); void AsyncStorage.setItem(VIEW_KEY, v); };
  const currency = String(rows.find((r) => r.currency)?.currency || profileCurrency || '');   // saved rows first, otherwise the company profile
  const charts: MgmtChart[] = useMemo(() => (result && result.available !== false ? managementChartsV2(moduleId, result, rows, { insight, breakEvenRoas: beRoas?.value ?? null, breakEvenNote: beRoas?.note ?? null }, currency || undefined) : []), [moduleId, result, rows, insight, beRoas, currency]);
  const sections = useMemo(() => (result && result.available !== false && result.module !== 'risk' ? toSections(result, currency) : []), [result, currency]);
  const title = specs.find((m) => m.id === moduleId)?.title.en || moduleId;
  const ready = Boolean(result && result.available !== false);

  const exportPdf = async () => {
    setBusy(true); setMsg(t('exporting'));
    try {
      const company = (await reportCompanyName(lang)) || 'My Company';
      const html = reportHtml({ title: `BIAP My Company: ${title}`, company, sections: reportSections(result, currency), charts: charts.filter(isClassic), notice: smbText(lang, 'notice'), generated: new Date().toISOString().slice(0, 10), currency: currency || undefined, sample: Boolean(result?.sample || insight?.sample), insight });
      if (Platform.OS === 'web') { await Print.printAsync({ html }); setMsg(''); return; }
      const f = await Print.printToFileAsync({ html });
      if (await Sharing.isAvailableAsync()) await Sharing.shareAsync(f.uri, { mimeType: 'application/pdf', dialogTitle: t('exportPdf') });
      setMsg(t('exportDone'));
    } catch (e) { setMsg(e instanceof Error ? e.message : t('serverError')); } finally { setBusy(false); }
  };
  /** Management Report V2: 'executive' (about 3-5 pages) or 'detailed' (the modules ticked in the checklist). Everything is loaded from the same endpoints as the screens. */
  const exportReport = async (kind: ReportKind, selected?: string[]) => {
    setBusy(true); setMsg(t('exporting')); setChecklist(null);
    try {
      const input = await loadReportInput(kind, selected, smbText(lang, 'notice'), lang);
      const html = buildReportHtml(input);
      if (Platform.OS === 'web') { await Print.printAsync({ html }); setMsg(''); return; }
      const f = await Print.printToFileAsync({ html });
      if (await Sharing.isAvailableAsync()) await Sharing.shareAsync(f.uri, { mimeType: 'application/pdf', dialogTitle: kind === 'executive' ? 'Executive Report' : 'Detailed Management Report' });
      setMsg(t('exportDone'));
    } catch (e) { setMsg(e instanceof Error ? e.message : t('serverError')); } finally { setBusy(false); }
  };
  const exportXlsx = async () => {
    setBusy(true); setMsg(t('exporting'));
    try {
      const x = await smbExportXlsx(lang);
      if (Platform.OS === 'web') { setMsg('Excel export is available in the Android app.'); return; }
      const uri = `${FileSystem.cacheDirectory}${x.filename}`;
      await FileSystem.writeAsStringAsync(uri, x.contentBase64, { encoding: FileSystem.EncodingType.Base64 });
      if (await Sharing.isAvailableAsync()) await Sharing.shareAsync(uri, { mimeType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', dialogTitle: t('exportXlsx') });
      setMsg(t('exportDone'));
    } catch (e) { setMsg(e instanceof Error ? e.message : t('serverError')); } finally { setBusy(false); }
  };

  const tableBody = () => {
    if (!result) return null;
    if (result.module === 'risk' && Array.isArray(result.years)) return <RiskTable result={result} lang={lang} />;
    return <SmbGrid>{sections.map((sec, i) => <SmbCard key={i}>
      {sec.title ? <SmbText bold>{sec.title}</SmbText> : null}
      {sec.rows.map((r, k) => <SmbRow key={k} label={r.label} value={r.value} />)}
    </SmbCard>)}</SmbGrid>;
  };

  return <SmbScreen title={t('resultsTitle')} lang={lang} busy={busy}>
    {msg ? <SmbCard tone={Brand.warning}><SmbText>{msg}</SmbText></SmbCard> : null}
    <SmbCard>
      <SmbText bold>{t('moduleChoice')}</SmbText>
      <View style={smbStyles.rowWrap}>{specs.map((m) => <SmbChip key={m.id} label={`${m.title.en}${datasets[m.id] ? '' : ' ·'}`} on={m.id === moduleId} onPress={() => { setModuleId(m.id); void calc(m.id, Boolean(datasets[m.id])); }} />)}</View>
      {datasets[moduleId]
        ? <SmbText small secondary>{t('savedInfo')}: {datasets[moduleId].rowCount} · {t('source')}: {String(datasets[moduleId].source || '—')}{datasets[moduleId].savedAt ? ` · ${t('savedOnDate')} ${String(datasets[moduleId].savedAt).slice(0, 10)}` : ''}</SmbText>
        : <SmbText small secondary>{t('noDataForModule')}</SmbText>}
      {datasets[moduleId] ? <SmbButton label={t('refresh')} onPress={() => void calc(moduleId, true)} disabled={busy} tone="#0ea5e9" /> : <SmbButton label={t('goEnterData')} onPress={() => router.push('/smb-data' as never)} />}
    </SmbCard>

    {result && result.available === false ? <SmbCard tone={Brand.warning}><SmbText>{result.reason === 'needs_more_rows' ? `${t('needsMoreRows')}: ${t('have')} ${result.have}, ${t('need')} ${result.need}.` : t('needsData')}</SmbText>
      {Array.isArray(result.missingColumns) && result.missingColumns.length ? <SmbText small secondary>{t('missingInputs')}: {readableList(result.missingColumns)}</SmbText> : null}
      <SmbButton label={t('goEnterData')} onPress={() => router.push('/smb-data' as never)} /></SmbCard> : null}

    {ready ? <SmbCard>
      <SmbText bold>{t('visualizeAsk')}</SmbText>
      <View style={smbStyles.rowWrap}>
        <SmbChip label={t('viewTable')} on={view === 'table'} onPress={() => pick('table')} />
        <SmbChip label={t('viewCharts')} on={view === 'charts'} onPress={() => pick('charts')} />
        <SmbChip label={t('viewBoth')} on={view === 'both'} onPress={() => pick('both')} />
      </View>
      <View style={smbStyles.rowWrap}>
        <SmbButton label={t('exportPdf')} onPress={() => void exportPdf()} disabled={busy} tone="#7c3aed" />
        <SmbButton label={t('exportXlsx')} onPress={() => void exportXlsx()} disabled={busy} tone="#16a34a" />
        <SmbButton label="Executive Report (3–5 pages)" onPress={() => void exportReport('executive')} disabled={busy} tone="#0f766e" />
        <SmbButton label="Detailed Management Report" onPress={() => setChecklist(checklist ? null : specs.filter((m) => datasets[m.id]).map((m) => m.id))} disabled={busy} tone="#0f766e" />
        <SmbButton label="What-if scenario" onPress={() => router.push(`/smb-scenario?module=${moduleId}` as never)} disabled={busy} tone="#d97706" />
      </View>
    </SmbCard> : null}

    {checklist ? <SmbCard>
      <SmbText bold>Detailed Management Report: choose the modules</SmbText>
      <SmbText small secondary>Modules without saved data are listed as not analysed. The report always has the cover, dashboard, company profile, sources, findings, health, forecasts, action plan, data quality and limitations.</SmbText>
      <View style={smbStyles.rowWrap}>{specs.map((m) => <SmbChip key={m.id} label={`${checklist.includes(m.id) ? '✓ ' : ''}${m.title.en}${datasets[m.id] ? '' : ' (no data)'}`} on={checklist.includes(m.id)} onPress={() => setChecklist(checklist.includes(m.id) ? checklist.filter((x) => x !== m.id) : [...checklist, m.id])} />)}</View>
      <View style={smbStyles.rowWrap}>
        <SmbButton label="Select all" onPress={() => setChecklist(specs.map((m) => m.id))} tone="#0ea5e9" />
        <SmbButton label="Create PDF" onPress={() => void exportReport('detailed', checklist)} disabled={busy || !checklist.length} tone="#7c3aed" />
      </View>
    </SmbCard> : null}

    {ready && result?.sample ? <SmbCard tone="#7c3aed"><SmbText bold color="#7c3aed">SAMPLE DATA</SmbText><SmbText small>These results come from fictional example figures, not from your company.</SmbText></SmbCard> : null}
    {ready && (view === 'table' || view === 'both') ? tableBody() : null}
    {ready && !insight?.available && Array.isArray(result?.improve) && result.improve.length ? <SmbCard>
      <Pressable accessibilityRole="button" onPress={() => setImproveOpen(!improveOpen)}><SmbText bold>{improveOpen ? '▾' : '▸'} Improve analysis ({result.improve.length})</SmbText></Pressable>
      {improveOpen ? <>
        <SmbText small secondary>Optional details that would add more results. Nothing is estimated: a result that lacks its inputs stays empty.</SmbText>
        {improveLines(result.improve).map((l, i) => <SmbText key={i} small>• {l}</SmbText>)}
        <SmbButton label={t('goEnterData')} onPress={() => router.push('/smb-data' as never)} />
      </> : null}
    </SmbCard> : null}
    {ready && (view === 'charts' || view === 'both') ? (charts.length ? <SmbGrid>{charts.map((c) => <SmbChart key={c.id} spec={c} />)}</SmbGrid> : <SmbCard><SmbText>{t('noChartData')}</SmbText></SmbCard>) : null}
    {ready && insight ? <SmbInsights insight={insight} title={title} /> : null}
  </SmbScreen>;
}

function RiskTable({ result, lang }: { result: Record<string, any>; lang: ReturnType<typeof useSmbLang> }) {
  const t = (k: Parameters<typeof smbText>[1]) => smbText(lang, k);
  return <><SmbGrid>{result.years.map((y: any) => <SmbCard key={String(y.period)}>
    <SmbText bold>{String(y.period)} · {y.currency}</SmbText>
    <SmbText bold>{t('altmanTitle')}</SmbText>
    {y.altman?.available
      ? <>
        <SmbRow label={`Z″ = ${formatMetric(y.altman.value, '')}`} value={t(zoneKey(y.altman.zone))} color={zoneColor(y.altman.zone)} />
        <SmbText small secondary>{t('altmanNote')}</SmbText>
        <SmbText small secondary>The safe zone is a screening signal, not a guarantee against bankruptcy.</SmbText>
      </>
      : <SmbText small color="#d97706">{t('zoneUnknown')}. {t('missingInputs')}: {readableList(y.altman?.missing || [])}</SmbText>}
    <SmbText bold>{t('ratiosTitle')}</SmbText>
    {(y.ratios || []).map((r: any) => <SmbRow key={r.id} label={r.name?.en || r.id} value={r.available ? formatMetric(r.value, r.unit) : `${t('notAvailable')}${r.missing?.length ? ` (${readableList(r.missing)})` : ''}`} />)}
  </SmbCard>)}</SmbGrid>
  {result.trend ? <SmbCard><SmbText small>{t('trend')} ({result.trend.from} → {result.trend.to}): Z″ {result.trend.zChange >= 0 ? '+' : ''}{formatMetric(result.trend.zChange, '')}</SmbText></SmbCard> : null}</>;
}
