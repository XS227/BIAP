// P3 (v2 fix branch): sort-key line, scan-time label and "nearest candidates" for an empty BUY list. Display only: no value or
// decision logic is changed here.
import type { GlobalInvestmentDecision } from './decision-tier';
import type { Lang } from './agent-i18n';

/** One small line above every ranked list (owner decision 2026-11-02). */
const SORT_KEY_NOTE_TEXT: Record<Lang, string> = { en: 'Sorted by the stored scan score × confidence', fa: 'مرتب‌شده بر اساس امتیاز × اطمینانِ ثبت‌شدهٔ اسکن' };
/** One language only, the app's selected one (agent-lang): never English and Persian together. */
export const sortKeyNote = (lang: Lang) => SORT_KEY_NOTE_TEXT[lang];

/** "2026-11-02 13:06 UTC" from an ISO time; '' when missing or unparseable (v1 rows carry no time). */
export function scanTimeLabel(iso: string | null | undefined): string {
  if (!iso) return '';
  const t = new Date(String(iso));
  if (Number.isNaN(t.getTime())) return '';
  return `${t.toISOString().slice(0, 16).replace('T', ' ')} UTC`;
}

/** Text appended after a score: " · scan 2026-11-02 13:06 UTC" (or Persian), or '' when the time is unknown. */
export function scoreScanSuffix(iso: string | null | undefined, lang: Lang = 'en'): string {
  const label = scanTimeLabel(iso);
  return label ? (lang === 'fa' ? ` · اسکن ${label}` : ` · scan ${label}`) : '';
}

const NEAR_CANDIDATE_TEXT: Record<Lang, string> = { en: 'Highest-ranked ACCUMULATE names, below the BUY threshold (a ranking, not a forecast)', fa: 'بالاترین رتبه‌های «انباشت» زیر آستانهٔ خرید (رتبه‌بندی است، نه پیش‌بینی)' };
export const nearCandidateLabel = (lang: Lang) => NEAR_CANDIDATE_TEXT[lang];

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

const LIVE_ANALYSIS_TEXT: Record<Lang, string> = { en: 'Live analysis', fa: 'تحلیل لحظه‌ای' };
const LIVE_MAY_DIFFER_TEXT: Record<Lang, string> = { en: 'May differ from the official tier', fa: 'ممکن است با رده رسمی متفاوت باشد' };
export const liveAnalysisLabel = (lang: Lang) => LIVE_ANALYSIS_TEXT[lang];
export const liveMayDiffer = (lang: Lang) => LIVE_MAY_DIFFER_TEXT[lang];

// PR D: say where each number on the stock screen comes from (needs the server's `fieldSources`, PR C; silent without it).
type Labelled = { fieldSources?: Record<string, string>; official?: { analyzedAt?: string | null } | null; analyzedAt?: string | null } | null | undefined;

/** " · live" / " · official scan 2026-12-04 21:48 UTC" (or Persian) for a top-level field; '' when the server does not say (older servers). */
export function sourceTag(analysis: Labelled, field: string, lang: Lang = 'en'): string {
  const kind = analysis?.fieldSources?.[field];
  if (kind === 'live') return lang === 'fa' ? ' · زنده' : ' · live';
  if (kind === 'stored') {
    const when = scanTimeLabel(analysis?.official?.analyzedAt ?? analysis?.analyzedAt);
    return lang === 'fa' ? (when ? ` · اسکن رسمی ${when}` : ' · اسکن رسمی') : (when ? ` · official scan ${when}` : ' · official scan');
  }
  return '';
}
