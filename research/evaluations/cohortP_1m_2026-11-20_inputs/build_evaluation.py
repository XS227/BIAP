#!/usr/bin/env python3
"""Builds cohortP_1m_2026-11-20.{json,md,xlsx} from the registered script's own outputs (no statistic is recomputed here).
Usage: build_evaluation.py <rp20.json> <rp19.json> <fresh20.json> <sensitivity_posthoc.json> <out_dir>   (run with a Python that has openpyxl)"""
import json, sys, hashlib
from pathlib import Path
p20, p19, fr, post, out = map(Path, sys.argv[1:6])
A, D, F, P = (json.loads(x.read_text()) for x in (p20, p19, fr, post))
F["symbolsEmpty"] = json.loads(fr.with_name("summary.json").read_text())["symbolsEmpty"]
pc = lambda x: None if x is None else round(x * 100, 3)

def block(r):
    B, S = r["B_returns_priced_subset"], r["B_sensitivity_excluding_delisted"]
    al, bs = B["ALL_exchange_equal_weighted"], B["spreadBootstrap"]["ALL"]
    sl, ss = S["ALL_exchange_equal_weighted"], S["spreadBootstrap"]["ALL"]
    return {"end": r["end"], "reconciliation": r["reconciliation"],
            "primary": {"buyPct": pc(al["BUY"]), "sellPct": pc(al["SELL"]), "benchmarkPct": pc(al["benchmark"]), "buyExcessPp": pc(al["BUY_excess"]),
                        "sellExcessPp": pc(al["SELL_excess"]), "spreadPp": pc(bs["spread"]), "ci95Pp": [pc(x) for x in bs["ci95"]],
                        "nBuy": bs["nBuy"], "nSell": bs["nSell"], "venuesPositive": sum(m["BUY_minus_SELL"] > 0 for m in B["markets"].values()), "venues": len(B["markets"])},
            "registeredSensitivityExcludingDelistedFlag": {"buyPct": pc(sl["BUY"]), "sellPct": pc(sl["SELL"]), "spreadPp": pc(ss["spread"]),
                        "ci95Pp": [pc(x) for x in ss["ci95"]], "nBuy": ss["nBuy"], "nSell": ss["nSell"]},
            "delistedFlagged": len(r["B_delisted_flagged"]), "unpriced": len(r["C_unpriced"]),
            "markets": {k: {"benchmark": v["benchmark"], "benchmarkReturnPct": pc(v["benchmarkReturn"]), "benchmarkExitDate": v.get("benchmarkExitDate"),
                            "nBuy": v["BUY"]["withData"], "nSell": v["SELL"]["withData"], "buyPct": pc(v["BUY"]["equalWeightReturn"]), "sellPct": pc(v["SELL"]["equalWeightReturn"]),
                            "spreadPp": pc(v["BUY_minus_SELL"]), "buyExcessPp": pc(v["BUY"]["excessVsBenchmark"]), "sellExcessPp": pc(v["SELL"]["excessVsBenchmark"])}
                        for k, v in B["markets"].items()}}
a, d, f = block(A), block(D), block(F)
J = {"title": "BIAP Global Cohort P, one-month evaluation (exit 2026-11-20 close)",
     "status": "Registered script output. H1/H2/H3 with Benjamini-Hochberg: NOT COMPUTED, the OSF protocol text (osf.io/6p8y7) is embargoed and not in the repository.",
     "provenance": {"script": "research/paper_portfolio_returns.py @ 5f60385, sha256 83140851d05f4dbfd71ac0bc33518f0336a90f24b8eeb811f5bbb9bccdde4668 (unchanged)",
                    "snapshotSha256": A["snapshotSha256"], "bootstrap": {"resamples": 10000, "seed": 20261020},
                    "primaryPriceData": "Yahoo v8 chart pull of 2026-11-27T16:37Z (inputs/vendor_pull.json.gz), replayed offline; reproduces the 27 Nov run byte for byte",
                    "driftCheck": "fresh Yahoo pull of 2026-12-06 with the same script (outcome below); not used as primary"},
     "primary_exit_2026-11-20": a,
     "labelled_deviation_exit_2026-11-19": {**d, "label": "DEVIATION from the registered exit date; same price pull, same script"},
     "driftCheck_fresh_pull_2026-12-06_exit_2026-11-20": {**f, "symbolsEmptyNow": F.get("symbolsEmpty")},
     "postHocNotRegistered": P,
     "knownDataErrors": "GVMH (GB:LSE SELL, x100 unit flips), PDL (GB:LSE SELL), NUWE (US:NASDAQ SELL, unadjusted 1:9 reverse split) are inside the registered figure; see postHocNotRegistered. Nothing was removed from the primary result."}
base = out / "cohortP_1m_2026-11-20"
base.with_suffix(".json").write_text(json.dumps(J, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

def row(label, b):
    x = b["primary"]; return f"| {label} | {x['nBuy']}/{x['nSell']} | {x['buyPct']:+.3f} | {x['sellPct']:+.3f} | {x['benchmarkPct']:+.3f} | **{x['spreadPp']:+.3f}** | {x['ci95Pp'][0]:+.2f} to {x['ci95Pp'][1]:+.2f} | {x['venuesPositive']}/{x['venues']} |"
sens = lambda b: b["registeredSensitivityExcludingDelistedFlag"]
md = f"""# Cohort P, one-month evaluation, exit 2026-11-20 close

Registered script `research/paper_portfolio_returns.py` at commit 5f60385 (sha256 8314085…bbb8), frozen snapshot sha256 0bd9066…21a1, bootstrap 10,000 draws, seed 20261020. Venue-equal means over 12 venues, ISIN-deduplicated, total returns (dividends, no reinvestment), benchmarks are price indices. Nothing removed or corrected.

**H1/H2/H3 with Benjamini-Hochberg are NOT in this file.** The OSF protocol (osf.io/6p8y7) is embargoed and not in the repository; I did not guess its hypotheses. Send the protocol text and they are added from the same data.

## Result

| Run | Priced BUY/SELL | BUY % | SELL % | Benchmark % | BUY-SELL pp | 95% CI | Venues + |
|---|---|---|---|---|---|---|---|
{row("**Primary, exit 20 Nov (registered)**", a)}
{row("Exit 19 Nov (labelled deviation)", d)}
{row("Drift check: fresh pull 6 Dec, exit 20 Nov", f)}

BUY excess over benchmark (20 Nov): {a['primary']['buyExcessPp']:+.3f} pp; SELL excess: {a['primary']['sellExcessPp']:+.3f} pp.

## Registered sensitivity (rows flagged `exit=last_close_before_delisting` left out; {a['delistedFlagged']} flagged)

| Exit | BUY/SELL | BUY % | SELL % | BUY-SELL pp | 95% CI |
|---|---|---|---|---|---|
| 20 Nov | {sens(a)['nBuy']}/{sens(a)['nSell']} | {sens(a)['buyPct']:+.3f} | {sens(a)['sellPct']:+.3f} | {sens(a)['spreadPp']:+.3f} | {sens(a)['ci95Pp'][0]:+.2f} to {sens(a)['ci95Pp'][1]:+.2f} |
| 19 Nov | {sens(d)['nBuy']}/{sens(d)['nSell']} | {sens(d)['buyPct']:+.3f} | {sens(d)['sellPct']:+.3f} | {sens(d)['spreadPp']:+.3f} | {sens(d)['ci95Pp'][0]:+.2f} to {sens(d)['ci95Pp'][1]:+.2f} |

## Data errors inside the registered figure (not removed)

The primary spread is dominated by vendor errors in three SELL rows: GVMH (GB:LSE, x100 unit flips on at most 254 shares a day, booked as +9,900%), PDL (GB:LSE, x100 step, booked as -99.2%), NUWE (US:NASDAQ, unadjusted 1:9 reverse split, booked as +520%). Post hoc, not registered (`postHocNotRegistered` in the JSON): without GVMH the spread is +10.78 pp (CI 7.95 to 13.51, 12 of 12 venues positive); without all three +10.82 pp (CI 8.06 to 13.52). These rows were found by a 3x day-to-day move scan, not by checking every row against a second source. Whether the registered protocol has a data-error rule was not verified.

## Coverage and drift

{a['reconciliation']['priced']} of {a['reconciliation']['decisions']} decisions priced, {a['unpriced']} not (Yahoo returns no history for ERW.DE, LNAI, PFS0.F, RAMP; FNGR has no close after entry; per-row reasons in the JSON/xlsx). A fresh Yahoo pull on 6 Dec prices only {f['reconciliation']['priced']} (empty now: {', '.join(F.get('symbolsEmpty') or [])}) and gives {f['primary']['spreadPp']:+.3f} pp, so vendor history is changing; the archived 27 Nov pull is the primary and is replayable offline.

## Reproduce

`python3 -I run_registered.py <script 5f60385> <snapshot> <dir> --replay research/evaluations/cohortP_1m_2026-11-20_inputs/vendor_pull.json.gz --end 2026-11-20`
"""
base.with_suffix(".md").write_text(md, encoding="utf-8")

from openpyxl import Workbook
from openpyxl.styles import Font
wb = Workbook(); ws = wb.active; ws.title = "Summary"
ws.append(["Run", "Priced BUY", "Priced SELL", "BUY %", "SELL %", "Benchmark %", "BUY-SELL pp", "CI low", "CI high", "Venues +", "Note"])
for lab, b, note in (("Primary exit 20 Nov", a, "registered"), ("Exit 19 Nov", d, "labelled deviation"), ("Fresh pull 6 Dec, exit 20 Nov", f, "drift check")):
    x = b["primary"]; ws.append([lab, x["nBuy"], x["nSell"], x["buyPct"], x["sellPct"], x["benchmarkPct"], x["spreadPp"], x["ci95Pp"][0], x["ci95Pp"][1], f"{x['venuesPositive']}/{x['venues']}", note])
ws.append([]); ws.append(["H1/H2/H3 with BH: not computed, OSF protocol text not in the repository."])
for lab, b in (("Primary exit 20 Nov (market table)", a), ("Exit 19 Nov (market table, deviation)", d)):
    w = wb.create_sheet(lab.split("(")[0].strip()[:31]); w.append(["Market", "Benchmark", "Bench %", "Bench exit date", "n BUY", "n SELL", "BUY %", "SELL %", "BUY-SELL pp", "BUY excess pp", "SELL excess pp"])
    for k, v in b["markets"].items(): w.append([k, v["benchmark"], v["benchmarkReturnPct"], v["benchmarkExitDate"], v["nBuy"], v["nSell"], v["buyPct"], v["sellPct"], v["spreadPp"], v["buyExcessPp"], v["sellExcessPp"]])
w = wb.create_sheet("Sensitivities"); w.append(["Kind", "Exit", "Rows", "nBuy", "nSell", "BUY %", "SELL %", "BUY-SELL pp", "CI low", "CI high", "Venues +"])
for b in (a, d):
    s = b["registeredSensitivityExcludingDelistedFlag"]; w.append(["registered", b["end"], "excluding delisted-flag rows", s["nBuy"], s["nSell"], s["buyPct"], s["sellPct"], s["spreadPp"], s["ci95Pp"][0], s["ci95Pp"][1], None])
for r in P["runs"]: w.append(["POST HOC, not registered", r["end"], r["rows"], r["nBuy"], r["nSell"], round(r["buyPct"], 3), round(r["sellPct"], 3), round(r["spreadPp"], 3), round(r["ci95Pp"][0], 2), round(r["ci95Pp"][1], 2), r["venuesPositive"]])
w = wb.create_sheet("Unpriced"); w.append(["Market", "Side", "Ticker", "Name", "Category", "Reason"])
for r in A["C_unpriced"]: w.append([r["market"], r["side"], r["ticker"], r.get("name"), r["category"], r["reason"]])
w = wb.create_sheet("Delisted flagged"); w.append(["Market", "Side", "Ticker", "Exit date", "Total return %"])
for r in A["B_delisted_flagged"]: w.append([r["market"], r["side"], r["ticker"], r["exitDate"], pc(r["totalReturn"])])
for s in wb: 
    for c in s[1]: c.font = Font(bold=True)
    s.freeze_panes = "A2"
    for col in s.columns: s.column_dimensions[col[0].column_letter].width = 22
wb.save(base.with_suffix(".xlsx"))
for suf in (".json", ".md", ".xlsx"): print(hashlib.sha256(base.with_suffix(suf).read_bytes()).hexdigest(), base.name + suf)
