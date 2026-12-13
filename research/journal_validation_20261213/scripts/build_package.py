"""Writes 05, 06, 07 and the inventory from results.json and price_audit.json (no number is typed by hand except the cited external facts).

Usage: python build_package.py <repo root> <package dir> <price_audit.json>"""
import csv
import hashlib
import json
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font

root, out, audit_path = map(Path, sys.argv[1:4])
R = json.loads((out / "results.json").read_text())
A = json.loads(audit_path.read_text())
ACCESSED = "2026-12-13"

SIX = [  # external facts, each with its source; "entry/exit" figures are the two archived observations of the 27 Nov pull
    ["TLIK", "DE:FRANKFURT", "EUR", "0.151", "0.100", -33.8, "none", "none", "Entry day: no volume (last vendor price carried). Exit day: 1,000 shares. Prints of 0.001 and 0.0025 in between.",
     "Frozen snapshot holds a Deutsche Boerse price of 0.10 dated 12 Oct (not 20 Oct). No Frankfurt exit price from a non-Yahoo source could be retrieved.", "not verified", "UNRESOLVED",
     "No unit error at entry or exit; the flagged jump is between them. Entry is probably stale.", "api.boerse-frankfurt.de and api.live.deutsche-boerse.com returned no data"],
    ["EGY", "GB:LSE", "GBp", "460", "385", -15.3, "none", "4.7708p, ex 19 Nov", "No volume on either entry or exit day; a single 4.05 print (GBP for GBp) on 9 Nov, between them.",
     "LSE price stored at freeze: GBP 4.60 = 460p (entry agrees). VAALCO dividend USD 0.0625, record date 20 Nov (agrees). NYSE line per Nasdaq historical: 6.24 to 4.75 USD (-23.9%).",
     "entry verified; LSE exit not verified", "UNRESOLVED", "No unit, split or dividend error found. The LSE exit quote has no independent confirmation: NYSE fell 23.9% in USD against 16.3% for the LSE price, and the exchange-rate move was not retrieved.",
     "https://api.nasdaq.com/api/quote/EGY/historical ; https://stockanalysis.com/stocks/egy/dividend/ ; https://www.sec.gov/Archives/edgar/data/894627/000089462726000058/ex-991q32026earningsrelease.htm"],
    ["GVMH", "GB:LSE", "GBp", "0.006", "0.6", 9900.0, "none", "none", "No volume except 254 shares on 5 Nov; quote alternates between 0.006 and 0.6. Listing suspended since 1 May 2025; no restoration announcement found.",
     "LSE price stored at freeze: GBP 0.006 = 0.6p, so the vendor's 0.006 'GBp' entry is 100 times too small.", "entry verified (unit error)", "CONFIRMED_ERROR",
     "GBP/GBp unit error. With an unchanged 0.6p quote the return is 0%; whether the share could be traded at all is unresolved.",
     "https://www.investegate.co.uk/company/GVMH ; https://www.investegate.co.uk/announcement/rns/grand-vision-media-holdings--gvmh/suspension-grand-vision-media-holdings-plc/8856485"],
    ["PDL", "GB:LSE", "GBp", "3.0", "0.023", -99.2, "none", "none", "Listing and trading suspended from 07:30 on 2 Nov. Vendor carries 0.023 with zero volume to 20 Nov.",
     "LSE price stored at freeze: GBP 0.03 = 3.0p (entry agrees). Company notice confirms the suspension. Last close 2.30p (30 Oct) reported by news sources.", "suspension and entry verified",
     "CONFIRMED_ERROR", "Last price 2.30p recorded as 0.023 (GBP for GBp). On the last trade the return is -23.3%; a suspended share has no market price at exit.",
     "https://wp-petra-diamonds-2023.s3.eu-west-2.amazonaws.com/media/2026/11/Petra-Diamonds-Suspension-of-listing-and-trading_rev-final.pdf ; https://www.asktraders.com/analysis/petra-diamonds-shares-suspended-over-late-accounts/"],
    ["NUWE", "US:NASDAQ", "USD", "0.55", "3.41", 520.0, "1-for-9 reverse, trading from 27 Oct", "none", "Traded normally.",
     "Company 8-K confirms the split. Nasdaq historical (split-adjusted): 4.9455 on 20 Oct, 3.41 on 20 Nov = -31.0%.", "verified", "CONFIRMED_ERROR",
     "The 27 Nov pull left pre-split prices unadjusted. Correct price return -31.0%.",
     "https://www.sec.gov/Archives/edgar/data/0001506492/000114036126040605/ef20084194_8k.htm ; https://api.nasdaq.com/api/quote/NUWE/historical"],
    ["TGHL", "US:NASDAQ", "USD", "0.501", "0.294", -41.3, "1-for-10 reverse, 2 Dec (AFTER the exit)", "none", "Traded normally.",
     "6-K confirms the split date. StockAnalysis (split-adjusted): 5.01 and 2.94, the same ratio. Price stored at freeze from the Nasdaq screener: 0.4818 (4% below the close).",
     "verified by a secondary aggregator", "VALID", "The registered return is right. The earlier post hoc audit flagged it only because a later pull was back-adjusted.",
     "https://www.stocktitan.net/sec-filings/TGHL/6-k-grow-hub-ltd-current-report-foreign-issuer-6574880cec21.html ; https://stockanalysis.com/stocks/tghl/history/"],
]
HEAD = ["Ticker", "Venue", "Currency", "Archived entry 20 Oct", "Archived exit 20 Nov", "Registered return %", "Split", "Dividend", "Volume / trading status",
        "Independent (non-Yahoo) evidence", "Verification reached", "Classification", "Conclusion", "Sources (accessed " + ACCESSED + ")"]

wb = Workbook()
wb.remove(wb.active)


def sheet(title, head, rows, widths):
    ws = wb.create_sheet(title)
    ws.append(head)
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in rows:
        ws.append(r)
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = w
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "B2"


sheet("Six securities", HEAD, SIX, [9, 14, 8, 11, 11, 11, 20, 14, 40, 55, 20, 18, 55, 70])
led = A["ledger"]
sheet("Entry vs exchange price", ["Venue", "Ticker", "Side", "Vendor entry / price stored at freeze", "Date of stored price", "Registered return %"],
      [[*x["key"], x["ratio"], x["ledgerDate"], x["ret"] * 100] for x in sorted(led, key=lambda x: -abs((x["ratio"] or 1) - 1)) if x["ratio"] and abs(x["ratio"] - 1) > 0.02], [22, 12, 6, 30, 18, 18])
sheet("US vs Nasdaq history", ["Venue", "Ticker", "Side", "Status", "Vendor price return %", "Nasdaq price return %", "Difference pp"],
      [[*x["key"], x["status"], x.get("vendorPriceReturn", 0) * 100 if x["status"] == "COMPARED" else None, x.get("nasdaqPriceReturn", 0) * 100 if x["status"] == "COMPARED" else None,
        x.get("diffPp")] for x in sorted(A["nasdaq"], key=lambda x: -abs(x.get("diffPp", 0)))], [14, 12, 6, 16, 22, 22, 14])
screen = [x for x in A["screen"] if x["bigJumps"] or x["splits"] or x["divYield"] > 0.05 or abs(x["ret"]) > 0.6 or x["zeroVolumeShare"] == 1]
sheet("Anomaly screen", ["Venue", "Ticker", "Side", "Return %", "Day-to-day jumps of 5x or more", "Splits after entry (date: num:den)", "Dividend / entry %", "Share of sessions without volume"],
      [[*x["key"], x["ret"] * 100, "; ".join(f"{d}: x{q:.3g}" for d, q in x["bigJumps"]), "; ".join(f"{d}: {v[0]:g}:{v[1]:g}" for d, v in x["splits"].items()), x["divYield"] * 100,
        x["zeroVolumeShare"]] for x in screen], [22, 12, 6, 10, 40, 30, 16, 28])
wb.save(out / "05_PRICE_ANOMALY_AUDIT.xlsx")

cm = [x for x in A["nasdaq"] if x["status"] == "COMPARED"]
fmt = lambda v: f"{v:+.2f}"
ci = lambda h: f"[{h['lo']:+.2f}, {h['hi']:+.2f}]"
sets = R["sets"]



def alt_row(label, key):
    v = A[key]
    return f"| {label} | {fmt(v['spread'])} | {ci(v)} | {'yes' if v['lo'] > 0 else 'no'} | {v['h2']['excess']:+.2f} | {v['h3']['excess']:+.2f} | {len(v['h2sig'])} | {len(v['h3sig'])} |"


rows = []
for name, v in sets.items():
    e = v["eqv"]
    rows.append(f"| {name} | {fmt(v['h1']['spread'])} | {ci(v['h1'])} | {'yes' if v['h1']['lo'] > 0 else 'no'} | {e['H2']['excess'] * 100:+.2f} | {e['H3']['excess'] * 100:+.2f} | {len(v['h2sig'])} | {len(v['h3sig'])} |")
supp = R["supplementary"]
(out / "06_REGISTERED_VS_POSTHOC.md").write_text(f"""# Registered result and post hoc variants

Exit 20 November 2026. Spreads in percentage points, 95% bootstrap interval, 10,000 draws, seed 20261020. Intervals here come from the independent implementation
(different generator), so their ends differ slightly from the archived ones.

**Only row A is the registered result: H1 is not supported.** Every other row is post hoc and cannot confirm H1.

| Set | H1 spread | 95% CI | Interval above 0 | H2 BUY excess | H3 SELL excess | H2 venues (BH) | H3 venues (BH) |
|---|---|---|---|---|---|---|---|
{chr(10).join(rows)}
{alt_row("E: post hoc, three CONFIRMED errors excluded (GVMH, PDL, NUWE)", "three_confirmed_errors_excluded")}
{alt_row("F: post hoc, three confirmed errors replaced by evidence-based returns (0%, -23.3%, -31.0%)", "three_confirmed_errors_corrected")}
{alt_row("G: post hoc, US price returns taken from Nasdaq history instead of the vendor", "us_from_nasdaq")}

Removed rows: B {sets['B: post hoc, London excluded entirely']['removed']}, C {sets['C: post hoc, six suspect securities excluded']['removed']}, D {sets['D: post hoc, all rule-flagged excluded']['removed']}.

## Documented errors versus suspicious observations

| Set | Confirmed errors | Valid (wrongly flagged) | Unresolved or only suspicious |
|---|---|---|---|
| C (six) | GVMH, PDL, NUWE | TGHL | EGY, TLIK |
| D ({R['flaggedCount']}) | GVMH, PDL, NUWE | TGHL | EGY, TLIK and 15 stale-quote rows |

## One row drives the registered sign

| Row removed alone | Its return % | Registered spread without it |
|---|---|---|
{chr(10).join(f"| {x['row']} | {x['returnPct']:+.1f} | {fmt(x['spreadWithoutPp'])} |" for x in R['influence'])}

GVMH, a suspended share with a unit error, moves the pooled spread by about {R['influence'][2]['spreadWithoutPp'] - R['h1']['spread']:.1f} points.

## SUPPLEMENTARY bootstraps (not registered)

| Set | Country-cluster 95% CI | Hierarchical (country, then stock) 95% CI | Stock-level pooled spread and CI |
|---|---|---|---|
{chr(10).join(f"| {k} | {ci(v['countryCluster'])} | {ci(v['hierarchical'])} | {fmt(v['stockLevelPooled']['spread'])} {ci(v['stockLevelPooled'])} |" for k, v in supp.items())}

## What a positive post hoc spread does and does not show

- It is one one-month window. Resampling stocks or countries does not measure how the spread would vary from month to month.
- National benchmarks fell {abs(R['pooledPct']['bench']):.2f}% on average. No adjustment for beta, size or volatility was made, so weak SELL names falling more in a falling market cannot be ruled out as the explanation.
- The exclusion rules were chosen after the outcome was seen.
""", encoding="utf-8")

with open(out / "07_REFERENCES_DOI_AUDIT.csv", "w", newline="", encoding="utf-8") as fh:
    w = csv.writer(fh)
    w.writerow(["ref_no", "authors", "title", "journal", "year", "doi", "doi_resolves", "metadata_matches", "supports_claim", "status", "note"])
    w.writerow(["", "", "", "", "", "", "", "", "", "BLOCKED", "The submission candidate BIAP_Global_v0.9.21_..._2026-12-13.docx was not found on the workstation, in any repository branch or in the connected Drive. "
                "The repository's Chapter 4 draft has no reference list. No bibliography was invented and no reference was checked."])

files = ["research/paper_portfolio_2026-10-20.json", "research/paper_portfolio_2026-10-20_entry_supplement.json", "research/paper_portfolio_2026-10-20_isin_map.json",
         "research/paper_portfolio_returns.py", "research/evaluations/cohortP_1m_2026-11-20.json", "research/evaluations/cohortP_1m_2026-11-20_tests.json",
         "research/evaluations/cohortP_1m_2026-11-20.xlsx", "research/evaluations/cohortP_1m_2026-11-20.md", "research/evaluations/cohortP_1m_2026-11-20.sha256",
         "research/evaluations/cohortP_1m_2026-11-20_posthoc_audit.csv"] + [f"research/evaluations/cohortP_1m_2026-11-20_inputs/{n}" for n in
         ("vendor_pull.json.gz", "pull2.json.gz", "per_holding.csv", "run_registered.py", "cohortP_h_tests.py", "build_evaluation.py")]
listed = {}
for line in (root / "research/evaluations/cohortP_1m_2026-11-20.sha256").read_text().split("\n"):
    if line.strip():
        h, n = line.split()
        listed["research/evaluations/" + n] = h
listed["research/paper_portfolio_2026-10-20.json"] = "0bd9066eb980d9293566c2cb682dce579f6d6fbf15e102eeb341e2e7e52621a1"
listed["research/paper_portfolio_2026-10-20_entry_supplement.json"] = (root / "research/paper_portfolio_2026-10-20_entry_supplement.json.sha256").read_text().split()[0]
listed["research/paper_portfolio_returns.py"] = "83140851d05f4dbfd71ac0bc33518f0336a90f24b8eeb811f5bbb9bccdde4668"
inv = []
for f in files:
    h = hashlib.sha256((root / f).read_bytes()).hexdigest()
    state = ("MATCH" if listed[f] == h else "MISMATCH") if f in listed else "no published hash"
    inv.append(f"| `{f}` | {(root / f).stat().st_size} | `{h}` | {state} |")
(out / "01_SOURCE_INVENTORY.md").write_text("""# Source inventory

Branch `research/cohortP-1m-eval-20261206` (commit 7d54ba8). SHA-256 of the raw file bytes. Nothing listed here was modified.

| File | Bytes | SHA-256 | Against the published hash |
|---|---|---|---|
""" + "\n".join(inv) + """

- The script at commit `5f60385` and on this branch are identical (sha256 83140851...4668). The evaluation report prints its short form as `8314085...bbb8`; that is a typo in the report.
- The ISIN map has no checksum file; it is unchanged since commit 5f60385 and names the frozen snapshot's hash.

## Chronology

| Date (2026) | Event | Outcome known? |
|---|---|---|
| 20 Oct 23:01-23:02 UTC | Cohort P frozen (commit e2d3289), 964 decisions | No |
| 21 Oct | Chapter 4 draft committed | one later session existed |
| 22 Oct | Returns script fixed (5f60385); OSF registration submitted (status last seen: pending approval) | at least one later session existed |
| 19 Nov | Alternative exit (a labelled deviation) | |
| 20 Nov | **Registered primary exit** | |
| 27 Nov | Archived price pull (primary data) | yes |
| 6 Dec | Second pull, tests, price audit: **post-outcome work** | yes |

## Not obtained

- OSF registration `6p8y7` (embargoed; the OSF API answers 401) and the protocol PDF (recorded SHA-256 47a9d62d...). Conformance with the registered text is therefore NOT verified.
- The submission-candidate manuscript.
""", encoding="utf-8")
print("built", len(SIX), "six rows;", len(cm), "nasdaq comparisons")
