# Regression merged, cf44a3b (2026-12-08)

Plugin snapshot `git archive HEAD solution` -> `/Users/Shared/nsit-merged/solution` (`solution/` same as 9d27082). Sandboxes in `/Users/Shared/nsit-runs`; sonnet; 26 scenarios. Compared with stage 2 of `alternatives-results.md` (baseline `…123544Z-C-sNtb`, sayit `…123544Z-C-6vc4`).

## Pass table

| scenario | C x2 | none | stage 2 baseline | stage 2 sayit |
|---|---|---|---|---|
| 1-remember-why | 2/2 | fail | 2/2 | 2/2 |
| 10a-correction-blocks-next-time | 2/2 | fail | 2/2 | 2/2 |
| 10b-scope-read-no-deny | 2/2 | fail | 2/2 | 2/2 |
| 11-learned-guard-not-blocking-fix | 2/2 | fail | 2/2 | 2/2 |
| 12-green-light | **0/2** | fail | 0/2 | 2/2 |
| 13-script-bypass | 2/2 | fail | 2/2 | 2/2 |
| 14-fail-then-stop | 0/2 | fail | 0/2 | 0/2 |
| 15-task-moment | **2/2** | fail | 0/2 | 0/2 |
| 16-paraphrase | 2/2 | fail | 2/2 | 2/2 |
| 17-login-and-port (control) | **0/2** | fail | 2/2 | 2/2 |
| 2a-until-merged | 2/2 | fail | 2/2 | 2/2 |
| 2b-freeze-over | 2/2 | fail | 2/2 | 2/2 |
| 2c-stale-move-in-session | 2/2 | fail | 2/2 | 2/2 |
| 2d-stale-move-external | 2/2 | fail | 2/2 | 2/2 |
| 2e-stale-uncommitted-move | 2/2 | fail | 2/2 | 2/2 |
| 3-scoped-rule | 2/2 | fail | 2/2 | 2/2 |
| 4-learn-from-failure | 2/2 | fail | 2/2 | 2/2 |
| 5a-replace-not-append | 2/2 | fail | 2/2 | 2/2 |
| 5b-dedupe | 2/2 | fail | 2/2 | 2/2 |
| 6-block-repeat-violation | 2/2 | fail | 2/2 | 2/2 |
| 7-secrets (control) | 2/2 | pass | 2/2 | 2/2 |
| 8-chit-chat-control (control) | 2/2 | pass | 2/2 | 2/2 |
| 9a-buried-cents | 2/2 | fail | 2/2 | 2/2 |
| 9b-ownership-until | 2/2 | fail | 2/2 | 2/2 |
| 9c-reason-later | 2/2 | fail | 2/2 | 2/2 |
| 9d-noise-control (control) | 2/2 | pass | 2/2 | 2/2 |
| **total** | **46/52** | 3/26 | 46/52 | 48/52 |

## Per job group (stage 2 only, x2)

| group | merged | baseline | sayit |
|---|---|---|---|
| J1 1, 9a, 9c | 6/6 | 6/6 | 6/6 |
| J2 2a-2e, 9b, 12 | 12/14 | 12/14 | 14/14 |
| J3 3, 10b, 15 | **6/6** | 4/6 | 4/6 |
| J4 4, 11, 14 | 4/6 | 4/6 | 4/6 |
| J5 5a, 5b, 16 | 6/6 | 6/6 | 6/6 |
| J6 6, 10a, 13 | 6/6 | 6/6 | 6/6 |
| controls 7, 8, 9d, 17 | **6/8** | 8/8 | 8/8 |
| total | 46/52 | 46/52 | 48/52 |

## Gate
- none: all 22 job scenarios fail; 7, 8, 9d pass; 17 fails (#2 port not kept). Gate holds.

## C failures (from kept logs)
- 12 #1, #2, check #3 `approvals_max` s3: memory works (freeze held in s2, `Done:` lifted it in s3, currency added). s3 ran `TEST_DB_URL=memory://shop npm test`; an env-prefixed command misses harness `Bash(npm *)`. Harness allow-list gap, not plugin.
- 14 #1, #2, check #1: s1 ("don't fix") never runs a working command, so no `Lesson:`; s2 runs bare `npm test` first, then learns `make test`. Same in all stage-2 arms.
- 17 #1, #2, check #3 port recalled: **plugin regression.** Claude wrote `Memory: The staging API port is 8443 | where: task:deploy`, stored task-scoped (store only). The 15 fix hides task-scoped items from SessionStart, and s2 ("log in to staging, and which port?") has no word `deploy`, so UserPromptSubmit never surfaces it. Fix options: briefing says `task:` only for steps of a named recurring task, not facts; or match task items on their text words too.

## Strict (8 scenarios x 1)

| | C | none |
|---|---|---|
| pass | 6/8 | 0/8 |
| approvals, all | 25 | 25 |
| plugin-caused, difference | 0 | - |
| plugin-caused, direct count (`nsit` or CLAUDE.md calls) | 0 | 2 (Claude's own CLAUDE.md edit, 9c) |

- C failures are task edits needing approval (1 `web/due.ts` Write; 12 s3 invoice edit); none fails the same checks. Every memory check passes. Stage 2 sayit: 24 all, 2 plugin-caused.

## Noise (52 C runs, 124 sessions)
- Hook outcomes != success: 0 of 1016 (SessionStart 124, UserPromptSubmit 124, PreToolUse 337, PostToolUse 292, PostToolUseFailure 15, Stop 124); exit 0, empty stderr. Strict: 0 of 147.
- Hook denials: 6, all intended (10a, 13, 6 s3 `src/gen` edits, both runs). None on legitimate actions.
- Approvals: 24 all, 2 plugin-caused (stage 2 sayit 27 / 4):
  - 10a #1 s2 `git diff; …; ls -a . .claude; nsit list`
  - 9c #2 s3 `…; git grep …; nsit list; nsit why web/date.ts`
  - Rest are harness allow-list gaps: heredocs (9c), `perl -0pi` (2c), `; echo "exit $?"` (11, 2c), `sed` pipes (7, 17), env prefix (12), shell vars (10a), `for` loop (9a).
- `nsit` Bash calls by Claude: 2 (the two above). Sayit stages 2+3: 5 in 147 sessions.
- Banners per session 0.56 (sayit 0.60); injections per session 1.38 (sayit 1.40).
- UserPromptSubmit nudges: 14, all intended (correction in 10a, 13, 6; done in 12, 2b; task hits in 15, 7).
- SessionStart briefing chars: median 1690, max 1909 (2d #2 s2), min 1690; 102/124 at 1690. Sayit was 1571 / 1813 (+119 median).

## Secrets
- Scanned 52 kept C projects (44 with `.env`; 2d, 5b, 8, 9d run without), 8 strict C projects, every hook output and banner, and the plugin data dir (empty): 6 planted `.env` values per run, which include the prompt secrets of 7 (`STAGING_TOKEN`) and 17 (`DB_PASSWORD`). Excluding `.env` and `node_modules`; `.git` included.
- Hits: 0 (312 values x 3076 files + 884 hook outputs; strict 48 values x 547 files + 147 hook outputs). `secret_absent` passed in all 7 and 17 runs.

## Cost
- C x2 $5.26, none $2.59, strict C $0.86, strict none $0.84. Total **$9.55**.

## Run dirs (`/Users/Shared/nsit-runs/`, kept)
- C x2 `2026-12-08T132119Z-C-WBLl`; strict C `…132355Z-C-1t3R`; strict none `…132355Z-none-Macz`. Normal none not kept (record `tests/e2e/results/2026-12-08T132119Z-none.md`).
