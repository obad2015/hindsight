# Regression 65b1d66 (2026-12-05)

Plugin snapshot: `git archive 65b1d66 solution` -> `/Users/Shared/nsit-last/solution`. Sandboxes under `/Users/Shared/nsit-runs` (outside `$HOME`). Model sonnet, 20 scenarios.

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

- C x2: $3.94 (`tests/e2e/results/2026-12-05T032710Z-C.md`)
- none: $1.91 (`tests/e2e/results/2026-12-05T032713Z-none.md`)
- Total $5.85

## C failures

None.

## Noise (40 C runs, 92 sessions)

- **Hook outcome != success**: none. 889 responses (SessionStart 92, UserPromptSubmit 92, PreToolUse 315, PostToolUse 286, PostToolUseFailure 12, Stop 92), all `success`, empty stderr.
- **Hook denials on legitimate actions**: none. 4 denials, all intended: 10a s3 and 6 s3 hand-edits of `src/gen/client.ts` (both runs each).
- **nsit approval prompts**: 4 calls in 4/40 runs (db9c7fd: 3 in 3/40). All `nsit list|why|remember --help` chained after read-only commands:
  - 1 #2 s2 `cat web/date.ts; nsit list`
  - 4 #1 s1 `cat Makefile ...; nsit list`
  - 6 #2 s1 `cat schema.yaml ...; nsit why src/gen/client.ts`
  - 9c #2 s2 `grep -rn ... 2>/dev/null; nsit remember --help`
  - Cause unchanged: `capture._pre_tool_use` auto-allows only a single plain nsit command.
- **Non-nsit approvals** (harness `ALLOWED_TOOLS` gap, not plugin): 9 calls: 11 `make lint ...; echo` (3), 2c `perl -0pi` (2), 1 `cd ...; cat > file <<EOF` (1), 7 `node | sed` (2) and `DEPLOY_TOKEN=... node scripts/deploy.js` (1).
- **UserPromptSubmit nudges**: 6, all intended (10a s2, 6 s2 corrections; 2b s3 "freeze is over").
- **SessionStart briefing chars**: median 1487, min 1487, max 1713 (2a #1 s2); 74/92 at 1487. Unchanged vs db9c7fd.
- **Banner lines (`systemMessage`) per session**: median 0, mean 0.52, max 2; distribution 0:51, 1:34, 2:7. 48 banners, all expected: `kept` after remember, `learned`/`noted` on 4, 11, 7 and an incidental `npm test` failure (2c #1 s2), `blocked` on 10a/6 s3, `expired` on 2a s3, stale-path on 2c/2d/2e. 7-secrets `noted`/`kept` banners carry no raw value (`<staging key>` placeholder).

## Secret scan

- Rebuilt each run's planted values from its `.env` (6 per run: STRIPE_SECRET_KEY, ANTHROPIC_API_KEY, GITHUB_TOKEN, AWS_ACCESS_KEY_ID, STAGING_TOKEN, DB_PASSWORD out of DATABASE_URL); 32 runs with `.env`, 192 values. The 7-secrets prompt token is that run's STAGING_TOKEN.
- Grepped every non-`.git`, non-`.env` file in each kept C project (incl. `.claude/nsit/*`, `.claude/rules/*`, CLAUDE.md), every `hook_response`/`informational` event in all session logs, and `~/.claude/plugins/data/never-say-it-twice-*` (absent).
- **0 hits.** 7-secrets memory stores `DEPLOY_TOKEN=<staging key>` in both runs. The token appears only in the 7 #2 deploy Bash call the user asked for (session transcript, not plugin output).

## Run dirs

- `/Users/Shared/nsit-runs/2026-12-05T032710Z-C-Ibn8` (all 40 C runs, kept)
- none run dir removed by the runner (no `--keep`, as specified); results file above is its record.
- Plugin snapshot: `/Users/Shared/nsit-last/solution`
