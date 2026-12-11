# BIAP Sustainability Intelligence — research-only prototype

Goal: freeze the BIAP universe, locate FY2024 issuer reports, screen for MIA-R,
PTA-R and ECA evidence, then admit 105 issuers with reviewed source-linked
inputs. Do not select by agent scores or favorable outcomes. Preserve original
cohort, replacement reasons, market/sector strata and holdout separately.

## Status / non-goals

This is an isolated screening prototype, not a deployed product or completed
dataset. It does NOT run the agents, change their definitions, use a keyword
hit as a coded value, or claim that 7,600 listings are 7,600 unique issuers.
Semantic extraction/reviewer calibration, actual agent adapters, final
sample selection and Excel export remain to be implemented/validated. The
FY2024 boundary is intentional to preserve the paper's time frame; do not
substitute FY2025 outcomes. Retrospective restatements need explicit lineage
and a documented sensitivity check. English keyword leads alone are not a
multilingual extraction system. PDF scans without text and blocked sources
remain unresolved, not evidence of absence.

## Runbook (research VPS, Python 3.10+)

Use a separate checkout and dedicated unprivileged research process; do not
run as the production API user. Install pypdf in a dedicated virtualenv for
PDF text extraction. Restrict egress to public HTTPS, and set a disk quota.
The prototype refuses redirects and fails closed on unavailable robots.txt.
Confirm publisher authorization before adding a report CDN domain.

From analysis/ in this branch:

    python -m sustainability_intelligence --data-root /var/lib/biap-global \
      --out "$HOME/biap-sustainability-research"

The first invocation freezes schemaVersion 24 universe snapshots from
universe/<country>/<exchange>.json. It does not refresh or modify them.
Inspect snapshot errors, listing/issuer counts, stale snapshots and missing
LEI/ISIN before fixing the research population. LEI then ISIN then venue/ticker
are preliminary identity keys; resolve cross-listings/share classes before
sample selection. Snapshot count is not a live ledger membership guarantee.

Optional public source discovery (20 exact ISINs per request, resumable):

    python -m sustainability_source_leads --out "$HOME/biap-sustainability-research" \
      --contact "REPLACE_WITH_OPERATOR_CONTACT" --limit 200

This uses https://query.wikidata.org/sparql as a lead index only, not primary
evidence. It does not guess an issuer from its name or auto-approve a domain.
Honor service restrictions and stop on an error. For no-match issuers, use
official exchange/regulator filings or manually verified issuer URLs.

After independently checking the issuer identity (LEI/ISIN, filing or exchange
reference), create a seeds.json keyed by the frozen id. Example schema
(placeholders, not a real approved issuer):

    {"ISIN:EXAMPLE": {"verified": true,
      "identity_reference": "verified official issuer identity URL and reviewer/date",
      "urls": ["https://example.com/annual-report-2024"]}}

Use only genuinely verified domains; each seed may include the verified IR
site, report microsite or official PDF CDN. Do not use the example as a seed.
Scan up to 10 new verified issuers per invocation:

    python -m sustainability_intelligence --data-root /var/lib/biap-global \
      --out "$HOME/biap-sustainability-research" --seeds /path/to/verified-seeds.json \
      --scan --limit 10 --max-pages 12

Downloaded documents are content-addressed; their extracted text, source
URL, page and time are retained. Results are in screen/*.json and
screening.csv. A failed scan is retained for review; --retry explicitly
reprocesses scans, not normal incremental operation. No automatic retries
or access-control bypass. Restrict disk usage before increasing limits.

    python -m sustainability_review_queue --out "$HOME/biap-sustainability-research" --limit 10

Creates per-issuer review templates, never overwriting an existing review.
Review source evidence before coding. State UNKNOWN must remain unknown
unless source evidence supports PRESENT or ABSENT (absence needs an explicit
source, not a failed keyword search). Each coded field requires value,
source SHA256, 1-based page, exact quote and reviewer. Review approval is
manual. PTA observations also need year, metric, unit, boundary and method;
at least 3 distinct comparable observations, including FY2024. The gate
checks evidence references and basic comparability; it cannot guarantee
semantic correctness. A claim's assurance flag must match the specific
claim and scope, not merely the existence of an assurance report.

Run the first command again (without --scan) to regenerate screening.csv
after review. A true ready flag is a preliminary evidence gate only, not
an agent result or final validation. Do not run full sample scoring until
105 accepted inputs and the frozen research protocol are reviewed.

## Remaining implementation before deployment

- Live VPS checkout, snapshot/ledger reconciliation and disk/network budget.
- Reliable official issuer domain discovery, alternate official filings,
  multilingual/table extraction, source-linked semantic coding with a
  configured extractor and human adjudication.
- Pin exact MIA-R/PTA-R/ECA code and contracts from the research repository,
  map typed values and validated claim traces, validate actual schemas;
  this prototype's field gate is not a substitute for that integration.
- Pre-register replacement and selection rule (same stratum if possible,
  reasons recorded, no selection on scores); maintain original cohort.
- Add a sample exporter and workbook after verified data, then final tests.
- Execute software unit tests, legal/operational review and a 10-issuer pilot
  before any bulk network scan. No live scan or agent test was executed
  when authoring this prototype (VPS unavailable).
