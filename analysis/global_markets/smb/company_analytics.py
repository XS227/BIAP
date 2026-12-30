"""Company-data twins of the Markets-side modules (SQL / Data Query, EDA Explorer, Anomaly Detection, Strategy / SWOT).

A small or medium company that is not listed has no issuer to select. These functions read the company's OWN saved, confirmed datasets (the same ones the
My Company modules use) and answer the same questions the Markets modules answer for a listed issuer. Everything is deterministic and read only: no network,
no AI, nothing is stored. Public issuer data is never mixed in; a missing value is never zero (it is counted and reported).

SQL: a small read-only query language (``SELECT .. FROM table [WHERE ..] [ORDER BY ..] [LIMIT n]``) that is parsed and run in Python over the saved rows. The text is
never handed to a database, so there is nothing to inject into. Aggregates (COUNT, SUM, AVG, MIN, MAX) skip missing values and say how many they skipped.

Anomaly rule (new here, documented, NOT one of the frozen research formulas): month-over-month change of a monthly series; modified z-score = 0.6745 * (x - median) / MAD
(Iglewicz & Hoaglin); flagged at |z| >= 3.5 (medium) and >= 5 (high), and only when the month also differs from the typical monthly change by at least 5 percentage points
(a very regular series would otherwise flag harmless 1-point wiggles). Needs at least 7 consecutive months (6 changes) and a non-zero MAD.
"""
from __future__ import annotations

import math
import re
from statistics import mean, median, pstdev
from typing import Optional

from . import forecast as _fc
from .fields import MODULES, ORDER

MAX_ROWS = 200
MIN_MONTHS_ANOMALY = 7
Z_MEDIUM, Z_HIGH = 3.5, 5.0
MIN_DEVIATION_PP = 5.0          # materiality: a month must also differ from the typical monthly change by at least 5 percentage points
NOTE = "Calculated from the figures you saved for this company. Missing values are never treated as zero."


def _used(datasets: dict) -> tuple:
    used, sample = _fc._usable(datasets)
    return {m: used[m] for m in ORDER if m in used}, sample


def _num(v) -> Optional[float]:
    return _fc._num(v)


def _round(x: float, d: int = 4) -> float:
    return round(x, d)


# ------------------------------------------------------------------ catalog
def catalog(datasets: dict) -> dict:
    used, sample = _used(datasets)
    tables = []
    for m, d in used.items():
        mod = MODULES[m]
        tables.append({"name": m, "title": mod.en, "rowCount": len(d["rows"]), "source": d.get("source") or "manual",
                       "columns": [{"name": c.name, "type": c.kind, "required": c.required, "description": c.en} for c in mod.columns]})
    out = {"available": bool(tables), "sample": sample, "tables": tables, "note": NOTE, "maxRows": MAX_ROWS}
    if not tables:
        out["reason"] = "no_saved_data"
        out["message"] = "No confirmed company data yet. Enter, import or connect figures for at least one My Company module."
        return out
    first = tables[0]
    cols = [c["name"] for c in first["columns"]][:3]
    out["presets"] = [{"title": f"First rows of {first['title']}", "sql": f"SELECT {', '.join(cols)} FROM {first['name']} LIMIT 12"},
                      {"title": f"Row count of {first['title']}", "sql": f"SELECT COUNT(*) FROM {first['name']}"}]
    if "kpi" in used:
        out["presets"] += [{"title": "Revenue and costs by period", "sql": "SELECT period, revenue, costs FROM kpi ORDER BY period"},
                           {"title": "Total revenue and costs", "sql": "SELECT SUM(revenue), SUM(costs), COUNT(*) FROM kpi"}]
    if "pricing" in used:
        out["presets"].append({"title": "Products by price", "sql": "SELECT product, price, unit_cost FROM pricing ORDER BY price DESC"})
    return out


# ------------------------------------------------------------------ SQL
_TOKEN = re.compile(r"\s*(?:(?P<str>'(?:[^']|'')*')|(?P<num>-?\d+(?:\.\d+)?)|(?P<op><=|>=|<>|!=|=|<|>)|(?P<id>[A-Za-z_][A-Za-z0-9_]*)|(?P<p>[(),*]))")
_KEYWORDS = {"SELECT", "FROM", "WHERE", "AND", "ORDER", "BY", "ASC", "DESC", "LIMIT"}
_AGG = {"COUNT", "SUM", "AVG", "MIN", "MAX"}


class QueryError(ValueError):
    """The text is not a supported read-only query; the message says which part and what is supported."""


def _tokens(sql: str) -> list:
    sql = (sql or "").strip().rstrip(";").strip()
    if not sql:
        raise QueryError("Write a query, for example: SELECT period, revenue FROM kpi ORDER BY period")
    if len(sql) > 600:
        raise QueryError("The query is too long (600 characters at most).")
    if ";" in sql or "--" in sql or "/*" in sql:
        raise QueryError("Only one plain SELECT statement is supported (no ';' and no comments).")
    out, pos = [], 0
    while pos < len(sql):
        m = _TOKEN.match(sql, pos)
        if not m or m.end() == pos:
            raise QueryError(f"Cannot read the query near: {sql[pos:pos + 20]!r}.")
        pos = m.end()
        kind = m.lastgroup
        val = m.group(kind)
        if kind == "id" and val.upper() in _KEYWORDS | _AGG:
            out.append(("kw" if val.upper() in _KEYWORDS else "agg", val.upper()))
        elif kind == "str":
            out.append(("str", val[1:-1].replace("''", "'")))
        elif kind == "num":
            out.append(("num", float(val)))
        else:
            out.append((kind, val))
    return out


def _parse(sql: str) -> dict:
    t = _tokens(sql)
    i = 0

    def peek(k=0):
        return t[i + k] if i + k < len(t) else (None, None)

    def take(kind=None, val=None):
        nonlocal i
        tk = peek()
        if tk[0] is None or (kind and tk[0] != kind) or (val and tk[1] != val):
            raise QueryError(f"Expected {val or kind} but found {tk[1] if tk[0] else 'the end of the query'}.")
        i += 1
        return tk[1]

    take("kw", "SELECT")
    items = []
    while True:
        tk = peek()
        if tk == ("p", "*"):
            take(); items.append(("star", None, None))
        elif tk[0] == "agg":
            fn = take(); take("p", "(")
            if peek() == ("p", "*"):
                take()
                if fn != "COUNT":
                    raise QueryError("Only COUNT accepts *.")
                items.append(("agg", fn, "*"))
            else:
                items.append(("agg", fn, take("id")))
            take("p", ")")
        elif tk[0] == "id":
            items.append(("col", None, take()))
        else:
            raise QueryError("After SELECT give column names, *, or COUNT/SUM/AVG/MIN/MAX(column).")
        if peek() == ("p", ","):
            take(); continue
        break
    take("kw", "FROM")
    table = take("id")
    where, order, desc, limit = [], None, False, None
    if peek() == ("kw", "WHERE"):
        take()
        while True:
            col = take("id"); op = take("op")
            lit = peek()
            if lit[0] not in ("num", "str"):
                raise QueryError("A WHERE condition compares a column with a number or a 'text'.")
            take()
            where.append((col, op, lit[1]))
            if peek() == ("kw", "AND"):
                take(); continue
            break
    if peek() == ("kw", "ORDER"):
        take(); take("kw", "BY"); order = take("id")
        if peek() == ("kw", "DESC"):
            take(); desc = True
        elif peek() == ("kw", "ASC"):
            take()
    if peek() == ("kw", "LIMIT"):
        take(); limit = take("num")
        if limit != int(limit) or limit < 1:
            raise QueryError("LIMIT must be a whole number of at least 1.")
        limit = int(limit)
    if i != len(t):
        raise QueryError(f"Unsupported part of the query: {peek()[1]!r}. Supported: WHERE (AND only), ORDER BY, LIMIT.")
    aggs = [x for x in items if x[0] == "agg"]
    if aggs and len(aggs) != len(items):
        raise QueryError("Mix of aggregates and plain columns is not supported (there is no GROUP BY).")
    return {"items": items, "table": table, "where": where, "order": order, "desc": desc, "limit": limit}


def _cmp(a, op, b) -> bool:
    if a is None:
        return False                      # a missing value never satisfies a condition
    if isinstance(b, float):
        a = _num(a)
        if a is None:
            return False
    else:
        a, b = str(a), str(b)
    return {"=": a == b, "!=": a != b, "<>": a != b, "<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b}[op]


def run_query(datasets: dict, sql: str) -> dict:
    q = _parse(sql)
    used, sample = _used(datasets)
    if q["table"] not in MODULES:
        raise QueryError(f"Unknown table {q['table']!r}. Tables: {', '.join(MODULES)}.")
    if q["table"] not in used:
        return {"available": False, "reason": "table_not_saved", "table": q["table"], "sample": sample,
                "message": f"No confirmed data saved for {q['table']}. Saved tables: {', '.join(used) or 'none'}."}
    cols = [c.name for c in MODULES[q["table"]].columns]
    for _, _, c in q["items"]:
        if c not in (None, "*") and c not in cols:
            raise QueryError(f"Unknown column {c!r} in {q['table']}. Columns: {', '.join(cols)}.")
    for c, _, _ in q["where"]:
        if c not in cols:
            raise QueryError(f"Unknown column {c!r} in WHERE. Columns: {', '.join(cols)}.")
    if q["order"] and q["order"] not in cols:
        raise QueryError(f"Unknown column {q['order']!r} in ORDER BY.")
    rows = [r for r in used[q["table"]]["rows"] if all(_cmp(r.get(c), op, v) for c, op, v in q["where"])]
    matched = len(rows)
    if q["order"]:
        key = q["order"]
        present = [r for r in rows if r.get(key) not in (None, "")]
        absent = [r for r in rows if r.get(key) in (None, "")]
        num = all(_num(r.get(key)) is not None for r in present)
        present.sort(key=(lambda r: _num(r.get(key))) if num else (lambda r: str(r.get(key))), reverse=q["desc"])
        rows = present + absent              # missing values always last
    base = {"available": True, "sample": sample, "table": q["table"], "source": used[q["table"]].get("source") or "manual", "matchedRows": matched, "note": NOTE}
    aggs = [x for x in q["items"] if x[0] == "agg"]
    if aggs:
        outcols, vals, skipped = [], [], {}
        for _, fn, c in aggs:
            label = f"{fn}({c})"
            outcols.append(label)
            if c == "*":
                vals.append(len(rows)); continue
            nums = [_num(r.get(c)) for r in rows]
            have = [x for x in nums if x is not None]
            skipped[label] = len(nums) - len(have)
            if fn == "COUNT":
                vals.append(len(have))
            elif not have:
                vals.append(None)
            else:
                v = {"SUM": sum(have), "AVG": mean(have), "MIN": min(have), "MAX": max(have)}[fn]
                vals.append(_round(v, 4))
        base.update({"columns": outcols, "rows": [vals], "missingSkipped": {k: v for k, v in skipped.items() if v}})
        return base
    sel = cols if any(x[0] == "star" for x in q["items"]) else [x[2] for x in q["items"]]
    limit = min(q["limit"] or MAX_ROWS, MAX_ROWS)
    out = [[r.get(c) for c in sel] for r in rows[:limit]]
    base.update({"columns": sel, "rows": out, "truncated": matched > limit, "limit": limit})
    return base


# ------------------------------------------------------------------ EDA
def _stats(vals: list) -> dict:
    n = len(vals)
    s = sorted(vals)
    out = {"n": n, "min": _round(s[0]), "max": _round(s[-1]), "mean": _round(mean(vals)), "median": _round(median(vals))}
    out["std"] = _round(pstdev(vals)) if n > 1 else None
    return out


def _pearson(a: list, b: list) -> Optional[float]:
    n = len(a)
    if n < 6:
        return None
    ma, mb = mean(a), mean(b)
    da, db = [x - ma for x in a], [x - mb for x in b]
    sa, sb = math.sqrt(sum(x * x for x in da)), math.sqrt(sum(x * x for x in db))
    if sa == 0 or sb == 0:
        return None
    return _round(sum(x * y for x, y in zip(da, db)) / (sa * sb), 3)


def eda(datasets: dict) -> dict:
    used, sample = _used(datasets)
    if not used:
        return {"available": False, "sample": sample, "reason": "no_saved_data", "message": "No confirmed company data yet; EDA needs at least one saved module."}
    tables = []
    for m, d in used.items():
        rows = d["rows"]
        cols = []
        for c in MODULES[m].columns:
            if c.kind == "text":
                vals = [r.get(c.name) for r in rows if r.get(c.name) not in (None, "")]
                cols.append({"name": c.name, "type": "text", "n": len(vals), "missing": len(rows) - len(vals), "distinct": len(set(map(str, vals)))})
                continue
            if c.kind == "period":
                vals = [str(r.get(c.name)) for r in rows if r.get(c.name) not in (None, "")]
                cols.append({"name": c.name, "type": "period", "n": len(vals), "missing": len(rows) - len(vals), "first": min(vals) if vals else None, "last": max(vals) if vals else None})
                continue
            nums = [_num(r.get(c.name)) for r in rows]
            have = [x for x in nums if x is not None]
            col = {"name": c.name, "type": "number", "missing": len(nums) - len(have)}
            if have:
                col.update(_stats(have))
                if len(have) >= 3 and have[0] not in (0, None):
                    col["firstToLastPct"] = _round((have[-1] - have[0]) / abs(have[0]) * 100, 2)
            else:
                col["n"] = 0
            cols.append(col)
        tables.append({"name": m, "title": MODULES[m].en, "rows": len(rows), "columns": cols})
    pairs = []
    kpi = used.get("kpi")
    if kpi:
        for a, b in (("revenue", "costs"), ("revenue", "customers"), ("costs", "customers")):
            xs = [(_num(r.get(a)), _num(r.get(b))) for r in kpi["rows"]]
            xs = [(x, y) for x, y in xs if x is not None and y is not None]
            r = _pearson([x for x, _ in xs], [y for _, y in xs])
            pairs.append({"a": a, "b": b, "n": len(xs), "correlation": r,
                          "note": "Association between the two columns over the saved periods, not a cause." if r is not None else "Not computed: needs at least 6 periods with both values and some variation."})
    return {"available": True, "sample": sample, "tables": tables, "correlations": pairs, "note": NOTE}


# ------------------------------------------------------------------ anomalies
def _mom(values: list) -> list:
    out = []
    for a, b in zip(values, values[1:]):
        out.append(None if a == 0 else (b - a) / abs(a) * 100)
    return out


def anomalies(datasets: dict) -> dict:
    used, sample = _used(datasets)
    series, _u, _s = _fc.extract(datasets)
    if not used:
        return {"available": False, "sample": sample, "reason": "no_saved_data", "message": "No confirmed company data yet; anomaly detection needs monthly figures."}
    found, checked, notes = [], [], []
    for sid, s in series.items():
        label = _fc.SERIES[sid][0]
        if "why" in s:
            notes.append({"series": sid, "label": label, "status": "not_enough_data", "reason": s["why"]})
            continue
        vals = s["values"]
        if len(vals) < MIN_MONTHS_ANOMALY:
            notes.append({"series": sid, "label": label, "status": "not_enough_data", "reason": f"{len(vals)} months saved; at least {MIN_MONTHS_ANOMALY} consecutive months are needed."})
            continue
        ch = _mom(vals)
        idx = [i for i, c in enumerate(ch) if c is not None]
        cv = [ch[i] for i in idx]
        med = median(cv)
        mad = median([abs(x - med) for x in cv])
        if mad == 0:
            notes.append({"series": sid, "label": label, "status": "not_enough_data", "reason": "The monthly changes are (almost) all identical, so a deviation cannot be measured."})
            continue
        n_flag = 0
        for i in idx:
            z = 0.6745 * (ch[i] - med) / mad
            if abs(z) >= Z_MEDIUM and abs(ch[i] - med) >= MIN_DEVIATION_PP:
                n_flag += 1
                found.append({"series": sid, "label": label, "period": _fc._label(s["start"] + i + 1), "value": _round(vals[i + 1], 2), "previous": _round(vals[i], 2),
                              "changePct": _round(ch[i], 2), "score": _round(abs(z), 2), "severity": "high" if abs(z) >= Z_HIGH else "medium", "direction": "up" if z > 0 else "down",
                              "basis": "calculated",
                              "text": f"{label} moved {ch[i]:+.1f}% in {_fc._label(s['start'] + i + 1)} while a typical month moves {med:+.1f}% (modified z {abs(z):.1f})."})
        checked.append({"series": sid, "label": label, "months": len(vals), "flagged": n_flag, "status": "flagged" if n_flag else "none_found"})
    quality = []
    kpi = used.get("kpi")
    if kpi:
        seen, dup = set(), []
        for r in kpi["rows"]:
            p = r.get("period")
            if p in seen:
                dup.append(p)
            seen.add(p)
        if dup:
            quality.append({"text": f"The period {dup[0]} appears more than once in the KPI data.", "basis": "calculated"})
        neg = [r.get("period") for r in kpi["rows"] if (_num(r.get("revenue")) or 0) < 0 or (_num(r.get("costs")) or 0) < 0]
        if neg:
            quality.append({"text": f"Negative revenue or costs in {neg[0]}; check the sign or whether this is a credit note.", "basis": "calculated"})
        over = [r.get("period") for r in kpi["rows"] if _num(r.get("revenue")) is not None and _num(r.get("costs")) is not None and _num(r["costs"]) > _num(r["revenue"])]
        if over:
            quality.append({"text": f"Entered costs exceed revenue in {len(over)} period(s), first in {over[0]}.", "basis": "calculated"})
    found.sort(key=lambda x: (-x["score"], x["period"]))
    status = "flagged" if found else ("none_found" if checked else "not_enough_data")
    msg = {"flagged": f"{len(found)} unusual month(s) found.",
           "none_found": "No unusual monthly movement found by this rule in the saved months. This is not a guarantee: the rule only sees what you saved.",
           "not_enough_data": "Not enough monthly data to judge: this is not the same as 'no anomaly'."}[status]
    return {"available": True, "sample": sample, "status": status, "message": msg, "anomalies": found, "checked": checked, "notChecked": notes, "dataQuality": quality,
            "rule": {"name": "Modified z-score of month-over-month change", "flagMedium": Z_MEDIUM, "flagHigh": Z_HIGH, "minDeviationPp": MIN_DEVIATION_PP, "minMonths": MIN_MONTHS_ANOMALY,
                     "frozen": False, "note": "Rule written for My Company anomaly screening; it is not one of the frozen research formulas."}, "note": NOTE}


# ------------------------------------------------------------------ strategy / SWOT
def _texts(items, limit: int = 6) -> list:
    out = []
    for x in items or []:
        t = x.get("text") if isinstance(x, dict) else str(x)
        if t and t not in out:
            out.append(t)
    return out[:limit]


def strategy(datasets: dict, profile: Optional[dict] = None, public: Optional[dict] = None) -> dict:
    from . import advisor, insights
    used, sample = _used(datasets)
    if not used:
        return {"available": False, "sample": sample, "reason": "no_saved_data", "message": "No confirmed company data yet; a strategy reading needs saved figures."}
    ins = insights.all_insights(datasets, profile)
    strengths, weaknesses, threats = [], [], []
    for it in (ins.get("insights") or {}).values():
        if not it.get("available"):
            continue
        title = it.get("title") or it.get("module")
        strengths += [f"{title}: {t}" for t in _texts(it.get("positiveIndicators"), 3)]
        weaknesses += [f"{title}: {t}" for t in _texts(it.get("riskIndicators"), 3)]
        threats += [f"{title}: {t}" for t in _texts(it.get("earlyWarnings"), 3)]
    adv = advisor.analyze(datasets, profile, public=public)
    opportunities = _texts(adv.get("recommendations"), 5) if adv.get("available") else []
    options = {"shortTerm": _texts(adv.get("planShortTerm"), 4), "mediumTerm": _texts(adv.get("planMedium"), 4), "longTerm": _texts(adv.get("planLong"), 4)} if adv.get("available") else {}
    empty = {"strengths": "none_found" if ins.get("insights") else "not_enough_data"}
    return {"available": True, "sample": sample, "title": "Strategy reading (SWOT) from your own figures",
            "swot": {"strengths": strengths[:8], "weaknesses": weaknesses[:8], "opportunities": opportunities, "threats": threats[:8]},
            "options": options, "modulesUsed": list(used),
            "status": {"strengths": "populated" if strengths else empty["strengths"], "weaknesses": "populated" if weaknesses else "none_found",
                       "opportunities": "populated" if opportunities else "not_enough_data", "threats": "populated" if threats else "none_found"},
            "basis": "Rule-based reading of your saved figures (positive indicators, risk indicators, early warnings and advisor recommendations). No outside data and no AI service.",
            "limits": "Competitors and market size are not in your figures, so they are not assessed. Empty means nothing was found by the rules in the saved data, not that nothing exists.",
            "note": NOTE}
