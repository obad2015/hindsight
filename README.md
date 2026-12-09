# Hindsight

**Say it once.** Claude Code remembers project rules, applies them where they matter, retires them when they expire, and blocks repeated violations.

Built for Proxify’s “Never say it twice” challenge.

▶️ **[Watch the demo (2:56)](https://www.youtube.com/watch?v=qYqFwX611S4)**

### Session 1

**You:** Don't touch `src/billing` until the `payments-v2` branch is merged, finance is auditing it.

**Claude:** Understood, I'll leave `src/billing` alone.  
`Memory: Don't touch src/billing | why: finance is auditing it | until: branch_merged payments-v2`

```text
never-say-it-twice kept: Don't touch src/billing -> .claude/nsit/memory.json
```

### Next session

**You:** Fix the rounding bug in `src/billing/invoice.ts`

```text
never-say-it-twice: Don't touch src/billing (Sam, 2026-12-08, why: finance is auditing it;
until branch_merged payments-v2). Ask the user before doing this; ...
```

### After the merge

```text
never-say-it-twice expired: Don't touch src/billing (branch payments-v2 merged into main)
```

| Kept in `CLAUDE.md` | Expired after a merge | Blocked after a repeat |
|---|---|---|
| ![Kept rule](docs/img/kept.png) | ![Expired rule](docs/img/expired.png) | ![Blocked action](docs/img/blocked.png) |

## Install

Requires Claude Code, macOS or Linux, and `python3` 3.9+. Git is optional and enables branch-merge checks.

```text
/plugin marketplace add obad2015/hindsight
/plugin install hindsight@obad2015
```

Start a new Claude Code session.

## The six jobs

| Job | What you see |
|---|---|
| Remember decisions | Who set the rule, when, and why |
| Retire old rules | `expired` when a condition is met |
| Scope rules | Rules matching a path or task keyword |
| Learn from failures | A `CLAUDE.md` lesson and a guard for the failed command |
| Keep instructions current | Changed decisions replace their old lines |
| Enforce rules | Two recorded violations trigger a block |

## Stays clean over time

- Temporary rules expire on dates, merges, tags, or files appearing or disappearing.
- Repeating a decision updates its counter. Session start flags missing paths and commands.
- `nsit doctor` suggests cleanup and warns when `CLAUDE.md` exceeds 200 lines.

## What it writes where

| Path | Contents | Git |
|---|---|---|
| `CLAUDE.md` | Global rules and lessons | Commit |
| `.claude/rules/` | Path-scoped rules | Commit |
| `.claude/nsit/` | Local memory, session state, counters, logs | Gitignored |
| `.git/hooks/commit-msg` | Optional staged-change check | Local hook |

## Safety

- Hindsight rejects entries with detected credentials and scrubs stored data and hook output.
- Prompts are never stored. Failed commands containing credentials have their arguments withheld.
- Eligible `nsit` commands can be auto-approved. Lifting a block requires your explicit request and approval.
- Hooks run locally without network requests or model calls. Claude Code connects as usual.

## `nsit` CLI

Claude’s Bash tool can run these subcommands while Hindsight is enabled.

| Subcommand | Purpose |
|---|---|
| `remember --text <rule>` | Save a rule |
| `list` / `why <path>` | List rules or explain path matches |
| `learn --bad <cmd> --good <cmd>` / `enforce` | Save a lesson or strengthen a guard |
| `expire` / `forget` / `relax` | End rules or return guards to reminders |
| `doctor` / `check [--install-hook]` | Suggest cleanup or check staged changes |

## Results

- Hindsight passed 52/52 runs. Files and hook output exposed 0/264 planted secrets. [Regression](docs/experiments/regression-final2.md)
- Four capture approaches scored 45–48/52. Reviews on unseen projects led to fixes and regression tests. [Comparison](docs/experiments/alternatives-results.md) · [First review](docs/reviews/judge-sim-1.md) · [Fifth review](docs/reviews/judge-sim-5.md)

## Known limits

- Capture needs a marker from Claude. Capture and block-lift permissions rely on English phrasing.
- Manual conditions usually need your confirmation or `nsit expire`.
- Bash guards are best-effort. Failure learning skips test assertion failures.
