# ENEL and ENI: why the Risk agent gives no level (FY2025 ESEF reports, 2026-11-28)

Both official packages were downloaded again from the national OAMs (eMarket Storage, 1INFO) and parsed with the project parser.

## What the filings tag (EUR million, 31 Dec 2025)
| | ENEL | ENI |
|---|---:|---:|
| `Assets` | 178,657 | 137,069 |
| `NoncurrentAssets` | 144,372 | 88,202 |
| current assets **other than** held for sale | 33,190 | 40,862 |
| `NoncurrentAssetsOrDisposalGroupsClassifiedAsHeldForSale` | 1,095 | 8,005 |
| `CurrentAssets` (total) | not tagged | not tagged |
| `Liabilities` | 131,852 | 84,282 |
| `NoncurrentLiabilities` | 84,789 | 47,987 |
| current liabilities **other than** held for sale | 46,307 | 34,269 |
| `LiabilitiesIncludedInDisposalGroupsClassifiedAsHeldForSale` | 756 | 2,026 |
| `CurrentLiabilities` (total) | not tagged | not tagged |
| `RetainedEarnings` | 15,977 | not tagged |
| `RetainedEarningsExcludingProfitLossForReportingPeriod` | - | 33,209 |
| `ProfitLossAttributableToOwnersOfParent` | 4,225 | 2,608 |

The calculation linkbase of both filings gives `Assets = NoncurrentAssets + current other than held for sale + held for sale`
(and the same for liabilities); the figures add up exactly.

## Verdict
| Field | Cause | Parser bug? |
|---|---|---|
| current assets, current liabilities | No total is tagged. The rule of 2026-11-02 (`docs/BIAP_FIX_PLAN.md`, P2.2) uses the subtotal only when there is no held-for-sale group. | **No.** The rule works as written. |
| current assets, guard | The rule looked for one of the three IFRS names of the asset-side group. ENEL and ENI use another, so the parser would take the subtotal as the total (33,190 and 40,862), against the rule. | **Yes. Fixed in this change.** |
| ENI retained earnings | Only "excluding profit of the period" is tagged; a total would have to be derived. | **No** (no total in the filing). |

## Effect on risk levels (European listings, copy of the stored data, network blocked)
3,243 listings, 1,938 with their raw filing stored. Only current assets, current liabilities and retained earnings are changed.
The baseline equals the earlier count on all 2,824 listings both runs cover.

| Option | in this change | listings with changed values, EU / IT | gain a level, EU / IT | lose a level | existing level changes, EU / IT |
|---|---|---:|---:|---:|---:|
| F: guard fix on the stored values | yes | 0 / 0 | 0 / 0 | 0 | 0 / 0 |
| R: F + re-read the stored filing with today's parser | no | 93 / 20 | 55 / 10 | 0 | 8 / 3 |
| H: R + total = `Assets - NoncurrentAssets` when held for sale (same for liabilities), only if it adds up | no | 153 / 29 | 87 / 19 | 0 | 14 / 4 |
| E: H + retained earnings = excluding-profit + owners' profit | no | 205 / 51 | 87 / 19 | 0 | 22 / 7 |

- Levels now: 2,116 of 3,243 (IT 131 of 193). H or E: 2,203 (IT 150).
- IT gaining under R: A2A, AC5, DAN, ELN, ENV, FNM, GHC, IP, RCS, YACHT. Under H also: ARIS, BZU, ENEL, ENI, ERG, NEXI, PRY, SES, TRN.
- Under H, ENEL becomes MEDIUM and ENI LOW (both `OK`). The identity gives ENEL current assets 34,285 and current liabilities 47,063,
  the same figures as the non-official snapshot stored on 2026-09-17.
- No German listing gains under any option.

## Why a parser change alone changes nothing in production
Under `BIAP_GLOBAL_ONLINE_FIRST=1` fundamentals snapshots are kept in memory only (`cached_fundamentals._write`), so the stored copies
the Risk agent reads are not updated (newest on the server: 2026-10-28). Options R, H and E need (1) a decision to store re-normalised
snapshots and (2) a one-off job that rewrites them from the stored filings.

## Owner decisions
1. Re-read the stored filings and store the result (R)?
2. Change the P2.2 rule to take total current items from the balance-sheet identity when a held-for-sale group exists (H)? It changes
   inputs of the distress and scoring agents too, not only Risk.
3. Derive retained earnings (E)? No new levels; 8 more existing levels change than under H in the EU. Interim dividends shown outside
   retained earnings would overstate it, so each issuer's equity layout should be checked first.
