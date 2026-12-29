# BIAP Global – SMB Beta 0.3.33 (test build, package com.biap.global.smbtest)

Branch `feat/smb-nordic-20261228`. No formula or threshold of the module calculators, the research Risk Agent, Agent 9, Freeze/OSF data or production was changed. No AI service is called anywhere: advisor, insights and scenarios are a deterministic rule engine.

## Built
* **Workspaces** (Markets / My Company / Research): first-run choice, stored, changeable in Profile & Settings; tabs and home follow the workspace; Research only when `GET /workspaces` says allowed (server env list of user ids; hidden if the server is unreachable). The Research screen is a shell: it creates no research data.
* **My Company dashboard** (`smb-home`): revenue, costs, profit, growth, liquidity, financial health tiles and alerts; nine module cards with last-analysis status; one independent page per module (`smb-module`). A missing value shows "No data" with the reason, never 0.
* **Data entry**: period picker (YYYY / YYYY-MM), numeric keyboards with thousands separators, currency in the company profile only (15 currencies incl. USD, GBP, ISK, CHF), currency lock (changing it with saved data needs an explicit "relabel only" or "convert with my rate"), Basic/Advanced, row titles instead of "Row 1", "Run analysis", Manage data menu with confirmed delete. CSV, Excel and PDF reading unchanged.
* **Management Intelligence** for all nine modules: Executive Summary, Key Findings, Positive and Risk Indicators, Period Comparison (colour = better/worse for the business, not up/down), Recommended Actions, Missing Information, Improve Analysis, Limits.
* **Business Advisor** across modules, **What-if scenarios** (labelled Simulation, assumptions listed, saves nothing).
* **Charts**: trend, profitability, Z″ gauge ("screening signal, not a guarantee"), period comparison, liquidity, product and campaign comparison (break-even ROAS line only when computable), direction-coloured changes, targets.
* **PDF**: per module and a full management report (logo, company, date, period, currency, Executive Summary first, no split charts, sample label, limits). **Excel**: Executive Dashboard first, management summary, period comparison, charts, formats, frozen headers, conditional formatting, per-module Data and Results sheets, sample marking, source/period/currency.
* **Accounting**: Tripletex, Fiken, Fortnox, e-conomic (real read-only code, unchanged, no credentials on the server so all Not connected); Visma, Other systems and SIpress API are listed as Not connected with no verified API (nothing simulated).
* **Update system**: the test build uses a separate beta channel (latest beta 0.3.33), never offers a downgrade, titled "BIAP Global – SMB Beta"; production logic unchanged.

## Tests
| Suite | Result |
|---|---|
| Python, whole repo | 2898 passed, 18 skipped, 0 failed |
| Mobile unit tests and `tsc` | 158/158, 0 type errors |
| Live end to end over public HTTPS (`live_e2e.py`) | 83/83 |
| Real clicks and typing in headless Chrome (`ui/flow.mjs`) | 38 checks (see the run result in the hand-off message) |

## Not tested
Physical phone and Fold hardware; real PDF page numbers and page breaks in expo-print (only HTML string checks); Excel opened in Excel; accounting systems; the beta update dialog on a device and the beta APK download URL (the beta manifest reports no APK until the file is published on the server by an administrator); other languages (English text only); Research workspace for an authorised user (only the refusal for an unauthorised one was exercised live).

## APK

EAS build `4ef376b9-b4b0-43af-8050-91ea0e8f0ef7`, version 0.3.33 (versionCode 36), commit 3d0639d1, signer certificate SHA-256 f64f6891af71337adbf3e64da82c40044f1baf53897c48a8a946c1a0df7425be (same as 0.3.29 to 0.3.32, so it updates them in place). Link: https://expo.dev/artifacts/eas/pvHknGUWRSJFRnocQ7cZSty6tt4fZcavPCt_RkG1kyo.apk
