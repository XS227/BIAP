# BIAP Accounting Agent (development preview)

Independent of investment research. Shared engine candidate for SIpress.
Run from repository root with Python 3:
```
python3 -m modules.accounting_agent.cli extract invoice.pdf
python3 -m modules.accounting_agent.cli validate draft.json
python3 -m unittest modules.accounting_agent.test_core modules.accounting_agent.test_documents -v
```
Extraction requires pdftotext (Poppler) and Tesseract installed locally. PDF extraction reads at most the first ten pages; scanned PDFs require manual extraction in this preview. Output is untrusted text, not a validated accounting entry. No AI field mapping, persistent duplicate registry, provider credentials, MCP server or production UI is enabled yet.

## Provider roadmap
Tripletex, Fiken, PowerOffice Go, product-specific Visma, Fortnox, e-conomic, SAP S/4HANA, SAP Business One, SAP ECC, Dynamics 365, Xero and QuickBooks. All are NOT CONNECTED. Each needs its own authentication, permission and sandbox validation. Never request customer passwords. No posting or payment functionality.

## Security
Local preview only; do not expose document parsing to public traffic. Production requires isolated parser workers, tenant-scoped storage, approval records, audit logs, provider-specific idempotency, retention policies and security review. Extracted document text must never be treated as agent instructions.

## Company-scoped review workspace
See [WORKSPACE.md](WORKSPACE.md) for persistent duplicate detection, tenant-scoped drafts, review-only exports and read-only SIpress capability discovery. The local workspace does not implement authenticated remote access or external posting.
