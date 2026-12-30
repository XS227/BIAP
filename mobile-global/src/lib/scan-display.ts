// P3 (v2 fix branch): sort-key line, scan-time label and "nearest candidates" for an empty BUY list. Display only: no value or
// decision logic is changed here.
import type { GlobalInvestmentDecision } from './decision-tier';

/** One small line above every ranked list (owner decision 2026-11-02). The Global app labels are English only (owner 2026-12-05); the agent cards keep their own EN / فارسی toggle. */
export const SORT_KEY_NOTE = 'Sorted by the stored scan score × confidence';

/** "2026-11-02 13:06 UTC" from an ISO time; '' when missing or unparseable (v1 rows carry no time). */
export function scanTimeLabel(iso: string | null | undefined): string {
  if (!iso) return '';
  const t = new Date(String(iso));
  if (Number.isNaN(t.getTime())) return '';
  return `${t.toISOString().slice(0, 16).replace('T', ' ')} UTC`;
}

/** Text appended after a score: " · scan 2026-11-02 13:06 UTC", or '' when the time is unknown. */
export function scoreScanSuffix(iso: string | null | undefined): string {
  const label = scanTimeLabel(iso);
  return label ? ` · scan ${label}` : '';
}

export const NEAR_CANDIDATE_LABEL = 'Highest-ranked ACCUMULATE names, below the BUY threshold (a ranking, not a forecast)';

export type NearCandidate = { country: string; exchange: string; ticker: string; name: string; score: number | null; confidence: number | null; key: number; investment: GlobalInvestmentDecision };
type TierRowLike = { ticker: string; name?: string | null; investment: GlobalInvestmentDecision };

/** Highest ACCUMULATE names over the given markets, best score × confidence first. Never returns BUY (those are not "near"). */
export function nearestCandidates(markets: { country: string; exchange: string; rows: TierRowLike[] }[], limit = 5): NearCandidate[] {
  const out: NearCandidate[] = [];
  for (const m of markets) {
    for (const r of m.rows || []) {
      if (!r?.investment || r.investment.tier !== 'ACCUMULATE') continue;
      const score = Number.isFinite(Number(r.investment.score)) ? Number(r.investment.score) : null;
      const confidence = Number.isFinite(Number(r.investment.confidence)) ? Number(r.investment.confidence) : null;
      out.push({ country: m.country, exchange: m.exchange, ticker: r.ticker, name: r.name || r.ticker, score, confidence,
        key: score != null && confidence != null ? score * confidence : -Infinity, investment: r.investment });
    }
  }
  return out.sort((a, b) => b.key - a.key || a.ticker.localeCompare(b.ticker)).slice(0, Math.max(1, limit));
}

export const LIVE_ANALYSIS_LABEL = 'Live analysis';
export const LIVE_MAY_DIFFER = 'May differ from the official tier';

// PR D: say where each number on the stock screen comes from (needs the server's `fieldSources`, PR C; silent without it).
type Labelled = { fieldSources?: Record<string, string>; official?: { analyzedAt?: string | null } | null; analyzedAt?: string | null } | null | undefined;

/** " · live" or " · official scan 2026-12-04 21:48 UTC" for a top-level field; '' when the server does not say (older servers). */
export function sourceTag(analysis: Labelled, field: string): string {
  const kind = analysis?.fieldSources?.[field];
  if (kind === 'live') return ' · live';
  if (kind === 'stored') {
    const when = scanTimeLabel(analysis?.official?.analyzedAt ?? analysis?.analyzedAt);
    return when ? ` · official scan ${when}` : ' · official scan';
  }
  return '';
}

export type ScanAgeNotice = { level: 'stale' | 'unknown'; text: string };

/**
 * Warning for a ranked list whose stored scan is old. Uses the newest scan time among the rows (a list is as fresh as its newest row, and
 * mixed ages are all shown per row). A price limit of 7 days is the same one the server applies: past it the stored Evidence gate turns a
 * PASS into BLOCK, and a stored BLOCK stays BLOCK until the next scan. No age at all is "unknown", never "fresh". Returns null when fresh.
 */
export function staleScanNotice(times: ReadonlyArray<string | null | undefined>, now: number = Date.now(), limitDays = 7): ScanAgeNotice | null {
  if (!times.length) return null;
  const ms = times.map((t) => (t ? new Date(String(t)).getTime() : Number.NaN)).filter((t) => Number.isFinite(t));
  if (!ms.length) return { level: 'unknown', text: 'The scan date of this list is not available, so its freshness is unconfirmed.' };
  const newest = Math.max(...ms);
  const ageDays = Math.floor((now - newest) / 86_400_000);
  if (ageDays <= limitDays) return null;
  return { level: 'stale', text: `Stale data: the newest scan in this list is ${scanTimeLabel(new Date(newest).toISOString())} (${ageDays} days old, limit ${limitDays}). Prices and scores are not current; a stored BLOCK stays BLOCK until the next scan.` };
}
