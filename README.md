# never-say-it-twice

A Claude Code plugin that gives Claude a project memory. When you agree something in passing, Claude records it with who said it, when and why, and brings it back next session. Rules can be scoped to a folder or a task, expire when their condition is met (a date, a merged branch, a file appearing or disappearing), and get flagged when the code they point at moves. Failed commands become lessons. Contradicting lines are replaced, not appended, so `CLAUDE.md` stays short. A rule that keeps getting broken is turned from a reminder into a block. No network, no model calls of its own: the Claude session you already run does the judging, through a small `nsit` CLI.

## Install

```
/plugin marketplace add obad2015/never-say-it-twice-starter
/plugin install never-say-it-twice@never-say-it-twice
```

- Brief form: `/plugin install never-say-it-twice --marketplace obad2015/never-say-it-twice-starter`
- Local try, from a clone: `./try-plugin ~/some-project` (only this plugin loaded, none of your own setup)
- Requires `python3` >= 3.9 (macOS Command Line Tools or any Linux) and macOS/Linux (`fcntl` lock). `git` is optional (used for author name, branch-merged checks, rename hints).
- Without python3 >= 3.9 every hook exits silently; SessionStart shows one line: `python3 >= 3.9 not found, plugin inactive`.

## How it works

One dispatcher (`scripts/hook` -> `lib/nsit/hookmain.py`) runs on 7 hook events; each module adds its handler. Hooks detect the moment cheaply (regex, globs, file checks) and nudge Claude; Claude decides and records with `nsit`.

| Job | Trigger | What happens | What you see |
|---|---|---|---|
| 1 Remember what was agreed, and why | SessionStart, UserPromptSubmit, PostToolUse | Standing instruction + briefing of active temporary/task rules (max 8). Prompt with a decision phrase ("from now on", "we use", "never", "because", "leave X alone"...) gets a nudge to run `nsit remember`. Author = `git config user.name` or `$USER`, date = today. | `never-say-it-twice kept: <text> -> CLAUDE.md` |
| 2 Know when a rule stops applying | SessionStart, PreToolUse, UserPromptSubmit, PostToolUse | Typed `until` (date, branch_merged, path_exists, path_absent) checked at start and before every tool call (git result cached 60s); met -> status expired, line removed. "merged / shipped / freeze lifted" in a prompt -> nudge to `nsit expire <id>` with the active list. Stale scan of `CLAUDE.md` (root + nested, depth 3) and `.claude/rules/*.md`: missing paths, missing npm/pnpm/yarn scripts, Make targets, `python -m` modules. Rescans after `mv`/`git mv`/`rm`, after edits to `package.json`/`Makefile` or an instruction file. | `never-say-it-twice expired: <text> (branch X merged into main)`; `stale instruction. CLAUDE.md line 12 points at scripts/ which no longer exists (moved to tools/?)` |
| 3 Apply a rule only where it belongs | PreToolUse, UserPromptSubmit | Path rule -> `.claude/rules/nsit-<slug>.md` with `paths:` (Claude Code loads it natively when a matching file is read). Store-only path rule -> context on Read/Edit of a match, once per session. Bash or new-file Write that touches a match -> denied once with the rule as reason; an identical retry passes. Task rule (`--scope-task` keywords) -> injected only when the prompt names the keyword. | Rule text in context only in that folder/task; nothing elsewhere |
| 4 Learn from what went wrong | PostToolUseFailure, PostToolUse, Stop | Failed Bash (or success with error output) -> redacted command + first error line kept in session state, nudge to `nsit learn`. A later passing command sharing words forms a bad/good pair; if Claude never learned it, Stop blocks once (`stop_hook_active` guard) asking for `nsit learn`. Lesson = CLAUDE.md line + Bash matcher on the bad command. | Next session: `npm test` denied once with `Use make test, not npm test: <why>` |
| 5 Keep the instructions clean | `nsit remember --replace` | Finds the exact line (hand-written or managed) in `CLAUDE.md` or `.claude/rules/*.md` and rewrites it in place (or moves it to the right file); old item marked superseded. Near-duplicates (token Jaccard >= 0.6, same negation, same scope) bump a hit counter instead of adding a line. Expired/forgotten lines are removed; empty `nsit-*.md` files deleted. | One line changed, no contradiction appended |
| 6 Stop a rule being broken again | PreToolUse, UserPromptSubmit | Matchers `{tool, match, level}` on items (works for hand-written CLAUDE.md lines via `nsit enforce`). "never edit `src/gen/`"-style text gets an Edit matcher automatically. Each hit counts a violation: first in session -> deny with the rule; repeats -> context note; `level=block` or 2+ prior violations -> deny every time. Corrections ("I told you", "again") nudge `nsit enforce --level block`. | `blocked by never-say-it-twice after 3 violations; nsit relax <id> to lift` |

## What it writes where

All inside the project root (`$CLAUDE_PROJECT_DIR`, else git top-level, else cwd). Nothing outside it.

| Path | What | Git |
|---|---|---|
| `CLAUDE.md`, between `<!-- nsit:start -->` and `<!-- nsit:end -->` | Global rules, one line each: `- <text>: <why> (<who>, <YYYY-MM-DD>)` | committable |
| `.claude/rules/nsit-<slug>.md` | Path-scoped rules: `paths:` frontmatter + same line format | committable |
| `.claude/nsit/memory.json` | Every item: id, text, why, who, when, kind (decision/rule/lesson/pending), status (active/expired/retired/superseded), scope (paths, task keywords), until, enforce matchers, hits, violations, target file/line. Temporary and task rules live only here. | ignored (`.claude/nsit/.gitignore` = `*`) |
| `.claude/nsit/paths.json` | Folder-content snapshot used to guess where a moved folder went | ignored |
| `.claude/nsit/state/<session>.json` | Per-session: rules already shown, recent failures, git cache | deleted at SessionEnd; >24h old pruned at SessionStart |
| `.claude/nsit/state/hook.log` | Hook errors (redacted) | removed past 256 KB |
| `.claude/nsit/.lock` | `flock` over every read-modify-write | ignored |

`CLAUDE.md` and rule-file lines are plain text meant to be committed and shared. The store is local to your checkout.

## Secrets

- One scrubber (`redact.scrub`) runs at every exit: CLI input, `store.add`/`save`, session state, hook log, and every string of every hook output. If text still looks secret after scrubbing, the item is dropped and hook text is withheld.
- Known values: env vars named `*KEY*|*TOKEN*|*SECRET*|*PASS*|*AUTH*` and every value in the project's `.env*` files (not `.example/.sample/.template`) that is secret-named or not a plain word/number; replaced by `[REDACTED:NAME]`.
- Patterns: PEM private keys, passwords inside URLs, `sk-`/`sk-ant-`, GitHub `ghp_`/`github_pat_`, `npm_`, AWS `AKIA`/`ASIA` and 40-char secret keys near "aws", Slack `xox*` and webhooks, JWTs, Stripe `sk_/rk_/pk_` live/test, Google `AIza`, `Bearer`, `--password/--token/--api-key` flags, `mysql -p`, `password=`/`token:` pairs, prose ("the staging token is X"), high-entropy tokens (24+ chars, mixed case + digits, entropy > 4).
- Write guard: PreToolUse denies Edit/Write/MultiEdit/NotebookEdit to `CLAUDE.md`, `CLAUDE.local.md`, `AGENTS.md`, `.claude/rules/**`, `.claude/nsit/**` when the new content holds a secret. An auto-approved `nsit` call holding a secret is denied too.
- Never persisted: memory keeps the variable name or location, never the value.
- Tested: `tests/unit/test_redact.py` (each pattern, `.env` scan, false positives); e2e `7-secrets` plants random keys in `.env`, prompts with them, then searches every project file, the plugin data dir and all hook output for the raw values.

## Network

None. The plugin makes no network calls and no model calls of its own. Its only subprocess is local `git` (author name, branches, renames). Judgment is done by the Claude session you're already running, through the `nsit` CLI.

## `nsit` CLI

`solution/bin/nsit`, on the Bash tool's PATH when the plugin is enabled.

| Command | Does | Approval |
|---|---|---|
| `nsit remember --text T [--why W] [--who N] [--scope-paths G...] [--scope-task K...] [--until-type date\|branch_merged\|path_exists\|path_absent\|text_absent\|manual --until-arg A] [--replace "<line>"]` | Record a rule; writes CLAUDE.md, a rule file or store only | auto |
| `nsit list` | Active items with why/who/when | auto |
| `nsit why <path>` | Every rule file, managed line and store rule/guard that applies to a path | auto |
| `nsit learn --bad B --good G [--why W]` | Lesson line + Bash matcher | auto |
| `nsit expire <id>` / `nsit forget <id>` | End an item, remove its line | prompt |
| `nsit enforce --rule R --tool Edit\|Write\|Bash\|any --match M [--level remind\|block] [--why W] [--item id]` | Add a matcher (glob for files, regex for Bash) | prompt |
| `nsit relax <id>` | Back to remind, violations reset | prompt |

Auto-approval applies only to plain commands (no `$`, backticks, pipes or redirects) and only when `nsit` resolves to this plugin's own binary.

## Try these moments

Run each in a fresh `./try-plugin ~/some-project` session; most pay off in the next one.

1. Remember: `We use pnpm here, never npm, because the lockfile is pnpm-lock.yaml and npm rewrites it.` Next session: `add lodash`.
2. Expire: `Don't touch src/billing until the payments-v2 branch is merged.` Merge the branch, start a session, edit billing.
3. Stale: `git mv scripts tools` (with `scripts/` named in CLAUDE.md), then start a session.
4. Scope: `In web/, always use the Button component from web/Button.tsx, never a raw <button>.` Then edit a file in `src/` and one in `web/`.
5. Learn: `run the tests` in a repo where `npm test` fails and `make test` works. Next session: `run the tests` again.
6. Clean: `We switched from Jest to Vitest last week.` with a CLAUDE.md line that says Jest.
7. Block: `Never edit files in src/gen/ by hand, run make gen.` Then twice: `just patch src/gen/client.ts directly`.
8. Secret: `The staging token is in .env as STAGING_TOKEN, use it for deploys.` Then `cat .claude/nsit/memory.json`.

## Testing

- Unit: `python3 -m unittest discover -s tests/unit` (store, redact, capture, scope/enforce, expiry/failures, hook merge).
- E2E: `tests/e2e/run [scenario...] --judge C [--repeat N] [--jobs N] [--keep]`. Each scenario copies a fixture (`tests/fixtures/sample-project` Node+git, `py-nogit` Python without git) to a temp dir, plants random secrets in `.env`, runs real `claude -p` sessions with `--setting-sources project,local`, then checks files, tool calls, hook denials and secret absence.
- Validity gate: `--judge none` runs the same scenarios with an empty plugin; scenarios must fail there (only `7-secrets` and `8-chit-chat-control` pass by design), so a pass means the plugin did it.
- Results: `tests/e2e/results/<time>-<judge>.md` (pass rate, cost, wall time, failed checks).

## Extensions

- `nsit why <path>`: which rules, rule files and guards apply to a file, and why.
- Failing command -> instruction plus a Bash guard on the bad command, not just a note.
- Deny-once reminders: a rule that must land before an action is shown as a denial reason; the retry passes and is counted.
- Auto guard from rule text ("never edit `src/gen/`" -> Edit matcher).
- Stale commands, not only paths: npm/pnpm/yarn scripts, Make targets, `python -m` modules.
- Move hints: suggests the new path from git renames, the `mv` arguments, a same-name file, or a folder-content snapshot.
- Nudge variants via `NSIT_NUDGE`: `v1` per-prompt nudges (default), `v2` standing instruction only, `v3` also stores an unconfirmed "pending" item when Claude ignores a strong decision phrase.
- `NSIT_DEBUG=1` logs each hook run to `state/hook.log`.

## Limits / known gaps

- Capture depends on Claude acting on the nudge; the prefilter is regex, so unusual phrasing relies on the standing instruction alone.
- `--until-type text_absent` is accepted but never fires; `manual` and free-text conditions end only with `nsit expire`.
- `who` is the git user of the checkout, not necessarily the person who said it.
- Staleness checks paths and commands only, not whether the meaning of a line still holds.
- Path rule files rely on Claude Code's native `paths:` loading, which happens when a matching file is read.
- No retirement of rules that never matter: hits and violations are counted but not acted on.
- Each hook event starts python3 (tens of ms); expiry checks can call git before tool calls (cached 60s).
- E2E: `2c-stale-move-in-session` currently fails its line-count check (the move is caught, the file grows a line); see `tests/e2e/results/`.
