#!/usr/bin/env python3
"""Cohort F (frozen 2026-10-19 export paper_dataset.xlsx, sha256 04500c62...) one-month DESCRIPTIVE returns by investment tier, no inference.
Entry = vendor close on 2026-10-19, exit = last close on or before 2026-11-19, total return with the registered script's own total_return_leg.
Usage: cohortF_1m.py <registered script.py> <vendor_symbols.py> <paper_dataset.xlsx> <out_dir>   (needs openpyxl)"""
import csv, importlib.util, json, math, statistics, sys, gzip, urllib.parse, urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
script, vs, xlsx, out = sys.argv[1:5]
def load(p, n): sp = importlib.util.spec_from_file_location(n, p); mod = importlib.util.module_from_spec(sp); sp.loader.exec_module(mod); return mod
m, V = load(script, "reg"), load(vs, "vs")
import openpyxl
ws = openpyxl.load_workbook(xlsx, read_only=True)["Stocks"]; it = ws.iter_rows(values_only=True); hd = next(it); ix = {k: i for i, k in enumerate(hd)}
rows = [dict(country=r[ix["country"]], listing=r[ix["listing"]], ticker=r[ix["ticker"]], name=r[ix["name"]], tier=r[ix["investment_tier"]]) for r in it if r[ix["ticker"]]]
ENTRY, END = "2026-10-19", date(2026, 11, 19)
p1 = int(datetime(2026, 10, 9, tzinfo=timezone.utc).timestamp()); p2 = int(datetime(2026, 11, 23, tzinfo=timezone.utc).timestamp())
def pull(sym):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?period1={p1}&period2={p2}&interval=1d&events=div,splits"
    for _ in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=25) as r: res = json.load(r)["chart"]["result"][0]
            off = res["meta"].get("gmtoffset") or 0; day = lambda t: datetime.fromtimestamp(t + off, timezone.utc).date().isoformat()
            q = res["indicators"]["quote"][0]; ev = res.get("events") or {}
            return {"close": {day(t): float(c) for t, c in zip(res["timestamp"], q["close"]) if c is not None}, "vol": {day(t): v for t, c, v in zip(res["timestamp"], q["close"], q["volume"]) if c is not None},
                    "div": {day(e["date"]): float(e["amount"]) for e in ev.get("dividends", {}).values()}, "splits": {day(e["date"]): [e["numerator"], e["denominator"]] for e in ev.get("splits", {}).values()}}
        except Exception: continue
    return None
def work(r):
    c, e = r["listing"].split(":")
    for sym in V.candidates(c, e, r["ticker"]):
        d = pull(sym)
        if d and ENTRY in d["close"]: return r, sym, d
    return r, None, None
with ThreadPoolExecutor(12) as ex: res = list(ex.map(work, rows))
near = lambda x, t, tol=.15: x > 0 and abs(math.log(x / t)) < math.log(1 + tol)
def powers(x): return x > 0 and any(near(x, 10 ** k) or near(1 / x, 10 ** k) for k in (1, 2, 3))
ref = min(END, datetime.now(timezone.utc).date()); out_rows = []
for r, sym, d in res:
    o = dict(r, symbol=sym or "", status="NO_ENTRY_PRICE", ret="", flag="")
    if d:
        ret, xd, why, dv, fl = m.total_return_leg(d["close"], d["div"], ENTRY, d["close"][ENTRY], END, ref)
        if ret is None: o["status"] = "NO_EXIT_PRICE"
        else:
            o.update(status="PRICED", ret=ret, exitDate=xd, exitFlag=fl or "")
            days = sorted(x for x in d["close"] if ENTRY <= x <= xd); cl = [d["close"][x] for x in days]; flags = []
            vol = [d["vol"].get(x) for x in days]
            for i in range(1, len(cl)):
                q = cl[i] / cl[i - 1] if cl[i - 1] > 0 else 0
                if powers(q):
                    rev = any(near(cl[j] / cl[j - 1], 1 / q) for j in range(i + 1, min(len(cl), i + 11)) if cl[j - 1] > 0)
                    zv = sum(1 for v in vol if not v) >= 0.5 * len(vol)
                    if rev or zv: flags.append(f"UNIT_FLIP x{q:.3g} on {days[i]}"); break
            for sd, (nu, de) in d["splits"].items():
                if ENTRY < sd <= xd:
                    k = days.index(sd) if sd in days else None
                    if k and cl[k - 1] > 0 and (near(cl[k] / cl[k - 1], de / nu, .25) or near(cl[k - 1] / cl[k], de / nu, .25)) and not near(cl[k] / cl[k - 1], 1, .1): flags.append(f"UNADJUSTED_SPLIT {nu:g}:{de:g} on {sd}")
            if len(vol) >= 5 and not any(vol[-5:]): flags.append("STALE_QUOTE_EXIT")
            o["flag"] = "; ".join(flags)
    out_rows.append(o)
def stats(xs): return {"n": len(xs), "meanPct": round(100 * statistics.mean(xs), 3), "medianPct": round(100 * statistics.median(xs), 3)} if xs else {"n": 0}
def summarize(rs):
    pr = [x for x in rs if x["status"] == "PRICED"]; tiers = ["BUY", "ACCUMULATE", "HOLD", "REDUCE", "SELL", "NO_RECOMMENDATION"]; res_ = {}
    for t in tiers:
        xs = [x["ret"] for x in pr if x["tier"] == t]; ven = defaultdict(list)
        for x in pr:
            if x["tier"] == t: ven[x["listing"]].append(x["ret"])
        res_[t] = {**stats(xs), "venueEqualMeanPct": round(100 * statistics.mean([statistics.mean(v) for v in ven.values()]), 3) if ven else None, "venues": len(ven)}
    b = {k: statistics.mean(v) for k, v in ((l, [x["ret"] for x in pr if x["listing"] == l and x["tier"] == "BUY"]) for l in {x["listing"] for x in pr}) if v}
    s = {k: statistics.mean(v) for k, v in ((l, [x["ret"] for x in pr if x["listing"] == l and x["tier"] == "SELL"]) for l in {x["listing"] for x in pr}) if v}
    common = sorted(set(b) & set(s))
    res_["BUY_minus_SELL_venue_equal_pp"] = round(100 * statistics.mean([b[k] - s[k] for k in common]), 3) if common else None; res_["spreadVenues"] = len(common)
    return res_
tot = {"holdings": len(out_rows), "priced": sum(1 for x in out_rows if x["status"] == "PRICED"), "noEntry": sum(1 for x in out_rows if x["status"] == "NO_ENTRY_PRICE"), "noExit": sum(1 for x in out_rows if x["status"] == "NO_EXIT_PRICE")}
J = {"label": "Cohort F, one-month DESCRIPTIVE, entry close 2026-10-19, exit last close <= 2026-11-19; no inference, no registered statistic",
     "dataset": "paper_dataset.xlsx sha256 04500c62e41b63104fcb7c184da5b34a6818aa4da7b7adaa96ba8195d13a7545", "coverage": tot,
     "asIs": summarize(out_rows), "postHocWithoutRuleFlaggedRows": summarize([x for x in out_rows if not x["flag"]]),
     "flaggedRows": sum(1 for x in out_rows if x["flag"]), "note": "Same unit/split/stale-quote rules as the Cohort P audit, internal to one vendor read (no second read, no stored-entry comparison). Cohort F and Cohort P are separate cohorts and are not merged."}
op = Path(out); (op / "cohortF_1m_2026-11-19.json").write_text(json.dumps(J, indent=1) + "\n")
with open(op / "cohortF_1m_2026-11-19_rows.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=["listing", "ticker", "name", "tier", "symbol", "status", "ret", "exitDate", "exitFlag", "flag"], extrasaction="ignore"); w.writeheader(); w.writerows(out_rows)
print(json.dumps({"coverage": tot, "asIs": J["asIs"], "post": J["postHocWithoutRuleFlaggedRows"], "flagged": J["flaggedRows"]}, indent=1))
