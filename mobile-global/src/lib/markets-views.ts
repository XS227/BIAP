// Pure display helpers for the server's additive Markets views (English only; no React imports so node can test them).
// Nothing here estimates a value: a field the server left empty is shown as "not available" with the reason it gave.

export type MarketViews = {
  freshness?: {
    basis?: string;
    price?: { observedAt?: string | null; ageDays?: number | null; limitDays?: number };
    statements?: { kind?: string; periodEnd?: string | null; periodAgeDays?: number | null; tier?: string | null; label?: string | null; limitDays?: number; fullScoreUntilDays?: number };
    peers?: { freshnessFactor?: number | null; scanCacheState?: string | null };
    evidenceScore?: number | null;
    evidenceScoreNote?: string;
  };
  comparison?: {
    outcome?: 'ABSTAIN' | 'NEUTRAL' | 'FAVOURABLE' | 'UNFAVOURABLE' | string;
    comparedMetric?: string | null;
    scope?: 'SECTOR' | 'BENCHMARK_SCOPE_UNSTATED' | 'MARKET_WIDE_CONTEXT_ONLY' | 'NONE' | string;
    scopeLabel?: string;
    sector?: string | null;
    peerCount?: number | null;
    ownPe?: number | null;
    sectorMedianPe?: number | null;
    marketWideMedianPe?: number | null;
    discountToMedianPct?: number | null;
    averagePe?: number | null;
    averagePeNote?: string;
    peerNamesNote?: string;
    agentReasoning?: string | null;
  };
  sources?: {
    rows?: Array<{ provider: string; sourceType?: string; sourceId?: string | null; sourceUrl?: string | null; periodEnd?: string | null; retrievedAt?: string | null; quality?: number | null; provenance?: string; auditStatus?: string; notes?: string | null; isCachedCopy?: boolean; derived?: boolean; independent?: boolean; duplicates?: number }>;
    recordCount?: number; distinctCount?: number; independentCount?: number; cachedOnlyOrigins?: number; note?: string;
  };
  decisionBreakdown?: {
    logic?: string; scoreFormula?: string; confidenceFormula?: string; score?: number; decisionConfidence?: number; countedAgents?: number;
    abstainingAgents?: string[]; confidenceScaledForFewAgents?: boolean; tierNote?: string; constants?: Record<string, number>;
    agents?: Array<{ agent: string; vote: number; confidence: number; counted: boolean; weightShare: number; contribution: number; excludedBecause?: string | null }>;
  };
  priceHistory?: {
    status?: string; points?: Array<{ date: string; close: number; volume?: number }>; pointCount?: number; firstDate?: string; lastDate?: string;
    lastAgeDays?: number; stale?: boolean; currency?: string | null; source?: string | null; sourceNote?: string; adjustment?: string; gapsOver10Days?: number;
    lastCloseVsQuotePct?: number | null; note?: string;
  };
  governanceView?: {
    role?: string; relationToInvestmentRanking?: string; withoutInvestmentRanking?: string; hardBlocks?: string[]; reviewTriggers?: string[];
    thresholds?: { acceptAtOrAbove: number; humanReviewFrom: number; abstainBelow: number; confidenceUsed: string };
  };
  peerTable?: {
    status?: string; metric?: string; scope?: string | null; sector?: string | null; sampleSize?: number; median?: number | null; mean?: number | null;
    companyValue?: number | null; cohort?: string; omittedPeers?: number; note?: string; scanCacheState?: string | null;
    peers?: Array<{ ticker: string; name?: string | null; pe: number }>;
  };
  metricsAudit?: {
    currency?: string | null; periodEnd?: string | null; note?: string;
    metrics?: Array<{ key: string; label: string; value: number | null; formula: string; inputs: Record<string, number | string | null>; basis: string; status: string; reason?: string | null; caveat?: string | null }>;
  };
  dividend?: { status?: 'UNAVAILABLE' | 'ZERO_REPORTED' | 'PAYS' | string; yieldPct?: number | null; note?: string };
  beta?: { status?: 'UNAVAILABLE' | 'AVAILABLE' | string; value?: number | null; note?: string };
};

export type StoredScanEvidence = {
  basis?: string;
  scanSnapshotAt?: string | null;
  storedEvidenceStatus?: string;
  effectiveEvidenceStatus?: string;
  statusChangedSinceScan?: boolean;
  blockReason?: string | null;
  price?: { ageDaysAtScan?: number | null; ageDaysNow?: number | null; limitDays?: number; quoteObservedAt?: string | null };
  statements?: { kind?: string; periodAgeDaysAtScan?: number | null; periodAgeDaysNow?: number | null; limitDays?: number; fullScoreUntilDays?: number };
  note?: string;
};

const days = (v?: number | null) => (v == null || !Number.isFinite(v) ? 'not available' : v < 10 ? `${v.toFixed(1)} days` : `${Math.round(v)} days`);
const num = (v?: number | null, d = 1) => (v == null || !Number.isFinite(v) ? 'not available' : v.toFixed(d));

export function freshnessLines(views?: MarketViews, stored?: StoredScanEvidence): string[] {
  const out: string[] = [];
  const f = views?.freshness;
  if (f) {
    out.push(`Price freshness (live): ${days(f.price?.ageDays)} old, limit ${f.price?.limitDays ?? 7} days.`);
    const s = f.statements;
    const tier = s?.tier ? ` (${String(s.tier).replace(/_/g, ' ').toLowerCase()})` : '';
    out.push(`Financial statements (${s?.kind || 'annual'}, period end ${s?.periodEnd || 'not available'}): ${days(s?.periodAgeDays)} old${tier}, limit ${s?.limitDays ?? 550} days.`);
    const p = f.peers;
    out.push(`Peer data: ${p?.scanCacheState ? `scan cache ${p.scanCacheState}` : 'cache state not available'}${p?.freshnessFactor == null ? '' : `, confidence factor ${num(p.freshnessFactor, 2)}`}.`);
    if (f.evidenceScoreNote) out.push(f.evidenceScoreNote);
  }
  if (stored) {
    const scan = stored.scanSnapshotAt ? `scan of ${stored.scanSnapshotAt.slice(0, 10)}` : 'stored scan';
    out.push(`Official stored ${scan}: Evidence ${stored.storedEvidenceStatus || 'not available'} when scanned; price now ${days(stored.price?.ageDaysNow)} old, statements ${days(stored.statements?.periodAgeDaysNow)} old.`);
    if (stored.statusChangedSinceScan) out.push(`Evidence is now ${stored.effectiveEvidenceStatus} for the official scan: ${stored.blockReason || 'a gate limit was crossed since the scan'}. A newer price does not lift a stored BLOCK; the next scan re-analyses it.`);
  }
  return out;
}

export function comparisonLines(views?: MarketViews): string[] {
  const c = views?.comparison;
  if (!c) return [];
  const out: string[] = [];
  const verdict: Record<string, string> = {
    ABSTAIN: 'ABSTAIN: no usable peer benchmark, so this agent gives no view (not a neutral result)',
    NEUTRAL: 'NEUTRAL: compared and inside the neutral band',
    FAVOURABLE: 'FAVOURABLE: cheaper than the peer median',
    UNFAVOURABLE: 'UNFAVOURABLE: dearer than the peer median',
  };
  out.push(verdict[c.outcome || ''] || `Outcome ${c.outcome || 'not available'}`);
  out.push(c.scopeLabel || 'Peer scope not available');
  if (c.scope === 'SECTOR' || c.scope === 'BENCHMARK_SCOPE_UNSTATED') {
    out.push(`Sample: ${c.peerCount ?? 'size not available'} peers${c.sector ? ` in ${c.sector}` : ''}. Own ${c.comparedMetric || 'P/E'} ${num(c.ownPe)} vs median ${num(c.sectorMedianPe)}${c.discountToMedianPct == null ? '' : ` (${c.discountToMedianPct >= 0 ? '' : '+'}${(-c.discountToMedianPct).toFixed(1)}% vs median)`}.`);
    out.push(`Average P/E: not available. ${c.averagePeNote || ''}`.trim());
    if (c.peerNamesNote) out.push(c.peerNamesNote);
  } else if (c.scope === 'MARKET_WIDE_CONTEXT_ONLY') {
    out.push(`Market-wide median P/E ${num(c.marketWideMedianPe)} is context only and was not used.`);
  }
  return out;
}

export function dividendText(views?: MarketViews, fallbackPct?: number | null): string {
  const d = views?.dividend;
  if (!d) return fallbackPct == null ? 'not available' : `${fallbackPct.toFixed(2)}%`;
  if (d.status === 'ZERO_REPORTED') return '0.00% (zero dividend reported)';
  if (d.status === 'PAYS') return d.yieldPct == null ? 'not available' : `${d.yieldPct.toFixed(2)}%`;
  return 'not available (not reported; not the same as zero)';
}

export function betaText(views?: MarketViews, fallback?: number | null): string {
  const b = views?.beta;
  if (!b) return fallback == null ? 'not available' : fallback.toFixed(2);
  return b.status === 'AVAILABLE' && b.value != null ? b.value.toFixed(2) : 'not available (no index series stored)';
}

export type SourceLine = { key: string; title: string; meta: string; url: string | null };

/** Evidence source rows for display: duplicates already folded by the server; cached copies and derived rows are labelled, links passed through. */
export function sourceLines(views?: MarketViews): { summary: string; rows: SourceLine[] } | null {
  const s = views?.sources;
  if (!s || !Array.isArray(s.rows)) return null;
  const rows = s.rows.map((r, i) => {
    const kind = r.derived ? 'derived metric (not evidence of the underlying figure)' : r.isCachedCopy ? 'cached copy (not independent evidence)' : 'independent source';
    const parts = [
      String(r.sourceType || 'source').replace(/[_-]/g, ' '),
      kind,
      r.periodEnd ? `period end ${r.periodEnd}` : null,
      r.retrievedAt ? `retrieved ${String(r.retrievedAt).slice(0, 10)}` : null,
      r.quality == null ? null : `quality ${r.quality.toFixed(2)}`,
      r.duplicates ? `${r.duplicates + 1} identical records folded` : null,
      r.derived && r.notes ? `formula: ${r.notes}` : null,
    ].filter(Boolean);
    return { key: `${r.provider}-${i}`, title: r.provider, meta: parts.join(' • '), url: r.sourceUrl || null };
  });
  const n = s.independentCount ?? 0;
  return { summary: `${n} independent source${n === 1 ? '' : 's'} among ${s.recordCount ?? rows.length} record${(s.recordCount ?? rows.length) === 1 ? '' : 's'}${s.cachedOnlyOrigins ? `; ${s.cachedOnlyOrigins} origin(s) seen only as a cached copy` : ''}.`, rows };
}

/** Static, English explanation of Agent 9 inputs, formulas and limits; it states what the numbers are and are not. */
export function distressExplainer(): string[] {
  return [
    "Agent 9 measures financial distress risk from the company's own statements. It is not market risk: the Risk agent's market risk uses price volatility and drawdown.",
    "Altman Z'' (1995, non-manufacturer form) = 6.56 x working capital/total assets + 3.26 x retained earnings/total assets + 6.72 x operating income/total assets + 1.05 x book equity/total liabilities. It uses book equity, not market value.",
    'Zmijewski index = -4.3 - 4.5 x net income/total assets + 5.7 x total liabilities/total assets - 0.004 x current assets/current liabilities; the shown probability is the model score converted to a probability (1984 US data).',
    'The Zmijewski probability has no stated forecast horizon and is not a validated forecast of default for this company; read it as a ranking signal. Interest coverage (ICR) = operating income / interest expense.',
    'A missing input is listed as not guessed. When statements do not cover enough inputs the result stays insufficient data instead of a score.',
  ];
}

/** Large amounts with a readable unit: 716924000000 -> "716.92 B". Full precision stays in the data; this is display only. */
export function compactAmount(value?: number | null, currency?: string | null): string {
  if (value == null || !Number.isFinite(value)) return 'not available';
  const a = Math.abs(value);
  const unit = a >= 1e12 ? ['T', 1e12] : a >= 1e9 ? ['B', 1e9] : a >= 1e6 ? ['M', 1e6] : a >= 1e3 ? ['K', 1e3] : null;
  const text = unit ? `${(value / (unit[1] as number)).toFixed(2)} ${unit[0]}` : value.toFixed(2).replace(/\.00$/, '');
  return currency && /^[A-Z]{3}$/.test(currency) ? `${text} ${currency}` : text;
}

/** The score arithmetic, agent by agent: weight share and contribution, who was left out and why, the floors that apply. */
export function breakdownLines(views?: MarketViews): string[] {
  const b = views?.decisionBreakdown;
  if (!b || !Array.isArray(b.agents)) return [];
  const out = [b.scoreFormula || '', b.confidenceFormula || ''].filter(Boolean);
  for (const a of b.agents) {
    out.push(a.counted
      ? `${a.agent}: vote ${a.vote.toFixed(2)}, confidence ${a.confidence.toFixed(2)}, weight ${(a.weightShare * 100).toFixed(0)}%, contributes ${a.contribution >= 0 ? '+' : ''}${a.contribution.toFixed(3)}`
      : `${a.agent}: not counted. ${a.excludedBecause || 'no usable data'}`);
  }
  out.push(`Score ${num(b.score, 3)} from ${b.countedAgents ?? 0} agent${b.countedAgents === 1 ? '' : 's'}; decision confidence ${num(b.decisionConfidence, 3)}${b.confidenceScaledForFewAgents ? ' (scaled down because fewer than 4 agents had data)' : ''}.`);
  if (b.abstainingAgents?.length) out.push(`Abstaining or without data: ${b.abstainingAgents.join(', ')}. They carry no weight and are never read as neutral.`);
  const c = b.constants || {};
  if (c.dataMinConfidence != null) out.push(`Floors: agent data confidence ${c.dataMinConfidence}, BUY pool confidence ${c.buyPoolMinConfidence}, BUY score ${c.buyMinScore}, ACCUMULATE score ${c.accumulateMinScore}.`);
  if (b.tierNote) out.push(b.tierNote);
  return out;
}

const money = (v: unknown) => (typeof v === 'number' && Number.isFinite(v) ? compactAmount(v) : String(v ?? 'not available'));

/** Peer table: sample size, median, mean and the named peers. Unavailable states say why and show nothing estimated. */
export function peerTableLines(views?: MarketViews): string[] {
  const t = views?.peerTable;
  if (!t) return [];
  if (t.status !== 'AVAILABLE') return [t.note || 'Peer table not available.'];
  const out = [
    `${t.metric || 'P/E'} peers: ${t.sampleSize} ${t.scope === 'same_sector_scan_median' ? `in the same sector${t.sector ? ` (${t.sector})` : ''}` : 'on the same exchange, all sectors (context only)'}`,
    `Median ${num(t.median, 1)} (used by the decision) • Mean ${num(t.mean, 1)} • This company ${num(t.companyValue, 1)}`,
  ];
  for (const p of t.peers || []) out.push(`${p.name || p.ticker} (${p.ticker}): ${num(p.pe, 1)}`);
  if (t.omittedPeers) out.push(`${t.omittedPeers} more peers are in the sample but not listed.`);
  if (t.cohort) out.push(`Sample: ${t.cohort}.`);
  if (t.note) out.push(t.note);
  return out;
}

/** Formula, inputs and period of every valuation and return ratio; a missing one says why. */
export function metricsAuditLines(views?: MarketViews): string[] {
  const a = views?.metricsAudit;
  if (!a?.metrics?.length) return [];
  const out: string[] = [];
  for (const m of a.metrics) {
    const inputs = Object.entries(m.inputs || {}).filter(([, v]) => v != null).map(([k, v]) => `${k.replace(/_/g, ' ')} ${typeof v === 'number' ? (Math.abs(v) >= 1e4 ? money(v) : num(v, 2)) : v}`).join(', ');
    out.push(m.status === 'AVAILABLE'
      ? `${m.label}: ${m.key === 'fcf' ? money(m.value) : num(m.value, 2)} (${m.basis}) = ${m.formula}${inputs ? ` [${inputs}]` : ''}${m.caveat ? `. ${m.caveat}` : ''}`
      : `${m.label}: not available. ${m.reason || ''} Formula: ${m.formula}`.trim());
  }
  if (a.periodEnd) out.push(`Statement period end ${a.periodEnd}${a.currency ? `, ${a.currency}` : ''}.`);
  if (a.note) out.push(a.note);
  return out;
}

type Interim = { label?: string; periodEnd?: string; fiscalPeriod?: string | null; form?: string | null; ttm?: { label?: string; values?: Record<string, number>; withheld?: Record<string, string> } | null; ttmWithheldReason?: string | null } | null | undefined;

/** Latest 10-Q and trailing-twelve-month figures, always labelled unaudited and kept apart from the annual figures. */
export function ttmLines(interim: Interim): string[] {
  if (!interim) return ['Trailing twelve months: no quarterly filing newer than the annual report is stored.'];
  const out = [`Latest quarterly filing: ${interim.form || '10-Q'} ${interim.fiscalPeriod || ''} ending ${interim.periodEnd || 'unknown date'}. Unaudited; the annual figures above are unchanged.`.replace('  ', ' ')];
  const values = interim.ttm?.values || {};
  const names: Record<string, string> = { revenue: 'Revenue', netIncome: 'Net income', operatingCashFlow: 'Operating cash flow' };
  for (const [k, v] of Object.entries(values)) out.push(`TTM ${names[k] || k}: ${money(v)} = latest annual + current year-to-date - prior-year year-to-date`);
  for (const [k, why] of Object.entries(interim.ttm?.withheld || {})) out.push(`TTM ${names[k] || k}: withheld (${why})`);
  if (interim.ttmWithheldReason) out.push(`TTM withheld: ${interim.ttmWithheldReason}`);
  return out;
}

/** What Agent 8 does, its thresholds, and how it relates to the investment ranking (static rules; the stock's own result is shown above them). */
export function governanceLines(views: MarketViews | undefined, hasInvestmentRanking: boolean): string[] {
  const g = views?.governanceView;
  if (!g) return [];
  const t = g.thresholds;
  const out = [g.role || '', hasInvestmentRanking ? g.relationToInvestmentRanking || '' : g.withoutInvestmentRanking || ''];
  if (t) out.push(`Thresholds on ${t.confidenceUsed}: accept at ${t.acceptAtOrAbove} or above, human review from ${t.humanReviewFrom} up to ${t.acceptAtOrAbove}, abstain below ${t.abstainBelow}.`);
  if (g.hardBlocks?.length) out.push(`Hard blocks: ${g.hardBlocks.join('; ')}.`);
  if (g.reviewTriggers?.length) out.push(`Sent to review when: ${g.reviewTriggers.join('; ')}.`);
  return out.filter(Boolean);
}

export type DataAgeNote = { text: string; level: 'ok' | 'stale' | 'missing' };

/**
 * One-line data age for a stock inside a list or proposal. It repeats the server's own limits (price 7 days, statements 550 days unless
 * the server sent others) and never fills a missing age: unknown stays "not available" and is flagged, not treated as fresh.
 */
export function dataAgeNote(views?: MarketViews): DataAgeNote {
  const f = views?.freshness;
  const priceAge = f?.price?.ageDays;
  const stmtAge = f?.statements?.periodAgeDays;
  const priceLimit = f?.price?.limitDays ?? 7;
  const stmtLimit = f?.statements?.limitDays ?? 550;
  const known = (v?: number | null): v is number => typeof v === 'number' && Number.isFinite(v);
  const parts = [`price ${days(priceAge)} old`, `statements ${days(stmtAge)} old`].join(', ');
  if (!known(priceAge) || !known(stmtAge)) return { text: `Data age: ${parts} (an age is missing, so freshness is unconfirmed).`, level: 'missing' };
  const late: string[] = [];
  if (priceAge > priceLimit) late.push(`price older than the ${priceLimit}-day limit`);
  if (stmtAge > stmtLimit) late.push(`statements older than the ${stmtLimit}-day limit`);
  return late.length ? { text: `Data age: ${parts}. Stale: ${late.join(' and ')}.`, level: 'stale' } : { text: `Data age: ${parts}.`, level: 'ok' };
}
