"""Price checks of every counted holding. Independent of the study's audit code.

Usage: python price_audit.py <repo root> <directory with Nasdaq historical JSON files, may be empty> <output json>
The Nasdaq files are not redistributed; fetch_nasdaq.py recreates them."""
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import independent as I  # noqa: E402

root, nq, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
S = I.Study(root)
rows = I.counted(S.rows("2026-11-20"))
hold = {(h["market"], h["ticker"], h["side"]): h for h in S.snap["holdings"]}
result = {"ledger": [], "screen": [], "nasdaq": []}
for r in rows:
    k = (r["market"], r["ticker"], r["side"])
    h, pull2 = hold[k], S.pull2.get(r["symbol"], {"rows": {}, "splits": {}})
    # 1. entry against the exchange-sourced price stored in the frozen snapshot
    lp, ld = h.get("ledgerPrice"), h.get("ledgerPriceDate")
    scale = h.get("vendorPriceScale") or 1.0
    ratio = (r["entry"] * scale) / lp if lp else None
    result["ledger"].append({"key": k, "ratio": ratio, "ledgerDate": ld, "ret": r["ret"]})
    # 2. rule-free anomaly screen on the archived series
    c = S.pull[r["symbol"]]["close"]
    days = sorted(d for d in c if I.ENTRY <= d <= r["exit_date"])
    jumps = [(days[i], c[days[i]] / c[days[i - 1]]) for i in range(1, len(days)) if c[days[i - 1]] > 0 and not 1 / 5 < c[days[i]] / c[days[i - 1]] < 5]
    vol = {d: v[1] for d, v in pull2["rows"].items() if I.ENTRY <= d <= r["exit_date"]}
    result["screen"].append({"key": k, "ret": r["ret"], "bigJumps": jumps, "splits": {d: v for d, v in pull2["splits"].items() if d > I.ENTRY},
                             "divYield": r["dividends"] / r["entry"], "entryVolume": vol.get(I.ENTRY), "exitVolume": vol.get(r["exit_date"]),
                             "zeroVolumeShare": (sum(not v for v in vol.values()) / len(vol)) if vol else None})
    # 3. US lines against Nasdaq's historical endpoint (split-adjusted on both dates, so the ratio is comparable)
    if r["country"] == "US":
        f = nq / (r["ticker"].replace("/", "_") + ".json")
        table = ((json.loads(f.read_text()).get("data") or {}).get("tradesTable") or {}).get("rows") if f.exists() else None
        if not table:
            result["nasdaq"].append({"key": k, "status": "NOT_AVAILABLE"})
            continue
        px = {datetime.strptime(x["date"], "%m/%d/%Y").date().isoformat(): float(x["close"].replace("$", "").replace(",", "")) for x in table}
        after = sorted(d for d in px if I.ENTRY < d <= "2026-11-20")
        if I.ENTRY not in px or not after:
            result["nasdaq"].append({"key": k, "status": "NOT_AVAILABLE"})
            continue
        mine, theirs = r["exit"] / r["entry"] - 1, px[after[-1]] / px[I.ENTRY] - 1
        result["nasdaq"].append({"key": k, "status": "COMPARED", "vendorPriceReturn": mine, "nasdaqPriceReturn": theirs, "diffPp": (mine - theirs) * 100,
                                 "exitDateNasdaq": after[-1], "exitDateVendor": r["exit_date"]})

# effect of using Nasdaq price returns where available (post hoc)
nret = {tuple(x["key"]): x["nasdaqPriceReturn"] for x in result["nasdaq"] if x["status"] == "COMPARED"}
alt = [dict(r, ret=(nret[(r["market"], r["ticker"], r["side"])] + r["dividends"] / r["entry"]) if (r["market"], r["ticker"], r["side"]) in nret else r["ret"]) for r in rows]
fix = {("GB:LSE", "GVMH"): 0.0, ("GB:LSE", "PDL"): 2.30 / 3.0 - 1, ("US:NASDAQ", "NUWE"): 3.41 / 4.9455 - 1}
corrected = [dict(r, ret=fix.get((r["market"], r["ticker"]), r["ret"])) for r in rows]
without = [r for r in rows if (r["market"], r["ticker"]) not in fix]
for name, data in (("us_from_nasdaq", alt), ("three_confirmed_errors_corrected", corrected), ("three_confirmed_errors_excluded", without),
                   ("corrected_three_and_us_from_nasdaq", [dict(r, ret=fix.get((r["market"], r["ticker"]), a["ret"])) for r, a in zip(rows, alt)])):
    h = I.h1(data, S.venues)
    bench = S.benchmarks("2026-11-20")
    e = I.equal_venue_excess(data, S.venues, bench)
    t = I.h23(data, S.venues, bench)
    result[name] = {"spread": h["spread"] * 100, "lo": h["lo"] * 100, "hi": h["hi"] * 100, "positiveVenues": h["positiveVenues"],
                    "h2": {k: e["H2"][k] * 100 for k in ("excess", "lo", "hi")}, "h3": {k: e["H3"][k] * 100 for k in ("excess", "lo", "hi")},
                    "h2sig": [x["venue"] for x in t if x["h"] == "H2" and x["sig"]], "h3sig": [x["venue"] for x in t if x["h"] == "H3" and x["sig"]]}
out.write_text(json.dumps(result, indent=1))

led = [x for x in result["ledger"] if x["ratio"]]
print("ledger compared", len(led), "of", len(rows))
for lab, lo, hi in (("within 2%", .98, 1.02), ("within 10%", .9, 1.1)):
    print(" ", lab, sum(lo <= x["ratio"] <= hi for x in led))
print(" outside 10%:", [(x["key"][0], x["key"][1], round(x["ratio"], 3), x["ledgerDate"]) for x in led if not .9 <= x["ratio"] <= 1.1])
sc = result["screen"]
print("jumps >=5x:", [(x["key"][1], [(d, round(q, 3)) for d, q in x["bigJumps"]][:2]) for x in sc if x["bigJumps"]])
print("splits after entry:", [(x["key"][1], x["splits"], round(x["ret"] * 100, 1)) for x in sc if x["splits"]])
print("abs ret>60%:", [(x["key"][0], x["key"][1], x["key"][2], round(x["ret"] * 100)) for x in sc if abs(x["ret"]) > .6])
print("div yield>5%:", [(x["key"][1], round(x["divYield"] * 100, 1)) for x in sc if x["divYield"] > .05])
n = result["nasdaq"]; cm = [x for x in n if x["status"] == "COMPARED"]
print("nasdaq compared", len(cm), "of", len(n), "| within 0.5pp", sum(abs(x["diffPp"]) <= .5 for x in cm), "| within 2pp", sum(abs(x["diffPp"]) <= 2 for x in cm))
print(" differ >2pp:", [(x["key"][1], x["key"][2], round(x["vendorPriceReturn"] * 100, 1), round(x["nasdaqPriceReturn"] * 100, 1)) for x in cm if abs(x["diffPp"]) > 2])
print(" not available:", [x["key"][1] for x in n if x["status"] != "COMPARED"])
for k in ("us_from_nasdaq", "three_confirmed_errors_corrected", "three_confirmed_errors_excluded", "corrected_three_and_us_from_nasdaq"):
    v = result[k]; print(k, [round(v[a], 2) for a in ("spread", "lo", "hi")], "H2", [round(v["h2"][a], 2) for a in ("excess", "lo", "hi")], "H3", [round(v["h3"][a], 2) for a in ("excess", "lo", "hi")], v["h2sig"], len(v["h3sig"]))
