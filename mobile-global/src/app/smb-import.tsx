import { useEffect, useRef, useState } from 'react';
import { Pressable, Text, TextInput, View } from 'react-native';
import { router } from 'expo-router';
import * as DocumentPicker from 'expo-document-picker';
import { Brand } from '@/constants/theme';
import { SmbBadge, SmbButton, SmbCard, SmbChip, SmbGrid, SmbScreen, SmbSwitch, SmbText, smbStyles, useSmbColors, useSmbLang } from '@/components/smb-ui';
import { SmbCompanyBar } from '@/components/smb-company-bar';
import { smbImportCommit, smbImportPreview, SmbError } from '@/lib/smb-api';
import { useCompanies } from '@/lib/smb-company';
import { SMB_MODULE_CARDS } from '@/lib/smb-dash-format';
import { readPickedFile } from '@/lib/smb-share';
import { SMB_CURRENCIES, readableField } from '@/lib/smb-format';
import {
  buildCommitBody, canApprove, commitBlockers, commitLines, currencyNote, duplicateLines, emptySelection, existsAlready, fileProblem, invalidLines, missingLines, pdfBlockers, pdfCommitBody, pdfDraft, pdfRowFromDraft,
  replaceWarning, selectAllValid, setDraftValue, statusInfo, stripDataUrl, summarize, summaryLine, toggleApprove, toggleReplace, willBeSkipped,
  type FileKind, type ImportCommitResult, type ImportPreview, type PdfDraftRow, type PreviewModule, type Selection,
} from '@/lib/smb-import-format';

type Picked = { name: string; b64: string };
const TYPES: Record<'xlsx' | 'csv' | 'pdf', string[]> = { xlsx: ['application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', 'application/octet-stream'], csv: ['text/csv', 'text/comma-separated-values', 'text/plain'], pdf: ['application/pdf'] };
const modTitle = (id: string) => SMB_MODULE_CARDS.find((m) => m.id === id)?.title || id;
const toneColor = (t: string) => (t === 'good' ? Brand.positive : t === 'warn' ? Brand.warning : t === 'bad' ? Brand.negative : '#64748b');

/** Central data import: one Excel workbook with all nine modules, CSV, PDF, manual entry or an accounting link. Preview first; nothing is saved or replaced without approval. */
export default function SmbImportScreen() {
  const lang = useSmbLang();
  const colors = useSmbColors();
  const { activeId, active } = useCompanies();
  const [kind, setKind] = useState<'xlsx' | 'csv' | 'pdf' | null>(null);
  const [file, setFile] = useState<Picked | null>(null);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [sel, setSel] = useState<Selection>(emptySelection());
  const [result, setResult] = useState<ImportCommitResult | null>(null);
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const [draft, setDraft] = useState<PdfDraftRow[]>([]);
  const [pdfPeriod, setPdfPeriod] = useState('');
  const [pdfCurrency, setPdfCurrency] = useState('');
  const [pdfOk, setPdfOk] = useState(false);
  const [pdfReplace, setPdfReplace] = useState(false);
  const [msg, setMsg] = useState('');
  const [busy, setBusy] = useState(false);

  const reset = () => { setKind(null); setFile(null); setPreview(null); setSel(emptySelection()); setResult(null); setOpen({}); setDraft([]); setPdfPeriod(''); setPdfCurrency(''); setPdfOk(false); setPdfReplace(false); setMsg(''); };
  // The previous company's file, preview and result must never stay on screen after a switch.
  const first = useRef(true);
  useEffect(() => { if (first.current) { first.current = false; return; } reset(); }, [activeId]);

  const fail = (e: unknown) => setMsg(e instanceof SmbError || e instanceof Error ? e.message : 'The import failed. Nothing was saved.');
  const pick = async (k: 'xlsx' | 'csv' | 'pdf') => {
    setBusy(true); setMsg(''); setPreview(null); setResult(null); setKind(k);
    try {
      const r = await DocumentPicker.getDocumentAsync({ type: TYPES[k], copyToCacheDirectory: true });
      if (r.canceled || !r.assets?.[0]) { setKind(null); return; }
      const a = r.assets[0]; const name = a.name || `file.${k}`;
      const b64 = stripDataUrl(await readPickedFile(a.uri));
      const problem = fileProblem(name, k as FileKind, b64);
      if (problem) { setMsg(problem); setFile(null); return; }
      setFile({ name, b64 });
      const p = await smbImportPreview(name, b64, undefined, lang);
      setPreview(p); setSel(emptySelection());
      if (p.kind === 'pdf') {
        const d = pdfDraft(p); setDraft(d);
        setPdfCurrency(String((p.extracted?.rows?.[0] as any)?.currency || p.currency?.detected || p.currency?.profile || ''));
        setPdfPeriod(String((p.extracted?.rows?.[0] as any)?.period || ''));
        setPdfOk(false);
      }
    } catch (e) { fail(e); } finally { setBusy(false); }
  };

  const commit = async (s: Selection) => {
    if (!file || !preview) return;
    setBusy(true); setMsg('');
    try { setResult(await smbImportCommit(buildCommitBody(file.name, file.b64, preview, s), lang)); setPreview(null); }
    catch (e) { fail(e); } finally { setBusy(false); }
  };
  const commitPdf = async () => {
    if (!file || !preview?.extracted) return;
    setBusy(true); setMsg('');
    try {
      const row = pdfRowFromDraft(draft, preview.extracted.rows?.[0], { period: pdfPeriod, currency: pdfCurrency });
      setResult(await smbImportCommit(pdfCommitBody(file.name, file.b64, preview.extracted.module, row, pdfReplace), lang)); setPreview(null);
    } catch (e) { fail(e); } finally { setBusy(false); }
  };

  const sum = preview && preview.kind !== 'pdf' ? summarize(preview) : null;
  const cur = preview && preview.kind !== 'pdf' ? currencyNote(preview.currency) : null;
  const skipped = preview && preview.kind !== 'pdf' ? willBeSkipped(preview, sel) : [];
  const pdfStop = pdfBlockers(draft, pdfOk, pdfPeriod);
  const input = (value: string, onChange: (v: string) => void, placeholder?: string, numeric = false) =>
    <TextInput value={value} onChangeText={onChange} placeholder={placeholder} placeholderTextColor="#94a3b8" keyboardType={numeric ? 'numbers-and-punctuation' : 'default'} autoCapitalize="none" autoCorrect={false} style={[smbStyles.input, { color: colors.text }]} />;

  const card = (icon: string, title: string, sub: string, onPress: () => void, on = false) =>
    <Pressable key={title} accessibilityRole="button" onPress={onPress} disabled={busy}><SmbCard tone={on ? Brand.primary : undefined}><Text style={{ fontSize: 22 }}>{icon}</Text><SmbText bold>{title}</SmbText><SmbText secondary small>{sub}</SmbText></SmbCard></Pressable>;

  const moduleCard = (m: PreviewModule) => {
    const st = statusInfo(m.status); const warn = replaceWarning(m); const inv = invalidLines(m, !!open[`i${m.module}`]);
    const approvable = canApprove(m); const miss = missingLines(m); const dup = duplicateLines(m);
    return <SmbCard key={m.module} tone={sel.approve[m.module] ? Brand.positive : undefined}>
      <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}><SmbText bold>{modTitle(m.module)}</SmbText><SmbBadge label={st.label} color={toneColor(st.tone)} /></View>
      <SmbText secondary small>{m.sheet ? `Sheet "${m.sheet}" · ` : ''}{m.validCount} of {m.recordCount} records valid{m.periods?.length ? ` · periods ${m.periods[0]}${m.periods.length > 1 ? ` to ${m.periods[m.periods.length - 1]}` : ''}` : ''}</SmbText>
      {miss.length ? <><SmbText small bold color={Brand.warning}>Missing fields</SmbText>{miss.map((x, i) => <SmbText key={i} small secondary>• {x}</SmbText>)}</> : null}
      {inv.length ? <><SmbText small bold color={Brand.negative}>Invalid values ({m.invalid?.length})</SmbText>{inv.map((x, i) => <SmbText key={i} small secondary>• {x}</SmbText>)}
        {(m.invalid?.length || 0) > 3 ? <SmbChip label={open[`i${m.module}`] ? 'Show fewer' : `Show all ${m.invalid?.length}`} on={false} onPress={() => setOpen({ ...open, [`i${m.module}`]: !open[`i${m.module}`] })} /> : null}</> : null}
      {dup.length ? <><SmbText small bold color={Brand.warning}>Duplicate periods</SmbText>{dup.map((x, i) => <SmbText key={i} small secondary>• {x}</SmbText>)}</> : null}
      {m.unmatchedColumns?.length ? <SmbText small secondary>Columns not recognised and ignored: {m.unmatchedColumns.join(', ')}</SmbText> : null}
      {warn ? <SmbCard tone={Brand.warning}><SmbText small bold color={Brand.warning}>Existing data would be replaced</SmbText><SmbText small secondary>{warn}</SmbText></SmbCard> : null}
      <SmbSwitch label="Approve this module" value={!!sel.approve[m.module]} disabled={!approvable} onChange={() => setSel(toggleApprove(sel, m))} hint={approvable ? undefined : 'Nothing valid to import.'} />
      {existsAlready(m) ? <SmbSwitch label="Replace existing data" value={!!sel.replace[m.module]} disabled={!sel.approve[m.module]} onChange={() => setSel(toggleReplace(sel, m))} hint="Off by default. Without it this module is skipped and your saved data stays unchanged." /> : null}
    </SmbCard>;
  };

  return <SmbScreen title="Import Data" lang={lang} busy={busy}>
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}><SmbCompanyBar /></View>
    {active?.demo ? <SmbCard tone={Brand.warning}><SmbText bold>Demo company selected</SmbText><SmbText secondary small>Imports go into the demo company only. Switch to your real company before importing real figures.</SmbText></SmbCard> : null}
    {msg ? <SmbCard tone={Brand.negative}><SmbText color={Brand.negative}>{msg}</SmbText></SmbCard> : null}

    {result ? <SmbCard tone={Brand.positive}>
      <SmbText bold>Import finished</SmbText>
      {commitLines(result).map((l, i) => <SmbText key={i} small color={l.startsWith('Skipped') ? Brand.warning : undefined}>{l}</SmbText>)}
      <View style={smbStyles.rowWrap}>
        <SmbButton label="Open dashboard" onPress={() => router.push('/smb-home' as never)} />
        {(result.saved || []).slice(0, 3).map((s) => <SmbButton key={s.module} label={`${modTitle(s.module)} results`} tone="#0ea5e9" onPress={() => router.push(`/smb-results?module=${encodeURIComponent(s.module)}` as never)} />)}
        <SmbButton label="Import another file" tone="#64748b" onPress={reset} />
      </View></SmbCard> : null}

    {!preview && !result ? <>
      <SmbText secondary small>Choose how to bring in your figures. You always see a preview first. Nothing is saved or overwritten until you approve it.</SmbText>
      <SmbGrid>{[
        card('📗', 'Excel workbook (.xlsx)', 'One workbook with all nine modules in a single import. Sheets, columns, periods and currency are detected.', () => void pick('xlsx'), kind === 'xlsx'),
        card('📄', 'CSV file', 'One module per file. The module is detected from the columns.', () => void pick('csv'), kind === 'csv'),
        card('📑', 'PDF financial statement', 'Figures are read from the text and shown for you to check. Missing figures stay empty.', () => void pick('pdf'), kind === 'pdf'),
        card('✍️', 'Manual entry', 'Type the figures module by module (Basic or Advanced).', () => router.push('/smb-data' as never)),
        card('🔗', 'Accounting system', 'Read-only link to Tripletex, Fiken, Fortnox, Visma and others.', () => router.push('/smb-accounting' as never)),
      ]}</SmbGrid></> : null}

    {preview && preview.kind !== 'pdf' && sum && cur ? <>
      <SmbCard><SmbText bold>Preview: {file?.name}</SmbText><SmbText small>{summaryLine(sum)}</SmbText>
        <SmbText small color={cur.mismatch ? Brand.negative : undefined} secondary={!cur.mismatch}>{cur.mismatch ? '⚠ ' : ''}{cur.text}</SmbText>
        {(preview.warnings || []).map((w, i) => <SmbText key={i} small color={Brand.warning}>• {w}</SmbText>)}
        {preview.unmatchedSheets?.length ? <SmbText small secondary>Sheets not matched to a module and ignored: {preview.unmatchedSheets.join(', ')}</SmbText> : null}
      </SmbCard>
      <SmbGrid>{(preview.modules || []).map(moduleCard)}</SmbGrid>
      {skipped.length ? <SmbText small color={Brand.warning}>These approved modules already hold data and will be skipped unless you turn on "Replace existing data": {skipped.map(modTitle).join(', ')}.</SmbText> : null}
      {commitBlockers(preview, sel).map((b, i) => <SmbText key={i} small secondary>{b}</SmbText>)}
      <View style={smbStyles.rowWrap}>
        <SmbButton label="Import approved modules" tone={Brand.positive} onPress={() => void commit(sel)} disabled={busy || commitBlockers(preview, sel).length > 0 || cur.mismatch} />
        <SmbButton label="Import all valid modules" onPress={() => { const s = selectAllValid(preview); setSel(s); void commit(s); }} disabled={busy || cur.mismatch || Object.keys(selectAllValid(preview).approve).length === 0} />
        <SmbButton label="Cancel" tone="#64748b" onPress={reset} />
      </View>
      <SmbText small secondary>"Import all valid modules" approves modules marked Ready only. It never replaces existing data.</SmbText>
    </> : null}

    {preview && preview.kind === 'pdf' && preview.extracted ? <>
      <SmbCard tone={Brand.warning}><SmbText bold>Figures read from {file?.name}</SmbText>
        <SmbText small secondary>Check every value against the document. Fields that were not found are empty: type the value or leave it empty. Nothing is saved until you confirm.</SmbText></SmbCard>
      <SmbGrid>{draft.map((r) => <SmbCard key={r.field}>
        <View style={{ flexDirection: 'row', gap: 6, alignItems: 'center', flexWrap: 'wrap' }}><SmbText bold>{readableField(r.field)}</SmbText><SmbBadge label={r.found ? 'Found' : 'Not found'} color={r.found ? Brand.positive : '#64748b'} /></View>
        {input(r.value, (v) => setDraft(setDraftValue(draft, r.field, v)), r.found ? undefined : 'Not found: enter or leave empty', true)}
        {r.source ? <SmbText small secondary>Source: {r.source}</SmbText> : null}
      </SmbCard>)}</SmbGrid>
      <SmbCard><SmbText small bold>Reporting period</SmbText>{input(pdfPeriod, setPdfPeriod, 'For example 2025')}
        <SmbText small bold>Currency</SmbText><View style={smbStyles.rowWrap}>{SMB_CURRENCIES.map((c) => <SmbChip key={c} label={c} on={pdfCurrency === c} onPress={() => setPdfCurrency(c)} />)}</View>
        {preview.currency?.match === false ? <SmbText small color={Brand.negative}>The statement seems to use {preview.currency.detected}; the company uses {preview.currency.profile}. Amounts are not converted.</SmbText> : null}
        <SmbSwitch label="Replace existing data for this module" value={pdfReplace} onChange={setPdfReplace} hint="Off by default. If data exists and this is off, the figures are not saved." />
        <SmbSwitch label="I have checked these figures against the document" value={pdfOk} onChange={setPdfOk} />
        {pdfStop.map((b, i) => <SmbText key={i} small secondary>{b}</SmbText>)}
      </SmbCard>
      <View style={smbStyles.rowWrap}><SmbButton label="Confirm and save" tone={Brand.positive} onPress={() => void commitPdf()} disabled={busy || pdfStop.length > 0} /><SmbButton label="Cancel" tone="#64748b" onPress={reset} /></View>
    </> : null}
  </SmbScreen>;
}
