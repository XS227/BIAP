"""Independent re-implementation of the Cohort P one-month returns and tests.

Written from the documented rules (docstring of the registered script at 5f60385 and the evaluation report). It imports NO study code.
It reads the archived vendor data offline and never writes outside the directory given on the command line.

Usage: python independent.py <repo root> <output dir>
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import json
import math
import random
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np

ENTRY, SEED, N = "2026-10-20", 20261020, 10_000
EXPECTED = {  # sha256 of the raw bytes, from the repository's own checksum files and run_registered.py
    "research/paper_portfolio_2026-10-20.json": "0bd9066eb980d9293566c2cb682dce579f6d6fbf15e102eeb341e2e7e52621a1",
}
BENCH = {"US:NASDAQ": "^IXIC", "US:NYSE": "^NYA", "GB:LSE": "^FTAS", "IT:EURONEXT_MILAN": "FTSEMIB.MI", "SE:NASDAQ_STOCKHOLM": "^OMXSPI",
         "NO:EURONEXT_OSLO": "OSEBX.OL", "DE:XETRA": "^GDAXI", "DE:FRANKFURT": "^GDAXI", "FR:EURONEXT_PARIS": "^FCHI",
         "NL:EURONEXT_AMSTERDAM": "^AEX", "FI:NASDAQ_HELSINKI": "^OMXH25", "ES:BME_MADRID": "^IBEX"}
CUR = {"US": "USD", "DE": "EUR", "FR": "EUR", "IT": "EUR", "NL": "EUR", "FI": "EUR", "ES": "EUR", "GB": "GBP", "SE": "SEK", "NO": "NOK"}
SIX = [("DE:FRANKFURT", "TLIK"), ("GB:LSE", "EGY"), ("GB:LSE", "GVMH"), ("GB:LSE", "PDL"), ("US:NASDAQ", "NUWE"), ("US:NASDAQ", "TGHL")]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def weekdays_after(a: str, b: str) -> int:
    d, end, n = date.fromisoformat(a), date.fromisoformat(b), 0
    while d < end:
        d += timedelta(days=1)
        n += d.weekday() < 5
    return n


class Study:
    def __init__(self, root: Path):
        self.root = root
        ev = root / "research/evaluations/cohortP_1m_2026-11-20_inputs"
        self.snap = json.loads((root / "research/paper_portfolio_2026-10-20.json").read_bytes())
        self.sup = json.loads((root / "research/paper_portfolio_2026-10-20_entry_supplement.json").read_bytes())
        self.isin = json.loads((root / "research/paper_portfolio_2026-10-20_isin_map.json").read_bytes())
        self.pull = json.loads(gzip.decompress((ev / "vendor_pull.json.gz").read_bytes()))["series"]
        self.pull2 = json.loads(gzip.decompress((ev / "pull2.json.gz").read_bytes()))["series"]
        snap_sha = sha(root / "research/paper_portfolio_2026-10-20.json")
        assert snap_sha == EXPECTED["research/paper_portfolio_2026-10-20.json"], "frozen snapshot hash mismatch: STOP"
        assert self.sup["snapshotSha256"] == snap_sha and self.isin["snapshotSha256"] == snap_sha
        self.venues = [k for k, v in self.snap["markets"].items() if "benchmark" in v]

    # ------------------------------------------------------------------ per-stock returns
    def rows(self, end: str) -> list[dict]:
        fills = {(f["market"], f["ticker"], f["side"]): f for f in self.sup["fills"] if f.get("close") is not None and f.get("closeDate") == ENTRY}
        isin_of = {(e["market"], e["ticker"], e["side"]): e.get("isin") for e in self.isin["entries"]}
        rows = []
        for h in self.snap["holdings"]:
            key = (h["market"], h["ticker"], h["side"])
            symbol, stored = h.get("vendorSymbol"), h.get("entryClose")
            if stored is None and key in fills:
                symbol, stored = fills[key]["vendorSymbol"], fills[key]["close"]
            rows.append({"market": h["market"], "country": h["country"], "ticker": h["ticker"], "side": h["side"], "symbol": symbol, "stored": stored,
                         "isin": isin_of.get(key), "score": h["score"], "evidence": h["evidenceStatus"]})
        # one economic position per (ISIN, side) across venues: keep the first venue, in snapshot order, that has an entry price
        groups: dict = {}
        for r in sorted(rows, key=lambda r: self.venues.index(r["market"])):
            if r["isin"]:
                groups.setdefault((r["isin"], r["side"]), []).append(r)
        for group in groups.values():
            if len({r["market"] for r in group}) > 1:
                keep = next((r for r in group if r["stored"] is not None), group[0])
                for r in group:
                    r["duplicate"] = r["market"] != keep["market"]
        for r in rows:
            r.setdefault("duplicate", False)
            series = self.pull.get(r["symbol"] or "", {"close": {}, "dividends": {}})
            entry = series["close"].get(ENTRY) or r["stored"]
            after = sorted(d for d in series["close"] if ENTRY < d <= end)
            r.update(entry=entry, ret=None, exit=None, exit_date=None, dividends=0.0, delisted=False,
                     drift=bool(r["stored"] and series["close"].get(ENTRY) and abs(series["close"][ENTRY] / r["stored"] - 1) > 0.02))
            if not entry or entry <= 0:
                r["status"] = "NO_ENTRY"
            elif not after:
                r["status"] = "NO_EXIT"
            else:
                last = after[-1]
                r["delisted"] = weekdays_after(last, end) > 5
                upto = end if r["delisted"] else last
                div = sum(a for d, a in series["dividends"].items() if ENTRY < d <= upto)
                r.update(status="PRICED", exit=series["close"][last], exit_date=last, dividends=div, ret=(series["close"][last] + div) / entry - 1)
        return rows

    def benchmarks(self, end: str) -> dict[str, float]:
        out = {}
        for venue in self.venues:
            c = self.pull[BENCH[venue]]["close"]
            last = max(d for d in c if ENTRY < d <= end)
            out[venue] = c[last] / c[ENTRY] - 1
        return out


def counted(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r["status"] == "PRICED" and not r["duplicate"]]


def baskets(rows: list[dict], venues: list[str], ret: str = "ret", weight: str | None = None):
    """[(venue, buy returns, buy weights, sell returns, sell weights)] for venues that have both sides."""
    out = []
    for v in venues:
        sides = []
        for side in ("BUY", "SELL"):
            xs = [r for r in rows if r["market"] == v and r["side"] == side]
            sides += [np.array([r[ret] for r in xs], float), np.array([r[weight] for r in xs], float) if weight else np.ones(len(xs))]
        if len(sides[0]) and len(sides[2]):
            out.append((v, *sides))
    return out


def point(x, w):
    return float(np.sum(x * w) / np.sum(w))


def draws(rng: np.random.Generator, x, w, n=N) -> np.ndarray:
    idx = rng.integers(0, len(x), size=(n, len(x)))
    return np.sum(x[idx] * w[idx], axis=1) / np.sum(w[idx], axis=1)


def ci(d: np.ndarray) -> list[float]:
    s = np.sort(d)
    return [float(s[int(0.025 * len(s))]), float(s[int(0.975 * len(s)) - 1])]


def h1(rows, venues, ret="ret", weight=None, seed=SEED) -> dict:
    b = baskets(rows, venues, ret, weight)
    rng = np.random.default_rng(seed)
    mat = np.stack([draws(rng, bx, bw) - draws(rng, sx, sw) for _, bx, bw, sx, sw in b])
    per = {v: point(bx, bw) - point(sx, sw) for v, bx, bw, sx, sw in b}
    lo, hi = ci(mat.mean(axis=0))
    return {"spread": float(np.mean(list(per.values()))), "lo": lo, "hi": hi, "supported": lo > 0, "venues": len(b),
            "nBuy": int(sum(len(x[1]) for x in b)), "nSell": int(sum(len(x[3]) for x in b)), "perVenue": per,
            "venueCi": {x[0]: ci(mat[i]) for i, x in enumerate(b)}, "positiveVenues": sum(v > 0 for v in per.values())}


def bh(p: list[float]) -> list[float]:
    order, m, prev, adj = np.argsort(p, kind="stable"), len(p), 1.0, [0.0] * len(p)
    for rank in range(m, 0, -1):
        i = int(order[rank - 1])
        prev = min(prev, p[i] * m / rank)
        adj[i] = prev
    return adj


def h23(rows, venues, bench, ret="ret", weight=None, seed=SEED) -> list[dict]:
    rng, tests = np.random.default_rng(seed + 1), []
    for v, bx, bw, sx, sw in baskets(rows, venues, ret, weight):
        for hyp, x, w, sign in (("H2", bx, bw, 1), ("H3", sx, sw, -1)):
            d = draws(rng, x, w) - bench[v]
            wrong = int(np.sum(d <= 0) if sign > 0 else np.sum(d >= 0))
            lo, hi = ci(d)
            tests.append({"venue": v, "h": hyp, "n": len(x), "excess": point(x, w) - bench[v], "lo": lo, "hi": hi, "p": (wrong + 1) / (N + 1),
                          "small": min(len(bx), len(sx)) < 10})
    for hyp in ("H2", "H3"):
        fam = [t for t in tests if t["h"] == hyp]
        for t, a in zip(fam, bh([t["p"] for t in fam])):
            t["pBH"], t["sig"] = a, a <= 0.05
    return tests


def equal_venue_excess(rows, venues, bench, ret="ret", seed=SEED) -> dict:
    rng, out = np.random.default_rng(seed + 2), {}
    for hyp, side in (("H2", "BUY"), ("H3", "SELL")):
        groups = [(v, np.array([r[ret] for r in rows if r["market"] == v and r["side"] == side], float)) for v in venues]
        groups = [(v, x) for v, x in groups if len(x)]
        mat = np.stack([draws(rng, x, np.ones(len(x))) - bench[v] for v, x in groups])
        lo, hi = ci(mat.mean(axis=0))
        out[hyp] = {"excess": float(np.mean([x.mean() - bench[v] for v, x in groups])), "lo": lo, "hi": hi, "venues": len(groups)}
    return out


def pooled_table(rows, venues, bench) -> list[dict]:
    out = []
    for v in venues:
        b = [r["ret"] for r in rows if r["market"] == v and r["side"] == "BUY"]
        s = [r["ret"] for r in rows if r["market"] == v and r["side"] == "SELL"]
        bm, sm = (float(np.mean(b)) if b else None), (float(np.mean(s)) if s else None)
        out.append({"venue": v, "nBuy": len(b), "nSell": len(s), "buy": bm, "sell": sm, "bench": bench[v],
                    "spread": None if bm is None or sm is None else bm - sm})
    return out


# ---------------------------------------------------------------------- same resampling order as a plain Python Mersenne Twister
def h1_python_order(rows, venues) -> dict:
    """A second own implementation using random.Random(SEED): first 10 000 draws venue by venue, then 10 000 pooled draws.
    This is only to show how much of any interval difference comes from the random generator and the order of resampling."""
    b = [(v, bx.tolist(), sx.tolist()) for v, bx, _, sx, _ in baskets(rows, venues)]
    rng = random.Random(SEED)
    avg = lambda xs: sum(xs) / len(xs)
    for _, bx, sx in b:
        for _ in range(N):
            _ = [rng.choice(bx) for _ in bx]
            _ = [rng.choice(sx) for _ in sx]
    pooled = sorted(avg([avg([rng.choice(bx) for _ in bx]) - avg([rng.choice(sx) for _ in sx]) for _, bx, sx in b]) for _ in range(N))
    return {"spread": avg([avg(bx) - avg(sx) for _, bx, sx in b]), "lo": pooled[int(0.025 * N)], "hi": pooled[int(0.975 * N) - 1]}


# ---------------------------------------------------------------------- supplementary (not registered)
def country_bootstraps(rows, venues, seed=SEED) -> dict:
    b = baskets(rows, venues)
    spreads = {v: point(bx, bw) - point(sx, sw) for v, bx, bw, sx, sw in b}
    countries = sorted({v.split(":")[0] for v in spreads})
    members = {c: [v for v in spreads if v.startswith(c + ":")] for c in countries}
    rng = np.random.default_rng(seed + 3)
    pick = rng.integers(0, len(countries), size=(N, len(countries)))
    cluster = np.array([np.mean([spreads[v] for i in row for v in members[countries[i]]]) for row in pick])
    stock = {v: draws(rng, bx, bw) - draws(rng, sx, sw) for v, bx, bw, sx, sw in b}
    hier = np.array([np.mean([stock[v][k] for i in row for v in members[countries[i]]]) for k, row in enumerate(pick)])
    loo = {v: float(np.mean([s for u, s in spreads.items() if u != v])) for v in spreads}
    loco = {c: float(np.mean([s for u, s in spreads.items() if not u.startswith(c + ":")])) for c in countries}
    allb = np.array([r["ret"] for r in rows if r["side"] == "BUY"])
    alls = np.array([r["ret"] for r in rows if r["side"] == "SELL"])
    stock_level = draws(rng, allb, np.ones(len(allb))) - draws(rng, alls, np.ones(len(alls)))
    med = [float(np.median(bx) - np.median(sx)) for _, bx, _, sx, _ in b]
    lo_q, hi_q = np.quantile(np.concatenate([allb, alls]), [0.01, 0.99])
    wins = [float(np.clip(bx, lo_q, hi_q).mean() - np.clip(sx, lo_q, hi_q).mean()) for _, bx, _, sx, _ in b]
    point_all = float(np.mean(list(spreads.values())))
    return {"countryCluster": {"spread": point_all, "lo": ci(cluster)[0], "hi": ci(cluster)[1], "clusters": len(countries)},
            "hierarchical": {"spread": point_all, "lo": ci(hier)[0], "hi": ci(hier)[1], "clusters": len(countries)},
            "stockLevelPooled": {"spread": float(allb.mean() - alls.mean()), "lo": ci(stock_level)[0], "hi": ci(stock_level)[1]},
            "medianOfMedians": float(np.mean(med)), "winsorised1pct": float(np.mean(wins)), "leaveOneVenueOut": loo, "leaveOneCountryOut": loco}


def spearman(a, b) -> float:
    def rank(x):                                       # average ranks for ties
        _, inv, cnt = np.unique(x, return_inverse=True, return_counts=True)
        return (np.cumsum(cnt) - (cnt - 1) / 2)[inv]
    ra, rb = rank(np.asarray(a)), rank(np.asarray(b))
    ra, rb = ra - ra.mean(), rb - rb.mean()
    den = math.sqrt(float((ra ** 2).sum() * (rb ** 2).sum()))
    return float((ra * rb).sum() / den) if den else 0.0


def ic(rows, venues) -> dict:
    groups = {v: ([r["score"] for r in rows if r["market"] == v], [r["ret"] for r in rows if r["market"] == v]) for v in venues}
    groups = {v: g for v, g in groups.items() if len(g[0]) >= 10}
    rng = np.random.default_rng(SEED + 4)
    mat = []
    for s, r in groups.values():
        s, r = np.array(s), np.array(r)
        idx = rng.integers(0, len(s), size=(N, len(s)))
        mat.append([spearman(s[i], r[i]) for i in idx])
    lo, hi = ci(np.mean(np.array(mat), axis=0))
    return {"ic": float(np.mean([spearman(s, r) for s, r in groups.values()])), "lo": lo, "hi": hi, "venues": len(groups)}
