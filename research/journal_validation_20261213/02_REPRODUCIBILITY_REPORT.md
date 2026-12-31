# Reproducibility report

## What was run
1. **The registered script** (commit 5f60385, unchanged) replayed offline on the archived 27 November pull: spread -8.892 pp, CI [-49.694, +12.855]; the per-holding file is byte-identical to the archived one.
2. **An independent implementation** (`scripts/independent.py`), written from the documented rules, importing no study code.

## Stock, venue and pooled level
| Level | Compared | Result |
|---|---|---|
| Stock | all 957 priced returns (914 counted plus 43 duplicate listings) | largest absolute difference 0 |
| Venue | 12 venues x BUY, SELL, benchmark, spread | largest difference 0.0005 pp (archived values are rounded to 3 decimals) |
| Pooled | BUY -2.281%, SELL +6.611%, benchmark -3.719% | equal |

Counts: 964 decisions (445 BUY, 519 SELL), 12 venues, 10 countries, 43 cross-venue ISIN duplicates, 957 priced and 7 not priced, 914 counted (427 BUY, 487 SELL), 5 delisting-rule flags.

## Why intervals differ
The point estimates do not depend on random numbers and agree. My primary implementation uses NumPy's PCG64 generator and gives [-49.82, +12.83] against [-49.69, +12.86]. A second own implementation that draws with Python's Mersenne Twister in the same order (12 x 10,000 venue draws, then 10,000 pooled draws) gives exactly [-49.694, +12.855]. Five other seeds give lower ends from -50.18 to -49.46 and upper ends from +12.82 to +12.98. The difference is generator and order only.

## Differences and weaknesses found in the original work
- Sensitivity (c) removes rows by **ticker**, not by (venue, ticker, side). Matching by row gives -9.54 instead of -9.52. No conclusion changes.
- The report prints the script hash as `...bbb8`; the file hashes to `...4668`.
- `cohortP_1m_2026-11-20.json` still says in `status` that H1-H3 were not computed, and the workbook says the same, although both contain them.
- The one-sided p-value, the BH family, the liquidity weight and the FX rule were chosen in the analysis script; the script says the protocol text does not fix them.
- TGHL was classed as a unit error because a later pull was back-adjusted for a split dated after the exit. It is not an error.

## Screen of the other securities (workbook 05)
- **Entry price against the exchange price stored at freeze** (all 914): 614 within 2%, 871 within 10%. The larger gaps are later split back-adjustment, older ledger dates (German rows), moves between screener and close, and GBP/GBp unit gaps.
- **US rows against Nasdaq's historical endpoint:** 531 of 544 compared; 527 agree within 0.5 pp and 530 within 2 pp. The only larger difference is NUWE. 13 were not available, so they have no second source (TGHL was checked separately).
- **Other unit gaps:** AFRK, PLAZ and PPP (London) have a vendor unit 100 times off the stored exchange price, but the quote never moves and never trades, so the return is 0% with either unit. They are stale rows, already flagged.
- **Large events that are correct:** SITC paid a $3.00 special distribution ([HL dividend history](https://www.hl.co.uk/shares/shares-search-results/s/site-centers-corp-usd0.1-bswvtj8/dividends)), 82% of its entry price. SNDK split 8:1 after the close on 19 November ([RTTNews](https://www.rttnews.com/story.aspx?Id=3716843)); Nasdaq shows the same adjusted prices.
- **Limit:** UK, EU and Nordic exit prices have no second source.

## Not reproduced
- The 6 December "fresh pull" drift check (-8.603): that pull's full input (with dividends) is not archived.
- Cohort F (a different cohort): outside this task.
- Conformance with the registered protocol: the text was not available.

## How to repeat
```
pip install -r scripts/requirements.txt
python scripts/run_validation.py <repo root> <out dir>                      # offline
python scripts/fetch_nasdaq.py <out dir>/03_INDEPENDENT_RETURNS.csv nq/     # network; optional
python scripts/price_audit.py <repo root> nq/ price_audit.json              # offline
python scripts/build_package.py <repo root> <out dir> price_audit.json      # offline
```
The offline steps need the archived vendor files already in `research/evaluations/`. Their redistribution is subject to the vendor's terms (see the checklist). Nasdaq's responses are not redistributed.
