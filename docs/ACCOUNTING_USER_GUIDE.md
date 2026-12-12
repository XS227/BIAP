# Accounting test app — user guide

Staging/test only. Nothing is posted or paid: the result is at most a draft in BIAP's own test ledger. Use synthetic or test documents, never real client documents.

## 1. Add a document
More > Accounting. Upload an XML invoice, a PDF or a photo, or scan a QR code.

## 2. Read the status
- **Reading the document**: were the fields found? "Incomplete" lists the ones that were not.
- **Accounting validation**: do the figures and the VAT hold together? "Blocked" means no proposal is made.
- **Approval**: may the current draft be approved?

"No validation problems found" does not confirm that the accounting treatment is right. That is your or your accountant's judgement.
App version 0.3.28-b2 does not show these three lines yet; it shows the validation list.

## 3. Fill in or correct fields
Required fields that were not found are marked red. Type the value and save; the document is checked again and the change is logged with the old and new value. Nothing is guessed. Country is a two-letter code (NO).

## 4. Why a document is blocked
| Message | What to do |
|---|---|
| totals.net is missing | Type the net amount from the invoice |
| supplier.country is missing | Type the country code |
| VAT cannot equal or exceed gross | Check VAT and gross against the invoice; do not confirm a net of 0 |
| VAT is impossible / rate not supported / does not match the printed rate | Check net, VAT and gross |
| VAT of another country | Not handled; give it to an accountant |
| duplicate | The same file or the same invoice number is already registered |

## 5. Approve
1. Choose an account for every open line.
2. Choose the VAT code on the VAT line (25% purchases: code 1; 15%: 11; 12%: 13). Codes marked unverified cannot be approved.
3. For a possible fixed asset, the accountant confirms the account.
4. Save, read the draft, approve. Approval is refused if the amounts differ from the document. After approval the document cannot be changed.

## Duplicates
Uploading the same file again opens the earlier record. To test again, use a file with another invoice number, or correct the fields of the existing record.
