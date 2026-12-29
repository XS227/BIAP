import { useCallback, useState } from 'react';
import { router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import { Brand } from '@/constants/theme';
import { SmbButton, SmbCard, SmbScreen, SmbText, useSmbLang } from '@/components/smb-ui';
import { smbDashboard, smbInsight, type DashModule } from '@/lib/smb-api-dash';
import { cardStatus, moduleCardsFrom } from '@/lib/smb-dash-format';
import { smbSpec } from '@/lib/smb-api';
import { useCompanyVersion } from '@/lib/smb-company';
import { SmbCompanyBar } from '@/components/smb-company-bar';

/** One independent page per My Company module, chosen by ?module=<id>. */
export default function SmbModuleScreen() {
  const lang = useSmbLang();
  const { module } = useLocalSearchParams<{ module?: string }>();
  const [specMods, setSpecMods] = useState<any[]>([]);
  const card = moduleCardsFrom(null, specMods).find((x) => x.id === String(module || ''));
  const [m, setM] = useState<DashModule | undefined>();
  const [sample, setSample] = useState(false);
  const [ins, setIns] = useState<Record<string, any> | null>(null);
  const [showIns, setShowIns] = useState(false);
  const [msg, setMsg] = useState('');
  const [busy, setBusy] = useState(false);
  const version = useCompanyVersion();
  const load = useCallback(async () => {
    if (!card) return;
    smbSpec(lang).then((r) => setSpecMods(r.modules)).catch(() => undefined);
    setBusy(true); setMsg(''); setM(undefined); setIns(null); setShowIns(false);
    try { const d = await smbDashboard(lang); setM(d.modules.find((x) => x.id === card.id)); setSample(Boolean(d.sample)); } catch (e) { setMsg(e instanceof Error ? e.message : 'Could not load.'); } finally { setBusy(false); }
  }, [lang, card?.id, version]);
  useFocusEffect(useCallback(() => { void load(); }, [load]));
  if (!card) return <SmbScreen title="Module" lang={lang}><SmbCard><SmbText bold>Unknown module</SmbText></SmbCard><SmbButton label="Back to dashboard" onPress={() => router.replace('/smb-home' as never)} /></SmbScreen>;
  const st = cardStatus(m);
  const q = encodeURIComponent(card.id);
  const toggleInsights = async () => {
    if (showIns) { setShowIns(false); return; }
    setShowIns(true);
    if (!ins) { try { setIns(await smbInsight(card.id, lang)); } catch (e) { setIns({ available: false, reason: e instanceof Error ? e.message : 'Could not load insights.' }); } }
  };
  const miss: any[] = Array.isArray(ins?.missingInformation) ? ins!.missingInformation : [];
  return <SmbScreen title={`${card.icon} ${card.title}`} lang={lang} busy={busy}>
    <SmbCompanyBar />
    <SmbText secondary small>{card.blurb}</SmbText>
    {sample ? <SmbCard tone={Brand.warning}><SmbText bold>Sample data</SmbText></SmbCard> : null}
    <SmbCard tone={st.analysed ? Brand.positive : undefined}><SmbText bold>{st.label}</SmbText>
      <SmbText secondary small>{m?.headline || (st.analysed ? 'Analysis saved.' : 'No data entered for this module yet. Nothing is estimated.')}</SmbText>
      {m?.source ? <SmbText secondary small>Source: {m.source}</SmbText> : null}</SmbCard>
    {msg ? <SmbText color={Brand.negative}>{msg}</SmbText> : null}
    <SmbButton label="Enter data" onPress={() => router.push(`/smb-data?module=${q}` as never)} />
    <SmbButton label="View results" onPress={() => router.push(`/smb-results?module=${q}` as never)} tone="#0ea5e9" disabled={!st.analysed} />
    <SmbButton label={showIns ? 'Hide management insights' : 'Management insights'} onPress={() => void toggleInsights()} tone="#7c3aed" />
    {showIns ? <SmbCard>{!ins ? <SmbText secondary small>Loading…</SmbText> : ins.available === false ? <SmbText secondary small>{ins.reason || 'No insights available without data.'}</SmbText> : <>
      <SmbText bold>Executive summary</SmbText><SmbText>{String(ins.executiveSummary || '')}</SmbText>
      {miss.length ? <><SmbText bold>Missing information</SmbText>{miss.map((x, i) => <SmbText key={i} secondary small>• {String(x.field)}{x.neededFor ? `: needed for ${String(x.neededFor)}` : ''}</SmbText>)}</> : null}
      <SmbText secondary small>Full interpretation is shown with the results.</SmbText></>}</SmbCard> : null}
    <SmbButton label="Scenario (simulation)" onPress={() => router.push(`/smb-scenario?module=${q}` as never)} tone="#f59e0b" />
  </SmbScreen>;
}
