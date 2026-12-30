import { useCallback, useEffect, useRef, useState } from 'react';
import { Pressable, TextInput, View } from 'react-native';
import { router, useFocusEffect, useLocalSearchParams } from 'expo-router';
import * as DocumentPicker from 'expo-document-picker';
import * as FileSystem from 'expo-file-system/legacy';
import { Brand } from '@/constants/theme';
import { SmbDateField } from '@/components/smb-date-field';
import { SmbButton, SmbCard, SmbChip, SmbGrid, SmbScreen, SmbText, smbStyles, useSmbColors, useSmbLang } from '@/components/smb-ui';
import { SmbError, smbDelete, smbDemo, smbExtractPdf, smbGetDataset, smbGetProfile, smbList, type DatasetSummary, smbPutFile, smbPutProfile, smbPutRows, smbSpec, smbSuggestions, type PutResult, type SavedDataset, type SmbProfile } from '@/lib/smb-api';
import { advancedColumns, buildRows, confirmedPdfRow, currencyConflict, currencyPutBody, describeCurrencyDecision, keyboardFor, manageRows, periodGranularity, rowTitle, sanitizeNumber, SMB_CURRENCIES, toggleSign, FIELD_HELP, groupColumns, groupInput, isNumericKind, localProblems, pdfCanSave, pdfToDraft, readableField, stripInput, suggestionText, visibleColumns, type PdfProposal, type SmbModuleSpec, type Suggestion } from '@/lib/smb-format';
import { smbText } from '@/lib/smb-i18n';
import { entryMode, entryModule } from '@/lib/analysis-paths';
import { useCompanyVersion } from '@/lib/smb-company';
import { SmbCompanyBar } from '@/components/smb-company-bar';

type Mode = 'form' | 'file' | 'pdf';

/** Small business > Enter data (More). Type rows, upload CSV/Excel, or read a PDF statement and confirm each figure. Nothing from a PDF is saved before the user confirms. */
export default function SmbDataScreen() {
  const lang = useSmbLang();
  const colors = useSmbColors();
  const t = (k: Parameters<typeof smbText>[1]) => smbText(lang, k);
  const [specs, setSpecs] = useState<SmbModuleSpec[]>([]);
  const params = useLocalSearchParams<{ module?: string; mode?: string }>();   // ?module= from the module pages; &mode= from the path screens
  const [moduleId, setModuleId] = useState(() => (typeof params.module === 'string' && params.module ? params.module : entryModule(params.module)));
  const [mode, setMode] = useState<Mode>(() => entryMode(params.mode, typeof params.module === 'string' && params.module ? params.module : entryModule(params.module)));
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
  const [currencies, setCurrencies] = useState<string[]>(SMB_CURRENCIES);
  const [curAsk, setCurAsk] = useState<{ to: string; datasets: string[] } | null>(null);
  const [rate, setRate] = useState('');
  const [manageOpen, setManageOpen] = useState(false);
  const [manage, setManage] = useState<Record<string, DatasetSummary>>({});
  const [confirmDel, setConfirmDel] = useState<string | null>(null);   // module id, or '*sample' for all sample data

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
  const loadProfile = () => { smbGetProfile(lang).then((r) => { setProfile(r.profile || {}); if (r.currencies?.length) setCurrencies(r.currencies); }).catch(() => undefined); };
  const loadManage = () => { smbList(lang).then((r) => setManage(r.datasets || {})).catch(() => setManage({})); };
  /** Currency lives in the company profile only. When saved data exists the server refuses a silent change (409): the user must choose relabel or convert. */
  const putCurrency = (cur: string, decision?: { action: 'relabel' } | { action: 'convert'; rate: string }) => run(async () => {
    const b = currencyPutBody({ companyName: profile.companyName, market: profile.market }, cur, decision);
    if ('error' in b) { setMsg(b.error); return; }
    try {
      const r = await smbPutProfile(b.body as any, lang);
      setProfile(r.profile); setCurAsk(null); setRate('');
      if (decision) setMsg(decision.action === 'convert' ? `Saved amounts were converted to ${cur} with your rate.` : `Saved amounts were relabelled as ${cur}. The figures were NOT converted.`);
      loadManage();
    } catch (e) {
      const c = e instanceof SmbError ? currencyConflict(e.status, e.body) : null;
      if (c) { setCurAsk({ to: cur, datasets: c.datasets }); return; }
      throw e;
    }
  });
  const setCurrency = (cur: string) => { if (cur === profile.currency) return; setCurAsk(null); void putCurrency(cur); };
  /** Reusable figures for the typed period (same definition, period and currency). Shown with their source; applied only when the user taps. Never for sample data. */
  const askSuggestions = (i: number, period: string) => {
    if (isDemo || !/^\d{4}(-\d{2})?$/.test(period.trim())) { setSugg((s) => ({ ...s, [i]: [] })); return; }
    smbSuggestions(moduleId, period.trim(), lang).then((r) => setSugg((s) => ({ ...s, [i]: r.suggestions }))).catch(() => undefined);
  };

  const cVersion = useCompanyVersion();
  const cFirst = useRef(true);
  // A different company was selected: drop everything typed or loaded for the previous one.
  useEffect(() => { if (cFirst.current) { cFirst.current = false; return; } setForms([{}]); setFile(null); setPdf(null); setPdfVals({}); setPdfConfirmed(false); setSaved(null); setChecked(null); setProblems([]); setMsg(''); setManage({}); setSugg({}); setIsDemo(false); setCurAsk(null); }, [cVersion]);
  useFocusEffect(useCallback(() => { loadProfile(); loadManage(); }, [cVersion])); // eslint-disable-line react-hooks/exhaustive-deps
  useFocusEffect(useCallback(() => { smbSpec(lang).then((r) => setSpecs(r.modules)).catch((e) => setMsg(e instanceof Error ? e.message : t('serverError'))); }, [lang, cVersion]));   // eslint-disable-line react-hooks/exhaustive-deps
  useFocusEffect(useCallback(() => { void loadSaved(moduleId, false); }, [moduleId, cVersion]));   // eslint-disable-line react-hooks/exhaustive-deps
  const spec = specs.find((m) => m.id === moduleId);
  const run = async (fn: () => Promise<void>) => { setBusy(true); setMsg(''); try { await fn(); } catch (e) { setMsg(e instanceof Error ? e.message : t('serverError')); } finally { setBusy(false); } };
  const reset = () => { setIsDemo(false); setSugg({}); setForms([{}]); setChecked(null); setProblems([]); setFile(null); setPdf(null); setPdfVals({}); setPdfConfirmed(false); setMsg(''); };
  const describe = (r: PutResult) => [
    ...(r.missingColumns.length ? [`${t('missingColumns')}: ${r.missingColumns.map(readableField).join(', ')}`] : []),
    ...r.issues.map((i) => `${i.row ? `Row ${i.row}: ` : ''}${i.column ? `${readableField(String(i.column))}: ` : ''}${i.message || ''}`.trim()),
  ];

  // ---- manual form
  const rows = buildRows(forms);
  /** Run analysis = the same validation as before (local, then the server dry run); only when both pass are the rows saved and the results opened. Problems stop it: nothing is saved. */
  const runAnalysis = () => {
    const p = spec ? localProblems(spec, rows, profile.currency ? ['currency'] : []) : [];
    setProblems(p); setChecked(null); if (p.length) return;
    void run(async () => {
      const dry = await smbPutRows(moduleId, rows, { dryRun: true }, lang);
      if (!dry.ok) { setChecked(dry); setProblems(describe(dry)); return; }
      const r = await smbPutRows(moduleId, rows, isDemo ? { source: 'demo' } : {}, lang);
      setChecked(r); setProblems(describe(r));
      if (r.saved) { setMsg(isDemo ? 'Saved as SAMPLE data.' : t('savedOk')); setIsDemo(false); setChecked(null); await loadSaved(moduleId, false); router.push(`/smb-results?module=${encodeURIComponent(moduleId)}&view=both` as any); }
    });
  };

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

  const input = (value: string, onChange: (v: string) => void, placeholder?: string, kind = 'text') =>
    <TextInput value={value} onChangeText={onChange} placeholder={placeholder} placeholderTextColor="#94a3b8" autoCapitalize="none" autoCorrect={false} keyboardType={keyboardFor(kind)} inputMode={kind === 'int' ? 'numeric' : kind === 'number' ? 'decimal' : undefined} style={[smbStyles.input, tight, { color: colors.text }]} />;
  const tight = { minHeight: 40, paddingVertical: 6 };
  const titleOf = (id: string) => specs.find((m) => m.id === id)?.title.en || id;
  const manageList = manageRows(manage, titleOf);
  const deleteModule = (id: string) => run(async () => { await smbDelete(id, lang); setConfirmDel(null); setMsg(`${titleOf(id)}: saved data deleted.`); if (id === moduleId) { setSaved(null); setForms([{}]); } loadManage(); });
  const removeSample = () => run(async () => { for (const r of manageList.filter((x) => x.sample)) await smbDelete(r.module, lang); setConfirmDel(null); setMsg('Sample data removed. Your real data was not touched.'); if (saved?.source === 'demo') { setSaved(null); setForms([{}]); } loadManage(); });

  return <SmbScreen title={t('dataTitle')} lang={lang} busy={busy}>
    <SmbCompanyBar />
    {msg ? <SmbCard tone={Brand.warning}><SmbText>{msg}</SmbText></SmbCard> : null}
    <SmbCard>
      <SmbText bold>Company profile · currency{profile.currency ? `: ${profile.currency}` : ' (not set)'}</SmbText>
      <SmbText small secondary>The one place the currency is set. Every module uses it. Changing it never alters saved figures unless you confirm below.</SmbText>
      <View style={smbStyles.rowWrap}>{currencies.map((c) => <SmbChip key={c} label={c} on={profile.currency === c} onPress={() => setCurrency(c)} />)}</View>
      {curAsk ? <View style={{ gap: 6 }}>
        <SmbText bold color="#dc2626">You have saved data in {profile.currency || 'another currency'}{curAsk.datasets.length ? ` (${curAsk.datasets.map(titleOf).join(', ')})` : ''}. How should it be treated when the currency becomes {curAsk.to}?</SmbText>
        <SmbText small>{describeCurrencyDecision(profile.currency, curAsk.to).relabel}</SmbText>
        <SmbButton label={t('currencyRelabel')} tone="#d97706" disabled={busy} onPress={() => void putCurrency(curAsk.to, { action: 'relabel' })} />
        <SmbText small>{describeCurrencyDecision(profile.currency, curAsk.to).convert}</SmbText>
        <TextInput value={rate} onChangeText={(v) => setRate(v.replace(/[^0-9.,]/g, ''))} placeholder={`Rate: 1 ${profile.currency || 'old'} = ? ${curAsk.to}`} placeholderTextColor="#94a3b8" keyboardType="decimal-pad" inputMode="decimal" style={[smbStyles.input, tight, { color: colors.text }]} />
        <SmbButton label={t('currencyConvert')} tone="#0ea5e9" disabled={busy} onPress={() => void putCurrency(curAsk.to, { action: 'convert', rate })} />
        <SmbButton label={t('currencyCancel')} tone="#64748b" onPress={() => { setCurAsk(null); setRate(''); }} />
      </View> : null}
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
      </View>
    </SmbCard>
    <SmbCard>
      <Pressable accessibilityRole="button" onPress={() => { const o = !manageOpen; setManageOpen(o); if (o) loadManage(); }}><SmbText bold>{manageOpen ? '▾' : '▸'} {t('manageData')}</SmbText></Pressable>
      {manageOpen ? <View style={{ gap: 6 }}>
        <SmbText small secondary>{t('manageDataSub')}</SmbText>
        {manageList.length === 0 ? <SmbText small secondary>{t('noDataForModule')}</SmbText> : null}
        {manageList.map((r) => <View key={r.module} style={{ gap: 4 }}>
          <SmbText small bold>{r.title}{r.sample ? ' · SAMPLE DATA' : ''}</SmbText>
          <SmbText small secondary>{r.rows} {r.rows === 1 ? 'row' : 'rows'} · {r.source}{r.savedOn ? ` · ${t('savedOnDate')} ${r.savedOn}` : ''}</SmbText>
          {confirmDel === r.module ? <View style={smbStyles.rowWrap}>
            <SmbText small color="#dc2626">Delete the saved {r.title} data ({r.rows} rows)? This cannot be undone.</SmbText>
            <SmbButton label="Yes, delete" tone="#dc2626" disabled={busy} onPress={() => void deleteModule(r.module)} />
            <SmbButton label="Cancel" tone="#64748b" onPress={() => setConfirmDel(null)} />
          </View> : <SmbButton label={`Delete ${r.title}`} tone="#dc2626" onPress={() => setConfirmDel(r.module)} />}
        </View>)}
        {manageList.some((r) => r.sample) ? (confirmDel === '*sample' ? <View style={smbStyles.rowWrap}>
          <SmbText small color="#dc2626">Remove all sample data? Real data is not touched. This cannot be undone.</SmbText>
          <SmbButton label="Yes, remove sample data" tone="#dc2626" disabled={busy} onPress={() => void removeSample()} />
          <SmbButton label="Cancel" tone="#64748b" onPress={() => setConfirmDel(null)} />
        </View> : <SmbButton label={t('removeSample')} tone="#7c3aed" onPress={() => setConfirmDel('*sample')} />) : null}
      </View> : null}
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
        <View style={smbStyles.rowBetween}><SmbText bold>{rowTitle(moduleId, f)}</SmbText></View>
        {groupColumns(spec.id, visibleColumns(spec, advanced, profile.currency)).map((g) => <View key={g.title || 'all'}>
          {g.title ? <SmbText small bold secondary>{g.title}</SmbText> : null}
          {g.cols.map((c) => {
            const hk = `${i}:${c.name}`;
            const value = f[c.name] || '';
            const tip = FIELD_HELP[c.name];
            return <View key={c.name} style={smbStyles.field}>
              <Pressable accessibilityRole="button" onPress={() => setHelp({ ...help, [hk]: !help[hk] })}><SmbText small bold>{readableField(c.name)}{c.required ? ' *' : ''}  ⓘ</SmbText></Pressable>
              {c.kind === 'period' ? <SmbDateField label="" granularity={periodGranularity(moduleId)} value={value} onChange={(v) => { setForms(forms.map((x, k) => k === i ? { ...x, [c.name]: v } : x)); askSuggestions(i, v); }} />
                : isNumericKind(c.kind) ? <View style={{ flexDirection: 'row', gap: 6, alignItems: 'center' }}>
                  <View style={{ flex: 1 }}>{input(groupInput(value), (v) => setForms(forms.map((x, k) => k === i ? { ...x, [c.name]: sanitizeNumber(stripInput(v), c.kind === 'int') } : x)), c.example === null || c.example === undefined ? '' : String(c.example), c.kind)}</View>
                  {c.kind === 'number' ? <Pressable accessibilityRole="button" accessibilityLabel="Change sign" onPress={() => setForms(forms.map((x, k) => k === i ? { ...x, [c.name]: toggleSign(x[c.name] || '') } : x))} style={[smbStyles.input, { minHeight: 40, paddingVertical: 6, justifyContent: 'center' }]}><SmbText bold>±</SmbText></Pressable> : null}
                </View>
                : input(value, (v) => setForms(forms.map((x, k) => k === i ? { ...x, [c.name]: v } : x)), c.example === null || c.example === undefined ? '' : String(c.example))}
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
        <SmbButton label={busy ? t('analysing') : t('runAnalysis')} onPress={runAnalysis} disabled={busy} tone={Brand.positive} />
      </View>
      <SaveBox checked={checked} problems={problems} busy={busy} lang={lang} />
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
        <View style={smbStyles.field}><SmbDateField label={t('period')} required granularity="year" value={pdfPeriod} onChange={setPdfPeriod} /></View>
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

function SaveBox({ checked, problems, onSave, busy, lang }: { checked: PutResult | null; problems: string[]; onSave?: () => void; busy: boolean; lang: ReturnType<typeof useSmbLang> }) {
  if (!checked && problems.length === 0) return null;
  const ok = Boolean(checked?.ok) && problems.length === 0;
  return <SmbCard tone={ok ? Brand.positive : Brand.warning}>
    <SmbText bold>{ok ? smbText(lang, 'checkedOk') : smbText(lang, 'checkedProblems')}</SmbText>
    {checked?.unknownColumns?.length ? <SmbText small secondary>{smbText(lang, 'unknownColumns')}: {checked.unknownColumns.join(', ')}</SmbText> : null}
    {problems.map((p, i) => <SmbText key={i} small color="#dc2626">{p}</SmbText>)}
    {ok && onSave ? <SmbButton label={busy ? smbText(lang, 'saving') : smbText(lang, 'save')} onPress={onSave} disabled={busy} tone={Brand.positive} /> : null}
  </SmbCard>;
}
