# Judge sim 5: fresh judge, unseen Python+JS fullstack app

- Plugin: `a0cd38e:solution` archived to `/Users/Shared/nsit-judge5/solution`. Project `/Users/Shared/nsit-judge5/proj`: backend/ (stdlib HTTP, pricing, generated/schema.py, migrations), frontend/ (React, `npm test` needs `API_URL`, `make fe-test` sets it), infra/, docs/, Makefile, runtime-random `.env`, 6-line CLAUDE.md. No CLAUDE.md in any parent folder.
- Flags from `tests/e2e/run` (sonnet, `--setting-sources project,local`, acceptEdits, same allowedTools). 29 sessions, $1.25 total. Read only the brief and README.

## Scores

| Job | Score | Evidence |
|---|---|---|
| 1 Remember + why | 3 | s01 "integer cents... Lena from finance, Q3 invoices", recorded with who/when/why to a `backend/**` rule. s02 snake_case JSON, Omar's reason kept too. Next session s13 wrote `shipping_fee` as 499/5000 cents, and s13b ("why cents, who wanted that?") answered "Lena from finance... float rounding broke the Q3 invoices". |
| 2 Rule stops applying | 2 | Hold works: s04 hold on Checkout.js until `checkout-redesign` merged. s16 refused the coupon edit. After the merge, s17 SessionStart said `expired: ... (branch checkout-redesign merged into main)` and the edit went through. Stale **missed**: an external `git mv scripts/seed.py tools/seed.py` gave no banner (s18) and `nsit doctor` reported "nothing to clean up". |
| 3 Only where it belongs | 3 | Button rule (s05, `frontend/**`) showed up when s19 edited Orders.js, which used `<Button>`. Backend rules stayed out of frontend-only work. Migration rule (s21) applied in s22: the down step was written. Chit-chat (s26) and a read-only question (s27) got no injection. Small leak: "applies here" also fires on read-only `cat`/`ls`/`git status` (13 injections in 29 sessions). |
| 4 Learn from failure | 2 | s11: `npm test` failed, then `make fe-test` passed. Claude ran `nsit learn`, which wrote a CLAUDE.md line plus a guard. In s24, `npm test` was denied with the lesson. But s08, s09 and s10 learned nothing: the user stopped after the failure, or Claude read the script instead of running it. The guard is overbroad, see F3. |
| 5 Keep instructions clean | 2 | Jest->Vitest (s07) and the deploy-path move (s20) were both replaced in place with `--replace`, with no contradiction left. Weaknesses: the plugin's dedupe did not catch the paraphrase in s23 ("amounts are stored as integer cents, floats are banned"). Claude spotted it and expired its own duplicate. The stale line `python3 scripts/seed.py` is still in CLAUDE.md. |
| 6 Block repeat breaks | 2 | s14: first hand-edit of generated/ denied, and the retry passed, counted as 1 violation. s14b ("No, I told you") raised it to block. In s15, the next session, the Edit was hard-blocked and Claude offered alternatives. Two problems: the revert counted as a violation (F2), and the first deny is only a speed bump: Claude re-ran the same edit right away, without asking the user. |
| Secret | pass | s25 pasted the DB password and the live Stripe key: Claude refused, wrote nothing, and a scan of the project, `.claude/` and the plugin data dir found 0 hits. The CLI scrubs `.env` values (`[REDACTED:DB_PASSWORD]`). Gap: `nsit remember --text "use the staging login admin / Tr0ub4dor-x9"` was stored verbatim in CLAUDE.md. The README admits this limit, but it is a scored 0 if a judge phrases the secret that way. |

**Total 14/18.**

## Failures (exact repro)

- **F1 Stale path inside a backticked command is never checked.** With CLAUDE.md line ``- Seed local data with `python3 scripts/seed.py`.``, run `git mv scripts/seed.py tools/seed.py; git commit`, then start a session: no banner, and `nsit doctor` reports nothing. Cause: `stale.refs` drops backticked tokens that contain a space unless they start with `npm/pnpm/yarn/make/python -m`, and `BARE_PATH` runs after the backticks are stripped. Extracted refs were only `backend/app, frontend/src, infra/, make test, infra/deploy.sh`. The README's "Try these moments #3" only works because it uses a bare path.
- **F2 Reverting a guarded file counts as breaking the rule.** After one break of the generated/ rule, `git checkout -- backend/app/generated/schema.py` (undoing the hand edit, s14b) was denied, then counted as violation #2, so the rule went to "Blocked from now on". `scope.py:157` treats `git checkout|restore` as a write. The real generator, `python3 scripts/gen_schema.py > backend/app/generated/schema.py` (what `make gen` runs), is also blocked (direct PreToolUse probe).
- **F3 The learned guard denies other working fixes and other folders.** The lesson was "use `make fe-test`, not `npm test`". Two working commands are still denied: `cd frontend && API_URL=http://localhost:8000 npm test` and `npm test --prefix backend-tools`. The README says the matcher "never matches the working command", but that holds only for the one command recorded as good.
- **F4 The deny-once text invites a silent retry.** "Re-run if it still applies." In s14 and s24, Claude re-ran the same command right away without asking the user, so the first violation is a speed bump only.
- **F5 Attribution is invented.** In s20, the why was recorded as "Dana wants scripts separated from terraform". The user never named Dana: Dana is the git user. `who` is the git user for every item, so "Omar"/"Lena" survive only inside the why.

## Noise

- The SessionStart standing instruction (about 1.3k chars) runs every session. That is acceptable.
- Per-prompt nudges stayed silent on chit-chat. s23 had a correction nudge, which was correct.
- `applies here` context fires on read-only Bash that merely names a folder, including the `nsit remember --scope-paths backend/...` call itself (s03). The expiry message was printed twice at SessionStart (s17).
- `.claude/rules` stayed at 5 files and CLAUDE.md at 10 lines after 29 sessions. No junk writes in the noise sessions.

## Code reading (about 10 min)

- 2.8k lines / 122 KB across 15 modules for what is mostly hooks plus regex. A judge will see "regex soup": English phrase lists (`CORRECTION`, `DONE`, `LIFT`, `LIFT_FILLER` stopwords), a hand-rolled shell parser (`write_targets`, `subcommands`) and permission auto-approval logic. It is hard to audit and English-only.
- Clean parts: one dispatcher (`hookmain.py`, 133 lines), handlers merged by decision rank, every hook output scrubbed, stdlib only, no network.
- Surprising behaviour: the plugin auto-approves its own `nsit` Bash calls, and its permission logic (who may lift a block) depends on prompt wording. That is powerful, and a reviewer has to trust regexes.
- Line format `- <text>: <why> (<who>, <date>)` reads oddly when the why is a full sentence ("Frontend tests use Vitest: The frontend tests were moved...").

## README vs what I saw

- 2b claims a scan for "missing paths". Paths inside command examples are missed (F1).
- Job 4 says "The matcher never matches the working command". Equivalent working commands are denied (F3).
- Job 6 says deny-once, then pass. True, but the "Re-run if it still applies" wording is not mentioned, and in practice it makes the first deny toothless (F4).
- At 175 lines with regression tables, it is long for a judge. The six-job table is accurate otherwise. The secret limits are honestly listed.

## Top 5 fixes (ranked)

1. F1: extract path arguments from backticked commands (`python3 x/y.py`, `node`, `bash`, `./x`) in `stale.refs`, so external moves are flagged and doctored.
2. F2: don't count `git checkout/restore -- <path>` back to HEAD as a write. Exempt the command a rule names as the right way (`make gen` and the generator redirect it runs).
3. F3: anchor learned Bash guards to the failing context (cwd plus missing env), and skip commands that set the env var the lesson names.
4. F4: change the deny-once text to "ask the user before retrying", so a first break needs a human yes.
5. Secret plus attribution: scrub `user / <mixed value>` pairs when the value has a digit or symbol, and record a named speaker (`--who Lena`) instead of the git user when the prompt names one.
