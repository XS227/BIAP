import { useCallback, useState } from 'react';
import { Pressable, TextInput, View } from 'react-native';
import { useFocusEffect, useLocalSearchParams } from 'expo-router';
import * as DocumentPicker from 'expo-document-picker';
import * as FileSystem from 'expo-file-system/legacy';
import { Brand } from '@/constants/theme';
import { SmbButton, SmbCard, SmbChip, SmbGrid, SmbScreen, SmbText, smbStyles, useSmbColors, useSmbLang } from '@/components/smb-ui';
import { smbDelete, smbDemo, smbExtractPdf, smbGetDataset, smbGetProfile, smbPutFile, smbPutProfile, smbPutRows, smbSpec, smbSuggestions, type PutResult, type SavedDataset, type SmbProfile } from '@/lib/smb-api';
import { advancedColumns, buildRows, confirmedPdfRow, FIELD_HELP, groupColumns, groupInput, isNumericKind, localProblems, pdfCanSave, pdfToDraft, readableField, stripInput, suggestionText, visibleColumns, type PdfProposal, type SmbModuleSpec, type Suggestion } from '@/lib/smb-format';
import { smbText } from '@/lib/smb-i18n';
import { entryMode, entryModule } from '@/lib/analysis-paths';

type Mode = 'form' | 'file' | 'pdf';

/** Small business > Enter data (More). Type rows, upload CSV/Excel, or read a PDF statement and confirm each figure. Nothing from a PDF is saved before the user confirms. */
export default function SmbDataScreen() {
  const lang = useSmbLang();
  const colors = useSmbColors();
  const t = (k: Parameters<typeof smbText>[1]) => smbText(lang, k);
  const [specs, setSpecs] = useState<SmbModuleSpec[]>([]);
  const params = useLocalSearchParams<{ module?: string; mode?: string }>();   // deep links from the path screens: /smb-data?module=risk&mode=file
  const [moduleId, setModuleId] = useState(() => entryModule(params.module));
  const [mode, setMode] = useState<Mode>(() => entryMode(params.mode, entryModule(params.module)));
  const [forms, setForms] = useState<Record<string, string>[]>([{}]);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [problems, setProblems] = useState<string[]>([]);
  const [checked, setChecked] = useState<PutResult | null>(null);
  const [file, setFile] = useState<{ name: string; b64: string } | null>(null);
  const [pdf, setPdf] = useState<PdfProposal | null>(null);
  const [pdfVals, setPdfVals] = useState<Record<string, string>>({});
  const [pdfPeriod, setPdfPeriod] = useState('');
  const [pdfCurrency, setPdfCurrency] = useState('');
  const [pdfConfirmed, setPdfConfirmed] = useState(false);
  const [saved, setSaved] = useState<SavedDataset | null>(null);
  const [profile, setProfile] = useState<SmbProfile>({});
  const [advanced, setAdvanced] = useState(false);
  const [isDemo, setIsDemo] = useState(false);
  const [sugg, setSugg] = useState<Record<number, Suggestion[]>>({});
  const [help, setHelp] = useState<Record<string, boolean>>({});
  const [confirmDelete, setConfirmDelete] = useState(false);

  /** Rows as text for the form (what the user saved), so a saved module can be edited instead of retyped. */
  const toForm = (rows: Record<string, any>[]) => rows.map((r) => Object.fromEntries(Object.entries(r).map(([k, v]) => [k, v === null || v === undefined ? '' : String(v)])));
  const loadSaved = async (id: string, fill: boolean) => {
    try { const d = await smbGetDataset(id, lang); setSaved(d); if (fill) { setForms(toForm(d.rows)); setMode('form'); setChecked(null); setProblems([]); setMsg(t('editSaved')); } }
    catch { setSaved(null); }
  };
  const loadDemo = () => run(async () => {
    if (saved && saved.source !== 'demo') { setMsg('Real data is saved for this module. Sample data is never mixed with it: delete the real data first if you want the sample.'); return; }
    const d = await smbDemo(moduleId, lang); setForms(toForm(d.rows)); setIsDemo(true); setAdvanced(true); setMode('form'); setChecked(null); setProblems([]); setSugg({}); setMsg(`${t('demoLoaded')} — SAMPLE DATA (fictional). It is saved as sample and kept apart from your real data.`);
  });
  const loadProfile = () => { smbGetProfile(lang).then((r) => setProfile(r.profile || {})).catch(() => undefined); };
  const setCurrency = (cur: string) => run(async () => { const r = await smbPutProfile({ ...profile, currency: cur }, lang); setProfile(r.profile); });
  /** Reusable figures for the typed period (same definition, period and currency). Shown with their source; applied only when the user taps. Never for sample data. */
  const askSuggestions = (i: number, period: string) => {
    if (isDemo || !/^\d{4}(-\d{2})?$/.test(period.trim())) { setSugg((s) => ({ ...s, [i]: [] })); return; }
    smbSuggestions(moduleId, period.trim(), lang).then((r) => setSugg((s) => ({ ...s, [i]: r.suggestions }))).catch(() => undefined);
  };

  useFocusEffect(useCallback(() => { loadProfile(); }, [])); // eslint-disable-line react-hooks/exhaustive-deps
  useFocusEffect(useCallback(() => { smbSpec(lang).then((r) => setSpecs(r.modules)).catch((e) => setMsg(e instanceof Error ? e.message : t('serverError'))); }, [lang]));   // eslint-disable-line react-hooks/exhaustive-deps
  useFocusEffect(useCallback(() => { void loadSaved(moduleId, false); }, [moduleId]));   // eslint-disable-line react-hooks/exhaustive-deps
  const spec = specs.find((m) => m.id === moduleId);
  const run = async (fn: () => Promise<void>) => { setBusy(true); setMsg(''); try { await fn(); } catch (e) { setMsg(e instanceof Error ? e.message : t('serverError')); } finally { setBusy(false); } };
  const reset = () => { setIsDemo(false); setSugg({}); setConfirmDelete(false); setForms([{}]); setChecked(null); setProblems([]); setFile(null); setPdf(null); setPdfVals({}); setPdfConfirmed(false); setMsg(''); };
  const describe = (r: PutResult) => [
    ...(r.missingColumns.length ? [`${t('missingColumns')}: ${r.missingColumns.map(readableField).join(', ')}`] : []),
    ...r.issues.map((i) => `${i.row ? `Row ${i.row}: ` : ''}${i.column ? `${readableField(String(i.column))}: ` : ''}${i.message || ''}`.trim()),
  ];

  // ---- manual form
  const rows = buildRows(forms);
  const checkForm = () => { const p = spec ? localProblems(spec, rows, profile.currency ? ['currency'] : []) : []; setProblems(p); if (p.length) return; void run(async () => { const r = await smbPutRows(moduleId, rows, { dryRun: true }, lang); setChecked(r); setProblems(describe(r)); }); };
  const saveForm = () => run(async () => { const r = await smbPutRows(moduleId, rows, isDemo ? { source: 'demo' } : {}, lang); setChecked(r); setProblems(describe(r)); if (r.saved) { setMsg(isDemo ? 'Saved as SAMPLE data.' : t('savedOk')); setIsDemo(false); setChecked(null); await loadSaved(moduleId, false); } });

  // ---- CSV / Excel
  const pickFile = () => run(async () => {
    const r = await DocumentPicker.getDocumentAsync({ type: ['text/csv', 'text/comma-separated-values', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', '*/*'], copyToCacheDirectory: true });
    if (r.canceled || !r.assets?.[0]) return;
    const a = r.assets[0];
    const b64 = await FileSystem.readAsStringAsync(a.uri, { encoding: FileSystem.EncodingType.Base64 });
    setFile({ name: a.name || 'data', b64 });
    const res = await smbPutFile(moduleId, a.name || 'data', b64, true, lang);
    setChecked(res); setProblems(describe(res));
  });
  const saveFile = () => file && run(async () => { const r = await smbPutFile(moduleId, file.name, file.b64, false, lang); setChecked(r); setProblems(describe(r)); if (r.saved) { setMsg(t('savedOk')); setFile(null); setChecked(null); await loadSaved(moduleId, true); } });

  // ---- PDF (risk module only: annual accounts)
  const pickPdf = () => run(async () => {
    const r = await DocumentPicker.getDocumentAsync({ type: ['application/pdf'], copyToCacheDirectory: true });
    if (r.canceled || !r.assets?.[0]) return;
    const b64 = await FileSystem.readAsStringAsync(r.assets[0].uri, { encoding: FileSystem.EncodingType.Base64 });
    const p = await smbExtractPdf(b64, lang);
    const d = pdfToDraft(p);
    setPdf(p); setPdfVals(d.values); setPdfCurrency(d.currency || profile.currency || ''); setPdfPeriod(''); setPdfConfirmed(false);
  });
  const requiredRisk = (specs.find((m) => m.id === 'risk')?.columns || []).filter((c) => c.required).map((c) => c.name);
  const pdfRow = confirmedPdfRow(pdfVals, pdfPeriod, pdfCurrency);
  const pdfBlockers = pdfCanSave(pdfRow, requiredRisk, pdfConfirmed);
  const savePdf = () => run(async () => { const r = await smbPutRows('risk', [pdfRow], { source: 'pdf', confirmed: true }, lang); setProblems(describe(r)); if (r.saved) { setMsg(t('savedOk')); setPdf(null); setPdfConfirmed(false); await loadSaved('risk', false); } });
  const draft = pdf ? pdfToDraft(pdf) : null;

  const input = (value: string, onChange: (v: string) => void, placeholder?: string) =>
    <TextInput value={value} onChangeText={onChange} placeholder={placeholder} placeholderTextColor="#94a3b8" autoCapitalize="none" autoCorrect={false} style={[smbStyles.input, { color: colors.text }]} />;

  return <SmbScreen title={t('dataTitle')} lang={lang} busy={busy}>
    {msg ? <SmbCard tone={Brand.warning}><SmbText>{msg}</SmbText></SmbCard> : null}
    <SmbCard>
      <SmbText bold>Company profile · currency{profile.currency ? `: ${profile.currency}` : ' (not set)'}</SmbText>
      <SmbText small secondary>Asked once. Every module uses it; you never type the currency again.</SmbText>
      <View style={smbStyles.rowWrap}>{['NOK', 'SEK', 'DKK', 'EUR'].map((c) => <SmbChip key={c} label={c} on={profile.currency === c} onPress={() => void setCurrency(c)} />)}</View>
    </SmbCard>
    <SmbCard>
      <SmbText bold>{t('chooseModule')}</SmbText>
      <View style={smbStyles.rowWrap}>{specs.map((m) => <SmbChip key={m.id} label={m.title.en} on={m.id === moduleId} onPress={() => { setModuleId(m.id); reset(); setSaved(null); setAdvanced(false); if (m.id !== 'risk' && mode === 'pdf') setMode('form'); }} />)}</View>
      {spec ? <SmbText small secondary>{spec.purpose.en}</SmbText> : null}
      {saved?.source === 'demo' ? <SmbText small bold color="#7c3aed">SAMPLE DATA saved here (fictional). Saving real data replaces it.</SmbText> : null}
      {saved ? <SmbText small>{t('savedInfo')}: {saved.rows.length} · {String(saved.source || '—')}{saved.savedAt ? ` · ${t('savedOnDate')} ${String(saved.savedAt).slice(0, 10)}` : ''}</SmbText> : <SmbText small secondary>{t('noDataForModule')}</SmbText>}
      <View style={smbStyles.rowWrap}>
        {saved ? <SmbButton label="Edit saved data" onPress={() => void loadSaved(moduleId, true)} tone="#0ea5e9" /> : null}
        <SmbButton label={t('loadDemo')} onPress={() => void loadDemo()} disabled={busy} tone="#7c3aed" />
        {saved && !confirmDelete ? <SmbButton label="Delete saved data" tone="#dc2626" onPress={() => setConfirmDelete(true)} /> : null}
        {saved && confirmDelete ? <>
          <SmbText small color="#dc2626">Delete the saved {spec?.title.en || moduleId} data ({saved.rows.length} rows)? This cannot be undone.</SmbText>
          <SmbButton label="Yes, delete" tone="#dc2626" onPress={() => void run(async () => { await smbDelete(moduleId, lang); setSaved(null); setForms([{}]); setConfirmDelete(false); setMsg('Saved data deleted.'); })} />
          <SmbButton label="Cancel" tone="#64748b" onPress={() => setConfirmDelete(false)} />
        </> : null}
      </View>
    </SmbCard>
    <SmbCard>
      <SmbText bold>{t('howTo')}</SmbText>
      <View style={smbStyles.rowWrap}>
        <SmbChip label={t('modeForm')} on={mode === 'form'} onPress={() => { setMode('form'); reset(); }} />
        <SmbChip label={t('modeFile')} on={mode === 'file'} onPress={() => { setMode('file'); reset(); }} />
        {moduleId === 'risk' ? <SmbChip label={t('modePdf')} on={mode === 'pdf'} onPress={() => { setMode('pdf'); reset(); }} /> : null}
      </View>
    </SmbCard>

    {mode === 'form' && spec ? <>
      <SmbCard>
        <View style={smbStyles.rowWrap}>
          <SmbChip label="Basic" on={!advanced} onPress={() => setAdvanced(false)} />
          <SmbChip label={`Advanced (${advancedColumns(spec, profile.currency).length} more fields)`} on={advanced} onPress={() => setAdvanced(true)} />
        </View>
        <SmbText small secondary>{advanced ? 'Basic fields plus optional details. Leave any optional field empty: it is never treated as zero.' : 'Only what the first analysis needs. Open Advanced for optional details.'}</SmbText>
        {isDemo ? <SmbText small bold color="#7c3aed">SAMPLE DATA (fictional): saved as sample, kept apart from your real data.</SmbText> : null}
        {spec.id === 'risk' && !profile.currency ? <SmbText small color="#dc2626">Choose the company currency above first.</SmbText> : null}
      </SmbCard>
      <SmbGrid>{forms.map((f, i) => <SmbCard key={i}>
        <View style={smbStyles.rowBetween}><SmbText bold>{t('row')} {i + 1}</SmbText></View>
        {groupColumns(spec.id, visibleColumns(spec, advanced, profile.currency)).map((g) => <View key={g.title || 'all'}>
          {g.title ? <SmbText small bold secondary>{g.title}</SmbText> : null}
          {g.cols.map((c) => {
            const hk = `${i}:${c.name}`;
            const value = f[c.name] || '';
            const tip = FIELD_HELP[c.name];
            return <View key={c.name} style={smbStyles.field}>
              <Pressable accessibilityRole="button" onPress={() => setHelp({ ...help, [hk]: !help[hk] })}><SmbText small bold>{readableField(c.name)}{c.required ? ' *' : ''}  ⓘ</SmbText></Pressable>
              {input(isNumericKind(c.kind) ? groupInput(value) : value, (v) => {
                const nv = isNumericKind(c.kind) ? stripInput(v) : v;
                setForms(forms.map((x, k) => k === i ? { ...x, [c.name]: nv } : x));
                if (c.name === 'period') askSuggestions(i, nv);
              }, c.example === null || c.example === undefined ? '' : String(c.example))}
              {help[hk] ? <SmbText small secondary>{c.description.en}{tip ? ` ${tip}` : ''}{c.unlocks ? ` Adds: ${c.unlocks}.` : ''}</SmbText> : null}
              {(sugg[i] || []).filter((x) => !isDemo && x.field === c.name && !value && x.fromPeriod === f.period?.trim() && !!x.currency && x.currency === (f.currency || profile.currency)).map((x) => <Pressable key={x.field} accessibilityRole="button" onPress={() => setForms(forms.map((y, k) => k === i ? { ...y, [c.name]: String(x.value) } : y))}>
                <SmbText small color={Brand.primary}>Use saved value → {suggestionText(x, (id) => specs.find((m) => m.id === id)?.title.en || id)}</SmbText></Pressable>)}
            </View>;
          })}
        </View>)}
        {forms.length > 1 ? <SmbButton label={t('removeRow')} tone="#64748b" onPress={() => setForms(forms.filter((_, k) => k !== i))} /> : null}
      </SmbCard>)}</SmbGrid>
      <View style={smbStyles.rowWrap}>
        <SmbButton label={t('addRow')} tone="#0ea5e9" onPress={() => setForms([...forms, {}])} />
        <SmbButton label={busy ? t('checking') : t('check')} onPress={checkForm} disabled={busy} />
      </View>
      <SaveBox checked={checked} problems={problems} onSave={saveForm} busy={busy} lang={lang} />
    </> : null}

    {mode === 'file' && spec ? <SmbCard>
      <SmbText small secondary>{t('fileHelp')}</SmbText>
      <SmbButton label={t('pickFile')} onPress={pickFile} disabled={busy} />
      {file ? <SmbText small>{t('fileChosen')}: {file.name}</SmbText> : null}
      <SaveBox checked={checked} problems={problems} onSave={saveFile} busy={busy} lang={lang} />
    </SmbCard> : null}

    {mode === 'pdf' && moduleId === 'risk' ? <>
      <SmbCard><SmbText small secondary>{t('pdfHelp')}</SmbText><SmbButton label={busy ? t('pdfReading') : t('pickPdf')} onPress={pickPdf} disabled={busy} /></SmbCard>
      {pdf && draft ? <SmbCard tone={Brand.warning}>
        <SmbText bold>{t('pdfConfirmTitle')}</SmbText>
        <SmbText small secondary>{t('pdfConfirmHelp')}</SmbText>
        {draft.scale !== 1 ? <SmbText small>{t('pdfScale')} (×{draft.scale})</SmbText> : null}
        {pdf.method === 'ocr' ? <SmbText small color="#d97706">{t('pdfLowConfidence')}</SmbText> : null}
        <View style={smbStyles.field}><SmbText small bold>{t('period')} *</SmbText>{input(pdfPeriod, setPdfPeriod, '2025')}</View>
        <View style={smbStyles.field}><SmbText small bold>{t('currency')} *</SmbText>{input(pdfCurrency, setPdfCurrency, 'NOK / SEK / DKK / EUR')}</View>
        {Object.keys(draft.values).map((name) => <View key={name} style={smbStyles.field}>
          <SmbText small bold>{readableField(name)}{requiredRisk.includes(name) ? ' *' : ''}</SmbText>
          {input(pdfVals[name] || '', (v) => setPdfVals({ ...pdfVals, [name]: v }))}
          {draft.flags[name]?.ambiguous ? <SmbText small color="#dc2626">{t('pdfAmbiguous')}</SmbText> : null}
          <SmbText small secondary>{t('pdfFromLine')}: “{draft.flags[name]?.line}”</SmbText>
        </View>)}
        {pdf.stillMissing.length ? <SmbText small bold>{t('pdfStillMissing')}</SmbText> : null}
        {pdf.stillMissing.map((name) => <View key={name} style={smbStyles.field}><SmbText small bold>{readableField(name)}{requiredRisk.includes(name) ? ' *' : ''}</SmbText>{input(pdfVals[name] || '', (v) => setPdfVals({ ...pdfVals, [name]: v }))}</View>)}
        {pdf.notes.map((n, i) => <SmbText key={i} small secondary>{n}</SmbText>)}
        <View style={smbStyles.rowWrap}><SmbChip label={`${pdfConfirmed ? '☑' : '☐'} ${t('pdfConfirmCheckbox')}`} on={pdfConfirmed} onPress={() => setPdfConfirmed(!pdfConfirmed)} /></View>
        {pdfBlockers.map((b, i) => <SmbText key={i} small color="#dc2626">{b}</SmbText>)}
        {problems.map((b, i) => <SmbText key={`p${i}`} small color="#dc2626">{b}</SmbText>)}
        <SmbButton label={busy ? t('saving') : t('pdfConfirmSave')} onPress={savePdf} disabled={busy || pdfBlockers.length > 0} tone={Brand.positive} />
      </SmbCard> : null}
    </> : null}
  </SmbScreen>;
}

function SaveBox({ checked, problems, onSave, busy, lang }: { checked: PutResult | null; problems: string[]; onSave: () => void; busy: boolean; lang: ReturnType<typeof useSmbLang> }) {
  if (!checked && problems.length === 0) return null;
  const ok = Boolean(checked?.ok) && problems.length === 0;
  return <SmbCard tone={ok ? Brand.positive : Brand.warning}>
    <SmbText bold>{ok ? smbText(lang, 'checkedOk') : smbText(lang, 'checkedProblems')}</SmbText>
    {checked?.unknownColumns?.length ? <SmbText small secondary>{smbText(lang, 'unknownColumns')}: {checked.unknownColumns.join(', ')}</SmbText> : null}
    {problems.map((p, i) => <SmbText key={i} small color="#dc2626">{p}</SmbText>)}
    {ok ? <SmbButton label={busy ? smbText(lang, 'saving') : smbText(lang, 'save')} onPress={onSave} disabled={busy} tone={Brand.positive} /> : null}
  </SmbCard>;
}
