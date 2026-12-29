import { useCallback, useEffect, useState } from 'react';
import { TextInput, View } from 'react-native';
import { router, useFocusEffect } from 'expo-router';
import { Brand } from '@/constants/theme';
import { SmbBadge, SmbButton, SmbCard, SmbChip, SmbGrid, SmbRow, SmbScreen, SmbSwitch, SmbText, askConfirm, smbStyles, useSmbColors, useSmbLang } from '@/components/smb-ui';
import { SmbCompanyBar } from '@/components/smb-company-bar';
import { smbListedHistory, smbListedLink, smbListedMarkets, smbListedPopulate, smbListedPublic, smbListedRefresh, smbListedSearch, smbListedSettings, type ListedHit } from '@/lib/smb-api-v2';
import { refreshCompanies, useCompanies } from '@/lib/smb-company';
import { companyTypeLabel, isListed } from '@/lib/smb-company-format';
import {
  AUTO_REFRESH, AUTO_REFRESH_NOTE, HISTORY_YEARS, NEVER_FILLED_TEXT, POPULATE_MODULES, POPULATE_NOTE, PROVENANCE, PROV_ORDER, SIGNAL_TITLE,
  exchangesOf, hitLine, historySummary, lastRetrieved, linkBody, listingLine, marketRows, parseMarkets, populateBlockers, populateBody, populateConfirmText, populateResultLines, provLine,
  refreshSummary, searchProblem, signalLines, statementCards, statementCounts, fmtDate, type MarketCountry, type MarketRow, type Prov, type ProvKind,
} from '@/lib/smb-listed-format';

type View_ = 'setup' | 'statements' | 'market' | 'history' | 'signals' | 'update';

/** Chip showing where a figure comes from (Official / Market / Internal / Calculated / Estimated / Not available). */
function ProvChip({ kind }: { kind: ProvKind }) { const p = PROVENANCE[kind]; return <SmbBadge label={p.label} color={p.color} />; }
function ProvDetail({ p }: { p: Prov }) { return <SmbText secondary small>{provLine(p)}</SmbText>; }

/** My Company > Listed company data: link the company to a listing, refresh and read official statements, market data, history and public signals. Internal (confidential) data is never shown here or sent anywhere from here. */
export default function SmbListedScreen() {
  const lang = useSmbLang();
  const colors = useSmbColors();
  const { active, version, loading: companiesLoading } = useCompanies();
  const listed = isListed(active);
  const [view, setView] = useState<View_>('setup');
  const [markets, setMarkets] = useState<MarketCountry[]>([]);
  const [country, setCountry] = useState('');
  const [exchange, setExchange] = useState('');
  const [q, setQ] = useState('');
  const [hits, setHits] = useState<ListedHit[] | null>(null);
  const [searchNote, setSearchNote] = useState('');
  const [pub, setPub] = useState<Record<string, any> | null>(null);
  const [years, setYears] = useState<3 | 5 | 10>(5);
  const [hist, setHist] = useState<Record<string, any> | null>(null);
  const [report, setReport] = useState<string[]>([]);
  const [popMods, setPopMods] = useState<string[]>([]);
  const [popReplace, setPopReplace] = useState<Record<string, boolean>>({});
  const [popResult, setPopResult] = useState<{ done: string[]; skipped: string[] } | null>(null);
  const [msg, setMsg] = useState('');
  const [busy, setBusy] = useState(false);
  const run = async (fn: () => Promise<void>) => { setBusy(true); setMsg(''); try { await fn(); } catch (e) { setMsg(e instanceof Error ? e.message : 'Something went wrong.'); } finally { setBusy(false); } };
  const listing = active?.listing || null;
  const auto: string = active?.autoRefresh || 'off';
  const [autoSel, setAutoSel] = useState<string>('off');
  useEffect(() => { setAutoSel(auto); }, [auto]);

  const loadPublic = useCallback(async () => {
    setPub(null); setHist(null); setReport([]); setPopResult(null);
    if (!listed || !listing) return;
    await run(async () => { setPub(await smbListedPublic(lang)); });
  }, [listed, listing?.ticker, listing?.exchange, version]);   // eslint-disable-line react-hooks/exhaustive-deps
  useFocusEffect(useCallback(() => { void loadPublic(); }, [loadPublic]));
  useFocusEffect(useCallback(() => { if (listed && !markets.length) void run(async () => { setMarkets(parseMarkets(await smbListedMarkets(lang))); }); }, [listed, version]));   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (listed && !listing) setView('setup'); else if (listing && view === 'setup') setView('statements'); }, [listed, listing?.ticker]);   // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (view === 'history' && listing) void run(async () => { setHist(await smbListedHistory(years, lang)); }); }, [view, years, listing?.ticker, version]);   // eslint-disable-line react-hooks/exhaustive-deps

  const exchanges = exchangesOf(markets, country);
  const search = () => run(async () => {
    const p = searchProblem(country, exchange, q); if (p) { setMsg(p); return; }
    const r = await smbListedSearch({ country, exchange, q: q.trim() }, lang);
    setHits(r.results || []); setSearchNote([r.source ? `Source: ${r.source}` : '', ...(r.warnings || [])].filter(Boolean).join(' · '));
  });
  const link = (h: ListedHit) => run(async () => {
    await smbListedLink(linkBody(h, country || h.country, exchange || h.exchange), lang);
    await refreshCompanies(); setHits(null); setQ(''); setMsg(`Linked to ${h.name} (${h.ticker}). Press "Refresh now" to retrieve the official statements and market data.`);
  });
  const refreshNow = () => run(async () => {
    const r = await smbListedRefresh(['statements', 'market'], lang);
    setReport(refreshSummary(r)); setPub(await smbListedPublic(lang)); await refreshCompanies();
  });
  const setAuto = (id: 'off' | 'daily' | 'weekly') => run(async () => { await smbListedSettings(id, lang); setAutoSel(id); setMsg(`Automatic updates: ${id}.`); });
  const populate = () => run(async () => {
    const bl = populateBlockers(popMods); if (bl.length) { setMsg(bl[0]); return; }
    if (!(await askConfirm('Update modules from official statements', populateConfirmText(popMods, popReplace), 'Update'))) return;
    setPopResult(populateResultLines(await smbListedPopulate(populateBody(popMods, popReplace), lang)));
  });

  if (!companiesLoading && !listed) return <SmbScreen title="Listed company data" lang={lang}>
    <SmbCompanyBar />
    <SmbCard><SmbText bold>This company is not a listed company</SmbText>
      <SmbText secondary small>Its type is "{companyTypeLabel(active?.companyType)}". Official statements and market data are available for the type "Publicly Listed Company". Changing the type keeps all your saved data.</SmbText>
      <SmbButton label="Open company settings" onPress={() => router.push('/smb-companies' as never)} /></SmbCard>
  </SmbScreen>;

  const counts = statementCounts(pub);
  const annual = statementCards(pub?.statements?.annual); const quarterly = statementCards(pub?.statements?.quarterly);
  const rows = marketRows(pub);
  const sig = signalLines(pub);
  const hs = hist ? historySummary(hist, years) : null;
  const last = lastRetrieved(pub);
  const unavailable: { item?: string; reason?: string }[] = Array.isArray(pub?.unavailable) ? pub!.unavailable : [];
  const rowView = (r: MarketRow) => <SmbCard key={r.label}><View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}><ProvChip kind={r.prov.kind} /></View>
    <SmbRow label={r.label} value={r.value} />{r.note ? <SmbText secondary small>{r.note}</SmbText> : null}{r.prov.kind !== 'unavailable' ? <ProvDetail p={r.prov} /> : null}</SmbCard>;
  const tabs: [View_, string][] = [['setup', 'Listing'], ['statements', 'Official statements'], ['market', 'Market data'], ['history', 'Historical analysis'], ['signals', 'Public signals'], ['update', 'Update modules']];

  return <SmbScreen title="Listed company data" lang={lang} busy={busy || companiesLoading}>
    <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}><SmbCompanyBar /><SmbBadge label="Publicly Listed Company" color="#7c3aed" /></View>
    {msg ? <SmbCard tone={Brand.warning}><SmbText>{msg}</SmbText></SmbCard> : null}
    <SmbCard><SmbText bold>Where figures come from</SmbText>
      <View style={smbStyles.rowWrap}>{PROV_ORDER.map((k) => <ProvChip key={k} kind={k} />)}</View>
      {PROV_ORDER.map((k) => <SmbText key={k} secondary small>{PROVENANCE[k].label}: {PROVENANCE[k].meaning}</SmbText>)}</SmbCard>
    <View style={smbStyles.rowWrap}>{tabs.map(([id, label]) => <SmbChip key={id} label={label} on={view === id} onPress={() => setView(id)} />)}</View>

    {view === 'setup' ? <>
      <SmbCard><SmbText bold>Linked listing</SmbText><SmbText secondary small>{listingLine(listing)}</SmbText>
        {listing ? <SmbText secondary small>Data last retrieved: {last ? fmtDate(last) : 'never'}</SmbText> : null}</SmbCard>
      <SmbCard><SmbText bold>Find the company</SmbText>
        <SmbText small bold>Country</SmbText>
        <View style={smbStyles.rowWrap}>{markets.length === 0 ? <SmbText secondary small>{busy ? 'Loading markets…' : 'No markets loaded.'}</SmbText> : markets.map((m) => <SmbChip key={m.country} label={`${m.country} ${m.name}`} on={country === m.country} onPress={() => { setCountry(m.country); setExchange(m.exchanges.length === 1 ? m.exchanges[0].code : ''); setHits(null); }} />)}</View>
        {country ? <><SmbText small bold>Stock exchange</SmbText>
          <View style={smbStyles.rowWrap}>{exchanges.map((e) => <SmbChip key={e.code} label={`${e.label}${e.currency ? ` (${e.currency})` : ''}`} on={exchange === e.code} onPress={() => { setExchange(e.code); setHits(null); }} />)}</View></> : null}
        <SmbText small bold>Name, ticker or ISIN</SmbText>
        <TextInput value={q} onChangeText={setQ} placeholder="For example Equinor, EQNR or NO0010096985" placeholderTextColor="#94a3b8" autoCapitalize="none" onSubmitEditing={() => void search()} style={[smbStyles.input, { color: colors.text }]} />
        <SmbButton label="Search" onPress={() => void search()} disabled={busy} />
        <SmbText secondary small>Searches the existing BIAP market database. Nothing is created or copied.</SmbText>
      </SmbCard>
      {hits ? <SmbCard><SmbText bold>{hits.length} result(s)</SmbText>{searchNote ? <SmbText secondary small>{searchNote}</SmbText> : null}
        {hits.length === 0 ? <SmbText secondary small>No match. Check the spelling, the exchange or try the ticker or ISIN.</SmbText> : null}
        {hits.slice(0, 25).map((h) => <View key={`${h.exchange}:${h.ticker}`} style={{ gap: 4, paddingVertical: 4 }}><SmbText>{hitLine(h)}</SmbText><SmbButton label="Link this company" tone={Brand.positive} onPress={() => void link(h)} disabled={busy} /></View>)}</SmbCard> : null}
    </> : null}

    {view !== 'setup' ? <SmbCard><SmbText bold>{listingLine(listing)}</SmbText>
      <View style={smbStyles.rowWrap}><SmbButton label="Refresh now" onPress={() => void refreshNow()} disabled={busy || !listing} /></View>
      <SmbText small bold>Automatic updates</SmbText>
      <View style={smbStyles.rowWrap}>{AUTO_REFRESH.map((a) => <SmbChip key={a.id} label={a.label} on={autoSel === a.id} onPress={() => void setAuto(a.id)} />)}</View>
      <SmbText secondary small>{AUTO_REFRESH_NOTE}</SmbText>
      <SmbText secondary small>Last retrieved: {last ? fmtDate(last) : 'never'}</SmbText>
      {report.length ? report.map((l, i) => <SmbText key={i} small>{l}</SmbText>) : null}
      {unavailable.length ? unavailable.map((u, i) => <SmbText key={i} small color={Brand.warning}>Not available: {String(u.item)} – {String(u.reason || 'reason not given')}</SmbText>) : null}
    </SmbCard> : null}

    {view === 'statements' ? <>
      <SmbText secondary small>{counts.annual} annual and {counts.quarterly} quarterly official statements retrieved. Values are exactly as filed; nothing is estimated.</SmbText>
      <SmbText bold>Annual</SmbText>
      {annual.length === 0 ? <SmbCard><ProvChip kind="unavailable" /><SmbText secondary small>No annual statements available. Press "Refresh now".</SmbText></SmbCard> : <SmbGrid>{annual.map((s) => <SmbCard key={`a${s.period}`}><View style={smbStyles.rowWrap}><ProvChip kind={s.prov.kind} /><SmbText bold>{s.period}</SmbText></View><ProvDetail p={s.prov} />
        {s.lines.map((l) => <SmbRow key={l.label} label={l.label} value={l.value} />)}{s.moreCount ? <SmbText secondary small>+{s.moreCount} more item(s) not shown.</SmbText> : null}</SmbCard>)}</SmbGrid>}
      <SmbText bold>Quarterly</SmbText>
      {quarterly.length === 0 ? <SmbCard><ProvChip kind="unavailable" /><SmbText secondary small>No quarterly statements available for this company or market.</SmbText></SmbCard> : <SmbGrid>{quarterly.map((s) => <SmbCard key={`q${s.period}`}><View style={smbStyles.rowWrap}><ProvChip kind={s.prov.kind} /><SmbText bold>{s.period}</SmbText></View><ProvDetail p={s.prov} />
        {s.lines.map((l) => <SmbRow key={l.label} label={l.label} value={l.value} />)}</SmbCard>)}</SmbGrid>}
    </> : null}

    {view === 'market' ? <>
      <SmbText secondary small>Market data is not an official statement. Ratios say how they were obtained (calculated by BIAP from the inputs shown, or provided by the market data source).</SmbText>
      <SmbGrid>{rows.map(rowView)}</SmbGrid>
      {pub?.sector?.name ? <SmbCard><SmbText bold>Sector</SmbText><SmbText secondary small>{String(pub.sector.name)}</SmbText></SmbCard> : null}
    </> : null}

    {view === 'history' ? <>
      <View style={smbStyles.rowWrap}>{HISTORY_YEARS.map((y) => <SmbChip key={y} label={`${y} years`} on={years === y} onPress={() => setYears(y)} />)}</View>
      {!hs ? <SmbText secondary small>Loading…</SmbText> : <>
        <SmbCard tone={hs.short ? Brand.warning : undefined}><SmbText bold>{hs.line}</SmbText>{hs.notes.map((n, i) => <SmbText key={i} secondary small>{n}</SmbText>)}
          <View style={smbStyles.rowWrap}><ProvChip kind="calculated" /></View><SmbText secondary small>Calculated by BIAP from the official annual statements.</SmbText></SmbCard>
        <SmbGrid>{hs.rows.map((r) => <SmbCard key={r.period}><SmbText bold>{r.period}</SmbText>{r.cells.map((c) => <SmbRow key={c.label} label={c.label} value={c.value} />)}</SmbCard>)}</SmbGrid></>}
    </> : null}

    {view === 'signals' ? <SmbCard tone="#64748b"><SmbText bold>{SIGNAL_TITLE}</SmbText>
      <SmbText secondary small>These are existing BIAP agent outputs about the public company. They are shown only here, are not investment advice, and use no internal data of yours.</SmbText>
      <SmbText bold>Agent consensus</SmbText>{sig.consensus.length ? sig.consensus.map((l) => <SmbRow key={l.label} label={l.label} value={l.value} />) : <SmbText secondary small>Not available.</SmbText>}
      <SmbText bold>Risk</SmbText>{sig.risk.length ? sig.risk.map((l) => <SmbRow key={l.label} label={l.label} value={l.value} />) : <SmbText secondary small>Not available.</SmbText>}
    </SmbCard> : null}

    {view === 'update' ? <>
      <SmbCard><SmbText bold>Update modules from official statements</SmbText><SmbText secondary small>{POPULATE_NOTE}</SmbText>
        {POPULATE_MODULES.map((m) => <View key={m.id} style={{ gap: 2 }}>
          <SmbSwitch label={m.label} hint={m.what} value={popMods.includes(m.id)} onChange={(on) => setPopMods(on ? [...popMods, m.id] : popMods.filter((x) => x !== m.id))} />
          {popMods.includes(m.id) ? <SmbSwitch label={`Replace existing ${m.label} data`} hint="Off: your own saved data is kept and this module is skipped." value={!!popReplace[m.id]} onChange={(on) => setPopReplace({ ...popReplace, [m.id]: on })} /> : null}</View>)}
        <SmbButton label="Update selected modules" tone={Brand.positive} onPress={() => void populate()} disabled={busy || popMods.length === 0} /></SmbCard>
      <SmbCard tone={Brand.warning}><SmbText bold>Never filled from public data</SmbText><SmbText secondary small>{NEVER_FILLED_TEXT}</SmbText></SmbCard>
      {popResult ? <SmbCard><SmbText bold>Result</SmbText>{popResult.done.map((l, i) => <SmbText key={i} small color={Brand.positive}>{l}</SmbText>)}{popResult.skipped.map((l, i) => <SmbText key={i} small color={Brand.warning}>Skipped – {l}</SmbText>)}
        {popResult.done.length === 0 && popResult.skipped.length === 0 ? <SmbText secondary small>Nothing was changed.</SmbText> : null}</SmbCard> : null}
    </> : null}
  </SmbScreen>;
}
