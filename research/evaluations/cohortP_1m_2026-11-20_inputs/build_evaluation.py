#!/usr/bin/env python3
"""Builds cohortP_1m_2026-11-20.{json,md,xlsx} from the registered script's own outputs (no statistic is recomputed here).
Usage: build_evaluation.py <rp20.json> <rp19.json> <fresh20.json> <sensitivity_posthoc.json> <out_dir> <tests.json> <audit.csv>   (run with a Python that has openpyxl)"""
import json, sys, hashlib
from pathlib import Path
p20, p19, fr, post, out, tj, ac = map(Path, sys.argv[1:8])
T = json.loads(tj.read_text())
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
     "protocolTests": T, "knownDataErrors": "GVMH (GB:LSE SELL, x100 unit flips), PDL (GB:LSE SELL), NUWE (US:NASDAQ SELL, unadjusted 1:9 reverse split) are inside the registered figure; see postHocNotRegistered. Nothing was removed from the primary result."}
base = out / "cohortP_1m_2026-11-20"
base.with_suffix(".json").write_text(json.dumps(J, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

def row(label, b):
    x = b["primary"]; return f"| {label} | {x['nBuy']}/{x['nSell']} | {x['buyPct']:+.3f} | {x['sellPct']:+.3f} | {x['benchmarkPct']:+.3f} | **{x['spreadPp']:+.3f}** | {x['ci95Pp'][0]:+.2f} to {x['ci95Pp'][1]:+.2f} | {x['venuesPositive']}/{x['venues']} |"
sens = lambda b: b["registeredSensitivityExcludingDelistedFlag"]
md = f"""# Cohort P, one-month evaluation, exit 2026-11-20 close

Registered script `research/paper_portfolio_returns.py` at commit 5f60385 (sha256 8314085…bbb8), frozen snapshot sha256 0bd9066…21a1, bootstrap 10,000 draws, seed 20261020. Venue-equal means over 12 venues, ISIN-deduplicated, total returns (dividends, no reinvestment), benchmarks are price indices. Nothing removed or corrected.

H1/H2/H3, Benjamini-Hochberg, registered sensitivities, IC, EUR version and the post hoc price audit follow the protocol text supplied by the owner on 2026-12-06 (the OSF record itself was not opened).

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

def hl(x): return f"{x['h1']['spreadPp']:+.3f} | {x['h1']['ci95Pp'][0]:+.2f} to {x['h1']['ci95Pp'][1]:+.2f} | {'**supported**' if x['h1']['supportedH1'] else 'not supported'} | {x['h1']['nBuy']}/{x['h1']['nSell']} | {x['h1']['venuesUsed']}"
PH = T["posthoc"]
md += f"""
## H1 (primary): mean of the venue-level BUY-minus-SELL spreads, supported if the 95% interval lies above zero

| Analysis | Spread pp | 95% CI | H1 | BUY/SELL | Venues |
|---|---|---|---|---|---|
| **As registered** | {hl(T['registered'])} |
| **Post hoc, unit/split errors removed** ({len(PH['unitErrorRowsOnly'])} rows: {', '.join(x.split(' ',1)[1].rsplit(' ',1)[0] for x in PH['unitErrorRowsOnly'])}) | {hl(PH['rerunExcludingUnitAndSplitErrorsOnly'])} |
| **Post hoc, all rule-flagged rows removed** ({len(PH['flagged'])} rows, see audit) | {hl(PH['rerunExcludingFlagged'])} |

Every figure from the "post hoc" rows is NOT part of the registered analysis. Per-venue spreads are in the JSON (`protocolTests`).

## H2 (BUY excess over national benchmark > 0) and H3 (SELL excess < 0), per venue, BH at 5%

Excess = venue basket mean total return minus the venue benchmark return. One-sided bootstrap p-values (10,000 resamples within venue and side, seed 20261020, share of draws on the wrong side of 0); BH family = all venue tests ("all") and the same without the too-small venues ("interp."). Both choices are mine: the protocol text does not fix them. Too small to interpret (<10 priced on a side): {', '.join(T['tooSmallVenues'])}.

| Venue | H | n | Excess pp, as registered | 95% CI | p | BH all | BH interp. | Excess pp, post hoc all-flagged removed | BH all (post hoc) |
|---|---|---|---|---|---|---|---|---|---|
"""
cl = {(t["market"], t["hypothesis"]): t for t in PH["rerunExcludingFlagged"]["h2h3"]}
for t in T["registered"]["h2h3"]:
    c = cl.get((t["market"], t["hypothesis"]))
    yn = lambda z: "yes" if z else "no"
    md += (f"| {t['market']}{' (too small)' if t['tooSmall'] else ''} | {t['hypothesis']} | {t['n']} | {t['excessPp']:+.2f} | {t['ci95Pp'][0]:+.1f} to {t['ci95Pp'][1]:+.1f} | {t['p']:.4f} | {t['pBH_all']:.4f} {yn(t['supportedBH_all'])} | "
           f"{(str(t['pBH_interpretable']) + ' ' + yn(t['supportedBH_interpretable'])) if 'pBH_interpretable' in t else 'n/a'} | "
           f"{(format(c['excessPp'], '+.2f')) if c else 'n/a'} | {(str(c['pBH_all']) + ' ' + yn(c['supportedBH_all'])) if c else 'n/a'} |\n")
md += f"""
## Registered sensitivities (H1 on the same bootstrap)

| Sensitivity | Spread pp | 95% CI | H1 | BUY/SELL | Venues |
|---|---|---|---|---|---|
| (a) without the two German venues | {hl(T['sens_a_without_german_venues'])} |
| (a) German venues only | {hl(T['sens_a_german_venues_only'])} |
| (b) SELL without the {len(T['sens_b_sell_without_evidence_warn_block']['removed'])} Evidence WARN/BLOCK rows ({', '.join(T['sens_b_sell_without_evidence_warn_block']['removed'])}) | {hl(T['sens_b_sell_without_evidence_warn_block'])} |
| (c) without {T['sens_c_without_entry_drift_over_2pct']['removed']} rows whose re-read entry differs >2% from the stored 20 Oct close | {hl(T['sens_c_without_entry_drift_over_2pct'])} |
| (d) liquidity-weighted baskets (weight = mean close x volume, 20 sessions to 20 Oct; {T['sens_d_liquidity_weighted']['rowsWithoutVolumeDropped']} rows without volume dropped) | {hl(T['sens_d_liquidity_weighted'])} |
| Delisting exits excluded (registered, from the script) | {sens(a)['spreadPp']:+.3f} | {sens(a)['ci95Pp'][0]:+.2f} to {sens(a)['ci95Pp'][1]:+.2f} | not supported | {sens(a)['nBuy']}/{sens(a)['nSell']} | 12 |
| EUR-normalised (vendor FX close at entry and exit date) | {hl(T['eur_normalised'])} |

IC (Spearman of score vs return, venue-equal mean over {T['ic']['venuesUsed']} venues, bootstrap within venue): **{T['ic']['meanSpearmanIC']:+.4f}**, 95% CI {T['ic']['ci95'][0]:+.4f} to {T['ic']['ci95'][1]:+.4f}; post hoc without flagged rows {PH['rerun_ic']['meanSpearmanIC']:+.4f} ({PH['rerun_ic']['ci95'][0]:+.4f} to {PH['rerun_ic']['ci95'][1]:+.4f}).

Not computed: secondary horizons (3 m ends 2027-01-20, 6 m 2027-04-20: not yet observed) and the Cohort F one-month descriptive (no Cohort F holdings/return definition in the repository; `research/cohortF_worked_examples` holds stored decision values only).

## Post hoc price audit (not registered)

Every one of the {PH['rowsExamined']} decisions was examined (`cohortP_1m_2026-11-20_posthoc_audit.csv`: row, entry/exit close, second Yahoo read of 6 Dec with volume and split events, decision and the reason). Rules, identical for BUY and SELL: unadjusted split (second read differs from the archived close by the split factor), unit flip (x10/x100/x1000 day-to-day jump that reverses or trades with no volume on most sessions), unit disagreement with the second read, stale quote (no volume on the last 5 sessions up to the exit). Large moves with real volume and restatements of the vendor history stay in and are listed as information. Result: {PH['flaggedBySide']['BUY']} BUY and {PH['flaggedBySide']['SELL']} SELL rows flagged out of {PH['priced']} priced.

Limits: the "second source" is a second read of the same vendor (Yahoo), not an independent exchange feed; rows the vendor no longer returns cannot be checked for volume (noted per row); the stale-quote rule removes illiquid but possibly genuine quotes (mostly German Frankfurt listings), which is why the unit/split-only variant is shown separately.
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
w = wb.create_sheet("H1 and sensitivities"); w.append(["Analysis", "Spread pp", "CI low", "CI high", "H1 supported", "n BUY", "n SELL", "Venues"])
for lab, x in (("As registered", T["registered"]), ("POST HOC unit/split errors removed", PH["rerunExcludingUnitAndSplitErrorsOnly"]), ("POST HOC all flagged removed", PH["rerunExcludingFlagged"]),
               ("(a) without German venues", T["sens_a_without_german_venues"]), ("(a) German venues only", T["sens_a_german_venues_only"]), ("(b) SELL without evidence WARN/BLOCK", T["sens_b_sell_without_evidence_warn_block"]),
               ("(c) without entry drift >2%", T["sens_c_without_entry_drift_over_2pct"]), ("(d) liquidity-weighted", T["sens_d_liquidity_weighted"]), ("EUR-normalised", T["eur_normalised"])):
    h = x["h1"]; w.append([lab, h["spreadPp"], h["ci95Pp"][0], h["ci95Pp"][1], h["supportedH1"], h["nBuy"], h["nSell"], h["venuesUsed"]])
w = wb.create_sheet("H2 H3 BH"); w.append(["Market", "Hypothesis", "n", "Too small", "Excess pp", "CI low", "CI high", "p one-sided", "BH all", "Supported (all)", "BH interp.", "Supported (interp.)", "POST HOC excess pp", "POST HOC BH all", "POST HOC supported"])
for t in T["registered"]["h2h3"]:
    c = cl.get((t["market"], t["hypothesis"]))
    w.append([t["market"], t["hypothesis"], t["n"], t["tooSmall"], t["excessPp"], t["ci95Pp"][0], t["ci95Pp"][1], t["p"], t["pBH_all"], t["supportedBH_all"], t.get("pBH_interpretable"), t.get("supportedBH_interpretable"),
             c and c["excessPp"], c and c["pBH_all"], c and c["supportedBH_all"]])
import csv as _csv
w = wb.create_sheet("POST HOC audit")
for i, r in enumerate(_csv.reader(open(ac, encoding="utf-8"))): w.append(r)
for s in wb: 
    for c in s[1]: c.font = Font(bold=True)
    s.freeze_panes = "A2"
    for col in s.columns: s.column_dimensions[col[0].column_letter].width = 22
wb.save(base.with_suffix(".xlsx"))
for suf in (".json", ".md", ".xlsx"): print(hashlib.sha256(base.with_suffix(suf).read_bytes()).hexdigest(), base.name + suf)
