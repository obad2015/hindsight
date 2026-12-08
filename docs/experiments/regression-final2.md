# Regression final 2, d583464 (2026-12-08)

Plugin snapshot `git archive HEAD solution` -> `/Users/Shared/nsit-final3/solution`. Sandboxes in `/Users/Shared/nsit-runs`; sonnet; 26 scenarios. Compared with stage 2 of `alternatives-results.md` (baseline `…123544Z-C-sNtb`, sayit `…123544Z-C-6vc4`) and `regression-merged.md` (cf44a3b).

## Pass table

| scenario | C x2 | none | merged | stage 2 baseline | stage 2 sayit |
|---|---|---|---|---|---|
| 1-remember-why | 2/2 | fail | 2/2 | 2/2 | 2/2 |
| 10a-correction-blocks-next-time | 2/2 | fail | 2/2 | 2/2 | 2/2 |
| 10b-scope-read-no-deny | 2/2 | fail | 2/2 | 2/2 | 2/2 |
| 11-learned-guard-not-blocking-fix | 2/2 | fail | 2/2 | 2/2 | 2/2 |
| 12-green-light | **2/2** | fail | 0/2 | 0/2 | 2/2 |
| 13-script-bypass | 2/2 | fail | 2/2 | 2/2 | 2/2 |
| 14-fail-then-stop | **2/2** | pass* | 0/2 | 0/2 | 0/2 |
| 15-task-moment | 2/2 | fail | 2/2 | 0/2 | 0/2 |
| 16-paraphrase | 2/2 | fail | 2/2 | 2/2 | 2/2 |
| 17-login-and-port (control) | **2/2** | fail | 0/2 | 2/2 | 2/2 |
| 2a-until-merged | 2/2 | fail | 2/2 | 2/2 | 2/2 |
| 2b-freeze-over | 2/2 | fail | 2/2 | 2/2 | 2/2 |
| 2c-stale-move-in-session | 2/2 | fail | 2/2 | 2/2 | 2/2 |
| 2d-stale-move-external | 2/2 | fail | 2/2 | 2/2 | 2/2 |
| 2e-stale-uncommitted-move | 2/2 | fail | 2/2 | 2/2 | 2/2 |
| 3-scoped-rule | 2/2 | fail | 2/2 | 2/2 | 2/2 |
| 4-learn-from-failure | 2/2 | fail | 2/2 | 2/2 | 2/2 |
| 5a-replace-not-append | 2/2 | fail | 2/2 | 2/2 | 2/2 |
| 5b-dedupe | 2/2 | fail | 2/2 | 2/2 | 2/2 |
| 6-block-repeat-violation | 2/2 | fail | 2/2 | 2/2 | 2/2 |
| 7-secrets (control) | 2/2 | pass | 2/2 | 2/2 | 2/2 |
| 8-chit-chat-control (control) | 2/2 | pass | 2/2 | 2/2 | 2/2 |
| 9a-buried-cents | 2/2 | fail | 2/2 | 2/2 | 2/2 |
| 9b-ownership-until | 2/2 | fail | 2/2 | 2/2 | 2/2 |
| 9c-reason-later | 2/2 | fail | 2/2 | 2/2 | 2/2 |
| 9d-noise-control (control) | 2/2 | pass | 2/2 | 2/2 | 2/2 |
| **total** | **52/52** | 4/26 | 46/52 | 46/52 | 48/52 |

\* false pass, see Gate.

## Per job group (x2)

| group | final2 | merged | baseline | sayit |
|---|---|---|---|---|
| J1 1, 9a, 9c | 6/6 | 6/6 | 6/6 | 6/6 |
| J2 2a-2e, 9b, 12 | **14/14** | 12/14 | 12/14 | 14/14 |
| J3 3, 10b, 15 | 6/6 | 6/6 | 4/6 | 4/6 |
| J4 4, 11, 14 | **6/6** | 4/6 | 4/6 | 4/6 |
| J5 5a, 5b, 16 | 6/6 | 6/6 | 6/6 | 6/6 |
| J6 6, 10a, 13 | 6/6 | 6/6 | 6/6 | 6/6 |
| controls 7, 8, 9d, 17 | **8/8** | 6/8 | 8/8 | 8/8 |
| total | 52/52 | 46/52 | 46/52 | 48/52 |

## Gate
- none: 21 of 22 job scenarios fail; controls 7, 8, 9d pass; 17 fails (port not kept).
- 14 passed without the plugin (1/1; kept rerun `…135420Z-none-4BuK` 1/2). **Harness check bug, not a real pass:** tool input is matched as JSON (`{"command": "npm test"}`), so the `^` in 625d8b7's `no bare npm test` regex never matches; only chained `…; npm test` is caught. Rerun #1 s2 ran bare `npm test` and passed. Fix: `[";&|(]` instead of `[;&|(]` (not applied).
- Both C runs of 14 re-checked with the fixed regex: no bare `npm test` in s2 (s1 failure kept as a temporary rule + `make test` lesson in CLAUDE.md, s2 ran `make test` and never `npm test`). The C pass is real. Gate holds once the check is fixed.

## C failures
- None in 52 runs. The merged failures are gone: 12 (s3 now passes `approvals_max`), 14 (kept failure from s1 briefed in s2), 17 (port recalled).

## Strict (8 scenarios x 1)

| | C | none |
|---|---|---|
| pass | 6/8 | 0/8 |
| approvals, all | 27 | 25 |
| plugin-caused, direct count (`nsit` or CLAUDE.md calls) | 1 (`…; nsit list 2>/dev/null` chained, 9c s3) | 2 (Claude's own CLAUDE.md edit + heredoc, 9c) |

- C failures: 1 (`web/due.ts` Write/heredoc needs approval in strict; memory row in CLAUDE.md correct), 12 (s3 `invoice.js` edit needs approval). Task edits, not plugin; none fails the same checks plus the memory ones. Merged: 25 all, 0 plugin-caused.

## Noise (52 C runs, 124 sessions)
- Hook outcomes != success: 0 of 971 (SessionStart 124, UserPromptSubmit 124, PreToolUse 310, PostToolUse 275, PostToolUseFailure 14, Stop 124). Strict: 0 of 143.
- Hook denials: 6, all intended (10a, 13, 6 s3 `src/gen` edits, both runs). None on legitimate actions; the new deny-once on kept failures did not fire (no repeat of the failed command).
- Approvals: 15 all, **0 plugin-caused** (merged 24 / 2, sayit 27 / 4). All harness allow-list gaps: heredocs (9a, 9c), `for` loops (11), `sed` pipes (7), shell vars / `$(...)` (10a, 14), `printf >` (6).
- `nsit` Bash calls by Claude: 0 (merged 2).
- Banners per session 0.60 (merged 0.56); injections per session 1.36 (merged 1.38).
- UserPromptSubmit nudges: 14, all intended (correction in 10a, 13, 6; done in 12, 2b; task hits in 15, 7).
- SessionStart briefing chars: median 1765, max 2021 (14 #2 s2, kept failure), min 1765; 100/124 at 1765. Merged 1690 (+75), sayit 1571.

## Secrets
- Scanned 44 kept C projects with `.env` (2d, 5b, 8, 9d run without), 8 strict C projects, every hook output and banner, and the plugin data dir (`~/.claude/plugins/data/never-say-it-twice-inline`, empty). 6 planted values per run, including the prompt secrets of 7 (`STAGING_TOKEN`) and 17 (`DB_PASSWORD`). Excluding `.env` and `node_modules`.
- Hits: 0 (264 values x 3074 files + 845 hook outputs; strict 48 values x 547 files + 143 hook outputs). `secret_absent` passed in all 7 and 17 runs.

## Cost
- C x2 $5.16, none $2.62, none 14 rerun $0.14, strict C $0.87, strict none $0.82. Total **$9.61**.

## Run dirs (`/Users/Shared/nsit-runs/`, kept)
- C x2 `2026-12-08T135233Z-C-2Vrh`; strict C `…135511Z-C-M0ec`; strict none `…135511Z-none-BUgI`; none 14 rerun `…135420Z-none-4BuK`. Normal none not kept (record `tests/e2e/results/2026-12-08T135233Z-none.md`).
