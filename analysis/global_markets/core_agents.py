"""Market-agnostic BIAP core agents for the Global normalized schema.

These retain the roles of the Iran agents (fundamental, risk, forecast and
comparison) without calling exchange/provider code directly. Provider adapters
are the only layer allowed to know where data came from.

Risk ratios are deliberately sector-aware: leverage/debt-to-cash-flow heuristics
that make sense for ordinary operating companies are not applied to banks,
insurers or diversified financial firms where balance-sheet structure is part of
the business model.
"""

from __future__ import annotations

from typing import Optional

from . import decision_logic
from .financial_signals import financial_fundamental_vote, financial_metrics
from .models import AgentSignal, GlobalCompany, taxonomy_financial_institution


def _bounded(value: float) -> float:
    return max(-1.0, min(1.0, value))


def _is_financial(company: GlobalCompany) -> bool:
    if taxonomy_financial_institution(company):
        return True
    text = " ".join(filter(None, (company.sector, company.industry))).lower()
    tokens = (
        "bank", "banking", "insurance", "financial", "capital markets",
        "broker", "asset management", "credit services", "mortgage",
    )
    return any(token in text for token in tokens)


def fundamental_agent(company: GlobalCompany) -> AgentSignal:
    vote = 0.0
    reasons: list[str] = []
    signals = 0

    if company.revenue_yoy_pct is not None:
        signals += 1
        growth = company.revenue_yoy_pct
        if growth > 10:
            vote += 0.4
            reasons.append(f"revenue +{growth:.1f}% YoY")
        elif growth < 0:
            vote -= 0.3
            reasons.append(f"revenue {growth:.1f}% YoY")
        else:
            reasons.append(f"revenue +{growth:.1f}% YoY")

    if company.net_margin_pct is not None:
        signals += 1
        margin = company.net_margin_pct
        previous = company.net_margin_prev_pct
        if margin < 0:
            vote -= 0.4
            reasons.append(f"net margin negative ({margin:.1f}%)")
        if previous is not None:
            delta = margin - previous
            if delta > 0:
                vote += 0.2
                reasons.append(f"margin improving ({delta:+.1f}pp)")
            elif delta < 0:
                vote -= 0.2
                reasons.append(f"margin declining ({delta:+.1f}pp)")

    if company.operating_cash_flow is not None and not _is_financial(company):
        signals += 1
        if company.operating_cash_flow < 0:
            vote -= 0.25
            reasons.append("negative operating cash flow")
        else:
            vote += 0.1
            reasons.append("positive operating cash flow")

    if company.free_cash_flow is not None and not _is_financial(company):
        signals += 1
        if company.free_cash_flow < 0:
            vote -= 0.15
            reasons.append("negative free cash flow")
        else:
            vote += 0.05
            reasons.append("positive free cash flow")

    if company.audit_opinion:
        signals += 1
        if company.audit_opinion.lower() in {"unqualified", "clean"}:
            reasons.append("audit opinion clean/unqualified")
        else:
            vote -= 0.45
            reasons.append(f"audit opinion: {company.audit_opinion}")

    if company.restatement_flag is True:
        signals += 1
        vote -= 0.25
        reasons.append("financial statements include a restatement flag")

    # Financial-sector evidence (ROE/ROA/equity-to-assets) only for issuers with
    # an authoritative financial classification and current official figures.
    # Counts as at most one evidence unit; non-financial issuers are untouched.
    fin_vote, fin_reasons, fin_signals = financial_fundamental_vote(company)
    if fin_signals:
        signals += fin_signals
        vote += fin_vote
        reasons.extend(fin_reasons)

    confidence = min(0.82, 0.23 + 0.12 * signals) if signals else 0.0
    return AgentSignal(
        agent="fundamental",
        vote=_bounded(vote),
        confidence=confidence,
        reasoning="; ".join(reasons) or "verified fundamental evidence unavailable",
    )


def risk_agent(company: GlobalCompany) -> AgentSignal:
    vote = 0.0
    reasons: list[str] = []
    signals = 0
    financial = _is_financial(company)

    if company.max_drawdown_pct is not None:
        signals += 1
        drawdown = abs(company.max_drawdown_pct)
        if drawdown >= 40:
            vote -= 0.35
        elif drawdown >= 25:
            vote -= 0.2
        else:
            vote += 0.05
        reasons.append(f"max drawdown {company.max_drawdown_pct:.1f}%")

    if company.volatility_annualized_pct is not None:
        signals += 1
        volatility = company.volatility_annualized_pct
        if volatility >= 60:
            vote -= 0.35
        elif volatility >= 40:
            vote -= 0.2
        elif volatility < 25:
            vote += 0.1
        reasons.append(f"annualized volatility {volatility:.1f}%")

    if not financial and company.total_liabilities is not None and company.total_equity not in (None, 0):
        signals += 1
        leverage = company.total_liabilities / abs(company.total_equity)
        if leverage > 3:
            vote -= 0.3
        elif leverage > 2:
            vote -= 0.15
        reasons.append(f"liabilities/equity {leverage:.2f}x")

    if not financial and company.total_debt is not None and company.operating_cash_flow not in (None, 0):
        signals += 1
        debt_to_ocf = company.total_debt / abs(company.operating_cash_flow)
        if debt_to_ocf > 6:
            vote -= 0.25
        elif debt_to_ocf < 2:
            vote += 0.05
        reasons.append(f"debt/operating cash flow {debt_to_ocf:.2f}x")

    if not financial and company.current_assets is not None and company.current_liabilities not in (None, 0):
        signals += 1
        current_ratio = company.current_assets / company.current_liabilities
        if current_ratio < 0.8:
            vote -= 0.2
        elif current_ratio >= 1.5:
            vote += 0.05
        reasons.append(f"current ratio {current_ratio:.2f}x")

    if financial and any(value is not None for value in (company.total_liabilities, company.total_debt, company.operating_cash_flow)):
        reasons.append("generic leverage/cash-flow penalties suppressed for financial-sector issuer")

    if company.audit_opinion and company.audit_opinion.lower() not in {"unqualified", "clean"}:
        signals += 1
        vote -= 0.35
        reasons.append(f"audit risk: {company.audit_opinion}")

    if company.restatement_flag is True:
        signals += 1
        vote -= 0.25
        reasons.append("restatement risk")

    if company.material_event_flags:
        signals += 1
        reasons.append(f"{len(company.material_event_flags)} material-event flag(s) require review")
        vote -= min(0.25, 0.05 * len(company.material_event_flags))

    confidence = min(0.82, 0.28 + 0.10 * signals) if signals else 0.0
    if financial and signals < 3:
        confidence = min(confidence, 0.50)
    return AgentSignal(
        agent="risk",
        vote=_bounded(vote),
        confidence=confidence,
        reasoning="; ".join(reasons) or "verified risk metrics unavailable",
    )


def forecast_agent(company: GlobalCompany) -> AgentSignal:
    vote = 0.0
    reasons: list[str] = []
    signals = 0

    if company.avg_volume_30d not in (None, 0) and company.volume_today is not None:
        signals += 1
        ratio = company.volume_today / company.avg_volume_30d
        if ratio >= 2:
            vote += 0.2
        reasons.append(f"volume {ratio:.1f}x 30d average")

    pairs = (
        (company.return_1m_pct, "1m"),
        (company.return_3m_pct, "3m"),
        (company.return_6m_pct, "6m"),
    )
    momentum_values = [(value, label) for value, label in pairs if value is not None]
    if momentum_values:
        signals += 1
        positives = sum(value > 0 for value, _ in momentum_values)
        negatives = sum(value < 0 for value, _ in momentum_values)
        if positives == len(momentum_values):
            vote += 0.3
        elif negatives == len(momentum_values):
            vote -= 0.3
        reasons.append(
            "returns " + ", ".join(f"{label}={value:+.1f}%" for value, label in momentum_values)
        )

    high = company.price_52w_high
    low = company.price_52w_low
    price = company.price
    if high is not None and low is not None and price is not None and high > low:
        signals += 1
        position = max(0.0, min(1.0, (price - low) / (high - low)))
        if position < 0.30:
            vote += 0.1
        elif position > 0.90:
            vote -= 0.1
        reasons.append(f"52w range position {position:.0%}")

    confidence = min(0.75, 0.3 + 0.13 * signals) if signals else 0.0
    return AgentSignal(
        agent="forecast",
        vote=_bounded(vote),
        confidence=confidence,
        reasoning="; ".join(reasons) or "verified market history unavailable",
    )


def _cohort_note(company: GlobalCompany) -> str:
    raw = company.raw_provider_fields or {}
    if raw.get("peer_pe_benchmark_scope") != "same_sector_scan_median":
        return ""
    return (
        f"; cohort: {raw.get('peer_pe_benchmark_count')} same-sector ({raw.get('benchmark_sector') or company.sector}) "
        f"deep-analyzed peers, sector source {raw.get('sector_source') or 'scan cache'}, "
        "median of daily scan sample"
    )


def _financial_pb_signal(company: GlobalCompany) -> Optional[AgentSignal]:
    """P/B vs a verified same-sector benchmark, financial issuers only.

    Used only when the P/E comparison cannot be made. Confidence is 0.0, exactly what the
    comparison agent returned before this fallback existed: decision confidence is the mean of
    every signal's confidence, so any positive value here would lift it (and could carry a
    REVIEW decision over the 0.55 governance threshold). The vote and reasoning stay visible,
    but with zero weight in the aggregate; the benchmark is derived, not filing evidence.
    """
    data = financial_metrics(company)
    block = data.get("pbRelative") if data and data.get("applicable") else None
    if not block:
        return None
    rel = block["relativePct"]
    vote = 0.0
    if rel <= -30:
        vote = 0.4
    elif rel <= -15:
        vote = 0.25
    elif rel >= 30:
        vote = -0.3
    elif rel >= 15:
        vote = -0.15
    return AgentSignal(
        agent="comparison",
        vote=vote,
        confidence=0.0,
        reasoning=(
            f"P/B {block['pb']:.2f} vs same-sector median {block['sectorMedianPb']:.2f} "
            f"({rel:+.0f}%, {block['peerCount']} peers; derived scan benchmark, not filing evidence; "
            "information only, zero weight in the decision)"
        ),
    )


def _peer_unavailable_reason(raw: dict) -> Optional[str]:
    """v2: say why there is no peer benchmark; "fewer than 3 same-sector peers" is only printed when that is the cause."""
    state = raw.get("peer_scan_cache_state")
    if state in (None, "ok"):
        return None
    fresh = raw.get("peer_benchmark_freshness") or {}
    detail = fresh.get("reason") or ((fresh.get("dimensions") or {}).get("filing") or {}).get("reason")
    text = {"scan_cache_missing": "no peer scan available", "scan_cache_invalid": "peer scan unreadable"}.get(
        state, "peer benchmark not trusted (stale or unvalidated)")
    return f"{text}{': ' + str(detail) if detail else ''}"


def _loss_maker_ps_signal(company: GlobalCompany) -> Optional[AgentSignal]:
    """P/S vs a same-sector median as a labelled SUBSTITUTE for a loss-making issuer without a valid P/E.

    Neutral vote (a low multiple on a loss-maker is not a buy signal) and confidence 0.0: information only, zero weight in the decision.
    """
    block = (company.raw_provider_fields or {}).get("peer_ps_benchmark")
    if not isinstance(block, dict) or not block.get("value"):
        return None
    rel = (float(block["ps"]) / float(block["value"]) - 1.0) * 100.0
    return AgentSignal(
        agent="comparison", vote=0.0, confidence=0.0,
        reasoning=(f"P/S {float(block['ps']):.2f} vs same-sector median {float(block['value']):.2f} ({rel:+.0f}%, {block['count']} peers); "
                   "substitute for a loss-making issuer: no valid positive P/E; derived scan benchmark, not filing evidence; "
                   "information only, zero weight in the decision"),
    )


def comparison_agent(company: GlobalCompany) -> AgentSignal:
    pe = company.pe
    sector_pe = company.sector_pe
    pb_signal = _financial_pb_signal(company)
    if pe is None or pe <= 0:
        if pb_signal is not None:
            return pb_signal
        ps_signal = _loss_maker_ps_signal(company)
        if ps_signal is not None:
            return ps_signal
        return AgentSignal("comparison", 0.0, 0.0, "valid positive P/E unavailable")
    if sector_pe is None or sector_pe <= 0:
        if pb_signal is not None:
            return pb_signal
        raw = company.raw_provider_fields or {}
        why = (
            "no sector classification from an authoritative source"
            if not company.sector
            else "fewer than 3 same-sector peers with a valid P/E"
        )
        if decision_logic.is_v2() and company.sector:
            why = _peer_unavailable_reason(raw) or why
        note = " (exchange-wide median shown as context only, not used)" if raw.get("exchange_pe_median_informational") else ""
        return AgentSignal("comparison", 0.0, 0.25, f"P/E {pe:.2f}; sector peer P/E unavailable: {why}; abstaining{note}")

    discount_pct = (sector_pe - pe) / sector_pe * 100.0
    vote = 0.0
    if decision_logic.is_v2():
        vote = decision_logic.comparison_vote_v2(discount_pct)
    elif discount_pct >= 30:
        vote = 0.6
    elif discount_pct >= 15:
        vote = 0.35
    elif discount_pct <= -30:
        vote = -0.5
    elif discount_pct <= -15:
        vote = -0.3

    relationship = "discount" if discount_pct >= 0 else "premium"
    confidence = 0.65
    discount_note = ""
    factor = (company.raw_provider_fields or {}).get("peer_benchmark_freshness_factor") if decision_logic.is_v2() else None
    if isinstance(factor, (int, float)) and not isinstance(factor, bool) and 0.0 < factor < 1.0:
        confidence = 0.65 * float(factor)
        discount_note = f" (peer reports not yet confirmed current: confidence x{factor:.2f})"
    return AgentSignal(
        agent="comparison",
        vote=vote,
        confidence=confidence,
        reasoning=(
            f"P/E {pe:.2f} vs peer/sector {sector_pe:.2f} ({abs(discount_pct):.0f}% {relationship})"
            + _cohort_note(company)
            + discount_note
        ),
    )


def run_core_agents(company: GlobalCompany) -> tuple[AgentSignal, ...]:
    return (
        fundamental_agent(company),
        risk_agent(company),
        forecast_agent(company),
        comparison_agent(company),
    )
