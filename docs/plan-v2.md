# Plan v2 (after 2 reviews, 6h build)

Supersedes docs/plan.md where they differ. Reviews: docs/reviews/.

## Decisions
- Judgment = main model (approach C). Hooks detect moments cheaply and nudge; Claude records via `nsit` CLI (auto-allowed). Deterministic core (approach A) does storage, rendering, matching, denial, expiry, staleness, redaction.
- B (haiku child call) cut from the build: recall capped by prefilter, unprobed inside hooks, judge-account auth risk. Optional late experiment only (Stop backstop).
- `nsit remember` writes the durable view deterministically: global -> root CLAUDE.md managed block line `- text: why (who, date)`; path-scoped -> `.claude/rules/nsit-<slug>.md` with `paths:`; until/task-scoped -> store only, hook-injected. `--replace "<old line>"` supersedes any line incl. hand-written (job 5).
- Store `.claude/nsit/` fully gitignored (`*`). One lock over every read-modify-write.
- Secrets: scrub in CLI + every hook output; PreToolUse denies Edit/Write/MultiEdit to CLAUDE.md, `.claude/rules/**`, `.claude/nsit/**` whose new content contains a secret; natural-phrase pattern ("token is X").
- Reminders that must land before a Bash/Write: deny the first time per session with the rule as reason; identical retry allowed and counted as violation. Edit-time reminders ride on Read context.
- Enforcement: matcher set at capture (`nsit enforce --rule --tool --match`), works on hand-written lines; every matcher hit = violation; >=2 or a user correction ("again", "I told you") -> block.
- Expiry: typed until (date, branch merged, path exists/absent) checked at SessionStart and lazily in PreToolUse (cached 60s); free-text conditions listed in briefing; done-phrases nudge `nsit expire <id>` with active list.
- Staleness: SessionStart + PostToolUse after mv/git mv/rm/Write scan backticked/slash tokens and commands (package.json scripts, Makefile targets, pyproject) in CLAUDE.md + rules; missing -> nudge to fix now; no git needed.
- Failures: PostToolUseFailure(Bash) records redacted fingerprint + nudge `nsit learn --bad --good --why` once the working way is found; Stop backstop once (stop_hook_active guard) if fail->success and no learn.
- Cut: bake-off matrix, judge abstraction, PreCompact, InstructionsLoaded, reverse sync, Stop proposals, caps/retire (beyond simple dedupe).

## Experiments ("try approaches")
Harness scenarios (tests/e2e) on 2 fixtures (Node+git, Python no-git), 1 repeat, empty-plugin validity gate. Variants compared on the same scenarios:
- V1 per-prompt targeted nudges (prefilter -> tailored additionalContext) + SessionStart standing instruction.
- V2 standing instruction only (no per-prompt nudges): cheaper, less noise.
- V3 V1 + heuristic capture stored anyway when Claude ignores the nudge.
Keep the best per scenario pass rate, then noise (false captures on chit-chat).

## Tickets
| T | What | Owner | After |
|---|---|---|---|
| core | skeleton, registry dispatch, store+lock, redact, CLI, render, auto-allow | python-dev | - |
| harness | runner, 2 fixtures, ~11 judge-style scenarios, validity gate | python-dev | - |
| capture | jobs 1+5: prefilter, nudges, standing instruction, briefing, secret write-guard | python-dev | core |
| scope-enforce | jobs 3+6: scope match, deny-first reminders, violations, enforce/escalate | python-dev | core |
| expiry-fail | jobs 2+4: until checks, done-phrase nudge, stale scan, failure nudge, Stop backstop | python-dev | core |
| variants | V1/V2/V3 runs, pick | main | all |
| docs | README (what, install, writes where, no network), marketplace owner, demo script, ./check | python-dev/main | variants |

Review per ticket: code-reviewer (fresh) round 1, main model round 2; fixes by a fresh coder.
