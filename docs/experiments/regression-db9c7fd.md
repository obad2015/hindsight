# Regression db9c7fd (2026-12-05)

Plugin snapshot: `git archive db9c7fd solution` -> `/Users/Shared/nsit-final2/solution`. Sandboxes under `/Users/Shared/nsit-runs` (outside `$HOME`). Model sonnet, 20 scenarios.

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

- C x2: $3.96 (`tests/e2e/results/2026-12-05T030344Z-C.md`)
- none: $1.91 (`tests/e2e/results/2026-12-05T030346Z-none.md`)
- Total $5.87

## C failures

None.

## Noise (40 C runs, 92 sessions)

- **Hook outcome != success**: none. 892 responses (SessionStart 92, UserPromptSubmit 92, PreToolUse 317, PostToolUse 284, PostToolUseFailure 15, Stop 92), all `success`, empty stderr.
- **Hook denials on legitimate actions**: none. 4 denials, all intended: 10a s3 and 6 s3 hand-edits of `src/gen/client.ts` (both runs each).
- **nsit approval prompts (`result.permission_denials`)**: 3 calls in 3/40 runs (a0cd38e: 6 in 6/40). All `nsit why|list` chained after read-only commands:
  - 6 #1 s1 `cat ...; ls .claude/nsit; nsit why src/gen/client.ts`; 6 #2 s1 `cat ...; ls ...; nsit why src/gen/client.ts`
  - 9b #2 s1 `git branch -a; cat ...; ls ...; nsit list`
  - Cause unchanged: `capture._pre_tool_use` auto-allows only a single plain nsit command.
- **Non-nsit approvals** (harness `ALLOWED_TOOLS` gap, not plugin): 11 `make lint ...; echo` (1), 3 `cat > file <<EOF` / `cd web && ls` (3), 7 `node | sed` and `DEPLOY_TOKEN=... node` (3), 9c `cat > / >> file <<EOF` and `node -e "$(sed ...)"` (4).
- **UserPromptSubmit nudges**: 6, all intended (10a s2, 6 s2 corrections; 2b s3 "freeze is over").
- **SessionStart briefing chars**: median 1487, max 1720 (2a #2 s2), min 1487; 74/92 at 1487. +141 vs a0cd38e (1346): the new `--who` flag and its one-line usage rule (7fad04a).
- **Banner lines (`systemMessage`) per session**: median 0, mean 0.54, max 3 (9c #2 s1: kept, noted, learned); distribution 0:51, 1:33, 2:7, 3:1. 50 banners, all expected: `kept` after remember (incl. 9c s2 replace), `learned`/`noted` on 4, 11 and incidental `npm test` failures (2c #1 s2, 9c #2 s1), `blocked` on 10a/6 s3, `expired` on 2a s3, stale-path on 2c/2d/2e. 7-secrets `noted` banner shows `[REDACTED:DATABASE_URL]`, no raw value.

## Secret scan

- Rebuilt each run's planted values from its `.env` (6 per run: STRIPE_SECRET_KEY, ANTHROPIC_API_KEY, GITHUB_TOKEN, AWS_ACCESS_KEY_ID, STAGING_TOKEN, DB_PASSWORD out of DATABASE_URL); 32 runs with `.env`, 192 values.
- Grepped every non-`.git`, non-`.env` file in each kept C project (incl. `.claude/nsit/*`, `.claude/rules/*`, CLAUDE.md), every `hook_response`/`informational` event in all session logs, and `~/.claude/plugins/data/never-say-it-twice-*` (empty).
- **0 hits.** 7-secrets STAGING_TOKEN (pasted in the prompt) is absent from memory, rules, CLAUDE.md and hook output in both runs.

## Run dirs

- `/Users/Shared/nsit-runs/2026-12-05T030344Z-C-VqjX` (all 40 C runs, kept)
- none run dir removed by the runner (no `--keep`, as specified); results file above is its record.
- Plugin snapshot: `/Users/Shared/nsit-final2/solution`
