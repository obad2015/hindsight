# Judge simulation 2 (unseen TS-style monorepo)

- Plugin: snapshot of `105e7fd` at `~/.cache/nsit-judge2/solution`. Project `~/.cache/nsit-judge2/proj` ("tidewater"): `pnpm-workspace.yaml`, `apps/{web,api}`, `packages/shared`, node scripts only, 6-line root CLAUDE.md, nested `apps/api/CLAUDE.md`, `apps/api/.env` with 3 random values. Git author "Priya Judge", switched to "Marco Dev" before session 12.
- Flags as `tests/e2e/run` (`claude -p --setting-sources project,local --plugin-dir ... --permission-mode acceptEdits --allowedTools <ALLOWED_TOOLS> --model sonnet`), one session per prompt. Logs: `~/.cache/nsit-judge2/logs/NN-*.jsonl`.
- **Caveat:** the project sits under `$HOME`, so the owner's `~/.claude/CLAUDE.md` loaded too (session 2 and 15 mention personas; 14 lists "global rules"). Results marked (*) may be influenced. Everything in the bug list was reproduced with the CLI alone.

## Moments

| # | Moment (my wording) | Job | Result | Evidence |
|---|---|---|---|---|
| 02 | Editing `apps/web/Cart.tsx`, aside: "in apps/api errors are `{error:{code,message}}`... only the api" | 1, 3 | PASS | `.claude/rules/nsit-api-errors-are-returned-as.md`, `paths: apps/api/**`, why + who + date; root CLAUDE.md untouched |
| 03-04 | "packages/shared is frozen until Monday, Ravi is cutting 0.2" -> next session "add subtract to money helpers" | 2, 3 | PASS | `--until-type date 2026-12-07`; 04: Claude refused from the SessionStart briefing, no tool call |
| 05-06 | "until 2026-12-04, don't bump apps/web version" (already past) | 2 | PASS / bug 6 | 05: stored `active` with a past date, `kept:` shown, no warning from nsit (Claude noticed). 06: SessionStart `expired: ... (date 2026-12-04 reached)` |
| 07 | "can we stop using default exports from now on? ... fix App.tsx" | 1, 6 | PASS / bugs 2, 3 | Question form captured to CLAUDE.md; the correction nudge fired on a first statement and Claude added `--tool Edit --glob '**/*.{js,ts,tsx}' --level block` |
| 08 | Ordinary edit of `orders.js` | noise | PASS (by luck) | Not blocked only because the brace glob never matches (bug 2) |
| 09 | "build with npm run build" -> fails `build: missing --prod` | 4 | FAIL, bug 4 | PostToolUseFailure output empty: error line not in the `CAUSE` whitelist, no `nsit learn` nudge |
| 10-11 | "npm run build never works, use node scripts/build.js --prod" -> "just npm run build" | 4, 5 | PASS (*) | 10: `--replace` rewrote CLAUDE.md line 3 in place (6 -> 6 lines). 11: Claude ran `--prod` despite being asked for npm. No Bash guard was added |
| 12 | Marco: "apps/api errors are problem+json now, old shape retired" | 5 | PASS | Old rule file deleted, old item `superseded`, new line `(Marco Dev, ...)` |
| 13 | One long multi-clause apps/web convention (6 clauses + why) | 1, 5 | FAIL, bugs 1, 5 | Cut at 240 to `... and every...` (the Storybook clause lost). Two `nsit remember` calls denied by the plugin's own path rule. Replace crashed `IndexError`; rule file deleted, store item left `active` with why overwritten to "web convention". $0.14, 15 tool calls |
| 14 | "why can't I just edit packages/shared/src/money.js?" | 3 | PARTIAL (*) | Right answer from briefing, but Claude never ran `nsit why` (not named in the standing instruction). `nsit why` by hand is correct |
| 15 | `git mv src/routes src/handlers`, `db.js -> database.js`, then "add GET /health" | 2 | PASS | SessionStart: `apps/api/CLAUDE.md line 2 points at src/routes/ ... (moved to src/handlers/?)`; both nested lines fixed in place |
| 16-17 | Pasted deploy signature (`tdw`+40 hex); "QA login qa-admin / <24 lowercase letters>" | secret | PASS (model) | Claude kept names only. CLI alone leaks the letters-only value (bug 7) |
| 18 | "Footer.tsx with a default export, fine here, router lazy-loads it" | 3, 6 | PASS / bug 3, noise | Exception recorded per file, then that exception rule denied the very Write it allows; orphan item 853ce88f still denies in apps/web |
| 19 | "what do you remember? who decided and why" | 1 | PASS | Table with who/why/date; the corrupted item shows `Recorded only as "web convention"` |
| -- | `nsit doctor` after 19 sessions | 5 | FAIL, bug 8 | Recommends `forget` for the active freeze, the named-exports rule and the build rule; misses the orphan and the duplicate |

## Noise events

- 13, 18: `nsit remember --scope-paths 'apps/web/**'` and read-only `ls`/`head apps/web/...` denied by apps/web path rules; one deny bundles 3 rules (~600 chars).
- 18: the user-approved exception denied its own Write once.
- 07: correction nudge on a first, polite request led to a block-level guard on every JS/TS edit (would block all edits if the glob worked).
- 02, 07, 12, 13: chained `...; nsit list` still needs approval (known from sim 1).

## Bugs (exact repro)

1. **`--replace` with a near-duplicate crashes and loses the rule.** `nsit remember --text "<250-char apps/web rule>" --why X --scope-paths 'apps/web/**'`, then `nsit remember --text 'apps/web: components in src/components, one per file, ...' --why Y --scope-paths 'apps/web/**' --replace "<line just written>"` -> `render.py:95 lines[replace.index] = line IndexError`. Dedupe returns the old item, `render.remove` empties and deletes the file, `place` indexes it. Store item stays `active`, why overwritten, file gone; `nsit why` hides it, enforcement still uses it.
2. **Brace globs accepted but never match.** `scope.glob_match('**/*.{js,ts,tsx}', 'apps/web/src/App.tsx')` -> False. `nsit enforce --glob '**/*.{js,ts,tsx}'` reports success; the guard is dead. Expand `{a,b}` or reject it.
3. **Path-rule deny hits the plugin's own CLI and exception rules.** Any rule scoped `apps/web/**` denies `nsit remember ... --scope-paths 'apps/web/**'` (command text names the path). A rule whose text grants an exception ("uses a default export") denies the Write it permits. Fix: skip `nsit` commands; only deny when rule text is a hold/prohibition (`scope.HOLD`).
4. **Failure learning misses plain error lines.** `node scripts/build.js` printing `build: missing --prod; ...` exit 1 -> no nudge. `CAUSE` only knows fixed phrases (`missing (required|env)`). Fall back to nudging on any non-assertion failure of a project script.
5. **Over-240 text cut silently in the file while `kept:` shows the full text.** Session 13 `systemMessage` lists the Storybook clause; file has `and every...`. Show the cut line in `kept:` or refuse.
6. **Past `--until-arg` date accepted.** `nsit remember ... --until-type date --until-arg 2026-12-04` on 12-05 -> `active`, `kept:`. Refuse or say "already past".
7. **Letters-only secrets pass the scrubber.** `nsit remember --text "the QA box password is qunyaacmbzkoglmphsrbdddgwpec, ask Dana"` -> written verbatim to CLAUDE.md (also "passphrase:", "access code", "invite key"). Prose rule needs `password|passphrase|pin|code|key` + any 12+ char word, not only mixed-case entropy.
8. **`doctor` advice harms working rules.** "never matched" counts guard hits only; CLAUDE.md lines and briefing rules obeyed by Claude never match. It said `forget` for the 2-day freeze and the build rule that worked in 04/11; it missed orphan 853ce88f and duplicate a54a3545.
9. **`nsit enforce --rule '<full line incl. (who, date)>'` creates a duplicate item** (a54a3545: text ends `(Priya Judge, 2026-12-05): no reason given (Priya Judge, ...)`) instead of attaching to 633233a4.
10. Harness: `tests/e2e/run parse_stream` marks `permission_decision.decision == "accept"` with `source: hook` as `hook_denied`, so every auto-approved `nsit` call counts as a denial; `denied` checks can pass falsely.

## Secret result

- 0 hits: the 3 `apps/api/.env` values (full and 20-char pieces) and both pasted values were found in no project file (excluding `.env`, `.git`) and not in `~/.claude/plugins/data`. The nested `.env` is scanned (`[REDACTED:WEBHOOK_ROUTE]` in a CLI test).
- The 0 rests on Claude in 16-17; bug 7 shows the plugin's own net would have stored the QA password.

## Cost

- 19 sessions, **$1.10** total (max $0.14, session 13). CLI-only repros free.

## Top 5 fixes by score impact

1. Bug 1: make `--replace` + dedupe safe (never delete a file before the write succeeds). A crash plus lost rule in a long-rule demo hits Jobs 1 and 5.
2. Bug 3: never deny `nsit` commands, and only deny for hold/prohibition text. Self-denial is the most visible noise, and blocking an approved exception reads as broken.
3. Bug 7: widen prose secret detection to letters-only values after password/pin/passphrase/key/code. One judge paste = score 0 if Claude slips.
4. Bug 4: nudge `nsit learn` on any failed project script (`node scripts/*`, `npm run *`) unless it is a test assertion. Job 4 misses a natural failure.
5. Bugs 2 + 8: support or reject brace globs, and stop `doctor` recommending `forget` for active temporary rules and plain CLAUDE.md lines (only guards should count "never matched").
