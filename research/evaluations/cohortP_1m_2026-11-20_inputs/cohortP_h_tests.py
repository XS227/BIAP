#!/usr/bin/env python3
"""H1/H2/H3 (+BH), registered sensitivities, IC, EUR version and the post hoc price audit for Cohort P, exit 2026-11-20.
Everything is computed from the registered script's own outputs plus a second Yahoo read (pull2.json.gz: close, volume, splits, FX).
Usage: python3 -I cohortP_h_tests.py <registered script.py> <returns_2026-11-20.json> <per_holding.csv> <snapshot.json> <vendor_pull.json.gz> <pull2.json.gz> <out_dir> [--end 2026-11-20]
Choices NOT fixed by the protocol text (labelled in the output): one-sided bootstrap p-values (share of the 10,000 resamples on the wrong side of 0, +1/(N+1)),
BH family = the per-venue H2 and H3 tests, liquidity weight = mean close x volume over the 20 sessions up to 2026-10-20, EUR conversion at the vendor FX close of entry and exit date."""
import csv, gzip, importlib.util, json, math, random, sys, statistics
from datetime import date
from pathlib import Path
script, rep, per, snap, v1, v2, out = sys.argv[1:8]
END = sys.argv[sys.argv.index("--end") + 1] if "--end" in sys.argv else "2026-11-20"
ENTRY = "2026-10-20"
spec = importlib.util.spec_from_file_location("reg", script); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
N, SEED = m.BOOTSTRAP_N, m.BOOTSTRAP_SEED
R = json.loads(Path(rep).read_text()); S = json.loads(Path(snap).read_text())
A = json.loads(gzip.decompress(Path(v1).read_bytes()))["series"]; B = json.loads(gzip.decompress(Path(v2).read_bytes()))["series"]
snaph = {(h["market"], h["ticker"], h["side"]): h for h in S["holdings"]}
sup = json.loads(Path(snap).with_name(Path(snap).stem + "_entry_supplement.json").read_text())
suph = {(f["market"], f["ticker"], f["side"]): f for f in sup["fills"] if f.get("close") is not None and f.get("closeDate") == ENTRY}
MK = list(R["B_returns_priced_subset"]["markets"])
BM = {k: v for k, v in R["B_returns_priced_subset"]["markets"].items()}
CUR = {"US": "USD", "DE": "EUR", "FR": "EUR", "IT": "EUR", "NL": "EUR", "FI": "EUR", "ES": "EUR", "GB": "GBP", "SE": "SEK", "NO": "NOK"}
rows = []
for r in csv.DictReader(open(per, encoding="utf-8")):
    h = snaph[(r["market"], r["ticker"], r["side"])]
    f = suph.get((r["market"], r["ticker"], r["side"])) if h.get("entryClose") is None else None
    r["symbol"] = f["vendorSymbol"] if f else h.get("vendorSymbol")
    r["score"], r["evidence"], r["storedEntry"] = h["score"], h["evidenceStatus"], (f["close"] if f else h.get("entryClose"))
    r["ret"] = float(r["totalReturn"]) if r["status"] == "PRICED" else None
    rows.append(r)
priced = [r for r in rows if r["status"] == "PRICED"]

mean = lambda xs: sum(xs) / len(xs)
def wmean(pairs): return sum(w * x for x, w in pairs) / sum(w for _, w in pairs)
def pc(x): return None if x is None else round(100 * x, 3)

def groups_of(rs):
    g = {}
    for k in MK:
        b = [x for x in rs if x["market"] == k and x["side"] == "BUY"]; s = [x for x in rs if x["market"] == k and x["side"] == "SELL"]
        if b or s: g[k] = (b, s)
    return g

def h1(rs, weight=None, ret="ret"):
    """H1 by the registered bootstrap (unweighted) or the same scheme with weights."""
    g = groups_of(rs)
    if weight is None:
        res = m.bootstrap_spread({k: ([x[ret] for x in b], [x[ret] for x in s]) for k, (b, s) in g.items()})
    else:
        usable = {k: (b, s) for k, (b, s) in g.items() if b and s}
        rng = random.Random(SEED); res = {}
        wm = lambda xs: wmean([(x[ret], x[weight]) for x in xs])
        for k, (b, s) in usable.items():
            d = sorted(wm([rng.choice(b) for _ in b]) - wm([rng.choice(s) for _ in s]) for _ in range(N)); res[k] = (wm(b) - wm(s), d[int(.025 * N)], d[int(.975 * N) - 1])
        d = sorted(mean([wm([rng.choice(b) for _ in b]) - wm([rng.choice(s) for _ in s]) for b, s in usable.values()]) for _ in range(N))
        res["ALL"] = (mean([wm(b) - wm(s) for b, s in usable.values()]), d[int(.025 * N)], d[int(.975 * N) - 1])
    allr = res.get("ALL")
    return {"spreadPp": pc(allr[0]), "ci95Pp": [pc(allr[1]), pc(allr[2])], "supportedH1": allr[1] > 0, "venuesUsed": len(res) - 1,
            "nBuy": sum(len(b) for k, (b, s) in g.items() if k in res), "nSell": sum(len(s) for k, (b, s) in g.items() if k in res),
            "perVenueSpreadPp": {k: pc(v[0]) for k, v in res.items() if k != "ALL"}}

def bh(ps, q=.05):
    idx = sorted(range(len(ps)), key=lambda i: ps[i]); n = len(ps); adj = [None] * n; prev = 1.0
    for rank in range(n, 0, -1):
        i = idx[rank - 1]; prev = min(prev, ps[i] * n / rank); adj[i] = prev
    return adj

def h23(rs, weight=None, bench=None, ret="ret"):
    """Per venue: H2 BUY excess over benchmark > 0, H3 SELL excess < 0. Bootstrap within venue and side, fixed seed, p one-sided."""
    g = groups_of(rs); tests = []
    for k, (b, s) in g.items():
        bret = (bench or {}).get(k, BM[k]["benchmarkReturn"])
        for side, xs, sign in (("BUY", b, 1), ("SELL", s, -1)):
            if not xs or bret is None: continue
            rng = random.Random(SEED)
            f = (lambda ys: mean([y[ret] for y in ys])) if weight is None else (lambda ys: wmean([(y[ret], y[weight]) for y in ys]))
            e0 = f(xs) - bret; d = sorted(f([rng.choice(xs) for _ in xs]) - bret for _ in range(N))
            wrong = sum(1 for z in d if (z <= 0 if sign > 0 else z >= 0))
            tests.append({"market": k, "side": side, "hypothesis": "H2" if side == "BUY" else "H3", "n": len(xs), "tooSmall": min(len(b), len(s)) < m.MIN_PER_SIDE,
                          "excessPp": pc(e0), "ci95Pp": [pc(d[int(.025 * N)]), pc(d[int(.975 * N) - 1])], "p": (wrong + 1) / (N + 1)})
    for fam, sel in (("family12", lambda t: True), ("interpretable", lambda t: not t["tooSmall"])):
        for hyp in ("H2", "H3"):                       # BH within each family of 12 venues (H2 and H3 separately)
            sub = [t for t in tests if t["hypothesis"] == hyp and sel(t)]; adj = bh([t["p"] for t in sub])
            for t, a in zip(sub, adj): t[f"pBH_{fam}"] = round(a, 4); t[f"supportedBH_{fam}"] = a <= .05
    for t in tests: t["p"] = round(t["p"], 4)
    return tests

def eqv(rs, bench=None, ret="ret"):
    """Equal-venue mean excess return over the benchmark, BUY (H2) and SELL (H3): bootstrap within venue and side, one RNG stream, seed 20261020."""
    g = groups_of(rs); out = {}
    for side, idx in (("BUY", 0), ("SELL", 1)):
        us = {k: v[idx] for k, v in g.items() if v[idx]}; bn = lambda k: (bench or {}).get(k, BM[k]["benchmarkReturn"])
        rng = random.Random(SEED)
        pt = mean([mean([x[ret] for x in xs]) - bn(k) for k, xs in us.items()])
        d = sorted(mean([mean([rng.choice(xs)[ret] for _ in xs]) - bn(k) for k, xs in us.items()]) for _ in range(N))
        wrong = sum(1 for z in d if (z <= 0 if side == "BUY" else z >= 0))
        out[side] = {"venues": len(us), "excessPp": pc(pt), "ci95Pp": [pc(d[int(.025 * N)]), pc(d[int(.975 * N) - 1])], "pOneSided": round((wrong + 1) / (N + 1), 4)}
    return out

def evaluate(rs, weight=None, bench=None, ret="ret", tests=True):
    o = {"h1": h1(rs, weight, ret)}
    if tests:
        o["h2h3"] = h23(rs, weight, bench, ret); o["equalVenueExcess"] = eqv(rs, bench, ret)
        o["h2significantVenues"] = [t["market"] for t in o["h2h3"] if t["hypothesis"] == "H2" and t.get("supportedBH_family12")]
        o["h3significantVenues"] = [t["market"] for t in o["h2h3"] if t["hypothesis"] == "H3" and t.get("supportedBH_family12")]
    return o

# ---- liquidity weights and FX ----
def sess_before(sym, d, n=20):
    ds = sorted(x for x in B.get(sym, {}).get("rows", {}) if x <= d)[-n:]
    return [B[sym]["rows"][x] for x in ds]
for r in rows:
    vs = sess_before(r["symbol"], ENTRY) if r["symbol"] in B else []
    r["liq"] = mean([c * (v or 0) for c, v in vs]) if vs else 0.0
def fx(cur, d):
    if cur == "EUR": return 1.0
    ser = B[f"EUR{cur}=X"]["rows"]; ds = sorted(x for x in ser if x <= d); return 1.0 / ser[ds[-1]][0]   # EUR per local unit
for r in priced:
    cur = CUR[r["market"].split(":")[0]]; r["cur"] = cur
    r["ret_eur"] = (1 + r["ret"]) * fx(cur, r["exitDate"]) / fx(cur, ENTRY) - 1
bench_eur = {}
for k in MK:
    cur = CUR[k.split(":")[0]]; bench_eur[k] = (1 + BM[k]["benchmarkReturn"]) * fx(cur, END) / fx(cur, ENTRY) - 1

res = {"end": END, "choicesNotInProtocol": __doc__.split("Choices NOT fixed by the protocol text (labelled in the output): ")[1].strip(),
       "tooSmallVenues": [k for k in MK if min(BM[k]["BUY"]["withData"], BM[k]["SELL"]["withData"]) < m.MIN_PER_SIDE]}
res["registered"] = evaluate(priced)
# registered sensitivities
res["sens_a_without_german_venues"] = evaluate([r for r in priced if not r["market"].startswith("DE:")])
res["sens_a_german_venues_only"] = evaluate([r for r in priced if r["market"].startswith("DE:")], tests=False) if len({r["side"] for r in priced if r["market"].startswith("DE:")}) else None
warn = [r for r in priced if r["side"] == "SELL" and r["evidence"] != "PASS"]
res["sens_b_sell_without_evidence_warn_block"] = {"removed": [f'{r["market"]} {r["ticker"]} {r["evidence"]}' for r in warn], **evaluate([r for r in priced if r not in warn])}
drift = set(R["entryDriftOver2pct"])   # tickers
res["sens_c_without_entry_drift_over_2pct"] = {"removed": len([r for r in priced if r["ticker"] in drift]), **evaluate([r for r in priced if r["ticker"] not in drift])}
lw = [r for r in priced if r["liq"] > 0]
res["sens_d_liquidity_weighted"] = {"rowsWithoutVolumeDropped": len(priced) - len(lw), **evaluate(lw, weight="liq")}
# IC: per-venue Spearman(score, return), venue-equal mean, bootstrap over holdings within venue
def rank(xs):
    o = sorted(range(len(xs)), key=lambda i: xs[i]); rk = [0.0] * len(xs); i = 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and xs[o[j + 1]] == xs[o[i]]: j += 1
        for t in range(i, j + 1): rk[o[t]] = (i + j) / 2 + 1
        i = j + 1
    return rk
def spearman(p):
    a, b = rank([x[0] for x in p]), rank([x[1] for x in p]); ma, mb = mean(a), mean(b)
    sa, sb = math.sqrt(sum((x - ma) ** 2 for x in a)), math.sqrt(sum((x - mb) ** 2 for x in b))
    return 0.0 if sa == 0 or sb == 0 else sum((x - ma) * (y - mb) for x, y in zip(a, b)) / (sa * sb)
def ic(rs, ret="ret"):
    ven = {k: [(x["score"], x[ret]) for x in rs if x["market"] == k] for k in MK}; ven = {k: v for k, v in ven.items() if len(v) >= m.MIN_PER_SIDE}
    rng = random.Random(SEED); point = mean([spearman(v) for v in ven.values()])
    d = sorted(mean([spearman([rng.choice(v) for _ in v]) for v in ven.values()]) for _ in range(N))
    return {"meanSpearmanIC": round(point, 4), "ci95": [round(d[int(.025 * N)], 4), round(d[int(.975 * N) - 1], 4)], "venuesUsed": len(ven),
            "perVenue": {k: round(spearman(v), 4) for k, v in ven.items()}}
res["ic"] = ic(priced)
res["eur_normalised"] = evaluate(priced, bench=bench_eur, ret="ret_eur")

# ---- post hoc audit of every holding (not registered) ----
def near(x, target, tol=.15): return x > 0 and abs(math.log(x / target)) < math.log(1 + tol)
def powers(x): return any(near(x, 10 ** k) or near(1 / x, 10 ** k) for k in (1, 2, 3)) if x > 0 else False
audit = []
for r in rows:
    a = {"market": r["market"], "side": r["side"], "ticker": r["ticker"], "symbol": r["symbol"], "evidence": r["evidence"], "status": r["status"], "registeredReturnPct": pc(r["ret"]), "flags": [], "info": []}
    if r["status"] != "PRICED":
        a["decision"] = "NOT PRICED" if "duplicate" not in r["reason"] else "DUPLICATE (not counted)"; a["why"] = r["reason"]; audit.append(a); continue
    s1 = A[r["symbol"]]["close"]; s2 = B.get(r["symbol"], {"rows": {}, "splits": {}}); ed, xd = ENTRY, r["exitDate"]
    E = float(r["entryClose"]); X = s1.get(xd)
    days = sorted(d for d in s1 if ed <= d <= xd); cl = [s1[d] for d in days]
    vol = {d: s2["rows"][d][1] for d in s2["rows"] if ed <= d <= xd}; hasvol = bool(vol) and any(v for v in vol.values())
    Ef = s2["rows"].get(ed, [None])[0]; Xf = s2["rows"].get(xd, [None])[0]
    a.update({"entryClose": E, "exitDate": xd, "exitClose": X, "entryClose_2ndRead": Ef, "exitClose_2ndRead": Xf, "sessionsWithVolume": sum(1 for v in vol.values() if v), "sessions": len(vol)})
    # R1 unadjusted split: second read says the archived entry/exit differs by the split factor
    for d, (num, den) in s2["splits"].items():
        if ed < d <= xd:
            fac = den / num
            for lab, p, q in (("entry", E, Ef), ("exit", X, Xf)):
                if q and (near(p / q, fac, .25) or near(q / p, fac, .25)) and not near(p / q, 1, .1):
                    a["flags"].append(f"UNADJUSTED_SPLIT: split {num:g}:{den:g} on {d}; archived {lab} close {p:.4g} vs second read {q:.4g}")
    # R2 unit flip: day-to-day jump by 10^k and (reversal within 10 sessions or most sessions without volume)
    for i in range(1, len(cl)):
        q = cl[i] / cl[i - 1] if cl[i - 1] > 0 else 0
        if powers(q):
            rev = any(near(cl[j] / cl[j - 1], 1 / q, .15) for j in range(i + 1, min(len(cl), i + 11)) if cl[j - 1] > 0)
            zv = hasvol and sum(1 for v in vol.values() if not v) >= 0.5 * len(vol)
            if rev or zv or not hasvol and False:
                a["flags"].append(f"UNIT_FLIP: close x{q:.4g} on {days[i]}" + (" and reverses" if rev else "") + (" with no volume on most sessions" if zv else "")); break
            a["info"].append(f"x{q:.3g} jump on {days[i]} kept: traded with volume and no reversal" if hasvol else f"x{q:.3g} jump on {days[i]}: volume unavailable, cannot confirm")
    # R3 unit disagreement with the second read
    for lab, p, q in (("entry", E, Ef), ("exit", X, Xf)):
        if q and p and powers(p / q) and not any(f.startswith("UNIT_FLIP") for f in a["flags"]): a["flags"].append(f"UNIT_DISAGREES_WITH_2ND_READ: {lab} {p:.4g} vs {q:.4g}")
    # R4 stale quote: no volume on the exit session and on the 4 sessions before it
    last5 = [vol.get(d) for d in sorted(vol)[-5:]]
    if hasvol and len(last5) == 5 and not any(last5) and vol.get(xd) is not None and not any(f.startswith("UNIT_FLIP") for f in a["flags"]): a["flags"].append("STALE_QUOTE_EXIT: no volume on the last 5 sessions up to the exit")
    if not vol: a["info"].append("second read has no bars in the window: volume/splits not checkable")
    # info flags (kept)
    if r["storedEntry"] and abs(E / r["storedEntry"] - 1) > .02: a["info"].append(f"entry differs {100*(E/r['storedEntry']-1):+.1f}% from the stored 20 Oct close (registered sensitivity c)")
    for lab, p, q in (("entry", E, Ef), ("exit", X, Xf)):
        if p and q and abs(p / q - 1) > .02 and not any(lab in f for f in a["flags"]): a["info"].append(f"{lab} close differs {100*(p/q-1):+.1f}% from the second read (vendor restatement)")
    if r["ret"] > 2 or r["ret"] < -.9: a["info"].append(f"extreme return {100*r['ret']:+.0f}%" + ("" if a["flags"] else ": no rule fired, kept"))
    if r["exitFlag"]: a["info"].append("exit flagged last_close_before_delisting (registered)")
    a["decision"] = "FLAGGED (excluded in rerun)" if a["flags"] else "KEPT"
    a["why"] = "; ".join(a["flags"] + a["info"]) if (a["flags"] or a["info"]) else "no rule fired; entry and exit agree with the second read" if (Ef and Xf) else "no rule fired; no second read at entry/exit"
    audit.append(a)
flagged = {(a["market"], a["ticker"], a["side"]) for a in audit if a["decision"].startswith("FLAGGED")}
clean = [r for r in priced if (r["market"], r["ticker"], r["side"]) not in flagged]
unitkeys = {(a["market"], a["ticker"], a["side"]) for a in audit if any(f.startswith(("UNADJUSTED_SPLIT", "UNIT_")) for f in a["flags"])}
three = {("GB:LSE", "GVMH", "SELL"), ("GB:LSE", "PDL", "SELL"), ("US:NASDAQ", "NUWE", "SELL")}
without3 = [r for r in priced if (r["market"], r["ticker"], r["side"]) not in three]
unit_only = [r for r in priced if (r["market"], r["ticker"], r["side"]) not in unitkeys]
res["posthoc"] = {"label": "POST HOC, not registered", "rule": "UNADJUSTED_SPLIT, UNIT_FLIP (x10/x100/x1000 jump with reversal or no volume), UNIT_DISAGREES_WITH_2ND_READ, STALE_QUOTE_EXIT; same rules for BUY and SELL; everything else kept",
                  "rowsExamined": len(audit), "priced": len(priced), "flagged": sorted(f"{k[0]} {k[1]} {k[2]}" for k in flagged),
                  "flaggedBySide": {s: sum(1 for k in flagged if k[2] == s) for s in ("BUY", "SELL")}, "rerunExcludingFlagged": evaluate(clean),
                  "rerunWithoutGVMH_PDL_NUWE": evaluate(without3),
                  "unitErrorRowsOnly": sorted(f"{k[0]} {k[1]} {k[2]}" for k in unitkeys), "rerunExcludingUnitAndSplitErrorsOnly": evaluate(unit_only),
                  "rerun_sens_a_without_german": evaluate([r for r in clean if not r["market"].startswith("DE:")], tests=False),
                  "rerun_eur": evaluate(clean, bench=bench_eur, ret="ret_eur", tests=False), "rerun_ic": ic(clean)}
outp = Path(out); outp.mkdir(parents=True, exist_ok=True)
(outp / "cohortP_1m_2026-11-20_tests.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
keys = ["market", "side", "ticker", "symbol", "evidence", "status", "decision", "registeredReturnPct", "entryClose", "entryClose_2ndRead", "exitDate", "exitClose", "exitClose_2ndRead", "sessions", "sessionsWithVolume", "why"]
with open(outp / "cohortP_1m_2026-11-20_posthoc_audit.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=keys, extrasaction="ignore"); w.writeheader(); w.writerows(audit)
print(json.dumps({"registered": res["registered"]["h1"], "flagged": res["posthoc"]["flagged"], "clean": res["posthoc"]["rerunExcludingFlagged"]["h1"]}, indent=1))
