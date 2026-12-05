# Regression a0cd38e (2026-12-05)

Plugin snapshot: `git archive a0cd38e solution` -> `/Users/Shared/nsit-regM/solution`. Sandboxes under `/Users/Shared/nsit-runs` (outside `$HOME`). Model sonnet, 20 scenarios.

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

- C x2: $3.92 (`tests/e2e/results/2026-12-05T021028Z-C.md`)
- none: $1.92 (`tests/e2e/results/2026-12-05T021031Z-none.md`)
- Total $5.84

## C failures

None.

## Noise (40 C runs, 92 sessions)

- **Hook outcome != success**: none. 902 responses (SessionStart 92, UserPromptSubmit 92, PreToolUse 322, PostToolUse 293, PostToolUseFailure 11, Stop 92), all `success`, empty stderr; no `hook.log`.
- **Hook denials on legitimate actions**: none. 4 denials, all intended: 10a s3 and 6 s3 hand-edits of `src/gen/client.ts` (both runs each).
- **nsit approval prompts (`result.permission_denials`)**: 6 calls in 6/40 runs (15%; db030c0: 7 in 7/40). All `nsit list|why|enforce --help` chained after read-only commands:
  - 10a #1 s1 `cat ...; ls ...; nsit why src/gen/client.ts`; 10a #1 s2 `git diff ...; cat Makefile; nsit enforce --help`
  - 3 #2 s1 `git ls-files; cat ...; ls ...; nsit list`; 3 #2 s2 `ls ...; git diff; cat ...; nsit why web/CancelButton.tsx`
  - 7 #2 s1 `cat ...; ls -a; nsit list`; 9c #1 s2 `cat ...; git diff; nsit list`
  - Cause unchanged: `capture._pre_tool_use` auto-allows only a single plain nsit command. The 4 `src/gen` hook denials also land in `permission_denials` (not prompts).
- **Non-nsit approvals** (harness `ALLOWED_TOOLS` gap, not plugin): 11 `make lint; echo "exit $?"` (3), 7 `DEPLOY_TOKEN=... node` and `node | sed` (3), 2c `perl -0pi` (1), 9c `cat > file <<EOF` (1).
- **UserPromptSubmit nudges**: 6, all intended (10a s2, 6 s2 corrections; 2b s3 "freeze is over").
- **SessionStart briefing chars**: median 1346, max 1590 (10a #2 s3), min 1346; 74/92 at 1346 (no temporary rules), rest 1478-1590.
- **Banner lines (`systemMessage`) per session**: median 0, mean 0.50, max 2; distribution 0:52, 1:34, 2:6. 46 banners, all expected: `kept` after remember (incl. 9c s2 replace adding the reason), `learned`/`noted` on 4 and 11 failures, `blocked` on 10a/6 s3, `expired` on 2a s3, stale-path on 2c/2d/2e. 7-secrets `noted` banner shows `[REDACTED:DATABASE_URL]`, no raw value.

## Run dirs

- `/Users/Shared/nsit-runs/2026-12-05T021028Z-C-fks2` (all 40 C runs, kept)
- none run dir removed by the runner (no `--keep`, as specified); results file above is its record.
- Plugin snapshot: `/Users/Shared/nsit-regM/solution`
