"""Read-time investment-mode view of the analysis ledgers for the API/frontends.

The stored ledger rows keep the conservative engine's ``call`` untouched (old rows and old clients keep working).
When ``DECISION_MODE=investment`` this module ranks each in-scope exchange with ``investment_mode.decide_ledger`` and
returns a display payload (tier, English label, top-2 positive / negative agents, flags, disclaimer) per ticker.
Nothing is written; results are cached per ledger file (mtime + size) so repeated requests are cheap.
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from threading import Lock

from .session_calendar import flag_enabled
from typing import Any, Dict, Optional

from . import decision_logic
from . import investment_mode as im
from .analysis_ledger import AnalysisLedger, ledger_path

TIER_LABEL = {
    "BUY": "BUY",
    "ACCUMULATE": "ACCUMULATE",
    "HOLD": "HOLD",
    "REDUCE": "REDUCE",
    "SELL": "SELL",
    im.NO_REC: "NO RECOMMENDATION",
}
AGENT_LABEL = {
    "fundamental": "Fundamentals",
    "risk": "Market risk",
    "forecast": "Price trend",
    "comparison": "Peer comparison",
    "quality": "Earnings quality",
    "liquidity": "Liquidity",
}
INSUFFICIENT_NOTICE = "Insufficient evidence"
DISCLAIMER = "Relative ranking within this exchange; not personal financial advice"
TIERS = ("BUY", "ACCUMULATE", "HOLD", "REDUCE", "SELL")

_REASON = re.compile(r"^(?P<agent>\w+) \((?P<vote>[+-]?\d+(?:\.\d+)?)\)$")
_CACHE: Dict[tuple, Dict[str, dict]] = {}
_LOCK = Lock()


def enabled(exchange_code: Optional[str] = None, mode: Optional[str] = None) -> bool:
    """Investment mode is on and (when given) ``exchange_code`` (``CC:EXCHANGE``) is inside the research scope."""
    if im.decision_mode(mode) != im.INVESTMENT:
        return False
    return exchange_code is None or im.in_scope(exchange_code)


def _agents(items) -> list[dict]:
    out = []
    for text in items:
        m = _REASON.match(text)
        if m:
            out.append({"agent": m["agent"], "vote": float(m["vote"]), "label": AGENT_LABEL.get(m["agent"], m["agent"])})
    return out


def payload(decision: im.InvestmentDecision) -> dict:
    out = {
        "mode": im.INVESTMENT,
        "tier": decision.call,
        "label": TIER_LABEL.get(decision.call, decision.call),
        "score": decision.score,
        "confidence": decision.confidence,
        "rank": decision.rank,
        "percentile": decision.percentile,
        "positionSizeHint": decision.position_size_hint,
        "positive": _agents(decision.positive_reasons),     # top 2 agents by vote x confidence
        "negative": _agents(decision.negative_reasons),     # top 2 agents by vote x confidence
        "flags": list(decision.flags),
        "peerScope": decision.peer_scope,
        "blockedBy": decision.blocked_by,
        "blockingGate": decision_logic.investment_blocking_gate(              # P1.9: which gate held the call back (None = none)
            decision.call, decision.blocked_by, decision.flags, decision.tier_before_flags, decision.score,
            im.DEFAULT_CONFIG.soft_downgrade_flags),
        "disclaimer": DISCLAIMER,
    }
    if "negative_multifactor_unconfirmed" in decision.flags:
        out["qualifier"] = dict(decision_logic.SELL_UNVERIFIED_QUALIFIER)      # v2: REDUCE instead of SELL, labelled
    if "insufficient_evidence" in decision.flags or decision.blocked_by:
        out["insufficientEvidence"] = True
        out["notice"] = INSUFFICIENT_NOTICE
    return out


def cap_for_evidence(item: Optional[dict], evidence_status: Optional[str], confidence: Optional[float],
                     cfg: Optional[im.InvestmentConfig] = None, *, block_reason: Optional[str] = None) -> Optional[dict]:
    """Fresh-analysis guard: Evidence BLOCK or confidence under the threshold never keeps BUY / ACCUMULATE.

    The ranked tier comes from the stored ledger row, which can be older than the analysis shown next to it (a price
    that has since gone stale turns Evidence into BLOCK). Such a stock is capped at HOLD with the notice
    "Insufficient evidence"; HOLD / REDUCE / SELL and NO_RECOMMENDATION are left alone.
    """
    if item is None:
        return None
    floor = (cfg or im.load_config()).min_tier_confidence
    weak = str(evidence_status or "").upper() == "BLOCK" or (confidence is not None and confidence < floor)
    if not weak or item.get("tier") not in ("BUY", "ACCUMULATE"):
        return item
    flags = list(item.get("flags") or [])
    if "insufficient_evidence" not in flags:
        flags.append("insufficient_evidence")
    code = "EVIDENCE_BLOCK" if str(evidence_status or "").upper() == "BLOCK" else "CONFIDENCE_FLOOR"
    # An Evidence BLOCK is caused by the evidence, not by the confidence value: say which limit was crossed when it is known.
    detail = (f"capped at HOLD: {block_reason}" if code == "EVIDENCE_BLOCK" and block_reason
              else f"capped at HOLD (confidence {confidence}, floor {floor})")
    gate = decision_logic.make_gate(code, detail, **{"from": item["tier"], "to": "HOLD"})
    return {**item, "tier": "HOLD", "label": TIER_LABEL["HOLD"], "tierBeforeEvidenceCap": item["tier"], "blockingGate": gate,
            "positionSizeHint": None, "flags": flags, "insufficientEvidence": True, "notice": INSUFFICIENT_NOTICE}


# Same limits as the evidence gate in agents.py: a price older than 7 days is ``fresh_price`` missing -> BLOCK, fundamentals
# older than 550 days are ``fresh_fundamentals`` missing -> BLOCK.
MAX_PRICE_AGE_DAYS = 7.0
MAX_FUNDAMENTAL_AGE_DAYS = 550.0
_PRICE_AGE = re.compile(r"priceAgeDays=([0-9.]+)")
_FUND_AGE = re.compile(r"fundamentalPeriodAgeDays=([0-9.]+)")


def effective_evidence_status(status: Optional[str], reasoning: Optional[str], analyzed_at: Optional[str],
                              now: Optional[datetime] = None, quote_observed: Optional[str] = None) -> str:
    """Evidence status as of now, from the stored row. A stored BLOCK stays BLOCK until the next scan re-analyses the stock
    (owner decision 2026-11-29: a fresh price never lifts a stored BLOCK). For a stored PASS or WARN, the ages recorded at
    analysis time keep growing, so a price or filing that has since crossed the gate limits turns it into BLOCK (what a
    fresh analysis would say). ``quote_observed`` (date/time of the ledger's latest stage-1 quote) replaces the analysis-time
    price age for that growth, so a price-only refresh keeps a PASS from turning stale without re-analysing."""
    if str(status or "").upper() == "BLOCK":
        return "BLOCK"
    try:
        then = datetime.fromisoformat(str(analyzed_at).replace("Z", "+00:00"))
        then = then if then.tzinfo else then.replace(tzinfo=timezone.utc)
        elapsed = max(0.0, ((now or datetime.now(timezone.utc)) - then).total_seconds() / 86400.0)
    except (TypeError, ValueError):
        return str(status or "PASS").upper()
    text = str(reasoning or "")
    when = now or datetime.now(timezone.utc)
    quote_age = None
    if quote_observed:
        try:
            seen = datetime.fromisoformat(str(quote_observed).replace("Z", "+00:00"))
            seen = seen if seen.tzinfo else seen.replace(tzinfo=timezone.utc)
            quote_age = max(0.0, (when - seen).total_seconds() / 86400.0)
        except ValueError:
            quote_age = None
    for pattern, limit in ((_PRICE_AGE, MAX_PRICE_AGE_DAYS), (_FUND_AGE, MAX_FUNDAMENTAL_AGE_DAYS)):
        found = pattern.search(text)
        if pattern is _PRICE_AGE and quote_age is not None:
            if quote_age > limit:
                return "BLOCK"
            continue
        if found and float(found.group(1)) + elapsed > limit:
            return "BLOCK"
    return str(status or "PASS").upper()


def _age_days(pattern: "re.Pattern", text: str) -> Optional[float]:
    found = pattern.search(text or "")
    return float(found.group(1)) if found else None


def evidence_freshness_view(status: Optional[str], reasoning: Optional[str], analyzed_at: Optional[str],
                            now: Optional[datetime] = None, quote_observed: Optional[str] = None) -> dict:
    """Separate, labelled freshness facts for one STORED scan row (additive display payload; no decision is changed).

    The stored ``freshness_score`` is ``min(price, statements)`` and the statement score is 1.0 for any annual period up to
    450 days old, so it can read 100% while the annual statement is nearly a year old. This view states each component
    on its own: price age, statement (annual) period age, the scan snapshot time, the stored vs the effective Evidence
    status and, when they differ, exactly which limit was crossed since the scan.
    """
    stored = str(status or "PASS").upper()
    effective = effective_evidence_status(status, reasoning, analyzed_at, now, quote_observed)
    when = now or datetime.now(timezone.utc)
    text = str(reasoning or "")

    def parse(value):
        try:
            t = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            return t if t.tzinfo else t.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            return None
    scanned, seen = parse(analyzed_at), parse(quote_observed)
    elapsed = max(0.0, (when - scanned).total_seconds() / 86400.0) if scanned else None
    price_scan, fund_scan = _age_days(_PRICE_AGE, text), _age_days(_FUND_AGE, text)
    price_now = max(0.0, (when - seen).total_seconds() / 86400.0) if seen else (None if price_scan is None or elapsed is None else price_scan + elapsed)
    fund_now = None if fund_scan is None or elapsed is None else fund_scan + elapsed
    crossed = []
    if price_now is not None and price_now > MAX_PRICE_AGE_DAYS:
        crossed.append(f"price is {price_now:.0f} days old (limit {MAX_PRICE_AGE_DAYS:.0f})")
    if fund_now is not None and fund_now > MAX_FUNDAMENTAL_AGE_DAYS:
        crossed.append(f"financial statements are {fund_now:.0f} days old (limit {MAX_FUNDAMENTAL_AGE_DAYS:.0f})")
    if effective == "BLOCK" and stored != "BLOCK":
        reason = "; ".join(crossed) or "stored evidence aged past a gate limit since the scan"
    elif stored == "BLOCK":
        reason = "stored Evidence BLOCK stays until the next scan re-analyses the stock"
    else:
        reason = None
    return {
        "basis": "stored_scan",
        "scanSnapshotAt": str(analyzed_at) if analyzed_at else None,
        "storedEvidenceStatus": stored,
        "effectiveEvidenceStatus": effective,
        "statusChangedSinceScan": effective != stored,
        "blockReason": reason,
        "price": {"ageDaysAtScan": price_scan, "ageDaysNow": None if price_now is None else round(price_now, 1),
                  "limitDays": MAX_PRICE_AGE_DAYS, "quoteObservedAt": str(quote_observed) if quote_observed else None},
        "statements": {"kind": "annual", "periodAgeDaysAtScan": fund_scan,
                       "periodAgeDaysNow": None if fund_now is None else round(fund_now, 1), "limitDays": MAX_FUNDAMENTAL_AGE_DAYS,
                       "fullScoreUntilDays": 450.0},
        "note": ("The stored freshness score is the lower of the price and statement scores; a statement scores 1.0 for any annual "
                 "period up to 450 days old. Read the two ages above, not the single score."),
    }


def analysis_staleness(analyzed_at: Optional[str], quote_observed: Optional[str]) -> Optional[dict]:
    """P2.4 "analysis stale": the price was observed on a later calendar day than the analysis that produced the stored call.

    Label only: tier, score and confidence are untouched. Compared by UTC calendar date, because many quotes carry a date
    without a time; a same-day refresh is therefore never flagged. ``None`` when either side cannot be dated.
    """
    def day(value):
        try:
            then = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except (TypeError, ValueError):
            return None
        return (then.astimezone(timezone.utc) if then.tzinfo else then).date()

    analysed, priced = day(analyzed_at), day(quote_observed)
    if analysed is None or priced is None or priced <= analysed:
        return None
    return {"analysisStale": True, "analysisAsOf": str(analyzed_at), "priceAsOf": str(quote_observed),
            "analysisStaleDays": (priced - analysed).days,
            "analysisStaleNotice": "Price is newer than this analysis; the call below was made on the older price."}


def market_view(country: str, exchange: str) -> Dict[str, dict]:
    """{ticker: display payload} for one exchange ledger; ``{}`` when investment mode is off / out of scope / no ledger."""
    code = f"{country.upper()}:{exchange.upper()}"
    if not enabled(code):
        return {}
    path = ledger_path(country.upper(), exchange.upper())
    try:
        st = path.stat()
    except OSError:
        return {}
    stamp = (str(path), st.st_mtime_ns, st.st_size, im.load_config().__hash__(), int(time.time() // 3600))
    with _LOCK:
        hit = _CACHE.get(stamp)
    if hit is not None:
        return hit
    ledger = AnalysisLedger(country.upper(), exchange.upper())
    try:
        decisions = im.decide_ledger(ledger)
        evidence = ledger.evidence_rows()
        stage1 = ledger.get_meta("stage1_synced_at")       # quotes without their own date (live Euronext / Nordic) are as old as the sync
    finally:
        ledger.close()
    prefix = f"{code}:"
    view = {k[len(prefix):] if k.startswith(prefix) else k: payload(d) for k, d in decisions.items()}
    for ticker, item in view.items():
        analyzed_at, status, why, quote_date = evidence.get(ticker, (None, None, None, None))
        fresh = evidence_freshness_view(status, why, analyzed_at, quote_observed=quote_date or stage1)
        capped = cap_for_evidence(item, fresh["effectiveEvidenceStatus"], item.get("confidence"), block_reason=fresh["blockReason"])
        if capped is not None:
            capped = {**capped, "evidenceView": fresh}
        stale = analysis_staleness(analyzed_at, quote_date) if flag_enabled("BIAP_ANALYSIS_STALE_LABEL") else None       # only a dated stage-1 quote; the sync time is not a trade date
        view[ticker] = {**capped, **stale} if stale else capped
        if analyzed_at and decision_logic.is_v2():
            view[ticker] = {**view[ticker], "analyzedAt": str(analyzed_at)}      # P3 (v2): scan snapshot time of the tier/score
    with _LOCK:
        for old in [k for k in _CACHE if k[0] == stamp[0]]:
            _CACHE.pop(old, None)
        _CACHE[stamp] = view
    return view


def tier_counts(view: Dict[str, dict]) -> Dict[str, int]:
    counts = {t: 0 for t in TIERS}
    counts[im.NO_REC] = 0
    for item in view.values():
        counts[item["tier"]] = counts.get(item["tier"], 0) + 1
    return counts
