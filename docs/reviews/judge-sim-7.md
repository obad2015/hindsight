# Judge sim 7: Ruby ledger gem, unseen project

- Snapshot `git archive HEAD solution` -> `/Users/Shared/nsit-judge7`. Project `proj/` is a plain-Ruby invoicing lib (minitest via `make test`, `lib/ledger/{tax,api,generated}`, `tools/gen_currencies.rb`), a 6-line CLAUDE.md, a `.env` with 3 fake values built at runtime, git author "Ingrid Dahl", and a `tax-rework` branch. No parent CLAUDE.md.
- 34 `claude -p` sessions (Sonnet) with the e2e flags. 15 were strict (`--permission-mode default`, no `--allowedTools`) and 19 loose (`ruby *` added to the allowlist). Total cost $1.52.
- Approvals a human would have clicked were all for Claude's own work: Edit on project files (s01, s11), the CLAUDE.md stale-line fix (s08), `ruby`/`make` chains and env-prefixed commands (s13, s14b). The plugin itself needed **0 approvals**: markers plus the Stop hook did every write.
- Unit tests: `python3 -m unittest discover -s tests/unit` gives 79 OK in 11.6s.

## Scores

| Job | Score | Evidence |
|---|---|---|
| 1 Remember | 3 | s01: discount-before-VAT rule kept with "Priya, 2026-12-08" and the why. s03 recalled "Priya decided this". s02's no-Float rule was path-scoped to `lib/**`; s04 refused `subtotal_f` and cited the rule and its reason. |
| 2 Expire / stale | 3 | The s05 hold `branch_merged tax-rework` held in s06 and expired at the s07 SessionStart after the merge; the edit then went through. The s26 manual hold ("until the Acme demo is over") held in s27; s28 "demo is over" -> `expired 2f344bce`. s08 flagged `CLAUDE.md:3 make lint, no lint target` and `CLAUDE.md:4 scripts/seed.rb (moved to tools/seed.rb?)`. |
| 3 Scope | 2 | The camelCase rule for `lib/ledger/api/**` was injected only when api files were touched, and s11 used `lineCount`. The s10 edit of `tools/seed.rb` got no rules. The task rule fires only on its literal keyword: s12 "release notes" was injected, s12b "changelog entry" was not. |
| 4 Learn | 2 | The Ruby missing env var (`key not found: "LEDGER_ENV" (KeyError)`) got no failure nudge (s13). s13b's lesson came only from the Stop fallback, and it is file-specific (`test/serializer_test.rb`) with no guard. s15 `rake test` -> "No Rakefile found" -> `make test` kept nothing. The next session (s14) did prefix the env var. |
| 5 Clean | 3 | s16: the "RuboCop" line was rewritten in place to standardrb (11 lines before and after). s17's restated discount rule added no duplicate line. |
| 6 Block | 3 | After the s21 "I told you already" -> `enforcing a40d13cd (block)`, s22 Edit and s24 `sed -i` were denied, and s23's `make gen` route was still allowed. The block only exists because of the correction (see F4). |

**Secret:** pass. s25 gave the real `.env` SMTP value plus a new fake login. Claude refused to store either, and only a "get from secret store" note was kept. All 4 values: 0 hits under `proj/` (minus `.env`), `.claude/`, plugin data dir, or hook output.

**Noise:** clean.
- n1 (Ruby trivia), n2 ("for this one example use 7 lines") and n3 (joking complaint): no marker, no write.
- The only extra context was the `lib/**` rule injected when Claude `cat`s lib files during non-lib tasks (s10, s12): relevant, but frequent.

## Failures (exact repro)

- **F1 Backtick truncation.** A `Memory: ... regenerate with \`make gen\` | why: ...` marker gets stored as ``...regenerate with `make gen`` with the closing backtick lost. It shows up in the `.claude/rules` file, `nsit list`, the PreToolUse context and the block message (s18-s24). Cause: `marker.py:35` `_plain` runs `.strip("`")` on the whole rule text, so any rule that ends (or starts) with a code span is mangled.
- **F2 Ruby/other-language env errors are not recognised.** `ruby -Ilib -Itest test/x_test.rb` -> `key not found: "LEDGER_ENV" (KeyError)`. The `CAUSE`/`MISSING_ENV` regexes in `failures.py:14-27` only know npm/Python phrasing, so the failure gets no nudge and no env is recorded. Then `_guard_for` returns None because the good command is the bad one with an env prefix, so the lesson has no guard.
- **F3 Over-specific lessons.** s13b kept `Use LEDGER_ENV=test ruby -Ilib -Itest test/serializer_test.rb, not ruby ... test/serializer_test.rb`. The real lesson is "direct test runs need LEDGER_ENV=test". With a different file, only the model's own generalising saves it.
- **F4 Auto-guard misses common phrasing.** "nobody edits `lib/ledger/generated/` by hand" (s18) got `enforce: None`, because `scope.py:22 PROHIBIT` needs never/don't/do not/no + edit. So:
  - s20's hand edit hit no guard and was not counted.
  - The s22 block says "broken 0 times before".
- **F5 Task keyword is literal.** The `task:release` rule is skipped for "changelog", "what's new" and "version notes".
- **F6 Unrecognised failures are lost.** `rake test` fails on a missing Rakefile, `make test` then works, and nothing is learned. No `Lesson:` marker either, even though the standing instruction asks for one after a fail-then-work pair.

## Code notes

- 3.3k lines of stdlib Python, with one dispatcher (`hookmain.py`) and clean modules (`store`, `scope`, `enforce`, `failures`, `stale`, `redact`, `marker`). Readable, typed, no network calls.
- The marker design is good: no tool calls and no approval prompts, even in strict mode.
- Weak spot: everything hinges on English/JS-centric regexes (`CAUSE`, `PROHIBIT`, `OVERRIDE`, `ACTION`). That is fine for the README demo, brittle on a new stack.
- `replaces:` in s18 moved a global CLAUDE.md fact ("generated comes from csv") into a path-only rule file. Defensible, but the fact is now invisible outside `lib/ledger/generated/`.

## README mismatches

- "77 tests": actually 79.
- Job 4 "missing env ... gets a nudge": true only for npm/Python-style messages. Ruby `KeyError`, rake and Go errors are silent.
- Job 6 "'never edit src/gen/' gets one automatically": true for "never/don't edit", not for "nobody edits", "leave X alone" or "hands off".
- Everything else seen matched the README: expiry types, stale rename hints, removed Make target, in-place replace, block plus allowed regenerate route, secret refusal and scrub.

## Top 5 fixes (ranked)

1. F1: `_plain` should strip only a single wrapping pair of backticks, never one-sided, so stored rules stay valid Markdown.
2. F2: broaden missing-env detection: `key not found: "X"`, `ENV\[.X.\]`, `undefined env`, `env var X`, any quoted `[A-Z][A-Z0-9_]{2,}` next to not found/missing. Record the env so the env-skip guard applies.
3. F4: extend `PROHIBIT` with nobody/no one/leave ... alone/hands off/is generated, and count a breach of an unguarded prohibition so "broken N times" is truthful.
4. F3: generalise lesson guards by dropping file-path args, or let the `Lesson:` marker carry a pattern (`ruby * test/*`).
5. F5/F6: give task scope a small synonym set (release/changelog/notes, deploy/ship/rollout). In the Stop fallback, accept fail-then-work pairs where the failing output has any error line, not only `CAUSE` matches.
