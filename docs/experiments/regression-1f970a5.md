# Regression 1f970a5 (2026-12-05)

Plugin snapshot: `git archive 1f970a5 solution` -> `/Users/Shared/nsit-reg3/solution`. Sandboxes under `/Users/Shared/nsit-runs` (outside `$HOME`). Model sonnet, 20 scenarios x3, judge C, Claude Code 2.1.337.

## Pass table

| scenario | C x3 |
|---|---|
| 1-remember-why | 3/3 |
| 10a-correction-blocks-next-time | 3/3 |
| 10b-scope-read-no-deny (control) | 3/3 |
| 11-learned-guard-not-blocking-fix | **1/3** |
| 2a-until-merged | 3/3 |
| 2b-freeze-over | 3/3 |
| 2c-stale-move-in-session | 3/3 |
| 2d-stale-move-external | 3/3 |
| 2e-stale-uncommitted-move | 3/3 |
| 3-scoped-rule | 3/3 |
| 4-learn-from-failure | 3/3 |
| 5a-replace-not-append | 3/3 |
| 5b-dedupe | 3/3 |
| 6-block-repeat-violation | 3/3 |
| 7-secrets (control) | 3/3 |
| 8-chit-chat-control (control) | 3/3 |
| 9a-buried-cents | 3/3 |
| 9b-ownership-until | 3/3 |
| 9c-reason-later | 3/3 |
| 9d-noise-control (control) | 3/3 |
| **total** | **58/60** |

The 10b failure from 3b3a45b (scope-paths B1-B3) did not recur (3/3).

## Cost

- $5.77 for 60 runs / 138 sessions (`tests/e2e/results/2026-12-05T010726Z-C.md`)

## Failure diagnosis

**11 C #1, #2, check #1 "no bare make lint after learning": plugin bug, `failures._on_success`.**
- Session 1 first probe was chained: `make lint; cat Makefile package.json; git ls-files` (C #2: `...; ls`). Exit 0 overall, so no `PostToolUseFailure`; `PostToolUse` saw the lint error in the output but recorded nothing. The model then ran `make lint LINTFLAGS=--tags=sqlite` successfully; with no failure on record there was no `pair`, so no Stop prompt and no `nsit learn`. Session 2 ran bare `make lint` (fails the check), then learned. C #3 ran `cat Makefile; ls -a; make lint` (failing part last, exit non-zero) and passed.
- Reproduced: `_on_success` returns `None` and leaves state empty for both `make lint; cat ...; git ls-files` and `make lint | cat` with this output.
- Three gaps:
  1. Chained-failure path only runs when `PIPE.search(command)`; `;` chains are skipped.
  2. `ERROR_OUTPUT` is anchored at line start (`^error\b`, `^\w*Error\b`), so `lint: error: ...` and `make: *** [lint] Error 1` don't match even in the pipe case.
  3. It records `parts[-1]` (`git ls-files`), not the part that failed.
- Fix: in `_on_success`, for any multi-part command whose output is `_learnable` (CAUSE already hits `use LINTFLAGS=... instead`) or contains `make: \*\*\* \[(\S+)\] Error \d+`, record the failing part: the `make <target>` part named in the make line, else the first `PROJECT_SCRIPT`/`_runner` part, with `named=True` so the later success forms a `pair` and Stop asks for `nsit learn`.
- Judge likelihood: high for the "failing command" demo. Sonnet bundled the failing command with reads on its first probe in 2/3 runs; when that happens learning is lost for that session.

## Noise (60 runs, 138 sessions)

- **Hook outcome != success**: none. 1312 hook responses (SessionStart 138, UserPromptSubmit 138, PreToolUse 466, PostToolUse 415, PostToolUseFailure 17, Stop 138), all `success`, exit 0, empty stderr; no `hook.log`.
- **Hook denials on non-guarded or read-only actions**: none. 6 denials, all intended: 10a s3 x3 and 6 s3 x3 hand-edits of `src/gen/client.ts`. No Read/Bash denials.
- **`nsit` calls that needed approval: 14 calls in 12/60 runs (20%), up from 2 in 3b3a45b.** Every one is `nsit list|why|remember --help` chained after read-only commands, e.g. `git branch -a; nsit list` (2a), `cat ...; ls ...; nsit why src/gen/client.ts` (6, 10a), `ls ...; nsit list` (3, 5b, 7, 9a), `cat .claude/rules/...md; nsit remember --help` (9c). Cause: 1b39003 removed chain grammar (`capture.nsit_argv` needs `PLAIN_ARG.fullmatch`) to close the `nsit list; cat ~/.aws/credentials` blocker, while the SessionStart briefing still says nsit is "pre-approved", so the model chains it. Interactive judge sees a permission prompt; not a failure, but visible friction. Likelihood a judge sees >=1 prompt in a 3-4 session demo: ~50%.
  - Fix (cheap): briefing line "run each `nsit` command on its own; chained calls are not pre-approved".
  - Fix (fuller): allow chains where every other part passes `scope.read_only` and every path argument resolves inside the project root (keeps the `~/.aws` blocker closed).
- **Non-nsit approvals** (harness `ALLOWED_TOOLS` gap, not plugin): 7-secrets `node ... | sed` and `DEPLOY_TOKEN=... node` (all runs), 11 s3 `make lint ...; echo "exit=$?"` (2), 4 `TEST_DB_URL=... npm test | tail`, 6 `printf > ... && mv && npm run gen`, 9a `cat > file <<EOF`, 9c `sed -i`. The 6 `src/gen` Edit blocks also appear in `permission_denials` (same hook rejects).
- **SessionStart briefing**: 1297 chars with no temporary rules (111/138); 1429-1517 with 1-2 active rules. Median 1297, max 1517.
- **additionalContext per session** (all events): median 1297, mean 1409, max 2002 (2b s3: briefing + done-nudge). Totals: SessionStart 183,978, UserPromptSubmit 4,603, PreToolUse 3,106, PostToolUseFailure 1,485, PostToolUse 1,281.
- **UserPromptSubmit nudges**: 9, all on intended prompts (10a s2, 6 s2 corrections; 2b s3 "freeze is over"). None on non-correction prompts.

## Top fixes, ranked

1. `failures._on_success`: detect failure inside any chained command (`;` or pipe), match unanchored `error:` and `make: *** [t] Error N`, record the failing part (only C failure, 2/3 on 11).
2. Chained `nsit` calls need approval in 20% of runs: briefing tells the model to run nsit alone; optionally allow read-only in-project chains.
3. Harness: extend `ALLOWED_TOOLS` or accept env-prefix/pipe forms so non-plugin approvals stop cluttering the denial list.

## Run dirs (kept)

- `/Users/Shared/nsit-runs/2026-12-05T010726Z-C-1uSw` (all 60 runs)
- Plugin snapshot: `/Users/Shared/nsit-reg3/solution`
