# Read-only accounting connectors: status and plan (2026-12-28)

Rule for all connectors: **read-only first; no posting, no payment; drafts only and only in a later, separately approved phase.** Credentials are never stored by BIAP
(held in memory for the session, redacted in logs and errors). Sandbox/test environments only until the owner approves otherwise.

| Provider | Auth | Status in this branch |
|---|---|---|
| Tripletex | Consumer token (issued to the integration partner) + employee token (created by the customer) exchanged for a short-lived session token; HTTP Basic with user `0`. Tripletex has no OAuth for the API. | `accounting/readers.py` `TripletexReader`: test host `api-test.tripletex.tech` only; accounts and balance sheet via GET. Mock-tested; **not run against a real sandbox** (no credentials available). Session handshake path/verb must be verified against the current OpenAPI description. |
| Fiken | OAuth 2.0 authorization code | `FikenOAuth` + `FikenReader`: state check, token kept in memory, GET only, only company slugs listed in `BIAP_FIKEN_TEST_COMPANY_SLUGS`. Authorize/token URLs and field names are **unverified** (marked in code). Mock-tested only. |
| Fortnox | OAuth 2.0 authorization code (read scopes only, e.g. bookkeeping/company information) | Plan: same shape as `FikenReader` (`FortnoxReader`): account list, trial balance by period, SIE export if the scope allows. Needs a developer account and a test tenant. |
| e-conomic | App secret token + the customer's agreement grant token (two headers) | Plan: `EconomicReader`: accounts and entries for a financial year, GET only. Needs an app registration and a demo agreement. |

What a connector produces: a balance-sheet **proposal** for the SMB `risk` module (`readers.risk_proposal`, NS 4102 account ranges for Norway; Sweden, Denmark and Finland
use other charts and need their own mapping tables). The proposal always goes through the user's confirmation step before anything is calculated.

Needed from the owner before any real sandbox run: Tripletex consumer token + a test employee token, a Fiken developer app (client id/secret) and a test company slug,
and approval for the Fortnox and e-conomic registrations. None of these were available, so no external call was made.
