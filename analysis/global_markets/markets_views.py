"""Labelled, additive display facts for the live analysis payload (Markets).

Everything here is derived from fields the pipeline already stores; nothing is estimated and nothing changes a vote, score,
tier, threshold or evidence gate. A value that is not in the source stays ``None`` with a stated reason, never a stand-in.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

_SECTOR_SCOPE = "same_sector_scan_median"


def _num(value: Any) -> Optional[float]:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if v == v and abs(v) != float("inf") else None


def comparison_view(company, signals) -> dict:
    """What the Comparison Agent compared against, and whether it abstained.

    ABSTAIN  = no usable peer benchmark: the agent gives no vote (confidence <= 0.25) and the call must not read it as a view.
    NEUTRAL  = a valid sector comparison whose result sits inside the neutral band (vote 0.0 at normal confidence).
    """
    raw = company.raw_provider_fields or {}
    signal = next((s for s in signals if getattr(s, "agent", None) == "comparison"), None)
    pe, median = _num(company.pe), _num(company.sector_pe)
    scope_raw = raw.get("peer_pe_benchmark_scope")
    count = raw.get("peer_pe_benchmark_count")
    exchange_median = _num(raw.get("exchange_pe_median_informational"))
    has_benchmark = median is not None and median > 0 and pe is not None and pe > 0
    if signal is None or (signal.confidence <= 0.25 and signal.vote == 0.0):
        outcome = "ABSTAIN"
    elif signal.vote > 0:
        outcome = "FAVOURABLE"
    elif signal.vote < 0:
        outcome = "UNFAVOURABLE"
    else:
        outcome = "NEUTRAL"
    reasoning = "" if signal is None else str(signal.reasoning)
    metric = "P/E" if has_benchmark and outcome != "ABSTAIN" else ("P/B" if outcome != "ABSTAIN" and "P/B" in reasoning
                                                                     else "P/S" if outcome != "ABSTAIN" and "P/S" in reasoning else None)
    if scope_raw == _SECTOR_SCOPE and has_benchmark:
        scope = "SECTOR"
    elif has_benchmark:
        scope = "BENCHMARK_SCOPE_UNSTATED"
    elif exchange_median is not None:
        scope = "MARKET_WIDE_CONTEXT_ONLY"
    else:
        scope = "NONE"
    discount = None if not has_benchmark else round((median - pe) / median * 100.0, 1)
    return {
        "outcome": outcome,
        "comparedMetric": metric,
        "scope": scope,
        "scopeLabel": {
            "SECTOR": "Same-sector peers in BIAP's daily deep-analysis sample",
            "BENCHMARK_SCOPE_UNSTATED": "A peer benchmark exists but its scope is not recorded",
            "MARKET_WIDE_CONTEXT_ONLY": "Market-wide median shown as context only; it is not a sector comparison and was not used",
            "NONE": "No peer benchmark available",
        }[scope],
        "sector": raw.get("benchmark_sector") or company.sector,
        "sectorSource": raw.get("sector_source"),
        "peerCount": count if isinstance(count, int) and not isinstance(count, bool) else None,
        "ownPe": pe,
        "sectorMedianPe": median if has_benchmark else None,
        "marketWideMedianPe": exchange_median,
        "discountToMedianPct": discount,
        "averagePe": None,
        "averagePeNote": "Only the median is stored by the benchmark; an average is not computed.",
        "peerNames": None,
        "peerNamesNote": "The benchmark stores the peer count, not the peer list.",
        "benchmarkFreshnessFactor": _num(raw.get("peer_benchmark_freshness_factor")),
        "peerScanCacheState": raw.get("peer_scan_cache_state"),
        "agentVote": None if signal is None else signal.vote,
        "agentConfidence": None if signal is None else signal.confidence,
        "agentReasoning": None if signal is None else signal.reasoning,
    }


def dividend_view(company) -> dict:
    """Zero dividends are a fact; a missing yield is unknown. Never show one as the other."""
    y, dps = _num(company.dividend_yield_pct), _num(company.dividend_per_share)
    derived = [d for d in (company.raw_provider_fields or {}).get("derived_metrics", []) if str(d).startswith("dividend_yield_pct=")]
    if y is None and dps is None:
        return {"status": "UNAVAILABLE", "yieldPct": None, "dividendPerShare": None,
                "note": "No dividend figure in the sources; this is not a statement that the company pays no dividend."}
    if (dps is not None and dps == 0.0) or (y is not None and y == 0.0):
        return {"status": "ZERO_REPORTED", "yieldPct": 0.0 if y is None else y, "dividendPerShare": dps,
                "note": "A zero dividend was reported by the source."}
    return {"status": "PAYS", "yieldPct": y, "dividendPerShare": dps,
            "derivedFromDividendPerShare": bool(derived),
            "note": "Derived from annual dividend per share and price." if derived else "Reported by the source."}


def beta_view(company) -> dict:
    b = _num(company.beta)
    if b is None:
        return {"status": "UNAVAILABLE", "value": None,
                "note": "Beta needs an index series and enough price history; none is stored, so none is shown."}
    return {"status": "AVAILABLE", "value": b, "note": "As supplied by the source; the benchmark index is not recorded."}


def _age_days(iso: Optional[str], now: datetime) -> Optional[float]:
    try:
        t = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    t = t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    return round(max(0.0, (now - t).total_seconds() / 86400.0), 1)


def live_freshness_view(company, evidence, fundamental_evidence: Optional[dict], now: Optional[datetime] = None) -> dict:
    """Price, statement and peer freshness stated separately (live analysis; the stored-scan twin is decision_overlay)."""
    now = now or datetime.now(timezone.utc)
    fe = fundamental_evidence if isinstance(fundamental_evidence, dict) else {}
    raw = company.raw_provider_fields or {}
    return {
        "basis": "live_analysis",
        "price": {"observedAt": company.price_observed_at, "ageDays": _age_days(company.price_observed_at, now), "limitDays": 7.0},
        "statements": {"kind": "annual", "periodEnd": company.filing_period_end,
                       "periodAgeDays": fe.get("fundamentalPeriodAgeDays"), "tier": fe.get("freshnessTier"),
                       "label": fe.get("freshness"), "limitDays": 550.0, "fullScoreUntilDays": 450.0},
        "peers": {"freshnessFactor": _num(raw.get("peer_benchmark_freshness_factor")),
                  "scanCacheState": raw.get("peer_scan_cache_state")},
        "evidenceScore": getattr(evidence, "freshness_score", None),
        "evidenceScoreNote": "Evidence freshness score = the lower of the price and statement scores; a statement scores 1.0 for any annual period up to 450 days old.",
    }


_CACHE_TOKENS = ("-cached", "_cached", "cached-", "cached_", "-cache", "_cache", " cache")


def _underlying(provider: str) -> str:
    """Provider name with any cache marker removed: a cached copy and its origin are one underlying source."""
    text = (provider or "").lower()
    for token in _CACHE_TOKENS:
        text = text.replace(token, "")
    return text.strip(" -_") or (provider or "").lower()


def evidence_sources_view(company) -> dict:
    """One row per distinct source record (exact duplicates folded, with a count) and an honest independent-source count.

    A cached copy is shown, but it is never counted as independent evidence: it shares its origin with the live record, or stands for
    one origin only. Links, periods, retrieval dates and quality are passed through as stored; none is invented.
    """
    rows: dict[tuple, dict] = {}
    for s in company.sources or []:
        provider = getattr(s, "provider", None) or ""
        stype = getattr(s, "source_type", None) or ""
        key = (provider, stype, getattr(s, "source_id", None), getattr(s, "source_url", None), getattr(s, "period_end", None))
        if key in rows:
            rows[key]["duplicates"] += 1
            continue
        blob = " ".join(str(x or "").lower() for x in (provider, stype))
        rows[key] = {
            "provider": provider, "sourceType": stype, "sourceId": getattr(s, "source_id", None), "sourceUrl": getattr(s, "source_url", None),
            "periodEnd": getattr(s, "period_end", None), "retrievedAt": getattr(s, "observed_at", None),
            "quality": getattr(s, "quality", None), "provenance": getattr(s, "provenance_status", "unknown"),
            "auditStatus": getattr(s, "audit_status", "unknown"), "notes": getattr(s, "notes", None),
            "isCachedCopy": "cache" in blob, "derived": "derived" in blob, "duplicates": 0,
            "_origin": (_underlying(provider), stype.lower().replace("cached", "").strip(" -_")),
        }
    origins: dict[tuple, int] = {}
    for r in rows.values():
        if not r["derived"]:
            origins[r["_origin"]] = origins.get(r["_origin"], 0) + 1
    out = []
    for r in rows.values():
        origin = r.pop("_origin")
        r["independent"] = (not r["isCachedCopy"]) and not r["derived"]
        r["sharesOriginWith"] = origins.get(origin, 1) - 1 if not r["derived"] else 0
        out.append(r)
    independent_origins = {(_underlying(r["provider"]), r["sourceType"].lower()) for r in out if r["independent"]}
    cached_only = {(_underlying(r["provider"]), r["sourceType"].lower()) for r in out if r["isCachedCopy"]} - independent_origins
    return {
        "rows": out,
        "recordCount": sum(r["duplicates"] + 1 for r in out),
        "distinctCount": len(out),
        "independentCount": len(independent_origins),
        "cachedOnlyOrigins": len(cached_only),
        "note": ("Exact duplicate records are folded. A cached copy is listed but never counted as independent evidence; "
                 "derived metrics are listed with their formula notes and are not evidence of the underlying figure."),
    }


def decision_breakdown(signals) -> dict:
    """The arithmetic behind the stock's score: each agent's vote, confidence-weight share and contribution, who was left out and why.

    Mirrors ``decision_logic.weighted_score_v2`` (or the v1 formula when v2 is off) and is checked against it in the tests; it never
    changes a number. Agent weights are not fixed: an agent's weight is its confidence share among the agents with usable data.
    """
    from . import decision_logic as dl
    v2 = dl.is_v2()
    floor = dl.DATA_MIN_CONFIDENCE if v2 else None
    rows, total = [], 0.0
    for s in signals:
        conf = max(0.0, min(1.0, float(s.confidence)))
        vote = max(-1.0, min(1.0, float(s.vote)))
        counted = (conf >= floor) if v2 else True
        rows.append({"agent": s.agent, "vote": round(vote, 4), "confidence": round(conf, 4), "counted": counted, "_c": conf, "_v": vote})
        if counted:
            total += conf
    score = sum(r["_v"] * r["_c"] for r in rows if r["counted"]) / total if total > 0 else 0.0
    active = [r for r in rows if r["counted"]]
    mean_conf = (total / len(active)) if active else 0.0
    scaled = bool(v2 and active and len(active) < dl.MIN_AGENTS_FULL_CONFIDENCE)
    if scaled:
        mean_conf *= len(active) / dl.MIN_AGENTS_FULL_CONFIDENCE
    out_rows = []
    for r in rows:
        share = (r["_c"] / total) if r["counted"] and total > 0 else 0.0
        out_rows.append({"agent": r["agent"], "vote": r["vote"], "confidence": r["confidence"], "counted": r["counted"],
                         "weightShare": round(share, 4), "contribution": round(r["_v"] * share, 4),
                         "excludedBecause": None if r["counted"] else f"confidence {r['confidence']:.2f} is below {floor:.2f}: no usable data, carries no weight"})
    return {
        "logic": "v2" if v2 else "v1",
        "scoreFormula": ("score = sum(vote x confidence) / sum(confidence) over the agents with confidence >= "
                         f"{floor:.2f}" if v2 else "score = sum(vote x confidence) / sum(confidence) over all agents"),
        "confidenceFormula": ("decision confidence = mean confidence of the counted agents" + (f", scaled by counted/{dl.MIN_AGENTS_FULL_CONFIDENCE} when fewer than {dl.MIN_AGENTS_FULL_CONFIDENCE} agents have data"
                              if v2 else "; abstaining agents are not removed in v1")),
        "agents": out_rows,
        "score": round(score, 6),
        "decisionConfidence": round(mean_conf if v2 else (total / max(1, len(rows))), 6),
        "countedAgents": len(active),
        "abstainingAgents": [r["agent"] for r in rows if not r["counted"]],
        "confidenceScaledForFewAgents": scaled,
        "constants": ({"dataMinConfidence": dl.DATA_MIN_CONFIDENCE, "minAgentsFullConfidence": dl.MIN_AGENTS_FULL_CONFIDENCE,
                       "buyPoolMinConfidence": dl.BUY_POOL_MIN_CONFIDENCE_V2, "buyMinScore": dl.BUY_MIN_SCORE_V2,
                       "accumulateMinScore": dl.ACCUMULATE_MIN_SCORE_V2} if v2 else {}),
        "tierNote": "BUY / ACCUMULATE are rank-based inside the pool of Evidence-PASS stocks (see the investment block for rank and gates); these constants are the floors, not a price target.",
    }


def peer_table_view(company, table: Optional[dict], *, max_shown: int = 25) -> dict:
    """P/E peers with names, sample size, median and arithmetic mean, from the stored same-exchange scan sample; nothing is invented.

    ``table`` is ``service._peer_table``: the entries that the benchmark itself used, so the median here equals the benchmark median.
    The cohort is the deep-analysed sample of the daily scan, not every listed company, and the mean is shown next to the median only
    because a mean follows outliers (the median is the figure the decision uses).
    """
    table = table or {}
    entries = table.get("entries") or []
    base = {"metric": "P/E", "cohort": "deep-analysed sample of the stored scan of this exchange (not every listed company)",
            "scanCacheState": table.get("state")}
    own = getattr(company, "pe", None)
    if not entries:
        reason = {"scan_cache_missing": "no stored scan of this exchange", "scan_cache_stale": "the stored scan is older than 24 hours",
                  "scan_cache_invalid": "the stored scan failed its validity check"}.get(table.get("state") or "", "fewer than 3 same-sector or 5 same-exchange peers with a valid P/E")
        return {**base, "status": "UNAVAILABLE", "sampleSize": 0, "peers": [], "median": None, "mean": None, "companyValue": own,
                "note": f"Peer table not shown: {reason}. Nothing is estimated."}
    values = sorted(e["value"] for e in entries)
    n = len(values)
    median = values[n // 2] if n % 2 else (values[n // 2 - 1] + values[n // 2]) / 2
    mean = sum(values) / n
    ordered = sorted(entries, key=lambda e: (e["name"] or e["ticker"]).casefold())
    scope = table.get("scope")
    return {**base, "status": "AVAILABLE", "scope": scope, "sector": table.get("sectorLabel"), "sampleSize": n,
            "median": round(median, 4), "mean": round(mean, 4), "companyValue": own,
            "peers": [{"ticker": e["ticker"], "name": e["name"], "pe": round(e["value"], 4)} for e in ordered[:max_shown]],
            "omittedPeers": max(0, n - max_shown),
            "note": ("Same-sector peers." if scope == "same_sector_scan_median" else
                     "Same-exchange peers of all sectors: context only, not a sector P/E.")
                    + " The decision uses the median; the mean follows outliers. P/E values above 500 or at or below 0 are excluded."}


def attach_peer_table(comparison: dict, peer: dict) -> dict:
    """Fill the comparison's average and peer names from the peer table when it is available; otherwise leave the labelled gaps."""
    if not isinstance(comparison, dict) or not isinstance(peer, dict) or peer.get("status") != "AVAILABLE":
        return comparison
    names = [p["name"] or p["ticker"] for p in peer["peers"]]
    return {**comparison, "averagePe": peer["mean"],
            "averagePeNote": "Arithmetic mean of the peer P/E values in the peer table; the decision uses the median.",
            "peerNames": names, "peerNamesNote": (f"{len(names)} of {peer['sampleSize']} peers shown." if peer["omittedPeers"] else f"All {peer['sampleSize']} peers shown.")}


def metrics_audit_view(company) -> dict:
    """Each valuation / return ratio with its formula, the inputs actually used, the period, and why it is missing when it is.

    Values are the ones the analysis already holds (``company``); nothing is recomputed from other sources here. ROA and ROE use
    period-end balances (not averages) and the filer's net income, which can exclude minority interests; that is stated, not hidden.
    """
    raw = company.raw_provider_fields or {}
    derived = [str(d) for d in (raw.get("derived_metrics") or [])]
    ccy, reporting = company.currency, getattr(company, "reporting_currency", None) or company.currency
    period = company.filing_period_end

    def has(prefix):
        return any(d.startswith(prefix) for d in derived)

    def withheld(prefix):
        return next((d.split(":", 1)[1] for d in derived if d.startswith(prefix + ":")), None)

    def row(key, label, value, formula, inputs, *, basis, missing, caveat=None):
        shown = value if value is not None else None
        return {"key": key, "label": label, "value": None if shown is None else round(float(shown), 4), "formula": formula,
                "inputs": {k: v for k, v in inputs.items()}, "basis": basis, "periodEnd": period,
                "status": "AVAILABLE" if shown is not None else "UNAVAILABLE",
                "reason": None if shown is not None else missing, "caveat": caveat}

    def ratio_pct(n, d):
        return None if n is None or d in (None, 0) else float(n) / float(d) * 100.0

    fcf_missing = ("operating cash flow" if company.operating_cash_flow is None else "capital expenditure of the same period")
    rows = [
        row("eps", "EPS", company.eps, "reported diluted/basic EPS, or net income / weighted-average shares of the same period",
            {"net_income": company.net_income, "shares_outstanding": company.shares_outstanding}, basis="reported or derived", missing="no reported EPS and no same-period net income and share count"),
        row("pe", "P/E", company.pe, "price / EPS (EPS must be positive and in the listing currency)",
            {"price": company.price, "eps": company.eps, "price_currency": ccy, "reporting_currency": reporting},
            basis="derived" if has("pe=") else "provider", missing="EPS missing, zero or negative, or the reporting currency differs from the listing currency"),
        row("pb", "P/B", company.pb, "price / book value per share, or market cap / total equity",
            {"price": company.price, "book_value_per_share": company.book_value_per_share, "total_equity": company.total_equity},
            basis="derived" if has("pb=") else "provider", missing="book value per share and total equity not both usable"),
        row("ev_ebitda", "EV/EBITDA", company.ev_ebitda, "(market cap + total debt - cash) / EBITDA; EBITDA = operating income + D&A of the same period, positive only",
            {"market_cap": company.market_cap, "total_debt": company.total_debt, "cash": company.cash_and_equivalents, "ebitda": company.ebitda},
            basis="derived" if has("ev_ebitda=") else "provider",
            missing=withheld("ev_ebitda_withheld") and f"withheld: {withheld('ev_ebitda_withheld')}" or "EBITDA missing or not positive, or an enterprise-value input is missing",
            caveat="When EBITDA cannot be built from reported operating income and D&A it is not estimated."),
        row("roe", "ROE %", ratio_pct(company.net_income, company.total_equity), "net income / total equity x 100 (period-end equity, not an average)",
            {"net_income": company.net_income, "total_equity": company.total_equity}, basis="derived", missing="net income or total equity missing, or equity is zero",
            caveat="Net income as filed (may exclude minority interests) over total equity at the period end."),
        row("roa", "ROA %", ratio_pct(company.net_income, company.total_assets), "net income / total assets x 100 (period-end assets, not an average)",
            {"net_income": company.net_income, "total_assets": company.total_assets}, basis="derived", missing="net income or total assets missing"),
        row("fcf", "Free cash flow", company.free_cash_flow, "operating cash flow - capital expenditure, same fiscal period only",
            {"operating_cash_flow": company.operating_cash_flow}, basis="derived from filing", missing=f"{fcf_missing} not verified",
            caveat="Never estimated from other periods."),
    ]
    return {"currency": reporting, "periodEnd": period, "metrics": rows,
            "note": "Every value comes from the stored filing facts and the listed price; a missing input leaves the ratio unavailable."}


def price_history_view(company, now: Optional[datetime] = None, *, max_points: int = 260, read=None) -> dict:
    """Stored daily closes for the price chart: the points as saved, their source and last date, and what was checked.

    Only the durable history store is read (no request is made). Points are never interpolated, extended to today or averaged;
    a stale history says so. The close is the raw close in the listing currency (the store already applies the pence-to-pound scale);
    dividend/split adjustment is not applied to the plotted line.
    """
    from . import history_store as hs
    read = read or hs.read_json
    now = now or datetime.now(timezone.utc)
    base = hs.history_path(company, "x").parent
    best = None
    try:
        files = sorted(base.glob("*.json")) if base.is_dir() else []
    except OSError:
        files = []
    for path in files:
        data = read(path, default={})
        pts = [p for p in (data.get("points") or []) if isinstance(p, dict)] if isinstance(data, dict) else []
        clean = {}
        for p in pts:
            d, c = str(p.get("date") or "")[:10], p.get("close")
            if len(d) == 10 and isinstance(c, (int, float)) and not isinstance(c, bool) and c > 0:
                clean[d] = {"date": d, "close": float(c), **({"volume": float(p["volume"])} if isinstance(p.get("volume"), (int, float)) and p["volume"] >= 0 else {})}
        if clean:
            ordered = [clean[k] for k in sorted(clean)]
            key = (ordered[-1]["date"], len(ordered))
            if best is None or key > best[0]:
                best = (key, ordered, data)
    if best is None:
        return {"status": "UNAVAILABLE", "points": [], "note": "No stored daily price history for this stock. Nothing is estimated."}
    _, ordered, data = best
    shown = ordered[-max_points:]
    last = datetime.strptime(shown[-1]["date"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
    age = max(0.0, (now - last).total_seconds() / 86400.0)
    gaps = 0
    for a, b in zip(shown, shown[1:]):
        if (datetime.strptime(b["date"], "%Y-%m-%d") - datetime.strptime(a["date"], "%Y-%m-%d")).days > 10:
            gaps += 1
    quote = getattr(company, "price", None)
    quote_date = str(getattr(company, "price_observed_at", "") or "")[:10]
    vs_quote = None
    if quote and quote_date == shown[-1]["date"]:
        vs_quote = round((float(quote) / shown[-1]["close"] - 1.0) * 100.0, 2)
    meta = data.get("metadata") or {}
    return {"status": "AVAILABLE", "points": shown, "pointCount": len(shown), "storedPointCount": len(ordered),
            "firstDate": shown[0]["date"], "lastDate": shown[-1]["date"], "lastAgeDays": round(age, 1), "stale": age > 7.0,
            "currency": (data.get("identity") or {}).get("currency") or company.currency, "source": data.get("provider"),
            "sourceNote": "Yahoo public chart data (unofficial public endpoint, not audited); the same history the Risk agent reads." if "yahoo" in str(data.get("provider") or "") else "Provider history as stored.",
            "adjustment": "Plotted line is the raw close; dividend and split adjustment is not applied.",
            "gapsOver10Days": gaps, "lastCloseVsQuotePct": vs_quote, "storedAt": data.get("updatedAt"),
            "note": (f"Stored history ends {shown[-1]['date']}, {round(age)} days ago; the chart is not extended to today." if age > 7.0 else "Stored daily closes, shown as saved.")
                    + (f" {gaps} gap(s) longer than 10 days are left as gaps." if gaps else "")}


def governance_view(governance) -> dict:
    """What Agent 8 decides, with which thresholds, how it relates to the investment ranking, and what it did for this stock.

    The thresholds and rules mirror ``governance.decision_governance_agent`` (checked against its constants in the tests); this only
    explains them and quotes the stock's own result, it changes nothing.
    """
    from . import governance as g
    g_dict = governance if isinstance(governance, dict) else {}
    result = {k: g_dict.get(k) for k in ("action", "final_call", "accepted", "escalated", "abstained", "hard_blocks", "review_reasons", "reasoning")}
    return {
        "role": "Agent 8 is the final control of the conservative rule: it accepts, sends to human review, or abstains on the call that Agents 1-7, the Evidence gate and Agent 9 proposed. It never creates or reverses a direction.",
        "relationToInvestmentRanking": (
            "The investment ranking (BUY / ACCUMULATE / HOLD / REDUCE / SELL) is a separate engine: it ranks stocks inside one exchange. "
            "Agent 8's accept / review / abstain applies to the conservative call only. Both engines respect the same Evidence BLOCK and the Agent 9 safety gate on positive calls."),
        "withoutInvestmentRanking": "Investment ranking is not shown for this exchange, so Agent 8's result is the final call.",
        "thresholds": {"acceptAtOrAbove": 0.55, "humanReviewFrom": 0.35, "abstainBelow": 0.35, "confidenceUsed": "overall calibrated confidence"},
        "hardBlocks": ["Evidence gate BLOCK (missing or stale price or statements)", "Agent 9 distress safety gate on a new BUY candidate"],
        "reviewTriggers": ["Evidence gate WARN", "high-confidence disagreement between agents of the same dimension", "elevated independent distress risk (with a disagreement or WARN)",
                           f"BUY candidates only: distress not LOW_RISK, sector peer group smaller than {g.MIN_BUY_PEER_GROUP}, or no positive agent besides Comparison"],
        "result": result,
    }
