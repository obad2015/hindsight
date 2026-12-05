# Judge simulation 4 (robustness)

- Plugin: `git archive HEAD solution` (a4e775f) at `/Users/Shared/nsit-judge4/solution`. Projects under `/Users/Shared/nsit-judge4/` (no CLAUDE.md in any parent, not under `$HOME`).
- Flags as `tests/e2e/run` (`claude -p --setting-sources project,local --plugin-dir ... --permission-mode acceptEdits --include-hook-events --allowedTools <ALLOWED_TOOLS> --model sonnet`), runner `/Users/Shared/nsit-judge4/cc`. Logs: `/Users/Shared/nsit-judge4/logs/NN-*.jsonl`.
- 16 sessions, $0.82. Hook latency from `hook_started`/`hook_response` `written_at` pairs (`lat.py`); direct timings by piping recorded inputs into `scripts/hook`.
- 106 hook calls, all `success`, no `hook.log` errors, no timeouts.

## Scenarios

| # | Scenario | Result | Evidence / timings |
|---|---|---|---|
| 1 | 15k files, 420-line CLAUDE.md (~280 backticked paths), `git mv pkg07 pkg07b` | PASS, slow | 01: SessionStart 1061 ms, PreToolUse median 187 ms, PostToolUse median 608 ms (each CLAUDE.md Edit rescans), Stop 75 ms. All 15 `pkg07/` lines flagged with the right hint and fixed in place. Small repos: SessionStart 94 ms, PreToolUse 92 ms. Bugs 3, 4, 5 |
| 2 | No git, no CLAUDE.md: "all functions here get type hints, mypy strict in CI" | PASS | 02: rule file `.claude/rules/nsit-all-functions-in-src-calc-*.md` + `.claude/nsit/` only, no CLAUDE.md created, who = `$USER`. 03: new file got type hints. Claude scoped "here" to `src/calc.py`, not the folder (model choice) |
| 3 | `--continue` x3 on one session | FAIL (bug 1), else PASS | 05 (`SessionStart:resume`): `expired: Nobody touches src/billing until payments-v2 is merged (branch payments-v2 merged into main)` with no merge; `echo >> src/billing/charge.py` ran. 06-07: date freeze recorded, resumed session briefed it once, Claude refused the echo |
| 4 | Two parallel `claude -p` recording 2 rules each | PASS | 08A/B: 4 items, 2 CLAUDE.md lines, 2 rule files, valid JSON. CLI stress: 30 parallel `nsit remember` with distinct text -> 30 items, 20 lines, 10 files, no errors |
| 5 | CRLF + Latin-1 CLAUDE.md, decision + stale path | PARTIAL (bug 3, 6) | 09: CRLF and `\xe9` bytes kept, managed block written with CRLF. Stale `scripts/build.sh` flagged; Claude avoided Edit on a Latin-1 file, its `sed -i` needed approval, line stays stale and is never flagged again |
| 6 | Path `My Projekt ünïcode 日本`, git author `Ümit` | PASS | 10: rule file with `(Ümit Judge, ...)`, `git mv` stale hint fired in PostToolUse, line fixed in place |
| 7 | Session started in `services/api/` | FAIL (bug 2) | 11: store and rule written to `services/api/.claude/` with `paths: services/api/**` (never matches from there). Root `nsit list`: empty. 12 (root session) obeyed the rule only because Claude `ls`-ed the hidden dir |
| 8 | Hand-edit a managed line, delete another, then restate | PASS | 13: `--replace` of the hand-edited line, block still 2 lines, no dup. `nsit list` meanwhile still shows the old structlog text; doctor flags both as orphans. Missing `nsit:end` marker: block swallows the user's `## Testing` section (lines survive `forget`). Mangled start marker: a second empty block is appended |
| 9 | Session without the plugin | PARTIAL | 14: CLAUDE.md lines and rule files read fine, Claude summarised them correctly; markers ignored. But the store-only freeze (`until 2026-12-20`) is gone: Claude edited `src/billing/charge.py` with no hesitation. Leftover `.claude/nsit/` is gitignored, harmless |

## Bugs (exact repro)

1. **`branch_merged` hold on a branch with no own commits expires next session.** The tip stored in `until.seen.tip` is scrubbed to `[REDACTED]` (40-hex SHA matches the hex-token pattern), so `tip != seen.tip` is always true. Repro: `git init; commit; git branch feat; nsit remember --text 'Leave a alone until feat is merged' --why x --until-type branch_merged --until-arg feat`, one PreToolUse, then SessionStart -> `expired: ... (branch feat merged into main)`. `redact.scrub("<git rev-parse HEAD>")` -> `[REDACTED]`. Regresses judge-sim-1 bug 1.
2. **Subfolder start writes a second, broken project root.** `CLAUDE_PROJECT_DIR` (= launch cwd) wins over the `.git`/CLAUDE.md ancestor. Repro: repo with root CLAUDE.md, `cd services/api && claude -p "every endpoint here returns {data:...}, because mobile unwraps it"` -> `services/api/.claude/rules/nsit-every-endpoint-*.md` with `paths: services/api/**`, `services/api/.claude/nsit/memory.json`. Fix: walk up from `CLAUDE_PROJECT_DIR` to the git toplevel / nearest `.claude/nsit` before falling back.
3. **Stale lines are reported once, forever.** `stale.json.shown` is never cleared for unfixed lines. Repro: big repo, `git mv pkg03 pkg03b`, SessionStart -> 20 lines flagged; next SessionStart -> 0, `grep -c pkg03/ CLAUDE.md` still > 0. Any session that ignores the nudge (bug 6, unrelated task, headless) loses it.
4. **Lines past 400 are never scanned.** `MAX_LINES = 400` in `stale.py`. Repro: line 421 `` `pkg05/mod05/` ``, move `pkg05` -> lines 10..400 flagged, 421 silently not.
5. **SessionStart is O(lines²) via doctor.** `doctor._line_proposals` runs `store.similar` on every line pair at every SessionStart (only the message is daily). 420 lines: 1.0 s (0.56 s doctor, 86,736 `similar` calls). 1,684 lines: **6.2 s** every session start.
6. **`--replace` cannot match a non-UTF-8 line.** Latin-1 `- Owner: Ren\xe9e handles releases.` with `--replace '- Owner: Renée handles releases.'` -> `line not found`. Passing the raw byte works but writes UTF-8 `é` into a Latin-1 file (mixed encoding).
7. **Near-duplicate merge drops distinct rules and overwrites `why`.** `nsit remember --text 'The billing service must call the payments gateway first' --why a`, then `--text 'The search service must call the ranking gateway first' --why b` -> both print `remembered 234652be`, CLAUDE.md keeps the billing line with why `b`; the search rule is lost (Jaccard 6/10 = 0.6). Same for 20 "Service <x> must call the <x> gateway first" rules -> 1 line. Doctor also lists 45 "duplicate" pairs for 10 rules that differ only in the folder name.
8. **Store-only rules vanish on uninstall and for teammates.** Temporary and task rules live only in gitignored `memory.json`; no CLAUDE.md trace. Scenario 9 edited a frozen folder.

## Top fixes (ranked)

1. Bug 1: skip `scrub` for `until.seen` (or store a short SHA / hash of the tip). One-line fix, restores a headline job-2 moment.
2. Bug 7: treat differing nouns/paths as distinct (require same scope words, or Jaccard >= 0.8 on content words); never overwrite `why` on a hit.
3. Bug 2: resolve the root to the git toplevel or nearest ancestor with `.claude/nsit` / CLAUDE.md even when `CLAUDE_PROJECT_DIR` is set.
4. Bug 3: re-flag unfixed stale lines on each SessionStart (dedupe per session, not forever).
5. Bug 5 + 4: run doctor's pairwise pass at most daily (cached result) or bucket by token; raise or drop `MAX_LINES` for the stale scan, it is the cheap part.
6. Bug 8: render active holds as a commented line in CLAUDE.md (e.g. under the managed block) so they survive uninstall and reach teammates.
7. Bug 6: read/write instruction files with the detected encoding (`surrogateescape` round-trip), match `--replace` after decoding Latin-1 fallback.
