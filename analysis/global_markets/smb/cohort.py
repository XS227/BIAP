"""Cohort retention analysis (pure functions, no I/O, no AI).

Input rows: ``{cohort, period_offset, active_users}``. ``period_offset`` 0 holds the cohort size. Rules:

* A period that was not observed is MISSING, never zero. A cohort is *eligible* for a period offset only when it has an observation for that offset
  (and a size at offset 0). Averages are taken over eligible cohorts only; the number of eligible cohorts is always reported.
* Unweighted average = mean of the cohort percentages. Size-weighted average = sum of active users / sum of cohort sizes, over the same eligible cohorts.
* Changes are shown both as absolute percentage points (pp) and as relative percent of the earlier value. Changes between periods are computed
  like-for-like (only cohorts observed in both periods), because the set of eligible cohorts shrinks for later periods and a raw difference of the two
  averages would mix two different groups of customers.
* Cumulative retention can only stay or fall (unless customers return); "churn" is reported per step as the share of the previous period's active users
  who are no longer active, and cumulatively as 100 minus retention.
"""
from __future__ import annotations

from typing import Optional

SMALL_COHORT = 30          # below this size one customer moves a cohort percentage by more than 3.3 pp
FLAT_PP = 1.0              # a change smaller than this many pp is described as flat, not as a trend


def pp(a: Optional[float], b: Optional[float]) -> Optional[float]:
    return None if a is None or b is None else round(b - a, 8)


def rel(a: Optional[float], b: Optional[float]) -> Optional[float]:
    return None if a is None or b is None or a == 0 else round((b - a) / abs(a) * 100, 8)


def _direction(change: Optional[float], tol: float = FLAT_PP) -> str:
    if change is None:
        return "unknown"
    return "flat" if abs(change) < tol else ("up" if change > 0 else "down")


def _label_key(label: str) -> tuple:
    s = str(label)
    return (0, s) if s[:4].isdigit() else (1, s)


def build(rows: list) -> dict:
    """Series per cohort: ``{cohort: {offset: users}}`` (later duplicate rows overwrite, as in the module calculator)."""
    out: dict = {}
    for r in rows or []:
        try:
            k, v = int(r["period_offset"]), r["active_users"]
        except (KeyError, TypeError, ValueError):
            continue
        if v is None:
            continue
        out.setdefault(str(r["cohort"]), {})[k] = float(v)
    return out


def analyse(rows: list) -> dict:
    series = build(rows)
    names = sorted(series, key=_label_key)
    cohorts, skipped = [], []
    for n in names:
        s = series[n]
        size = s.get(0)
        if not size:
            skipped.append({"cohort": n, "reason": "no period_offset 0 row (or size is 0), so retention cannot be computed"})
            continue
        ret = {k: round(v / size * 100, 8) for k, v in sorted(s.items())}
        offs = sorted(s)
        step_churn, cum_churn = {}, {}
        for k in offs:
            if k == 0:
                continue
            cum_churn[k] = round(100 - ret[k], 8)
            if k - 1 in s and s[k - 1]:
                step_churn[k] = round((s[k - 1] - s[k]) / s[k - 1] * 100, 8)         # share of the previous period's active users no longer active
        gaps = [k for k in range(0, max(offs) + 1) if k not in s]
        cohorts.append({"cohort": n, "size": size, "observed": {k: s[k] for k in offs}, "retentionPct": ret, "cumulativeChurnPct": cum_churn, "stepChurnPct": step_churn,
                        "lastOffset": max(offs), "missingOffsets": gaps, "small": size < SMALL_COHORT, "onePersonPp": round(100 / size, 8),
                        "returned": [k for k in offs if k > 0 and k - 1 in s and s[k] > s[k - 1]]})
    by = {c["cohort"]: c for c in cohorts}
    max_off = max((c["lastOffset"] for c in cohorts), default=0)
    periods = []
    for k in range(1, max_off + 1):
        el = [c for c in cohorts if k in c["retentionPct"]]
        if not el:
            periods.append({"offset": k, "eligibleCohorts": 0, "cohorts": [], "unweightedAvgPct": None, "weightedAvgPct": None, "note": "no cohort has an observation for this period"})
            continue
        unw = sum(c["retentionPct"][k] for c in el) / len(el)
        wt = sum(c["observed"][k] for c in el) / sum(c["size"] for c in el) * 100
        periods.append({"offset": k, "eligibleCohorts": len(el), "cohorts": [c["cohort"] for c in el], "totalStart": sum(c["size"] for c in el),
                        "totalActive": sum(c["observed"][k] for c in el), "unweightedAvgPct": round(unw, 8), "weightedAvgPct": round(wt, 8), "note": None})
    changes = []                                                  # like-for-like between consecutive period offsets
    for k in range(1, max_off):
        both = [c for c in cohorts if k in c["retentionPct"] and k + 1 in c["retentionPct"]]
        if not both:
            continue
        a_u = sum(c["retentionPct"][k] for c in both) / len(both)
        b_u = sum(c["retentionPct"][k + 1] for c in both) / len(both)
        a_w = sum(c["observed"][k] for c in both) / sum(c["size"] for c in both) * 100
        b_w = sum(c["observed"][k + 1] for c in both) / sum(c["size"] for c in both) * 100
        changes.append({"fromOffset": k, "toOffset": k + 1, "cohorts": [c["cohort"] for c in both], "eligibleCohorts": len(both),
                        "unweighted": {"from": round(a_u, 8), "to": round(b_u, 8), "pp": pp(a_u, b_u), "relPct": rel(a_u, b_u)},
                        "weighted": {"from": round(a_w, 8), "to": round(b_w, 8), "pp": pp(a_w, b_w), "relPct": rel(a_w, b_w)}})
    cohort_changes = []                                           # consecutive cohorts, same offsets only
    for a, b in zip(cohorts, cohorts[1:]):
        offs = sorted(set(a["retentionPct"]) & set(b["retentionPct"]) - {0})
        cohort_changes.append({"from": a["cohort"], "to": b["cohort"], "sizeFrom": a["size"], "sizeTo": b["size"], "sizeChange": b["size"] - a["size"],
                               "sizeRelPct": rel(a["size"], b["size"]),
                               "byOffset": [{"offset": k, "from": round(a["retentionPct"][k], 8), "to": round(b["retentionPct"][k], 8), "pp": pp(a["retentionPct"][k], b["retentionPct"][k]),
                                             "relPct": rel(a["retentionPct"][k], b["retentionPct"][k])} for k in offs],
                               "notComparable": sorted((set(a["retentionPct"]) ^ set(b["retentionPct"])) - {0})})
    trends = []                                                   # retention across cohorts at each offset (needs >= 2 eligible cohorts)
    for p in periods:
        if p["eligibleCohorts"] >= 2:
            vals = [by[n]["retentionPct"][p["offset"]] for n in p["cohorts"]]
            d = pp(vals[0], vals[-1])
            consistent_down = all(x > y for x, y in zip(vals, vals[1:]))
            consistent_up = all(x < y for x, y in zip(vals, vals[1:]))
            trends.append({"offset": p["offset"], "cohorts": p["cohorts"], "values": [round(v, 8) for v in vals], "firstToLastPp": d, "direction": _direction(d),
                           "consecutiveDecline": consistent_down and len(vals) >= 3, "consecutiveRise": consistent_up and len(vals) >= 3})
    churn_trend = []                                              # step churn along each cohort (needs >= 2 steps)
    for c in cohorts:
        ks = sorted(c["stepChurnPct"])
        if len(ks) >= 2:
            d = pp(c["stepChurnPct"][ks[0]], c["stepChurnPct"][ks[-1]])
            churn_trend.append({"cohort": c["cohort"], "steps": {k: c["stepChurnPct"][k] for k in ks}, "firstToLastPp": d, "direction": _direction(d)})
    return {"cohorts": cohorts, "skipped": skipped, "periods": periods, "periodChanges": changes, "cohortChanges": cohort_changes, "retentionTrends": trends,
            "churnTrends": churn_trend, "maxOffset": max_off,
            "method": "Retention = active users in period k / cohort size (period 0). Only cohorts observed in a period are eligible for it; missing observations are never zero."}
