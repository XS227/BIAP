"""Runs the independent reproduction, compares it with the archived results and writes results.json, 03 and 04.

Usage: python run_validation.py <repo root> <output dir>"""
import csv
import json
import sys
from pathlib import Path

import numpy as np
from openpyxl import Workbook
from openpyxl.styles import Font

sys.path.insert(0, str(Path(__file__).parent))
import independent as I  # noqa: E402

root, out = Path(sys.argv[1]), Path(sys.argv[2])
S = I.Study(root)
V = S.venues
ev = root / "research/evaluations"
arch = json.loads((ev / "cohortP_1m_2026-11-20.json").read_text())
tests = json.loads((ev / "cohortP_1m_2026-11-20_tests.json").read_text())
per_arch = {(r["market"], r["ticker"], r["side"]): r for r in csv.DictReader(open(ev / "cohortP_1m_2026-11-20_inputs/per_holding.csv"))}
audit = list(csv.DictReader(open(ev / "cohortP_1m_2026-11-20_posthoc_audit.csv")))
key = lambda r: (r["market"], r["ticker"], r["side"])

rows = S.rows("2026-11-20")
priced = I.counted(rows)
bench = S.benchmarks("2026-11-20")
R = {"counts": {"decisions": len(rows), "BUY": sum(r["side"] == "BUY" for r in rows), "SELL": sum(r["side"] == "SELL" for r in rows),
                "venues": len(V), "countries": len({v.split(":")[0] for v in V}), "duplicates": sum(r["duplicate"] for r in rows),
                "priced": sum(r["status"] == "PRICED" for r in rows), "notPriced": sum(r["status"] != "PRICED" for r in rows),
                "countedBUY": sum(r["side"] == "BUY" for r in priced), "countedSELL": sum(r["side"] == "SELL" for r in priced),
                "delistedFlag": sum(r["delisted"] for r in priced),
                "entryPriceAvailableAtFreeze": sum(r["stored"] is not None for r in rows),
                "sameIsinBothSides": len({r["isin"] for r in rows if r["isin"] and r["side"] == "BUY"} & {r["isin"] for r in rows if r["isin"] and r["side"] == "SELL"})}}

# ---- stock level against the archived per-holding file
diffs, status_mismatch = [], []
for r in rows:
    a = per_arch[key(r)]
    counted_here = r["status"] == "PRICED" and not r["duplicate"]
    if (a["status"] == "PRICED") != counted_here:
        status_mismatch.append([*key(r), a["status"], r["status"], r["duplicate"]])
    elif counted_here:
        diffs.append(abs(r["ret"] - float(a["totalReturn"])))
R["stockLevel"] = {"compared": len(diffs), "maxAbsDiff": max(diffs), "over1e-9": sum(d > 1e-9 for d in diffs), "statusMismatches": status_mismatch}

# ---- venue level and pooled
table = I.pooled_table(priced, V, bench)
venue_diff = []
am = arch["primary_exit_2026-11-20"]["markets"]
for t in table:
    a = am[t["venue"]]
    for mine, theirs in ((t["buy"], a["buyPct"]), (t["sell"], a["sellPct"]), (t["bench"], a["benchmarkReturnPct"]), (t["spread"], a["spreadPp"])):
        venue_diff.append(abs(mine * 100 - theirs))
pooled = {k: float(np.mean([t[k] for t in table])) * 100 for k in ("buy", "sell", "bench", "spread")}
R["venueTable"] = table
R["venueMaxAbsDiffPp"] = max(venue_diff)
R["pooledPct"] = pooled

# ---- H1, H2, H3
pct = lambda d: {**d, **{k: d[k] * 100 for k in ("spread", "lo", "hi") if k in d}}
R["h1"] = pct(I.h1(priced, V))
R["h1PythonOrder"] = pct(I.h1_python_order(priced, V))
R["h1SeedRange"] = [pct({k: v for k, v in I.h1(priced, V, seed=s).items() if k in ("spread", "lo", "hi")}) for s in (1, 2, 3, 4, 5)]
R["h23"] = I.h23(priced, V, bench)
R["equalVenue"] = I.equal_venue_excess(priced, V, bench)
R["ic"] = I.ic(priced, V)

# ---- registered sensitivities
rows19 = S.rows("2026-11-19")
drift_tickers = {r["ticker"] for r in rows if r["drift"]}
liq, fxser = {}, S.pull2
for r in priced:
    bars = fxser.get(r["symbol"], {}).get("rows", {})
    ds = sorted(d for d in bars if d <= I.ENTRY)[-20:]
    r["liq"] = float(np.mean([bars[d][0] * (bars[d][1] or 0) for d in ds])) if ds else 0.0


def eur_per(cur, day):
    if cur == "EUR":
        return 1.0
    ser = fxser[f"EUR{cur}=X"]["rows"]
    return 1.0 / ser[max(d for d in ser if d <= day)][0]


bench_eur = {}
for v in V:
    cur = I.CUR[v.split(":")[0]]
    bench_eur[v] = (1 + bench[v]) * eur_per(cur, "2026-11-20") / eur_per(cur, I.ENTRY) - 1
for r in priced:
    cur = I.CUR[r["country"]]
    r["ret_eur"] = (1 + r["ret"]) * eur_per(cur, r["exit_date"]) / eur_per(cur, I.ENTRY) - 1
S_ = {
    "a: without the German venues": I.h1([r for r in priced if r["country"] != "DE"], V),
    "a: German venues only": I.h1([r for r in priced if r["country"] == "DE"], V),
    "b: SELL without evidence WARN/BLOCK": I.h1([r for r in priced if not (r["side"] == "SELL" and r["evidence"] != "PASS")], V),
    "c: without entry drift >2% (by ticker, as archived)": I.h1([r for r in priced if r["ticker"] not in drift_tickers], V),
    "c: without entry drift >2% (by row, alternative)": I.h1([r for r in priced if not r["drift"]], V),
    "d: liquidity weighted": I.h1([r for r in priced if r["liq"] > 0], V, weight="liq"),
    "delisting exits excluded": I.h1([r for r in priced if not r["delisted"]], V),
    "EUR normalised": I.h1(priced, V, ret="ret_eur"),
    "exit 19 Nov (deviation)": I.h1(I.counted(rows19), V),
}
R["sensitivities"] = {k: pct(v) for k, v in S_.items()}

# ---- post hoc sets A-D
flagged = {(a["market"], a["ticker"], a["side"]) for a in audit if a["decision"].startswith("FLAGGED")}
six = {r for r in flagged if (r[0], r[1]) in I.SIX}
assert len(six) == 6
sets = {"A: as registered (includes London)": priced,
        "B: post hoc, London excluded entirely": [r for r in priced if r["market"] != "GB:LSE"],
        "C: post hoc, six suspect securities excluded": [r for r in priced if key(r) not in six],
        "D: post hoc, all rule-flagged excluded": [r for r in priced if key(r) not in flagged]}
R["sets"] = {}
for name, sub in sets.items():
    vs = [v for v in V if any(r["market"] == v for r in sub)]
    t23 = I.h23(sub, vs, bench)
    R["sets"][name] = {"h1": pct(I.h1(sub, vs)), "eqv": I.equal_venue_excess(sub, vs, bench),
                       "h2sig": [t["venue"] for t in t23 if t["h"] == "H2" and t["sig"]], "h3sig": [t["venue"] for t in t23 if t["h"] == "H3" and t["sig"]],
                       "removed": len(priced) - len(sub)}
sup_ = {name: I.country_bootstraps(sub, [v for v in V if any(r["market"] == v for r in sub)]) for name, sub in sets.items()}
R["supplementary"] = {k: {kk: (pct(vv) if isinstance(vv, dict) and "spread" in vv else {a: b * 100 for a, b in vv.items()} if isinstance(vv, dict) else vv * 100)
                          for kk, vv in v.items()} for k, v in sup_.items()}
R["flaggedCount"] = len(flagged)

# ---- contribution of each suspect row to the registered spread
base = R["h1"]["spread"]
R["influence"] = []
for k in sorted(six):
    sub = [r for r in priced if key(r) != k]
    me = next(r for r in priced if key(r) == k)
    spreads = [t["spread"] for t in I.pooled_table(sub, V, bench)]
    R["influence"].append({"row": " ".join(k), "returnPct": me["ret"] * 100, "spreadWithoutPp": float(np.mean(spreads)) * 100})

# ---- comparison with the archive
reg = tests["registered"]
arch_h1 = reg["h1"]
cmp_ = [("Decisions", 964, R["counts"]["decisions"]), ("Venues", 12, R["counts"]["venues"]), ("Countries", 10, R["counts"]["countries"]),
        ("Priced (rows)", arch["primary_exit_2026-11-20"]["reconciliation"]["priced"], R["counts"]["priced"]),
        ("Not priced (rows)", arch["primary_exit_2026-11-20"]["reconciliation"]["unpriced"], R["counts"]["notPriced"]),
        ("Counted BUY", arch_h1["nBuy"], R["counts"]["countedBUY"]), ("Counted SELL", arch_h1["nSell"], R["counts"]["countedSELL"])]
a = arch["primary_exit_2026-11-20"]["primary"]
cmp_ += [("Pooled BUY %", a["buyPct"], pooled["buy"]), ("Pooled SELL %", a["sellPct"], pooled["sell"]), ("Pooled benchmark %", a["benchmarkPct"], pooled["bench"]),
         ("H1 spread pp", arch_h1["spreadPp"], R["h1"]["spread"]), ("H1 CI low (own RNG)", arch_h1["ci95Pp"][0], R["h1"]["lo"]),
         ("H1 CI high (own RNG)", arch_h1["ci95Pp"][1], R["h1"]["hi"]), ("H1 CI low (same order)", arch_h1["ci95Pp"][0], R["h1PythonOrder"]["lo"]),
         ("H1 CI high (same order)", arch_h1["ci95Pp"][1], R["h1PythonOrder"]["hi"]),
         ("H2 equal-venue excess pp", reg["equalVenueExcess"]["BUY"]["excessPp"], R["equalVenue"]["H2"]["excess"] * 100),
         ("H3 equal-venue excess pp", reg["equalVenueExcess"]["SELL"]["excessPp"], R["equalVenue"]["H3"]["excess"] * 100),
         ("H2 venues significant after BH", ", ".join(reg["h2significantVenues"]), ", ".join(t["venue"] for t in R["h23"] if t["h"] == "H2" and t["sig"])),
         ("H3 venues significant after BH", ", ".join(reg["h3significantVenues"]), ", ".join(t["venue"] for t in R["h23"] if t["h"] == "H3" and t["sig"])),
         ("IC", tests["ic"]["meanSpearmanIC"], R["ic"]["ic"])]
names = {"a: without the German venues": "sens_a_without_german_venues", "a: German venues only": "sens_a_german_venues_only",
         "b: SELL without evidence WARN/BLOCK": "sens_b_sell_without_evidence_warn_block", "c: without entry drift >2% (by ticker, as archived)": "sens_c_without_entry_drift_over_2pct",
         "d: liquidity weighted": "sens_d_liquidity_weighted", "EUR normalised": "eur_normalised"}
for mine, theirs in names.items():
    cmp_.append((f"Sensitivity {mine}: spread pp", tests[theirs]["h1"]["spreadPp"], R["sensitivities"][mine]["spread"]))
reg_sens = arch["primary_exit_2026-11-20"]["registeredSensitivityExcludingDelistedFlag"]
cmp_ += [("Sensitivity delisting exits excluded: spread pp", reg_sens["spreadPp"], R["sensitivities"]["delisting exits excluded"]["spread"]),
         ("Exit 19 Nov spread pp", arch["labelled_deviation_exit_2026-11-19"]["primary"]["spreadPp"], R["sensitivities"]["exit 19 Nov (deviation)"]["spread"]),
         ("Post hoc C spread pp", tests["posthoc"]["rerunExcludingUnitAndSplitErrorsOnly"]["h1"]["spreadPp"], R["sets"]["C: post hoc, six suspect securities excluded"]["h1"]["spread"]),
         ("Post hoc D spread pp", tests["posthoc"]["rerunExcludingFlagged"]["h1"]["spreadPp"], R["sets"]["D: post hoc, all rule-flagged excluded"]["h1"]["spread"])]
R["comparison"] = []
for name, x, y in cmp_:
    if isinstance(x, str):
        d, ok = "", set(x.split(", ")) == set(y.split(", "))
    else:
        d = y - x
        tol = 1.5 if "CI " in name else 0.0006          # interval ends move with the generator; points must agree to the archived 3 decimals
        ok = abs(d) <= tol
    R["comparison"].append({"test": name, "original": x, "independent": y, "difference": d, "result": "PASS" if ok else "FAIL"})
out.mkdir(parents=True, exist_ok=True)
json.dump(R, open(out / "results.json", "w"), indent=1, default=float)

# ---- 03: per stock, derived values only (no vendor prices)
with open(out / "03_INDEPENDENT_RETURNS.csv", "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["venue", "side", "ticker", "status", "duplicate_of_other_venue", "total_return_pct", "exit_date", "delisting_flag", "rule_flagged_posthoc",
                "archived_return_pct", "abs_difference_pp"])
    for r in sorted(rows, key=key):
        a = per_arch[key(r)]
        mine = None if r["ret"] is None else r["ret"] * 100
        theirs = float(a["totalReturn"]) * 100 if a["totalReturn"] else None
        counted_here = r["status"] == "PRICED" and not r["duplicate"]
        w.writerow([r["market"], r["side"], r["ticker"], r["status"], r["duplicate"], f"{mine:.6f}" if mine is not None else "", r["exit_date"] or "", r["delisted"],
                    key(r) in flagged, f"{theirs:.6f}" if theirs is not None else "", f"{abs(mine - theirs):.9f}" if mine is not None and theirs is not None else ""])

# ---- 04: workbook
wb = Workbook()
wb.remove(wb.active)


def sheet(title, header, data, width=18):
    ws = wb.create_sheet(title)
    ws.append(header)
    for c in ws[1]:
        c.font = Font(bold=True)
    for row in data:
        ws.append(row)
    for i in range(1, len(header) + 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = width
    ws.column_dimensions["A"].width = 48
    ws.freeze_panes = "B2"


sheet("Comparison", ["Test", "Original", "Independent", "Difference", "Result"], [[c["test"], c["original"], c["independent"], c["difference"], c["result"]] for c in R["comparison"]])
sheet("Venues", ["Venue", "n BUY", "n SELL", "BUY %", "SELL %", "Benchmark %", "BUY-SELL pp"],
      [[t["venue"], t["nBuy"], t["nSell"], t["buy"] * 100, t["sell"] * 100, t["bench"] * 100, t["spread"] * 100] for t in table])
sheet("H1 and sensitivities", ["Analysis", "Spread pp", "CI low", "CI high", "Supported", "n BUY", "n SELL", "Venues", "Status"],
      [["As registered (own generator)", R["h1"]["spread"], R["h1"]["lo"], R["h1"]["hi"], R["h1"]["supported"], R["h1"]["nBuy"], R["h1"]["nSell"], R["h1"]["venues"], "registered"],
       ["As registered (same resampling order)", R["h1PythonOrder"]["spread"], R["h1PythonOrder"]["lo"], R["h1PythonOrder"]["hi"], R["h1PythonOrder"]["lo"] > 0, "", "", 12, "check"]]
      + [[k, v["spread"], v["lo"], v["hi"], v["supported"], v["nBuy"], v["nSell"], v["venues"], "registered sensitivity" if not k.startswith("exit") else "deviation"] for k, v in R["sensitivities"].items()])
sheet("H2 H3 BH", ["Venue", "Hypothesis", "n", "Excess pp", "CI low", "CI high", "p one-sided", "BH adjusted", "Significant", "Too small"],
      [[t["venue"], t["h"], t["n"], t["excess"] * 100, t["lo"] * 100, t["hi"] * 100, t["p"], t["pBH"], t["sig"], t["small"]] for t in R["h23"]])
sheet("Registered vs post hoc", ["Set", "Rows removed", "H1 spread pp", "CI low", "CI high", "H1 supported", "BUY excess pp", "CI low", "CI high", "SELL excess pp", "CI low", "CI high", "H2 sig venues", "H3 sig venues"],
      [[k, v["removed"], v["h1"]["spread"], v["h1"]["lo"], v["h1"]["hi"], v["h1"]["supported"], v["eqv"]["H2"]["excess"] * 100, v["eqv"]["H2"]["lo"] * 100, v["eqv"]["H2"]["hi"] * 100,
        v["eqv"]["H3"]["excess"] * 100, v["eqv"]["H3"]["lo"] * 100, v["eqv"]["H3"]["hi"] * 100, ", ".join(v["h2sig"]), ", ".join(v["h3sig"])] for k, v in R["sets"].items()])
sup_rows = []
for name, v in R["supplementary"].items():
    for m in ("countryCluster", "hierarchical", "stockLevelPooled"):
        sup_rows.append([name, m, v[m]["spread"], v[m]["lo"], v[m]["hi"]])
    sup_rows += [[name, "median per venue, averaged", v["medianOfMedians"], "", ""], [name, "winsorised 1%", v["winsorised1pct"], "", ""]]
sheet("SUPPLEMENTARY", ["Set", "Method (supplementary, not registered)", "Spread pp", "CI low", "CI high"], sup_rows, 24)
sheet("Leave one out", ["Removed", "Set A spread pp", "Set D spread pp"],
      [[k, R["supplementary"]["A: as registered (includes London)"]["leaveOneVenueOut"].get(k), R["supplementary"]["D: post hoc, all rule-flagged excluded"]["leaveOneVenueOut"].get(k)] for k in V]
      + [[f"country {k}", v, R["supplementary"]["D: post hoc, all rule-flagged excluded"]["leaveOneCountryOut"][k]] for k, v in R["supplementary"]["A: as registered (includes London)"]["leaveOneCountryOut"].items()])
sheet("Influence", ["Row removed alone", "Its return %", "Registered spread without it, pp"], [[x["row"], x["returnPct"], x["spreadWithoutPp"]] for x in R["influence"]])
wb.save(out / "04_BOOTSTRAP_AND_HYPOTHESES.xlsx")
print(json.dumps({"counts": R["counts"], "stock": {k: v for k, v in R["stockLevel"].items() if k != "statusMismatches"}, "mismatch": R["stockLevel"]["statusMismatches"][:5],
                  "venueMaxDiff": R["venueMaxAbsDiffPp"]}, indent=1))
for c in R["comparison"]:
    print(c["result"], "|", c["test"], "|", c["original"] if isinstance(c["original"], str) else round(c["original"], 3), "|", c["independent"] if isinstance(c["independent"], str) else round(c["independent"], 3))
print("sets", {k[:2]: [round(v["h1"][x], 2) for x in ("spread", "lo", "hi")] + [v["h2sig"], len(v["h3sig"])] for k, v in R["sets"].items()})
print("supp", {k[:2]: {m: [round(v[m][x], 2) for x in ("spread", "lo", "hi")] for m in ("countryCluster", "hierarchical", "stockLevelPooled")} for k, v in R["supplementary"].items()})
print("influence", [(x["row"], round(x["returnPct"]), round(x["spreadWithoutPp"], 2)) for x in R["influence"]])
print("sens", {k: [round(v[x], 2) for x in ("spread", "lo", "hi")] for k, v in R["sensitivities"].items()})
print("seeds", [[round(x[k], 2) for k in ("lo", "hi")] for x in R["h1SeedRange"]], "py-order", [round(R["h1PythonOrder"][k], 3) for k in ("spread", "lo", "hi")])
