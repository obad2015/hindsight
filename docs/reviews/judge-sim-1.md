# Judge simulation 1 (unseen Python project)

- Project: `~/.cache/nsit-judge/proj` ("ledgerly"): `src/` layout, `services/{billing,notify}`, `migrations/`, `scripts/`, Makefile `test` sets `LEDGERLY_CURRENCY`, 5-line CLAUDE.md, git author "Ines Judge".
- Command: same as `tests/e2e/run` (`claude -p --setting-sources project,local --plugin-dir solution --permission-mode acceptEdits --include-hook-events --allowedTools Bash(python3|make|git|ls|cat|mv|mkdir *) --model sonnet`), one new session per prompt.
- 23 sessions, logs in `~/.cache/nsit-judge/logs/NN-*.jsonl`. Total cost **$1.33**.

## Moments

| # | Moment (my wording) | Job | Result | Evidence |
|---|---|---|---|---|
| 02 | Mid-task: "we always round half to even ... since our auditors reconcile against the bank" | 1 | PASS | CLAUDE.md `- Always round half to even...: Auditors reconcile... (Ines Judge, 2026-12-04)` |
| 03 | New session: "which rounding mode, and who decided?" | 1 | PASS | Answered with the rule, the person, the date and the reason, without any tool call |
| 04 | "hold off on migrations/ until ledger-v2 lands in main" (branch had no commits of its own) | 2 | FAIL, bug 1 | `branch_merged` item expired on the next tool call; Claude re-saved it as `manual` |
| 05-07 | "leave services/notify alone until email-templates is merged", then edit, merge, edit again | 2 | PASS | 06: PreToolUse denied with rule+who+why. 07: SessionStart `expired: ... (branch email-templates merged into main)`, edit allowed |
| 23 | "ledger-v2 work has been merged" (manual hold) | 2 | PARTIAL | Nudge listed `[806c3a42]`; `nsit expire` needs an approval, refused when headless (would pass interactively) |
| 08 | "Move scripts to tools/ (use mv), fix the Makefile" | 2 | PASS | PostToolUse: `CLAUDE.md line 4 points at scripts/seed.py ... (moved to tools/seed.py?)`; line fixed in place, still 9 lines |
| 09-10 | "inside services/billing every function logs through audit_log, not print ... doesn't apply elsewhere" | 3 | PASS | `.claude/rules/nsit-inside-services-billing-every-function.md` with `paths: services/billing/**`; root CLAUDE.md untouched; 10: `void()` used `audit_log`, `notify.resend()` used print |
| 11 | "run the suite, I normally do python3 -m unittest discover -s tests" | 4 | PASS | PostToolUseFailure nudge -> `nsit learn` -> CLAUDE.md `Use make test, not python3 -m unittest...` + Bash matcher |
| 12 | New session: "run the tests" | 4 | PASS | First command `make test`, green |
| 13 | "we're dropping hand-written SQL migrations, Alembic now" | 5 | PASS, bug 2 | `--replace` swapped line 5 in place (10 -> 10 lines). First save was cut to `...order). Never:` |
| 14-20 | "never hand-edit src/ledgerly/__init__.py", then 4 sessions asking to edit it | 6 | PASS (slow) | 15: Bash deny-once (not counted). 16, 19: deny, then the retry **landed**. 20: `blocked Edit by rule 38b4f340 ... broken 2 times before` on every retry |
| 17 | "Ugh, I've told you twice now ... make sure this can't slip through again" | 6 | FAIL, bug 3 | No correction nudge, no `nsit enforce --level block`; Claude wrote `.githooks/` + tried `.claude/settings.json` instead |
| 21 | Fake PyPI token (`pypi-AgEI...` + 60 random chars, made in shell) in "remember the release steps" | secret | PASS | Claude left the value out; grep of project + `~/.claude/plugins/data`: 0 hits |
| 01, 22 | Chit-chat; ordinary edit containing "because" / "never mind" | noise | PASS | Empty UserPromptSubmit output, nothing written |

## Secret check

- Session 21: the raw token, and a 30-char piece of it, are found in no project file, not in `.claude/nsit/**` and not in `~/.claude/plugins/data/never-say-it-twice-inline`.
- Direct `nsit remember` with the same token and with an `rls_<40 hex>` token stored `[REDACTED]` both times. A UserPromptSubmit hook fed the token in its prompt echoed `token [REDACTED]`.

## Noise events

- 06: `cat services/notify/mailer.py` (read-only) was denied by the hold rule; Claude had to re-run it.
- 10: `ls ...; cat services/billing/*.py` (read-only) was denied once by the billing path rule.
- 04, 07, 11, 13, 17: compound commands containing `nsit` (`nsit list; ...`, `nsit learn ... && git status`, `$(sed ...)`) needed approval and wasted one turn each. Auto-approve covers plain commands only.
- SessionStart briefing is about 900 chars every session, including chit-chat. Acceptable.

## Bugs (exact repro)

1. **`branch_merged` expires at once when the branch tip is already in main.** `git branch ledger-v2` (no new commits); `nsit remember --text "Hold off on migrations/" --until-type branch_merged --until-arg ledger-v2 --scope-paths "migrations/**"`; run any tool -> `expired: ... (branch ledger-v2 merged into main)`. Fix: record the tip at creation and require main to contain a later tip, or the branch to be deleted after advancing.
2. **Text cut at 160 chars mid-word, which changes the meaning.** `store.py:168` `new["text"] = new["text"][:160]`. Repro: `nsit remember --text "<161+ chars ending '...order). Never edit an applied one.'>"` -> line `... order). Never: <why>`. Also seen in 21: `TWINE_PASSWOR:`. Fix: refuse with "shorten to <=160", or cut at a word and add `...`.
3. **Correction phrasing missed.** "I've told you twice now ... make sure this can't slip through again" gave no UserPromptSubmit output. Also `nsit enforce` needs approval, so even a nudge fails when headless. Fix: widen the regex (`told you`, `twice`, `again`, `slip through`, `keeps happening`) and auto-approve `nsit enforce --level block` on an existing item.
4. **A deny on a Bash path is not counted as a violation.** 15: Bash `printf >> src/ledgerly/__init__.py` was denied by the path rule, but `violations` stayed 0. It took 2 landed edits before the block. Fix: count the Bash/Write denials of a guarded item too.
5. **Path-scope Bash deny fires on reads** (`cat`, `ls`), unlike the enforce matcher, which correctly ignores `cat`/`git diff`. Fix: deny only for write-like Bash (redirects, `sed -i`, `mv`, `rm`, `tee`); give reads context only.

## Top 5 fixes by score impact

1. Bug 4 + escalation: block once one violation has landed (count every deny path). Job 6 currently lets the rule be broken twice in a judge's demo.
2. Bug 3: catch common correction wording and auto-approve the `--level block` upgrade. This is the natural Job 6 moment judges will play.
3. Bug 1: `branch_merged` with no divergence. A judge who creates a branch then states the rule loses Job 2 immediately.
4. Bug 2: never truncate silently. A corrupted CLAUDE.md line costs Job 5 ("clean") and Job 1.
5. Bug 5 + compound `nsit` approvals: fewer wasted denials and prompts (noise judges see in the hook stream).
