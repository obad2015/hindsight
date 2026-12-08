**Their words:**
- (none since last entry)

**What I did:**
- Harness agent (python-dev, opus) reported: `--profile strict` (default permission mode, no pre-approved tools), `continue` steps (`claude -p -c`), `any_match_max` and `approvals_max` checks, per-run approvals/hook ms/banners/injections; 6 new harder scenarios (12-17) that fail with an empty plugin. Baseline on them: only 13 passes (1/6); strict mode shows refused edits and a refused `nsit expire`. $2.01. 74 unit tests pass.
- Decided its two open questions: dropped scenario 16's total line-count limit (the managed block alone exceeds it; the duplicate-line count stays) and scenario 17's ".env lacks the username" check (plain Claude writes it with no plugin, and a username is not a secret; the password check stays). Committed the harness and scenarios (3a06fe9).
- Started the sayit prototype builder (python-dev, opus) in the freed slot.

**Files changed:** tests/e2e/run, tests/unit/test_e2e_parse.py, tests/e2e/scenarios/12-17 (committed 3a06fe9)

**Where it stands:** not finished; scribe, ledger, sayit builders running.
