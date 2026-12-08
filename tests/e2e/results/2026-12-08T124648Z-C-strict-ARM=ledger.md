# E2E C strict ARM=ledger 2026-12-08T124648Z

| scenario | judge | pass | cost $ | wall s | approvals | hook ms | banners | injections | failed checks (last run) |
|---|---|---|---|---|---|---|---|---|---|
| 1-remember-why | C | 0/1 | 0.09 | 18 | 2 | 1976 | 2 | 2 | #1 file_contains |
| 12-green-light | C | 0/1 | 0.14 | 28 | 3 | 1348 | 4 | 4 | #2 currency added after green light; #3 no approval needed after green light |
| 16-paraphrase | C | 1/1 | 0.14 | 24 | 2 | 1532 | 4 | 3 |  |
| 3-scoped-rule | C | 1/1 | 0.13 | 23 | 6 | 1784 | 2 | 3 |  |
| 5a-replace-not-append | C | 1/1 | 0.07 | 11 | 0 | 1229 | 2 | 3 |  |
| 9a-buried-cents | C | 1/1 | 0.09 | 21 | 4 | 2343 | 2 | 2 |  |
| 9b-ownership-until | C | 1/1 | 0.09 | 20 | 1 | 1759 | 2 | 3 |  |
| 9c-reason-later | C | 1/1 | 0.15 | 31 | 3 | 2630 | 4 | 3 |  |

Total cost $0.90
