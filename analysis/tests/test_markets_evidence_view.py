"""Stored-scan evidence view: separate freshness facts, and an Evidence BLOCK that names the limit it crossed.

Fixture mirrors the AMZN stored scan seen on 2026-12-29 (price 0.9 d old at the 2026-12-16 scan, annual period 350 d old, stored PASS,
freshness 1.00, quote dated 2026-12-16). It is a regression fixture, not a data claim about the company.
"""
from datetime import datetime, timezone

from global_markets import decision_overlay as ov

WHY = ("coverage=94%; freshness=1.00; sourceQuality=0.91; provenance=independently_verified; auditStatus=unknown; "
       "priceAgeDays=0.9; fundamentalPeriodAgeDays=350.0; officialFundamentals=OFFICIAL_CURRENT")
SCAN = "2026-12-16T21:49:07+00:00"
NOW = datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc)


def test_stored_pass_with_old_quote_is_effective_block_and_says_why():
    v = ov.evidence_freshness_view("PASS", WHY, SCAN, now=NOW, quote_observed="2026-12-16")
    assert v["basis"] == "stored_scan"
    assert v["storedEvidenceStatus"] == "PASS" and v["effectiveEvidenceStatus"] == "BLOCK"
    assert v["statusChangedSinceScan"] is True
    assert "price is 14 days old (limit 7)" in v["blockReason"]
    assert "financial statements" not in v["blockReason"]          # 350 + 13 days is inside the 550-day limit
    assert v["price"]["ageDaysNow"] == 13.5
    assert v["statements"]["kind"] == "annual" and v["statements"]["periodAgeDaysNow"] == 362.6
    assert "450" in v["note"]


def test_fresh_quote_keeps_pass_and_has_no_reason():
    v = ov.evidence_freshness_view("PASS", WHY, SCAN, now=NOW, quote_observed="2026-12-28T20:00:00+00:00")
    assert v["effectiveEvidenceStatus"] == "PASS" and v["statusChangedSinceScan"] is False and v["blockReason"] is None


def test_stored_block_is_never_lifted_by_a_fresh_quote():
    v = ov.evidence_freshness_view("BLOCK", WHY, SCAN, now=NOW, quote_observed="2026-12-29T10:00:00+00:00")
    assert v["effectiveEvidenceStatus"] == "BLOCK" and "next scan" in v["blockReason"]


def test_old_statements_cross_their_own_limit():
    why = WHY.replace("fundamentalPeriodAgeDays=350.0", "fundamentalPeriodAgeDays=545.0")
    v = ov.evidence_freshness_view("PASS", why, SCAN, now=NOW, quote_observed="2026-12-28")
    assert v["effectiveEvidenceStatus"] == "BLOCK"
    assert "financial statements are 558 days old (limit 550)" in v["blockReason"] and "price" not in v["blockReason"]


def test_missing_ages_and_dates_do_not_crash_or_invent_numbers():
    v = ov.evidence_freshness_view(None, "", None, now=NOW)
    assert v["storedEvidenceStatus"] == "PASS" and v["blockReason"] is None
    assert v["price"]["ageDaysNow"] is None and v["statements"]["periodAgeDaysNow"] is None


def test_gate_detail_names_the_evidence_limit_not_the_confidence():
    item = {"tier": "BUY", "label": "BUY", "flags": [], "confidence": 0.63}
    capped = ov.cap_for_evidence(item, "BLOCK", 0.63, block_reason="price is 14 days old (limit 7)")
    assert capped["blockingGate"]["code"] == "EVIDENCE_BLOCK"
    assert capped["blockingGate"]["detail"] == "capped at HOLD: price is 14 days old (limit 7)"
    floor = ov.cap_for_evidence(item, "PASS", 0.2, block_reason="ignored for a confidence-floor cap")
    assert floor["blockingGate"]["code"] == "CONFIDENCE_FLOOR" and "floor" in floor["blockingGate"]["detail"]
    legacy = ov.cap_for_evidence(item, "BLOCK", 0.63)
    assert legacy["blockingGate"]["detail"].startswith("capped at HOLD (confidence")      # old callers unchanged


def test_capped_item_keeps_original_tier_and_names_the_limit():
    item = {"tier": "BUY", "label": "BUY", "flags": [], "confidence": 0.6, "score": 0.5}
    v = ov.evidence_freshness_view("PASS", WHY, SCAN, now=NOW, quote_observed="2026-12-16")
    capped = ov.cap_for_evidence(item, v["effectiveEvidenceStatus"], 0.6, block_reason=v["blockReason"])
    assert capped["tier"] == "HOLD" and capped["tierBeforeEvidenceCap"] == "BUY"
    assert "price is 14 days old" in capped["blockingGate"]["detail"]
