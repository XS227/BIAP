import { LIVE_ANALYSIS_LABEL, LIVE_MAY_DIFFER, scoreScanSuffix, sourceTag } from '@/lib/scan-display';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { ActivityIndicator, Linking, Platform, Pressable, RefreshControl, ScrollView, StyleSheet, Text, View, useColorScheme, useWindowDimensions } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { router, useLocalSearchParams } from 'expo-router';
import { BottomTabInset, Brand, Colors, Fonts, MaxContentWidth, Radius, Spacing } from '@/constants/theme';
import { analyzeGlobalInstrument, GlobalAnalysis, GlobalAgentSignal, GlobalInstrument } from '@/lib/global-api';
import { getGlobalMarketSelection } from '@/lib/global-market-selection';
import * as Print from 'expo-print';
import * as Sharing from 'expo-sharing';
import { reportHtml } from '@/lib/smb-export';
import { stockReportCharts, stockReportSections } from '@/lib/stock-report';
import { conservativeLine, DISCLAIMER, gateText, engineScoreLines, ENGINE_LABEL, ENGINES_LINE, investmentBadge, reasonLine, tierLabel, tierTone } from '@/lib/decision-tier';
import { isSupportedGlobalEquityInstrument, unsupportedGlobalInstrumentMessage } from '@/lib/global-equity-filter';
import { reportingCurrencyNote, reportingSuffix } from '@/lib/reporting-currency';
import { AgentSections } from '@/components/agent-sections';
import { statementStatus } from '@/lib/statement-status';
import { dataLimitationLines, fundamentalFreshnessLines, governanceReasonLines } from '@/lib/freshness-labels';
import { DisplayModeToggle, MarketsCharts, PriceChart, useDisplayMode } from '@/components/markets-charts';
import { contentMaxWidth, dataFontSize, layoutClass } from '@/lib/layout-class';
import { chartSpecs, priceChartModel, showCharts, showTable } from '@/lib/markets-charts-data';
import { betaText, breakdownLines, compactAmount, comparisonLines, distressExplainer, dividendText, dataAgeNote, freshnessLines, governanceLines, metricsAuditLines, peerTableLines, sourceLines, ttmLines } from '@/lib/markets-views';

function n(value: number | null | undefined, digits = 2) {
  if (value == null || !Number.isFinite(Number(value))) return '—';
  // "-0" / "-0.000" (a tiny negative rounded to zero) is shown as plain zero
  return Number(value).toLocaleString('en-US', { maximumFractionDigits: digits }).replace(/^-(0(?:\.0+)?)$/, '$1');
}

function priceN(value: number | null | undefined) {
  if (value == null || !Number.isFinite(Number(value))) return '—';
  const x = Math.abs(Number(value));
  const digits = x >= 1 ? 2 : x >= 0.1 ? 3 : x >= 0.01 ? 4 : x >= 0.001 ? 5 : 6;
  return Number(value).toLocaleString('en-US', { maximumFractionDigits: digits });
}

function pct(value: number | null | undefined, digits = 1) {
  if (value == null || !Number.isFinite(Number(value))) return '—';
  return `${Number(value).toLocaleString('en-US', { maximumFractionDigits: digits })}%`;
}

function friendly(value: string | null | undefined) {
  if (!value) return '—';
  return value.toLowerCase().replace(/_/g, ' ').replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function ratio(numerator: number | null | undefined, denominator: number | null | undefined, pctValue = false) {
  if (numerator == null || denominator == null || Number(denominator) === 0) return null;
  const value = Number(numerator) / Number(denominator);
  return pctValue ? value * 100 : value;
}

function sourceName(provider: string | null | undefined) {
  const key = String(provider || '').toLowerCase();
  if (key.startsWith('cached:')) {
    if (key.includes('yahoo-public-chart')) return 'Verified market cache';
    return 'Verified fundamentals cache';
  }
  if (key.includes('sec-edgar')) return 'SEC EDGAR · Official filing';
  if (key.includes('esef')) return 'ESEF · Official filing';
  if (key.includes('yahoo-public-chart')) return 'Yahoo · Public market history';
  if (key.includes('biap-derived-metrics')) return 'BIAP · Derived metrics';
  if (key.includes('official-issuer')) return 'Issuer · Official financial statement';
  return provider ? provider.replace(/[-_]/g, ' ') : 'Source';
}

function sourceTypeName(value: string | null | undefined) {
  const key = String(value || '').toLowerCase();
  if (key.includes('official_regulatory')) return 'Official regulatory evidence';
  if (key.includes('official_issuer')) return 'Official issuer evidence';
  if (key.includes('daily_market_history_cache')) return 'Verified cached market history';
  if (key.includes('public_daily_market_history')) return 'Public market history';
  if (key.includes('derived')) return 'Derived analytical metric';
  return value ? value.replace(/_/g, ' ') : 'Evidence';
}

function decisionColor(call: string | undefined, secondary: string) {
  const t = tierTone(call);
  if (t === 'positive') return Brand.positive;
  if (t === 'warning') return Brand.warning;
  if (t === 'negative') return Brand.negative;
  return secondary;
}

function signalColor(signal: GlobalAgentSignal, secondary: string) {
  if (signal.vote >= 0.25) return Brand.positive;
  if (signal.vote <= -0.25) return Brand.negative;
  return secondary;
}

function Metric({ label, value, colors }: { label: string; value: string; colors: typeof Colors.light | typeof Colors.dark }) {
  return <View style={[styles.metric, { backgroundColor: colors.backgroundElement }]}><Text style={[styles.metricValue, { color: colors.text }]}>{value}</Text><Text style={[styles.metricLabel, { color: colors.textSecondary }]}>{label}</Text></View>;
}

function creditStatusLabel(value: string | null | undefined) {
  const key = String(value || '').trim().toUpperCase();
  if (!key) return '—';
  if (key.includes('INSUFFICIENT')) return 'INSUFFICIENT DATA';
  if (key.includes('NOT SCORED')) return 'NOT SCORED';
  return friendly(value);
}

function signalDisplay(signal: GlobalAgentSignal) {
  const confidence = Number(signal.confidence || 0);
  const vote = Number(signal.vote || 0);
  if (confidence <= 0.001) return 'NO DATA';
  if (Math.abs(vote) <= 0.001) return 'NEUTRAL';
  return `${vote > 0 ? '+' : ''}${n(vote, 3)}`;
}

function AgentCard({ signal, colors }: { signal: GlobalAgentSignal; colors: typeof Colors.light | typeof Colors.dark }) {
  const tone = signalColor(signal, colors.textSecondary);
  const name = signal.agent.charAt(0).toUpperCase() + signal.agent.slice(1);
  // The advisory Risk Agent section below has its own card; this one is the scoring engine's risk vote.
  const title = signal.agent === 'risk' ? 'Risk signal (engine score)' : `${name} Agent`;
  const label = signalDisplay(signal);
  const hasData = Number(signal.confidence || 0) > 0.001;
  return <View style={[styles.agentCard, { backgroundColor: colors.backgroundElement, borderColor: colors.backgroundSelected }]}>
    <View style={styles.rowBetween}><Text style={[styles.agentName, { color: colors.text }]}>{title}</Text><Text style={[styles.agentVote, { color: tone }]}>{label}</Text></View>
    <Text style={[styles.agentConfidence, { color: colors.textSecondary }]}>{hasData ? `Confidence ${Math.round((signal.confidence || 0) * 100)}% • verified inputs available` : 'No verified inputs available'}</Text>
    <Text style={[styles.agentReason, { color: colors.textSecondary }]}>{signal.reasoning || (hasData ? 'Verified inputs produced a neutral signal.' : 'No verified signal data.')}</Text>
  </View>;
}

export default function GlobalStockDetailScreen() {
  const params = useLocalSearchParams<{ code?: string; country?: string; exchange?: string; currency?: string; name?: string; isin?: string; lei?: string }>();
  const colors = useColorScheme() === 'dark' ? Colors.dark : Colors.light;
  const winWidth = useWindowDimensions().width;
  const cls = layoutClass(winWidth);
  const rowFont = dataFontSize(cls);
  const [analysis, setAnalysis] = useState<GlobalAnalysis | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    const ticker = String(params.code || '').trim();
    if (!ticker) { setError('Ticker is missing.'); setLoading(false); return; }
    try {
      setError('');
      const selected = await getGlobalMarketSelection();
      const instrument: GlobalInstrument = {
        country: String(params.country || selected.country).toUpperCase(),
        exchange: String(params.exchange || selected.exchange),
        currency: String(params.currency || selected.currency).toUpperCase(),
        ticker,
        name: String(params.name || ticker),
        isin: params.isin ? String(params.isin) : null,
        lei: params.lei ? String(params.lei) : null,
      };
      if (!isSupportedGlobalEquityInstrument(instrument)) {
        setAnalysis(null);
        setError(unsupportedGlobalInstrumentMessage(instrument));
        return;
      }
      setAnalysis(await analyzeGlobalInstrument(instrument));
    } catch (err) {
      setAnalysis(null);
      setError(err instanceof Error ? err.message.slice(0, 320) : 'Analysis is unavailable.');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [params.code, params.country, params.exchange, params.currency, params.name, params.isin, params.lei]);

  useEffect(() => { setLoading(true); void load(); }, [load]);
  const company = analysis?.company;
  const agentInstrument = useMemo<GlobalInstrument | null>(() => analysis ? { country: analysis.country || String(params.country || ''), exchange: analysis.exchange || String(params.exchange || ''), currency: analysis.currency || String(params.currency || ''), ticker: analysis.ticker || String(params.code || ''), name: analysis.name || analysis.ticker || String(params.code || ''), isin: params.isin ? String(params.isin) : null, lei: params.lei ? String(params.lei) : null } : null, [analysis?.country, analysis?.exchange, analysis?.currency, analysis?.ticker, analysis?.name, params.country, params.exchange, params.currency, params.isin, params.lei]);
  const sourcePlan = analysis?.sourcePlan;
  const decision = analysis?.decisionTable;
  const governance = analysis?.governance;
  const distress = analysis?.distress;
  const credit = analysis?.creditScoring;
  const signals = Array.isArray(analysis?.signals) ? analysis!.signals! : [];
  const sources = Array.isArray(company?.sources) ? company!.sources! : [];
  const callTone = decisionColor(analysis?.call, colors.textSecondary);
  const badgeTone = decisionColor(analysis?.investment?.tier ?? analysis?.call, colors.textSecondary);
  const price = company?.price;
  const priceTimestamp = company?.price_observed_at;
  const lowPriceWarning = price != null && Number.isFinite(Number(price)) && Number(price) > 0 && Number(price) < 0.1;
  const extremeVolatilityWarning = company?.volatility_annualized_pct != null && Number(company.volatility_annualized_pct) >= 250;
  const dm = useMemo(() => {
    const server = decision?.metrics || {};
    const position52wPct = server.position52wPct ?? (
      company?.price != null && company?.price_52w_low != null && company?.price_52w_high != null && Number(company.price_52w_high) > Number(company.price_52w_low)
        ? Math.max(0, Math.min(100, (Number(company.price) - Number(company.price_52w_low)) / (Number(company.price_52w_high) - Number(company.price_52w_low)) * 100))
        : null
    );
    const peVsSectorPct = server.peVsSectorPct ?? (
      company?.pe != null && Number(company.pe) > 0 && company?.sector_pe != null && Number(company.sector_pe) > 0
        ? (Number(company.pe) / Number(company.sector_pe) - 1) * 100
        : null
    );
    return {
      ...server,
      position52wPct,
      volumeVs30d: server.volumeVs30d ?? ratio(company?.volume_today, company?.avg_volume_30d),
      peVsSectorPct,
      dividendYieldPct: server.dividendYieldPct ?? company?.dividend_yield_pct ?? null,
      debtToEquity: server.debtToEquity ?? ratio(company?.total_debt, company?.total_equity),
      currentRatio: server.currentRatio ?? ratio(company?.current_assets, company?.current_liabilities),
      roePct: server.roePct ?? ratio(company?.net_income, company?.total_equity, true),
      roaPct: server.roaPct ?? ratio(company?.net_income, company?.total_assets, true),
    };
  }, [company, decision?.metrics]);
  const [displayMode, setDisplayMode] = useDisplayMode();
  const charts = useMemo(() => chartSpecs(analysis), [analysis]);
  const priceModel = useMemo(() => priceChartModel(analysis?.marketViews?.priceHistory), [analysis]);
  const [pdfMsg, setPdfMsg] = useState('');
  const exportPdf = async () => {
    if (!analysis) return;
    setPdfMsg('Preparing the PDF…');
    try {
      const age = dataAgeNote(analysis.marketViews);
      const warnings = [investmentBadge(analysis.investment).notice, gateText(analysis.blockingGate ?? analysis.investment?.blockingGate), age.level === 'ok' ? '' : age.text].filter((x): x is string => Boolean(x));
      const html = reportHtml({
        title: `BIAP Global · ${analysis.ticker}`, company: `${analysis.company?.name || analysis.ticker} · ${analysis.exchange || ''} ${analysis.country || ''}`.trim(),
        sections: stockReportSections({ decisionRows, views: analysis.marketViews, stored: analysis.storedScanEvidence, interim: analysis.fundamentalEvidence?.interimEvidence, hasInvestmentRanking: Boolean(analysis.investment), warnings }),
        charts: stockReportCharts(priceModel), notice: `${DISCLAIMER}. Research support only. No missing value is estimated; a stored BLOCK stays until the next scan.`, generated: new Date().toISOString().slice(0, 10),
      });
      if (Platform.OS === 'web') { await Print.printAsync({ html }); setPdfMsg(''); return; }
      const f = await Print.printToFileAsync({ html });
      if (await Sharing.isAvailableAsync()) await Sharing.shareAsync(f.uri, { mimeType: 'application/pdf', dialogTitle: `BIAP ${analysis.ticker}` });
      setPdfMsg('');
    } catch (e) { setPdfMsg(e instanceof Error ? e.message : 'The PDF could not be created.'); }
  };
  const marketRows = useMemo(() => [
    ['Price', price == null ? '—' : `${priceN(price)} ${analysis?.currency || ''}`],
    ['52-week range', company?.price_52w_low == null || company?.price_52w_high == null ? '—' : `${priceN(company.price_52w_low)} – ${priceN(company.price_52w_high)}`],
    ['1M / 3M / 6M', `${pct(company?.return_1m_pct)} / ${pct(company?.return_3m_pct)} / ${pct(company?.return_6m_pct)}`],
    ['Annualized volatility', pct(company?.volatility_annualized_pct)],
    ['Max drawdown', pct(company?.max_drawdown_pct)],
    ['Beta', betaText(analysis?.marketViews, company?.beta)],
    [analysis?.country === 'DE' ? 'Volume / 30d avg. (Xetra only)' : 'Volume / 30d avg.', `${n(company?.volume_today, 0)} / ${n(company?.avg_volume_30d, 0)}`],
  ], [company, price, analysis?.currency, analysis?.country, analysis?.marketViews]);
  const valuationRows = useMemo(() => [
    ['Market cap', compactAmount(company?.market_cap, analysis?.currency)], ['P/E', n(company?.pe)], ['P/B', n(company?.pb)], ['EV/EBITDA', n(company?.ev_ebitda)], ['Peer benchmark P/E', n(company?.sector_pe)],
    ['Dividend yield', dividendText(analysis?.marketViews, company?.dividend_yield_pct)], [`EPS${reportingSuffix(company)}`, n(company?.eps)], [`Book value / share${reportingSuffix(company)}`, n(company?.book_value_per_share)],
  ], [company, analysis?.marketViews]);
  const financialRows = useMemo(() => [
    [`Revenue${reportingSuffix(company)}`, compactAmount(company?.revenue)], ['Revenue YoY', pct(company?.revenue_yoy_pct)], [`Net income${reportingSuffix(company)}`, compactAmount(company?.net_income)], ['Net margin', pct(company?.net_margin_pct)],
    [`Assets${reportingSuffix(company)}`, compactAmount(company?.total_assets)], [`Liabilities${reportingSuffix(company)}`, compactAmount(company?.total_liabilities)], [`Equity${reportingSuffix(company)}`, compactAmount(company?.total_equity)], [`Operating cash flow${reportingSuffix(company)}`, compactAmount(company?.operating_cash_flow)], [`Free cash flow${reportingSuffix(company)}`, compactAmount(company?.free_cash_flow)], [`Debt${reportingSuffix(company)}`, compactAmount(company?.total_debt)],
  ], [company]);

  const valuationMissing = [
    company?.market_cap, company?.pe, company?.pb, company?.ev_ebitda,
    company?.sector_pe, company?.dividend_yield_pct, company?.eps, company?.book_value_per_share,
  ].every((value) => value == null);
  const fundamentalsMissing = [
    company?.revenue, company?.net_income, company?.total_assets, company?.total_liabilities,
    company?.total_equity, company?.operating_cash_flow, company?.free_cash_flow, company?.total_debt,
  ].every((value) => value == null);

  const decisionRows = useMemo(() => [
    ...(analysis?.investment ? [['Investment tier', tierLabel(analysis.investment.tier)], ['Conservative rule (reference)', friendly(analysis?.call)]] : [['Kiasha call', friendly(analysis?.call)]]),
    [`Decision confidence${sourceTag(analysis, 'decisionConfidence')}`, analysis?.decisionConfidence == null ? (analysis?.confidence == null ? '—' : `${analysis.confidence.toFixed(3)}`) : `${analysis.decisionConfidence.toFixed(3)}`],
    [`Evidence confidence${sourceTag(analysis, 'evidenceConfidence')}`, analysis?.evidenceConfidence == null ? '—' : `${analysis.evidenceConfidence.toFixed(3)}`],
    [`Overall calibrated${sourceTag(analysis, 'overallCalibratedConfidence')}`, analysis?.overallCalibratedConfidence == null ? (analysis?.confidence == null ? '—' : `${analysis.confidence.toFixed(3)}`) : `${analysis.overallCalibratedConfidence.toFixed(3)}`],
    ['Short-term outlook', friendly(decision?.shortTermOutlook)],
    ['Long-term outlook', friendly(decision?.longTermOutlook)],
    ['Momentum', friendly(decision?.momentum)],
    ['Risk level', friendly(decision?.riskLevel)],
    ['Drawdown risk', friendly(decision?.drawdownRisk)],
    ['52-week position', pct(dm?.position52wPct)],
    ['Volume vs 30d', dm?.volumeVs30d == null ? '—' : `${n(dm.volumeVs30d, 2)}x`],
    ['Valuation vs peers', friendly(decision?.valuationView)],
    ['P/E vs peer benchmark', pct(dm?.peVsSectorPct)],
    ['Dividend / income', friendly(decision?.incomeProfile)],
    ['Dividend yield', pct(dm?.dividendYieldPct)],
    ['Financial debt / equity (D/E)', dm?.debtToEquity == null ? '—' : `${n(dm.debtToEquity, 2)}x`],
    ['Total liabilities / equity', ratio(company?.total_liabilities, company?.total_equity) == null ? '—' : `${n(ratio(company?.total_liabilities, company?.total_equity), 2)}x`],
    ['Current ratio', dm?.currentRatio == null ? '—' : `${n(dm.currentRatio, 2)}x`],
    ['ROE', pct(dm?.roePct)],
    ['ROA', pct(dm?.roaPct)],
    [analysis?.investment ? 'New position (conservative rule)' : 'New position', friendly(decision?.kiasha?.newPositionAction || analysis?.call)],
    [analysis?.investment ? 'If already owned (conservative rule)' : 'If already owned', friendly(decision?.kiasha?.existingHolderAction)],
    ...(decision?.kiasha?.existingHolderNote ? [['', decision.kiasha.existingHolderNote] as [string, string]] : []),
    ['Evidence', analysis?.evidence?.status || '—'],
  ], [analysis?.call, analysis?.investment?.tier, analysis?.confidence, analysis?.decisionConfidence, analysis?.evidenceConfidence, analysis?.overallCalibratedConfidence, analysis?.evidence?.status, analysis?.fieldSources, analysis?.official?.analyzedAt, decision, dm]);

  return <SafeAreaView style={[styles.safe, { backgroundColor: colors.background }]}><ScrollView refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { setRefreshing(true); void load(); }} tintColor={Brand.primary} />} contentContainerStyle={styles.content}>
    <View style={[styles.maxWidth, { maxWidth: contentMaxWidth(cls) }]}>
      <View style={styles.header}><Pressable onPress={() => router.back()} style={[styles.back, { backgroundColor: colors.backgroundElement }]}><Text style={[styles.backText, { color: colors.text }]}>← Back</Text></Pressable><Text style={[styles.headerMeta, { color: colors.textSecondary }]}>Global stock analysis</Text>{analysis ? <Pressable accessibilityRole="button" accessibilityLabel="Trade at a licensed broker" onPress={() => router.push({ pathname: '/broker', params: { country: analysis.country, ticker: analysis.ticker, name: analysis.name, isin: (analysis as { isin?: string | null }).isin || '' } } as never)} style={[styles.back, { backgroundColor: Brand.primary }]}><Text style={[styles.backText, { color: '#fff' }]}>Trade</Text></Pressable> : null}</View>
      {loading ? <View style={{ marginTop: 50, alignItems: 'center' }}><ActivityIndicator color={Brand.primary} /><Text style={[styles.body, { color: colors.textSecondary, marginTop: 12 }]}>Loading verified market, filing and decision data…</Text></View> : error ? <View style={[styles.card, { backgroundColor: colors.backgroundElement }]}><Text style={[styles.cardTitle, { color: colors.text }]}>Analysis unavailable</Text><Text style={[styles.body, { color: colors.textSecondary }]}>{error}</Text><Pressable onPress={() => { setLoading(true); void load(); }} style={[styles.action, { backgroundColor: Brand.primary }]}><Text style={styles.actionText}>Retry analysis</Text></Pressable></View> : analysis ? <>
        <View style={[styles.hero, { backgroundColor: colors.backgroundElement }]}>
          <View style={styles.rowBetween}><View style={{ flex: 1 }}><Text style={[styles.ticker, { color: colors.text }]}>{analysis.ticker}</Text><Text style={[styles.companyName, { color: colors.textSecondary }]}>{analysis.name}</Text><Text style={[styles.identity, { color: colors.textSecondary }]}>{analysis.country} • {analysis.exchange} • {analysis.mic || 'MIC n/a'} • {analysis.currency}</Text></View><View style={[styles.callPill, { borderColor: badgeTone }]}><Text style={[styles.callText, { color: badgeTone }]}>{analysis.investment ? tierLabel(analysis.investment.tier) : analysis.call}</Text></View></View>
          <View style={styles.priceRow}><Text style={[styles.price, { color: colors.text }]}>{price == null ? '—' : priceN(price)}</Text><Text style={[styles.currency, { color: colors.textSecondary }]}>{analysis.currency}</Text></View>
          <Text style={[styles.timestamp, { color: colors.textSecondary }]}>{priceTimestamp ? `Price observed ${priceTimestamp}` : 'Verified price timestamp unavailable'}</Text>
        </View>

        {!analysis.investment && gateText(analysis.blockingGate) ? <Text style={[styles.body, { color: Brand.warning, fontWeight: '700' }]}>{gateText(analysis.blockingGate)}</Text> : null}
        {analysis.investment ? <View style={[styles.card, { backgroundColor: colors.backgroundElement }]}>
          <Text style={[styles.cardTitle, { color: decisionColor(analysis.investment.tier, colors.textSecondary) }]}>{tierLabel(analysis.investment.tier)}</Text>
          {investmentBadge(analysis.investment).notice ? <Text style={[styles.body, { color: Brand.warning, fontWeight: '700' }]}>{investmentBadge(analysis.investment).notice}</Text> : null}
          {gateText(analysis.blockingGate ?? analysis.investment.blockingGate) ? <Text style={[styles.body, { color: Brand.warning, fontWeight: '700' }]}>{gateText(analysis.blockingGate ?? analysis.investment.blockingGate)}</Text> : null}
          <Text style={[styles.body, { color: colors.textSecondary }]}>{`Positive reasons: ${reasonLine(analysis.investment.positive)}`}</Text>
          <Text style={[styles.body, { color: colors.textSecondary }]}>{`Negative reasons: ${reasonLine(analysis.investment.negative)}`}</Text>
          <Text style={[styles.body, { color: colors.textSecondary, fontSize: 12, fontWeight: '700' }]}>{ENGINES_LINE}</Text>
          {engineScoreLines(analysis.engines).length ? engineScoreLines(analysis.engines).map((line) => <Text key={line} style={[styles.body, { color: colors.textSecondary, fontSize: 12, marginTop: 6 }]}>{line}</Text>) : <Text style={[styles.body, { color: colors.textSecondary, fontSize: 12, marginTop: 8 }]}>{conservativeLine(analysis.call)}</Text>}
          {(analysis.agentNotes || []).map((note) => <Text key={note} style={[styles.body, { color: colors.textSecondary, fontSize: 12, marginTop: 6 }]}>{`Note: ${note}.`}</Text>)}
          {analysis.abstentionCap ? <Text style={[styles.body, { color: Brand.warning, fontSize: 12, marginTop: 6 }]}>{`${analysis.abstentionCap.label || 'Positive; relative valuation not confirmed'}: held at Hold Or Watch because the peer comparison could not be verified.`}</Text> : null}
          {analysis.needsReview ? <Text style={[styles.body, { color: Brand.warning, fontSize: 12, marginTop: 6 }]}>{`${analysis.needsReview.label || 'Needs review'}: shown as Hold Or Watch. ${(analysis.needsReview.reasons || []).join('; ')}`}</Text> : null}
          {analysis.riskCap ? <Text style={[styles.body, { color: Brand.warning, fontSize: 12, marginTop: 6 }]}>{`Risk cap: ${analysis.riskCap.reason || 'strongly negative risk signal'}; the rating is capped instead of being sent to review.`}</Text> : null}
          {(analysis.investment?.flags || []).includes('risk_cap') ? <Text style={[styles.body, { color: Brand.warning, fontSize: 12, marginTop: 6 }]}>Risk cap: a strongly negative risk signal limits this rating to ACCUMULATE.</Text> : null}
          {(analysis.investment?.flags || []).includes('dimension_note') && !(analysis.agentNotes || []).length ? <Text style={[styles.body, { color: colors.textSecondary, fontSize: 12, marginTop: 6 }]}>Note: two agents measuring different things point in opposite directions; this is informational and does not block the rating.</Text> : null}
          <Text style={[styles.body, { color: colors.textSecondary, marginTop: 8 }]}>{DISCLAIMER}</Text>
        </View> : null}

        {(lowPriceWarning || extremeVolatilityWarning) ? <View style={[styles.caution, { backgroundColor: colors.backgroundElement, borderColor: Brand.warning }]}><Text style={[styles.cautionTitle, { color: Brand.warning }]}>Market-data caution</Text><Text style={[styles.body, { color: colors.textSecondary }]}>{lowPriceWarning ? 'This is a very low-priced instrument; BIAP preserves extra decimal precision instead of rounding it to zero. ' : ''}{extremeVolatilityWarning ? 'Observed volatility is extreme, so risk metrics should be interpreted with extra caution and remain subject to the Evidence gate.' : ''}</Text></View> : null}

        <View style={[styles.card, { backgroundColor: colors.backgroundElement }]}>
          <Text style={[styles.cardTitle, { color: colors.text }]}>Price Intelligence</Text>
          <Text style={[styles.body, { color: colors.textSecondary }]}>{price == null ? 'A verified market price is unavailable. No price-based conclusion can be made.' : `Last observed price: ${priceN(price)} ${analysis.currency}.${Number(price) < 10 ? ' A low share price alone does not mean the company is undervalued.' : ''}`}</Text>
          <Text style={[styles.body, { color: colors.textSecondary, marginTop: 10 }]}>{analysis.score == null ? `${ENGINE_LABEL.conservative} score unavailable.` : `${ENGINE_LABEL.conservative} score ${n(analysis.score, 3)} (${analysis.score > 0 ? 'positive' : analysis.score < 0 ? 'negative' : 'neutral'}). `}{`Evidence ${analysis.evidence?.status || 'unavailable'} checks data quality, not whether the stock is a buy. Overall calibrated confidence ${analysis.confidence == null ? 'unavailable' : analysis.confidence.toFixed(3)}; current decision: ${analysis.investment ? tierLabel(analysis.investment.tier) : friendly(analysis.call)}.`}</Text>
          <Text style={[styles.body, { color: colors.textSecondary, marginTop: 10 }]}>{company?.pe != null && Number(company.pe) > 0 && company?.sector_pe != null && Number(company.sector_pe) > 0 ? `P/E ${n(company.pe)} versus peer benchmark ${n(company.sector_pe)} (${pct(dm.peVsSectorPct)} difference). This comparison alone is not a fair-value estimate.` : (company?.pe != null && Number(company.pe) > 0 ? 'Peer-relative valuation: peer benchmark unavailable.' : 'Peer-relative valuation: company P/E is not verified (peer benchmark unavailable).')}</Text>
          <Text style={[styles.body, { color: colors.textSecondary, marginTop: 10 }]}>Fair value / upside / downside: Insufficient Data — no verified valuation model estimate is available. Do not infer a price target from Kiasha score.</Text>
          <Text style={[styles.body, { color: colors.textSecondary, marginTop: 10 }]}>{distress?.status ? `Financial distress risk (Agent 9): ${friendly(distress.status)}. See Agent 9 for model inputs and limitations.` : 'Financial distress: insufficient verified inputs. See Agent 9 for details.'}</Text>
        </View>

        {analysis.officialSnapshot ? <View style={[styles.card, { backgroundColor: colors.backgroundElement }]}>
          <Text style={[styles.body, { color: colors.textSecondary }]}>{`Official score, confidence and tier: stored scan${scoreScanSuffix(analysis.analyzedAt)} - the same numbers as the market list and Kiasha.`}</Text>
          {analysis.live ? <Text style={[styles.body, { color: colors.textSecondary }]}>{`${LIVE_ANALYSIS_LABEL}${scoreScanSuffix(analysis.live.analyzedAt)}: score ${analysis.live.score == null ? '—' : n(analysis.live.score, 3)}, confidence ${analysis.live.confidence == null ? '—' : n(analysis.live.confidence, 3)}. ${LIVE_MAY_DIFFER}. The agent tables below are from this live run.`}</Text> : null}
        </View> : analysis.analyzedAt ? <Text style={[styles.body, { color: colors.textSecondary }]}>{`Analysis${scoreScanSuffix(analysis.analyzedAt)}`}</Text> : null}
        <View style={styles.metrics}><Metric label={`Conservative score${sourceTag(analysis, 'score')}`} value={analysis.score == null ? '—' : n(analysis.score, 3)} colors={colors}/>{analysis.investment?.score != null ? <Metric label="Scan-list score" value={n(analysis.investment.score, 3)} colors={colors}/> : null}<Metric label={`Overall calibrated${sourceTag(analysis, 'overallCalibratedConfidence')}`} value={analysis.confidence == null ? '—' : `${analysis.confidence.toFixed(3)}`} colors={colors}/><Metric label={`Evidence${sourceTag(analysis, 'evidence')}`} value={analysis.evidence?.status || '—'} colors={colors}/></View>

        <View style={[styles.card, { backgroundColor: colors.backgroundElement }]}><Text style={[styles.cardTitle, { color: colors.text }]}>Kiasha decision</Text><Text style={[styles.body, { color: colors.textSecondary }]}>Kiasha combines the six scoring agent signals after provider normalization, then applies the Evidence/Verification gate. Evidence PASS means the data is sufficiently verified; it is not itself a BUY signal. A new BUY candidate also needs a positive score and enough decision confidence.</Text></View>

        <Text style={[styles.sectionTitle, { color: colors.text }]}>Investor decision table</Text>
        <View style={[styles.card, { backgroundColor: colors.backgroundElement, marginTop: 0 }]}>
          {!decision ? <View style={[styles.caution, { borderColor: Brand.warning, backgroundColor: colors.backgroundElement }]}><Text style={[styles.cautionTitle, { color: Brand.warning }]}>Decision summary partially unavailable</Text><Text style={[styles.body, { color: colors.textSecondary }]}>Core verified company metrics are still shown below. Pull to refresh or use Retry if the server decision summary did not arrive.</Text></View> : null}
          {decisionRows.map(([label, value]) => <View key={label} style={[styles.dataRow, { borderBottomColor: colors.backgroundSelected }]}><Text style={[styles.dataLabel, { color: colors.textSecondary, fontSize: rowFont }]}>{label}</Text><Text style={[styles.dataValue, { color: colors.text, fontSize: rowFont }]}>{value}</Text></View>)}
          <Text style={[styles.body, { color: colors.textSecondary }]}>The base stock score is the same for every user. Personal risk, horizon, income and growth preferences are applied separately by Portfolio Agent.</Text>
        </View>

        <Text style={[styles.sectionTitle, { color: colors.text }]}>Core analysis agents</Text>
        {signals.map((signal) => <AgentCard key={signal.agent} signal={signal} colors={colors} />)}

        <View style={[styles.agentCard, { backgroundColor: colors.backgroundElement, borderColor: analysis.evidence?.status === 'PASS' ? Brand.positive : analysis.evidence?.status === 'WARN' ? Brand.warning : Brand.negative }]}>
          <View style={styles.rowBetween}><Text style={[styles.agentName, { color: colors.text }]}>Evidence / Verification Agent</Text><Text style={[styles.agentVote, { color: analysis.evidence?.status === 'PASS' ? Brand.positive : analysis.evidence?.status === 'WARN' ? Brand.warning : Brand.negative }]}>{analysis.evidence?.status || '—'}</Text></View>
          <Text style={[styles.agentConfidence, { color: colors.textSecondary }]}>Coverage {analysis.evidence?.coverage == null ? '—' : `${Math.round(analysis.evidence.coverage * 100)}%`} • Evidence recency score {analysis.evidence?.freshness_score == null ? '—' : n(analysis.evidence.freshness_score, 2)}</Text>
          <Text style={[styles.agentReason, { color: colors.textSecondary }]}>{analysis.evidence?.reasoning || 'Evidence assessment unavailable.'}</Text>
          {fundamentalFreshnessLines(analysis.fundamentalEvidence).map((line) => <Text key={line} style={[styles.agentReason, { color: colors.textSecondary }]}>{line}</Text>)}
          {analysis.evidence?.missing_critical?.length ? <Text style={[styles.warning, { color: Brand.warning }]}>Missing critical: {analysis.evidence.missing_critical.join(', ')}</Text> : null}
        </View>

        {(analysis.marketViews || analysis.storedScanEvidence) ? <View style={[styles.card, { backgroundColor: colors.backgroundElement }]}>
          <Text style={[styles.cardTitle, { color: colors.text }]}>Data freshness: price, statements, peers</Text>
          {freshnessLines(analysis.marketViews, analysis.storedScanEvidence).map((line) => <Text key={line} style={[styles.body, { color: colors.textSecondary, marginTop: 4 }]}>{line}</Text>)}
        </View> : null}
        {comparisonLines(analysis.marketViews).length ? <View style={[styles.card, { backgroundColor: colors.backgroundElement }]}>
          <Text style={[styles.cardTitle, { color: colors.text }]}>Peer comparison</Text>
          {comparisonLines(analysis.marketViews).map((line) => <Text key={line} style={[styles.body, { color: colors.textSecondary, marginTop: 4 }]}>{line}</Text>)}
        </View> : null}
        {peerTableLines(analysis.marketViews).length ? <View style={[styles.card, { backgroundColor: colors.backgroundElement }]}>
          <Text style={[styles.cardTitle, { color: colors.text }]}>Peer P/E table</Text>
          {peerTableLines(analysis.marketViews).map((line, i) => <Text key={`${i}-${line}`} style={[styles.body, { color: colors.textSecondary, marginTop: 4 }]}>{line}</Text>)}
        </View> : null}
        {metricsAuditLines(analysis.marketViews).length ? <View style={[styles.card, { backgroundColor: colors.backgroundElement }]}>
          <Text style={[styles.cardTitle, { color: colors.text }]}>How each ratio is calculated</Text>
          {metricsAuditLines(analysis.marketViews).map((line, i) => <Text key={`${i}-${line}`} style={[styles.body, { color: colors.textSecondary, marginTop: 4 }]}>{line}</Text>)}
        </View> : null}
        {analysis.fundamentalEvidence ? <View style={[styles.card, { backgroundColor: colors.backgroundElement }]}>
          <Text style={[styles.cardTitle, { color: colors.text }]}>Latest quarter and trailing twelve months</Text>
          {ttmLines(analysis.fundamentalEvidence.interimEvidence).map((line, i) => <Text key={`${i}-${line}`} style={[styles.body, { color: colors.textSecondary, marginTop: 4 }]}>{line}</Text>)}
        </View> : null}
        {breakdownLines(analysis.marketViews).length ? <View style={[styles.card, { backgroundColor: colors.backgroundElement }]}>
          <Text style={[styles.cardTitle, { color: colors.text }]}>How the score is built</Text>
          {breakdownLines(analysis.marketViews).map((line) => <Text key={line} style={[styles.body, { color: colors.textSecondary, marginTop: 4 }]}>{line}</Text>)}
        </View> : null}

        <View style={[styles.agentCard, { backgroundColor: colors.backgroundElement, borderColor: governance?.action === 'ACCEPT' ? Brand.positive : governance?.action === 'REVIEW' ? Brand.warning : Brand.negative }]}>
          <View style={styles.rowBetween}><Text style={[styles.agentName, { color: colors.text }]}>Agent 8 · Decision Governance</Text><Text style={[styles.agentVote, { color: governance?.action === 'ACCEPT' ? Brand.positive : governance?.action === 'REVIEW' ? Brand.warning : Brand.negative }]}>{governance?.action || '—'}</Text></View>
          <Text style={[styles.agentConfidence, { color: colors.textSecondary }]}>{analysis.investment ? 'Governance final call (conservative rule)' : 'Final call'} {friendly(governance?.final_call || analysis.call)} • {governance?.accepted ? 'accepted' : governance?.escalated ? 'human review' : governance?.abstained ? 'abstained' : 'pending'}</Text>
          <Text style={[styles.agentReason, { color: colors.textSecondary }]}>{governance?.reasoning || 'Governance assessment unavailable.'}</Text>
          {governance?.hard_blocks?.length ? <Text style={[styles.warning, { color: Brand.negative }]}>Hard blocks: {governance.hard_blocks.join(' • ')}</Text> : null}
          {analysis.decisionReasons
            ? (governanceReasonLines(analysis.decisionReasons).length
                ? <Text style={[styles.warning, { color: Brand.warning }]}>Governance: {governanceReasonLines(analysis.decisionReasons).join(' • ')}</Text>
                : null)
            : (governance?.review_reasons?.length ? <Text style={[styles.warning, { color: Brand.warning }]}>Review: {governance.review_reasons.join(' • ')}</Text> : null)}
          {governanceLines(analysis.marketViews, Boolean(analysis.investment)).map((line) => <Text key={line} style={[styles.agentReason, { color: colors.textSecondary, fontSize: 11, marginTop: 4 }]}>{line}</Text>)}
          {dataLimitationLines(analysis.decisionReasons).length ? <Text style={[styles.agentReason, { color: colors.textSecondary }]}>Data limitations (separate from governance): {dataLimitationLines(analysis.decisionReasons).join(' • ')}</Text> : null}
        </View>

        <View style={[styles.agentCard, { backgroundColor: colors.backgroundElement, borderColor: distress?.status === 'HIGH_RISK' ? Brand.negative : distress?.status === 'ELEVATED_RISK' ? Brand.warning : distress?.status === 'LOW_RISK' ? Brand.positive : colors.backgroundSelected }]}>
          <View style={styles.rowBetween}><Text style={[styles.agentName, { color: colors.text }]}>Agent 9 · Financial distress risk</Text><Text style={[styles.agentVote, { color: distress?.status === 'HIGH_RISK' ? Brand.negative : distress?.status === 'ELEVATED_RISK' ? Brand.warning : distress?.status === 'LOW_RISK' ? Brand.positive : colors.textSecondary }]}>{friendly(distress?.status)}</Text></View>
          <Text style={[styles.agentConfidence, { color: colors.textSecondary }]}>Zmijewski {distress?.distress_probability == null ? '—' : `${(distress.distress_probability * 100).toFixed(1)}%`} • Altman Z'' {distress?.altman_z_double_prime == null ? '—' : n(distress.altman_z_double_prime, 2)} • ICR {distress?.interest_coverage == null ? '—' : `${n(distress.interest_coverage, 2)}x`}</Text>
          <Text style={[styles.agentReason, { color: colors.textSecondary }]}>{distress?.reasoning || 'Insufficient verified inputs for distress models.'}</Text>
          {distress?.synthetic_credit_band ? <Text style={[styles.agentConfidence, { color: colors.textSecondary }]}>Internal risk band (illustrative): {friendly(distress.synthetic_credit_band)}</Text> : null}
          {distress?.positive_block ? <Text style={[styles.warning, { color: Brand.negative }]}>Positive-decision safety gate active.</Text> : null}
          {distress?.missing_inputs?.length ? <Text style={[styles.warning, { color: Brand.warning }]}>Not guessed: {distress.missing_inputs.join(', ')}</Text> : null}
          {distressExplainer().map((line) => <Text key={line} style={[styles.agentReason, { color: colors.textSecondary, fontSize: 11, marginTop: 4 }]}>{line}</Text>)}
        </View>

        <View style={[styles.agentCard, { backgroundColor: colors.backgroundElement, borderColor: credit?.indicated_rating_sp ? Brand.positive : credit?.status ? Brand.warning : colors.backgroundSelected }]}>
          <Text style={[styles.agentName, { color: colors.text, flex: 0 }]}>Agent 10 · Internal risk band (illustrative)</Text>
          <Text style={[styles.agentVote, { color: credit?.indicated_rating_sp ? Brand.positive : Brand.warning, maxWidth: '100%', textAlign: 'left', marginTop: 6 }]}>{credit?.indicated_rating_sp || creditStatusLabel(credit?.status)}</Text>
          <Text style={[styles.agentConfidence, { color: colors.textSecondary }]}>
            {credit?.indicated_rating_moodys ? `Internal risk band (illustrative) ${credit.indicated_rating_sp} • alternative scale ${credit.indicated_rating_moodys} • 1y PD (illustrative) ${credit.pd_1y == null ? '—' : (credit.pd_1y * 100).toFixed(2) + '%'}` : 'Internal risk band grid (illustrative)'}
          </Text>
          <Text style={[styles.agentReason, { color: colors.textSecondary }]}>
            {credit?.weight_coverage == null ? (credit?.status || 'Credit-scoring inputs unavailable.') : `Grid coverage ${Math.round(credit.weight_coverage * 100)}% • ${credit.investment_grade == null ? 'risk band not produced' : credit.investment_grade ? 'lower-risk internal band' : 'higher-risk internal band'}`}
          </Text>
          {credit?.factors ? Object.entries(credit.factors).map(([key, factor]) => <Text key={key} style={[styles.agentConfidence, { color: colors.textSecondary }]}>{friendly(key)}: {factor.value == null ? '—' : typeof factor.value === 'number' ? n(factor.value, 2) : String(factor.value)} • {factor.category || '—'}</Text>) : null}
          {credit?.factors_missing && Object.keys(credit.factors_missing).length ? <Text style={[styles.warning, { color: Brand.warning }]}>Not guessed: {Object.entries(credit.factors_missing).map(([key, why]) => `${friendly(key)} — ${why}`).join(' • ')}</Text> : null}
          {credit?.agent9_crosscheck ? <Text style={[styles.agentConfidence, { color: colors.textSecondary }]}>Agent 9 cross-check: {credit.agent9_crosscheck.damodaran_icr_rating || 'rating —'}{credit.agent9_crosscheck.zmijewski_p_distress == null ? '' : ` • Zmijewski ${(credit.agent9_crosscheck.zmijewski_p_distress * 100).toFixed(1)}%`}</Text> : null}
          <Text style={[styles.agentConfidence, { color: colors.textSecondary }]}>Report only • never changes the investment call</Text>
        </View>

        {agentInstrument ? <AgentSections instrument={agentInstrument} colors={colors} /> : null}

        <Text style={[styles.sectionTitle, { color: colors.text }]}>Display</Text>
        <DisplayModeToggle mode={displayMode} onChange={setDisplayMode} colors={colors} />
        {showCharts(displayMode) && priceModel ? <PriceChart model={priceModel} colors={colors} /> : null}
        {showCharts(displayMode) && !priceModel ? <Text style={[styles.body, { color: colors.textSecondary }]}>{analysis?.marketViews?.priceHistory?.note || 'No verified price history is stored for this stock; no price chart is drawn.'}</Text> : null}
        {showCharts(displayMode) ? <MarketsCharts specs={charts} colors={colors} /> : null}

        <Text style={[styles.sectionTitle, { color: colors.text }]}>Market & risk</Text>
        {showTable(displayMode) ? <View style={[styles.card, { backgroundColor: colors.backgroundElement }]}>{marketRows.map(([label, value]) => <View key={label} style={[styles.dataRow, { borderBottomColor: colors.backgroundSelected }]}><Text style={[styles.dataLabel, { color: colors.textSecondary, fontSize: rowFont }]}>{label}</Text><Text style={[styles.dataValue, { color: colors.text, fontSize: rowFont }]}>{value}</Text></View>)}</View> : null}

        <Text style={[styles.sectionTitle, { color: colors.text }]}>Valuation</Text>
        {showTable(displayMode) ? <View style={[styles.card, { backgroundColor: colors.backgroundElement }]}>{valuationRows.map(([label, value]) => <View key={label} style={[styles.dataRow, { borderBottomColor: colors.backgroundSelected }]}><Text style={[styles.dataLabel, { color: colors.textSecondary, fontSize: rowFont }]}>{label}</Text><Text style={[styles.dataValue, { color: colors.text, fontSize: rowFont }]}>{value}</Text></View>)}{valuationMissing ? <Text style={[styles.body, { color: colors.textSecondary }]}>Trusted valuation inputs are not available for this instrument yet. BIAP leaves them blank rather than estimating unsupported values.</Text> : null}</View> : null}

        <Text style={[styles.sectionTitle, { color: colors.text }]}>Fundamentals</Text>
        <Text style={[styles.body, { color: statementStatus(analysis.fundamentalEvidence as never, (company as { reporting_currency?: string | null } | undefined)?.reporting_currency).status === 'OK' ? colors.textSecondary : Brand.warning, marginBottom: 6 }]}>{statementStatus(analysis.fundamentalEvidence as never, (company as { reporting_currency?: string | null } | undefined)?.reporting_currency).line}</Text>
        {showTable(displayMode) ? <View style={[styles.card, { backgroundColor: colors.backgroundElement }]}>{financialRows.map(([label, value]) => <View key={label} style={[styles.dataRow, { borderBottomColor: colors.backgroundSelected }]}><Text style={[styles.dataLabel, { color: colors.textSecondary, fontSize: rowFont }]}>{label}</Text><Text style={[styles.dataValue, { color: colors.text, fontSize: rowFont }]}>{value}</Text></View>)}{reportingCurrencyNote(company, analysis?.currency) ? <Text style={[styles.body, { color: colors.textSecondary }]}>{reportingCurrencyNote(company, analysis?.currency)}</Text> : null}{fundamentalsMissing ? <Text style={[styles.body, { color: colors.textSecondary }]}>{sourcePlan?.status === 'market-ready' ? `Official filing adapter not connected yet. Planned source: ${sourcePlan.filings || 'issuer/regulator filings'}. Market data can still be analyzed, but Evidence remains blocked without verified fundamentals.` : sourcePlan?.runtimeConfigured === false ? (sourcePlan.runtimeNote || `Official connector exists for ${sourcePlan.filings || 'regulatory filings'}, but it is not configured on this server yet.`) : sourcePlan?.status === 'connected' ? `Official source is connected (${sourcePlan.filings || 'regulatory filings'}), but no verified filing matched this listing yet. Evidence may BLOCK until issuer identity/filing coverage is available.` : 'No verified filing was matched for this listing. Evidence may BLOCK the decision until official fundamentals are available.'}</Text> : null}</View> : null}

        <Text style={[styles.sectionTitle, { color: colors.text }]}>Evidence sources</Text>
        {sourceLines(analysis.marketViews) ? <View style={[styles.card, { backgroundColor: colors.backgroundElement }]}>
          <Text style={[styles.body, { color: colors.textSecondary, marginBottom: 6 }]}>{sourceLines(analysis.marketViews)!.summary}</Text>
          {sourceLines(analysis.marketViews)!.rows.map((row) => <View key={row.key} style={[styles.sourceRow, { borderBottomColor: colors.backgroundSelected }]}>
            <Text style={[styles.sourceProvider, { color: colors.text }]}>{sourceName(row.title)}</Text>
            <Text style={[styles.sourceMeta, { color: colors.textSecondary }]}>{row.meta}</Text>
            {row.url ? <Pressable onPress={() => { void Linking.openURL(row.url!); }} accessibilityRole="link"><Text style={[styles.sourceMeta, { color: Brand.primary }]}>Open official filing</Text></Pressable> : null}
          </View>)}
        </View> : <View style={[styles.card, { backgroundColor: colors.backgroundElement }]}>{sources.length ? sources.map((source, index) => <View key={`${source.provider}-${index}`} style={[styles.sourceRow, { borderBottomColor: colors.backgroundSelected }]}><Text style={[styles.sourceProvider, { color: colors.text }]}>{sourceName(source.provider)}</Text><Text style={[styles.sourceMeta, { color: colors.textSecondary }]}>{sourceTypeName(source.source_type)} • quality {source.quality == null ? '—' : n(source.quality, 2)}{source.observed_at ? ` • ${source.observed_at}` : ''}</Text></View>) : <Text style={[styles.body, { color: colors.textSecondary }]}>No verified provenance records were returned. Evidence Agent should block a directional recommendation.</Text>}</View>}

        <View style={[styles.card, { backgroundColor: colors.backgroundElement }]}><Text style={[styles.cardTitle, { color: colors.text }]}>Portfolio Agent</Text><Text style={[styles.body, { color: colors.textSecondary }]}>Portfolio construction is intentionally separate from single-stock analysis. Open the Portfolio tab to combine qualified candidates using capital, base currency, risk tolerance, concentration caps, FX and cash reserve.</Text><Pressable onPress={() => router.push('/portfolio')} style={[styles.action, { backgroundColor: Brand.primary }]}><Text style={styles.actionText}>Open Portfolio Agent</Text></Pressable></View>

        <Pressable accessibilityRole="button" onPress={() => void exportPdf()} style={[styles.card, { backgroundColor: colors.backgroundElement, alignItems: 'center' }]}><Text style={[styles.cardTitle, { color: Brand.primary }]}>Share PDF report</Text></Pressable>
        {pdfMsg ? <Text style={[styles.body, { color: Brand.warning }]}>{pdfMsg}</Text> : null}
        <Text style={[styles.disclaimer, { color: colors.textSecondary }]}>No missing market or filing value is fabricated. NO_RECOMMENDATION is a valid result when sources are missing, stale, ambiguous or conflicting.</Text>
      </> : null}
    </View>
  </ScrollView></SafeAreaView>;
}

const styles = StyleSheet.create({
  safe: { flex: 1 }, content: { paddingHorizontal: Spacing.three, paddingBottom: BottomTabInset + Spacing.six }, maxWidth: { width: '100%', maxWidth: MaxContentWidth, alignSelf: 'center' },
  header: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', paddingVertical: Spacing.three }, back: { paddingHorizontal: 12, paddingVertical: 8, borderRadius: 18 }, backText: { fontFamily: Fonts.sans, fontSize: 11, fontWeight: '700' }, headerMeta: { fontFamily: Fonts.sans, fontSize: 10.5 },
  hero: { borderRadius: Radius.lg, padding: Spacing.four }, rowBetween: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12 }, ticker: { fontFamily: Fonts.mono, fontSize: 26, fontWeight: '900' }, companyName: { fontFamily: Fonts.sans, fontSize: 12, marginTop: 3 }, identity: { fontFamily: Fonts.mono, fontSize: 9, marginTop: 5 }, callPill: { borderWidth: 1, borderRadius: 20, paddingHorizontal: 10, paddingVertical: 6 }, callText: { fontFamily: Fonts.mono, fontSize: 8.5, fontWeight: '900' }, priceRow: { flexDirection: 'row', alignItems: 'baseline', gap: 6, marginTop: 18 }, price: { fontFamily: Fonts.mono, fontSize: 31, fontWeight: '900' }, currency: { fontFamily: Fonts.mono, fontSize: 11 }, timestamp: { fontFamily: Fonts.mono, fontSize: 8.5, marginTop: 4 },
  caution: { borderWidth: 1, borderRadius: Radius.md, padding: Spacing.three, marginTop: 10 }, cautionTitle: { fontFamily: Fonts.sans, fontSize: 11, fontWeight: '900' },
  metrics: { flexDirection: 'row', gap: 8, marginTop: 10 }, metric: { flex: 1, borderRadius: Radius.md, paddingVertical: 14, paddingHorizontal: 8, alignItems: 'center' }, metricValue: { fontFamily: Fonts.mono, fontSize: 15, fontWeight: '900', textAlign: 'center' }, metricLabel: { fontFamily: Fonts.sans, fontSize: 8.5, marginTop: 4, textAlign: 'center' },
  sectionTitle: { fontFamily: Fonts.sans, fontSize: 15, fontWeight: '900', marginTop: 20, marginBottom: 8 }, card: { borderRadius: Radius.lg, padding: Spacing.three, marginTop: 10 }, cardTitle: { fontFamily: Fonts.sans, fontSize: 14, fontWeight: '900' }, body: { fontFamily: Fonts.sans, fontSize: 10.5, lineHeight: 17, marginTop: 5 },
  agentCard: { borderWidth: 1, borderRadius: Radius.lg, padding: Spacing.three, marginBottom: 8 }, agentName: { fontFamily: Fonts.sans, fontSize: 12.5, fontWeight: '900', flex: 1, minWidth: 0 }, agentVote: { fontFamily: Fonts.mono, fontSize: 12, fontWeight: '900', flexShrink: 1, maxWidth: '44%', textAlign: 'right' }, agentConfidence: { fontFamily: Fonts.mono, fontSize: 9, marginTop: 5 }, agentReason: { fontFamily: Fonts.sans, fontSize: 10.5, lineHeight: 17, marginTop: 6 }, warning: { fontFamily: Fonts.sans, fontSize: 9.5, lineHeight: 15, marginTop: 6 },
  dataRow: { flexDirection: 'row', justifyContent: 'space-between', gap: 12, paddingVertical: 9, borderBottomWidth: StyleSheet.hairlineWidth }, dataLabel: { fontFamily: Fonts.sans, fontSize: 10, flex: 1 }, dataValue: { fontFamily: Fonts.mono, fontSize: 10, fontWeight: '800', flex: 1, textAlign: 'right' }, sourceRow: { paddingVertical: 9, borderBottomWidth: StyleSheet.hairlineWidth }, sourceProvider: { fontFamily: Fonts.mono, fontSize: 10, fontWeight: '900' }, sourceMeta: { fontFamily: Fonts.mono, fontSize: 8.5, marginTop: 3 },
  action: { minHeight: 46, borderRadius: Radius.md, alignItems: 'center', justifyContent: 'center', marginTop: 12 }, actionText: { color: '#fff', fontFamily: Fonts.sans, fontSize: 11, fontWeight: '900' }, disclaimer: { fontFamily: Fonts.sans, fontSize: 9.5, lineHeight: 15, textAlign: 'center', marginTop: 22 },
});