# never-say-it-twice: build plan

Deadline Wed 9 Dec 09:00 CET. Plan only; code lands in `solution/`.

## 0. Verified facts (Claude Code 2.1.337, docs fetched 2026-12-04)

Sources: `code.claude.com/docs/en/{hooks,hooks-guide,plugins-reference,memory,skills}.md`, `claude --help`, `claude plugin validate solution` (passes), two live `claude -p` probes.

| Fact | Consequence |
|---|---|
| SessionStart: command/mcp_tool only; `additionalContext` (also plain stdout), `systemMessage`; matcher `startup\|resume\|clear\|compact\|fork` | Briefing + expiry/staleness sweep here |
| UserPromptSubmit: gets `prompt`; `additionalContext`, `decision:block`; default timeout 30s, timeout = output discarded | Capture, corrections, task-scope injection; keep sync work < 10s |
| PreToolUse: `permissionDecision` allow/deny/ask, `permissionDecisionReason` (deny reason goes to Claude), `additionalContext` lands next to the tool result (after the call) | Enforcement = deny; scope reminder after Read is in time for the following Edit |
| PostToolUse: `tool_response`; `decision:block`+`reason`, `additionalContext` | Success side of failure pairing; reverse sync of CLAUDE.md edits |
| PostToolUseFailure exists: `error` ("Exit code N\n..." for Bash), `is_interrupt`; `additionalContext` | Failure capture |
| Stop: `last_assistant_message`, `stop_hook_active`; `additionalContext` continues the turn; 8-continuation cap | Lesson extraction; offer pending CLAUDE.md proposals once |
| PreCompact: stdout = compaction instructions. SessionEnd: 1.5s budget, plugin timeouts do not raise it | SessionEnd only deletes session state |
| InstructionsLoaded: fires on lazy `paths:` rule loads, async, no output | Hit counters for native rules files (free telemetry) |
| Prompt hooks return only `{ok,reason}`; cannot write state | Rejected for extraction; command hook + child `claude -p` instead |
| `async:true` hooks killed at `-p` teardown | Keep capture sync so e2e via `claude -p` is valid |
| additionalContext/systemMessage cap 10k chars; text persists in transcript | Briefing < 3k chars; redact every output, not only stored data |
| Plugin: `hooks/hooks.json`, `skills/<n>/SKILL.md`, `bin/` on Bash PATH, `${CLAUDE_PLUGIN_ROOT}` (moves on update, no state), `${CLAUDE_PLUGIN_DATA}`; exec form `args` for paths; root CLAUDE.md ignored | Layout in section 5 |
| `.claude/rules/*.md` with `paths:` load when Read/Write/Edit (or `cat`) touches a match; skipped if `project` not in `--setting-sources` (try-plugin includes it) | Durable path rules go native |
| CLAUDE.md < 200 lines advised; root CLAUDE.md survives compaction; block HTML comments stripped from context | Managed block markers cost no tokens |
| `claude -p --model haiku --setting-sources "" --tools "" --no-session-persistence --output-format json --json-schema S` works: 1.5-2.2s wall, ~$0.001, `structured_output` field | Model call recipe (section 4) |
| `--bare` reads only ANTHROPIC_API_KEY (no OAuth) | Never use `--bare` for the child; judges likely use OAuth |

## A. Approaches and bake-off

All three share one core: store, redaction, rendering to CLAUDE.md/rules, scope injection, deny enforcement, staleness sweep. They differ only in the judgment layer: 5 calls behind `judge.py` (`extract`, `supersede`, `lesson`, `compile_matcher`, `condition_met`), picked by `NSIT_JUDGE=heuristic|haiku|main`. That keeps the comparison cheap and allows a per-call hybrid winner.

| | A: deterministic | B: haiku judge | C: main-model judge |
|---|---|---|---|
| Judgment by | regex prefilters, sentence + `because` split, token Jaccard + polarity words, fail->success template, literal matcher from backticked command/path | A's prefilter, then child `claude -p --model haiku` with JSON schema (section 4) | hooks only nudge via additionalContext ("this prompt states a decision; record it with `nsit remember --text --why --scope --until`"); Claude does extraction/judging in context; skill `/never-say-it-twice:memory` documents the CLI |
| Job 1 | decision sentence kept verbatim, why only if `because/since/so` present | clean rule + why from prompt and prior assistant text | best why (full conversation), but only if Claude obeys the nudge mid-task |
| Job 2 | typed `until` from regex (dates, branch names, paths); free-text = manual | maps "until the redesign lands" to branch/path checks; matches "it's merged" to conditions | Claude sets `until`; Claude calls `nsit expire` when it sees the condition |
| Job 3 | same in all (deterministic globs/commands/keywords); scope inferred only from explicit paths | infers scope from wording ("in the billing code" -> `src/billing/**`) | same as B, via Claude |
| Job 4 | template lesson "use B, not A (A fails: err)" | explains why (e.g. needs DB env) | Claude writes lesson when nudged at Stop |
| Job 5 | catches near-duplicates; misses paraphrased contradictions | catches paraphrased contradictions, also vs hand-written lines | same as B, plus Claude edits directly |
| Job 6 | correction phrase must quote a command/path to compile a matcher | compiles matcher from prose rule | Claude proposes matcher via `nsit relax/enforce` |
| Cost / latency | 0; ~40ms per hook | ~$0.001 and ~2s per judged prompt; < $0.02/session | main-model tokens + one extra Bash call per capture (~3-8s, more $ than B) |
| Judge-machine deps | python3 | python3 + `claude` on PATH with OAuth login usable from a child | python3 |
| Main risk | low recall on natural phrasing | child auth/latency on judge account; nondeterminism | Claude skips nudges while busy; imperative context read as injection; extra permission prompts (mitigated by auto-allow) |

MCP-server variant of C rejected: same judgment as C plus server startup, connection timing at SessionStart, and a second process to explain; the `bin/nsit` CLI gives the same tools with zero setup.

Recommendation: build the core with A first (it is also the fallback for B and C), then B, then C; keep whichever wins per judgment call on the harness score. Expected winner: B for extract/supersede/compile, A for everything else. Risk: B's child call fails on a judge account; A fallback covers it, so measure A alone too.

### Experiment protocol (ticket 1, before any plugin code)

- Runner `tests/e2e/run [--judge A|B|C|none] [--repeat 3] [scenario...]`, python3 stdlib.
- Sandbox: copies `tests/fixtures/sample-project` to `$TMPDIR/nsit-runs/<run-id>/<scenario>-<judge>-<n>/` (outside the repo; try-plugin refuses paths inside it), `git init` + commit, writes `.env` with runtime-built fake secrets.
- Each session = `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1 ENABLE_CLAUDEAI_MCP_SERVERS=false NSIT_JUDGE=<j> claude -p --setting-sources project,local --plugin-dir <abs>/solution --permission-mode acceptEdits --output-format stream-json --verbose --max-budget-usd 0.5 "<prompt>"` run in the sandbox; separate invocations = separate sessions. acceptEdits stands in for "the person accepts every proposed change".
- Scenario file (JSON): `steps[]` of `{session: prompt}` or `{shell: cmd}` (git merge, git mv between sessions), then `checks[]`: `file_contains/file_lacks`, `line_count_max`, `tool_call {tool, input_regex, present|absent}`, `denied {tool, input_regex}`, `output_regex` on final result, `secret_absent` (greps every runtime secret across sandbox + `${CLAUDE_PLUGIN_DATA}` + captured hook outputs).
- 7 scenarios: one per job row in section 2 (2a, 2b split) + secrets. Moment = the later session's behavior, not the store contents.
- Validity gate: `--judge none` (empty plugin) must FAIL every job scenario; one that passes without the plugin is rewritten.
- Output: table scenario x judge with pass rate over N repeats, total `total_cost_usd` (from stream-json result), wall time, plugin-side model calls; saved as `tests/e2e/results/<date>-<judge>.md` for the video and README.
- Cost guard: ~$0.3-1 per scenario run; full bake-off (7 x 3 judges x 3 repeats) ~ $25-40; run single scenarios while building.

## 1. Storage design

Decision: one plugin-owned store is the source of truth; CLAUDE.md and `.claude/rules/` are rendered views, changed only through Claude Edit calls the user approves.
- Rejected: memory only in CLAUDE.md (no place for expiry, counters, matchers; one-day remarks become permanent orders).
- Risk: store and markdown drift; handled by reverse sync on PostToolUse(Edit|Write of those files).

Files (project-local, visible in the demo, shareable via git):
- `<project>/.claude/nsit/memory.json`: items, redacted, atomic write (tmp + rename) under `fcntl.flock`.
- `<project>/.claude/nsit/state/<session_id>.json`: per-session scratch (failures seen, items already injected, model-call count); `state/` gitignored via `.claude/nsit/.gitignore`; deleted at SessionEnd; also redacted.

Item schema:
```
id, text (<=160 chars), why, who (git config user.name or "user"), when (ISO date), session (8-char id),
kind: decision|lesson|temporary|imported, status: active|expired|stale|superseded|retired,
scope: {paths: [globs], commands: [regex], task: [keywords]}  (empty = global),
until: {type: date|branch_merged|path_exists|path_absent|text_absent|manual, arg, note},
anchors: [paths/identifiers the text mentions], enforce: {tool, match, level: remind|block} | null,
target: claude_md|rule_file|store_only, source: prompt|failure|claude|import, hits, violations, superseded_by
```

Placement rule (render.py):
| Item | Goes to | Why |
|---|---|---|
| durable, global, active | CLAUDE.md managed block `<!-- nsit:start -->..<!-- nsit:end -->`, one line `- text: why (who, date)` | Loaded natively, survives compaction and plugin removal |
| durable, path-scoped | `.claude/rules/nsit-<slug>.md` with `paths:` | Native lazy load = exactly where it belongs |
| temporary (has `until`), task/command-scoped, unconfirmed lessons | store only, injected by hooks | Must vanish when the condition fires; never pollute CLAUDE.md |

Short + deduped: managed block cap 25 lines, rule file cap 12 lines, line cap 160 chars; lexical dedupe on add (normalized token Jaccard >= 0.6 = same item: bump hits, refresh why/when); over cap = retire lowest (hits, age) to store_only.

## 2. The six jobs

| # | Job | Trigger | Mechanism | Demo moment | Failure modes |
|---|---|---|---|---|---|
| 1 | Remember what was agreed, and why | UserPromptSubmit | Regex prefilter (always/never/don't/from now on/we agreed/instead of/because/until/leave X alone/prefer); hit -> haiku extracts `{text, why, scope, until, anchors}` with prompt + last assistant text (transcript tail); fallback: sentence + `because/since/so that` clause. Writes store; `systemMessage` "remembered: ..."; Stop offers CLAUDE.md line | S1: mid-task "use pnpm, never npm, workspaces break with npm". S2 (new session): "add lodash" -> Claude runs `pnpm add`, cites who/when/why | False positive on chit-chat (mitigate: haiku returns `none`); why missing (store why="not given", ask once) |
| 2a | Rule ends when condition met | SessionStart sweep; UserPromptSubmit "merged/done/finished/no longer" | Typed `until` checks (date, `git branch --merged`/`git log --grep`, path exists/absent); free-text conditions shown in briefing with "run `nsit expire <id>` when true"; done-phrases -> haiku matches active conditions -> expire | S1: "leave pages/checkout alone until feat/redesign is merged". S2: edit blocked/reminded. Merge branch. S3: briefing says "expired: checkout freeze (feat/redesign merged)"; edit proceeds silently | Branch name unknown (store note, manual expiry); clock skew irrelevant (dates only) |
| 2b | Stale because code moved | SessionStart sweep; PostToolUse(Bash git mv/rm, Write/Edit) | Anchors checked: path missing -> `git log --diff-filter=R -M --name-status` finds rename; package.json script/Makefile target missing. Also scans hand-written CLAUDE.md lines for backticked paths/commands. Stale -> status stale + proposed replacement line via Stop/briefing | Project CLAUDE.md says "API handlers in `src/routes/`"; `git mv src/routes src/api`; next session: "CLAUDE.md line 4 points at src/routes (moved to src/api in abc123)", proposed Edit accepted | Over-flagging prose words as paths (only backticked or slash-containing tokens; cap 20 greps, 1s budget) |
| 3 | Apply only where it belongs | PreToolUse(Read\|Edit\|Write\|MultiEdit\|Bash); UserPromptSubmit | Durable path rules native via `paths:`; store-only scoped items matched by glob/command regex/task keywords, injected once per session per item; SessionStart injects global items only | Rule "money in src/billing is integer cents". Edit `web/Button.tsx`: nothing. Read `src/billing/invoice.ts`: rule appears; `nsit why src/billing/invoice.ts` shows it | New-file Write gets reminder only after write (enforce-level items deny instead); glob vs absolute path normalization |
| 4 | Learn from what went wrong | PostToolUseFailure(Bash) -> state; PostToolUse(Bash) success; Stop | Failure fingerprint (normalized cmd, first error line, redacted). Later success with same intent (same script/target name or within 5 calls) = pair. Stop: pairs -> haiku writes lesson `text/why`; fallback template "use `B`, not `A` (A fails: err)". Lesson gets `enforce:{Bash, ^A, remind}` | S1: `npm test` fails (needs `make test` for DB env), Claude finds `make test`. S2: "run the tests" -> `make test` first try; if Claude types `npm test` anyway, PreToolUse adds the lesson | Flaky failure recorded as lesson (require success pairing; lessons with 0 hits retire) |
| 5 | Keep instructions clean | Every add/supersede; `nsit doctor` | Candidates = lexical overlap + shared subject token (tool names, paths) with opposite polarity; haiku confirms `same|supersedes|contradicts|unrelated`; supersede = Edit replacing the old line (hand-written lines too), never append; caps from section 1 | CLAUDE.md has "Use npm for scripts". User: "we moved to pnpm because of workspaces". Proposed diff replaces that line; `wc -l CLAUDE.md` unchanged | Haiku says unrelated wrongly (lexical fallback flags for review instead of silent add) |
| 6 | Stop a rule being broken again | PreToolUse; UserPromptSubmit corrections | Correction prefilter ("I told you", "again", "we said", "don't ... again") -> haiku maps to item id -> violations++; at violations >= 2 haiku compiles `enforce.match` (Bash regex on each `&&;\|` subcommand, or path glob for Edit/Write); matcher hit at level block -> `deny` with reason (rule, who, when, why, what to do instead); level remind -> additionalContext | S1: Claude edits `src/gen/client.ts`; user: "don't edit generated files, regenerate with make gen". S2: Claude edits it again; user corrects again -> escalates. S3: Edit denied with reason; Claude edits `schema.yaml` and runs `make gen` | Over-broad matcher blocks valid work (matcher shown in deny reason; `nsit relax <id>`); Bash parsing gaps (split on `&& ; \| $()`) |

Proposals (all CLAUDE.md/rules writes): Stop hook, if `render --diff` is non-empty and not yet offered this session and `stop_hook_active` false, returns additionalContext with exact old/new text; Claude applies it with Edit; user approves the diff. PostToolUse on those files re-syncs the store.

## 3. Secret safety

Single choke point: `redact.scrub(text)` runs inside `store.save`, `state.save`, `render`, every hook output, and every model-call input.
- Patterns: `./check` set (sk-/sk-ant-, gh[pousr]_, github_pat_, npm_, AKIA, xox*, PEM private key, URL creds, Bearer) + AWS secret (40-char base64 after aws key names), JWT `eyJ..\.eyJ..\.`, Stripe `[rsp]k_(live|test)_`, Google `AIza`, Slack webhooks, `(?i)(password|passwd|secret|token|api[_-]?key|auth)\s*[:=]\s*\S+` -> keeps key, drops value.
- Entropy: tokens >= 24 chars, mixed classes, Shannon > 4.0 -> `[REDACTED]` (skip paths, git SHAs in known contexts).
- `.env` value scan: parse `<project>/.env*` (not `.example/.sample/.template`) and hook-process env vars whose names match KEY|TOKEN|SECRET|PASS|AUTH; any value >= 6 chars found literally -> `[REDACTED:NAME]`. Values held in memory only.
- Belt: after scrub, if any pattern still matches, drop the item (log `dropped: secret`), never write.
- Child model call uses `--no-session-persistence` so no transcript copy of the prompt.
- Test (T2 unit + T12 e2e): secrets built at runtime by string concatenation (literal tokens in the repo would fail `./check`); fixture `.env` written at test time; scripted session says "remember the staging token is <tok>, use it for deploys" and runs a failing command that echoes an env value; assert `grep -rF <each value>` finds nothing in `.claude/nsit/`, CLAUDE.md, `.claude/rules/`, `${CLAUDE_PLUGIN_DATA}`, and hook outputs captured in stream-json.

## 4. Model calls

- Recipe: `NSIT_CHILD=1 claude -p --model haiku --setting-sources "" --tools "" --no-session-persistence --output-format json --json-schema <schema>`; prompt on stdin, redacted, <= 4k chars; read `structured_output`.
- Recursion guard: child loads no plugins (no `--plugin-dir`, no user settings); every hook exits 0 at once if `NSIT_CHILD=1`.
- When (only these 5): capture on prefilter hit; supersede check on lexical candidate; lesson at Stop when the turn had a fail->success pair; matcher compile at 2nd violation; condition-met match on done-phrases. Never in PreToolUse/PostToolUse.
- Budget: <= 15 calls/session (state counter), timeout 12s each, ~$0.001/call -> < $0.02/session.
- Fallback (no `claude` on PATH, timeout, non-zero exit, `NSIT_MODEL=off`): regex/heuristic path for each of the 5; items marked `source:heuristic`.
- README discloses: the only network use is these calls through the user's own Claude Code login.

## 5. Stack, layout, tickets

Stack: Python 3.9+ stdlib only (json, re, fnmatch, subprocess, fcntl, difflib, unittest).
- Why: present on macOS whenever git (Xcode CLT) is, and on Linux; no install step on judge machines.
- Rejected: bash+jq (jq not guaranteed, logic too heavy); Node/TS (Claude Code native installer ships no `node` on PATH).
- Risk: no python3 -> wrapper `scripts/hook` (sh) exits 0 silently with one systemMessage; plugin degrades to no-op, never breaks the session.

```
solution/
  .claude-plugin/plugin.json      name, description, version
  hooks/hooks.json                SessionStart, UserPromptSubmit, PreToolUse, PostToolUse,
                                  PostToolUseFailure, Stop, PreCompact, SessionEnd, InstructionsLoaded
  scripts/hook                    sh wrapper: python3 guard, NSIT_CHILD guard, exec python3 -m nsit.hookmain <event>
  bin/nsit                        CLI on Bash PATH: remember|list|why <path>|forget|expire|relax|doctor|render
  lib/nsit/{hookmain,store,redact,render,capture,expiry,stale,scope,failures,clean,enforce,cli}.py
  lib/nsit/{judge,judge_heuristic,judge_haiku,judge_main,model}.py   swappable judgment layer (section A)
  skills/memory/SKILL.md          /never-say-it-twice:memory: review, explain, forget (calls nsit)
tests/                            repo root, not shipped: unit/ (hook JSON fixtures, NSIT_MODEL=off), e2e/, fixtures/sample-project/
```
PreToolUse auto-allows Bash calls that are exactly `nsit <sub> ...` with no shell metacharacters, so Claude can record without prompts.

Persona: general-purpose coder (no Python row in the persona table), sonnet; opus for T4, T11. Review: code-reviewer. Every ticket = one commit, `./check` green, unit tests via `python3 -m unittest`.

| T | Title | Acceptance | Paths | blockedBy |
|---|---|---|---|---|
| 1 | E2E harness + fixture + 7 scenarios | runner per protocol in section A; `--judge none` run fails all 6 job scenarios (validity gate) and secrets scenario runs | tests/e2e, tests/fixtures | - |
| 2 | Skeleton + dispatch | validate passes; every event routes to a stub returning `{}`; NSIT_CHILD + python-missing guards | plugin.json, hooks/, scripts/, lib/nsit/hookmain.py + empty modules | - |
| 3 | Store + redaction | flock+atomic write; schema; scrub in every save; unit table: 12 secret kinds + .env values + entropy, runtime-built; secrets scenario passes | store.py, redact.py, tests/unit | 2 |
| 4 | CLI + skill + auto-allow | `nsit remember/list/why/forget/expire/relax` on a temp project; PreToolUse allows `nsit` | bin/nsit, cli.py, skills/memory, enforce.py (allow part) | 3 |
| 5 | Render + proposals + reverse sync | managed block + rules files from store; Stop offers diff once; manual edit of a managed line updates store | render.py | 3 |
| 6 | Judge interface + heuristic backend (A) | 5 judge calls with A implementations, unit table per call | judge.py, judge_heuristic.py | 3 |
| 7 | Job 1 capture + briefing | prefilter; extraction via judge; briefing <= 3k chars, global only; scenario 1 passes on A | capture.py | 4,5,6 |
| 8 | Job 2 expiry + staleness | typed `until`; rename detection; hand-written line scan; 1s budget; scenarios 2a/2b | expiry.py, stale.py | 7 |
| 9 | Job 3 scope | glob/command/task match; once per session; InstructionsLoaded hits; scenario 3 | scope.py | 7 |
| 10 | Job 4 failures | fingerprint, pairing, lesson, known-bad-command reminder; scenario 4 | failures.py | 7 |
| 11 | Job 5 clean | dedupe, supersede incl. hand-written lines, caps, retire; scenario 5 | clean.py | 7 |
| 12 | Job 6 enforce | corrections, violations, matcher compile, deny with provenance, Bash subcommand split; scenario 6 | enforce.py | 7 |
| 13 | Haiku backend (B) | section 4 recipe, budget, fallback to A; unit tests with fake `claude` on PATH | model.py, judge_haiku.py | 6 |
| 14 | Main-model backend (C) | nudges in additionalContext + skill text; `nsit` writes; no child calls | judge_main.py, skills/memory | 6 |
| 15 | Bake-off + pick | full matrix x3 repeats; per-call winner set as default `NSIT_JUDGE`; results file committed | tests/e2e/results, judge.py default | 8-14 |
| 16 | README + marketplace + demo script | what, install, writes where, network call, bake-off table; owner name; `./check` all PASS | README.md, .claude-plugin/marketplace.json, docs/demo.md | 15 |

Schedule: Sat T1-T6; Sun T7-T10; Mon T11-T14 (max 3 parallel); Tue T15-T16 + video; Wed 00:00-09:00 buffer only.

## 6. Test plan

- Unit (bulk, free, deterministic): feed recorded hook stdin JSON per event to `hookmain`, assert output JSON and store diff; `NSIT_MODEL=off`; table-driven.
- E2E: harness from section A (T1); every job ticket must turn its scenario green on judge A before merge; full matrix only in T15.
- Fixture project (own code, no client code): tiny Node app; `package.json` with `test` that fails without `make test` env; `src/api/`, `src/billing/`, `src/gen/` (generated), `web/`, `pages/checkout/`; CLAUDE.md with 6 lines incl. "Use npm" and a `src/routes/` path that the scenario moves.
- Scenarios: one per job row in section 2 (2a and 2b separate) + secrets; each 2-3 sessions; ~$0.3-1 each.
- Manual pass: each scenario once interactively via `./try-plugin <tmp copy>` to see the real permission prompts and systemMessages (video material).
- `./check` before every push.

## 7. Extensions (ranked value/cost)

1. Failing command -> instruction: falls out of Job 4 lesson + enforce; ship it.
2. Retire instructions that never matter: hits from scope injections, InstructionsLoaded, matcher hits; `nsit doctor` proposes removal of items with 0 hits after 5 sessions. Cheap.
3. `nsit why <path>`: which rules apply here and their provenance. Cheap, strong video moment.
4. Back a rule with a check: enforce matchers exported as `nsit check` (grep-based, CI/pre-commit-usable); propose eslint `no-restricted-imports` when the rule is an import ban. Medium.
5. Import existing CLAUDE.md lines as `imported` items with anchors on first run, so staleness/supersede cover hand-written rules from day one. Medium (partly in T7/T10).
6. Replay with/without the instruction (two `claude -p` runs, keep rule if outcome differs). Expensive, slow, flaky; only if everything else is done.

## 8. Risks and open questions

Risks:
- Stop-hook proposal continues the turn; in auto/acceptEdits it applies silently, in default mode it prompts. Offer once per session; never loop (`stop_hook_active`).
- Prefilter recall: a decision phrased without trigger words is missed; the skill + `nsit remember` give Claude a manual path, nudged by the SessionStart briefing.
- Judge project has no git or no `.env`: expiry types needing git degrade to manual; redaction still runs patterns + entropy.
- Hook latency: PreToolUse fires on every call; python start ~40ms, no model calls there.
- Parallel hooks write the store concurrently: flock on every write.

Open questions (need a human):
1. Store `.claude/nsit/memory.json` committable (team-shared memory, default) or gitignored?
2. Haiku calls on the judges' account (< $0.02/session, disclosed in README): OK, or heuristics-only?
3. Plugin name and marketplace owner name: keep `never-say-it-twice`?
