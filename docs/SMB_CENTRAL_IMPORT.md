# SMB Central Data Import (0.3.35)

Two endpoints under `/global/smb` (bearer token, flag `SMB_MODULES_ENABLED`, per-company scope via header `X-BIAP-Company`). The file is sent with every call and processed in memory; **nothing is stored by `preview`** and no file is ever kept. No network, no LLM.

Code: `analysis/global_markets/smb/import_plan.py`, routes `analysis/global_smb_import_routes.py`, tests `analysis/tests/test_smb_import_plan.py`. The row validation is the existing `importer.normalize` (unchanged).

## What is detected
* **File kind** from the content (PDF magic, zip/xlsx, otherwise `.csv`/`.txt`).
* **Module per sheet**: (1) sheet name, module id, title, or an English/Norwegian synonym (`Regnskap`, `Kampanje`, `Prising`, `Kunder`, `Nøkkeltall`, `Kundereise` ...); (2) otherwise the header match score against each module's fields and aliases. A module is chosen only with score >= 0.6, at least two matched columns and a margin of 0.12 to the runner-up. Anything else is listed in `unmatchedSheets` with the reason - never guessed.
* **Header row**: among the first 8 rows the one matching module columns best (title rows above are skipped and noted).
* **Columns**: `columns:[{header, field}]` and `unmatchedColumns`. Order does not matter.
* **Periods**: `periods`, `periodRange`; Excel dates and whole-number years are converted to `YYYY-MM` / `YYYY`.
* **Currency**: from the Financial Health `currency` column, an extra `currency`/`valuta` column on any sheet, or a README row `Currency | NOK`. A mismatch with the company currency gives a warning and status `partial` with `currencyMismatch:true`; those modules are **never saved and never relabelled**. No currency in the file: the company currency is used and the note says so.
* README/guide sheets (`README`, `info`, `columns`, ...) are ignored (`ignoredSheets`). Two sheets for the same module: both marked `invalid` (never merged). At most 30 sheets, 5000 rows and 60 columns per sheet, 12 MB per file.

## Preview response (per module)
`module, sheet, detectedBy (name|headers|filename|request), status (ready|partial|invalid|empty), recordCount, validCount, droppedIfPartial, periods, missing[{field,rows,note}], invalid[{row,column,message}], duplicates[{key,period,rows}], willReplace{exists,existingRows,existingPeriods,overlapPeriods,source}, currency, unmatchedColumns, notes`. Top level: `kind, fileSha256, currency, modules, unmatchedSheets, ignoredSheets, warnings, readyModules, canImportAll`.

## Commit rules
`POST /import/commit {filename, contentBase64, approve:[module|"all"], replace:[module], rows?, expectSha256?}` re-parses the file, then per approved module:
* `invalid`/`empty`, currency mismatch, module in several sheets: skipped with a reason.
* Existing data and the module is not in `replace`: skipped with `existing data – replace not approved`. Nothing is overwritten silently.
* `partial`: only the valid rows are saved, and only because the module was approved; the response gives `partial:true, droppedRows`.
* Saved as source `xlsx`/`csv`/`pdf`, `confirmed:true`, currency from the company profile; each module is written atomically on its own (a failure of one is reported in `skipped`, the others are unaffected).
* `"all"` means every module with status `ready`. `expectSha256` (from preview) guards against a changed file (409).
* The demo company refuses imports (409): demo and real data stay separate.
* A history entry is written per saved module (when the history helper exists).

## PDF
Text-based statements only (existing rule-based extractor). Preview returns `extracted:{module:"risk", fields:[{field,value,found,source,ambiguous?}], rows, stillMissing, requiresConfirmation:true}`; figures not found are `found:false, value:null` - never zero, never invented; the reporting year is not guessed. A PDF without text layer returns 422 `no text layer – cannot extract` (no OCR). Commit saves only when the caller sends the user-confirmed `rows:{"risk":[...]}` with `approve:["risk"]`; they go through the normal validation (all required figures present).

## Safety
Workbooks are read read-only with cached values (formulas, macros and external links are never evaluated or followed; an uncached formula reads as empty). Text starting with `=` in a text field is rejected. Zip size/ratio limits, corrupt or password-protected files and unsupported types give a 422 with a readable message, never a 500.

## Example
```
POST /global/smb/import/preview   {"filename":"fjordbakeri.xlsx","contentBase64":"..."}
POST /global/smb/import/commit    {"filename":"fjordbakeri.xlsx","contentBase64":"...","approve":["all"],"replace":["kpi"],"expectSha256":"<fileSha256>"}
-> {"saved":[{"module":"kpi","rowCount":12,"replaced":true,"source":"xlsx","partial":false,"droppedRows":0}],"skipped":[],"message":"..."}
```
