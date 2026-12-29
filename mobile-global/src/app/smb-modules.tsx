import { useCallback, useState } from 'react';
import { Pressable, Text, View } from 'react-native';
import { router, useFocusEffect } from 'expo-router';
import { Brand } from '@/constants/theme';
import { SmbBadge, SmbButton, SmbCard, SmbGrid, SmbScreen, SmbText, smbStyles, useSmbLang } from '@/components/smb-ui';
import { SmbCompanyBar } from '@/components/smb-company-bar';
import { smbDashboard, type Dashboard } from '@/lib/smb-api-dash';
import { useCompanyVersion } from '@/lib/smb-company';
import { moduleCardsFrom, cardStatus } from '@/lib/smb-dash-format';
import { smbSpec } from '@/lib/smb-api';

/** The My Company modules (as the server provides them) with their status from the dashboard API. Each opens its own page. */
export default function SmbModulesScreen() {
  const lang = useSmbLang();
  const version = useCompanyVersion();
  const [d, setD] = useState<Dashboard | null>(null);
  const [msg, setMsg] = useState('');
  const [specMods, setSpecMods] = useState<any[]>([]);
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    setBusy(true); setMsg(''); setD(null);               // the previous company's statuses are dropped first
    smbSpec(lang).then((r) => setSpecMods(r.modules)).catch(() => undefined);
    try { setD(await smbDashboard(lang)); } catch (e) { setMsg(e instanceof Error ? e.message : 'Could not load the modules.'); } finally { setBusy(false); }
  }, [lang, version]);   // eslint-disable-line react-hooks/exhaustive-deps
  useFocusEffect(useCallback(() => { void load(); }, [load]));
  const byId = Object.fromEntries((d?.modules || []).map((m) => [m.id, m]));
  return <SmbScreen title="Modules" lang={lang} busy={busy}>
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}><SmbCompanyBar /></View>
    {d?.sample ? <SmbCard tone={Brand.warning}><SmbText bold>Sample data</SmbText><SmbText secondary small>These modules show the fictional demo company.</SmbText></SmbCard> : null}
    {msg ? <SmbCard tone={Brand.negative}><SmbText color={Brand.negative}>{msg}</SmbText><SmbButton label="Try again" onPress={() => void load()} /></SmbCard> : null}
    <SmbGrid>{moduleCardsFrom(d?.modules, specMods).map((m) => {
      const mod = byId[m.id]; const st = cardStatus(mod);
      return <Pressable key={m.id} accessibilityRole="button" onPress={() => router.push(`/smb-module?module=${m.id}` as never)}>
        <SmbCard tone={st.analysed ? Brand.positive : undefined}>
          <View style={{ flexDirection: 'row', gap: 8, alignItems: 'center' }}><Text style={{ fontSize: 22 }}>{m.icon}</Text><View style={{ flex: 1, minWidth: 0 }}><SmbText bold>{m.title}</SmbText></View>
            {d ? <SmbBadge label={st.analysed ? 'Analysed' : 'No data'} color={st.analysed ? Brand.positive : '#64748b'} /> : null}</View>
          <SmbText secondary small>{m.blurb}</SmbText>
          <SmbText small color={st.analysed ? Brand.positive : undefined} secondary={!st.analysed}>{d ? (mod?.headline || st.label) : '…'}</SmbText>
          {mod?.source ? <SmbText small secondary>Source: {mod.source}</SmbText> : null}
        </SmbCard></Pressable>;
    })}</SmbGrid>
    <SmbCard><SmbText bold>Enter or import data</SmbText>
      <View style={smbStyles.rowWrap}><SmbButton label="Import Data" onPress={() => router.push('/smb-import' as never)} /><SmbButton label="Enter data manually" tone="#0ea5e9" onPress={() => router.push('/smb-data' as never)} /><SmbButton label="All results" tone="#7c3aed" onPress={() => router.push('/smb-results' as never)} /></View></SmbCard>
  </SmbScreen>;
}
