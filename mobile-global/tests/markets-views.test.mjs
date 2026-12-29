import test from 'node:test';
import assert from 'node:assert/strict';
const { freshnessLines, comparisonLines, dividendText, betaText } = await import('../src/lib/markets-views.ts');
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
