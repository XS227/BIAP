import { useCallback, useState } from 'react';
import { Pressable, Text, View } from 'react-native';
import { router, useFocusEffect } from 'expo-router';
import { Brand, Fonts } from '@/constants/theme';
import { SmbButton, SmbCard, SmbChip, SmbGrid, SmbScreen, SmbText, useSmbColors, useSmbLang } from '@/components/smb-ui';
import { WorkspaceSwitcher } from '@/components/workspace-switcher';
import { smbDashboard, type Dashboard } from '@/lib/smb-api-dash';
import { SMB_MODULE_CARDS, cardStatus, sortAlerts, tileText } from '@/lib/smb-dash-format';

const TILES: { key: string; label: string; icon: string }[] = [
  { key: 'revenue', label: 'Revenue', icon: '💰' }, { key: 'costs', label: 'Costs', icon: '🧾' }, { key: 'profit', label: 'Profit', icon: '📈' },
  { key: 'growthPct', label: 'Growth', icon: '🌱' }, { key: 'liquidity', label: 'Liquidity', icon: '💧' }, { key: 'health', label: 'Financial health', icon: '🩺' },
];

/** My Company management dashboard. Every number comes from GET /dashboard; a missing value reads "No data" with the reason. */
export default function SmbHomeScreen() {
  const lang = useSmbLang();
  const colors = useSmbColors();
  const [d, setD] = useState<Dashboard | null>(null);
  const [msg, setMsg] = useState('');
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    setBusy(true); setMsg('');
    try { setD(await smbDashboard(lang)); } catch (e) { setD(null); setMsg(e instanceof Error ? e.message : 'Could not load the dashboard.'); } finally { setBusy(false); }
  }, [lang]);
  useFocusEffect(useCallback(() => { void load(); }, [load]));
  const byId = Object.fromEntries((d?.modules || []).map((m) => [m.id, m]));
  const alerts = sortAlerts(d?.alerts || []);
  const sevColor = (s: string) => (s === 'high' ? Brand.negative : s === 'medium' ? Brand.warning : colors.textSecondary);
  return <SmbScreen title="My Company" lang={lang} busy={busy}>
    <View style={{ alignItems: 'flex-end' }}><WorkspaceSwitcher /></View>
    {d?.sample ? <SmbCard tone={Brand.warning}><SmbText bold>Sample data</SmbText><SmbText secondary small>The figures below come from sample (demo) data, not from your company.</SmbText></SmbCard> : null}
    {msg ? <SmbCard tone={Brand.negative}><SmbText color={Brand.negative}>{msg}</SmbText><SmbButton label="Try again" onPress={() => void load()} /></SmbCard> : null}
    <SmbGrid>{TILES.map((t) => {
      const x = tileText(d?.tiles?.[t.key], d?.currency);
      return <SmbCard key={t.key}><SmbText secondary small>{t.icon} {t.label}</SmbText>
        <Text style={{ color: x.hasValue ? colors.text : colors.textSecondary, fontFamily: Fonts.sans, fontSize: x.hasValue ? 20 : 15, fontWeight: '900' }}>{d || msg ? x.value : '…'}</Text>
        {d || msg ? <SmbText secondary small>{x.note}</SmbText> : null}</SmbCard>;
    })}</SmbGrid>
    <SmbCard><SmbText bold>Important alerts</SmbText>
      {alerts.length === 0 ? <SmbText secondary small>{d ? 'No alerts based on the data available.' : 'Alerts appear when data is available.'}</SmbText>
        : alerts.slice(0, 6).map((a, i) => <Pressable key={i} onPress={() => a.module ? router.push(`/smb-module?module=${encodeURIComponent(a.module)}` as never) : undefined}>
          <SmbText color={sevColor(a.severity)}>● {a.text}</SmbText></Pressable>)}</SmbCard>
    <SmbText bold>Modules</SmbText>
    <SmbGrid>{SMB_MODULE_CARDS.map((m) => {
      const st = cardStatus(byId[m.id]);
      return <Pressable key={m.id} accessibilityRole="button" onPress={() => router.push(`/smb-module?module=${m.id}` as never)}>
        <SmbCard tone={st.analysed ? Brand.positive : undefined}><Text style={{ fontSize: 22 }}>{m.icon}</Text><SmbText bold>{m.title}</SmbText>
          <SmbText secondary small>{m.blurb}</SmbText><SmbText small color={st.analysed ? Brand.positive : colors.textSecondary}>{d ? st.label : '…'}</SmbText></SmbCard></Pressable>;
    })}</SmbGrid>
    <SmbCard><SmbText bold>More tools</SmbText>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        <SmbChip label="Business Advisor" on={false} onPress={() => router.push('/smb-advisor' as never)} />
        <SmbChip label="Accounting" on={false} onPress={() => router.push('/smb-accounting' as never)} />
        <SmbChip label="Data management" on={false} onPress={() => router.push('/smb-data' as never)} /></View></SmbCard>
  </SmbScreen>;
}
