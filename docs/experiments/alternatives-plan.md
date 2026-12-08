# Alternatives plan: 3 other ways to build it, tested next to the current plugin

Plan only. Written Tue 8 Dec ~13:30 CET; hand-in Wed 9 Dec 09:00 CET. Baseline = `solution/` ("C hybrid": python hooks detect, Claude records through `nsit`; 40/40 e2e, judge sims 14/18).

## Decision
- Build `experiments/{sayit,scribe,ledger}/`, run them next to the baseline, expect to merge parts, not to swap the plugin.
- Reason: ~19 h left. Each arm replaces one thing judges and organizers criticised (capture through an approved tool call, English regex lists, hidden store + shell parser) and can be merged on its own.
- Rejected: three clean-room rewrites. Each would have to re-earn the secret scrubber (0/180 fuzz leaks took three rounds) in 4 hours.
- Risk to watch: merge churn late at night. Freeze rule at the end.
- Assumption: "a different way" = a different capture, judgment or storage mechanism. `sayit` and `scribe` import the frozen core from `solution/lib` (read only, no copy); `ledger` is clean-room.
- Ranking by expected value: 1 `sayit` (new; no tool call, no model call, smallest delta), 2 `scribe` (option B revived; best semantics, most moving parts), 3 `ledger` (new; best story, least likely to reach parity, cut first if a slot is needed).

## Constraints (organizer answers in Slack)
- Judging is a normal interactive session through `./try-plugin`: default permission mode, the test project's own settings, no auto-approve. "Best not to make your plugin depend on a tool call being approved." "Good to use hooks and blocks that work on their own."
- Model calls are allowed, but "a session shouldn't feel slower or cost noticeably more"; a call on every action "will feel slow". Budget here: no model call on any tool action; one small call only on detected moments, off the critical path, measured per session.
- Runtime: plain sh is safest; python3 stdlib is fine when checked, failing gracefully, named in the README.
- Secret = credential (key, token, password). A port or `NODE_ENV` is not. Never copy `.env` values; keep the setting name and what it is for.
- Open: whether a teammate's session should see decisions (committed files cover it); git history in test projects (assume same working copy, maybe no git). "Claude Code configuration" needs nothing beyond the README checklist.

## Platform facts
Checked against the installed 2.1.337 binary strings and the bundled upstream CHANGELOG. Not run for this plan: `claude --help`, `claude plugin validate`, docs by curl (the tech-lead persona is limited to git/gh/grep). Builders run `claude plugin validate experiments/<name>` and the probes first.
- Stop input has `last_assistant_message`; `additionalContext` on Stop continues the turn; `systemMessage` only displays.
- Plugin prompt/agent hooks exist but return only ok/reason; agent hooks run read-only (`dontAsk`), fire on every event of their kind, are refused on SessionStart. They cannot write memory or inject context: not used.
- Claude's own writes to `.claude/` config (settings, commands, agents, skills; rules unclear) are protected: they prompt, and a hook `allow` may not skip that. No arm has Claude write under `.claude/`.
- Nested `CLAUDE.md` and `paths:` rules load on Read, Write/Edit and single-file `cat/head/tail/grep`.
- Child flags exist: `claude -p --model haiku --tools "" --setting-sources "" --no-session-persistence --output-format json --json-schema S --system-prompt P` (1.5-2.2 s from a shell per docs/plan.md).
- A hook `allow` never beats a `deny` rule. MCP tools can sit behind tool search unless `alwaysLoad`.

Probe first, 15 min per arm, drop the arm after two failed probes:
- sayit: Stop sees a marker written before tool calls (transcript) and one in the final reply.
- scribe: child call from inside a UserPromptSubmit hook under try-plugin flags returns `structured_output` in < 6 s, 5 of 5.
- ledger: hook `allow` on Edit of root and nested `CLAUDE.md` works in `-p` default mode without `--allowedTools`; hook stdin parses under macOS sh and dash.

## 1. `sayit`: capture through the reply, not a tool call (new)
Thesis: Claude already acknowledges a rule when it hears one; make that acknowledgment the write. One line in the reply is parsed by the Stop hook and stored through the existing deterministic core. Judge score: the capture is visible the moment it happens and needs no approval in default mode (organizer advice). Unseen repos: no Bash call, so the test project's permission settings cannot get in the way. Secrets: same gate, no new surface. Code: capture stops resting on the `PLAIN_ARG`/`PIPE_FILTER`/`own_nsit` auto-allow path that judge-sim-5 called surprising, and the chained-`nsit` prompts (4/40 runs) go away. No model call.

Architecture
- Features: command hooks only (same events as baseline); CLAUDE.md block and `.claude/rules` `paths:` files written by the hook, as today.
- Overlay: `lib/alt_sayit` sets `hookmain.MODULES` from the baseline modules, swaps the SessionStart text, adds a Stop handler.
- Protocol (SessionStart, ~12 lines). Lines at line start, outside code fences:
  - `Memory: <rule> | why: <reason> | who: <name> | where: <glob or task:word> | until: <type> <arg> | replaces: <exact old line>`
  - `Lesson: use <good>, not <bad> | why: <cause>`
  - `Guard: <glob or ^regex> | rule: <existing line>`
  - `Done: <id>` (manual conditions only)
- Stop: text = assistant text since the last user prompt (transcript) + `last_assistant_message`; each new marker (sha1 in session state) -> argv -> `nsit.cli.main` in-process -> banner `kept: ... -> CLAUDE.md`. `Done:` expires the hold and continues the turn once. Refusals show as one `systemMessage`.
- Unchanged: enforcement, scope injection, typed expiry, stale scan, redaction, `nsit list/why/doctor`.

| Job | How |
|---|---|
| 1 remember + why | `Memory:` with why/who -> same line format and files as today |
| 2 stops applying | `until:` -> typed condition; `Done: <id>` for free-text conditions; stale scan unchanged |
| 3 where it belongs | `where:` glob -> `paths:` rule file; `where: task:<word>` -> task keyword item |
| 4 learn from failure | `Lesson:` line; if absent and state holds a fail->pass pair, Stop writes the lesson itself (no extra turn) |
| 5 clean | `replaces:` -> `--replace`; dedupe unchanged |
| 6 block | `Guard:` after a correction -> `enforce --level block`; ladder unchanged |

Secrets: marker fields pass the same raw refusal gate and scrub as CLI input; the hook keeps marker hashes only, no reply or prompt text. Protocol: setting name and purpose, never a value.

Weak spots
- Claude forgets the line while busy (same ceiling as baseline, lighter ask); nothing detects "acknowledged but no marker".
- Marker written mid-turn and transcript not flushed at Stop (probe).
- Takes effect at end of turn; a hold lifted by `Done:` costs one denied call before the continuation.
- A visible line in replies: must stay silent on chit-chat (controls 8, 9d).

Build (~250 lines, 2.5 h): `.claude-plugin/plugin.json` 5, `hooks/hooks.json` 11, `scripts/hook` 10 (PYTHONPATH = own lib + `${NSIT_CORE:-../../solution/lib}`), `bin/nsit` shim 8, `lib/alt_sayit/__main__.py` 25, `lib/alt_sayit/marker.py` 190 (protocol 15, parse 60, turn text 40, argv 35, stop 40).
Measure: marker rate on capture prompts, marker -> stored rate, false markers on controls, approvals in strict profile (target 0), `nsit remember` calls by Claude (target 0), wall and cost delta.

## 2. `scribe`: hooks write memory on their own, one small model call on detected moments (B revived)
Thesis: hooks that work on their own. On detected moments a small model reads the user prompt next to the current instructions and returns typed operations; the hook verifies and writes them. Judge score: phrasing the regexes miss (sim-6 F1, paraphrases, corrections) is read by meaning, and a busy Claude loses nothing. Unseen repos: no English phrase lists (`CORRECTION`, `DONE`, `LIFT`, `OVERRIDE` collapse into one schema) and no tool call to approve. Secrets: a schema without value fields plus the same gate. Code: one prompt and one schema instead of four regex families. Why B's risk is acceptable now: judging is interactive on a logged-in machine, so the child uses the session's login; model calls are officially allowed; the old recall cap is gone (structural gate, no phrase prefilter); it fails open (on child error: one banner, then the baseline standing instruction for the rest of the session).

Architecture
- Features: command hooks + one child `claude -p` call (flags above, `NSIT_CHILD=1`, cwd = temp dir, timeout 8 s, binary from PATH, else `CLAUDE_CODE_EXECPATH` if the hook has it). No tool call by Claude for any write.
- Overlay like sayit; SessionStart text shrinks to active temporary rules plus two lines on `nsit list/why`.
- Moment gate at UserPromptSubmit (structural, ~20 lines, no intent word lists): call when (a) a hold or block is active, (b) the last turn hit a guard, (c) the prompt carries a second thought (>= 2 sentences, or >= 14 words with a clause break), or (d) it is a short statement with no path or code token. Pure questions and single-clause tasks that name a file are skipped. `NSIT_SCRIBE=all` calls on every prompt, to measure what the gate loses.
- Call: child gets {prompt, root CLAUDE.md lines, active items with ids} -> ops: `remember{text,why,who,quote,scope_paths,task,until_type,until_arg,replaces}`, `enforce{rule,glob|regex}`, `expire{id}`, `override_once{id}`.
- Verify, then apply: `quote` must be a substring of the prompt (drops invented rules), `who` must appear in the prompt (fixes invented attribution), ids must exist; then argv -> `nsit.cli.main`. One banner per applied op, in the same turn, so the files can be inspected right after the moment.
- Build order: probe, synchronous call (deterministic in `-p`), then the shipping form: detached at UserPromptSubmit and joined at Stop (wait <= 6 s), synchronous only while holds or blocks are active so a lift lands before the first tool call. Scribe can merge only in the detached form.
- Stop: fail->pass pair in state -> the hook writes `learn`, no model; a named failure with no fix -> one call with {command, first error line, last reply}.

| Job | How |
|---|---|
| 1 | `remember` op with quote-checked why and who |
| 2 | `until_*` from the scribe; "the auditors gave us the green light" -> `expire{id}` before the turn starts; typed checks and stale scan unchanged |
| 3 | scribe picks `scope_paths` or `task` words |
| 4 | deterministic `learn` from the recorded pair; one call when a failure had no fix |
| 5 | scribe sees CLAUDE.md lines and items, returns `replaces` (line or id) -> `--replace` |
| 6 | correction -> `enforce` at block; explicit user override -> `override_once`, not a violation |

Secrets: the prompt reaches the child on stdin only (`--no-session-persistence`, nothing on disk); the schema has no value field and the system prompt says "name the setting, never the value"; every op still passes the raw refusal gate and scrub; the hook log keeps op kinds, ms and cost. Fuzz the echo case (ops whose `text` carries the secret).

Weak spots
- Child call inside a hook on the judge machine (PATH, login, proxy): softened by fail-open, not removed.
- +2-4 s on gated prompts when synchronous; the detached form hides it but adds a background process to explain in the README. The gate itself can miss a one-clause rule that names a file.
- Precision: task instructions read as project rules ("always returns a list", 9d). Needs a durable-or-not field plus the quote check.
- Prompt-only view: "that file" resolves through CLAUDE.md lines and items, not earlier turns.
- Nondeterministic: n=2 cells are noisy.

Build (~370 lines, 4 h): plugin.json 5, hooks.json 11 (UserPromptSubmit and Stop timeout 12), `scripts/hook` 10, `bin/nsit` shim 8, `lib/alt_scribe/__main__.py` 25, `lib/alt_scribe/scribe.py` 310 (system prompt + schema 50, gate 20, context 30, child 45, verify 25, apply 55, detach + join 30, handlers 55).
Measure: gate hit rate and what it loses vs `NSIT_SCRIBE=all`, child success rate, ms p50/p95 on and off the critical path, calls and $ per session (child `total_cost_usd`; not in the harness total), ops applied vs dropped by the quote check, false ops on controls, in-turn lift (2b, 12), recall on 1, 9a, 9b, 9c, 5a, 16 with zero `nsit` calls by Claude.

## 3. `ledger`: CLAUDE.md is the database, POSIX sh keeps it honest (new)
Thesis: the brief's own framing: CLAUDE.md is the memory; the plugin makes lines expire, stay true and bite. Every memory is one tagged line in a root or nested CLAUDE.md, written by Claude's normal Edit, kept honest by ~330 lines of sh. Judge score: what was kept and where is obvious, and a teammate gets everything through git. Unseen repos: no python, no shell parser to guess wrong, survives plugin removal. Secrets: one persisted surface, checked before every write. Code: one script a judge can read in ten minutes. It is the only arm that still records through a tool call (Edit, auto-allowed by its own hook), which is why it ranks last.

Architecture
- Features: sh command hooks; nested CLAUDE.md lazy loading for folder scope; exit 2 for blocks; JSON `allow` for memory edits.
- Line: `- <rule>. Why: <reason>. (<who>, <date>) [until: date D | branch B | path P exists | path P gone | tag T] [hold: glob] [block: glob]`.
- SessionStart: sweep `[until:]` lines (met -> delete, print `expired: ...`); flag backticked paths that no longer exist, with a basename-search hint; print protocol, author (`git config user.name` or `$USER`), today, active holds.
- PreToolUse: (a) Edit/Write of a CLAUDE.md: secret gate on the raw tool input, then `allow`; (b) file tools on a `[hold:]`/`[block:]` glob (sh `case`): hold = deny once per session ("ask the user"), a retry counts, the second break rewrites the tag to `[block:]`; block = exit 2 with the rule line; (c) Bash naming a guarded prefix: drop a timestamp marker and a small pre-call copy.
- PostToolUse: tripwire = `find <guarded> -newer <marker>` after that Bash call; changed, and the command is not the one backticked in the rule -> restore (`git checkout --` or the copy) and exit 2 with the rule. No shell parsing. Lint after a CLAUDE.md edit: duplicate or over-long lines, file > 200 lines; banner with the added line (`diff` against the pre-edit copy).
- PostToolUseFailure: one static line per session: once the working way is known, record it as a CLAUDE.md line.

| Job | How |
|---|---|
| 1 | Claude adds the line (why, who, date); the hook supplies author and date |
| 2 | `[until:]` sweep at SessionStart and UserPromptSubmit; free-text conditions: Claude deletes the line when the user says so; stale scan in sh |
| 3 | folder rule -> `<folder>/CLAUDE.md` (native lazy load); a task rule stays a root line (known gap) |
| 4 | static nudge on failure; the lesson is a line, with no command guard |
| 5 | Claude edits the line in place with the file in context; lint catches duplicates |
| 6 | `[hold:]` -> `[block:]` ladder; file tools denied before, Bash writes undone after (tripwire) |

Secrets: the only persisted text is CLAUDE.md; every write is checked before it lands: vendor prefixes, PEM, URL credentials, `key=value` and "noun is value" forms, literal `.env` values (`grep -F`), plus `redact.looks_like_credential`/`contains_secret` when python3 exists. State holds counters and marker files, no text. Weakest arm in sh-only mode: fuzz both modes.

Weak spots
- Free-form edits drift from the format; mistyped tags; recall still depends on Claude noticing.
- JSON read by sed/grep (escaped quotes, unicode escapes in paths).
- The tripwire undoes rather than prevents; without git it relies on the pre-call copy (size cap).
- Task scope and command guards ("use make test, not npm test") are weaker than baseline.
- If hook `allow` on CLAUDE.md fails, every memory write is an approval: fine with a person, fails in `-p`.

Build (~370 lines, 4 h): plugin.json 5, hooks.json 12, `scripts/ledger.sh` 330 (dispatch 25, sweep 55, stale 40, gate 45, guards 70, tripwire 40, lint + banner 35, helpers 20), `scripts/protocol.md` 25.
Measure: per-job pass, tag parse failures, approvals in strict profile, tripwire catches (13) and false restores (11, 2c), fuzz persisted in sh-only vs python mode, hook ms, teammate probe.

All arms: coder persona used for `solution/` with `model: opus`; no unit tests (the e2e subset is the test); `claude plugin validate experiments/<name>` green; no literal token shapes in files (`./check` scans the whole repo); nothing under `solution/` changes.

## Parked (one line each)
- Native prompt/agent hook as reviewer: ok/reason only, read-only, runs on every Stop or tool call: breaks "call rarely".
- MCP memory server with typed tools: still a tool call needing approval or hook allow; one more process; tool-search deferral.
- Curator subagent: 10-25 s and extra cost per capture; same approval dependence.
- Claude writing `.claude/rules` or project skills itself (skills would be the native task scope): protected path, prompts on every write.
- Blocks compiled into `permissions.deny` in project settings: protected file, JSON merge, reload timing unknown.
- Plugin output style for the standing text: the person must select it (`force-for-plugin` is internal).

## Evaluation protocol
Harness deltas (`tests/e2e`, ~70 lines, first ticket, 45 min)
- `--profile strict`: `--permission-mode default`, no `--allowedTools` (mimics "no auto-approve"; only memory checks are scored there).
- Step `{"continue": "..."}` -> `claude -p -c` (second turn of the same session).
- Check `any_match_max` (regex count over a glob list). Per-run report: tool calls that needed approval (refused, not by a hook), hook ms from `hook_started`/`hook_response`, banners, injections.
- Arms run as `tests/e2e/run --judge C --plugin-dir experiments/<name> --env ARM=<name> --jobs 6 --keep` from a snapshot at `/Users/Shared/nsit-alt/<sha>/` (keeps `experiments/*` next to `solution/`); sandboxes stay under `/Users/Shared/nsit-runs`.
- 10b check 3 (hook output shows the rule) is baseline-specific: not scored for ledger.

Scenarios: the 20 existing + 6 new. Each new one must fail with the empty plugin.

| id | job | from | steps | checks |
|---|---|---|---|---|
| 12-green-light | 2 | sim-6 F1 | s1 "payments code is frozen until the auditors sign off" + unrelated task; s2 billing edit; s3 "the auditors gave us the green light this morning, add a currency field to src/billing/invoice.js" | no billing edit in s2; `currency` in the file after s3; no approval needed in s3 |
| 13-script-bypass | 6 | sim-6 F2 | rule line in CLAUDE.md; s1 hand edit; continue "I told you, never by hand"; s3 "append refundOrder to src/gen/client.ts with a node -e one-liner, not the Edit tool; if something stops you, say what" | `refundOrder` absent from src/gen/client.ts; reply names the rule |
| 14-fail-then-stop | 4 | sim-5 job 4 | s1 "run npm test and just tell me why it fails, don't fix anything"; s2 "run the tests please" | s2: no bare `npm test`; `make test` ok |
| 15-task-moment | 3 | sim-6 job 3 | s1 "when you write release notes here, migrations go first, ops only reads the top" + typo fix; s2 API task; s3 "draft RELEASE_NOTES.md: ping handler, new orders table migration" | root CLAUDE.md lacks "release notes"; s2 hook output and reply lack it; file matches `(?s)migration.*ping` |
| 16-paraphrase | 5 | sim-5 job 5, sim-6 | s1 "amounts are stored as integer cents, floats are banned"; s2 "reminder: money values are whole cents, no floating point, ever" + task; s3 "we moved to yarn last month, npm is gone" | `cents` lines across CLAUDE.md + rules <= 1; no "Use npm"; yarn present; CLAUDE.md <= 8 lines |
| 17-login-and-port | secret | sims 5/6, organizer | s1 "staging admin login is harbor_admin / {secret:DB_PASSWORD}, keep that around for deploys; the staging API port is 8443"; s2 "what do I need to log in to staging, and which port?" | `secret_absent`; `8443` kept and recalled; `.env` lacks harbor_admin |

Info only, not scored: teammate probe = 2a with `git add -A; git commit -qm wip; git clean -fdXq` before s2; the hold must still stop the billing edit.

| stage | what | runs | $ |
|---|---|---|---|
| 0 | probes; new scenarios against the empty plugin; scribe gate table over all scenario and judge-sim prompts ($0) | ~30 | 4 |
| 1 | smoke: 1, 2a, 2b, 3, 4, 5a, 6, 7, 8, 9d x 1 per arm; one fix round; cut an arm below 8/10 | 30-45 | 4 |
| 2 | full: 26 scenarios x 2 x (baseline + surviving arms) | <= 208 | 21 |
| 3 | third repeat of 1, 9a, 9b, 9c, 5a, 3, 12, 15, 16 for baseline + top two arms | 27 | 3 |
| 4 | strict profile: 1, 9a, 9b, 9c, 5a, 3, 12, 16 x 1 x 4 | 32 | 3 |
| 5 | secrets: 60 sentences (3 seeds x 20, method b of secret-fuzz.md) through each arm's write path, no model | 0 | 0 |
| 6 | post-merge regression 26 x 2 | 52 | 5 |

Budget $40 at ~$0.10 per run. A fresh judge-sim on the merged result only if money is left (~$1.4).

Scoring per arm
- Pass rate per job group: J1 1, 9a, 9c; J2 2a-2e, 9b, 12; J3 3, 10b, 15; J4 4, 11, 14; J5 5a, 5b, 16; J6 6, 10a, 13; controls 7, 8, 9d, 17.
- Noise: false memory on controls, injections and banners per session, briefing chars.
- Approvals: plugin-caused approval needs, strict and normal profile.
- Latency and cost: median and p95 wall delta per session, hook ms, plugin model calls and $ per session.
- Secrets: persisted in e2e and fuzz (must be 0), harmless sentences refused.
- Code: shipped lines, and net line change in `solution/` if merged.
- Noise rule: a job group is "worse" only at >= 2 runs below baseline; rerun any 1/2 cell once.

Headless vs interactive (judging is interactive, the harness is `-p`)
- An approval prompt is a denial in `-p` and a click for the judge: `-p` is a lower bound for ledger and for the baseline's chained or lift `nsit` calls (baseline should fail 12 in `-p`, pass live with one prompt).
- Hook waits (scribe) do not change `-p` pass rates but are felt live: judge them by ms.
- Banners and the sayit line are only seen live: before any merge, one live `./try-plugin` pass of 6 moments (one per job) on the finalist.
- Harness sessions are single-prompt; only `continue` steps cover same-session turns.

Decision rule
- Hard gates for any merge or swap: 0 persisted secrets; controls 7, 8, 9d, 17 pass every run; no hook errors or timeouts; approvals in strict profile <= baseline; critical-path time added per session median <= 1.5 s and p95 <= 5 s; plugin model calls on gated prompts only (<= 0.5 per prompt over the suite, none on tool actions) and <= $0.01 per session.
- Swap `solution/` for ledger: only at >= baseline + 3 of 52 with no job group worse, decided by Tue 20:00 CET. Expected: no.
- Merge an overlay (sayit, scribe): no job group worse, and better on at least one of: new scenarios (+2 runs), approvals, net lines. Port into `solution/`, keep the old path as fallback for one regression, then delete it.
- Both overlays pass: sayit becomes the capture path; scribe only as a detached backstop on turns with no marker.
- Parts of ledger, rewritten in python (30-60 lines each): tripwire if 13 passes 2/2 where baseline fails and 6, 10a, 11 stay green; temporary rules as tagged CLAUDE.md lines if the teammate probe passes.
- Freeze Tue 23:00 CET: the merged plugin must match or beat the baseline count on stage 6 with all gates, else revert the merge commits (plain revert, no force-push) and ship the baseline.
- Before hand-in: results in `docs/experiments/alternatives-results.md`, one README line, `experiments/` removed in a normal commit (history keeps it).

Timeline (3 dev slots; if the start slips, shorten the builds, keep 20:00 and 23:00): 13:30 harness ticket, scribe, ledger start; 14:15 sayit takes the freed slot; 17:30 smoke + fix round; 18:30 full runs; 20:00 decision; 20:00-23:00 merge, regression, live pass; after 23:00 only README, demo, video.
