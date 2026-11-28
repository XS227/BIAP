# PR3: re-read stored ESEF filings (R) and held-for-sale current totals (H), 2026-11-28

Not deployed. Owner decisions: R yes; H yes after the five-company check below; E (derived retained earnings) no.

## H against the printed balance sheets (EUR million, 31 Dec 2025)
Printed lines were read from the visible text of each issuer's official ESEF report, not from the XBRL tags.
In all of these statements the printed "total current" line **excludes** held for sale; H = that line + the held-for-sale line.

| Company | Side | printed current | printed held for sale | printed total | printed non-current | **H = total - non-current** | current + held for sale | risk level: now -> after |
|---|---|---:|---:|---:|---:|---:|---:|---|
| ENEL | assets | 33,190 | 1,095 | 178,657 | 144,372 | **34,285** | 34,285 | none -> MEDIUM |
| ENEL | liabilities | 46,307 | 756 | 131,852 | 84,789 | **47,063** | 47,063 | |
| ENI | assets | 40,862 | 8,005 | 137,069 | 88,202 | **48,867** | 48,867 | none -> LOW |
| ENI | liabilities | 34,269 | 2,026 | 84,282 | 47,987 | **36,295** | 36,295 | |
| Prysmian | assets | 9,048 | 16 | 20,190 | 11,126 | **9,064** | 9,064 | none -> LOW |
| Prysmian | liabilities | 7,380 | 6 | 13,510 | 6,124 | **7,386** | 7,386 | |
| Airbus | assets | 73,584 | 63 | 134,939 | 61,292 | **73,647** | 73,647 | none -> MEDIUM |
| Airbus | liabilities | 63,429 | 82 | 108,755 | 45,244 | **63,511** | 63,511 | |
| Terna | assets | 6,170.0 | 13.8 | 29,982.8 | 23,799.0 | **6,183.8** | 6,183.8 | none -> MEDIUM |
| Terna | liabilities | 6,732.8 | 0.2 | not printed | 15,437.1 | not applied | 6,733.0 | |

All nine H values equal the printed current line plus the printed held-for-sale line.

**Limit:** Terna tags `CurrentLiabilities` itself as 6,732.8, without the 0.2 held for sale. A tagged total wins (unchanged behaviour), so
where a filer tags its total this way the stored value excludes the group.

## What changes
- Parser (H): when a held-for-sale group is tagged and no total is tagged, total current = total - non-current, only if
  `non-current + current other than held for sale + group = total` within 0.05%. Each side separately; otherwise nothing.
- Job `global_markets.esef_reread` (R): fills only empty `current_assets`, `current_liabilities`, `retained_earnings` of European
  `latest.json` snapshots from the raw filing on disk, only if its total assets and currency equal the stored ones. Dry run by default.
- H also reaches the distress and scoring agents: scheduled scans parse filings with the same parser, so scores of companies with a
  held-for-sale group can change at their next analysis. Tag `global-v1-freeze-20261107` is not touched.
- The 23:40 UTC point-in-time snapshot reads production data, so research snapshots after the deploy include the new values.

## Staging run (copy of the stored data, network blocked)
- Dry run changed no file. Apply changed 155 snapshots (current assets 147, current liabilities 92, retained earnings 1), 0 errors;
  15 snapshots were skipped because the stored filing does not match the stored statement. About 5 minutes, 200 MB.
- 72 of the 155 use the H identity (87 values).
- Risk levels, European listings: 2,116 -> 2,203 of 3,243 (+87, unique ISIN 85); Italy 131 -> 150 (+19). No level lost.
  14 existing levels move up (LOW->MEDIUM 8, MEDIUM->HIGH 4, MEDIUM->CRITICAL 2); 26 PARTIAL -> OK.
- A second run changes nothing; copying the backup over the data restored every fundamentals file byte for byte.
