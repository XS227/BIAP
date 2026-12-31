"""Per-decision components for the paper-portfolio snapshots: the six agents and the four assurance modules.

The composite stored with a decision (score, confidence) is a function of the six agents' (vote, confidence) pairs, the Evidence
confidence multiplier and the statement coverage. ``risk`` and ``comparison`` votes are re-ranked inside the exchange at decision
time, so the raw votes saved in a ledger row are NOT the votes that entered the composite; only a batch-level recomputation gives
them. This module records both (raw and as used) next to the composite, so a snapshot can be audited without the ledgers
(``recompute_composite``). Research-only: it imports the engine's pure functions and changes none of them.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, Mapping, Tuple

from global_markets import investment_mode as im

AGENTS = im.AGENTS          # fundamental, risk, forecast (momentum), comparison (relative valuation), quality (earnings quality), liquidity
SCHEMA = 1


def _assurance(result: Mapping[str, Any]) -> dict:
    """Output of the four non-voting modules as stored in the analysis result (None when the module did not run)."""
    ev, di = result.get("evidence"), result.get("distress")
    go, cs = result.get("governance"), result.get("creditScoring")
    credit = None
    if isinstance(cs, dict):
        pv = cs.get("partial_view") if isinstance(cs.get("partial_view"), dict) else {}
        credit = {"model": cs.get("model"), "status": cs.get("status"), "reportOnly": cs.get("report_only"),
                  "strictRatingAvailable": cs.get("strict_rating_available"), "weightCoverage": cs.get("weight_coverage"),
                  "partialAggregateScore": pv.get("aggregate_score"), "partialBandMoodys": pv.get("factor_band_moodys"),
                  "partialBandSP": pv.get("factor_band_sp")}
    return {
        "evidence": dict(ev) if isinstance(ev, dict) else None,
        "governance": dict(go) if isinstance(go, dict) else None,
        "distress": dict(di) if isinstance(di, dict) else None,
        "creditScoring": credit,
    }


def components_from_results(results: Iterable[Mapping[str, Any]], cfg: im.InvestmentConfig | None = None) -> Dict[str, dict]:
    """{candidate key: components} for one exchange's stored analysis results (same input as ``im.decide_ledger``)."""
    cfg = cfg or im.load_config()
    cands, assurance = [], {}
    for result in results:
        cand = im.candidate_from_result(result)
        if cand is None:
            continue
        cands.append(cand)
        assurance[cand.key] = _assurance(result)
    risk = im.relative_risk_votes(cands, cfg)
    comp = im.comparison_votes(cands, cfg)
    out: Dict[str, dict] = {}
    for c in cands:
        final: Dict[str, Tuple[float, float]] = dict(c.signals)
        if c.key in risk:
            final["risk"] = (risk[c.key], final["risk"][1])
        elif "risk" in final:
            final["risk"] = (0.0, 0.0)
        vote, cconf, scope = comp[c.key]
        final["comparison"] = (0.0, 0.0) if vote is None else (vote, cconf)
        agents = {}
        for name in AGENTS:
            raw, used = c.signals.get(name), final.get(name)
            agents[name] = {
                "vote": None if used is None else used[0], "confidence": None if used is None else used[1],
                "hasData": used is not None and im.has_data(used, cfg),
                "rawVote": None if raw is None else raw[0], "rawConfidence": None if raw is None else raw[1],
            }
        out[c.key] = {
            "schema": SCHEMA, "agents": agents, "peerScope": scope,
            "compositeInputs": {"evidenceMultiplier": c.evidence_multiplier, "statementCoverage": c.statement_coverage},
            "assurance": assurance[c.key],
        }
    return out


def recompute_composite(components: Mapping[str, Any], cfg: im.InvestmentConfig | None = None) -> Tuple[float, float]:
    """(score, confidence) from the stored per-agent values and composite inputs alone (the engine's formula)."""
    cfg = cfg or im.load_config()
    signals = {n: (a["vote"], a["confidence"]) for n, a in components["agents"].items()
               if a.get("vote") is not None and a.get("confidence") is not None}
    score, mean_conf, n, _ = im.known_score(signals, cfg)
    inputs = components["compositeInputs"]
    mult = inputs.get("evidenceMultiplier")
    confidence = mean_conf * im._clamp(1.0 if mult is None else mult, 0.0, 1.0)
    if im.low_statement_coverage(inputs.get("statementCoverage")):
        confidence *= im.LOW_COVERAGE_CONFIDENCE_FACTOR
    if n < cfg.min_agents_full_confidence:
        confidence *= n / cfg.min_agents_full_confidence
    return round(score, 6), round(confidence, 6)
