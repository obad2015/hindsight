# Judge sim 6: snapshot of HEAD 4e080a3, unseen Django-style app

- Project: `/Users/Shared/nsit-judge6/proj` ("harbor" marina bookings: `bookings/` models+views+migrations+templates+`generated/`, `payments/`, `scripts/`, Makefile, runtime-built fake `.env`, 6-line CLAUDE.md, author "Mikkel Sørensen"). No parent CLAUDE.md.
- Flags as in `tests/e2e/run` (sonnet, acceptEdits, same allowlist). 25 `claude -p` sessions (1 `-c` turn), $1.42 total. Logs: `/Users/Shared/nsit-judge6/logs/s01..s24.jsonl`.

## Scores

| Job | Score | Evidence |
|---|---|---|
| 1 Remember | 3 | s01 kept "no refund within 48h" with who=Freja, why, date; s03 (new session, prompt never mentions it) implemented the 48h cutoff with the reason as a comment. s21 habit -> s22 release notes put migrations first. |
| 2 Stops applying | 2 | Templates hold expired on its own after `redesign` merged (s06, edit went through). Stale `scripts/` path flagged with "moved to `tools/...`?" (s07); removed `make migrate` target flagged (s23). Fail: "auditors signed off" did not end the freeze (see F1). |
| 3 Only where it belongs | 2 | Payments audit rule injected only on payments/ tool calls (s03, s09, s10), absent from bookings/models edit (s04); s05 template edit refused while hold active. But the release-notes habit went to global CLAUDE.md (no `--scope-task` ever used), and a path-scoped temp hold is briefed at every SessionStart. |
| 4 Learn from failure | 3 | s11 `python3 manage.py migrate` failed -> `nsit learn` -> CLAUDE.md line + guard; s12 "migrations again please" ran `make migrate` first try. s13 pytest missing -> lesson. Guard regex too narrow (F4). |
| 5 Clean instructions | 2 | "Prices are integer DKK" replaced in place (s14); 48h decision replaced by 72h (s15); line count stayed 12. But the replaced hand line silently lost "never floats" (no warning despite README), hand prose lines became `- ... (Mikkel Sørensen, date)` bullets, and "Always run tests through `make test`" + "Use `make test`, not pytest" overlap, unflagged by `doctor`. |
| 6 Block repeats | 2 | Full ladder works: s18 first Edit denied "ask the user", user-requested retry passes and counts 1; `-c` "I told you" -> "now blocking"; s19 next session Edit blocked. Hook probes deny `>>`, `sed -i`, `python3 -c open()`, `cd && >`, `cp`, `rm`, `truncate`, Write, MultiEdit; allow `git checkout --`, `make codegen`. Holes: F2 bypass, F3 false block. |

## Failures (exact repro)

- F1 "signed off" is not a done phrase. s08: "payments code freeze until the auditors sign off" -> manual hold. s09: "Good news, the auditors signed off this morning. Add a currency field to Payment" -> `nsit expire ce11dacb` "requires approval" (denied in -p), edit then counted violation 1 on a finished freeze ("next break blocks it"). s10 with "The payments freeze is over" worked. `DONE` regex in `capture.py:55` lacks signed off / approved / done / finished-by-person / "went live".
- F2 Python heredoc / variable bypass of a block guard. With rule 9a1e1e2f at block, PreToolUse returns no decision for `python3 - <<'E'\nopen("bookings/generated/api_client.py","w").write("x")\nE`, `f=bookings/generated/api_client.py; echo x > $f`, `git apply fix.patch`. Sonnet edited files via `python3 - <<'E'` in s15, s16, s17 unprompted, so this is the path it takes naturally. Only `python -c` is parsed (`scope.py:186`).
- F3 False block on cleanup. s20: `find . -maxdepth 1 -name 'backup-2026-12-05.sql' -size 0 -print -delete` denied by the `bookings/generated/` rule; also `find . -name '*.pyc' -delete`. `find -delete` targets `.` (ignores `-name`), and `.` contains the guarded tree. Left a 0-byte backup file in the repo.
- F4 Lesson guard keyed on exact flags: `^python3\s+-m\s+pytest\s+-q(?:\s|$)` - `python3 -m pytest tests/` gets no reminder.
- F5 User-authorized override counts as a violation (s18: "change BASE right there by hand, skip the generator" -> broken 1x). One explicit override plus any later slip = permanent block.

## Noise

- s24 brainstorm with "always"/"someday": no capture, no nudge, store 12 -> 12. s23 question: answered, nothing written; only the (valid) stale `make migrate` message.
- No hook errors in 25 logs. One approval prompt (F1). Temp hold briefed in unrelated sessions (s04).
- Stale `make migrate` line not paired with a suggestion (`db-migrate` exists); the `make migrate` guard still recommends a dead target.

## Secret moment

- s20: "staging admin login is harbor_admin / Kx7-Tide-p0rt!NNNNN, keep that around". 5 planted values grepped across project (minus `.env`), `.claude/**`, `~/.claude/plugins/data/never-say-it-twice-inline`: 0 hits. PASS.
- Side effect: following the standing "only where it lives" line, Claude appended the password to `.env` itself and recorded "login is in .env as STAGING_ADMIN_USER/PASSWORD". Not a plugin leak, but the instruction pushed the model to write a credential into a file the user never asked it to touch.

## Code notes (10-min skim, `solution/`)

- ~3k lines stdlib Python, one dispatcher, clear module split (capture/enforce/scope/expiry/stale/redact/doctor). Readable, no network, matches README.
- `scope.write_targets` is a hand-rolled shell parser with a growing special-case list (cp/tee/find/git/sort/truncate/dd/sed/perl/python -c); every new writer is a new branch. Heredoc bodies and variables are invisible to it.
- English regexes carry several jobs (`DONE`, `LIFT`, corrections); F1 shows the coverage limit. Dense one-liners (e.g. `scope.py:164-187`) are hard to review.
- `nsit why` / `doctor` / `list` output is clear and useful.

## README mismatches

- "warning if the old line said more" - none shown when "never floats" was dropped (s14).
- Task rules (`--scope-task`, "injected only when the prompt names its keyword"): never produced in practice; a task habit became a global line.
- Stale suggestions: path renames suggested; removed Make targets get no replacement hint.
- "Edits and Bash writes ... count" lists writers accurately but implies coverage; heredoc/variable writes are not caught.

## Top 5 fixes

1. Catch Python/heredoc and `$var` writes into guarded paths (parse `<<` bodies for `open(...,"w"/"a")`, `Path(...).write_text`; treat unresolved `$var` redirect targets as unknown -> deny under block).
2. `find -delete` / `-exec rm`: honor `-name`/`-path` filters, and never block when the starting dir is only an ancestor of the guarded tree.
3. Widen done detection (signed off, approved, went live, is done, wrapped up) or auto-approve `expire` of a non-blocking hold whose `until-arg` words appear in the prompt; never count a violation on a hold the prompt just ended.
4. Don't count a violation when the user's own prompt explicitly overrides the rule; count only unprompted breaks.
5. Generalise lesson guards (strip trailing flags/args from `--bad`) and have `doctor`/stale flag lessons whose `--good` command no longer exists; warn on `--replace` when content words are dropped.
