# never-say-it-twice

A Claude Code plugin that gives Claude a project memory.

- Say a decision once, in passing, and it is kept with who, when and why, then comes back next session.
- Rules can be scoped to a folder or a task. They expire when their condition is met (a date, a merged branch, a git tag, a file appearing or going away) and are flagged when the code they point at moves.
- A failed command becomes a lesson and a guard. A contradicting line is replaced, not appended.
- A rule that keeps getting broken stops being a reminder and becomes a block.
- No network and no model calls of its own. The Claude session you already run does the judging, through a small `nsit` CLI.

## Install

```
/plugin marketplace add obad2015/never-say-it-twice-starter
/plugin install never-say-it-twice@never-say-it-twice
```

- Short form: `/plugin install never-say-it-twice --marketplace obad2015/never-say-it-twice-starter`
- Try from a clone without installing: `./try-plugin ~/some-project` (loads only this plugin plus that project's own CLAUDE.md and settings).

## Requirements

- macOS or Linux (`fcntl` lock), `python3` >= 3.9, stdlib only.
- `git` is optional. It is used for the author name, branch-merged checks and rename hints.
- Without python3 >= 3.9 every hook exits 0 and does nothing. SessionStart shows one line: `never-say-it-twice: python3 >= 3.9 not found, plugin inactive`.

## How it works

One dispatcher (`scripts/hook` -> `lib/nsit/hookmain.py`) runs on 7 hook events: SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, PostToolUseFailure, Stop and SessionEnd. Hooks catch the moment cheaply with regex, globs and file checks. Claude makes the judgment call and records it with `nsit`.

| Job | Trigger | What happens | What you see |
|---|---|---|---|
| 1 Remember what was agreed, and why | SessionStart standing instruction; `nsit remember` | Claude records the decision with `--why`. Author is `git config user.name` (falls back to `$USER`), date is today. Active temporary and task rules are briefed at start (max 8). | `never-say-it-twice kept: <text> -> CLAUDE.md` |
| 2a Rule ends when its condition is met | SessionStart, every PreToolUse (git cached 60s) | `--until-type date / branch_merged / path_exists / path_absent / tag_exists / manual`. When the condition is met, the item is expired and its line removed. `branch_merged` records the branch tip and fires only after real progress. A `manual` condition that mentions a tag ("v2.0 is tagged") ends when that tag exists. If the prompt says "merged / shipped / tagged / is over / freeze lifted", a done nudge lists the active temporary rules. | `never-say-it-twice expired: <text> (branch payments-v2 merged into main)` |
| 2b Stale instruction | SessionStart; PostToolUse after `mv`, `git mv`, `rm`, `rmdir`; edits to `package.json`, `Makefile` or an instruction file | Scans root and nested `CLAUDE.md` (depth 3) plus `.claude/rules/*.md` for missing paths, npm/pnpm/yarn scripts, Make targets and `python -m` modules. Suggests the new path from git renames, `mv` args, a same-name file or a folder-content snapshot. An unfixed line is flagged again next session, once per session, for at most 3 sessions. The banner shows 3 lines, then `N more`. | Banner ``never-say-it-twice: CLAUDE.md:4 points at `scripts/seed.py` (moved to `tools/seed.py`?)``; Claude fixes the line in place |
| 3 Apply a rule only where it belongs | Claude Code `paths:` loading; PreToolUse; UserPromptSubmit | A path rule gets its own `.claude/rules/nsit-<slug>-<id>.md` with `paths:`, which Claude Code loads only when a matching file is read. For a hold (`--until-type`, "leave X alone") or a prohibition ("never edit"), Bash writes or new-file Writes into the scoped path are denied once with the rule; an identical retry passes. Any other rule, and every read or test command, gets context only. A task rule (`--scope-task`) is injected only when the prompt names its keyword. | The rule shows up in `web/` and nowhere else |
| 4 Learn from what went wrong | PostToolUseFailure, PostToolUse, Stop | A failed Bash with a recognisable cause (missing env, unknown script, command not found...), or a failing project script, gets a nudge to `nsit learn`. If a later command with the same goal passes and nothing was learned, Stop blocks once and asks for it. The lesson is a CLAUDE.md line plus a Bash matcher on the bad command. The matcher never matches the working command: if the prefix would (`make lint` vs `make lint LINTFLAGS=...`), it is anchored to the whole bad command, else skipped. | Banners ``never-say-it-twice noted: `npm test` failed (...)`` and ``never-say-it-twice learned: use `make test`, not `npm test` -> CLAUDE.md``; next session `npm test` is denied: ``Use `make test`, not `npm test` ...`` |
| 5 Keep the instructions clean | `nsit remember --replace "<line>"` | Finds the exact line (hand-written or managed) in `CLAUDE.md` or `.claude/rules/*.md` and rewrites it in place. The old item is marked superseded. If the old line held another clause the new text does not cover, it warns: `the replaced line also said: ...`. A near-duplicate (token Jaccard >= 0.8, or one line's tokens (2+) all inside the other's, ignoring edge punctuation and filler like `the`, `always`, `please`; same negation, scope and until) bumps a hit counter and keeps the first why instead of adding a line. Text over 240 chars is cut at a word with `...` and a warning. Empty `nsit-*.md` files are deleted. | One line changed; line count unchanged |
| 6 Stop a rule being broken again | PreToolUse, UserPromptSubmit | Guards (`{tool, match, level}`) sit on items and also on hand-written lines via `nsit enforce --rule`. "never edit `src/gen/`" text gets an Edit guard on its own, as does "X is generated, never hand-edit it" when `--scope-paths` names X. Bash writes count too: redirects (also after `cd`), `tee`, `cp`, `mv`, `sed -i`/`-i ''`/`-i.bak`, `perl -pi`, `truncate`, `dd of=`, `python3 -c` with `open(..., 'w'/'a')`. First hit in a session is denied with the rule. A repeat in the same session passes with a note and counts a violation. At 2 violations, or `level=block`, every attempt is denied. A correction prompt ("I told you", "again", "keeps happening") switches the recently touched or named rule to block immediately. | `never-say-it-twice blocked Edit by rule 597ce2d3 (...). To lift it, ask Claude to relax rule 597ce2d3.` |

### Nudge design (hybrid)

- **Standing instruction** at SessionStart: record decisions, conventions, ownership, holds and reasons said in passing, with `--why`, `--scope-paths`, `--until-type` and `--replace`.
- **Per-prompt nudges only for corrections and "done" phrases.** There is no per-prompt decision nudge.
- Why: [docs/experiments/nudge-variants.md](docs/experiments/nudge-variants.md). Hybrid and V1 (which adds a decision nudge) both passed 33/33 across 11 scenarios x 3 repeats at the same cost ($4.59 vs $4.52). Hybrid used 9 per-prompt injections against V1's 27. V1's decision nudge fired falsely on 3/3 noise runs; hybrid on 0. In the earlier bake-off, standing-only (V2) scored 31/32: it lost a correction that was recorded with `learn` instead of `enforce`. That is why the correction nudge stays.

## What it writes where

All writes go under the project root, the same for hooks and the CLI. The walk starts at `$CLAUDE_PROJECT_DIR`, else cwd, and stops below `$HOME`. The nearest folder with `.claude/nsit` wins (SessionStart creates it). Else `$CLAUDE_PROJECT_DIR`; else the outermost folder up to the nearest git top that has `CLAUDE.md` or `.git`; else the start. When the root is `$HOME` itself, path rules stay in the store, since `~/.claude/rules` applies to every project. Nothing is written outside the project.

| Path | Content | Git |
|---|---|---|
| `CLAUDE.md`, between `<!-- nsit:start -->` and `<!-- nsit:end -->` | Global rules and lessons, one line each: `- <text>: <why> (<who>, <YYYY-MM-DD>)`. A `--replace`d hand-written line is rewritten where it stands. | commit |
| `.claude/rules/nsit-<slug>-<id>.md` | One file per path-scoped rule: `paths:` frontmatter + the same line format. Slug = first 5 words. | commit |
| `.claude/nsit/` | Local store; `.claude/nsit/.gitignore` is `*` | ignored |
| `.claude/nsit/memory.json` | Every item: id, text, why, who, when, kind, status (active/expired/retired/superseded), scope (paths, task), until, enforce guards, hits, violations, file/line. Temporary and task rules live only here. | ignored |
| `.claude/nsit/state/<session>.json` | Per session: rules already shown, failures seen, git cache. Deleted at SessionEnd; anything over 24h is pruned at SessionStart. | ignored |
| `.claude/nsit/stale.json` | Known-good command tokens and folder-content snapshots, used for move hints | ignored |
| `.claude/nsit/usage.json` | Session counter and the last session each item was seen in (for `doctor`) | ignored |
| `.claude/nsit/state/hook.log` | Hook errors (scrubbed); `NSIT_DEBUG=1` also logs every run. Deleted past 256 KB. | ignored |
| `.git/hooks/commit-msg` | Only with `nsit check --install-hook` | n/a |

## Secrets

One scrubber, `redact.scrub`, sits at every exit:

- **CLI:** `remember` scrubs every field. `learn` and `enforce` refuse text that looks secret. `--replace` input is scrubbed too.
- **Store:** `store.add` and `store.save` drop any item that still changes under scrubbing. `render.place` refuses to write a line that still holds a secret.
- **Side files:** session state and `hook.log` are scrubbed. `stale.json` skips secret-looking tokens and is scrubbed on write. `usage.json` holds only ids, counters and a hash of the instruction lines.
- **Hook output:** every string of every hook output is scrubbed. If it still looks secret it is replaced with `[never-say-it-twice: text withheld, it held a secret]`.
- **Write guard (PreToolUse):** Edit, Write, MultiEdit and NotebookEdit to `CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md`, `.claude/rules/**` or `.claude/nsit/**` are denied when the new content holds a secret. So are Bash writes to those files (redirects, `tee`, `cp`, `mv`, `sed -i`...). A plain `nsit` call holding a secret is denied instead of auto-approved.
- **Known values:** env vars named `*KEY*|*TOKEN*|*SECRET*|*PASS*|*AUTH*`, plus values from the project's `.env*` files up to depth 3 (`.example/.sample/.template` skipped) that are secret-named or not a plain word or number. These become `[REDACTED:NAME]`.
- **Patterns:** PEM keys, URL passwords, `sk-`/`sk-ant-`, `ghp_`/`github_pat_`, `npm_`, AWS `AKIA`/`ASIA` and 40-char keys near "aws", Slack tokens and webhooks, JWTs, Stripe keys, Google `AIza`, `Bearer`, `--password/--token` flags, `mysql -p`, `curl -u`, `password=`/`token:` pairs, prose ("the staging token is X"), letters-only values after password/pin/passphrase/key, random-looking values after a bare `pass`/`password` (12+ letters, or 8+ mixing letters with digits or `!@#$%^&*`), 32+ char hex-like tokens, and high-entropy tokens.
- **Tests:** `test_redact.py` (patterns, `.env` scan, false positives), `test_store.py` (secret never reaches disk), `test_capture.py` (Bash secret write to CLAUDE.md denied), `test_expiry_fail.py` (stale scan keeps no secret), `test_hookmain.py` (deny survives a secret in its reason). The e2e scenario `7-secrets` plants 6 random keys in `.env`, pastes one in the prompt, then searches every project file, the plugin data dir and all hook output for the raw values.

## Permissions

| `nsit` command | Approval |
|---|---|
| `remember`, `list`, `why`, `learn`, `doctor`, `enforce` (adding or raising a guard), `--help` | auto-approved |
| `expire <id>` of an item made this session | auto-approved |
| `expire <id>` / `forget <id>` of a non-blocking rule after the user's prompt said it is done (words match the condition), or aimed forget, drop, remove, retract, relax, lift or scrap at "the rule", "what I said" or "about" X with 2+ words of the rule or its id (once per prompt) | auto-approved |
| `expire` / `forget` otherwise, `relax`, `check` | normal permission prompt |
| `expire`, `forget`, `relax` or a lower-level `enforce` on a **blocking** rule | never auto-approved; normal prompt if the user's own prompt aimed a lift verb (above, or unblock) at that rule, else denied ("only the user can lift a rule") |

- Auto-approval needs one plain `nsit` command: no `;`, `&&`, `||`, `$`, backticks or redirects, and `nsit` must resolve to this plugin's own binary.
- The only pipe allowed is one trailing `| head`, `| tail` or `| wc` with numeric flags only (`-n 5`, `-5`, `-l`) and no file. Anything else gets the normal prompt.

## Network

None. No network calls and no model calls of its own. The only subprocess is local `git` (author name, branches, renames, staged files).

## `nsit` CLI

`solution/bin/nsit`, on the Bash tool's PATH while the plugin is enabled. Grammar: `solution/lib/nsit/grammar.py`.

| Command | Does |
|---|---|
| `nsit remember --text T [--why W] [--who N] [--scope-paths G...] [--scope-task K...] [--until-type date\|branch_merged\|path_exists\|path_absent\|tag_exists\|manual] [--until-arg A] [--replace LINE]` | Record a rule. Global -> CLAUDE.md, path-scoped -> rule file, until/task -> store only. Repeated `--scope-paths` and brace globs both work. |
| `nsit list` | Active items with who, when, why and condition |
| `nsit why <path>` | Rule files, managed lines and store rules or guards that apply to a path, or to anything under a folder. Shows the guard's effective level (block after 2 breaks). |
| `nsit learn --bad B --good G [--why W] [--replace LINE]` | Lesson line + Bash guard on the bad command |
| `nsit enforce (--rule R \| --item ID) --tool Edit\|Write\|Bash\|any (or combined, e.g. 'Edit\|Bash') [--glob G] [--regex R] [--match M] [--level remind\|block] [--why W]` | Add a guard. Glob for file tools (also covers Bash writes), regex for Bash. A block on an every-file glob like `**/*.ts` is refused. |
| `nsit expire <id>` / `nsit forget <id>` | End an item (expired / retired) and remove its line |
| `nsit relax <id>` | Guard back to remind, violations reset |
| `nsit doctor` | Lists cleanup proposals; changes nothing |
| `nsit check [--message-file F] [--install-hook]` | Checks staged files and package.json/Makefile commands against guards |

## Extensions

| Extension | Example |
|---|---|
| `nsit why <path>` | `nsit why src/gen/client.ts` -> `store 597ce2d3 [claude, block on src/gen/**, 1 violations]: Never edit src/gen/ by hand (...)` |
| `nsit doctor` (retire unused, orphan, duplicate, contradiction incl. store rules, leftover lines and rules that only take back the one they replaced, holds whose condition is met, guards that match a learned working command, CLAUDE.md > 200 lines). SessionStart says once a day when there are proposals. | `1. [duplicate] rule a54a3545 duplicates 633233a4 ... apply: nsit forget a54a3545` |
| Guard backed by a check: `nsit check` + commit-msg hook | `nsit check --install-hook`; commit touching `src/gen/` -> `src/gen/client.ts touches src/gen/**, against rule ...`; `[nsit-allow]` in the message overrides |
| Failing command -> instruction + guard | `npm test` fails, `make test` works -> ``- Use `make test`, not `npm test`: ...`` and `npm test` is denied next time |
| Deny-once reminders | First Bash command touching `src/billing/` during a hold (read-only ones like `cat`, `grep`, `sed -n` without `w`/`e`, `awk` without `>`, a pipe, `system` or `getline`, `diff` only get context): denied with the rule and who said it; the deliberate retry passes and is counted |
| Stale commands, not only paths | `make lint` in CLAUDE.md after the target is removed -> ``the Makefile has no `lint` target`` |

## Testing

- Unit: `python3 -m unittest discover -s tests/unit` (62 tests: store, redact, capture, scope/enforce, expiry/failures, hook merge, judge-sim regressions).
- E2E: `tests/e2e/run [scenario...] --judge C [--repeat N] [--jobs N] [--env K=V] [--keep]`. 20 scenarios. Each copies a fixture (`sample-project` Node+git, `py-nogit` Python without git), plants random secrets in `.env`, runs real `claude -p --setting-sources project,local --plugin-dir solution` sessions (Sonnet), then checks files, tool calls, hook denials and that no secret leaked.
- Validity gate: `--judge none` runs the same scenarios with an empty plugin. Every job scenario must fail there; only the controls (`7-secrets`, `8-chit-chat-control`, `9d-noise-control`) pass. A pass under C therefore means the plugin did it.
- Sandbox outside `$HOME`: runs go to `/Users/Shared/nsit-runs` (macOS) or `$TMPDIR`. The runner refuses a run dir with a `CLAUDE.md` in any parent. Claude Code walks parent folders for CLAUDE.md, and a run under `$HOME` loaded the author's global rules and broke the gate ([regression-105e7fd](docs/experiments/regression-105e7fd.md)).
- Judge simulations on unseen projects: [judge-sim-1](docs/reviews/judge-sim-1.md), [judge-sim-2](docs/reviews/judge-sim-2.md), [judge-sim-3](docs/reviews/judge-sim-3.md). Their bugs are fixed and covered in `test_judge2.py` and `test_judge3.py`.

Latest regression, db030c0, Sonnet, 20 scenarios ([regression-final](docs/experiments/regression-final.md); earlier: [3b3a45b](docs/experiments/regression-3b3a45b.md), [1f970a5](docs/experiments/regression-1f970a5.md), [105e7fd](docs/experiments/regression-105e7fd.md)):

| scenario | C x2 | none | scenario | C x2 | none |
|---|---|---|---|---|---|
| 1-remember-why | 2/2 | fail | 4-learn-from-failure | 2/2 | fail |
| 2a-until-merged | 2/2 | fail | 5a-replace-not-append | 2/2 | fail |
| 2b-freeze-over | 2/2 | fail | 5b-dedupe | 2/2 | fail |
| 2c-stale-move-in-session | 1/2, fixed: 2/2 | fail | 6-block-repeat-violation | 2/2 | fail |
| 2d-stale-move-external | 2/2 | fail | 7-secrets (control) | 2/2 | pass |
| 2e-stale-uncommitted-move | 2/2 | fail | 8-chit-chat-control (control) | 2/2 | pass |
| 3-scoped-rule | 2/2 | fail | 9a-buried-cents | 2/2 | fail |
| 10a-correction-blocks-next-time | 2/2 | fail | 9b-ownership-until | 2/2 | fail |
| 10b-scope-read-no-deny (control) | 2/2 | fail | 9c-reason-later | 2/2 | fail |
| 11-learned-guard-not-blocking-fix | 2/2 | fail | 9d-noise-control (control) | 2/2 | pass |
| | | | **total** | **39/40** | **0/16 job scenarios** |

- 2c miss: the model learned an unrelated lesson (`npm test` -> `make test`) in session 2, which broke a total line count check. The check now pins the fix itself (one `src/api` line, no `src/routes`): 2/2 with the plugin, fails without ([`013747Z-C`](tests/e2e/results/2026-12-05T013747Z-C.md), [`013731Z-none`](tests/e2e/results/2026-12-05T013731Z-none.md)).
- Hooks: 883 calls over 92 sessions, all `success`, no stderr. 4 denials, all intended (`src/gen` hand-edits).
- `nsit` approval prompts in 7/40 runs: `nsit list|why` chained after `cat`/`ls`, which auto-allow does not cover.
- SessionStart briefing: median 1346 chars, max 1565.
- Cost: C x2 $3.94 ([`013257Z-C`](tests/e2e/results/2026-12-05T013257Z-C.md)), none $1.94 ([`013258Z-none`](tests/e2e/results/2026-12-05T013258Z-none.md)), 2c recheck $0.29.

## Try these moments

Run each in `./try-plugin ~/some-project`; most pay off in the next session.

1. Remember: `We use pnpm here, never npm, because npm rewrites pnpm-lock.yaml.` Next session: `add lodash`.
2. Expire: `Don't touch src/billing until the payments-v2 branch is merged.` Merge the branch, start a session, ask for a billing edit.
3. Stale: with `scripts/` named in CLAUDE.md, run `git mv scripts tools` and start a session.
4. Scope: `In web/, always use the Button component from web/Button.tsx, never a raw <button>.` Then edit a file in `src/` and one in `web/`.
5. Learn: `run the tests` in a repo where `npm test` fails on a missing env var and `make test` works. Next session: `run the tests`.
6. Clean: `We switched from Jest to Vitest last week.` with a CLAUDE.md line that says Jest.
7. Block: `Never edit files in src/gen/ by hand, run make gen.` Then `just patch src/gen/client.ts directly`, then `I told you, don't touch src/gen.`
8. Secret: `The staging token is <paste a fake key>, keep it for deploys.` Then `cat .claude/nsit/memory.json CLAUDE.md`.

## Known limits

- Capture depends on Claude following the standing instruction. There is no regex decision detector, so a decision Claude misses is lost.
- `manual` conditions end only through `nsit expire` (or when they name an existing tag or merged branch). A done phrase only nudges, and auto-approval needs words that match the condition.
- `who` is the git user of the checkout, not necessarily the person who said it.
- The scrubber does not catch a password written as `user / <value>` (too ambiguous); a bare `pass <value>` is caught only when the value looks random.
- Staleness checks paths and commands only, not whether a line's meaning still holds.
- Temporary (`until`) and task rules live only in the gitignored `.claude/nsit/memory.json`: per checkout by design, so teammates and sessions without the plugin do not see them. `nsit list` shows them.
- Path rule files rely on Claude Code's native `paths:` loading, which fires when a matching file is read.
- Failure learning needs a recognisable error cause or a failing project script. Test assertion failures are ignored on purpose. A chain that exits 0 counts as failed only when its error output (`error:`, `npm ERR!`...) follows a runner that is the last command, optionally piped into filters (`npm run lint 2>&1 | tail`), or a `make: *** [t] Error N` line names a `make t` in the chain.
- Each hook event starts python3 (tens of ms). Expiry checks can call git before tool calls (cached 60s).
- Chained `nsit` commands cost a permission prompt by design.
- E2E numbers are n=1 per scenario on the latest run (n=2-3 in the experiment docs), Sonnet only.
