import { useCallback, useState } from 'react';
import { Pressable, Text, View } from 'react-native';
import { router, useFocusEffect } from 'expo-router';
import { Brand, Fonts } from '@/constants/theme';
import { SmbBadge, SmbButton, SmbCard, SmbChip, SmbGrid, SmbScreen, SmbText, askConfirm, useSmbColors, useSmbLang } from '@/components/smb-ui';
import { WorkspaceSwitcher } from '@/components/workspace-switcher';
import { SmbCompanyBar } from '@/components/smb-company-bar';
import { smbDemoCompanyLoad, smbDemoCompanyReset, smbDemoWorkbookBase64 } from '@/lib/smb-api';
import { switchCompany, useCompanies } from '@/lib/smb-company';
import { DEMO_LOAD_TEXT, DEMO_RESET_TEXT, hasDemo } from '@/lib/smb-company-format';
import { saveAndShare } from '@/lib/smb-share';
import { smbDashboard, type Dashboard } from '@/lib/smb-api-dash';
import { smbSpec } from '@/lib/smb-api';
import { moduleCardsFrom, cardStatus, sortAlerts, tileText } from '@/lib/smb-dash-format';
import { companyTypeLabel, typeBadgeColor } from '@/lib/smb-company-format';
import { SmbListedCard } from '@/components/smb-listed-card';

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
  const { companies, active, isDemo, version, refresh } = useCompanies();
  const [specMods, setSpecMods] = useState<any[]>([]);
  const [note, setNote] = useState('');
  const load = useCallback(async () => {
    setBusy(true); setMsg(''); setD(null);               // the previous company's figures are cleared before the new ones load
    try { setD(await smbDashboard(lang)); } catch (e) { setD(null); setMsg(e instanceof Error ? e.message : 'Could not load the dashboard.'); } finally { setBusy(false); }
  }, [lang, version]);   // eslint-disable-line react-hooks/exhaustive-deps
  useFocusEffect(useCallback(() => { void load(); void refresh(); smbSpec(lang).then((r) => setSpecMods(r.modules)).catch(() => undefined); }, [load, refresh]));   // eslint-disable-line react-hooks/exhaustive-deps
  const cards = moduleCardsFrom(d?.modules, specMods);
  const demoExists = hasDemo(companies);
  const runDemo = async (kind: 'load' | 'reset') => {
    if (!(await askConfirm(kind === 'load' ? 'Load Complete Demo Company' : 'Reset demo data', kind === 'load' ? DEMO_LOAD_TEXT : DEMO_RESET_TEXT, 'Continue'))) return;
    setBusy(true); setMsg(''); setNote('');
    try {
      const r = kind === 'load' ? await smbDemoCompanyLoad(lang) : await smbDemoCompanyReset(lang);
      await refresh(); await switchCompany(r.company.id);
      setNote(kind === 'load' ? 'Demo company loaded and selected. Your real data was not touched.' : 'Demo data was reset. Your real data was not touched.');
    } catch (e) { setMsg(e instanceof Error ? e.message : 'Could not load the demo company.'); } finally { setBusy(false); }
  };
  const downloadDemo = async () => {
    setBusy(true); setMsg(''); setNote('');
    try { setNote(await saveAndShare('Fjordbakeri-demo-workbook.xlsx', await smbDemoWorkbookBase64(lang))); } catch (e) { setMsg(e instanceof Error ? e.message : 'Could not download the demo workbook.'); } finally { setBusy(false); }
  };
  const byId = Object.fromEntries((d?.modules || []).map((m) => [m.id, m]));
  const alerts = sortAlerts(d?.alerts || []);
  const sevColor = (s: string) => (s === 'high' ? Brand.negative : s === 'medium' ? Brand.warning : colors.textSecondary);
  return <SmbScreen title="My Company" lang={lang} busy={busy}>
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8, alignItems: 'center', justifyContent: 'space-between' }}><View style={{ flexShrink: 1, minWidth: 0 }}><SmbCompanyBar /></View><WorkspaceSwitcher /></View>
    {active ? <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}><SmbBadge label={companyTypeLabel(active.companyType)} color={typeBadgeColor(active.companyType)} />{active.sector ? <SmbText secondary small>Sector: {active.sector}</SmbText> : null}</View> : null}
    {isDemo || d?.sample ? <SmbCard tone={Brand.warning}><SmbText bold>DEMO company: fictional sample data</SmbText><SmbText secondary small>You are looking at Fjordbakeri AS, a fictional demo company. It is kept apart from your real companies.</SmbText></SmbCard> : null}
    <SmbListedCard company={active} />
    <SmbCard tone={Brand.primary}><SmbText bold>Import Data</SmbText><SmbText secondary small>Upload one Excel workbook with all modules, a CSV, a PDF statement, or connect accounting. You see a preview before anything is saved.</SmbText>
      <SmbButton label="Import Data" onPress={() => router.push('/smb-import' as never)} /></SmbCard>
    <SmbCard><SmbText bold>Demo company</SmbText>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        {demoExists ? <SmbButton label="Reset demo data" tone={Brand.warning} onPress={() => void runDemo('reset')} disabled={busy} /> : <SmbButton label="Load Complete Demo Company" tone={Brand.warning} onPress={() => void runDemo('load')} disabled={busy} />}
        <SmbButton label="Download complete demo workbook (Excel)" tone="#0ea5e9" onPress={() => void downloadDemo()} disabled={busy} /></View>
      {note ? <SmbText small color={Brand.positive}>{note}</SmbText> : null}</SmbCard>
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
    <SmbGrid>{cards.map((m) => {
      const st = cardStatus(byId[m.id]);
      return <Pressable key={m.id} accessibilityRole="button" onPress={() => router.push(`/smb-module?module=${m.id}` as never)}>
        <SmbCard tone={st.analysed ? Brand.positive : undefined}><Text style={{ fontSize: 22 }}>{m.icon}</Text><SmbText bold>{m.title}</SmbText>
          <SmbText secondary small>{m.blurb}</SmbText><SmbText small color={st.analysed ? Brand.positive : colors.textSecondary}>{d ? st.label : '…'}</SmbText></SmbCard></Pressable>;
    })}</SmbGrid>
    <SmbCard><SmbText bold>More tools</SmbText>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
        <SmbChip label="Business Advisor" on={false} onPress={() => router.push('/smb-advisor' as never)} />
        <SmbChip label="Accounting" on={false} onPress={() => router.push('/smb-accounting' as never)} />
        <SmbChip label="Data management" on={false} onPress={() => router.push('/smb-data' as never)} />
        {active?.companyType === 'listed' ? <SmbChip label="Listed company data" on={false} onPress={() => router.push('/smb-listed' as never)} /> : null}
        <SmbChip label="Companies" on={false} onPress={() => router.push('/smb-companies' as never)} /></View></SmbCard>
  </SmbScreen>;
}
