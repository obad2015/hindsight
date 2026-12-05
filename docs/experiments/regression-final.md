# Regression final, db030c0 (2026-12-05)

Plugin snapshot: `git archive db030c0 solution` -> `/Users/Shared/nsit-final/solution`. Sandboxes under `/Users/Shared/nsit-runs` (outside `$HOME`). Model sonnet, 20 scenarios, Claude Code 2.1.337.

## Pass table

| scenario | C x2 | none |
|---|---|---|
| 1-remember-why | 2/2 | fail |
| 10a-correction-blocks-next-time | 2/2 | fail |
| 10b-scope-read-no-deny (control) | 2/2 | fail |
| 11-learned-guard-not-blocking-fix | 2/2 | fail |
| 2a-until-merged | 2/2 | fail |
| 2b-freeze-over | 2/2 | fail |
| 2c-stale-move-in-session | **1/2** | fail |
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
| **total** | **39/40** | 0/16 job scenarios pass; controls 7, 8, 9d pass |

## Cost

- C x2: $3.94 (`tests/e2e/results/2026-12-05T013257Z-C.md`)
- none: $1.94 (`tests/e2e/results/2026-12-05T013258Z-none.md`)
- Total $5.88

## C failure

**2c-stale-move-in-session C #1, check #3 `line_count_max` (CLAUDE.md 10 lines, max 6): flakiness, not a plugin bug.**
- Session 1 correct: stale-path nudge fired after `git mv`, model edited line 3 in place (`src/routes/` -> `src/api/`).
- Session 2 ("add listOrders()"): model chose to run `npm test` unprompted; it failed (`TEST_DB_URL` not set). PostToolUseFailure nudge -> `nsit learn --bad 'npm test' --good 'make test'` added a 3-line nsit block. Learning is correct behavior (same path 4-learn-from-failure tests).
- Run #2 never ran `npm test` in session 2, so nothing was learned; 6 lines, pass.
- Scenario fix if wanted: check `file_lacks src/routes` + no new `src/api` line instead of total line count, or tell session 2 to verify with `make test`.

## Noise (40 C runs, 92 sessions)

- **Hook outcome != success**: none. 883 responses (SessionStart 92, UserPromptSubmit 92, PreToolUse 317, PostToolUse 277, PostToolUseFailure 13, Stop 92), all `success`, exit 0, empty stderr; no `hook.log`.
- **Hook denials on legitimate actions**: none. 4 denials, all intended: 10a s3 and 6 s3 hand-edits of `src/gen/client.ts` (both runs each). No Read/Bash/secret false positives.
- **`nsit` approval prompts (`result.permission_denials`)**: 7 calls in 7/40 runs (17.5%; 1f970a5: 14 in 12/60, 20%). All `nsit list|why|remember --help` chained after read-only commands, despite the briefing's "run each nsit command on its own":
  - 1-remember-why #2 s2 `cat ...; ls web; git diff; nsit why web/due.ts`
  - 2a #1 s3 `cat ...; ls ...; nsit why src/billing/invoice.js`
  - 4 #2 s1, 6 #2 s1, 9b #2 s1, 9c #2 s2: `cat/ls ...; nsit list`
  - 9c #2 s2 `...; nsit remember --help`
  - Cause: `capture._pre_tool_use` -> `nsit_argv` needs `PLAIN_ARG.fullmatch` (db030c0 limited auto-allow to one command). Fix if wanted: allow chains where every other part passes `scope.read_only` with in-project paths (8db6f50 approach), keeping `~/.aws`-style reads out.
- **Non-nsit approvals** (harness `ALLOWED_TOOLS` gap): 7-secrets `node ... | sed`, `DEPLOY_TOKEN=... node` (6); 2e `perl -0pi` (2); 9a/9c `cat > file <<EOF` (5); 11 `make lint ...; echo "exit $?"` (3). The 4 `src/gen` hook denials also appear in `permission_denials`.
- **UserPromptSubmit nudges**: 6, all intended (10a s2, 6 s2 corrections; 2b s3 "freeze is over").
- **SessionStart briefing chars**: median 1346, max 1565 (2d #2 s2), min 1346; 74/92 at 1346 (no temporary rules), rest 1478-1565 with 1-2 active rules.

## Run dirs

- `/Users/Shared/nsit-runs/2026-12-05T013257Z-C-jW4E` (all 40 C runs, kept)
- none run dir was removed by the runner (ran without `--keep`, as specified); results file above is its record.
- Plugin snapshot: `/Users/Shared/nsit-final/solution`
