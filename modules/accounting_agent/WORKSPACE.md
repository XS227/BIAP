# BIAP Accounting Agent — independent review workspace

This is a provider-neutral, local accounting document review module, not a certified
accounting ledger. It does not submit, book, pay or send invoices. The separate
SIpress adapters expose provider capabilities for future authorized integrations.

## Workflow
1. Normalize extracted invoice/receipt data into JSON.
2. Validate document totals and line amounts.
3. Save a company-scoped draft; identical retries are idempotent and conflicting
   invoice numbers are blocked.
4. Export a review-only JSON envelope for the selected provider.
5. The responsible accountant must approve and map tax, accounts and provider-specific
   fields before a later integration can transmit a document.

```sh
python3 -m modules.accounting_agent.workspace providers --sipress-cli /var/www/sipress/modules/bin/sipress
python3 -m modules.accounting_agent.workspace --db /private/path/review.sqlite3 ingest company-a invoice.json
python3 -m modules.accounting_agent.workspace --db /private/path/review.sqlite3 list company-a
python3 -m modules.accounting_agent.workspace --db /private/path/review.sqlite3 export company-a DRAFT_ID --provider fiken
python3 -m unittest modules.accounting_agent.test_core modules.accounting_agent.test_workspace
```

Example input:

```json
{"kind":"purchase_invoice","supplier_id":"supplier-1","invoice_id":"INV-1","currency":"NOK","date":"2026-12-04","net":"100","vat":"25","gross":"125","lines":[{"net":"100","vat":"25"}]}
```

Supported catalog: Tripletex, Fiken, PowerOffice Go, Visma eAccounting/Spiris,
Fortnox, e-conomic. Catalog discovery verifies available operations only, not
credentials or provider connectivity. The existing SIpress adapters principally
support customer/sales documents; purchase-ledger posting is not implemented.
No automatic tax classification, OCR, file upload, mobile UI, bank reconciliation
or external submission is implemented in this module. Future authenticated UI/API
must enforce company membership, role-based approval, tenant-specific credentials,
idempotency, fiscal jurisdiction and verified provider mappings. Do not copy company
financial data or keys into Git.
