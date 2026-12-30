import type { BlockingGate, EngineBlocks, GlobalInvestmentDecision } from '@/lib/decision-tier';
import type { MarketViews, StoredScanEvidence } from '@/lib/markets-views';

import AsyncStorage from '@react-native-async-storage/async-storage';
import { cleanBase } from './smb-format.ts';
import { cleanKey, shouldAttachKey, withKeyHeader } from './test-server.ts';

/** The build's API address (EAS env or the production default). Test builds only (EXPO_PUBLIC_SMB_TEST_BUILD=1) may override it at runtime from the "Test server" card;
 *  the override lives in the app's private storage, is never part of the APK or the repository, and "Reset" returns to the build address. Certificate checks are never touched. */
export const BUILD_API_BASE = (process.env.EXPO_PUBLIC_BIAP_GLOBAL_API_BASE || 'https://biap.dadashi.no/global-api').replace(/\/$/, '');
export let GLOBAL_API_BASE = BUILD_API_BASE;
const TEST_BUILD = process.env.EXPO_PUBLIC_SMB_TEST_BUILD === '1';
const BASE_OVERRIDE_KEY = 'biap:test-api-base:v1';
const TEST_KEY_STORE = 'biap:test-api-key:v1';
let TEST_KEY = '';
const baseListeners: Array<(base: string) => void> = [];
/** api.ts and auth-session.ts register here so the account/Kiasha address follows the test address (never production in a test build). */
export function onGlobalBaseChange(fn: (base: string) => void): void { baseListeners.push(fn); fn(GLOBAL_API_BASE); }
const setBase = (b: string) => { GLOBAL_API_BASE = b; for (const fn of baseListeners) { try { fn(b); } catch { /* a listener must not break the rest */ } } };
/** Resolves once the stored override and access key (if any) are applied. Every API call awaits it, so no request goes to the wrong address after a restart. */
export const globalBaseReady: Promise<void> = (async () => {
  if (!TEST_BUILD) return;
  try { const b = cleanBase((await AsyncStorage.getItem(BASE_OVERRIDE_KEY)) || ''); if (b) setBase(b); } catch { /* keep the build address */ }
  try { TEST_KEY = cleanKey((await AsyncStorage.getItem(TEST_KEY_STORE)) || ''); } catch { /* no key */ }
})();
export const isTestBuild = () => TEST_BUILD;
export const hasTestKey = () => !!TEST_KEY;
/** Test builds only: attach the access key to every request sent to the test server (and only to it). */
if (TEST_BUILD && typeof globalThis.fetch === 'function') {
  const nativeFetch = globalThis.fetch.bind(globalThis);
  globalThis.fetch = (async (input: any, init?: any) => {
    await globalBaseReady;
    const url = typeof input === 'string' ? input : String(input?.url ?? '');
    if (shouldAttachKey(url, GLOBAL_API_BASE, TEST_KEY)) return nativeFetch(input, { ...(init || {}), headers: withKeyHeader(init?.headers, TEST_KEY) });
    return nativeFetch(input, init);
  }) as typeof fetch;
}
/** Save (or clear with '') the access key for the test server. Returns false for an implausible key. */
export async function setTestAccessKey(raw: string | null): Promise<boolean> {
  if (!TEST_BUILD) return false;
  if (!raw || !raw.trim()) { TEST_KEY = ''; try { await AsyncStorage.removeItem(TEST_KEY_STORE); } catch { /* ignore */ } return true; }
  const k = cleanKey(raw);
  if (!k) return false;
  TEST_KEY = k; try { await AsyncStorage.setItem(TEST_KEY_STORE, k); } catch { /* applies for this session */ }
  return true;
}
/** null or '' resets to the build address. Returns false when the address is not acceptable (https://host[:port][/path]) or this is not a test build. */
export async function setGlobalApiBaseOverride(raw: string | null): Promise<boolean> {
  if (!TEST_BUILD) return false;
  if (!raw || !raw.trim()) { setBase(BUILD_API_BASE); try { await AsyncStorage.removeItem(BASE_OVERRIDE_KEY); } catch { /* ignore */ } return true; }
  const b = cleanBase(raw);
  if (!b || !b.startsWith('https://')) return false;
  setBase(b); try { await AsyncStorage.setItem(BASE_OVERRIDE_KEY, b); } catch { /* applies for this session */ }
  return true;
}

export type GlobalExchange = {
  code: string;
  label: string;
  mic?: string | null;
  micAliases?: string[];
  currencies: string[];
};

export type GlobalCountry = {
  country: string;
  name: string;
  enabled?: boolean;
  marketProvider?: string;
  fundamentalsProvider?: string;
  officialEvidenceSource?: string;
  brokerFamily?: string;
  exchanges: GlobalExchange[];
};

export type GlobalInstrument = {
  country: string;
  exchange: string;
  mic_code?: string | null;
  currency: string;
  ticker: string;
  name: string;
  isin?: string | null;
  lei?: string | null;
  sector?: string | null;
  industry?: string | null;
  lot_size?: number | null;
};

export type GlobalAgentSignal = {
  agent: 'fundamental' | 'risk' | 'forecast' | 'comparison' | string;
  vote: number;
  confidence: number;
  reasoning: string;
};

export type GlobalEvidence = {
  status?: 'PASS' | 'WARN' | 'BLOCK' | string;
  confidence_multiplier?: number;
  coverage?: number;
  freshness_score?: number;
  contradictions?: string[];
  missing_critical?: string[];
  reasoning?: string;
};

export type GlobalFundamentalEvidence = {
  officialStatus?: string;
  isOfficial?: boolean;
  sourceProvider?: string | null;
  reportPeriod?: string | null;
  fundamentalPeriodAgeDays?: number | null;
  freshnessTier?: 'RECENT_ANNUAL_FILING' | 'LAST_ANNUAL_FILING' | 'PERIOD_UNKNOWN' | 'NOT_CURRENT' | string;
  freshnessDetail?: {
    tier?: string;
    latestOfficialPeriodEnd?: string | null;
    periodAgeDays?: number | null;
    filingDate?: string | null;
    priceObservedAt?: string | null;
    priceDateBasis?: string | null;
    priceAgeDays?: number | null;
    statement?: string;
  };
  limitations?: string[];
  interimEvidence?: {
    label?: string;
    periodEnd?: string;
    fiscalPeriod?: string | null;
    form?: string | null;
    accession?: string;
    ttm?: { label?: string; values?: Record<string, number>; withheld?: Record<string, string> } | null;
    ttmWithheldReason?: string | null;
  } | null;
  financialSector?: {
    applicable?: boolean;
    classificationBasis?: string;
    reason?: string;
    metrics?: Record<string, { value: number; formula?: string }>;
    pbRelative?: { pb: number; sectorMedianPb: number; peerCount: number; relativePct: number } | null;
    withheld?: Record<string, string>;
  } | null;
};

export type GlobalDecisionReason = { code: string; text: string; blocksDecision?: boolean };
export type GlobalDecisionReasons = {
  governance?: GlobalDecisionReason[];
  dataLimitations?: GlobalDecisionReason[];
  governanceDriven?: boolean;
  dataDriven?: boolean;
};

export type GlobalDistress = {
  status?: 'LOW_RISK' | 'ELEVATED_RISK' | 'HIGH_RISK' | 'INSUFFICIENT_DATA' | 'NOT_APPLICABLE' | string;
  positive_block?: boolean;
  zmijewski_index?: number | null;
  distress_probability?: number | null;
  altman_z_double_prime?: number | null;
  altman_zone?: string | null;
  interest_coverage?: number | null;
  synthetic_credit_band?: string | null;
  available_models?: string[];
  missing_inputs?: string[];
  reasoning?: string;
};

export type GlobalCreditScoring = {
  model?: 'individual' | 'legal_entity' | string;
  status?: string;
  entity_type?: string;
  report_only?: boolean;
  canonical_commit?: string;
  aggregate_score?: number;
  indicated_rating_moodys?: string;
  indicated_rating_sp?: string;
  investment_grade?: boolean;
  pd_1y?: number;
  pd?: number;
  score?: number;
  risk_band?: string;
  weight_coverage?: number;
  strict_rating_available?: boolean;
  strict_minimum_coverage?: number;
  partial_view?: {
    provisional?: boolean;
    not_for_decision?: boolean;
    coverage?: number;
    leverage_scored?: boolean;
    aggregate_score?: number;
    status?: string;
    factor_band_moodys?: string;
    factor_band_sp?: string;
  };
  factors?: Record<string, {
    value?: number | string | null;
    category?: string;
    score?: number;
    weight?: number;
    note?: string;
  }>;
  factors_missing?: Record<string, string>;
  reason_codes?: string[];
  contributions_to_log_odds?: Record<string, number>;
  adverse_history_not_supplied?: string[];
  agent9_crosscheck?: {
    damodaran_icr_rating?: string;
    zmijewski_p_distress?: number;
  };
  caveat?: string;
  source?: string;
};

export type GlobalGovernance = {
  action?: 'ACCEPT' | 'REVIEW' | 'ABSTAIN' | string;
  final_call?: string;
  accepted?: boolean;
  escalated?: boolean;
  abstained?: boolean;
  hard_blocks?: string[];
  review_reasons?: string[];
  reasoning?: string;
};

export type GlobalCompanyData = GlobalInstrument & {
  reporting_currency?: string | null;
  price?: number | null;
  price_observed_at?: string | null;
  previous_close?: number | null;
  day_low?: number | null;
  day_high?: number | null;
  volume_today?: number | null;
  avg_volume_30d?: number | null;
  price_52w_low?: number | null;
  price_52w_high?: number | null;
  return_1m_pct?: number | null;
  return_3m_pct?: number | null;
  return_6m_pct?: number | null;
  volatility_annualized_pct?: number | null;
  max_drawdown_pct?: number | null;
  beta?: number | null;
  market_cap?: number | null;
  pe?: number | null;
  pb?: number | null;
  ev_ebitda?: number | null;
  sector_pe?: number | null;
  dividend_yield_pct?: number | null;
  eps?: number | null;
  book_value_per_share?: number | null;
  revenue?: number | null;
  revenue_yoy_pct?: number | null;
  net_income?: number | null;
  net_margin_pct?: number | null;
  total_assets?: number | null;
  total_liabilities?: number | null;
  total_equity?: number | null;
  current_assets?: number | null;
  current_liabilities?: number | null;
  operating_cash_flow?: number | null;
  free_cash_flow?: number | null;
  ebitda?: number | null;
  interest_expense?: number | null;
  total_debt?: number | null;
  audit_opinion?: string | null;
  material_event_flags?: string[];
  sources?: Array<{
    provider?: string;
    source_type?: string;
    source_url?: string | null;
    observed_at?: string | null;
    quality?: number;
  }>;
};

export type GlobalDecisionTable = {
  shortTermOutlook?: string;
  longTermOutlook?: string;
  momentum?: string;
  riskLevel?: string;
  drawdownRisk?: string;
  valuationView?: string;
  incomeProfile?: string;
  metrics?: {
    price?: number | null;
    position52wPct?: number | null;
    return1mPct?: number | null;
    return3mPct?: number | null;
    return6mPct?: number | null;
    volatilityAnnualizedPct?: number | null;
    maxDrawdownPct?: number | null;
    beta?: number | null;
    volumeVs30d?: number | null;
    marketCap?: number | null;
    pe?: number | null;
    sectorPe?: number | null;
    peVsSectorPct?: number | null;
    pb?: number | null;
    evEbitda?: number | null;
    dividendYieldPct?: number | null;
    eps?: number | null;
    bookValuePerShare?: number | null;
    revenueYoyPct?: number | null;
    netMarginPct?: number | null;
    freeCashFlow?: number | null;
    debtToEquity?: number | null;
    currentRatio?: number | null;
    roePct?: number | null;
    roaPct?: number | null;
  };
  kiasha?: {
    call?: string;
    newPositionAction?: string;
    existingHolderAction?: string;
    /** Decision logic v2 (P1.6): why an owner of a stock without a recommendation is told to hold and monitor. */
    existingHolderNote?: string;
    score?: number;
    confidence?: number;
    evidence?: string;
  };
  notes?: string;
};

export type GlobalAnalysis = {
  /** P3 (v2): when this score was computed (live analysis = now, scan row = ledger snapshot time). */
  analyzedAt?: string;
  /** v2: score/confidence/call are the stored scan snapshot (same as list and Kiasha); the agent tables still come from the live run. */
  officialSnapshot?: boolean;
  detailsFromLive?: boolean;
  live?: { analyzedAt?: string | null; score?: number | null; confidence?: number | null; call?: string | null; note?: string;
    /** PR C (server): the live gate and confidences with the dates of the inputs behind them. */
    evidenceStatus?: string | null; overallCalibratedConfidence?: number | null; priceObservedAt?: string | null; filingPeriodEnd?: string | null };
  fundamentalEvidence?: GlobalFundamentalEvidence;
  /** Markets: separate price / statement / peer freshness, comparison scope and outcome, dividend and beta status (additive; absent on older servers). */
  marketViews?: MarketViews;
  /** Markets: the stored scan's own freshness facts and why its effective Evidence status differs from the stored one. */
  storedScanEvidence?: StoredScanEvidence;
  decisionReasons?: GlobalDecisionReasons;
  identity?: string;
  country?: string;
  exchange?: string;
  mic?: string | null;
  ticker?: string;
  name?: string;
  isin?: string | null;
  lei?: string | null;
  currency?: string;
  call?: 'BUY_CANDIDATE' | 'HOLD_OR_WATCH' | 'AVOID_OR_REVIEW' | 'NO_RECOMMENDATION' | string;
  /** Present only in investment mode (BUY/ACCUMULATE/HOLD/REDUCE/SELL); old rows and conservative mode omit it. */
  investment?: GlobalInvestmentDecision;
  engines?: EngineBlocks;
  /** P1.9: which gate held the displayed call back (investment gate when a tier is shown, else the conservative one). */
  blockingGate?: BlockingGate | null;
  /** Decision logic v2 only: informational notes (cross-dimension disagreement) and the severe-risk cap. */
  agentNotes?: string[];
  riskCap?: { capped?: string; to?: string; reason?: string };
  /** Decision logic v2 (P1.5): a positive score held at HOLD_OR_WATCH only because the relative valuation could not be verified. */
  abstentionCap?: { capped?: string; to?: string; qualifier?: string; label?: string; labelFa?: string; reasons?: string[] };
  needsReview?: { capped?: string; to?: string; qualifier?: string; label?: string; labelFa?: string; reasons?: string[] };
  score?: number;
  confidence?: number;
  decisionConfidence?: number;
  evidenceConfidence?: number;
  overallCalibratedConfidence?: number;
  /** PR C (server): which top-level fields are the stored scan numbers and which the live run, plus both blocks. Absent on older servers. */
  fieldSources?: Record<string, 'stored' | 'live'>;
  official?: { analyzedAt?: string | null; score?: number | null; confidence?: number | null; call?: string | null; evidenceStatus?: string | null; source?: string };
  evidence?: GlobalEvidence;
  distress?: GlobalDistress;
  creditScoring?: GlobalCreditScoring;
  governance?: GlobalGovernance;
  decisionIntegrity?: {
    preliminaryCall?: string;
    finalCall?: string;
    distressGateApplied?: boolean;
    crossAgentConsistency?: string;
    governanceAction?: string;
    governanceAccepted?: boolean;
    governanceEscalated?: boolean;
    governanceAbstained?: boolean;
    notes?: string;
  };
  signals?: GlobalAgentSignal[];
  decisionTable?: GlobalDecisionTable;
  company?: GlobalCompanyData;
  providerDiagnostics?: Record<string, unknown>;
  sourcePlan?: {
    market?: string;
    filings?: string;
    status?: 'connected' | 'bridge' | 'market-ready' | string;
    runtimeConfigured?: boolean;
    runtimeNote?: string;
    notes?: string;
  };
  screening?: { price?: number; averageVolume?: number; quoteDate?: string; liquidityValue?: number };
  portfolioEligible?: boolean;
  error?: string;
};

export type GlobalScanResponse = {
  status: string;
  country: string;
  exchange: string;
  mic?: string | null;
  requestedRecommendations?: number;
  recommendationCount?: number;
  universeDiscovered?: number;
  universeScreened?: number;
  quotesUsable?: number;
  deepAnalyzed?: number;
  screeningCoveragePct?: number;
  fundamentalCoveragePct?: number;
  rankingEligible?: boolean;
  /** Evidence gate totals over every deep-analyzed company (ledger), not the capped deepResults sample. */
  evidenceSummary?: { basis?: string; denominator?: number; pass?: number; warn?: number; block?: number; note?: string } | null;
  analysisLedger?: { evidenceSummary?: GlobalScanResponse['evidenceSummary']; payloadRowsShown?: number; deepAnalyzed?: number } & Record<string, unknown>;
  rankingBasis?: { criterion?: string; formula?: string; scope?: string; note?: string };
  dataReadiness?: {
    status?: string;
    rankingEligible?: boolean;
    eligibleEquities?: number;
    screenedEquities?: number;
    marketCoveragePct?: number;
    deepAnalyzed?: number;
    verifiedFundamentals?: number;
    fundamentalCoveragePct?: number;
    requiredMarketCoveragePct?: number;
    requiredFundamentalCoveragePct?: number;
    reasons?: string[];
    marketSource?: string;
    fundamentalsSource?: string;
  };
  recommendations: GlobalAnalysis[];
  /** Highest-ranked evidence-supported companies of any call (not a buy list). Empty when ranking is not released. */
  marketTop10?: GlobalAnalysis[];
  qualifiedBuyCount?: number;
  rankingGroups?: Record<string, number>;
  rankingGates?: Array<{ gate: string; entered: number; passed: number; rejected: number; reasons?: Record<string, number>; byEvidenceStatus?: Record<string, number> }>;
  deepResults?: GlobalAnalysis[];
  screeningErrors?: string[];
  notes?: string;
};

export type GlobalTop10Response = {
  status: string;
  scope?: string;
  requestedRecommendations?: number;
  recommendationCount?: number;
  marketsScanned?: number;
  marketsEligible?: number;
  marketsExcluded?: number;
  marketErrors?: number;
  eligibleEquities?: number;
  screenedEquities?: number;
  deepAnalyzed?: number;
  deepAnalyzedAllMarkets?: number;
  qualifiedIssuers?: number;
  globalCoveragePct?: number;
  connectedCoveragePct?: number;
  coverageFunnel?: {
    stages: { discovered: number; lightweightScreened: number; deepAnalyzed: number; evidencePass: number; qualifiedBuy: number };
    stagesScope?: string;
    pctOfDiscovered: Record<string, number | null>;
    warning?: string | null;
  };
  recommendations: GlobalAnalysis[];
  markets?: Array<{
    country: string;
    exchange: string;
    status: string;
    recommendationCount?: number;
    deepAnalyzed?: number;
    screeningCoveragePct?: number | null;
    cache?: Record<string, unknown> | null;
    error?: string | null;
  }>;
  notes?: string;
};

export type GlobalPortfolioProfile = {
  capital: number;
  baseCurrency: string;
  riskTolerance: 'low' | 'medium' | 'high' | string;
  horizon: string;
  allowedCountries?: string[];
  allowedExchanges?: string[];
  maxPositionPct?: number;
  maxCountryPct?: number;
  maxSectorPct?: number;
  minCashReservePct?: number;
  maxPositions?: number;
  objectives?: Array<'growth' | 'income' | 'value' | 'capital_preservation' | string>;
  liquidityNeed?: 'low' | 'medium' | 'high' | string;
  maxDrawdownComfortPct?: number | null;
};

export type IndividualCreditScoringInput = {
  paymentOnTimeRatio: number;
  creditUtilization: number;
  creditHistoryYears: number;
  debtToIncome: number;
  activeAccounts: number;
  bouncedChecks?: number | null;
  pastDefaults?: number | null;
};

export type IndividualCreditScoringResponse = {
  agent: number;
  mode: 'individual';
  reportOnly: boolean;
  creditDecision: null;
  trainingOnly: boolean;
  creditScoring: GlobalCreditScoring;
};

export type GlobalPortfolioResponse = {
  engine?: { engine?: string; label?: string; description?: string; logicVersion?: string };
  profileAssessment?: {
    label?: string;
    riskTolerance?: string;
    horizon?: string;
    objectives?: string[];
    liquidityNeed?: string;
    maxDrawdownComfortPct?: number | null;
    drawdownNote?: string;
    capital?: number;
    baseCurrency?: string;
    notes?: string;
  };
  proposal?: {
    status?: string;
    generated_at?: string;
    invested_pct?: number;
    cash_pct?: number;
    allocations?: Array<{
      identity?: string;
      ticker?: string;
      country?: string;
      exchange?: string;
      currency?: string;
      weight_pct?: number;
      amount_base_currency?: number;
      quantity?: number;
      estimated_price?: number;
      score?: number;
      confidence?: number;
      reasoning?: string;
    }>;
    excluded?: string[];
    rejections?: Array<{ identity: string; constraint: string; [k: string]: unknown }>;
    reasoning?: string;
  };
  fxToBase?: Record<string, number>;
  fxErrors?: Record<string, string>;
  fxSources?: Record<string, { provider?: string; rateDate?: string | null; url?: string }>;
  analyses?: GlobalAnalysis[];
};

const FALLBACK_COUNTRIES: GlobalCountry[] = [
  { country: 'US', name: 'United States', marketProvider: 'Licensed global feed', fundamentalsProvider: 'SEC EDGAR/XBRL', officialEvidenceSource: 'SEC EDGAR', exchanges: [
    { code: 'NASDAQ', label: 'Nasdaq', mic: 'XNAS', currencies: ['USD'] },
    { code: 'NYSE', label: 'New York Stock Exchange', mic: 'XNYS', currencies: ['USD'] },
  ] },
  { country: 'GB', name: 'United Kingdom', marketProvider: 'Licensed global feed', fundamentalsProvider: 'UKSEF/ESEF', officialEvidenceSource: 'UKSEF + Companies House / issuer evidence', exchanges: [
    { code: 'LSE', label: 'London Stock Exchange', mic: 'XLON', currencies: ['GBP'] },
  ] },
  { country: 'DE', name: 'Germany', marketProvider: 'Xetra/Frankfurt + licensed feed', fundamentalsProvider: 'ESEF', officialEvidenceSource: 'Issuer/OAM + ESEF filings', exchanges: [
    { code: 'XETRA', label: 'Xetra', mic: 'XETR', currencies: ['EUR'] },
    { code: 'FRANKFURT', label: 'Frankfurt Stock Exchange', mic: 'XFRA', currencies: ['EUR'] },
  ] },
  { country: 'NO', name: 'Norway', marketProvider: 'Euronext / licensed feed', fundamentalsProvider: 'ESEF', officialEvidenceSource: 'ESEF + Euronext Oslo disclosures', exchanges: [
    { code: 'EURONEXT_OSLO', label: 'Euronext Oslo Børs', mic: 'XOSL', currencies: ['NOK'] },
  ] },
  { country: 'SE', name: 'Sweden', marketProvider: 'Nasdaq Nordic / licensed feed', fundamentalsProvider: 'ESEF', officialEvidenceSource: 'ESEF + issuer disclosures', exchanges: [
    { code: 'NASDAQ_STOCKHOLM', label: 'Nasdaq Stockholm', mic: 'XSTO', currencies: ['SEK'] },
  ] },
  { country: 'FR', name: 'France', marketProvider: 'twelve-data', fundamentalsProvider: 'esef-issuer', officialEvidenceSource: 'Euronext + ESEF/issuer filings', exchanges: [
    { code: 'EURONEXT_PARIS', label: 'Euronext Paris', mic: 'XPAR', currencies: ['EUR'] },
  ] },
  { country: 'IT', name: 'Italy', marketProvider: 'twelve-data', fundamentalsProvider: 'esef-issuer', officialEvidenceSource: 'Euronext + ESEF/issuer filings', exchanges: [
    { code: 'EURONEXT_MILAN', label: 'Euronext Milan', mic: 'XMIL', currencies: ['EUR'] },
  ] },
  { country: 'NL', name: 'Netherlands', marketProvider: 'twelve-data', fundamentalsProvider: 'esef-issuer', officialEvidenceSource: 'Euronext + ESEF/issuer filings', exchanges: [
    { code: 'EURONEXT_AMSTERDAM', label: 'Euronext Amsterdam', mic: 'XAMS', currencies: ['EUR'] },
  ] },
  { country: 'FI', name: 'Finland', marketProvider: 'twelve-data', fundamentalsProvider: 'esef-issuer', officialEvidenceSource: 'Nasdaq Nordic + ESEF/issuer filings', exchanges: [
    { code: 'NASDAQ_HELSINKI', label: 'Nasdaq Helsinki', mic: 'XHEL', currencies: ['EUR'] },
  ] },
  { country: 'ES', name: 'Spain', marketProvider: 'twelve-data', fundamentalsProvider: 'esef-issuer', officialEvidenceSource: 'Issuer/OAM + ESEF filings', exchanges: [
    { code: 'BME_MADRID', label: 'Bolsa de Madrid', mic: 'XMAD', currencies: ['EUR'] },
  ] },
  { country: 'JP', name: 'Japan', marketProvider: 'Licensed global feed', fundamentalsProvider: 'FSA EDINET', officialEvidenceSource: 'EDINET API v2', exchanges: [
    { code: 'TSE_JP', label: 'Tokyo Stock Exchange', mic: 'XTKS', currencies: ['JPY'] },
  ] },
  { country: 'AU', name: 'Australia', marketProvider: 'Licensed global feed', fundamentalsProvider: 'ASX / issuer filings', officialEvidenceSource: 'ASX announcements + issuer annual reports', exchanges: [
    { code: 'ASX', label: 'Australian Securities Exchange', mic: 'XASX', currencies: ['AUD'] },
  ] },
];

import { classifyFailure, isTransportFailure } from './net-failure.ts';

export class GlobalApiError extends Error {
  code: string;
  retryable: boolean;
  status: number | null;
  retryAfterSec: number | null;
  constructor(code: string, message: string, opts: { retryable?: boolean; status?: number | null; retryAfterSec?: number | null } = {}) {
    super(message);
    this.name = 'GlobalApiError';
    this.code = code;
    this.retryable = opts.retryable ?? false;
    this.status = opts.status ?? null;
    this.retryAfterSec = opts.retryAfterSec ?? null;
  }
}

/** Turn a failed response body into a structured, user-readable error. */
export function parseGlobalApiError(status: number, body: string): GlobalApiError {
  try {
    const parsed = JSON.parse(body) as { detail?: unknown };
    const detail = parsed?.detail;
    if (detail && typeof detail === 'object') {
      const d = detail as { code?: string; message?: string; retryable?: boolean; retryAfterSec?: number | null };
      return new GlobalApiError(d.code || `HTTP_${status}`, d.message || `Server error ${status}`, {
        retryable: d.retryable ?? (status === 502 || status === 503 || status === 504),
        status,
        retryAfterSec: d.retryAfterSec ?? null,
      });
    }
    if (typeof detail === 'string' && detail) {
      return new GlobalApiError(`HTTP_${status}`, detail.slice(0, 300), { retryable: status === 502 || status === 503 || status === 504, status });
    }
  } catch {}
  return new GlobalApiError(`HTTP_${status}`, (body || `Server error ${status}`).slice(0, 300), {
    retryable: status === 502 || status === 503 || status === 504,
    status,
  });
}

export type TransportKind = 'tls' | 'dns' | 'timeout' | 'offline' | 'connection';
/** Names what kind of transport problem a low-level error text describes. Android reports a failed secure handshake as javax.net.ssl.SSLHandshakeException (also "connection closed", "Trust anchor for certification path not found", "certificate" errors). */
export function classifyTransport(text: string): TransportKind {
  if (/SSL|TLS|handshake|certificate|trust anchor|CertPath|PKIX/i.test(text)) return 'tls';
  if (/UnknownHost|Unable to resolve host|ENOTFOUND|getaddrinfo|DNS/i.test(text)) return 'dns';
  if (/timed? ?out|ETIMEDOUT|SocketTimeout/i.test(text)) return 'timeout';
  if (/Network request failed|offline|ENETUNREACH|Network is unreachable|No address associated/i.test(text)) return 'offline';
  return 'connection';
}
/** Plain wording for each kind. These are connection problems, not "no data" and not a reason to ask for private data; certificate validation is never bypassed. */
export function transportMessage(kind: TransportKind): string {
  switch (kind) {
    case 'tls': return 'The secure connection to the BIAP server could not be set up (TLS handshake failed). This is a connection problem, not missing data. Try again; if it repeats, switch between Wi-Fi and mobile data, turn off any VPN or Private DNS filter, and check the device date and time.';
    case 'dns': return 'The BIAP server address could not be found (DNS). Check the internet connection, a VPN or Private DNS setting, and try again.';
    case 'timeout': return 'The BIAP server did not answer in time. The first search in a market can be slow; try again in a moment.';
    case 'offline': return 'No internet connection reached the BIAP server. Check Wi-Fi or mobile data and try again.';
    default: return 'The connection to the BIAP server was interrupted. This is a connection problem, not missing data. Try again.';
  }
}

/** Network-layer failure (connection abort/reset, DNS, offline, TLS) vs. our own timeout. The technical text is kept after the plain message so it can be reported. */
export function toNetworkError(err: unknown, timedOut: boolean): GlobalApiError {
  if (err instanceof GlobalApiError) return err;
  if (timedOut) return new GlobalApiError('CLIENT_TIMEOUT', transportMessage('timeout'), { retryable: true });
  const text = err instanceof Error ? err.message : String(err);
  let kind = classifyTransport(text);
  if (kind === 'connection' && classifyFailure(err, 'NETWORK_ERROR') === 'tls') kind = 'tls';   // bare "connection closed" / reset / EOF during a handshake
  return new GlobalApiError(kind === 'tls' ? 'TLS_ERROR' : 'NETWORK_ERROR', `${transportMessage(kind)} (${text.slice(0, 120)})`, { retryable: true });
}

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

async function requestOnce<T>(path: string, init: RequestInit | undefined, timeoutMs: number): Promise<T> {
  await globalBaseReady;
  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => { timedOut = true; controller.abort(); }, timeoutMs);
  try {
    const response = await fetch(`${GLOBAL_API_BASE}${path}`, {
      ...init,
      signal: controller.signal,
      headers: { 'Content-Type': 'application/json', Accept: 'application/json', ...(init?.headers || {}) },
    });
    if (!response.ok) {
      const body = await response.text().catch(() => '');
      throw parseGlobalApiError(response.status, body);
    }
    return await response.json() as T;
  } catch (err) {
    throw toNetworkError(err, timedOut);
  } finally {
    clearTimeout(timer);
  }
}

/**
 * Retry only failures that are safe and plausibly transient (connection abort,
 * 502/503/504, SCAN_BUSY). Scans/analysis are read-only server-side, so a retry
 * is idempotent. A genuine failure is always surfaced; it is never replaced by
 * an empty success.
 */
async function request<T>(path: string, init?: RequestInit, timeoutMs = 20_000, retries = 0): Promise<T> {
  let attempt = 0;
  for (;;) {
    try {
      return await requestOnce<T>(path, init, timeoutMs);
    } catch (err) {
      const failure = err as GlobalApiError;
      if (attempt >= retries || !failure.retryable || failure.code === 'CLIENT_TIMEOUT') throw failure;
      attempt += 1;
      const hinted = failure.retryAfterSec ? failure.retryAfterSec * 1000 : 0;
      await sleep(Math.min(15_000, Math.max(hinted, 1_500 * 2 ** (attempt - 1))));
    }
  }
}

export async function fetchGlobalCountries(): Promise<{ countries: GlobalCountry[]; live: boolean }> {
  try {
    const payload = await request<{ countries?: GlobalCountry[] }>('/global/countries', undefined, 8_000);
    if (Array.isArray(payload.countries) && payload.countries.length) return { countries: payload.countries, live: true };
  } catch {}
  return { countries: FALLBACK_COUNTRIES, live: false };
}

export async function fetchGlobalInstruments(
  country: string,
  exchange: string,
  options: { q?: string; limit?: number; offset?: number } = {},
): Promise<{
  instruments: GlobalInstrument[];
  totalMatched: number;
  returned: number;
  offset: number;
  hasMore: boolean;
  nextOffset?: number | null;
  mic?: string | null;
}> {
  const params = new URLSearchParams();
  if (options.q?.trim()) params.set('q', options.q.trim());
  params.set('limit', String(Math.max(1, Math.min(options.limit ?? 100, 1000))));
  params.set('offset', String(Math.max(0, options.offset ?? 0)));
  const suffix = params.toString() ? `?${params.toString()}` : '';
  return request(`/global/instruments/${encodeURIComponent(country.toUpperCase())}/${encodeURIComponent(exchange)}${suffix}`, undefined, 45_000, 1);
}

export async function analyzeGlobalInstrument(instrument: GlobalInstrument): Promise<GlobalAnalysis> {
  return request<GlobalAnalysis>('/global/analyze', {
    method: 'POST',
    body: JSON.stringify({
      country: instrument.country,
      exchange: instrument.exchange,
      ticker: instrument.ticker,
      name: instrument.name,
      currency: instrument.currency,
      isin: instrument.isin || undefined,
      lei: instrument.lei || undefined,
    }),
  }, 120_000, 1);   // analysis is read-only on the server, so one retry after a connection failure is safe
}

export async function scanGlobalMarket(country: string, exchange: string, topN = 10): Promise<GlobalScanResponse> {
  return request<GlobalScanResponse>('/global/scan', {
    method: 'POST',
    body: JSON.stringify({ country, exchange, topN, discoveryLimit: 5000, deepLimit: 75 }),
  }, 125_000, 2);
}

export type GlobalTierRow = { ticker: string; name?: string | null; investment: GlobalInvestmentDecision };
export type GlobalTierView = { counts: Record<string, number> | null; rows: GlobalTierRow[] };

/** Investment-mode tiers for one exchange; null in conservative mode or when the API is unavailable. */
export async function fetchGlobalTiers(country: string, exchange: string, limit = 500): Promise<GlobalTierView | null> {
  try {
    const q = new URLSearchParams({ country: country.toUpperCase(), exchange, limit: String(limit) });
    const data = await request<{ decisionMode?: string; counts?: Record<string, number> | null; rows?: GlobalTierRow[] }>(`/global/recommendations?${q.toString()}`, undefined, 25_000);
    if (data.decisionMode !== 'investment' || !Array.isArray(data.rows)) return null;
    return { counts: data.counts ?? null, rows: data.rows };
  } catch { return null; }
}

export async function scanGlobalTop10(topN = 10, maxAgeHours = 30): Promise<GlobalTop10Response> {
  return request<GlobalTop10Response>('/global/scan-global', {
    method: 'POST',
    body: JSON.stringify({ topN, maxAgeHours }),
  }, 60_000, 1);
}

export async function scoreIndividualCredit(input: IndividualCreditScoringInput): Promise<IndividualCreditScoringResponse> {
  return request<IndividualCreditScoringResponse>('/global/credit/individual', {
    method: 'POST',
    body: JSON.stringify(input),
  }, 20_000);
}

export async function buildGlobalPortfolio(
  profile: GlobalPortfolioProfile,
  instruments: GlobalInstrument[],
  fxToBase: Record<string, number> = {},
): Promise<GlobalPortfolioResponse> {
  return request<GlobalPortfolioResponse>('/global/portfolio', {
    method: 'POST',
    body: JSON.stringify({ profile, instruments, fxToBase }),
  }, 90_000);
}

export async function fetchGlobalStatus(): Promise<Record<string, unknown> | null> {
  try { return await request<Record<string, unknown>>('/global/status', undefined, 8_000); }
  catch { return null; }
}


export type GlobalBrokerIntegration = {
  id: 'ibkr' | 'saxo' | 'alpaca';
  name: string;
  integrationStage: string;
  connectionStatus: 'NOT_CONNECTED';
  marketScope: string;
  usEquitiesOnly: boolean;
  apiDocs: string;
  onboardingDocs: string;
};

export async function fetchGlobalBrokerReadiness(): Promise<{
  mode: string;
  liveTrading: boolean;
  paperBrokerConnected: boolean;
  orderSubmissionEnabled: boolean;
  providers: GlobalBrokerIntegration[];
} | null> {
  try {
    await globalBaseReady;
    const response = await fetch(`${GLOBAL_API_BASE}/global/brokers`, {
      headers: { Accept: 'application/json' },
    });
    if (!response.ok) return null;
    const body: unknown = await response.json();
    if (!body || typeof body !== 'object') return null;
    const data = body as Record<string, unknown>;
    if (!Array.isArray(data.providers)) return null;
    return data as {
      mode: string;
      liveTrading: boolean;
      paperBrokerConnected: boolean;
      orderSubmissionEnabled: boolean;
      providers: GlobalBrokerIntegration[];
    };
  } catch {
    return null;
  }
}

// ---------------------------------------------------------------------------------------------------------------------------------
// Advisory agents (Risk, Performance, Decision Accuracy). Flags are OFF on the server by default: a disabled agent answers 404 and the
// app hides the section (never an error banner). Every response is a research aid and never changes the recommendation.
// ---------------------------------------------------------------------------------------------------------------------------------
export type GlobalRiskSignal = {
  id: string; name: string; available: boolean; applicable: boolean; severity: number; value: number | null; band: string | null;
  inputs: Record<string, number | string | null>; missing: string[]; reason: string; flags?: string[]; provisional?: boolean; caveat?: string; unitScale?: string;
};
export type GlobalRiskAssessment = {
  agent: 'risk'; level: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL' | null; status: 'OK' | 'PARTIAL' | 'INSUFFICIENT_DATA' | 'NOT_APPLICABLE' | string;
  reasons: string[]; hardReasons?: string[]; signals: GlobalRiskSignal[]; flags?: string[];
  calibration?: 'preliminary' | 'not_calibrated' | 'unavailable' | string; watch?: string[]; dataNotYetAvailable?: boolean;
  leases?: { applied?: boolean; notes?: string[]; lease_liabilities?: number | null; debt_incl_leases?: number | null };
  unitScale?: { status?: string; basis?: string };
  asOf?: { filingPeriodEnd?: string | null; priceObservedAt?: string | null }; disclaimer?: string;
};
export type GlobalPerformanceMetric = { id: string; name: string; value: number | null; percentile: number | null; score?: number | null; peers?: number };
export type GlobalPerformanceRelative = {
  status: string; level?: string | null; sector?: string | null; sectorSource?: string | null; market?: string | null; scope?: string | null;
  compositePercentile?: number | null; peerCount?: number | null; metrics?: GlobalPerformanceMetric[]; reasons?: string[];
};
export type GlobalPerformanceAssessment = {
  agent: 'performance'; level: string | null; absoluteLevel: string | null; status: string; reasons: string[];
  relative?: GlobalPerformanceRelative | null; points?: number; trendSignals?: string[];
  metrics?: {
    roa?: number | null; roe?: number | null;
    dupont?: { net_margin?: number | null; asset_turnover?: number | null; equity_multiplier?: number | null; roe_from_parts?: number | null };
    margins?: { gross?: number | null; operating?: number | null; ebitda?: number | null; net?: number | null };
    growth?: { revenue_yoy?: number | null; net_income_yoy?: number | null };
    cash_quality?: { cfo_to_net_income?: number | null; accrual_ratio?: number | null; fcf_margin?: number | null };
  };
  notes?: string[]; asOf?: { filingPeriodEnd?: string | null }; disclaimer?: string;
};
export type GlobalAccuracySide = { n: number; meanReturnPct: number | null; medianReturnPct?: number | null; meanExcessPct: number | null; hitRate: number | null; hitRateCi95?: [number, number] | null; venues?: number };
export type GlobalAccuracyMarket = {
  benchmark: { symbol: string; returnPct: number; exitDate: string }; buy: GlobalAccuracySide; sell: GlobalAccuracySide;
  spreadMeanPp: number | null; spreadMedianPp?: number | null; tooSmallToInterpret: boolean;
};
export type GlobalAccuracyPooled = { weighting: string; buy: GlobalAccuracySide; sell: GlobalAccuracySide; spreadMeanPp: number | null; spreadCi95Pp: [number, number] | null; note?: string };
export type GlobalAccuracySummary = {
  cohortId: string; decisionDate: string; horizonMonths: number; horizon: { status: 'MATURED' | 'PENDING' | string; matures: string | null; note?: string | null };
  returnBasis?: string; markets: Record<string, GlobalAccuracyMarket> | null; pooled: GlobalAccuracyPooled | null; pooledStockWeighted: GlobalAccuracyPooled | null;
  caveats?: string[]; message?: string;
};
export type GlobalAccuracyHorizon = { status: string; returnPct?: number; benchmarkPct?: number; excessPct?: number; hit?: boolean; exitDate?: string; matures?: string; reason?: string | null };
export type GlobalAccuracyStock = {
  decisions: Array<{ cohortId: string; decisionDate: string; side: string; tier: string; horizons: Record<string, GlobalAccuracyHorizon> }>; n: number; note?: string;
};
export type GlobalAccuracyRow = {
  market: string; country: string; exchange: string; ticker: string; name?: string | null; side: string; returnPct: number; benchmarkPct: number; excessPct: number; edgePct?: number; hit: boolean;
};
export type GlobalAccuracyDecisions = { total: number; offset?: number; limit?: number; rows: GlobalAccuracyRow[]; message?: string; horizon?: { status: string; matures: string | null } };

/** 'off' = flag off or no data (404): hide the section. 'unavailable' = 5xx/network: show "Temporarily unavailable" inside the section only. */
export type AgentResult<T> = { state: 'ok'; data: T } | { state: 'off' } | { state: 'unavailable' };

async function agentCall<T>(path: string, init: RequestInit | undefined, timeoutMs: number): Promise<AgentResult<T>> {
  try { return { state: 'ok', data: await request<T>(path, init, timeoutMs) }; }
  catch (err) {
    const status = (err as GlobalApiError)?.status;
    return status === 404 || status === 422 ? { state: 'off' } : { state: 'unavailable' };
  }
}

const agentCache = new Map<string, AgentResult<unknown>>();
async function cached<T>(key: string, load: () => Promise<AgentResult<T>>): Promise<AgentResult<T>> {
  const hit = agentCache.get(key) as AgentResult<T> | undefined;
  if (hit) return hit;
  const res = await load();
  if (res.state !== 'unavailable') agentCache.set(key, res);   // never cache a failure
  return res;
}
export function clearAgentCache() { agentCache.clear(); }

function instrumentBody(i: GlobalInstrument) {
  return JSON.stringify({ country: i.country, exchange: i.exchange, ticker: i.ticker, name: i.name, currency: i.currency, isin: i.isin || undefined, lei: i.lei || undefined });
}
const instrumentKey = (i: GlobalInstrument) => `${i.country}:${i.exchange}:${i.ticker}`.toUpperCase();

export function fetchRiskAssessment(i: GlobalInstrument) {
  return cached(`risk:${instrumentKey(i)}`, () => agentCall<GlobalRiskAssessment>('/global/risk', { method: 'POST', body: instrumentBody(i) }, 60_000));
}
export function fetchPerformanceAssessment(i: GlobalInstrument) {
  return cached(`perf:${instrumentKey(i)}`, () => agentCall<GlobalPerformanceAssessment>('/global/performance', { method: 'POST', body: instrumentBody(i) }, 60_000));
}
export function fetchAccuracySummary(horizon = 1) {
  return cached(`acc:${horizon}`, () => agentCall<GlobalAccuracySummary>(`/global/accuracy/summary?horizon=${horizon}`, undefined, 20_000));
}
export function fetchAccuracyStock(i: GlobalInstrument) {
  const q = new URLSearchParams({ country: i.country, exchange: i.exchange, ticker: i.ticker });
  return cached(`accstock:${instrumentKey(i)}`, () => agentCall<GlobalAccuracyStock>(`/global/accuracy/stock?${q.toString()}`, undefined, 20_000));
}
export function fetchAccuracyDecisions(opts: { horizon?: number; market?: string | null; q?: string; sort?: string; limit?: number; offset?: number }) {
  const p = new URLSearchParams({ horizon: String(opts.horizon ?? 1), sort: opts.sort ?? 'edge_desc', limit: String(opts.limit ?? 20), offset: String(opts.offset ?? 0) });
  if (opts.market) p.set('market', opts.market);
  if (opts.q?.trim()) p.set('q', opts.q.trim());
  return agentCall<GlobalAccuracyDecisions>(`/global/accuracy/decisions?${p.toString()}`, undefined, 20_000);
}

let flagsPromise: Promise<Record<string, unknown> | null> | null = null;
/** Server status once per session (a failure is retried next time, a success is kept). */
export function sessionGlobalStatus(): Promise<Record<string, unknown> | null> {
  if (!flagsPromise) flagsPromise = fetchGlobalStatus().then((s) => { if (!s) flagsPromise = null; return s; });
  return flagsPromise;
}

/** True when the failure is the connection itself (TLS, offline, timeout), not an answer about the data. */
export function isTransportError(err: unknown): boolean {
  return isTransportFailure(classifyFailure(err, (err as GlobalApiError | null)?.code));
}
