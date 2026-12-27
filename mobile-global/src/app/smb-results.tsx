import { useCallback, useState } from 'react';
import { View } from 'react-native';
import { useFocusEffect } from 'expo-router';
import { Brand } from '@/constants/theme';
import { SmbButton, SmbCard, SmbChip, SmbScreen, SmbText, smbStyles, useSmbLang } from '@/components/smb-ui';
import { smbCompute, smbList, smbSpec, type DatasetSummary } from '@/lib/smb-api';
import { formatMetric, toSections, zoneColor, zoneKey, type SmbModuleSpec } from '@/lib/smb-format';
import { smbText } from '@/lib/smb-i18n';

/** Small business > Results (More): Altman Z″, ratios and the other module calculations for the signed-in user's own saved figures. */
export default function SmbResultsScreen() {
  const lang = useSmbLang();
  const t = (k: Parameters<typeof smbText>[1]) => smbText(lang, k);
  const [specs, setSpecs] = useState<SmbModuleSpec[]>([]);
  const [datasets, setDatasets] = useState<Record<string, DatasetSummary>>({});
  const [moduleId, setModuleId] = useState('risk');
  const [result, setResult] = useState<Record<string, any> | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');

  const calc = useCallback(async (id: string) => {
    setBusy(true); setMsg(''); setResult(null);
    try { setResult(await smbCompute(id, lang)); } catch (e) { setMsg(e instanceof Error ? e.message : t('serverError')); } finally { setBusy(false); }
  }, [lang]);   // eslint-disable-line react-hooks/exhaustive-deps
  useFocusEffect(useCallback(() => {
    (async () => {
      try {
        const [sp, ds] = await Promise.all([smbSpec(lang), smbList(lang)]);
        setSpecs(sp.modules); setDatasets(ds.datasets);
        const first = ds.datasets[moduleId] ? moduleId : Object.keys(ds.datasets)[0];
        if (first) { setModuleId(first); await calc(first); }
      } catch (e) { setMsg(e instanceof Error ? e.message : t('serverError')); }
    })();
  }, [lang]));   // eslint-disable-line react-hooks/exhaustive-deps

  const saved = Object.keys(datasets);
  const body = () => {
    if (!result) return null;
    if (result.available === false) {
      return <SmbCard tone={Brand.warning}><SmbText>{result.reason === 'needs_more_rows' ? `${t('needsMoreRows')}: ${t('have')} ${result.have}, ${t('need')} ${result.need}.` : t('needsData')}</SmbText></SmbCard>;
    }
    if (result.module === 'risk' && Array.isArray(result.years)) return <RiskView result={result} lang={lang} />;
    return <>{toSections(result).map((sec, i) => <SmbCard key={i}>
      {sec.title ? <SmbText bold>{sec.title}</SmbText> : null}
      {sec.rows.map((r, k) => <View key={k} style={smbStyles.rowBetween}><SmbText small secondary>{r.label}</SmbText><SmbText small bold>{r.value}</SmbText></View>)}
    </SmbCard>)}</>;
  };

  return <SmbScreen title={t('resultsTitle')} lang={lang} busy={busy}>
    {msg ? <SmbCard tone={Brand.warning}><SmbText>{msg}</SmbText></SmbCard> : null}
    {saved.length === 0 && !msg && !busy ? <SmbCard><SmbText>{t('resultsNone')}</SmbText></SmbCard> : null}
    {saved.length > 0 ? <SmbCard>
      <View style={smbStyles.rowWrap}>{saved.map((id) => <SmbChip key={id} label={specs.find((m) => m.id === id)?.title.en || id} on={id === moduleId} onPress={() => { setModuleId(id); void calc(id); }} />)}</View>
      <SmbText small secondary>{t('rowsUsed')}: {datasets[moduleId]?.rowCount ?? 0} · {t('source')}: {String(datasets[moduleId]?.source || '—')}</SmbText>
      <SmbButton label={t('refresh')} onPress={() => void calc(moduleId)} disabled={busy} tone="#0ea5e9" />
    </SmbCard> : null}
    {body()}
  </SmbScreen>;
}

function RiskView({ result, lang }: { result: Record<string, any>; lang: ReturnType<typeof useSmbLang> }) {
  const t = (k: Parameters<typeof smbText>[1]) => smbText(lang, k);
  return <>{result.years.map((y: any) => <SmbCard key={String(y.period)}>
    <View style={smbStyles.rowBetween}><SmbText bold>{String(y.period)} · {y.currency}</SmbText></View>
    <SmbText bold>{t('altmanTitle')}</SmbText>
    {y.altman?.available
      ? <>
        <View style={smbStyles.rowBetween}><SmbText>Z″ = {formatMetric(y.altman.value, '')}</SmbText><SmbText bold color={zoneColor(y.altman.zone)}>{t(zoneKey(y.altman.zone))}</SmbText></View>
        <SmbText small secondary>{t('altmanNote')}</SmbText>
      </>
      : <SmbText small color="#d97706">{t('zoneUnknown')}. {t('missingInputs')}: {(y.altman?.missing || []).join(', ')}</SmbText>}
    <SmbText bold>{t('ratiosTitle')}</SmbText>
    {(y.ratios || []).map((r: any) => <View key={r.id} style={smbStyles.rowBetween}>
      <SmbText small secondary>{r.name?.en || r.id}</SmbText>
      <SmbText small bold>{r.available ? formatMetric(r.value, r.unit) : `${t('notAvailable')}${r.missing?.length ? ` (${r.missing.join(', ')})` : ''}`}</SmbText>
    </View>)}
  </SmbCard>)}
  {result.trend ? <SmbCard><SmbText small>{t('trend')} ({result.trend.from} → {result.trend.to}): Z″ {result.trend.zChange >= 0 ? '+' : ''}{formatMetric(result.trend.zChange, '')}</SmbText></SmbCard> : null}</>;
}
