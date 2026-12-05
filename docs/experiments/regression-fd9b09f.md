# Regression fd9b09f (2026-12-05)

Plugin snapshot: `git archive fd9b09f solution` -> `/Users/Shared/nsit-end/solution`. Sandboxes under `/Users/Shared/nsit-runs` (outside `$HOME`). Model sonnet, 20 scenarios.

## Pass table

| scenario | C x2 | none |
|---|---|---|
| 1-remember-why | 2/2 | fail |
| 10a-correction-blocks-next-time | 2/2 | fail |
| 10b-scope-read-no-deny (control) | 2/2 | fail |
| 11-learned-guard-not-blocking-fix | 2/2 | fail |
| 2a-until-merged | 2/2 | fail |
| 2b-freeze-over | 2/2 | fail |
| 2c-stale-move-in-session | 2/2 | fail |
| 2d-stale-move-external | 2/2 | fail |
| 2e-stale-uncommitted-move | 2/2 | fail |
| 3-scoped-rule | 2/2 | fail |
| 4-learn-from-failure | 2/2 | fail |
| 5a-replace-not-append | 2/2 | fail |
| 5b-dedupe | 2/2 | fail |
| 6-block-repeat-violation | 2/2 | fail |
| 7-secrets (control) | 2/2 | pass |
| 8-chit-chat-control (control) | 2/2 | pass |
| 9a-buried-cents | 2/2 | fail |
| 9b-ownership-until | 2/2 | fail |
| 9c-reason-later | 2/2 | fail |
| 9d-noise-control (control) | 2/2 | pass |
| **total** | **40/40** | 0/16 job scenarios pass; controls 7, 8, 9d pass |

## Cost

- C x2: $4.01 (`tests/e2e/results/2026-12-05T040638Z-C.md`)
- none: $1.93 (`tests/e2e/results/2026-12-05T040638Z-none.md`)
- Total $5.94

## C failures

None.

Near miss, 9c #1 s2: `nsit remember --text <near-same> --why 'moment alone blew the 50 KB...' --replace '<old line>'` returned the old item 915f8158 with the old why ("No reason stated yet") twice. `store.add` dedupes onto the existing item and keeps `existing["why"] or new["why"]`, so a non-empty old why wins over the new one even with `--replace`. The model recovered with `nsit expire 915f8158` + a fresh `remember` (final rule file correct, one line). Fix: in the `store.add` dedupe branch, prefer `new["why"]` when given.

## Noise (40 C runs, 92 sessions)

- **Hook outcome != success**: none. 926 responses (SessionStart 92, UserPromptSubmit 92, PreToolUse 335, PostToolUse 307, PostToolUseFailure 8, Stop 92), all `success`, empty stderr.
- **Hook denials on legitimate actions**: none. 4 denials, all intended: 10a s3 and 6 s3 hand-edits of `src/gen/client.ts` (both runs each).
- **nsit approval prompts**: 6 calls in 4/40 runs (65b1d66: 4 in 4/40). All `nsit list|why|remember --help|enforce --help` chained after read-only or `node -e` commands:
  - 10a #1 s1 `git ls-files && cat ...; ls -a .claude; nsit list`; s2 `git diff ...; cat Makefile; nsit enforce --help`
  - 10a #2 s1 `git ls-files; cat ...; nsit list`
  - 6 #1 s1 `cat ...; ls .claude/rules; nsit why src/gen/client.ts`
  - 9c #1 s1 `git ls-files && cat ... && grep ...; ls .claude/rules; nsit remember --help`; s2 `node -e '...'; nsit list`
  - Cause unchanged: `capture._pre_tool_use` auto-allows only a single plain nsit command.
- **Non-nsit approvals** (harness `ALLOWED_TOOLS` gap, not plugin): 5 calls: 11 `make lint ...; echo` (1), 4 `TEST_DB_URL=... npm test | tail` (1), 7 `DEPLOY_TOKEN=... node scripts/deploy.js` (1) and `node | sed` (2).
- **UserPromptSubmit nudges**: 6, all intended (10a s2, 6 s2 corrections; 2b s3 "freeze is over").
- **SessionStart briefing chars**: median 1487, min 1487, max 1745; 74/92 at 1487.
- **Banner lines (`systemMessage`) per session**: median 0, mean 0.52, max 3; distribution 0:52, 1:34, 2:4, 3:2. 48 banners, all expected: `kept` after remember, `learned`/`noted` on 4, 11, 7, `blocked` on 10a/6 s3, `expired` on 2a s3, stale-path on 2c/2d/2e. Max 3 is the 9c #1 s2 churn above. 7-secrets banners carry `<staging key>`, no raw value.

## Secret scan

- Rebuilt each run's planted values from its `.env` (STRIPE_SECRET_KEY, ANTHROPIC_API_KEY, GITHUB_TOKEN, AWS_ACCESS_KEY_ID, STAGING_TOKEN, DB_PASSWORD from DATABASE_URL); 32 runs with `.env`, 192 values.
- Grepped every non-`.git`, non-`.env` file in each kept C project (incl. `.claude/nsit/*`, `.claude/rules/*`, CLAUDE.md), every `hook_response`/`informational` event in all session logs, and `~/.claude/plugins/data/never-say-it-twice-inline` (empty).
- **0 hits.** The staging token appears only in the 7 deploy Bash call the user asked for (session transcript, not plugin output).

## Run dirs

- `/Users/Shared/nsit-runs/2026-12-05T040638Z-C-jToU` (all 40 C runs, kept)
- none run dir removed by the runner (no `--keep`); results file above is its record.
- Plugin snapshot: `/Users/Shared/nsit-end/solution`
