# Accounting & ERP Agent (BIAP Global > More) — Phase 1

Implements GitHub issue #141, phase 1. **This is a development release behind a flag (`AI_ACCOUNTING_ENABLED`, default off). No live accounting provider is connected, nothing is posted or paid, and nothing is deployed by this PR.**

## What it does

1. **Input** — upload an invoice (EHF/Peppol BIS 3.0 or other UBL 2.1 XML, PDF, image) or scan a QR code / barcode with the camera.
2. **Extraction** — structured XML is read first (`accounting/invoice.py`); a PDF's embedded XML (ZUGFeRD/Factur-X style) counts as structured; QR/barcode payloads (`barcode.py`: Swiss QR-bill, EPC/SEPA QR, Finnish virtual barcode v4) and the PDF text layer (`docextract.py`) are compared with it. Priority is structured > QR/barcode > text. Differences are **flagged, not merged silently**; a field missing in every source stays missing (never invented).
3. **Validation** (`validate.py`) — required fields, line sum vs net, net + VAT vs gross, VAT per rate, VAT-rate table by supplier country, Norwegian organisation-number modulus-11 check, VAT number vs organisation number, supplier-name change for a known organisation number, duplicates (same content hash; same supplier + invoice number; same supplier + date + gross as a *possible* duplicate), closed accounting period, tenant chart/VAT-code presence.
4. **Journal proposal** (`journal.py`) — balanced debit/credit lines in exact decimal arithmetic: expense line(s), input VAT per rate bucket, supplier payable; a credit note reverses the sides. Every line shows its reasoning. Accounts come from the **tenant's chart of accounts** (keyword rules of that chart). If no account can be derived the line stays *open* and the entry **cannot be approved until the user chooses**. Rounding differences up to 0.05 go to the tenant's rounding account, larger differences stay a problem.
5. **Approval** — entries are drafts. Approval needs an explicit `confirm`, the reviewed version number (a changed entry must be reviewed again), a balanced entry with all accounts chosen, a non-blocked document and an open period. Approved entries are saved in **BIAP's own ledger** (per-tenant SQLite, `accounting/ledger.py`).
6. **External system** — only through an adapter, only for an approved entry, only with a **second explicit approval** and an idempotency key; only a **draft** can be created (the adapter interface has no post/pay call). A provider that cannot create drafts → stop and explain. Transient failures are retried (3×, back-off) with the same key; replays return the first result.
7. **Advisor** (`advisor.py`) — chat panel answering accounting questions about the tenant's documents and entries; cites the rule (IFRS paragraph, EU VAT Directive article, national rule), states a confidence, says "I am not sure" when nothing matches, marks national references "verify with a qualified accountant". It is read-only by construction (receives data, no ledger handle) and treats document text as data, never instructions. **No language model is wired in this release.**
8. **Audit log** — append-only, hash-chained (`verify_audit()` detects any edit), records upload, validation result, proposal, edit, approval, rejection, external retries/failures/draft creation, advisor use (no question text).

## Completing a document by hand

A missing required field (supplier name, invoice number, issue date, currency, gross amount) used to leave a photo, scan or QR document blocked with no way forward. Now the review screen lists **every** header field, highlights missing required ones (red, "required, not found") and lets the user type any of them (`PUT /documents/{id}/fields`). The server normalises and checks each value (dates, 3-letter currency, 9-digit organisation number, amounts), marks it `typed by you` / provenance `user`, **audits old and new value**, re-runs the full validation, and when nothing blocks the document creates the draft journal proposal (an earlier draft of the same document is marked rejected/superseded). It is refused once an entry of the document is approved. Typed values get no special trust: a typed net that does not add up with VAT and gross still blocks. OCR and QR sources give no line items, so the person chooses the accounts and, without a VAT breakdown, the VAT code, as before. A gross-only document (QR) needs the net amount typed to balance; the proposal says so.

## Server-side OCR and barcode decoding

- **Tesseract 5** with the **English and Norwegian** language data (`eng+nor`, override with `BIAP_OCR_LANGS`) reads photographed/scanned invoices (PNG, JPEG, WebP, BMP, TIFF, GIF) and scanned PDFs (the embedded page image of the first 5 pages; no PDF renderer needed).
- **zbar** (`zbarimg`) decodes QR codes and barcodes in uploaded images; zxing-cpp/OpenCV remain as fallbacks. Decoded payloads go through the same parser as camera scans.
- Both are called as external programs (`accounting/ocr.py`): fixed argument lists, no shell, timeouts, output caps, a private temp directory. Every image is first validated and re-encoded to a clean grayscale PNG with Pillow (10 MB / 40 MP caps, EXIF rotation applied, SVG and other non-raster formats refused) and zbar is told to read it as PNG, so neither program sees the original upload.
- OCR text is **evidence of the lowest priority** (structured > QR/barcode > text). Only fields that are literally found are taken; noise with no recognisable field is ignored; the response says "low confidence" with the mean word confidence; line items are never read from OCR text. Text in an image is data, never an instruction.
- `GET /status` reports `ocrAvailable`, `ocrLanguages`, `imageBarcodeDecoder` from the real installation. If a program is missing the upload still works for XML/QR payloads and says why OCR was skipped.
- **Server install (not done by this PR):** `apt-get install tesseract-ocr tesseract-ocr-eng tesseract-ocr-nor zbar-tools`. Sandbox without root: `eval "$(scripts/accounting_ocr_sandbox.sh <dir>)"` unpacks the packages into `<dir>` and exports the paths. Pillow was added to `analysis/requirements.txt`; `segno` (QR generator) is needed only by the tests and they skip without it.
- **Accountant review file:** `docs/ACCOUNTING_CHART_AND_VAT_SAMPLE.xlsx` (sample chart, VAT-code mapping, VAT rates by country, posting rules, open questions), regenerated with `python scripts/export_accounting_chart_xlsx.py`.

## Privacy and security

- **Tenant isolation:** the authenticated user id selects the tenant; each tenant has its own SQLite file under `<data root>/accounting/<hash>/` (directory mode 0700).
- **Uploaded files are processed in memory and not stored** — only their SHA-256 and the extracted fields. They are never sent to third parties; the existing AI proxy is not called by this module. No sample client data is committed (tests use synthetic documents built in code).
- **Untrusted documents:** XML with a DTD/entity declaration is refused; sizes are capped (XML 5 MB, upload 10 MB, PDF text 30 pages); QR links are shown, never fetched; document text never reaches an instruction path (tested).
- **Credentials:** none exist in this phase (the sandbox adapter needs none). Encrypted credential storage and OAuth are part of the first live adapter.
- **Retention/deletion:** `DELETE /documents/{id}` removes the extracted content and draft entries; approved entries are accounting records and are kept (the delete is refused and audited). Statutory retention of the *original* document (e.g. five years in Norway) is the customer's duty — BIAP does not keep the original. A configurable retention policy and GDPR/DPA review are **not done**.

## API (all need a user token; 404 while the flag is off)

`GET /global/accounting/status` · `POST /documents` · `GET /documents` · `GET /documents/{id}` · `DELETE /documents/{id}` · `PUT /documents/{id}/fields` · `GET /field-spec` · `PUT /entries/{id}` · `POST /entries/{id}/approve` · `POST /entries/{id}/reject` · `POST /entries/{id}/submit` · `GET /entries` · `GET /audit` · `GET|PUT /chart` · `POST /advisor`.

Separate scopes, as the issue asks: **inspect** (GET routes), **prepare a draft** (upload/edit/propose), **explicitly approved submission** (`/approve`, then `/submit` with `externalApproval`). A signed agent package and MCP tools that expose these three scopes separately are **not built yet**.

## Provider capability matrix (honest status)

| Provider | Status in this PR | Auth (planned) | Read | Create draft | Post/pay |
|---|---|---|---|---|---|
| Sandbox (mock) | **implemented**, tests/demo only | none | yes | yes | no |
| Tripletex | not implemented | consumer + employee token | planned | to verify in the API | never |
| Fiken | not implemented | OAuth 2.0 | planned | to verify in the API | never |
| PowerOffice Go | not implemented | OAuth 2.0 client credentials | planned | unverified | never |
| Visma (per product) | not implemented | product-specific | planned | unverified | never |
| Fortnox | not implemented | OAuth 2.0 | planned | unverified | never |
| e-conomic | not implemented | app + agreement grant token | planned | unverified | never |
| Xero | not implemented | OAuth 2.0 | planned | draft bills/journals: to verify | never |
| QuickBooks | not implemented | OAuth 2.0 | planned | unverified (may be "stop and explain") | never |
| Dynamics 365 | not implemented | Microsoft Entra ID | planned | unverified | never |
| SAP S/4HANA, Business One, ECC | not implemented | customer-specific | no | no | never |

"Unverified" means the provider's API behaviour has not been checked by us; the first adapter (Tripletex or Fiken, depending on pilot access) must confirm draft support before it is enabled.

## Not yet implemented

- Any live provider, OAuth flows, encrypted credential store, token refresh.
- OCR quality beyond clean, printed text (handwriting, skewed or low-light photos, HEIC) is untested; OCR works only where Tesseract/zbar are installed (see *Server-side OCR and barcode decoding*). The in-app camera scanner needs the new `expo-camera` dependency (native rebuild) and **has not been run on a device**.
- Line-item extraction from PDF text or OCR (text sources give header fields and totals only; OCR output is always low confidence).
- Sales invoices, payments, bank reconciliation, multi-currency revaluation, VAT return.
- Per-tenant chart upload UI (API exists: `PUT /chart`); the default chart is a **sample**, labelled as such. VAT codes in it are sample codes.
- Rule base of the advisor is small and hand-written; Norwegian section references are marked "verify". No language model.
- Signed downloadable agent package, MCP server, role model (the user id is the tenant; no multi-user tenants/permissions), document retention policy, GDPR/DPA review, rate limiting.
- Plugging into the Performance agent: that work is merged behind its own flag (`PERFORMANCE_AGENT_ENABLED`, off; enablement plan PR #135 still open). This module only adds files, one More-menu row, one router include and one tab-layout registration and **does not change any Performance, Risk, DMA, BUY-decision or dataset code**.

## Tests

`analysis/tests/test_accounting_*.py` (extraction, amounts and country per layout, owner cases, VAT consistency, approval, audit chain, tenant isolation, OCR; OCR tests need Tesseract/zbar and otherwise skip) and `mobile-global/tests/accounting-format.test.mjs`. Full validation report with invoices: `python scripts/accounting_validation_report.py <new dir> --phone <files> --phone2 <files>`. User guide: `docs/ACCOUNTING_USER_GUIDE.md`.

## Screenshots

`docs/screenshots/accounting/` — web render of the real screens against a local server with the flag on and **synthetic** documents (company "Test Supplier AS", synthetic organisation number). The camera view cannot be shown on the web; the scan screen shows the paste fallback.

## Owner-approved defaults and rules (12 Dec 2026)
- Sample chart (tenant-configurable, not mandatory): 6420, 6500, 6510, 6540, 6800, 6810, 7740 (rounding), 7770, 7790. `inputVatAccount` (default 2710) is a tenant setting; VAT codes carry no account.
- A VAT code without `"verified": true`, a VAT line without a code, and an UNVERIFIED capitalisation limit block approval. Low-rate input VAT is code 13 (12 is raw fish). Sales codes are listed for review only; 32's percentage is UNVERIFIED.
- Capital assets: `capitalisation` holds date-effective limits (15 000 through 2023, 30 000 from 2024, 3 years; skatteloven § 14-40). Only at or above the limit: `fixedAssetAccount` is proposed and the accountant must confirm; below it the purchase is expensed regardless of life.
- Test cases with hand-written expectations: `analysis/tests/accounting_owner_cases.py`; PASS/FAIL workbook: `scripts/export_accounting_results_xlsx.py`.

## VAT consistency (after the INV-5202 report)
- Amounts are read by their label (`amounts.py`); conflicting or ambiguous values are left empty. Country only from an explicit "Land:/Country:" line.
- Blocked, no proposal: missing net (without line items), VAT without supplier country, impossible or unsupported VAT, VAT not matching the printed rate, VAT of another country than the tenant's `jurisdiction`.
- Stored documents are validated again on every read and at approval. An entry must match the document's net, VAT and gross; being balanced is not enough.
- A document reports `extraction`, `validation` and `approval` separately.

## How a document moves through the checks

1. `docextract.py` reads each source (XML, QR/barcode, PDF text, OCR) and merges by priority. `amounts.py` reads net, VAT, gross, the VAT rate and the supplier country from labelled text; `€`/`£` give the currency when no code is printed.
2. `validate.py` returns `ok`, `needs_review` or `blocked`. Blocked means no journal proposal.
3. `journal.py` proposes a draft; `check_entry` and `check_against_document` must both be empty before approval.
4. `ledger.py` re-validates on every read and at approval, so records saved under older rules are judged by the current ones.

Rate tables are partly unverified. Date-dependent rows (by invoice date): Finland 14% up to 2025-12-31 and 13.5% from 2026-01-01 (vero.fi); Swedish food 12% / 6% (2026-04-01 to 2027-12-31, riksdagen.se), a warning only.
