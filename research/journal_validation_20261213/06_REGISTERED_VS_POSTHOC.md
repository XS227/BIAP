# Registered result and post hoc variants

Exit 20 November 2026. Spreads in percentage points, 95% bootstrap interval, 10,000 draws, seed 20261020. Intervals here come from the independent implementation
(different generator), so their ends differ slightly from the archived ones.

**Only row A is the registered result: H1 is not supported.** Every other row is post hoc and cannot confirm H1.

| Set | H1 spread | 95% CI | Interval above 0 | H2 BUY excess | H3 SELL excess | H2 venues (BH) | H3 venues (BH) |
|---|---|---|---|---|---|---|---|
| A: as registered (includes London) | -8.89 | [-49.82, +12.83] | no | +1.44 | +10.33 | 1 | 8 |
| B: post hoc, London excluded entirely | +11.08 | [+8.13, +14.11] | yes | +1.81 | -9.27 | 1 | 8 |
| C: post hoc, six suspect securities excluded | +10.69 | [+7.89, +13.40] | yes | +1.44 | -9.25 | 1 | 9 |
| D: post hoc, all rule-flagged excluded | +10.55 | [+7.85, +13.13] | yes | +1.68 | -8.87 | 1 | 8 |
| E: post hoc, three CONFIRMED errors excluded (GVMH, PDL, NUWE) | +10.82 | [+8.13, +13.49] | yes | +1.44 | -9.38 | 1 | 9 |
| F: post hoc, three confirmed errors replaced by evidence-based returns (0%, -23.3%, -31.0%) | +10.82 | [+8.03, +13.52] | yes | +1.44 | -9.38 | 1 | 9 |
| G: post hoc, US price returns taken from Nasdaq history instead of the vendor | -8.67 | [-49.64, +13.04] | no | +1.44 | +10.11 | 1 | 8 |

Removed rows: B 69, C 6, D 21.

## Documented errors versus suspicious observations

| Set | Confirmed errors | Valid (wrongly flagged) | Unresolved or only suspicious |
|---|---|---|---|
| C (six) | GVMH, PDL, NUWE | TGHL | EGY, TLIK |
| D (21) | GVMH, PDL, NUWE | TGHL | EGY, TLIK and 15 stale-quote rows |

## One row drives the registered sign

| Row removed alone | Its return % | Registered spread without it |
|---|---|---|
| DE:FRANKFURT TLIK SELL | -33.8 | -9.00 |
| GB:LSE EGY SELL | -15.3 | -9.37 |
| GB:LSE GVMH SELL | +9900.0 | +10.78 |
| GB:LSE PDL SELL | -99.2 | -9.55 |
| US:NASDAQ NUWE SELL | +520.0 | -8.67 |
| US:NASDAQ TGHL SELL | -41.3 | -8.90 |

GVMH, a suspended share with a unit error, moves the pooled spread by about 19.7 points.

## SUPPLEMENTARY bootstraps (not registered)

| Set | Country-cluster 95% CI | Hierarchical (country, then stock) 95% CI | Stock-level pooled spread and CI |
|---|---|---|---|
| A: as registered (includes London) | [-55.35, +12.86] | [-107.70, +15.00] | -7.88 [-51.10, +15.22] |
| B: post hoc, London excluded entirely | [+8.58, +13.61] | [+6.31, +16.25] | +12.93 [+8.71, +16.72] |
| C: post hoc, six suspect securities excluded | [+8.00, +13.38] | [+6.04, +15.42] | +13.36 [+10.35, +16.26] |
| D: post hoc, all rule-flagged excluded | [+7.70, +13.43] | [+5.91, +15.47] | +13.42 [+10.28, +16.39] |

## What a positive post hoc spread does and does not show

- It is one one-month window. Resampling stocks or countries does not measure how the spread would vary from month to month.
- National benchmarks fell 3.72% on average. No adjustment for beta, size or volatility was made, so weak SELL names falling more in a falling market cannot be ruled out as the explanation.
- The exclusion rules were chosen after the outcome was seen.
