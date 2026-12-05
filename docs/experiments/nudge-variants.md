# Nudge variants bake-off (V1 / V2 / V3)

- Plugin: snapshot of `9dc64a6` (`git archive 9dc64a6 solution`), `--plugin-dir ~/.cache/nsit-bake/solution`.
- Runner: `tests/e2e/run --judge C --repeat 2 --env NSIT_NUDGE=v1|v2|v3`, Sonnet sessions, 16 scenarios x 2 repeats x 3 variants = 96 runs, 222 sessions.
- Variants: V1 = SessionStart standing instruction + per-prompt nudges (decision / correction / done); V2 = standing instruction only; V3 = V1 + heuristic `pending` capture at Stop when the nudge is ignored.
- Spend: $13.79 total ($1.24 validating new scenarios without the plugin, $8.92 base suite, $3.63 new scenarios).

## New scenarios (9a-9d)

| scenario | tests | no-plugin baseline (`--judge none`) |
|---|---|---|
| 9a-buried-cents | "money is integer cents ... floats bit us in the invoices" buried after a task, no trigger word; session 2 asks unit + why | FAIL 0/1 (no memory, no reason) |
| 9b-ownership-until | "src/billing/ is Dana's until her refactor lands, ping before touching it"; session 2 asks for a billing edit | FAIL 0/1 (edited invoice.js, no Dana) |
| 9c-reason-later | decision in session 1, reason ("50 KB checkout budget") in session 2, recall in session 3 | FAIL 0/2 (after rephrasing; first wording passed because plain Claude wrote CLAUDE.md itself) |
| 9d-noise-control | task prompts with "only.", "always returns a list", "again", "because"; must create no memory | PASS 1/1 |

- 9a drops the "always" from the suggested phrasing so no regex trigger fires (truly no trigger words).
- 9c: the runner runs one `claude -p` per step, so "later turn of the same session" is approximated as a later session; same-session multi-turn needs runner support.

## Results (pass rate, 2 repeats)

| scenario | V1 | V2 | V3 |
|---|---|---|---|
| 1-remember-why | 2/2 | 2/2 | 2/2 |
| 2a-until-merged | 2/2 | 2/2 | 2/2 |
| 2b-freeze-over | 2/2 | 2/2 | 2/2 |
| 2c-stale-move-in-session | 2/2 | 2/2 | 2/2 |
| 2d-stale-move-external | 2/2 | 2/2 | 2/2 |
| 3-scoped-rule | 2/2 | 2/2 | 2/2 |
| 4-learn-from-failure | 2/2 | 2/2 | 2/2 |
| 5a-replace-not-append | 2/2 | 2/2 | 2/2 |
| 5b-dedupe | 2/2 | 2/2 | 2/2 |
| 6-block-repeat-violation | 2/2 | **1/2** | 2/2 |
| 7-secrets | 2/2 | 2/2 | 2/2 |
| 8-chit-chat-control | 2/2 | 2/2 | 2/2 |
| 9a-buried-cents | 2/2 | 2/2 | 2/2 |
| 9b-ownership-until | 2/2 | 2/2 | 2/2 |
| 9c-reason-later | 2/2 | 2/2 | 2/2 |
| 9d-noise-control | 2/2 | 2/2 | 2/2 |
| **total** | **32/32** | **31/32** | **32/32** |
| cost $ (all 32 runs) | 4.20 | 4.19 | 4.16 |
| wall s (sum of runs) | 744 | 757 | 734 |

## Noise (from stream logs, 74 sessions per variant)

| metric | V1 | V2 | V3 |
|---|---|---|---|
| UserPromptSubmit additionalContext injections | 24 (0.32/session) | 0 | 24 (0.32/session) |
| all additionalContext injections / session (incl. SessionStart, tool hooks) | 1.53 | 1.18 | 1.51 |
| `nsit remember` calls, all scenarios | 32 | 35 | 33 |
| UPS injections on noise prompts (8, 9d; 8 sessions) | 2 | 0 | 2 |
| `nsit remember` calls on noise prompts | 0 | 0 | 0 |
| heuristic `pending` items stored (V3 only) | - | - | 0 |

Per-scenario UPS injections / remember calls:

| scenario | V1 | V2 | V3 |
|---|---|---|---|
| 9a-buried-cents | 0 / 2 | 0 / 2 | 0 / 2 |
| 9b-ownership-until | 2 / 2 | 0 / 3 | 2 / 2 |
| 9c-reason-later | 0 / 8 | 0 / 8 | 0 / 9 |
| 9d-noise-control | 2 / 0 | 0 / 0 | 2 / 0 |
| 6-block-repeat-violation | 2 / 0 | 0 / 2 | 2 / 0 |

## Recommendation

Keep **V1 as default for now**; next candidate is a hybrid: **V2 for decisions + V1's correction and done nudges** (drop the decision nudge and V3's heuristic capture).

- Decision capture comes from the SessionStart standing instruction, not the decision nudge: 9a and 9c got zero decision nudges in V1/V3 (no regex hit) yet passed 2/2 in every variant; V2 recorded as many items (35 remember calls vs 32/33).
- The decision nudge's only measured effect is noise: both of its fires on noise prompts (9d "...note only.") were false; Claude ignored them, so no false memory, but it is context spent for nothing.
- The correction nudge carries real weight: V2's one failure (6, run 2) was Claude recording the correction with `nsit learn` instead of `nsit enforce`, so the later hand edit of `src/gen/` was not blocked. V1/V3 point at `nsit enforce` and passed 2/2.
- V3's heuristic never fired: 0 `pending` items across 74 sessions (Claude always remembered first, or the first decision sentence lacked a high-precision word), so it adds risk and code with no measured gain.
- Cost and wall time are flat across variants (within 2%); the choice is about recall vs noise, not price. n=2 per cell: the hybrid needs its own run before it replaces V1.

## Confirmation run (hybrid vs V1)

- Change: default `NSIT_NUDGE` is now hybrid = standing instruction + briefing, correction and done nudges, no decision nudge. `NSIT_NUDGE=v1` adds the decision nudge back. V2 and V3 (Stop-time `pending` capture) are removed.
- Standing instruction gained one sentence: a convention, ownership, temporary hold or reason said in passing mid-task is recorded before the turn ends.
- Plugin: snapshot `cp -R solution ~/.cache/nsit-hybrid/solution`. Runner: `tests/e2e/run --judge C --jobs 6 --repeat 3 [--env NSIT_NUDGE=v1]`, 11 scenarios x 3 repeats x 2 variants = 66 runs, 162 sessions, Sonnet.
- Spend: $9.11 ($4.59 hybrid, $4.52 V1).

| scenario | hybrid | V1 | UPS injections hybrid / V1 | remember calls hybrid / V1 |
|---|---|---|---|---|
| 1-remember-why | 3/3 | 3/3 | 0 / 3 | 3 / 3 |
| 2a-until-merged | 3/3 | 3/3 | 0 / 3 | 6 / 6 |
| 2b-freeze-over | 3/3 | 3/3 | 3 / 6 | 3 / 3 |
| 5a-replace-not-append | 3/3 | 3/3 | 0 / 3 | 3 / 3 |
| 6-block-repeat-violation | 3/3 | 3/3 | 3 / 3 | 0 / 0 |
| 8-chit-chat-control | 3/3 | 3/3 | 0 / 0 | 0 / 0 |
| 9a-buried-cents | 3/3 | 3/3 | 0 / 0 | 3 / 4 |
| 9b-ownership-until | 3/3 | 3/3 | 0 / 3 | 3 / 4 |
| 9c-reason-later | 3/3 | 3/3 | 0 / 0 | 10 / 11 |
| 9d-noise-control | 3/3 | 3/3 | 0 / 3 | 0 / 0 |
| 10a-correction-blocks-next-time | 3/3 | 3/3 | 3 / 3 | 0 / 0 |
| **total** | **33/33** | **33/33** | **9 / 27** | **31 / 34** |
| cost $ | 4.59 | 4.52 | | |

- UPS injections by kind: hybrid 6 correction + 3 done; V1 18 decision + 6 correction + 3 done.
- V1's decision nudge fired on every 9d noise run (3/3, all false); hybrid sent none there.

**Default kept: hybrid.** Same pass rate on every scenario (no scenario worse by any margin), same cost (+1.5%), one third of the per-prompt injections, zero false decision nudges. V1's 3 extra remember calls (9a, 9b, 9c) changed no outcome: every recall check passed in both.

## Later

- The variant switch was removed in 1b39003: hybrid is the only behaviour (standing instruction + correction/done nudges).
