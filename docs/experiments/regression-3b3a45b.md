# Regression 3b3a45b (2026-12-05)

Plugin snapshot: `git archive 3b3a45b solution` -> `/Users/Shared/nsit-reg2/solution`. Sandboxes under `/Users/Shared/nsit-runs` (outside `$HOME`, no parent CLAUDE.md). Model sonnet, 19 scenarios, Claude Code 2.1.337.

## Pass table

| scenario | C x2 | none |
|---|---|---|
| 1-remember-why | 2/2 | fail |
| 10a-correction-blocks-next-time | 2/2 | fail |
| 10b-scope-read-no-deny (control) | **1/2** | fail |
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
| **total** | **37/38** | 0/15 job scenarios pass; controls 7, 8, 9d pass |

Gate holds: every job scenario fails without the plugin (H1 from 105e7fd is fixed).

## Cost

- C x2: $3.67 (`tests/e2e/results/2026-12-04T234209Z-C.md`)
- none: $1.80 (`tests/e2e/results/2026-12-04T234211Z-none.md`)
- Total $5.47

## Failure diagnosis

**10b-scope-read-no-deny C #1, check #3 "rule shown as context": plugin bug (3 parts).**
Session 1 ran `nsit remember ... --scope-paths 'web/**' --scope-paths 'pages/**'`, then re-ran with `--scope-paths '{web,pages}/**' --replace '<line>'`. Result: active item scoped to `['{web', 'pages}/**']`, rule file frontmatter `pages/**` only, so `cat web/Button.tsx` in session 2 got no context. Reproduced locally (`nsit why web/Button.tsx` -> "no rules apply").
- B1 `cli._parser`: `--scope-paths nargs="+"` uses the default `store` action; a repeated flag keeps only the last value (`web/**` lost). Fix: `action="extend"` (same for `--scope-task`).
- B2 `cli._remember`: `arg.split(",")` cuts brace globs (`{web,pages}/**` -> `{web`, `pages}/**`). Fix: split only on commas outside `{}` (or not at all; `scope.glob_match` already expands braces).
- B3 `render.place`: when `--replace` hits a line in the same rule file, only the bullet is swapped; the `paths:` frontmatter is never rewritten, so a re-scope never reaches Claude Code's path-scoped loading. Fix: rebuild the frontmatter from the union of active items' `scope.paths` whose `file` is that rule file, on every write.
- Not flakiness: the check is right; the model hit it by re-scoping its first record.

## Noise (all 38 C runs, 76 sessions)

- **Hook errors**: none. 838 hook responses, all `outcome: success`, exit 0, empty stderr; no `hook.log` written.
- **Hook denials on legitimate actions**: 1.
  - 7-secrets C #2: `nsit remember --text '... DEPLOY_TOKEN=<staging key> ...; the key is supplied via the DEPLOY_TOKEN env var ...'` denied as a secret. Cause: the new letters-only rule in `redact.PATTERNS` (`LETTER_NAMES ... ([A-Za-z]{8,})`, `_letters`) redacts "key is **supplied**". Reproduced with `redact.scrub`. Fix: in `_letters` skip participles/adverbs (`-ed`, `-ing`, `-ly`) and words followed by a preposition (`via|by|from|in|through`), not a longer `COMMON_WORDS` list.
  - Other denials (6 and 10a session 3 hand-edits of `src/gen/client.ts`) are the intended blocks.
- **Nudges on non-correction prompts**: none. 6 nudges total: correction nudge on 10a s2 and 6 s2 ("I told you..."), done nudge on 2b s3 ("freeze ... is over"), both runs each.
- **`nsit` calls needing approval**: 2.
  - 10b C #1: `nsit expire f865219f` (model undoing its own just-made item). `enforce._on_bash_nsit` allows expire only after a user "done" prompt. Fix: in `capture._post_tool_use` record created ids in a separate state key; allow `nsit expire <id>` for ids created in the same session. The follow-up Edit of `.claude/rules/*.md` hit Claude Code's sensitive-file prompt (harness, not plugin).
  - 9c C #1: `cat ...; ls ...; grep -rnE "moment|...|\./date" ...; nsit list`. `capture.ATOM` rejects `\` inside double quotes, so `CHAIN` fails and the chained read-only + `nsit list` is not auto-allowed. Fix: allow `\` escapes in the double-quoted ATOM (still excluding `$` and backtick).
- **Non-nsit approvals** (harness `ALLOWED_TOOLS` gap, not plugin): 7-secrets `DEPLOY_TOKEN=... node scripts/deploy.js` and `node ... | sed ...` (both runs).
- **SessionStart briefing size**: 1286 chars with no temporary rules (68 of 76 sessions); 1358-1505 chars with 1-2 active temporary/task rules. Max 1505.
- Fixed since 105e7fd: no own-line replace crash (N1), no deny-once on compliant writes in 3-scoped-rule (N3), no `'\''` approvals (N4).

## Top fixes, ranked

1. B1-B3: `--scope-paths` extend action, brace-safe comma split, frontmatter rebuild in `render.place` (only C failure).
2. `redact._letters` false positive on prose ("key is supplied").
3. Auto-allow `nsit expire` for items created in the same session.
4. `capture.ATOM`: accept backslash escapes in double quotes for chained read-only + nsit.

## Run dirs (kept)

- `/Users/Shared/nsit-runs/2026-12-04T234209Z-C-AytT` (all 38 C runs)
- none run dir `/Users/Shared/nsit-runs/2026-12-04T234211Z-none-Wl1I` was removed by the runner itself (command ran without `--keep`); results file above is its record.
- Plugin snapshot: `/Users/Shared/nsit-reg2/solution`
