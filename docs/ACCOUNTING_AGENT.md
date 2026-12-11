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

## Privacy and security

- **Tenant isolation:** the authenticated user id selects the tenant; each tenant has its own SQLite file under `<data root>/accounting/<hash>/` (directory mode 0700).
- **Uploaded files are processed in memory and not stored** — only their SHA-256 and the extracted fields. They are never sent to third parties; the existing AI proxy is not called by this module. No sample client data is committed (tests use synthetic documents built in code).
- **Untrusted documents:** XML with a DTD/entity declaration is refused; sizes are capped (XML 5 MB, upload 10 MB, PDF text 30 pages); QR links are shown, never fetched; document text never reaches an instruction path (tested).
- **Credentials:** none exist in this phase (the sandbox adapter needs none). Encrypted credential storage and OAuth are part of the first live adapter.
- **Retention/deletion:** `DELETE /documents/{id}` removes the extracted content and draft entries; approved entries are accounting records and are kept (the delete is refused and audited). Statutory retention of the *original* document (e.g. five years in Norway) is the customer's duty — BIAP does not keep the original. A configurable retention policy and GDPR/DPA review are **not done**.

## API (all need a user token; 404 while the flag is off)

`GET /global/accounting/status` · `POST /documents` · `GET /documents` · `GET /documents/{id}` · `DELETE /documents/{id}` · `PUT /entries/{id}` · `POST /entries/{id}/approve` · `POST /entries/{id}/reject` · `POST /entries/{id}/submit` · `GET /entries` · `GET /audit` · `GET|PUT /chart` · `POST /advisor`.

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
- OCR of scanned PDFs and photos (no OCR engine on the server). Photos/images are decoded for QR/barcodes only if `zxing-cpp` or OpenCV is installed on the server; otherwise the server says so. The in-app camera scanner needs the new `expo-camera` dependency (native rebuild) and **has not been run on a device**.
- Line-item extraction from PDF text or OCR (text sources give totals/header fields only).
- Sales invoices, payments, bank reconciliation, multi-currency revaluation, VAT return.
- Per-tenant chart upload UI (API exists: `PUT /chart`); the default chart is a **sample**, labelled as such. VAT codes in it are sample codes.
- Rule base of the advisor is small and hand-written; Norwegian section references are marked "verify". No language model.
- Signed downloadable agent package, MCP server, role model (the user id is the tenant; no multi-user tenants/permissions), document retention policy, GDPR/DPA review, rate limiting.
- Plugging into the Performance agent: that work is merged behind its own flag (`PERFORMANCE_AGENT_ENABLED`, off; enablement plan PR #135 still open). This module only adds files, one More-menu row, one router include and one tab-layout registration and **does not change any Performance, Risk, DMA, BUY-decision or dataset code**.

## Tests

`analysis/tests/test_accounting_agent.py` (43, synthetic fixtures: extraction, QR/barcode, priority and differences, duplicates, VAT, balanced entries, credit notes, approval, audit chain, tenant isolation, adapter retries/idempotency, advisor, HTTP flow) and `mobile-global/tests/accounting-format.test.mjs` (5).

## Screenshots

`docs/screenshots/accounting/` — web render of the real screens against a local server with the flag on and **synthetic** documents (company "Test Supplier AS", synthetic organisation number). The camera view cannot be shown on the web; the scan screen shows the paste fallback.
