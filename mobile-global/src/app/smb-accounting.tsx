import { useCallback, useState } from 'react';
import { TextInput, View } from 'react-native';
import { useFocusEffect } from 'expo-router';
import * as WebBrowser from 'expo-web-browser';
import { Brand } from '@/constants/theme';
import { SmbButton, SmbCard, SmbChip, SmbScreen, SmbText, smbStyles, useSmbColors, useSmbLang } from '@/components/smb-ui';
import { smbCompanies, smbConnections, smbConnectStart, smbDisconnect, smbImport, smbSaveAccounting, smbSelectCompany, smbSync, type CompanyChoice, type ConnectionRow, type Proposal } from '@/lib/smb-api';
import { connectionState, importProblems, proposalToDraft, readableField } from '@/lib/smb-format';
import { smbText } from '@/lib/smb-i18n';
import { useCompanyVersion } from '@/lib/smb-company';
import { SmbCompanyBar } from '@/components/smb-company-bar';

/** Small business > Accounting link (More). Read-only connections: sign in with the provider, import one year of figures as a PROPOSAL, confirm, save. Nothing is posted or paid. */
export default function SmbAccountingScreen() {
  const lang = useSmbLang();
  const colors = useSmbColors();
  const t = (k: Parameters<typeof smbText>[1]) => smbText(lang, k);
  const [rows, setRows] = useState<ConnectionRow[] | null>(null);
  const [others, setOthers] = useState<{ provider: string; label?: string; status: string; note?: string }[]>([]);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [employeeToken, setEmployeeToken] = useState('');
  const [open, setOpen] = useState<string | null>(null);              // provider whose import panel is open
  const [module, setModule] = useState<'risk' | 'kpi'>('risk');
  const [year, setYear] = useState(String(new Date().getFullYear() - 1));
  const [company, setCompany] = useState('');
  const [proposal, setProposal] = useState<Proposal | null>(null);
  const [values, setValues] = useState<Record<string, string>>({});
  const [confirmed, setConfirmed] = useState(false);
  const [companies, setCompanies] = useState<CompanyChoice[] | null>(null);

  const version = useCompanyVersion();
  const load = useCallback(async () => {
    setBusy(true); setRows(null); setOthers([]); setOpen(null); setProposal(null); setCompanies(null); setMsg('');   // connections belong to one company: never show the previous company's

    try { const r = await smbConnections(lang); setRows(r.connections); setOthers(r.notConnectedSystems || []); } catch (e) { setRows(null); setMsg(e instanceof Error ? e.message : t('serverError')); } finally { setBusy(false); }
  }, [lang, version]);   // eslint-disable-line react-hooks/exhaustive-deps
  useFocusEffect(useCallback(() => { void load(); }, [load]));
  const run = async (fn: () => Promise<void>) => { setBusy(true); setMsg(''); try { await fn(); } catch (e) { setMsg(e instanceof Error ? e.message : t('serverError')); } finally { setBusy(false); } };

  const connect = (c: ConnectionRow) => run(async () => {
    const r = await smbConnectStart(c.provider, c.kind === 'token' ? employeeToken : undefined, lang);
    if (r.authorizeUrl) { setMsg(t('accOpeningBrowser')); await WebBrowser.openBrowserAsync(r.authorizeUrl); }
    setEmployeeToken('');
    await load();
  });
  const disconnect = (c: ConnectionRow) => run(async () => { await smbDisconnect(c.provider, lang); setOpen(null); setProposal(null); await load(); });
  const openPanel = (c: ConnectionRow) => run(async () => {
    const next = open === c.provider ? null : c.provider; setOpen(next); setProposal(null); setCompanies(null);
    if (next) { try { setCompanies((await smbCompanies(c.provider, lang)).companies); } catch (e) { setCompanies([]); setMsg(e instanceof Error ? e.message : t('serverError')); } }
  });
  const chooseCompany = (c: ConnectionRow, id: string) => run(async () => { await smbSelectCompany(c.provider, id, lang); setCompany(id); await load(); });
  const doSync = (c: ConnectionRow) => run(async () => {
    const p = await smbSync(c.provider, module, year.trim(), lang);
    setProposal(p); setValues(proposalToDraft(p.fields)); setConfirmed(false); await load();
  });
  const doImport = (c: ConnectionRow) => run(async () => {
    const p = await smbImport(c.provider, module, year.trim(), company.trim(), lang);
    setProposal(p); setValues(proposalToDraft(p.fields)); setConfirmed(false);
  });
  const save = () => run(async () => {
    const row = Object.fromEntries(Object.entries(values).map(([k, v]) => [k, v.trim()]).filter(([, v]) => v !== ''));
    const r = await smbSaveAccounting(module, [row], lang);
    if (r.saved) { setMsg(t('savedOk')); setProposal(null); setConfirmed(false); }
    else setMsg([...r.missingColumns.map((m) => `${t('missingColumns')}: ${m}`), ...r.issues.map((i) => i.message || '')].join(' ') || t('serverError'));
  });

  const input = (value: string, onChange: (v: string) => void, placeholder?: string, secure = false) =>
    <TextInput value={value} onChangeText={onChange} placeholder={placeholder} placeholderTextColor="#94a3b8" autoCapitalize="none" autoCorrect={false} secureTextEntry={secure} style={[smbStyles.input, { color: colors.text }]} />;
  // Exactly three states are shown: Connected, Not connected (set up on the server, nobody signed in) and Not configured (server credentials missing). Nothing is ever shown as connected unless the server says so.
  const stateText = { notSetUp: 'Not configured', ready: 'Not connected', connected: 'Connected', reconnect: 'Not connected · reconnect needed' };
  const stateColor = { notSetUp: '#64748b', ready: Brand.warning, connected: Brand.positive, reconnect: Brand.negative };

  return <SmbScreen title={t('accTitle')} lang={lang} busy={busy}>
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}><SmbCompanyBar /></View>
    <SmbText small secondary>Connections are kept per company. Connected = signed in and verified by the server. Not connected = available, nobody has signed in. Not configured = the server has no credentials for this system. No connection is simulated and no token is ever shown.</SmbText>
    <SmbCard><SmbText small>{t('accIntro')}</SmbText><SmbText small bold>{t('accStatusOnly')}</SmbText><SmbText small secondary>{t('accTestOnly')}</SmbText></SmbCard>
    {msg ? <SmbCard tone={Brand.warning}><SmbText>{msg}</SmbText></SmbCard> : null}
    {rows === null && !busy && !msg ? <SmbCard tone={Brand.warning}><SmbText>{t('accNoServer')}</SmbText></SmbCard> : null}
    {(rows || []).map((c) => {
      const st = connectionState(c);
      return <SmbCard key={c.provider}>
        <View style={smbStyles.rowBetween}><SmbText bold>{c.label} · {c.country}</SmbText><SmbText small bold color={stateColor[st]}>{stateText[st]}</SmbText></View>
        <SmbText small secondary>{t('accPost')}: {t('accNever')}</SmbText>
        {st === 'connected' ? <SmbText small secondary>{t('accLastSync')}: {c.lastSyncAt ? String(c.lastSyncAt).replace('T', ' ').slice(0, 16) + ' UTC' : t('accNeverSynced')}{c.company ? ` · ${t('accCompanySelect')}: ${typeof c.company === 'string' ? c.company : c.company.name || c.company.id}` : ''}</SmbText> : null}
        {st === 'notSetUp' ? <SmbText small color="#d97706">{t('accNotSetUp')}.{c.credentialsMissing?.length ? ` ${t('accMissingCredentials')}: ${c.credentialsMissing.join(', ')}` : ''}</SmbText> : null}
        {c.sandbox ? <SmbText small secondary>{t('accSandbox')}: {c.sandbox.available ? '' : 'not available. '}{c.sandbox.note}</SmbText> : null}
        {st === 'ready' || st === 'reconnect' ? <>
          {c.kind === 'token' ? <View style={smbStyles.field}><SmbText small bold>{t('accEmployeeToken')}</SmbText>{input(employeeToken, setEmployeeToken, '', true)}</View> : null}
          <SmbButton label={t('accConnect')} onPress={() => void connect(c)} disabled={busy || (c.kind === 'token' && !employeeToken.trim())} />
        </> : null}
        {st === 'connected' ? <View style={smbStyles.rowWrap}>
          <SmbButton label={t('accImport')} tone="#0ea5e9" onPress={() => void openPanel(c)} />
          <SmbButton label={t('accDisconnect')} tone="#64748b" onPress={() => void disconnect(c)} disabled={busy} />
        </View> : null}
        {st === 'connected' ? <SmbText small secondary>{t('accDisconnectNote')}</SmbText> : null}
        {open === c.provider && st === 'connected' ? <View style={smbStyles.field}>
          <SmbText small secondary>{t('accImportHelp')}</SmbText>
          <View style={smbStyles.rowWrap}><SmbChip label="Altman Z″ / ratios" on={module === 'risk'} onPress={() => setModule('risk')} /><SmbChip label="KPI" on={module === 'kpi'} onPress={() => setModule('kpi')} /></View>
          <SmbText small bold>{t('accYear')}</SmbText>{input(year, setYear, '2025')}
          {companies && companies.length > 0 ? <><SmbText small bold>{t('accChooseCompany')}</SmbText><View style={smbStyles.rowWrap}>{companies.map((k) => <SmbChip key={k.id} label={`${k.name}${k.orgNumber ? ` (${k.orgNumber})` : ''}`} on={company === k.id} onPress={() => void chooseCompany(c, k.id)} />)}</View></> : null}
          {companies && companies.length === 0 && c.provider !== 'fiken' ? <SmbText small secondary>{t('accNoCompanies')}</SmbText> : null}
          {c.provider === 'fiken' && (!companies || companies.length === 0) ? <><SmbText small bold>{t('accCompany')}</SmbText>{input(company, setCompany, 'company-slug')}</> : null}
          {importProblems(c.provider, year, company).map((p, i) => <SmbText key={i} small color="#dc2626">{p}</SmbText>)}
          <View style={smbStyles.rowWrap}>
            <SmbButton label={t('accImport')} onPress={() => void doImport(c)} disabled={busy || importProblems(c.provider, year, company).length > 0} />
            <SmbButton label={t('accSync')} tone="#0ea5e9" onPress={() => void doSync(c)} disabled={busy || !year.trim()} />
          </View>
        </View> : null}
      </SmbCard>;
    })}
    {proposal ? <SmbCard tone={Brand.warning}>
      <SmbText bold>{t('accProposal')}</SmbText>
      {proposal.note ? <SmbText small secondary>{proposal.note}</SmbText> : null}
      {Object.keys(values).map((k) => <View key={k} style={smbStyles.field}><SmbText small bold>{readableField(k)}</SmbText>{input(values[k], (v) => setValues({ ...values, [k]: v }))}</View>)}
      {proposal.stillMissing.length ? <SmbText small bold color="#d97706">{t('pdfStillMissing')} {proposal.stillMissing.map(readableField).join(', ')}</SmbText> : null}
      {proposal.stillMissing.map((k) => <View key={k} style={smbStyles.field}><SmbText small bold>{readableField(k)}</SmbText>{input(values[k] || '', (v) => setValues({ ...values, [k]: v }))}</View>)}
      <View style={smbStyles.rowWrap}><SmbChip label={`${confirmed ? '☑' : '☐'} ${t('accProposalCheck')}`} on={confirmed} onPress={() => setConfirmed(!confirmed)} /></View>
      <SmbButton label={t('accSaveProposal')} onPress={() => void save()} disabled={busy || !confirmed} tone={Brand.positive} />
    </SmbCard> : null}
    {others.length ? <SmbCard>
      <SmbText bold>Other systems</SmbText>
      <SmbText small secondary>No verified API is built for these. They are shown only so the status is clear: they are not connected, and no connection is simulated.</SmbText>
      {others.map((o) => <View key={o.provider} style={smbStyles.field}><SmbText small bold>{o.label || o.provider} · Not connected</SmbText>{o.note ? <SmbText small secondary>{o.note}</SmbText> : null}</View>)}
    </SmbCard> : null}
  </SmbScreen>;
}
