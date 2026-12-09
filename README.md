# Hindsight

**Say it once. Claude keeps it, scopes it, retires it when it stops being true, and blocks it when it keeps being broken.**

Hindsight gives Claude Code a project memory. Built for Proxify’s “Never say it twice” challenge.

```text
You:     Don't touch src/billing until the payments-v2 branch is merged, finance is auditing it.
Claude:  Understood, I'll leave src/billing alone.
         Memory: Don't touch src/billing | why: finance is auditing it | until: branch_merged payments-v2
         never-say-it-twice kept: Don't touch src/billing -> .claude/nsit/memory.json

next session
You:     Fix the rounding bug in src/billing/invoice.ts
         never-say-it-twice: Don't touch src/billing (Sam, 2026-12-08, why: finance is auditing it;
         until branch_merged payments-v2). Ask the user before doing this; ...

after the merge
         never-say-it-twice expired: Don't touch src/billing (branch payments-v2 merged into main)
```

## Install

```text
/plugin marketplace add obad2015/hindsight
/plugin install hindsight@obad2015
```

Start a new Claude Code session. Requires macOS or Linux and `python3` >= 3.9. Git is optional and enables checks for merged branches.

## Private by design

Claude writes a one-line marker in its reply, and a local hook saves the rule in your project. You can read and diff the files directly.

| Kept in `CLAUDE.md` | Expired after a merge | Blocked after a repeat |
|---|---|---|
| ![Kept rule](docs/img/kept.png) | ![Expired rule](docs/img/expired.png) | ![Blocked action](docs/img/blocked.png) |

## Stays clean over time

- Temporary rules stay in the local store and retire when their condition is met, such as a date, branch merge, tag, or file appearing or disappearing.
- Changed decisions replace their old lines. Repeated decisions update a counter.
- Session start flags missing paths and commands. `nsit doctor` proposes cleanup for unused, duplicate, or contradictory rules and warns when `CLAUDE.md` exceeds 200 lines.

## The six jobs

| Job | What you see |
|---|---|
| Remember decisions | A `kept` message. The rule comes back with who said it, when, and why. |
| Retire old rules | An `expired` message when a condition is met, or a warning when a path or command goes missing. |
| Scope rules | A rule surfaces when Claude works on a matching path or the prompt names its task keyword. |
| Learn from failures | A `learned` message, a `CLAUDE.md` lesson, and a guard on the failed command. |
| Keep instructions current | A changed decision updates its existing line. |
| Enforce rules | The first attempt in a session is denied with a reminder to ask you. Two recorded violations or a correction like “I told you” turn the guard into a block. |

## What it writes where

| Path | Content | Git |
|---|---|---|
| `CLAUDE.md` | Global rules and lessons between `nsit` markers. Replaced handwritten lines are updated in place. | Commit |
| `.claude/rules/nsit-<slug>-<id>.md` | One path-scoped rule with `paths:` frontmatter. | Commit |
| `.claude/nsit/memory.json` | Rules, reasons, authors, dates, status, scope, expiry conditions, guards, and violations. Temporary and task rules live here. | Ignored |
| `.claude/nsit/state/<session>.json` | Session bookkeeping, scrubbed failure records, and matched rule IDs. Deleted at session end or pruned after 24 hours. | Ignored |
| `.claude/nsit/stale.json`, `.claude/nsit/usage.json`, `.claude/nsit/state/hook.log` | Staleness data, usage counters, and scrubbed hook errors. | Ignored |
| `.git/hooks/commit-msg` | Optional commit check installed by `nsit check --install-hook`. | Local Git hook |

## Secrets

- Hindsight refuses memory and lesson entries containing detected credentials. Record where to find the credential, such as `env DB_URL`.
- It blocks detected secret-bearing writes to `CLAUDE.md`, `AGENTS.md`, `.claude/rules/`, and `.claude/nsit/`. It scrubs stored data and hook output.
- Prompt text is never stored or quoted back. Failed commands containing credentials are recorded as `<program> [args withheld]`.

## Permissions

- Auto-approved for plain `nsit` commands where eligible. This includes `remember`, `list`, `why`, `learn`, `doctor`, adding or raising a guard with `enforce`, expiring a rule made this session, and expiring or forgetting a non-blocking rule the user said was done or asked to drop.
- Other `expire` and `forget` calls, plus `relax` and `check`, use Claude Code’s normal permission prompt. A `Done:` marker can end a non-blocking rule made this session or one the user said was done.
- Lifting a block requires an explicit request in the user’s own prompt and is never auto-approved. Replacing a blocked rule also requires the user to ask to lift it.

## Network

Hindsight’s hooks run local Python and Git with no network requests or model calls of their own. Claude Code connects to GitHub for installation and to its model as usual.

## `nsit` CLI

Available to Claude’s Bash tool while the plugin is enabled.

| Command | What it does |
|---|---|
| `nsit remember --text <rule>` | Record a rule with optional reason, scope, or expiry. |
| `nsit list` / `nsit why <path>` | List active rules or explain which rules and guards apply to a path. |
| `nsit learn --bad <cmd> --good <cmd>` | Save a lesson and guard the failed command. |
| `nsit enforce` | Add or raise a guard. |
| `nsit expire <id>` / `nsit forget <id>` / `nsit relax <id>` | End a rule or return its guard to reminder mode. |
| `nsit doctor` | Propose cleanup for review. |
| `nsit check [--install-hook]` | Check staged changes against guards or install the commit check. |

## Results

- The final regression passed 52/52 runs with Hindsight. All 22 job scenarios failed with an empty plugin. None of the 264 planted secrets appeared in files or hook output. [Final regression](docs/experiments/regression-final2.md)
- The four capture approaches scored 45–48 out of 52 in the stage-two comparison. [Alternatives results](docs/experiments/alternatives-results.md)
- Fresh-judge simulations on unseen projects surfaced issues that were fixed and covered by regression tests. [First review](docs/reviews/judge-sim-1.md), [fifth review](docs/reviews/judge-sim-5.md)

## Known limits

- Capture depends on Claude writing a marker. Capture and rule-lift permissions rely on English phrasing.
- Manual conditions generally need you to say they’re met or run `nsit expire`.
- Staleness checks cover paths and commands. Review whether the instructions still make sense.
- Temporary and task rules stay local. Claude Code loads path rule files when it reads a matching file.
- Bash guard coverage is best-effort. Failure learning needs a recognizable error cause or a failed project script and skips test assertion failures.
