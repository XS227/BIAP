import test from 'node:test';
import assert from 'node:assert/strict';
const { freshnessLines, comparisonLines, dividendText, betaText, sourceLines, breakdownLines } = await import('../src/lib/markets-views.ts');
const PERSIAN = /[؀-ۿ]/;

const views = {
  freshness: { price: { ageDays: 0.6, limitDays: 7 }, statements: { kind: 'annual', periodEnd: '2025-12-31', periodAgeDays: 362, tier: 'LAST_ANNUAL_FILING', limitDays: 550 },
    peers: { scanCacheState: 'stale', freshnessFactor: 0.8 }, evidenceScoreNote: 'Evidence freshness score = the lower of the price and statement scores.' },
  comparison: { outcome: 'NEUTRAL', comparedMetric: 'P/E', scope: 'SECTOR', scopeLabel: 'Same-sector peers in BIAP\'s daily deep-analysis sample', sector: 'Retail', peerCount: 14,
    ownPe: 28, sectorMedianPe: 30, discountToMedianPct: 6.7, averagePe: null, averagePeNote: 'Only the median is stored.', peerNamesNote: 'The benchmark stores the peer count, not the peer list.' },
};
const stored = { scanSnapshotAt: '2026-12-16T21:49:07+00:00', storedEvidenceStatus: 'PASS', effectiveEvidenceStatus: 'BLOCK', statusChangedSinceScan: true,
  blockReason: 'price is 14 days old (limit 7)', price: { ageDaysNow: 13.5 }, statements: { periodAgeDaysNow: 362.6 } };

test('price, statements, peers and the stored scan are stated separately', () => {
  const t = freshnessLines(views, stored).join('\n');
  assert.match(t, /Price freshness \(live\): 0\.6 days old, limit 7 days/);
  assert.match(t, /Financial statements \(annual, period end 2025-12-31\): 362 days old \(last annual filing\), limit 550 days/);
  assert.match(t, /Peer data: scan cache stale, confidence factor 0\.80/);
  assert.match(t, /Official stored scan of 2026-12-16: Evidence PASS when scanned; price now 14 days old, statements 363 days old/);
  assert.match(t, /Evidence is now BLOCK for the official scan: price is 14 days old \(limit 7\)\. A newer price does not lift a stored BLOCK/);
  assert.doesNotMatch(t, PERSIAN);
});

test('abstain is not neutral, and a market-wide median is context only', () => {
  assert.match(comparisonLines(views).join('\n'), /NEUTRAL: compared and inside the neutral band/);
  assert.match(comparisonLines(views).join('\n'), /Sample: 14 peers in Retail\. Own P\/E 28\.0 vs median 30\.0/);
  assert.match(comparisonLines(views).join('\n'), /Average P\/E: not available\. Only the median is stored\./);
  const abstain = comparisonLines({ comparison: { outcome: 'ABSTAIN', scope: 'MARKET_WIDE_CONTEXT_ONLY', scopeLabel: 'Market-wide median shown as context only', marketWideMedianPe: 18 } }).join('\n');
  assert.match(abstain, /ABSTAIN: no usable peer benchmark.*not a neutral result/);
  assert.match(abstain, /Market-wide median P\/E 18\.0 is context only and was not used/);
  assert.doesNotMatch(abstain, /Sample:/);
  assert.deepEqual(comparisonLines(undefined), []);
});

test('zero dividend, missing dividend and missing beta are three different things', () => {
  assert.match(dividendText({ dividend: { status: 'ZERO_REPORTED', yieldPct: 0 } }), /zero dividend reported/);
  assert.match(dividendText({ dividend: { status: 'UNAVAILABLE', yieldPct: null } }), /not available.*not the same as zero/);
  assert.equal(dividendText({ dividend: { status: 'PAYS', yieldPct: 1.8 } }), '1.80%');
  assert.equal(dividendText(undefined, 2), '2.00%');
  assert.equal(dividendText(undefined, null), 'not available');
  assert.match(betaText({ beta: { status: 'UNAVAILABLE', value: null } }), /not available/);
  assert.equal(betaText({ beta: { status: 'AVAILABLE', value: 1.234 } }), '1.23');
});

test('missing server fields are never turned into numbers', () => {
  assert.deepEqual(freshnessLines(undefined, undefined), []);
  const t = freshnessLines({ freshness: {} }, undefined).join('\n');
  assert.match(t, /not available old|not available/);
  assert.doesNotMatch(t, /NaN|undefined|null/);
});

test('source rows label cached copies and derived metrics, fold duplicates and keep links', () => {
  const r = sourceLines({ sources: { independentCount: 2, recordCount: 5, cachedOnlyOrigins: 0, rows: [
    { provider: 'sec-edgar-xbrl', sourceType: 'official_financial_statement', sourceUrl: 'https://www.sec.gov/x', periodEnd: '2025-12-31', retrievedAt: '2026-12-28T10:00:00+00:00', quality: 0.9, duplicates: 1, independent: true },
    { provider: 'sec-edgar-xbrl-cached', sourceType: 'official_financial_statement', isCachedCopy: true, independent: false },
    { provider: 'biap-derived-metrics', sourceType: 'derived_valuation_metric', derived: true, notes: 'pe=price/eps' },
  ] } });
  assert.equal(r.summary, '2 independent sources among 5 records.');
  assert.equal(r.rows[0].url, 'https://www.sec.gov/x');
  assert.match(r.rows[0].meta, /independent source • period end 2025-12-31 • retrieved 2026-12-28 • quality 0\.90 • 2 identical records folded/);
  assert.match(r.rows[1].meta, /cached copy \(not independent evidence\)/);
  assert.match(r.rows[2].meta, /derived metric.*formula: pe=price\/eps/);
  assert.equal(r.rows[1].url, null);
  assert.equal(sourceLines(undefined), null);
  assert.equal(sourceLines({}), null);
  for (const row of r.rows) assert.doesNotMatch(row.title + row.meta, PERSIAN);
});

test('the distress explainer gives formulas and limits and does not imply a validated horizon', async () => {
  const { distressExplainer } = await import('../src/lib/markets-views.ts');
  const t = distressExplainer().join('\n');
  assert.match(t, /not market risk/);
  assert.match(t, /6\.56 x working capital\/total assets \+ 3\.26 x retained earnings/);
  assert.match(t, /-4\.3 - 4\.5 x net income\/total assets \+ 5\.7 x total liabilities\/total assets - 0\.004/);
  assert.match(t, /no stated forecast horizon and is not a validated forecast/);
  assert.match(t, /insufficient data instead of a score/);
  assert.doesNotMatch(t, PERSIAN);
  assert.doesNotMatch(t, /1[- ]year|12[- ]month/i);
});

test('large financial numbers get readable units and an explicit currency', async () => {
  const { compactAmount } = await import('../src/lib/markets-views.ts');
  assert.equal(compactAmount(716_924_000_000), '716.92 B');
  assert.equal(compactAmount(2_712_583_875_443, 'USD'), '2.71 T USD');
  assert.equal(compactAmount(-1_250_000, 'EUR'), '-1.25 M EUR');
  assert.equal(compactAmount(45_300), '45.30 K');
  assert.equal(compactAmount(12), '12');
  assert.equal(compactAmount(0), '0');
  assert.equal(compactAmount(null), 'not available');
  assert.equal(compactAmount(Number.NaN), 'not available');
  assert.equal(compactAmount(1e9, 'usd'), '1.00 B');
});

test('language is chosen in Profile & Settings; agent cards and the track-record screen have no inline toggle', async () => {
  const fs = await import('node:fs');
  const profile = fs.readFileSync(new URL('../src/app/profile.tsx', import.meta.url), 'utf8');
  assert.match(profile, /useAgentLang/); assert.match(profile, /Persian labels/);
  assert.doesNotMatch(profile.replace(/Persian labels/g, ''), PERSIAN);
  const ui = fs.readFileSync(new URL('../src/components/agent-ui.tsx', import.meta.url), 'utf8');
  assert.match(ui, /showLangToggle = false/);
  const track = fs.readFileSync(new URL('../src/app/track-record.tsx', import.meta.url), 'utf8');
  assert.doesNotMatch(track, /setLang\(lang === 'fa' \? 'en' : 'fa'\)/);
});

test('breakdown lines show weights, contributions, abstainers and floors without inventing numbers', () => {
  const t = breakdownLines({ decisionBreakdown: { scoreFormula: 'score = sum(vote x confidence) / sum(confidence)', confidenceFormula: 'decision confidence = mean', score: 0.39, decisionConfidence: 0.51, countedAgents: 2,
    confidenceScaledForFewAgents: true, abstainingAgents: ['comparison'], constants: { dataMinConfidence: 0.3, buyPoolMinConfidence: 0.45, buyMinScore: 0.1, accumulateMinScore: 0.05 }, tierNote: 'rank-based',
    agents: [{ agent: 'fundamental', vote: 0.7, confidence: 0.8, counted: true, weightShare: 0.53, contribution: 0.371 },
             { agent: 'comparison', vote: -0.5, confidence: 0.25, counted: false, weightShare: 0, contribution: 0, excludedBecause: 'confidence 0.25 is below 0.30: no usable data, carries no weight' }] } }).join('\n');
  assert.match(t, /fundamental: vote 0\.70, confidence 0\.80, weight 53%, contributes \+0\.371/);
  assert.match(t, /comparison: not counted\. confidence 0\.25 is below 0\.30/);
  assert.match(t, /Score 0\.390 from 2 agents; decision confidence 0\.510 \(scaled down because fewer than 4 agents had data\)/);
  assert.match(t, /Abstaining or without data: comparison\. They carry no weight and are never read as neutral/);
  assert.match(t, /Floors: agent data confidence 0\.3, BUY pool confidence 0\.45, BUY score 0\.1, ACCUMULATE score 0\.05/);
  assert.deepEqual(breakdownLines(undefined), []);
  assert.deepEqual(breakdownLines({ decisionBreakdown: {} }), []);
});

test('peer table, ratio audit and TTM lines are labelled and never invent a value', async () => {
  const { peerTableLines, metricsAuditLines, ttmLines } = await import('../src/lib/markets-views.ts');
  const peers = peerTableLines({ peerTable: { status: 'AVAILABLE', metric: 'P/E', scope: 'same_sector_scan_median', sector: 'Tech', sampleSize: 3, median: 20, mean: 22.5, companyValue: 35,
    peers: [{ ticker: 'A', name: 'Alpha', pe: 10 }, { ticker: 'B', name: null, pe: 20 }], omittedPeers: 1, cohort: 'deep-analysed sample', note: 'The decision uses the median.' } }).join('\n');
  assert.match(peers, /3 in the same sector \(Tech\)/); assert.match(peers, /Median 20\.0 \(used by the decision\) • Mean 22\.5 • This company 35\.0/);
  assert.match(peers, /Alpha \(A\): 10\.0/); assert.match(peers, /B \(B\): 20\.0/); assert.match(peers, /1 more peers are in the sample but not listed/);
  assert.deepEqual(peerTableLines({ peerTable: { status: 'UNAVAILABLE', note: 'Peer table not shown: no stored scan. Nothing is estimated.' } }), ['Peer table not shown: no stored scan. Nothing is estimated.']);
  const audit = metricsAuditLines({ metricsAudit: { periodEnd: '2025-12-31', currency: 'USD', metrics: [
    { key: 'roe', label: 'ROE %', value: 10, formula: 'net income / total equity x 100', inputs: { net_income: 50, total_equity: 500 }, basis: 'derived', status: 'AVAILABLE', caveat: 'period-end equity' },
    { key: 'fcf', label: 'Free cash flow', value: 7_695_000_000, formula: 'OCF - capex', inputs: {}, basis: 'derived from filing', status: 'AVAILABLE' },
    { key: 'ev_ebitda', label: 'EV/EBITDA', value: null, formula: '(cap + debt - cash) / EBITDA', inputs: {}, basis: 'provider', status: 'UNAVAILABLE', reason: 'withheld: debt missing' }] } }).join('\n');
  assert.match(audit, /ROE %: 10\.00 \(derived\) = net income \/ total equity x 100 \[net income 50\.00, total equity 500\.00\]\. period-end equity/);
  assert.match(audit, /Free cash flow: 7\.70 B/); assert.match(audit, /EV\/EBITDA: not available\. withheld: debt missing Formula:/); assert.match(audit, /Statement period end 2025-12-31, USD/);
  const ttm = ttmLines({ form: '10-Q', fiscalPeriod: 'Q3', periodEnd: '2026-10-02', ttm: { values: { netIncome: 14_629_000_000 }, withheld: { revenue: 'annual value unavailable' } } }).join('\n');
  assert.match(ttm, /10-Q Q3 ending 2026-10-02\. Unaudited/); assert.match(ttm, /TTM Net income: 14\.63 B = latest annual \+ current year-to-date - prior-year year-to-date/); assert.match(ttm, /TTM Revenue: withheld \(annual value unavailable\)/);
  assert.match(ttmLines(null)[0], /no quarterly filing newer/);
});

test('governance lines state the role, thresholds and the relation to the investment ranking', async () => {
  const { governanceLines } = await import('../src/lib/markets-views.ts');
  const views = { governanceView: { role: 'Agent 8 is the final control.', relationToInvestmentRanking: 'A separate engine.', withoutInvestmentRanking: 'No ranking shown.',
    hardBlocks: ['Evidence BLOCK'], reviewTriggers: ['Evidence WARN'], thresholds: { acceptAtOrAbove: 0.55, humanReviewFrom: 0.35, abstainBelow: 0.35, confidenceUsed: 'overall calibrated confidence' } } };
  const on = governanceLines(views, true).join('\n'), off = governanceLines(views, false).join('\n');
  assert.match(on, /A separate engine\./); assert.doesNotMatch(on, /No ranking shown/); assert.match(off, /No ranking shown/);
  assert.match(on, /accept at 0\.55 or above, human review from 0\.35 up to 0\.55, abstain below 0\.35/); assert.match(on, /Hard blocks: Evidence BLOCK\./); assert.match(on, /Sent to review when: Evidence WARN\./);
  assert.deepEqual(governanceLines(undefined, true), []);
});

test('dataAgeNote: ok, stale on either limit, and unknown ages are never treated as fresh', async () => {
  const { dataAgeNote } = await import('../src/lib/markets-views.ts');
  const mk = (p, s, pl, sl) => ({ freshness: { price: { ageDays: p, limitDays: pl }, statements: { periodAgeDays: s, limitDays: sl } } });
  assert.equal(dataAgeNote(mk(2, 200)).level, 'ok');
  assert.equal(dataAgeNote(mk(7, 550)).level, 'ok', 'exactly at a limit is still inside it');
  const lateP = dataAgeNote(mk(75, 200)); assert.equal(lateP.level, 'stale'); assert.match(lateP.text, /price older than the 7-day limit/);
  const lateS = dataAgeNote(mk(1, 600)); assert.equal(lateS.level, 'stale'); assert.match(lateS.text, /statements older than the 550-day limit/);
  assert.match(dataAgeNote(mk(75, 600)).text, /price older.* and statements older/);
  for (const v of [undefined, {}, mk(null, 100), mk(2, undefined), mk(Number.NaN, 5)]) assert.equal(dataAgeNote(v).level, 'missing');
  assert.match(dataAgeNote(undefined).text, /not available/);
  assert.equal(dataAgeNote(mk(10, 100, 14, 550)).level, 'ok', 'the server limit is honoured');
});
