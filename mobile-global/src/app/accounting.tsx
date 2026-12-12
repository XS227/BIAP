import { useCallback, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Platform, Pressable, ScrollView, StyleSheet, Text, TextInput, View, useColorScheme } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { router, useFocusEffect } from 'expo-router';
import * as DocumentPicker from 'expo-document-picker';
import * as FileSystem from 'expo-file-system/legacy';
import { BottomTabInset, Brand, Colors, Fonts, MaxContentWidth, Radius, Spacing } from '@/constants/theme';
import AccountingScanner from '@/components/accounting-scanner';
import { ACCOUNTING_TEST_BUILD, accountingStatus, approveEntry, completeFields, askAdvisor, editEntry, getAudit, reproposeEntry, getChart, getDocument, listDocuments, rejectEntry, submitDraft, uploadDocument, type Advice, type Doc, type DocRow, type Entry } from '@/lib/accounting-api';
import { approveBlockers, netSuggestion, vatGrossError, changedFields, entryStatusLabel, fieldRows, sortIssues, STATUS_LABEL, totals, type ChartAccounts, type ChartDefaults, type ChartVatCodes } from '@/lib/accounting-format';
import { AccountPicker } from '@/components/accounting-account-picker';

type View_ = 'home' | 'scan' | 'review' | 'advisor' | 'audit';
const TONE: Record<string, string> = { ok: Brand.positive, needs_review: Brand.warning, blocked: Brand.negative, error: Brand.negative, warn: Brand.warning, info: '#64748b' };

/** Accounting & ERP agent (More). Phase 1: scan/upload -> extraction and validation -> journal proposal -> YOUR approval -> BIAP ledger. Nothing is posted or paid. */
export default function AccountingScreen() {
  const colors = useColorScheme() === 'dark' ? Colors.dark : Colors.light;
  const [view, setView] = useState<View_>('home');
  const [rows, setRows] = useState<DocRow[]>([]);
  const [doc, setDoc] = useState<Doc | null>(null);
  const [chart, setChart] = useState<ChartAccounts>({});
  const [vatCodes, setVatCodes] = useState<ChartVatCodes>({});
  const [defaults, setDefaults] = useState<ChartDefaults>({});
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [openingId, setOpeningId] = useState<string | null>(null);
  const scroller = useRef<ScrollView>(null);
  const toTop = () => scroller.current?.scrollTo({ y: 0, animated: false });
  const [payloads, setPayloads] = useState<string[]>([]);
  const [manual, setManual] = useState('');
  const [scanning, setScanning] = useState(false);
  const [question, setQuestion] = useState('');
  const [chat, setChat] = useState<{ q: string; a: Advice }[]>([]);
  const [audit, setAudit] = useState<{ verified: boolean; log: any[] } | null>(null);
  const [status, setStatus] = useState<any>(null);
  const [edits, setEdits] = useState<Record<string, string>>({});

  const refresh = useCallback(async () => {
    try { const [s, d, c] = await Promise.all([accountingStatus(), listDocuments(), getChart()]); setStatus(s); setRows(d.documents); setChart(c.accounts); setVatCodes(c.vatCodes || {}); setDefaults({ inputVatAccount: c.inputVatAccount, fixedAssetAccount: c.fixedAssetAccount }); setMsg(''); }
    catch (e) { setMsg(e instanceof Error ? e.message : 'Could not load the accounting module.'); }
  }, []);
  useFocusEffect(useCallback(() => { void refresh(); }, [refresh]));

  const run = async (fn: () => Promise<void>) => { setBusy(true); setMsg(''); try { await fn(); } catch (e) { setMsg(e instanceof Error ? e.message : 'Failed.'); toTop(); } finally { setBusy(false); } };
  const open = (d: Doc) => { setDoc(d); setEdits({}); setView('review'); };
  useEffect(() => { toTop(); }, [view, doc?.id]);                              // a newly opened screen or document starts at the top
  const openDocument = (id: string) => { if (openingId) return; setOpeningId(id); void run(async () => open(await getDocument(id))).finally(() => setOpeningId(null)); };

  const pick = () => run(async () => {
    const r = await DocumentPicker.getDocumentAsync({ type: ['application/pdf', 'text/xml', 'application/xml', 'image/*'], copyToCacheDirectory: true });
    if (r.canceled || !r.assets?.[0]) return;
    const a = r.assets[0];
    const b64 = await FileSystem.readAsStringAsync(a.uri, { encoding: FileSystem.EncodingType.Base64 });
    open(await uploadDocument(a.name || 'document', b64, payloads));
    setPayloads([]); void refresh();
  });
  const sendScanned = () => run(async () => { open(await uploadDocument('scan', null, payloads)); setPayloads([]); void refresh(); });
  const reload = async (id: string) => setDoc(await getDocument(id));

  const entry: Entry | undefined = doc?.entries.find((e) => e.status !== 'rejected');
  const patchLine = (i: number, patch: Partial<Entry['lines'][number]>, note: string) => entry && run(async () => { const lines = entry.lines.map((l, k) => k === i ? { ...l, ...patch, reasoning: `${l.reasoning} | ${note}` } : l); await editEntry(entry.id, lines); await reload(doc!.id); });

  const Btn = ({ label, onPress, tone = Brand.primary, disabled = false }: { label: string; onPress: () => void; tone?: string; disabled?: boolean }) =>
    <Pressable disabled={disabled || busy} onPress={onPress} style={[styles.btn, { backgroundColor: disabled ? '#94a3b8' : tone }]}><Text style={styles.btnText}>{label}</Text></Pressable>;
  const Card = ({ children }: { children: React.ReactNode }) => <View style={[styles.card, { backgroundColor: colors.backgroundElement }]}>{children}</View>;
  const T = ({ s, children, c }: { s?: object; children: React.ReactNode; c?: string }) => <Text style={[{ color: c || colors.text, fontFamily: Fonts.sans, fontSize: 12 }, s]}>{children}</Text>;

  return <SafeAreaView style={[styles.safe, { backgroundColor: colors.background }]}><ScrollView ref={scroller} contentContainerStyle={styles.content}><View style={styles.max}>
    <View style={styles.header}>
      <Pressable onPress={() => (view === 'home' ? router.back() : setView('home'))} style={[styles.back, { backgroundColor: colors.backgroundElement }]}><T>← {view === 'home' ? 'Back' : 'Accounting'}</T></Pressable>
      <T s={styles.title}>Accounting & ERP Agent</T>
      <T c={colors.textSecondary} s={{ fontSize: 10.5 }}>Phase 1 · drafts only. BIAP never posts, pays or sends anything without your approval. Your documents are processed in memory and only extracted data is kept.</T>
    </View>
    {ACCOUNTING_TEST_BUILD ? <View style={[styles.note, { borderColor: Brand.warning }]}><T s={styles.bold}>TEST BUILD · staging server, test data only. Do not upload real client documents.</T></View> : null}
    {msg ? <View style={[styles.note, { borderColor: Brand.warning }]}><T>{msg}</T></View> : null}
    {busy ? <ActivityIndicator style={{ marginVertical: 8 }} /> : null}

    {view === 'home' && <>
      <Card><T s={styles.h}>Add a document</T>
        <Btn label="Upload invoice (PDF, image, EHF/Peppol XML)" onPress={pick} />
        <Btn label="Scan QR code / barcode" tone="#7c3aed" onPress={() => { setScanning(true); setView('scan'); }} />
        <T c={colors.textSecondary} s={{ fontSize: 10 }}>Structured e-invoices (XML) are read first; QR codes and printed text are compared with them and differences are flagged. {status && !status.ocrAvailable ? 'Image text recognition (OCR) is not available on this server yet.' : ''}</T></Card>
      <T s={styles.h}>Documents</T>
      {rows.length === 0 ? <Card><T c={colors.textSecondary}>No documents yet.</T></Card> : rows.map((r) =>
        <Pressable key={r.id} disabled={!!openingId} onPress={() => openDocument(r.id)} accessibilityRole="button"><Card>
          {openingId === r.id ? <View style={styles.rowGap}><ActivityIndicator /><T>Opening…</T></View> : null}
          <View style={styles.rowBetween}><T s={styles.bold}>{r.supplier || 'Unknown supplier'}</T><T c={TONE[r.status]} s={styles.bold}>{STATUS_LABEL[r.status] || r.status}</T></View>
          <T c={colors.textSecondary}>{r.invoiceId || 'no invoice number'} · {r.issueDate || 'no date'} · {r.gross ? `${r.gross} ${r.currency || ''}` : 'no amount'}</T></Card></Pressable>)}
      <View style={styles.rowGap}><Btn label="Ask the advisor" tone="#0ea5e9" onPress={() => setView('advisor')} /><Btn label="Audit trail" tone="#64748b" onPress={() => run(async () => { setAudit(await getAudit()); setView('audit'); })} /></View>
      <Card><T s={styles.h}>Connected accounting systems</T>
        {(status?.providers || []).map((p: any) => <T key={p.provider} c={colors.textSecondary} s={{ fontSize: 10.5 }}>{p.provider}: {p.status}</T>)}
        <T c={colors.textSecondary} s={{ fontSize: 10 }}>Only the sandbox (mock) provider exists in this release; no live provider is connected.</T></Card>
    </>}

    {view === 'scan' && <Card><T s={styles.h}>Scan or enter a code</T>
      {scanning && Platform.OS !== 'web' ? <AccountingScanner onPayload={(p) => setPayloads((x) => (x.includes(p) ? x : [...x, p]))} onClose={() => setScanning(false)} /> : <Btn label="Open camera" onPress={() => setScanning(true)} disabled={Platform.OS === 'web'} />}
      <T c={colors.textSecondary} s={{ fontSize: 10 }}>{Platform.OS === 'web' ? 'The camera scanner works in the app. On the web, paste the code text below.' : 'Or paste the code text:'}</T>
      <TextInput value={manual} onChangeText={setManual} multiline placeholder="Paste QR / barcode text" placeholderTextColor="#94a3b8" style={[styles.input, { color: colors.text, borderColor: colors.backgroundSelected }]} />
      <Btn label="Add pasted code" onPress={() => { if (manual.trim()) { setPayloads((x) => [...x, manual.trim()]); setManual(''); } }} tone="#64748b" />
      {payloads.map((p, i) => <T key={i} c={colors.textSecondary} s={{ fontSize: 10 }}>Code {i + 1}: {p.slice(0, 60).replace(/\n/g, ' ')}…</T>)}
      <Btn label={`Read ${payloads.length} code(s) only`} onPress={sendScanned} disabled={!payloads.length} />
      <Btn label="Attach an invoice file as well…" onPress={pick} tone="#7c3aed" disabled={!payloads.length} /></Card>}

    {view === 'review' && doc && <>
      <Card><View style={styles.rowBetween}><T s={styles.h}>{doc.invoice.supplier?.name || 'Supplier name missing'}</T><T c={TONE[doc.status]} s={styles.bold}>{STATUS_LABEL[doc.status]}</T></View>
        {doc.duplicateOfExisting ? <T c={Brand.warning}>This exact document was uploaded before; the existing record is shown.</T> : null}
        {(() => {
          const locked = doc.entries.some((e) => e.status === 'approved' || e.status === 'submitted_draft');
          const rows = fieldRows(doc.invoice, doc.validation.issues);
          const changed = changedFields(rows, edits);
          return <>
            {rows.map((r) => <View key={r.path} style={[styles.fieldRow, r.missing && styles.fieldMissing]}>
              <T c={r.missing ? Brand.negative : colors.textSecondary} s={r.missing ? styles.bold : undefined}>{r.label}{r.missing ? ' · required, not found' : r.typed ? ' · typed by you' : ''}</T>
              {locked ? <T s={styles.bold}>{r.value || '—'}</T> :
                <TextInput value={edits[r.path] ?? r.value} onChangeText={(v) => setEdits((x) => ({ ...x, [r.path]: v }))} placeholder={r.missing ? 'Type it here' : ''} placeholderTextColor="#94a3b8" autoCapitalize="none"
                  accessibilityLabel={r.label} style={[styles.input, { color: colors.text, borderColor: r.missing ? Brand.negative : colors.backgroundSelected }]} />}
            </View>)}
            {vatGrossError(doc.invoice) ? <T c={Brand.negative} s={styles.bold}>{vatGrossError(doc.invoice)}</T> : null}
            {(() => { const n = locked ? null : netSuggestion(doc.invoice); return n ? <Btn tone="#0ea5e9" label={`Net = gross ${n.gross} − VAT ${n.vat} = ${n.net}. Confirm?`}
              onPress={() => run(async () => { setDoc(await completeFields(doc.id, { 'totals.net': n.net })); setEdits({}); void refresh(); })} /> : null; })()}
            {!locked ? <Btn label={Object.keys(changed).length ? `Save ${Object.keys(changed).length} field(s) and create the proposal` : 'Edit a field to save'} disabled={!Object.keys(changed).length}
              onPress={() => run(async () => { setDoc(await completeFields(doc.id, changed)); setEdits({}); void refresh(); })} /> : null}
            <T c={colors.textSecondary} s={{ fontSize: 10 }}>Read from: {doc.sources.join(', ')}. Nothing is filled in for you: a missing field stays empty until you type it. What you type is checked like extracted data and recorded in the audit trail.</T>
          </>;
        })()}</Card>
      {doc.differences.length ? <Card><T s={styles.h} c={Brand.warning}>Sources disagree</T>{doc.differences.map((d, i) => <T key={i}>{d.field}: {d.kept.source} “{d.kept.value}” vs {d.other.source} “{d.other.value}” (using {d.kept.source})</T>)}</Card> : null}
      {doc.extraction && doc.approval ? <Card><T s={styles.h}>Status</T>
        <T c={doc.extraction.status === 'complete' ? Brand.positive : Brand.warning}>Reading the document: {doc.extraction.status}{doc.extraction.missing.length ? ` (not found: ${doc.extraction.missing.join(', ')})` : ''}</T>
        <T c={TONE[doc.status]}>Accounting validation: {doc.status === 'ok' ? 'no problems found' : doc.status === 'blocked' ? 'blocked' : 'has warnings'}</T>
        <T c={doc.approval.eligible ? Brand.positive : Brand.warning}>Approval: {doc.approval.eligible ? 'the draft may be approved' : 'not possible yet'}</T></Card> : null}
      <Card><T s={styles.h}>Validation</T>{doc.validation.issues.length === 0 ? <T>No validation problems found. This does not confirm that the accounting treatment is right.</T> : sortIssues(doc.validation.issues).map((i, k) => <T key={k} c={TONE[i.severity]}>{i.severity.toUpperCase()}: {i.message}</T>)}</Card>
      {entry ? <Card><View style={styles.rowBetween}><T s={styles.h}>Proposed journal entry</T><T c={colors.textSecondary}>{entry.period || 'no period'}</T></View>
        <T c={entry.status === 'draft' ? Brand.warning : Brand.positive} s={styles.bold}>{entryStatusLabel(entry.status)}</T>
        {(entry.problems || []).map((p: string, i: number) => <T key={i} c={Brand.negative}>• {p}</T>)}
        {entry.lines.map((l, i) => <View key={i} style={[styles.line, { borderColor: colors.backgroundSelected }]}>
          <View style={styles.rowBetween}><T s={styles.bold}>{l.side === 'debit' ? 'Debit' : 'Credit'} · {l.account ? `${l.account} ${chart[l.account]?.name || ''}` : 'choose account'}</T><T s={styles.bold}>{l.amount}</T></View>
          <T c={colors.textSecondary} s={{ fontSize: 10 }}>{l.vatCode ? `VAT code ${l.vatCode} · ` : ''}{l.reasoning}</T>
          {l.assetReview ? <T c={Brand.warning} s={styles.bold}>Fixed asset? {l.assetReview}</T> : null}
          {entry.status === 'draft' && (l.kind !== 'payable' || !l.account) ? <>
            <AccountPicker line={l} accounts={chart} vatCodes={vatCodes} inputVatAccount={defaults.inputVatAccount} colors={colors} disabled={busy} onPick={(code) => patchLine(i, { account: code }, `account ${code} chosen by you`)} />
            {l.kind === 'vat' ? <View style={styles.chips}>{Object.entries(vatCodes).filter(([, v]) => v.kind === 'input').map(([code, v]) => <Pressable key={code} disabled={busy} onPress={() => patchLine(i, { vatCode: code }, `VAT code ${code} chosen by you`)} style={[styles.chip, l.vatCode === code && styles.chipOn]}><Text style={styles.chipText}>VAT code {code} · {v.rate}%{v.verified === true ? '' : ' · UNVERIFIED'}</Text></Pressable>)}</View> : null}
            {l.assetReview && l.account && l.assetReviewed !== l.account ? <Btn label={`Accountant review done: keep ${l.account}`} tone="#b45309" onPress={() => patchLine(i, { assetReviewed: l.account! }, `fixed-asset review confirmed for ${l.account}`)} /> : null}
          </> : null}
        </View>)}
        <View style={styles.rowBetween}><T s={styles.bold}>Debit {entry.debitTotal}</T><T s={styles.bold}>Credit {entry.creditTotal}</T></View>
        {(() => { const t = totals(entry.lines); return <T c={t.balanced ? Brand.positive : Brand.negative}>{t.balanced ? 'Balanced' : 'Not balanced'}</T>; })()}
        {entry.status === 'draft' ? (() => { const why = approveBlockers(entry, doc.status, vatCodes); return <>
          {why.map((w, i) => <T key={i} c={Brand.warning}>• {w}</T>)}
          <Btn label="Approve and save in BIAP ledger" tone={Brand.positive} disabled={why.length > 0} onPress={() => run(async () => { await approveEntry(entry.id, entry.version); await reload(doc.id); void refresh(); })} />
          <Btn label="Reject draft" tone={Brand.negative} onPress={() => run(async () => { await rejectEntry(entry.id); await reload(doc.id); })} />
          <T c={colors.textSecondary} s={{ fontSize: 10 }}>Approving saves the entry in BIAP’s own ledger only. Nothing is sent to an accounting system.</T></>; })() : null}
        {entry.status === 'approved' ? <><Btn label="Send as DRAFT to sandbox provider" tone="#7c3aed" onPress={() => run(async () => { await submitDraft(entry.id, `${entry.id}-${Date.now()}`); await reload(doc.id); })} /><T c={colors.textSecondary} s={{ fontSize: 10 }}>Second approval: creates a draft in the mock provider only. No live provider is connected; nothing is posted or paid.</T></> : null}
        {entry.external ? <T c={Brand.positive}>Draft {entry.external.draftId} created at {entry.external.provider}.</T> : null}
      </Card> : <Card><T>{doc.status === 'blocked' ? 'No journal entry is proposed yet. Type the fields marked required above and save; the proposal is created as soon as nothing blocks the document.' : 'There is no open proposal for this document.'}</T>
        {doc.status !== 'blocked' ? <Btn label="Create a new proposal" onPress={() => run(async () => { setDoc(await reproposeEntry(doc.id)); void refresh(); })} /> : null}</Card>}
    </>}

    {view === 'advisor' && <>
      <Card><T s={styles.h}>Accounting advisor</T><T c={colors.textSecondary} s={{ fontSize: 10 }}>Answers about your own documents and entries, with the rule it used. It says when it is unsure and never posts anything. Not professional advice.</T>
        <TextInput value={question} onChangeText={setQuestion} placeholder="e.g. Can I deduct VAT on a client dinner?" placeholderTextColor="#94a3b8" style={[styles.input, { color: colors.text, borderColor: colors.backgroundSelected }]} />
        <Btn label="Ask" disabled={question.trim().length < 2} onPress={() => run(async () => { const q = question.trim(); const a = await askAdvisor(q); setChat((c) => [{ q, a }, ...c]); setQuestion(''); })} /></Card>
      {chat.map((c, i) => <Card key={i}><T s={styles.bold}>{c.q}</T><T>{c.a.answer}</T>
        {c.a.citations.map((x, k) => <T key={k} c={Brand.primary} s={{ fontSize: 10.5 }}>{x.standard} — {x.ref}</T>)}
        <T c={c.a.confidence === 'high' ? Brand.positive : Brand.warning} s={{ fontSize: 10.5 }}>Confidence: {c.a.confidence}</T></Card>)}
    </>}

    {view === 'audit' && audit && <Card><T s={styles.h}>Audit trail</T><T c={audit.verified ? Brand.positive : Brand.negative}>{audit.verified ? 'Hash chain verified' : 'Hash chain BROKEN'}</T>
      {audit.log.slice().reverse().slice(0, 60).map((l) => <T key={l.seq} c={colors.textSecondary} s={{ fontSize: 10 }}>{l.ts.slice(0, 19)} · {l.action} · {l.subject}</T>)}</Card>}
  </View></ScrollView></SafeAreaView>;
}

const styles = StyleSheet.create({
  safe: { flex: 1 }, content: { paddingHorizontal: Spacing.three, paddingBottom: BottomTabInset + Spacing.four }, max: { maxWidth: MaxContentWidth, width: '100%', alignSelf: 'center', gap: 10 },
  header: { paddingTop: Spacing.three, gap: 6 }, back: { alignSelf: 'flex-start', borderRadius: Radius.sm, paddingVertical: 6, paddingHorizontal: 12 }, title: { fontSize: 22, fontWeight: '900' },
  card: { borderRadius: Radius.md, padding: Spacing.three, gap: 6 }, h: { fontSize: 14, fontWeight: '900' }, bold: { fontWeight: '800' }, note: { borderWidth: 1, borderRadius: Radius.md, padding: 10 },
  rowBetween: { flexDirection: 'row', justifyContent: 'space-between', gap: 8 }, rowGap: { flexDirection: 'row', gap: 8 }, line: { borderTopWidth: 1, paddingTop: 6, gap: 3 },
  btn: { borderRadius: Radius.sm, paddingVertical: 11, paddingHorizontal: 14, alignItems: 'center', flexGrow: 1 }, btnText: { color: '#fff', fontWeight: '800', fontSize: 12 },
  fieldRow: { gap: 3, paddingVertical: 2 }, fieldMissing: { backgroundColor: 'rgba(220,38,38,0.08)', borderRadius: Radius.sm, padding: 6 },
  input: { borderWidth: 1, borderRadius: Radius.sm, padding: 10, minHeight: 44, fontSize: 12 }, chips: { flexDirection: 'row', flexWrap: 'wrap', gap: 6 }, chipOn: { backgroundColor: '#86efac' }, chip: { backgroundColor: '#e2e8f0', borderRadius: 14, paddingVertical: 7, paddingHorizontal: 10, alignSelf: 'flex-start' }, chipText: { fontSize: 10.5, color: '#0f172a', fontWeight: '700' },
});
