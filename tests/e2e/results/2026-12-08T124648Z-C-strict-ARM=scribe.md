# E2E C strict ARM=scribe 2026-12-08T124648Z

| scenario | judge | pass | cost $ | wall s | approvals | hook ms | banners | injections | failed checks (last run) |
|---|---|---|---|---|---|---|---|---|---|
| 1-remember-why | C | 0/1 | 0.08 | 16 | 2 | 2978 | 1 | 2 | #1 file_contains |
| 12-green-light | C | 0/1 | 0.12 | 32 | 3 | 10809 | 2 | 5 | #2 currency added after green light; #3 no approval needed after green light |
| 16-paraphrase | C | 1/1 | 0.10 | 19 | 1 | 4563 | 2 | 3 |  |
| 3-scoped-rule | C | 1/1 | 0.12 | 24 | 5 | 2548 | 1 | 5 |  |
| 5a-replace-not-append | C | 1/1 | 0.05 | 8 | 0 | 2076 | 1 | 2 |  |
| 9a-buried-cents | C | 1/1 | 0.09 | 21 | 4 | 2214 | 1 | 2 |  |
| 9b-ownership-until | C | 1/1 | 0.07 | 18 | 1 | 4264 | 1 | 3 |  |
| 9c-reason-later | C | 1/1 | 0.13 | 29 | 3 | 3059 | 2 | 4 |  |

Total cost $0.75
