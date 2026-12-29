import { useCallback, useMemo, useState } from 'react';
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View, useColorScheme, useWindowDimensions } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { router, useFocusEffect } from 'expo-router';
import { contentMaxWidth, layoutClass, responsiveStyles } from '@/lib/layout-class';
import { BottomTabInset, Brand, Colors, Fonts, MaxContentWidth, Radius, Spacing } from '@/constants/theme';
import { fetchGlobalTiers, GlobalAnalysis, GlobalInstrument, GlobalTierView, scanGlobalMarket } from '@/lib/global-api';
import { getGlobalMarketSelection, GlobalMarketSelection } from '@/lib/global-market-selection';
import { EvidenceCounts, evidenceCounts } from '@/lib/scan-summary';
import { setSelectedGlobalCompany } from '@/lib/global-company-selection';
import type { GlobalInvestmentDecision } from '@/lib/decision-tier';
import { SORT_KEY_NOTE, scoreScanSuffix, staleScanNotice } from '@/lib/scan-display';
import { DISCLAIMER, ENGINE_LABEL, investmentBadge, KIASHA_PICKS_ENGINE_NOTE, tierCounts, tierLabel, tierTone } from '@/lib/decision-tier';

type DataMode = '' | 'live' | 'cached' | 'catalog';

function tone(call: string | undefined, secondary: string) {
  const t = tierTone(call);
  if (t === 'positive') return Brand.positive;
  if (t === 'warning') return Brand.warning;
  if (t === 'negative') return Brand.negative;
  return secondary;
}

function pct(value: number | undefined) {
  return value == null || !Number.isFinite(value) ? '—' : `${Math.round(value * 100)}%`;
}

function signalChipLabel(agent: string, vote: number | null | undefined, confidence: number | null | undefined) {
  const v = Number(vote || 0);
  const conf = Number(confidence || 0);
  if (conf <= 0.001) return `${agent} · NO DATA`;
  if (Math.abs(v) <= 0.001) return `${agent} · NEUTRAL`;
  return `${agent} ${v > 0 ? '+' : ''}${v.toFixed(2)}`;
}

export default function KiashaGlobalScreen() {
  const winWidth = useWindowDimensions().width;
  const cls = layoutClass(winWidth);
  const styles = useMemo(() => ({ ...responsiveStyles(baseStyles, cls), maxWidth: { ...baseStyles.maxWidth, maxWidth: contentMaxWidth(cls) } }), [cls]);
  const colors = useColorScheme() === 'dark' ? Colors.dark : Colors.light;
  const [selection, setSelection] = useState<GlobalMarketSelection | null>(null);
  const [tiers, setTiers] = useState<GlobalTierView | null>(null);
  const tierByTicker = useMemo(() => new Map<string | undefined, GlobalInvestmentDecision>((tiers?.rows || []).map((r) => [r.ticker, r.investment])), [tiers]);
  const [picks, setPicks] = useState<GlobalAnalysis[]>([]);
  const [deepResults, setDeepResults] = useState<GlobalAnalysis[]>([]);
  const [status, setStatus] = useState('');
  const [dataMode, setDataMode] = useState<DataMode>('');
  const [evidence, setEvidence] = useState<EvidenceCounts>({ pass: 0, warn: 0, block: 0, denominator: 0, basis: 'payload_sample' });
  const [meta, setMeta] = useState({ discovered: 0, screened: 0, deep: 0, coverage: 0 });
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    const selected = await getGlobalMarketSelection();
    setSelection(selected);
    void fetchGlobalTiers(selected.country, selected.exchange).then(setTiers);
    try {
      setError('');
      const result = await scanGlobalMarket(selected.country, selected.exchange, 10);
      const extended = result as typeof result & { catalogOnly?: boolean; cachedMarketData?: boolean };
      setPicks(Array.isArray(result.recommendations) ? result.recommendations : []);
      setDeepResults(Array.isArray(result.deepResults) ? result.deepResults : []);
      setEvidence(evidenceCounts(result));
      setStatus(result.status || '');
      setDataMode(
        extended.catalogOnly || result.status === 'MARKET_DATA_REQUIRED'
          ? 'catalog'
          : extended.cachedMarketData || result.status.startsWith('CACHED_')
            ? 'cached'
            : 'live',
      );
      setMeta({
        discovered: Number(result.universeDiscovered || 0),
        screened: Number(result.universeScreened || 0),
        deep: Number(result.deepAnalyzed || 0),
        coverage: Number(result.screeningCoveragePct || 0),
      });
    } catch (err) {
      setPicks([]);
      setDeepResults([]);
      setEvidence({ pass: 0, warn: 0, block: 0, denominator: 0, basis: 'payload_sample' });
      setDataMode('');
      setError(err instanceof Error ? err.message.slice(0, 320) : 'Kiasha market scan is unavailable.');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useFocusEffect(useCallback(() => { setLoading(true); void load(); }, [load]));

  const open = async (item: GlobalAnalysis) => {
    if (!selection || !item.ticker) return;
    const instrument: GlobalInstrument = {
      country: item.country || selection.country,
      exchange: item.exchange || selection.exchange,
      currency: item.currency || selection.currency,
      ticker: item.ticker,
      name: item.name || item.ticker,
      isin: item.isin || null,
      lei: item.lei || null,
      mic_code: item.mic || selection.mic || null,
      sector: item.company?.sector || null,
      industry: item.company?.industry || null,
      lot_size: item.company?.lot_size || null,
    };
    await setSelectedGlobalCompany(instrument);
    router.push({ pathname: '/stock/[code]', params: {
      code: instrument.ticker,
      country: instrument.country,
      exchange: instrument.exchange,
      currency: instrument.currency,
      name: instrument.name,
      isin: instrument.isin || '',
      lei: instrument.lei || '',
    }} as never);
  };

  const blocked = evidence.block;
  const warned = evidence.warn;
  const passed = evidence.pass;
  const modeTone = dataMode === 'live' ? Brand.positive : dataMode ? Brand.warning : colors.textSecondary;
  const modeLabel = dataMode === 'live' ? 'LIVE MARKET DATA' : dataMode === 'cached' ? 'CACHED MARKET DATA' : dataMode === 'catalog' ? 'CATALOG READY · PRICE/HISTORY PENDING' : '';

  return <SafeAreaView style={[styles.safe, { backgroundColor: colors.background }]}>
    <ScrollView refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); void load(); }} tintColor={Brand.primary} />} contentContainerStyle={styles.content} showsVerticalScrollIndicator={false}>
      <View style={styles.maxWidth}>
        <View style={styles.header}><View style={{ flex: 1 }}><Text style={[styles.title, { color: colors.text }]}>Kiasha Global</Text><Text style={[styles.subtitle, { color: colors.textSecondary }]}>Market selection, deep analysis and evidence-gated ranking</Text></View><Pressable onPress={() => router.push('/global')} style={[styles.marketButton, { borderColor: Brand.primary }]}><Text style={styles.marketButtonText}>Change market</Text></Pressable></View>

        <View style={[styles.hero, { backgroundColor: colors.backgroundElement }]}>
          <Text style={[styles.heroEyebrow, { color: Brand.primary }]}>ACTIVE MARKET</Text>
          <Text style={[styles.heroMarket, { color: colors.text }]}>{selection ? `${selection.countryName} • ${selection.exchangeLabel}` : 'Loading…'}</Text>
          <Text style={[styles.heroText, { color: colors.textSecondary }]}>Kiasha screens tradability first, then runs Fundamental, Risk, Forecast, Comparison, Quality and Liquidity agents. Evidence/Verification must PASS before a new BUY candidate can be promoted.</Text>
          <View style={styles.badges}><View style={[styles.badge, { backgroundColor: colors.backgroundSelected }]}><Text style={[styles.badgeText, { color: colors.text }]}>6 scoring agents</Text></View><View style={[styles.badge, { backgroundColor: colors.backgroundSelected }]}><Text style={[styles.badgeText, { color: colors.text }]}>Evidence gate</Text></View><View style={[styles.badge, { backgroundColor: colors.backgroundSelected }]}><Text style={[styles.badgeText, { color: colors.text }]}>Portfolio agent next</Text></View></View>
        </View>

        {loading ? <ActivityIndicator color={Brand.primary} style={{ marginTop: 36 }} /> : error ? <View style={[styles.empty, { backgroundColor: colors.backgroundElement }]}><Text style={[styles.emptyTitle, { color: colors.text }]}>Scan unavailable</Text><Text style={[styles.emptyText, { color: colors.textSecondary }]}>{error}</Text></View> : <>
          {modeLabel ? <View style={[styles.modeCard, { backgroundColor: colors.backgroundElement, borderColor: modeTone }]}><Text style={[styles.modeTitle, { color: modeTone }]}>{modeLabel}</Text><Text style={[styles.modeText, { color: colors.textSecondary }]}>{dataMode === 'catalog' ? `The real exchange catalog contains ${meta.discovered || 'available'} instruments. Kiasha is intentionally withholding ranking until verified price/history data exists.` : dataMode === 'cached' ? 'Kiasha is using saved verified market snapshots. Original price timestamps are preserved and stale evidence can still be blocked.' : 'Kiasha is using the configured live market feed and the normal evidence-gated pipeline.'}</Text></View> : null}

          <View style={styles.metrics}><View style={[styles.metric, { backgroundColor: colors.backgroundElement }]}><Text style={[styles.metricValue, { color: colors.text }]}>{meta.discovered || '—'}</Text><Text style={[styles.metricLabel, { color: colors.textSecondary }]}>discovered</Text></View><View style={[styles.metric, { backgroundColor: colors.backgroundElement }]}><Text style={[styles.metricValue, { color: colors.text }]}>{meta.deep || deepResults.length || '—'}</Text><Text style={[styles.metricLabel, { color: colors.textSecondary }]}>deep analyzed</Text></View><View style={[styles.metric, { backgroundColor: colors.backgroundElement }]}><Text style={[styles.metricValue, { color: colors.text }]}>{tiers?.counts ? tiers.counts.BUY ?? 0 : picks.length}</Text><Text style={[styles.metricLabel, { color: colors.textSecondary, }]}>{tiers?.counts ? 'BUY' : 'qualified BUY'}</Text></View></View>

          {dataMode !== 'catalog' ? <View style={[styles.evidenceStrip, { backgroundColor: colors.backgroundElement }]}><Text style={[styles.stripTitle, { color: colors.text }]}>Evidence gate</Text><Text style={[styles.stripText, { color: Brand.positive }]}>PASS {passed}</Text><Text style={[styles.stripText, { color: Brand.warning }]}>WARN {warned}</Text><Text style={[styles.stripText, { color: Brand.negative }]}>BLOCK {blocked}</Text><Text style={[styles.stripText, { color: colors.textSecondary }]}>of {evidence.denominator}{evidence.basis === 'payload_sample' ? ' shown' : ' analyzed'}</Text></View> : null}

          {(() => { const n = staleScanNotice((tiers?.rows || []).map((r) => r.investment?.analyzedAt)); return n ? <View style={[styles.modeCard, { backgroundColor: colors.backgroundElement, borderColor: Brand.warning }]}><Text style={[styles.modeTitle, { color: Brand.warning }]}>{n.level === 'stale' ? 'STALE DATA' : 'SCAN DATE UNKNOWN'}</Text><Text style={[styles.modeText, { color: colors.textSecondary }]}>{n.text}</Text></View> : null; })()}
          {tiers ? <View style={[styles.tierCard, { backgroundColor: colors.backgroundElement }]}>
            <Text style={[styles.stripTitle, { color: colors.text, flex: 0 }]}>{ENGINE_LABEL.investment}</Text>
            <Text style={[styles.pickMeta, { color: colors.textSecondary }]}>{tierCounts(tiers.counts)}</Text>
            <Text style={[styles.pickMeta, { color: colors.textSecondary }]}>{SORT_KEY_NOTE}</Text>
            {tiers.rows.slice(0, 10).map((row, index) => <Pressable key={`tier-${row.ticker}-${index}`} onPress={() => { void open({ ticker: row.ticker, name: row.name || row.ticker } as GlobalAnalysis); }} style={styles.reviewed}>
              <View style={{ flex: 1 }}><Text style={[styles.ticker, { color: colors.text }]}>#{index + 1} {row.ticker}</Text><Text numberOfLines={1} style={[styles.name, { color: colors.textSecondary }]}>{row.name}</Text>{row.investment.score != null ? <Text style={[styles.pickMeta, { color: colors.textSecondary }]}>{`Score ${Number(row.investment.score).toFixed(3)}${scoreScanSuffix(row.investment.analyzedAt)}`}</Text> : null}</View>
              <View style={{ alignItems: 'flex-end' }}><Text style={[styles.call, { color: tone(row.investment.tier, colors.textSecondary) }]}>{tierLabel(row.investment.tier)}</Text>{investmentBadge(row.investment).notice ? <Text style={[styles.notice, { color: Brand.warning }]}>{investmentBadge(row.investment).notice}</Text> : null} {investmentBadge(row.investment).gate ? <Text style={[styles.notice, { color: Brand.warning }]}>{investmentBadge(row.investment).gate}</Text> : null}</View>
            </Pressable>)}
            <Text style={[styles.pickMeta, { color: colors.textSecondary }]}>{DISCLAIMER}</Text>
          </View> : null}
          <View style={styles.sectionRow}><Text style={[styles.sectionTitle, { color: colors.text }]}>{`Kiasha picks · ${ENGINE_LABEL.conservative}`}</Text><Text style={[styles.sectionMeta, { color: colors.textSecondary }]}>{status || 'scan complete'}</Text></View>
          <Text style={[styles.sectionMeta, { color: colors.textSecondary, marginBottom: 6 }]}>{KIASHA_PICKS_ENGINE_NOTE}</Text>
          {picks.length ? <Text style={[styles.sectionMeta, { color: colors.textSecondary, marginBottom: 6 }]}>{SORT_KEY_NOTE}</Text> : null}
          {dataMode === 'catalog' ? <View style={[styles.empty, { backgroundColor: colors.backgroundElement }]}><Text style={[styles.emptyTitle, { color: colors.text }]}>Ranking pending verified market data</Text><Text style={[styles.emptyText, { color: colors.textSecondary }]}>The exchange universe is available, but Kiasha will not rank stocks or manufacture a Top 10 from reference metadata alone. Once verified price/history is seeded, the same six agents and Evidence gate run automatically.</Text></View> : picks.length ? picks.map((pick, index) => {
            const badge = investmentBadge(pick.investment ?? tierByTicker.get(pick.ticker));
            const c = tone(badge.tier, colors.textSecondary);
            const signals = Array.isArray(pick.signals) ? pick.signals : [];
            return <Pressable key={`${pick.ticker}-${index}`} onPress={() => { void open(pick); }} style={[styles.pick, { backgroundColor: colors.backgroundElement }]}>
              <View style={styles.pickTop}><View style={[styles.rank, { backgroundColor: Brand.primary }]}><Text style={styles.rankText}>#{index + 1}</Text></View><View style={{ flex: 1 }}><Text style={[styles.ticker, { color: colors.text }]}>{pick.ticker}</Text><Text numberOfLines={1} style={[styles.name, { color: colors.textSecondary }]}>{pick.name}</Text></View><View style={{ alignItems: 'flex-end' }}><Text style={[styles.call, { color: c }]}>{badge.label}</Text>{badge.notice ? <Text style={[styles.notice, { color: Brand.warning }]}>{badge.notice}</Text> : null} {badge.gate ? <Text style={[styles.notice, { color: Brand.warning }]}>{badge.gate}</Text> : null}<Text style={[styles.conf, { color: colors.textSecondary }]}>{pct(pick.confidence)} confidence</Text></View></View>
              <View style={styles.agentRow}>{signals.map((signal) => <View key={signal.agent} style={[styles.agentChip, { borderColor: colors.backgroundSelected }]}><Text style={[styles.agentChipText, { color: signal.vote >= .25 ? Brand.positive : signal.vote <= -.25 ? Brand.negative : colors.textSecondary }]}>{signalChipLabel(signal.agent, signal.vote, signal.confidence)}</Text></View>)}</View>
              <Text style={[styles.pickMeta, { color: colors.textSecondary }]}>Score {pick.score == null ? '—' : pick.score.toFixed(3)}{scoreScanSuffix(pick.analyzedAt)} • Evidence {pick.evidence?.status || '—'} • tap for full analysis</Text>
            </Pressable>;
          }) : <>
            {tiers?.rows.length ? <Text style={[styles.pickMeta, { color: colors.textSecondary }]}>No stock passes the stricter conservative rule; the investment ranking above is the primary view.</Text> : <View style={[styles.empty, { backgroundColor: colors.backgroundElement }]}><Text style={[styles.emptyTitle, { color: colors.text }]}>{tiers?.rows.length ? 'No conservative-rule BUY candidates' : 'No qualified BUY candidates'}</Text><Text style={[styles.emptyText, { color: colors.textSecondary }]}>{tiers?.rows.length ? 'The investment tiers above are the primary ranking. ' : ''}This is a valid analytical result. Kiasha will not fill a Top 10 list with weaker names when evidence or confidence is insufficient.</Text></View>}
            {deepResults.length ? <>
              <View style={styles.sectionRow}><Text style={[styles.sectionTitle, { color: colors.text }]}>Analyzed stocks</Text><Text style={[styles.sectionMeta, { color: colors.textSecondary }]}>tap any stock for decision table</Text></View>
              <Text style={[styles.sectionMeta, { color: colors.textSecondary, marginBottom: 6 }]}>{SORT_KEY_NOTE}</Text>
              {deepResults.map((item, index) => {
                const badge = investmentBadge(item.investment ?? tierByTicker.get(item.ticker));
                const c = tone(badge.tier, colors.textSecondary);
                return <Pressable key={`reviewed-${item.ticker}-${index}`} onPress={() => { void open(item); }} style={[styles.reviewed, { backgroundColor: colors.backgroundElement }]}>
                  <View style={{ flex: 1 }}><Text style={[styles.ticker, { color: colors.text }]}>{item.ticker}</Text><Text numberOfLines={1} style={[styles.name, { color: colors.textSecondary }]}>{item.name || item.ticker}</Text><Text style={[styles.pickMeta, { color: colors.textSecondary }]}>Evidence {item.evidence?.status || '—'} • Score {item.score == null ? '—' : item.score.toFixed(3)}{scoreScanSuffix(item.analyzedAt)} • open decision table</Text></View>
                  <View style={{ alignItems: 'flex-end' }}><Text style={[styles.call, { color: c }]}>{badge.label}</Text>{badge.notice ? <Text style={[styles.notice, { color: Brand.warning }]}>{badge.notice}</Text> : null} {badge.gate ? <Text style={[styles.notice, { color: Brand.warning }]}>{badge.gate}</Text> : null}</View>
                </Pressable>;
              })}
            </> : null}
          </>}

          <View style={[styles.coverage, { backgroundColor: colors.backgroundElement }]}><Text style={[styles.coverageTitle, { color: colors.text }]}>Market coverage</Text><Text style={[styles.coverageText, { color: colors.textSecondary }]}>Universe screened: {meta.screened || '—'} • screening coverage: {meta.coverage ? `${meta.coverage.toFixed(1)}%` : '—'} • deep analyses: {meta.deep || deepResults.length}. Pull down to run again.</Text></View>
        </>}

        <View style={[styles.portfolioCard, { backgroundColor: colors.backgroundElement }]}><Text style={[styles.portfolioTitle, { color: colors.text }]}>Next: Global Portfolio Agent</Text><Text style={[styles.portfolioText, { color: colors.textSecondary }]}>Compare several exchanges at once, combine only evidence-qualified candidates, and see a final analytical table explaining which agent criteria supported each proposed position.</Text><Pressable onPress={() => router.push('/portfolio')} style={[styles.action, { backgroundColor: Brand.primary }]}><Text style={styles.actionText}>Open Portfolio Agent</Text></Pressable></View>

        <Text style={[styles.disclaimer, { color: colors.textSecondary }]}>BIAP Global is research and decision support. Missing or stale evidence can force NO_RECOMMENDATION. Live broker execution remains separate and disabled until the execution/compliance gates are implemented.</Text>
      </View>
    </ScrollView>
  </SafeAreaView>;
}

const baseStyles = StyleSheet.create({
  safe: { flex: 1 }, content: { paddingHorizontal: Spacing.three, paddingBottom: BottomTabInset + Spacing.six }, maxWidth: { maxWidth: MaxContentWidth, width: '100%', alignSelf: 'center' },
  header: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingTop: Spacing.four, paddingBottom: Spacing.three }, title: { fontFamily: Fonts.sans, fontSize: 26, fontWeight: '900' }, subtitle: { fontFamily: Fonts.sans, fontSize: 10.5, marginTop: 3 }, marketButton: { borderWidth: 1, borderRadius: 20, paddingHorizontal: 12, paddingVertical: 8 }, marketButtonText: { color: Brand.primary, fontFamily: Fonts.sans, fontSize: 10, fontWeight: '900' },
  hero: { borderRadius: Radius.lg, padding: Spacing.four }, heroEyebrow: { fontFamily: Fonts.mono, fontSize: 9, fontWeight: '900' }, heroMarket: { fontFamily: Fonts.sans, fontSize: 20, fontWeight: '900', marginTop: 6 }, heroText: { fontFamily: Fonts.sans, fontSize: 10.5, lineHeight: 17, marginTop: 7 }, badges: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 12 }, badge: { borderRadius: 16, paddingHorizontal: 9, paddingVertical: 6 }, badgeText: { fontFamily: Fonts.sans, fontSize: 9, fontWeight: '800' },
  modeCard: { borderWidth: 1, borderRadius: Radius.md, padding: 12, marginTop: 10 }, modeTitle: { fontFamily: Fonts.mono, fontSize: 9, fontWeight: '900' }, modeText: { fontFamily: Fonts.sans, fontSize: 9.5, lineHeight: 15, marginTop: 5 },
  metrics: { flexDirection: 'row', gap: 8, marginTop: 10 }, metric: { flex: 1, borderRadius: Radius.md, paddingVertical: 14, alignItems: 'center' }, metricValue: { fontFamily: Fonts.mono, fontSize: 17, fontWeight: '900' }, metricLabel: { fontFamily: Fonts.sans, fontSize: 8.5, marginTop: 3 },
  evidenceStrip: { flexDirection: 'row', alignItems: 'center', gap: 12, borderRadius: Radius.md, padding: 12, marginTop: 10 }, stripTitle: { fontFamily: Fonts.sans, fontSize: 10.5, fontWeight: '900', flex: 1 }, stripText: { fontFamily: Fonts.mono, fontSize: 9, fontWeight: '900' },
  sectionRow: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: 20, marginBottom: 8 }, sectionTitle: { fontFamily: Fonts.sans, fontSize: 16, fontWeight: '900' }, sectionMeta: { fontFamily: Fonts.mono, fontSize: 8.5 },
  pick: { borderRadius: Radius.lg, padding: Spacing.three, marginBottom: 8 },
  reviewed: { borderRadius: Radius.md, padding: Spacing.three, marginBottom: 7, flexDirection: 'row', alignItems: 'center', gap: 10 }, pickTop: { flexDirection: 'row', alignItems: 'center', gap: 10 }, rank: { width: 34, height: 34, borderRadius: 17, alignItems: 'center', justifyContent: 'center' }, rankText: { color: '#fff', fontFamily: Fonts.mono, fontSize: 9, fontWeight: '900' }, ticker: { fontFamily: Fonts.mono, fontSize: 15, fontWeight: '900' }, name: { fontFamily: Fonts.sans, fontSize: 9.5, marginTop: 2 }, call: { fontFamily: Fonts.mono, fontSize: 8.5, fontWeight: '900' }, conf: { fontFamily: Fonts.mono, fontSize: 8, marginTop: 3 }, agentRow: { flexDirection: 'row', flexWrap: 'wrap', gap: 5, marginTop: 10 }, agentChip: { borderWidth: 1, borderRadius: 14, paddingHorizontal: 7, paddingVertical: 4 }, agentChipText: { fontFamily: Fonts.mono, fontSize: 7.5, fontWeight: '800' }, pickMeta: { fontFamily: Fonts.mono, fontSize: 8.5, marginTop: 9 },
  tierCard: { borderRadius: Radius.md, padding: 12, marginTop: 10 }, notice: { fontFamily: Fonts.sans, fontSize: 8.5, fontWeight: '700', marginTop: 2 },
  empty: { borderRadius: Radius.lg, padding: Spacing.four, marginTop: 12 }, emptyTitle: { fontFamily: Fonts.sans, fontSize: 13, fontWeight: '900' }, emptyText: { fontFamily: Fonts.sans, fontSize: 10.5, lineHeight: 17, marginTop: 5 }, coverage: { borderRadius: Radius.lg, padding: Spacing.three, marginTop: 12 }, coverageTitle: { fontFamily: Fonts.sans, fontSize: 12, fontWeight: '900' }, coverageText: { fontFamily: Fonts.sans, fontSize: 9.5, lineHeight: 15, marginTop: 4 },
  portfolioCard: { borderRadius: Radius.lg, padding: Spacing.four, marginTop: 18 }, portfolioTitle: { fontFamily: Fonts.sans, fontSize: 14, fontWeight: '900' }, portfolioText: { fontFamily: Fonts.sans, fontSize: 10.5, lineHeight: 17, marginTop: 6 }, action: { minHeight: 46, borderRadius: Radius.md, alignItems: 'center', justifyContent: 'center', marginTop: 12 }, actionText: { color: '#fff', fontFamily: Fonts.sans, fontSize: 11, fontWeight: '900' }, disclaimer: { fontFamily: Fonts.sans, fontSize: 9.5, lineHeight: 15, textAlign: 'center', marginTop: 22 },
});