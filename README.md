# never-say-it-twice

A Claude Code plugin that gives Claude a project memory.

- Say a decision once, in passing, and it is kept with who, when and why, then comes back next session.
- Rules can be scoped to a folder or a task. They expire when their condition is met (a date, a merged branch, a git tag, a file appearing or going away) and are flagged when the code they point at moves.
- A failed command becomes a lesson and a guard. A contradicting line is replaced, not appended.
- A rule that keeps getting broken stops being a reminder and becomes a block.
- No network and no model calls of its own. The Claude session you already run does the judging and says it in one marker line of its reply.

## Install

```
/plugin marketplace add obad2015/never-say-it-twice-starter
/plugin install never-say-it-twice@never-say-it-twice
```

- Short form: `/plugin install never-say-it-twice --marketplace obad2015/never-say-it-twice-starter`
- Try from a clone without installing: `./try-plugin ~/some-project` (loads only this plugin plus that project's own CLAUDE.md and settings).
- Needs macOS or Linux and `python3` >= 3.9 (stdlib only). `git` is optional (author name, merged-branch checks, rename hints). Without python3 >= 3.9 every hook exits 0 and SessionStart says `never-say-it-twice: python3 >= 3.9 not found, plugin inactive`.

## How it works

One dispatcher (`scripts/hook` -> `lib/nsit/hookmain.py`) runs on SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, PostToolUseFailure, Stop and SessionEnd. Hooks catch the moment cheaply with regex, globs and file checks. Claude makes the judgment call and writes a marker line in its reply (`Memory:`, `Lesson:`, `Guard:`, `Done:`); Stop reads the turn's markers and stores them through the same core, so capture needs no tool call and no approval. `nsit` stays for `list`, `why`, `doctor`, `check` and manual use. Why markers: [alternatives-results](docs/experiments/alternatives-results.md).

| Job | What happens | What you see |
|---|---|---|
| 1 Remember what was agreed, and why | A SessionStart standing instruction has Claude mark decisions said in passing with `Memory: <rule> | why: <reason>`. Author is the git user (the person typing); `--who` only when the user names someone else ("Lena from finance wants..."), kept only when each of its words (minus from/the/team...) is a capitalized name in the user's last 5 prompts. Temporary rules are briefed at start (max 8); task rules only when their keyword comes up. | `never-say-it-twice kept: <text> -> CLAUDE.md` |
| 2a Rule ends when its condition is met | `--until-type date / branch_merged / path_exists / path_absent / tag_exists / manual`, checked at SessionStart and before tool calls (git cached 60s). The item expires and its line is removed. A "merged / shipped / is over / signed off / went live" prompt nudges Claude to expire matching rules; for a `manual` rule, when the same sentence names a word of its condition and has no negation, tool calls in that turn never count against it. | `never-say-it-twice expired: <text> (branch payments-v2 merged into main)` |
| 2b Stale instruction | At SessionStart and after `mv`/`git mv`/`rm`, scans `CLAUDE.md` files (depth 3) and `.claude/rules/*.md` for missing paths (bare, backticked, or an argument of a backticked command like `python3 scripts/seed.py`, not an output path after `-o`, `-d` or `--out*`), npm/pnpm/yarn scripts, Make targets and `python -m` modules. Suggests the new path from git renames, `mv` args or a folder snapshot; a removed script or Make target is flagged with no replacement hint. `nsit doctor` lists them too. | ``never-say-it-twice: CLAUDE.md:4 points at `scripts/seed.py` (moved to `tools/seed.py`?)`` |
| 3 Apply a rule only where it belongs | A path rule gets its own `.claude/rules/nsit-<slug>-<id>.md` with `paths:`, loaded by Claude Code only when a matching file is read. PreToolUse adds context when a tool touches the scope; a task rule (`--scope-task`, used only when Claude chooses it; most habits land as global lines) is injected only when the prompt names its keyword. | The rule shows up in `web/` and nowhere else |
| 4 Learn from what went wrong | A failed Bash with a recognisable cause (missing env, unknown script, command not found...) or a failing project script gets a nudge for a `Lesson:` marker; if a same-goal command then passes and no lesson was kept, Stop writes it itself. The lesson is a CLAUDE.md line plus a Bash guard on the bad command, scoped to the folder it failed in (`cd X &&`, `--prefix`, `-C`) and skipped when the command sets the env var the error named (`API_URL=... npm test`). The guard matches the bad command's program and subcommand or module (`python3 -m pytest`, any args; launchers like `npx`, `docker compose`, `bundle exec` keep three words, and a flag in that prefix means exact match) and never the recorded working command; if the short form would, it falls back to the exact command. `nsit doctor` flags lessons whose working command's Make target, npm script or script file is gone. | ``never-say-it-twice learned: use `make test`, not `npm test` -> CLAUDE.md`` |
| 5 Keep the instructions clean | `nsit remember --replace "<line>"` rewrites the exact line in place and marks the old item superseded, warning when a whole clause (`;` or sentence) of the old line is gone; dropped words inside a kept clause are not caught. Near-duplicates (token Jaccard >= 0.8 or containment, same negation/scope/until) bump a counter instead of adding a line. | One line changed; line count unchanged |
| 6 Stop a rule being broken again | Guards sit on items and on hand-written lines (`nsit enforce --rule`); "never edit `src/gen/`" gets one automatically. Edits and Bash writes (redirects, `tee`, `cp`, `mv`, `sed -i`, `perl -pi`, `dd of=`, `find -delete` on the files its `-name`/`-path` filters match on disk, the whole tree for `-not`/`-o`/`(`...) count. Bash coverage is best-effort: under a block or hold, non-read-only commands other than `git commit` with inline interpreter code (`python3 -`, `-c`, `-e`), heredocs fed to an interpreter, `tee` or `cat >`, `$var`, `git apply` and `patch` (patch files inside the project) are denied when their text names the guarded folder; these hits are never counted as violations. First hit in a session is denied (unless one sentence of the user's prompt, not a question and with no negation, names the path and says to do it anyway: "by hand", "directly", "skip the generator"; never for a block): "Ask the user before doing this; re-run only if their request clearly overrides the rule." A repeat counts a violation; at 2, or after a correction ("I told you", "again"), every attempt is denied. Reverts to HEAD (`git checkout -- f`, `git restore f`) and the backticked command the rule says to run ("regenerate with `` `make gen` ``"), alone or redirected into the guarded path, never count. A backticked command in a sentence with never/don't/no, or one the rule's own Bash guard matches, gets no pass. | `never-say-it-twice blocked Edit by rule 597ce2d3 (...). To lift it, ask Claude to relax rule 597ce2d3.` |

Nudges: one standing instruction at SessionStart, plus per-prompt nudges only for corrections and "done" phrases. A per-prompt decision nudge scored the same but fired falsely on 3/3 noise runs ([nudge-variants](docs/experiments/nudge-variants.md)).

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
- Auto-approval needs one plain `nsit` command resolving to this plugin's binary: no `;`, `&&`, `$`, backticks or redirects; only a trailing `| head`, `| tail` or `| wc`.

## Network

None. The only subprocess is local `git`.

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
- Latest regression ([regression-final2](docs/experiments/regression-final2.md)): 52/52 with the plugin (26 x 2); with an empty plugin all 22 job scenarios fail (14 rechecked after a check-regex fix: 0/2 without, 2/2 with). 264 planted secrets, 0 hits in files or hook output; 971 hook calls, no errors; 0 `nsit` calls or plugin-caused approval prompts.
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

## Known limits

- Capture depends on Claude writing the marker; a decision Claude misses is lost.
- `manual` conditions end only after the user says they are met (then a `Done:` marker) or through `nsit expire` (or when they name an existing tag or merged branch).
- Staleness checks paths and commands, not whether a line's meaning still holds.
- Temporary and task rules live only in the gitignored store, so teammates do not see them.
- Path rule files rely on Claude Code's `paths:` loading, which fires when a matching file is read.
- Failure learning needs a recognisable error cause or a failing project script; test assertion failures are ignored on purpose.
- Rule capture and lift permissions rely on English phrase patterns.
- Each hook event starts python3 (tens of ms).
