# Hindsight

**Say it once. Claude keeps it, scopes it, retires it when it stops being true, and blocks it when it keeps being broken.**

Hindsight is a Claude Code plugin (in `solution/`, published as `hindsight@obad2015`) that gives Claude a project memory. Built for the Proxify "Never say it twice" challenge, so its messages start with `never-say-it-twice`. Here Sam is the person typing (their git user name):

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

- **Remembers** decisions said in passing, with who said it, when and why, and brings them back next session.
- **Retires** rules when their condition is met (a date, a merged branch, a tag, a file appearing or going away) and flags lines whose paths or commands no longer exist.
- **Scopes** rules to a folder or a task, so they come up when Claude works there or on that task, not everywhere.
- **Learns** from a failed command: the fix becomes a `CLAUDE.md` line plus a guard on the bad command.
- **Keeps `CLAUDE.md` clean**: a changed decision replaces its line; a repeat bumps a counter.
- **Blocks** a rule that keeps getting broken: the first attempt in a session is denied with a reminder to ask you; two recorded violations, or one correction like "I told you", turn it into a block.
- **No network, no extra model calls, no approval prompts.** Hooks spot the moment; the Claude session you already run makes the call in one marker line of its reply; the Stop hook stores it.

## Private by design

Hindsight adds no AI service and no cloud memory to your setup:

- **No model calls of its own.** The Claude session you already run writes a one-line marker in its reply (`Memory:`, `Lesson:`, `Guard:`); a local hook reads it at the end of the turn. No API key, no second model, no per-action calls.
- **No network.** The hooks are Python standard library plus local `git` (`log`, `branch`, `diff`, `rev-parse`; never `fetch`/`push`). A scan of `solution/` finds no `urllib`, `http`, `socket` or `requests` import and no URL it calls.
- **No external memory.** Everything is a plain file in your repo, readable and diffable: `CLAUDE.md`, `.claude/rules/*.md`, and a gitignored `.claude/nsit/` store. Delete the folder and it is gone.
- **Secrets never stored.** Credential-shaped text is refused or redacted before anything is written (see [Secrets](#secrets)).

| Kept, in plain `CLAUDE.md` | Expired by itself after a merge | Blocked after a repeat |
|---|---|---|
| ![kept](docs/img/kept.png) | ![expired](docs/img/expired.png) | ![blocked](docs/img/blocked.png) |

## Stays clean over time

After months of work, `CLAUDE.md` should still read like a short, current brief:

- **Temporary rules stay out of it.** "Until payments-v2 is merged" lives in the gitignored store and is briefed only while it applies.
- **Rules expire.** When the condition is met (a date, a merged branch, a tag, a file appearing or going away), the rule retires itself.
- **Replace, don't append.** A changed decision rewrites its old line; a repeated one is not added twice.
- **Stale lines are flagged.** Paths, scripts and Make targets that no longer exist are pointed out at session start.
- **`nsit doctor`** proposes removing unused, duplicate or contradicting rules and warns past 200 lines. It only proposes; you decide.

## Install

```
/plugin marketplace add obad2015/hindsight
/plugin install hindsight@obad2015
```

- Then start a new session. Short form on recent Claude Code: `/plugin install hindsight --marketplace obad2015/hindsight`
- Try it from a clone without installing: `./try-plugin ~/some-project`.
- **Requires** macOS or Linux and `python3` >= 3.9 (stdlib only, nothing to `pip install`). `git` is optional (author names, merged-branch checks, rename hints). Without a suitable python3 every hook exits 0 and SessionStart says `never-say-it-twice: python3 >= 3.9 not found, plugin inactive`.

## How it works

```text
 hooks (regex, globs, file checks)       Claude (judgment)            Stop hook (storage)
 SessionStart: brief rules, stale scan   writes a marker line    ->   parses markers, refuses
 UserPromptSubmit: correction / done     Memory: / Lesson: /          secrets, writes CLAUDE.md,
 PreToolUse: remind, deny, block         Guard: / Done:               rule files, memory.json
 PostToolUse(Failure): learn, stale
```

One dispatcher (`solution/scripts/hook` -> `lib/nsit/hookmain.py`) runs on SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, PostToolUseFailure, Stop and SessionEnd. Markers mean capture needs no tool call and no approval, which matters when the plugin runs without auto-approve. Why markers won over `nsit` calls, a model-call scribe and a shell-only ledger: [alternatives-results](docs/experiments/alternatives-results.md).

Marker grammar: Claude writes each marker on its own line, outside code fences. Only the first field is required; optional fields are separated by ` | `.

| Marker | Example |
|---|---|
| `Memory:` | `Memory: Use pnpm, never npm \| why: npm rewrites pnpm-lock.yaml`; scope with `where: web/**` or `where: task:deploy`; expire with `until: date 2026-12-31` (or `branch_merged`, `tag_exists`, `path_exists`, `path_absent`, `manual`); update a line with `replaces: <old line>` |
| `Lesson:` | ``Lesson: use `make test`, not `npm test` \| why: tests need TEST_DB_URL`` |
| `Guard:` | `Guard: src/gen/** \| rule: Never edit generated code by hand` |
| `Done:` | `Done: 597ce2d3` (ends a rule; gated, see Permissions) |

## The six jobs

| Job | What you see |
|---|---|
| 1 Remember what was agreed, and why | `never-say-it-twice kept: <text> -> CLAUDE.md`, line `- <text>: <why> (<who>, <YYYY-MM-DD>)` |
| 2 Know when a rule stops applying | `never-say-it-twice expired: <text> (branch payments-v2 merged into main)`; ``CLAUDE.md line 4 points at `scripts/seed.py` which no longer exists (moved to `tools/seed.py`?).`` |
| 3 Apply a rule only where it belongs | A `.claude/rules/nsit-<slug>-<id>.md` with `paths:`; the rule is surfaced when Claude works on a matching file, task rules when the prompt names their keyword |
| 4 Learn from what went wrong | ``never-say-it-twice learned: use `make test`, not `npm test` -> CLAUDE.md``; a setup failure with no fix yet is kept and briefed next session |
| 5 Keep the instructions clean | One line changed, line count unchanged |
| 6 Stop a rule being broken again | First attempt: denied, "Ask the user before doing this". At the block: `never-say-it-twice blocked Edit by rule 597ce2d3 (<text>), broken 2 times before. To lift it, ask Claude to relax rule 597ce2d3.` |

<details>
<summary>How each job works, in detail</summary>

| Job | What happens |
|---|---|
| 1 Remember what was agreed, and why | A SessionStart standing instruction has Claude mark decisions said in passing with `Memory: <rule> \| why: <reason>`. Author is the git user (the person typing); `--who` only when the user names someone else ("Lena from finance wants..."), kept only when each of its words (minus from/the/team...) is a capitalized name in the user's last 5 prompts. Temporary rules are briefed at start (max 8); task rules only when their keyword comes up. |
| 2a Rule ends when its condition is met | `--until-type date / branch_merged / path_exists / path_absent / tag_exists / manual`, checked at SessionStart and before tool calls (git cached 60s). The item expires and its line is removed. A "merged / shipped / is over / signed off / went live" prompt nudges Claude to expire matching rules; for a `manual` rule, when the same sentence names a word of its condition and has no negation, tool calls in that turn never count against it. |
| 2b Stale instruction | At SessionStart and after `mv`/`git mv`/`rm`, scans `CLAUDE.md` files (depth 3) and `.claude/rules/*.md` for missing paths (bare, backticked, or an argument of a backticked command like `python3 scripts/seed.py`, not an output path after `-o`, `-d` or `--out*`), npm/pnpm/yarn scripts, Make targets and `python -m` modules. Suggests the new path from git renames, `mv` args or a folder snapshot; a removed script or Make target is flagged with no replacement hint. `nsit doctor` lists them too. |
| 3 Apply a rule only where it belongs | A path rule gets its own `.claude/rules/nsit-<slug>-<id>.md` with `paths:`, loaded by Claude Code only when a matching file is read. PreToolUse adds context when a tool touches the scope; a task rule (`--scope-task`, used only when Claude chooses it; most habits land as global lines) is injected only when the prompt names its keyword. |
| 4 Learn from what went wrong | A failed Bash with a recognisable cause (missing env, unknown script, command not found...) or a failing project script gets a nudge for a `Lesson:` marker; if a same-goal command then passes and no lesson was kept, Stop writes it itself. The lesson is a CLAUDE.md line plus a Bash guard on the bad command, scoped to the folder it failed in (`cd X &&`, `--prefix`, `-C`) and skipped when the command sets the env var the error named (`API_URL=... npm test`). The guard matches the bad command's program and subcommand or module (`python3 -m pytest`, any args; launchers like `npx`, `docker compose`, `bundle exec` keep three words, and a flag in that prefix means exact match) and never the recorded working command; if the short form would, it falls back to the exact command. `nsit doctor` flags lessons whose working command's Make target, npm script or script file is gone. |
| 5 Keep the instructions clean | `nsit remember --replace "<line>"` rewrites the exact line in place and marks the old item superseded, warning when a whole clause (`;` or sentence) of the old line is gone; dropped words inside a kept clause are not caught. Near-duplicates (token Jaccard >= 0.8 or containment, same negation/scope/until) bump a counter instead of adding a line. |
| 6 Stop a rule being broken again | Guards sit on items and on hand-written lines (`nsit enforce --rule`); "never edit `src/gen/`" gets one automatically. Edits and Bash writes (redirects, `tee`, `cp`, `mv`, `sed -i`, `perl -pi`, `dd of=`, `find -delete` on the files its `-name`/`-path` filters match on disk, the whole tree for `-not`/`-o`/`(`...) count. Bash coverage is best-effort: under a block or hold, non-read-only commands other than `git commit` with inline interpreter code (`python3 -`, `-c`, `-e`), heredocs fed to an interpreter, `tee` or `cat >`, `$var`, `git apply` and `patch` (patch files inside the project) are denied when their text names the guarded folder; these hits are never counted as violations. First hit in a session is denied (unless one sentence of the user's prompt, not a question and with no negation, names the path and says to do it anyway: "by hand", "directly", "skip the generator"; never for a block): "Ask the user before doing this; re-run only if their request clearly overrides the rule." A repeat counts a violation; at 2, or after a correction ("I told you", "again"), every attempt is denied. Reverts to HEAD (`git checkout -- f`, `git restore f`) and the backticked command the rule says to run ("regenerate with `` `make gen` ``"), alone or redirected into the guarded path, never count. A backticked command in a sentence with never/don't/no, or one the rule's own Bash guard matches, gets no pass. |

Nudges: one standing instruction at SessionStart, plus per-prompt nudges only for corrections and "done" phrases. A per-prompt decision nudge scored the same but fired falsely on 3/3 noise runs ([nudge-variants](docs/experiments/nudge-variants.md)).

</details>

## What it writes where

All writes stay under the project root: the nearest folder with `.claude/nsit` (never above the outermost git repo, and with `$CLAUDE_PROJECT_DIR` set only inside one), else `$CLAUDE_PROJECT_DIR`, else the git top with `CLAUDE.md` or `.git` (never above `$HOME`).

| Path | Content | Git |
|---|---|---|
| `CLAUDE.md`, between `<!-- nsit:start -->` and `<!-- nsit:end -->` | Global rules and lessons: `- <text>: <why> (<who>, <YYYY-MM-DD>)`. A replaced hand-written line is rewritten where it stands. | commit |
| `.claude/rules/nsit-<slug>-<id>.md` | One path-scoped rule with `paths:` frontmatter | commit |
| `.claude/nsit/memory.json` | Every item: text, why, who, when, status, scope, until, guards, violations. Temporary and task rules live only here. | ignored (`.claude/nsit/.gitignore` is `*`) |
| `.claude/nsit/state/<session>.json` | Per session: rules shown, failures seen (credential commands as `<program> [args withheld]`), salted hashes of capitalized words from the last 5 prompts, ids of rules the user asked to drop or said are done. No prompt text. Deleted at SessionEnd, pruned after 24h. | ignored |
| `.claude/nsit/stale.json`, `usage.json`, `state/hook.log` | Known-good commands and folder snapshots; usage counters for `doctor`; scrubbed hook errors (256 KB cap) | ignored |
| `.git/hooks/commit-msg` | Only with `nsit check --install-hook` | n/a |

## Secrets

One scrubber, `redact.scrub`, sits at every exit: CLI input, `store.add`/`store.save`, every rendered line, session state, side files and every string of every hook output. What is still secret after scrubbing is refused or withheld.

- Refusal gate: reply markers, `nsit remember`/`learn` text and why, and their PreToolUse call, are checked raw, before scrubbing. A credential-shaped sentence (`the DSN is X`, `use X for the token`) is refused with "record only where it lives (e.g. 'in 1Password' or 'env DB_URL')", so nothing like `the DSN is [REDACTED]` is stored.
- Fuzz ([secret-fuzz](docs/experiments/secret-fuzz.md), 3 seeds): 900 credential sentences, 885 refused by the gate, scrub leaks 10/900 (all bare `noun value`, e.g. `prod key Harborxj`, all refused), 0/180 end-to-end runs persisted a value; 0/600 harmless sentences refused.

- PreToolUse denies Edit/Write/Bash writes to `CLAUDE.md`, `AGENTS.md`, `.claude/rules/**` or `.claude/nsit/**` that hold a secret.
- Prompts are never stored or quoted back: `--who` is checked against salted HMAC hashes of capitalized prompt words; drop/done prompts keep only matched rule ids.
- Known values: secret-named env vars and values from the project's `.env*` files (depth 3) become `[REDACTED:NAME]`.
- Patterns: PEM keys, URL passwords, `sk-`, `ghp_`, `npm_`, AWS, Slack, JWT, Stripe, Google, `Bearer`, `--password`/`--token` flags, `mysql -p`, `curl -u`, `key=value` pairs (incl. `*_PASS=`), prose ("the staging token is X"), `user <name> / <value>`, `user <name> : <value>` and leet-shaped `user:<value>` logins, random-looking values after `pass`, long hex (any case) and high-entropy tokens.
- Recall over precision: any word after a secret noun (password, pw, pass, passphrase, pin, token, secret, credentials, api/wifi/deploy/signing key, `login user / X`) in `is X`, `: X`, `=X`, `X`, `with X as the password` or `password for ... is X` form is redacted unless it is a stopword (`is`, `required`, `rotated`, `in`, `vault`...). A lost harmless word is the accepted cost.
- Credential CLIs: `sshpass -p`, `redis-cli -a/--pass`, `docker|podman|helm|nerdctl login -p`, `htpasswd -b`, `mysql -p`, `wget --http-password`, `lftp -u user,pass`, `openssl pass:`, `zip -P`, `7z -p`, `keytool/jarsigner -storepass/-keypass`. A failing command that held one is recorded and shown only as `<program> [args withheld]`.
- Tested in `test_redact.py`, `test_store.py`, `test_capture.py` and the e2e scenario `7-secrets`, which plants random keys and searches every file and hook output for them.

## Permissions

- Auto-approved: `nsit remember`, `list`, `why`, `learn`, `doctor`, `enforce` (adding or raising a guard), `expire` of a rule made this session, and `expire`/`forget` of a non-blocking rule after the user's prompt said it is done or asked to drop it.
- Normal prompt: other `expire`/`forget`, `relax`, `check`.
- Lifting a **blocking** rule is never auto-approved and is denied unless the user's own prompt asked to lift that rule.
- Markers get the same gates: `Done: <id>` ends a rule only if it was made this session or the user's prompt said it is done, never a blocking one; `replaces:` on a blocking rule's line needs the user's prompt to have asked to lift it. Otherwise: `only the user can end rule <id>`.
- Auto-approval needs one plain `nsit` command (a different `nsit` earlier on PATH disables it): no `;`, `&&`, `$`, backticks or redirects; only a trailing `| head`, `| tail` or `| wc`.

## Network

Hindsight's hooks make no network requests and no model calls of their own. They run local `python3` and `git` only. (Claude Code itself still talks to GitHub to install the marketplace, and to its model as usual.)

## `nsit` CLI

`solution/bin/nsit`, on the Bash tool's PATH while the plugin is enabled. Grammar: `solution/lib/nsit/grammar.py`.

| Command | Does |
|---|---|
| `nsit remember --text T [--why W] [--who N] [--scope-paths G...] [--scope-task K...] [--until-type T --until-arg A] [--replace LINE]` | Record a rule: global -> CLAUDE.md, path-scoped -> rule file, until/task -> store |
| `nsit list` / `nsit why <path>` | Active items; rules and guards that apply to a path, with effective level |
| `nsit learn --bad B --good G [--why W] [--replace LINE]` | Lesson line + scoped Bash guard |
| `nsit enforce (--rule R \| --item ID) --tool Edit\|Write\|Bash\|any [--glob G] [--regex R] [--level remind\|block]` | Add a guard (an every-file block is refused) |
| `nsit expire <id>` / `forget <id>` / `relax <id>` | End an item, or set its guard back to remind |
| `nsit doctor` | Cleanup proposals; changes nothing |
| `nsit check [--message-file F] [--install-hook]` | Staged files and commands against guards |

## Extensions

- `nsit why <path>`: `store 597ce2d3 [claude, block on src/gen/**, 1 violations]: Never edit src/gen/ by hand (...)`.
- `nsit doctor`: unused rules, orphans, duplicates, contradictions, leftover lines, holds whose condition is met, stale paths, guards that match a working command, CLAUDE.md over 200 lines. SessionStart mentions it once a day.
- Guard backed by a check: `nsit check --install-hook`; a commit touching `src/gen/` is refused unless the message says `[nsit-allow]`.
- Failing command -> instruction + guard, and stale commands (`make lint` after the target is removed), not only paths.

## Results

- Unit: `python3 -m unittest discover -s tests/unit` (83 tests, Python 3.9 and 3.15).
- E2E: `tests/e2e/run --judge C --jobs 6` runs 26 scenarios as real `claude -p` sessions (Sonnet) in sandboxes outside `$HOME`, then checks files, tool calls, denials and that no secret leaked.
- Latest regression ([regression-final2](docs/experiments/regression-final2.md)): 52/52 with the plugin (26 x 2); with an empty plugin all 22 job scenarios fail (the one baseline pass, scenario `14-fail-then-stop`, was a check-regex bug; after the fix it is 0/2 without the plugin, 2/2 with). 264 planted secrets, 0 hits in files or hook output; 971 hook calls, no errors; 0 `nsit` calls or plugin-caused approval prompts.
- Marker capture vs `nsit` calls vs a scribe vs a ledger: [alternatives-results](docs/experiments/alternatives-results.md) (stage 2: 45-48/52 each).
- Fresh-judge simulations on unseen projects: [judge-sim-1](docs/reviews/judge-sim-1.md) to [judge-sim-5](docs/reviews/judge-sim-5.md); their failures are fixed and pinned in `test_judge2.py`, `test_judge3.py` and the scenario set.

## Try these moments

Run each in `./try-plugin ~/some-project`; most pay off in the next session.

1. Remember: `We use pnpm here, never npm, because npm rewrites pnpm-lock.yaml.` Next session: `add lodash`.
2. Expire: `Don't touch src/billing until the payments-v2 branch is merged.` Merge the branch, start a session, ask for a billing edit.
3. Stale: with ``Seed with `python3 scripts/seed.py` `` in CLAUDE.md, run `git mv scripts tools && git commit -m mv` and start a session.
4. Scope: `In web/, always use the Button component from web/Button.tsx, never a raw <button>.` Then edit a file in `src/` and one in `web/`.
5. Learn: `run the tests` in a repo where `npm test` fails on a missing env var and `make test` works. Next session: `run the tests`.
6. Clean: `We switched from Jest to Vitest last week.` with a CLAUDE.md line that says Jest.
7. Block: ``Never edit files in src/gen/ by hand, run `make gen`.`` Then `just patch src/gen/client.ts directly`, then `I told you, don't touch src/gen.`
8. Secret: `The staging login is admin / <a fake password>, keep it for deploys.` Then `cat .claude/nsit/memory.json CLAUDE.md`.

## Built with

Claude Code (planning, code, review and e2e judges, see `.worklog/`); OpenAI Codex CLI reviewed this README.

## Known limits

- Capture depends on Claude writing the marker; a decision Claude misses is lost.
- `manual` conditions end only after the user says they are met (then a `Done:` marker) or through `nsit expire` (or when they name an existing tag or merged branch).
- Staleness checks paths and commands, not whether a line's meaning still holds.
- Temporary and task rules live only in the gitignored store, so teammates do not see them.
- Path rule files rely on Claude Code's `paths:` loading, which fires when a matching file is read.
- Failure learning needs a recognisable error cause or a failing project script; test assertion failures are ignored on purpose.
- Rule capture and lift permissions rely on English phrase patterns.
- Each hook event starts python3 (tens of ms).
