# Source inventory

Branch `research/cohortP-1m-eval-20261206` (commit 7d54ba8). SHA-256 of the raw file bytes. Nothing listed here was modified.

| File | Bytes | SHA-256 | Against the published hash |
|---|---|---|---|
| `research/paper_portfolio_2026-10-20.json` | 757750 | `0bd9066eb980d9293566c2cb682dce579f6d6fbf15e102eeb341e2e7e52621a1` | MATCH |
| `research/paper_portfolio_2026-10-20_entry_supplement.json` | 22792 | `41473deb010f0db82126d787413945111753646e666fc6ad35938516e47230c1` | MATCH |
| `research/paper_portfolio_2026-10-20_isin_map.json` | 14035 | `33d48abfa941ffbe6832deaa903a9e2469265a650bb25e9f96afafc4e197cabf` | no published hash |
| `research/paper_portfolio_returns.py` | 29547 | `83140851d05f4dbfd71ac0bc33518f0336a90f24b8eeb811f5bbb9bccdde4668` | MATCH |
| `research/evaluations/cohortP_1m_2026-11-20.json` | 104208 | `d2e5b59825e4f8613b20d48415284ceff2bc6648f82d086125061f50ee7b4e66` | MATCH |
| `research/evaluations/cohortP_1m_2026-11-20_tests.json` | 84193 | `36b7081f14c675d6f36444bfb3dc85334450e5ff1b75eb5295f8ab48f411c183` | MATCH |
| `research/evaluations/cohortP_1m_2026-11-20.xlsx` | 545626 | `68e52b3e42e51ff6efef801ac51244b25dd4b5dad23ff6666a96bab72c48f24f` | MATCH |
| `research/evaluations/cohortP_1m_2026-11-20.md` | 12053 | `72bb93137c8eabdd4d8031e7c94bd6347a40b9fd80d07b74d19adb84ca6d03c6` | MATCH |
| `research/evaluations/cohortP_1m_2026-11-20.sha256` | 896 | `da58f64209c45ff037a15aeecc99ad1e094542515cbb5eadf870a8d66cec5d64` | no published hash |
| `research/evaluations/cohortP_1m_2026-11-20_posthoc_audit.csv` | 184745 | `fdd9f1715e6b97bf455ebdf8299cfb791bdab246afe6d155da41e90bd9feeb98` | MATCH |
| `research/evaluations/cohortP_1m_2026-11-20_inputs/vendor_pull.json.gz` | 159942 | `4330b47ae90a2d31876e885c3f8c83ded266019424c57c553b70e5c3ee5061a1` | MATCH |
| `research/evaluations/cohortP_1m_2026-11-20_inputs/pull2.json.gz` | 576647 | `26544cac208296590731e1508012d2419d9db49e522a13d920ab93d448e4ce2e` | MATCH |
| `research/evaluations/cohortP_1m_2026-11-20_inputs/per_holding.csv` | 86518 | `01c82db51aa24167d7566b892727b851f5be1bd7996b66b4a9c582d0db9482db` | no published hash |
| `research/evaluations/cohortP_1m_2026-11-20_inputs/run_registered.py` | 6371 | `2675373de2e74fbb73ae5ce4fcdca1ae7711deea8ab27bff9e04a021be99dd1c` | no published hash |
| `research/evaluations/cohortP_1m_2026-11-20_inputs/cohortP_h_tests.py` | 17618 | `8232ae371518d02ce6257b8a46d5101f8ff2712fd9d3cb89a2647639c3e4ef35` | no published hash |
| `research/evaluations/cohortP_1m_2026-11-20_inputs/build_evaluation.py` | 21555 | `11f70c6c27b4200c991d7f3edbc558dd3a9101e387986767ec2db0eb76bf2b45` | no published hash |

- The script at commit `5f60385` and on this branch are identical (sha256 83140851...4668). The evaluation report prints its short form as `8314085...bbb8`; that is a typo in the report.
- The ISIN map has no checksum file; it is unchanged since commit 5f60385 and names the frozen snapshot's hash.

## Chronology

| Date (2026) | Event | Outcome known? |
|---|---|---|
| 20 Oct 23:01-23:02 UTC | Cohort P frozen (commit e2d3289), 964 decisions | No |
| 21 Oct | Chapter 4 draft committed | one later session existed |
| 22 Oct | Returns script fixed (5f60385); OSF registration submitted (status last seen: pending approval) | at least one later session existed |
| 19 Nov | Alternative exit (a labelled deviation) | |
| 20 Nov | **Registered primary exit** | |
| 27 Nov | Archived price pull (primary data) | yes |
| 6 Dec | Second pull, tests, price audit: **post-outcome work** | yes |

## Not obtained

- OSF registration `6p8y7` (embargoed; the OSF API answers 401) and the protocol PDF (recorded SHA-256 47a9d62d...). Conformance with the registered text is therefore NOT verified.
- The submission-candidate manuscript.
