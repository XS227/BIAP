# Module × company matrix on the test instance (2026-12-28)

Test instance = this branch's code, copy of the ledgers, no API keys, public sources only (Yahoo chart, Euronext/Nasdaq Nordic live pages when needed), flags: decision mode `investment`, Risk, Performance and Decision-Accuracy agents on. Run by `deploy/staging-smb/matrix/run-matrix.mjs` (the app's own TypeScript for Audit Analysis and the 23 business modules).
**✓** = answered with content · **–** = answered "no data / not applicable / not yet" with a reason (listed below) · **✗** = error · **off** = module disabled. The AI company analysis was not run (it calls an external AI service). No ✗ and no "off" appeared in either run.

## Nordic companies (NO, SE, DK, FI)

| Module | NO EQNR | NO DNB | NO TEL | NO MOWI | SE VOLV.B | SE ERIC.B | SE HM.B | DK NOVO.B | DK DSV | DK CARL.B | FI NOKIA | FI KNEBV | FI NESTE |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Fundamental / decision (analyze) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Agent: fundamental | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Agent: forecast | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Agent: comparison | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Agent: quality | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Agent: liquidity | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Agent: risk | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Risk Agent | ✓ | – | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Performance Agent | ✓ | – | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Decision Accuracy (stock) | – | – | – | – | – | ✓ | – | – | – | – | – | – | – |
| Audit Analysis | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: eda | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: sql | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: anomaly | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: forecast | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: kpi-extract | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: business-kpi | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: dashboard | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: governance | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: report | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: swot | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: market-entry | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: journey | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Module: voc | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Module: behavior | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Module: crm | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Module: campaign | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: pricing | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Module: plan | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: executive-report | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: financial-model | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: scenario | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: unit | – | – | – | – | – | – | – | – | – | – | – | – | – |
| Module: mbr | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |

Market-level:

| Module | Result |
|---|---|
| Kiasha tiers NO/EURONEXT_OSLO | ✓ investment rows 50 {"BUY":12,"ACCUMULATE":17,"HOLD":65,"REDUCE":20,"SELL":12,"NO_RECOMMENDATION":14} |
| Kiasha scan NO/EURONEXT_OSLO | ✓ NO_RECOMMENDATION · deep 140 of 141 · recs 0 |
| Kiasha tiers SE/NASDAQ_STOCKHOLM | ✓ investment rows 50 {"BUY":22,"ACCUMULATE":64,"HOLD":187,"REDUCE":57,"SELL":36,"NO_RECOMMENDATION":39} |
| Kiasha scan SE/NASDAQ_STOCKHOLM | ✓ COMPLETE_SCAN · deep 405 of 405 · recs 2 |
| Kiasha tiers DK/NASDAQ_COPENHAGEN | ✓ investment rows 50 {"BUY":9,"ACCUMULATE":14,"HOLD":51,"REDUCE":15,"SELL":9,"NO_RECOMMENDATION":19} |
| Kiasha scan DK/NASDAQ_COPENHAGEN | ✓ COMPLETE_SCAN · deep 117 of 117 · recs 1 |
| Kiasha tiers FI/NASDAQ_HELSINKI | ✓ investment rows 50 {"BUY":5,"ACCUMULATE":25,"HOLD":62,"REDUCE":18,"SELL":12,"NO_RECOMMENDATION":24} |
| Kiasha scan FI/NASDAQ_HELSINKI | ✓ NO_RECOMMENDATION · deep 146 of 147 · recs 0 |
| Portfolio Agent (all companies) | ✓ 3 positions, 30% invested · PAPER_PROPOSAL |

## Other European companies (random sample, seed 20261228)

| Module | DE ELB | DE EXL | FR LAT | FR SPEL | GB WOSG | GB CHSS | IT GPI | IT OVS | NL CTAC | NL EAS2P | ES NXT | ES MAP |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Fundamental / decision (analyze) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Agent: fundamental | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Agent: forecast | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Agent: comparison | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Agent: quality | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Agent: liquidity | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Agent: risk | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Risk Agent | – | – | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | – | ✓ | – |
| Performance Agent | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | – | ✓ | – |
| Decision Accuracy (stock) | – | – | – | – | ✓ | – | – | – | – | – | ✓ | – |
| Audit Analysis | ✓ | – | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: eda | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: sql | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: anomaly | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: forecast | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: kpi-extract | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: business-kpi | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: dashboard | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: governance | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: report | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: swot | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: market-entry | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: journey | – | – | – | – | – | – | – | – | – | – | – | – |
| Module: voc | – | – | – | – | – | – | – | – | – | – | – | – |
| Module: behavior | – | – | – | – | – | – | – | – | – | – | – | – |
| Module: crm | – | – | – | – | – | – | – | – | – | – | – | – |
| Module: campaign | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: pricing | – | – | – | – | – | – | – | – | – | – | – | – |
| Module: plan | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: executive-report | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: financial-model | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: scenario | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Module: unit | – | – | – | – | – | – | – | – | – | – | – | – |
| Module: mbr | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |

Market-level:

| Module | Result |
|---|---|
| Kiasha tiers DE/XETRA | ✓ investment rows 50 {"BUY":28,"ACCUMULATE":58,"HOLD":187,"REDUCE":56,"SELL":35,"NO_RECOMMENDATION":37} |
| Kiasha scan DE/XETRA | – INSUFFICIENT_MARKET_COVERAGE · deep 401 of 403 · recs 0 |
| Kiasha tiers FR/EURONEXT_PARIS | ✓ investment rows 50 {"BUY":21,"ACCUMULATE":41,"HOLD":130,"REDUCE":39,"SELL":26,"NO_RECOMMENDATION":33} |
| Kiasha scan FR/EURONEXT_PARIS | ✓ NO_RECOMMENDATION · deep 290 of 292 · recs 0 |
| Kiasha tiers GB/LSE | ✓ investment rows 50 {"BUY":30,"ACCUMULATE":67,"HOLD":213,"REDUCE":64,"SELL":42,"NO_RECOMMENDATION":106} |
| Kiasha scan GB/LSE | ✓ COMPLETE_SCAN · deep 522 of 527 · recs 10 |
| Kiasha tiers IT/EURONEXT_MILAN | ✓ investment rows 50 {"BUY":12,"ACCUMULATE":28,"HOLD":87,"REDUCE":27,"SELL":15,"NO_RECOMMENDATION":23} |
| Kiasha scan IT/EURONEXT_MILAN | ✓ NO_RECOMMENDATION · deep 192 of 192 · recs 0 |
| Kiasha tiers NL/EURONEXT_AMSTERDAM | ✓ investment rows 50 {"BUY":4,"ACCUMULATE":12,"HOLD":42,"REDUCE":12,"SELL":8,"NO_RECOMMENDATION":18} |
| Kiasha scan NL/EURONEXT_AMSTERDAM | ✓ NO_RECOMMENDATION · deep 96 of 99 · recs 0 |
| Kiasha tiers ES/BME_MADRID | ✓ investment rows 50 {"BUY":2,"ACCUMULATE":19,"HOLD":50,"REDUCE":15,"SELL":9,"NO_RECOMMENDATION":10} |
| Kiasha scan ES/BME_MADRID | ✓ NO_RECOMMENDATION · deep 105 of 112 · recs 0 |
| Portfolio Agent (all companies) | ✓ 1 positions, 10% invested · PAPER_PROPOSAL |

## Why some cells are –

| Module | Reason | Companies |
|---|---|---|
| Audit Analysis | INSUFFICIENT_DATA 6 | 1: DE:EXL |
| Decision Accuracy (stock) | no matured decision cohort yet (by design) | 22: DE:ELB, DE:EXL, DK:CARL.B, DK:DSV, DK:NOVO.B, ES:MAP, FI:KNEBV, FI:NESTE, FI:NOKIA, FR:LAT, FR:SPEL, GB:CHSS, IT:GPI, IT:OVS, NL:CTAC, NL:EAS2P, NO:DN |
| Module: behavior | needs the company's own private data (CRM, journey, VOC, behavior, pricing, unit economics): by design | 25: DE:ELB, DE:EXL, DK:CARL.B, DK:DSV, DK:NOVO.B, ES:MAP, ES:NXT, FI:KNEBV, FI:NESTE, FI:NOKIA, FR:LAT, FR:SPEL, GB:CHSS, GB:WOSG, IT:GPI, IT:OVS, NL:CTAC |
| Module: crm | needs the company's own private data (CRM, journey, VOC, behavior, pricing, unit economics): by design | 25: DE:ELB, DE:EXL, DK:CARL.B, DK:DSV, DK:NOVO.B, ES:MAP, ES:NXT, FI:KNEBV, FI:NESTE, FI:NOKIA, FR:LAT, FR:SPEL, GB:CHSS, GB:WOSG, IT:GPI, IT:OVS, NL:CTAC |
| Module: journey | needs the company's own private data (CRM, journey, VOC, behavior, pricing, unit economics): by design | 25: DE:ELB, DE:EXL, DK:CARL.B, DK:DSV, DK:NOVO.B, ES:MAP, ES:NXT, FI:KNEBV, FI:NESTE, FI:NOKIA, FR:LAT, FR:SPEL, GB:CHSS, GB:WOSG, IT:GPI, IT:OVS, NL:CTAC |
| Module: pricing | needs the company's own private data (CRM, journey, VOC, behavior, pricing, unit economics): by design | 25: DE:ELB, DE:EXL, DK:CARL.B, DK:DSV, DK:NOVO.B, ES:MAP, ES:NXT, FI:KNEBV, FI:NESTE, FI:NOKIA, FR:LAT, FR:SPEL, GB:CHSS, GB:WOSG, IT:GPI, IT:OVS, NL:CTAC |
| Module: unit | needs the company's own private data (CRM, journey, VOC, behavior, pricing, unit economics): by design | 25: DE:ELB, DE:EXL, DK:CARL.B, DK:DSV, DK:NOVO.B, ES:MAP, ES:NXT, FI:KNEBV, FI:NESTE, FI:NOKIA, FR:LAT, FR:SPEL, GB:CHSS, GB:WOSG, IT:GPI, IT:OVS, NL:CTAC |
| Module: voc | needs the company's own private data (CRM, journey, VOC, behavior, pricing, unit economics): by design | 25: DE:ELB, DE:EXL, DK:CARL.B, DK:DSV, DK:NOVO.B, ES:MAP, ES:NXT, FI:KNEBV, FI:NESTE, FI:NOKIA, FR:LAT, FR:SPEL, GB:CHSS, GB:WOSG, IT:GPI, IT:OVS, NL:CTAC |
| Performance Agent |  INSUFFICIENT_DATA · -1 pts | 1: NL:EAS2P |
| Performance Agent |  NOT_APPLICABLE | 2: ES:MAP, NO:DNB |
| Risk Agent | NOT_APPLICABLE | 2: ES:MAP, NO:DNB |
| Risk Agent | PARTIAL LOW | 1: DE:EXL |
| Risk Agent | PARTIAL MEDIUM | 2: DE:ELB, NL:EAS2P |
