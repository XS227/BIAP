import { useCallback, useState } from 'react';
import { TextInput, View } from 'react-native';
import { router, useFocusEffect } from 'expo-router';
import { Brand } from '@/constants/theme';
import { SmbBadge, SmbButton, SmbCard, SmbChip, SmbGrid, SmbScreen, SmbText, askConfirm, smbStyles, useSmbColors, useSmbLang } from '@/components/smb-ui';
import { SmbCompanyBar } from '@/components/smb-company-bar';
import { createCompany, removeCompany, switchCompany, updateCompany, useCompanies } from '@/lib/smb-company';
import { smbDemoCompanyLoad, smbDemoCompanyRemove, smbDemoCompanyReset } from '@/lib/smb-api';
import { setActiveCompany } from '@/lib/smb-company-active';
import { COMPANY_TYPES, companyTypeShort, typeBadgeColor, typeSwitchText, DEMO_LOAD_TEXT, DEMO_REMOVE_TEXT, DEMO_RESET_TEXT, canDeleteCompany, countryLabel, countryOptions, createBody, deleteWarning, hasDemo, isMainCompany, updateBody, validateCompanyDraft, type CompanyEntry, type CompanyType } from '@/lib/smb-company-format';
import { SMB_CURRENCIES } from '@/lib/smb-format';

/** Create, select, edit and delete company profiles. Every company keeps its own currency, data, results, reports, connections and history. */
export default function SmbCompaniesScreen() {
  const lang = useSmbLang();
  const colors = useSmbColors();
  const { list, companies, active, refresh, loading, error } = useCompanies();
  const [msg, setMsg] = useState('');
  const [busy, setBusy] = useState(false);
  const NEW_DRAFT = { name: '', currency: '', industry: '', country: 'NO', companyType: 'smb' as CompanyType, sector: '' };
  const [draft, setDraft] = useState(NEW_DRAFT);
  const [creating, setCreating] = useState(false);
  const [editId, setEditId] = useState<string | null>(null);
  const [edit, setEdit] = useState({ name: '', currency: '', industry: '', country: '', companyType: 'smb' as CompanyType, sector: '' });
  const [delStep, setDelStep] = useState<string | null>(null);   // second confirmation step for a delete
  useFocusEffect(useCallback(() => { void refresh(); }, [refresh]));
  const currencies = list?.currencies?.length ? list.currencies : SMB_CURRENCIES;
  const countries = countryOptions(list?.countries);
  const run = async (fn: () => Promise<string | void>) => { setBusy(true); setMsg(''); try { const m = await fn(); if (m) setMsg(m); } catch (e) { setMsg(e instanceof Error ? e.message : 'Something went wrong.'); } finally { setBusy(false); } };
  const input = (value: string, onChange: (v: string) => void, placeholder: string) => <TextInput value={value} onChangeText={onChange} placeholder={placeholder} placeholderTextColor="#94a3b8" style={[smbStyles.input, { color: colors.text }]} />;

  const typePicker = (value: CompanyType, onChange: (t: CompanyType) => void) => <View style={{ gap: 4 }}>
    <View style={smbStyles.rowWrap}>{COMPANY_TYPES.map((t) => <SmbChip key={t.id} label={t.label} on={value === t.id} onPress={() => onChange(t.id)} />)}</View>
    <SmbText secondary small>{COMPANY_TYPES.find((t) => t.id === value)?.blurb}</SmbText></View>;
  const create = () => run(async () => {
    const problems = validateCompanyDraft(draft);
    if (problems.length) return problems.join(' ');
    const c = await createCompany(createBody(draft));
    await switchCompany(c.id);
    setDraft(NEW_DRAFT); setCreating(false);
    return `Created "${c.name}" and switched to it. It starts empty.${draft.companyType === 'listed' ? ' Open Listed company data to link it to a stock exchange listing.' : ''}`;
  });
  const save = () => run(async () => {
    const problems = validateCompanyDraft(edit, false);
    if (problems.length) return problems.join(' ');
    const cur = companies.find((x) => x.id === editId);
    if (cur && cur.companyType !== edit.companyType && !(await askConfirm('Change company type', typeSwitchText(cur.companyType, edit.companyType), 'Change type'))) return;
    await updateCompany(editId!, updateBody(edit)); setEditId(null); return 'Saved. All data of this company was kept.';
  });
  const del = (c: CompanyEntry) => run(async () => {
    if (delStep !== c.id) { setDelStep(c.id); return 'Press "Yes, delete this company" to confirm.'; }
    await removeCompany(c.id); setDelStep(null); return `"${c.name}" was deleted.`;
  });
  const demoAction = (kind: 'load' | 'reset' | 'remove') => run(async () => {
    const text = kind === 'load' ? DEMO_LOAD_TEXT : kind === 'reset' ? DEMO_RESET_TEXT : DEMO_REMOVE_TEXT;
    if (!(await askConfirm(kind === 'load' ? 'Load demo company' : kind === 'reset' ? 'Reset demo data' : 'Remove demo company', text, kind === 'remove' ? 'Remove' : 'Continue'))) return;
    if (kind === 'remove') { const wasActive = active?.demo; await smbDemoCompanyRemove(); if (wasActive) await setActiveCompany(null); await refresh(); return 'The demo company was removed.'; }
    const r = kind === 'load' ? await smbDemoCompanyLoad() : await smbDemoCompanyReset();
    await refresh(); await switchCompany(r.company.id);
    return kind === 'load' ? 'Demo company loaded and selected. Your real data was not touched.' : 'Demo data was reset to the original sample.';
  });
  const startEdit = (c: CompanyEntry) => { setEditId(c.id); setEdit({ name: c.name, currency: c.currency, industry: c.industry, country: c.country, companyType: c.companyType, sector: c.sector }); };

  return <SmbScreen title="Companies" lang={lang} busy={busy || loading}>
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}><SmbCompanyBar /></View>
    {error ? <SmbCard tone={Brand.negative}><SmbText color={Brand.negative}>{error}</SmbText><SmbButton label="Try again" onPress={() => void refresh()} /></SmbCard> : null}
    {msg ? <SmbCard tone={Brand.warning}><SmbText>{msg}</SmbText></SmbCard> : null}
    <SmbGrid>{companies.map((c) => {
      const isActive = c.id === active?.id;
      const main = isMainCompany(c, companies);
      return <SmbCard key={c.id} tone={isActive ? Brand.primary : undefined}>
        <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
          <SmbText bold>{c.name}</SmbText>{isActive ? <SmbBadge label="Active" color={Brand.primary} /> : null}<SmbBadge label={companyTypeShort(c.companyType)} color={typeBadgeColor(c.companyType)} />{c.demo ? <SmbBadge label="DEMO" color={Brand.warning} /> : null}{main ? <SmbBadge label="Main" color="#64748b" /> : null}
        </View>
        <SmbText secondary small>{[c.currency || 'No currency', c.country ? countryLabel(c.country) : 'No country', c.industry || 'No industry', c.sector ? `Sector: ${c.sector}` : ''].filter(Boolean).join(' · ')}</SmbText>
        {c.companyType === 'listed' ? <SmbText secondary small>{c.listing?.ticker ? `Listing: ${[c.listing.name, c.listing.ticker, c.listing.exchange].filter(Boolean).join(' · ')}` : 'Not linked to a listing yet.'}</SmbText> : null}
        {c.companyType === 'listed' && isActive ? <SmbButton label="Listed company data" tone="#7c3aed" onPress={() => router.push('/smb-listed' as never)} /> : null}
        {c.demo ? <SmbText secondary small>Fictional sample company. Kept apart from your real data.</SmbText> : null}
        <View style={smbStyles.rowWrap}>
          {!isActive ? <SmbButton label="Select" onPress={() => void run(async () => { await switchCompany(c.id); })} disabled={busy} /> : null}
          {!c.demo ? <SmbButton label={editId === c.id ? 'Close' : 'Edit'} tone="#0ea5e9" onPress={() => (editId === c.id ? setEditId(null) : startEdit(c))} /> : null}
          {c.demo ? <SmbButton label="Reset demo data" tone={Brand.warning} onPress={() => void demoAction('reset')} disabled={busy} /> : null}
          {c.demo ? <SmbButton label="Remove demo company" tone={Brand.negative} onPress={() => void demoAction('remove')} disabled={busy} /> : null}
          {canDeleteCompany(c, companies) ? <SmbButton label={delStep === c.id ? 'Yes, delete this company' : 'Delete'} tone={Brand.negative} onPress={() => void del(c)} disabled={busy} /> : null}
          {delStep === c.id ? <SmbButton label="Cancel" tone="#64748b" onPress={() => setDelStep(null)} /> : null}
        </View>
        {delStep === c.id ? <SmbText small color={Brand.negative}>{deleteWarning(c)}</SmbText> : null}
        {main ? <SmbText secondary small>The main company cannot be deleted.</SmbText> : null}
        {editId === c.id ? <View style={smbStyles.field}>
          <SmbText small bold>Company type</SmbText>{typePicker(edit.companyType, (t) => setEdit({ ...edit, companyType: t }))}
          <SmbText small bold>Sector (optional)</SmbText>{input(edit.sector, (v) => setEdit({ ...edit, sector: v }), 'For example Energy, Software, Retail')}
          <SmbText small bold>Name</SmbText>{input(edit.name, (v) => setEdit({ ...edit, name: v }), 'Company name')}
          <SmbText small bold>Industry</SmbText>{input(edit.industry, (v) => setEdit({ ...edit, industry: v }), 'For example Retail')}
          <SmbText small bold>Country</SmbText><View style={smbStyles.rowWrap}>{countries.map((k) => <SmbChip key={k} label={countryLabel(k)} on={edit.country === k} onPress={() => setEdit({ ...edit, country: k })} />)}</View>
          <SmbText small secondary>The currency is changed on the data page (it asks whether to relabel or convert saved amounts).</SmbText>
          <SmbButton label="Save changes" onPress={() => void save()} disabled={busy} tone={Brand.positive} />
        </View> : null}
      </SmbCard>;
    })}</SmbGrid>
    {companies.length >= (list?.max || 20) ? <SmbText secondary small>The limit of {list?.max || 20} companies is reached.</SmbText> : null}
    <SmbCard>
      <SmbText bold>New company</SmbText>
      {!creating ? <SmbButton label="Create a company" onPress={() => setCreating(true)} /> : <View style={smbStyles.field}>
        <SmbText small bold>Company type</SmbText>{typePicker(draft.companyType, (t) => setDraft({ ...draft, companyType: t }))}
          <SmbText small bold>Sector (optional)</SmbText>{input(draft.sector, (v) => setDraft({ ...draft, sector: v }), 'For example Energy, Software, Retail')}
        <SmbText small bold>Company name</SmbText>{input(draft.name, (v) => setDraft({ ...draft, name: v }), 'Company name')}
        <SmbText small bold>Currency (fixed per company)</SmbText><View style={smbStyles.rowWrap}>{currencies.map((k) => <SmbChip key={k} label={k} on={draft.currency === k} onPress={() => setDraft({ ...draft, currency: k })} />)}</View>
        <SmbText small bold>Industry (optional)</SmbText>{input(draft.industry, (v) => setDraft({ ...draft, industry: v }), 'For example Bakery')}
        <SmbText small bold>Country</SmbText><View style={smbStyles.rowWrap}>{countries.map((k) => <SmbChip key={k} label={countryLabel(k)} on={draft.country === k} onPress={() => setDraft({ ...draft, country: k })} />)}</View>
        <View style={smbStyles.rowWrap}><SmbButton label="Create company" onPress={() => void create()} disabled={busy} tone={Brand.positive} /><SmbButton label="Cancel" tone="#64748b" onPress={() => setCreating(false)} /></View>
      </View>}
    </SmbCard>
    {!hasDemo(companies) ? <SmbCard><SmbText bold>Demo company</SmbText><SmbText secondary small>{DEMO_LOAD_TEXT}</SmbText><SmbButton label="Load Complete Demo Company" tone={Brand.warning} onPress={() => void demoAction('load')} disabled={busy} /></SmbCard>
      : null}
  </SmbScreen>;
}
