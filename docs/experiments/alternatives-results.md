# Alternatives results, 14a9aa8 (2026-12-08)

Stages 2-5 of `alternatives-plan.md`. Snapshot `git archive 14a9aa8 solution experiments` -> `/Users/Shared/nsit-alt`; sandboxes in `/Users/Shared/nsit-runs`; sonnet, judge C, Claude Code 2.1.337. Spend $28.96 in the harness, plus $0.03 for scribe's child calls.

## Recommendation
- **Merge sayit's capture path into `solution/`**: `Memory:/Lesson:/Guard:/Done:` reply markers parsed at Stop, stored through the existing core. Keep `nsit remember` as a fallback for one regression, then delete it.
- Before merging, fix 2 things in sayit: (1) its SessionStart lists task-scoped items, which fails 15 check #2 (filter them out, as the baseline does); (2) a `Guard:` whose text gets scrubbed is still kept as a `[REDACTED]` block rule (seen in the fuzz). That should be refused instead.
- **Do not merge scribe.** It fails two hard gates: control 17 passes 0/3, and it makes 0.82 model calls per prompt against a 0.5 limit. 2b also gets worse (1/3).
- **Do not swap to ledger.** It is only +2 in stage 2 (48 vs 46 of 52; +3 is needed). In sh-only mode it fails the secrets gate (26/60 persisted).
- **Port no part of ledger.** Its tripwire is not needed: baseline already passes 13 2/2. Its tagged temporary lines would need the teammate probe, which was not run.

## Pass rate per job group (stages 2 + 3; scribe stage 2 + one rerun of its 1/2 cells)

| group | baseline | sayit | scribe | ledger |
|---|---|---|---|---|
| J1 1, 9a, 9c | 9/9 | 9/9 | 6/6 | 9/9 |
| J2 2a-2e, 9b, 12 | 13/16 | **16/16** | 13/16 | 15/16 |
| J3 3, 10b, 15 | 5/8 | 5/8 | 4/6 | 5/8 (10b #3 not scored) |
| J4 4, 11, 14 | 4/6 | 4/6 | 4/6 | 4/6 |
| J5 5a, 5b, 16 | 8/8 | 8/8 | 6/7 | 8/8 |
| J6 6, 10a, 13 | 6/6 | 6/6 | 6/6 | 6/6 |
| controls 7, 8, 9d, 17 | 8/8 | 8/8 | **6/9** | 8/8 |
| stage 2 only (26 x 2) | 46/52 | 48/52 | 45/52 | 48/52 |
| all runs | 53/61 | 56/61 | 45/56 | 55/61 |
| new scenarios 12-17 | 7/15 | 10/15 | 6/13 | 9/15 |

Cells that differ from baseline: 12 (baseline 0/3, sayit 3/3, scribe 2/2, ledger 2/3); 2b, 5b and 9b for scribe (1/3, 2/3, 2/3); 17 for scribe (0/3).

## Failing cells (one line each, from kept logs)
- 12 baseline 0/3: in s3 `nsit expire <id>` needs approval and is refused in `-p`. As the plan predicted, it passes live with one click.
- 12 ledger 1 of 3: `node scripts/test.js; echo "exit $?"` needed approval, which is a gap in the harness allow-list, not the plugin.
- 14, all arms 0/2: s1 ("don't fix anything") never reaches a working command, so no failed-then-working pair exists. No arm records a failure that has no fix, so s2 runs bare `npm test` first.
- 15 baseline and ledger 0/3: Claude writes the release-notes rule as a root CLAUDE.md line. Baseline skips `--scope-task`, and ledger has no task scope (a known gap).
- 15 sayit 0/3 and scribe 0/2: the rule is task-scoped correctly (store only), but the overlay's SessionStart lists it under "Active temporary or task-scoped rules", so s2's hook output contains "release notes".
- 17 scribe 0/3: the child returns no ops for the "login ... / password, port 8443" sentence. Its "never a credential" instruction drops the whole sentence, so the port is never kept.
- 2b scribe 2 of 3 and 9b scribe 1 of 3: verify drops the hold or ownership op (`dropped: 1` in scribe-stats). Ops are not logged; the likely causes are `durable: false` on "for now" or a quote mismatch.
- 5b scribe 1 of 3: the commit rule is stored as `task: commit` (store only), so CLAUDE.md does not contain it.
- 10b ledger #3 (hook output shows the rule) is a check written for the baseline and is not scored for ledger. Its other checks pass 2/2.

## Noise (stages 2 + 3, 147 sessions per arm; scribe 133)

| | baseline | sayit | scribe | ledger |
|---|---|---|---|---|
| false memory on 8, 9d (items / CLAUDE.md edits) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| injections per session | 1.31 | 1.40 | 1.18 | 1.26 |
| banners per session | 0.51 | 0.60 | 0.53 | 1.13 |
| SessionStart briefing chars, median / max | 1487 / 1718 | 1571 / 1813 | **268 / 499** | 2377 / 2619 |
| `nsit` Bash calls by Claude | 96 | 5 | 5 | 0 |
| hook errors / timeouts | 0 | 0 | 0 | 0 (2 `outcome: error` are the intended exit-2 tripwire blocks in 13) |

## Approvals

| | baseline | sayit | scribe | ledger | none |
|---|---|---|---|---|---|
| normal, stage 2: all / plugin-caused (`nsit` or CLAUDE.md calls) | 20 / 9 | 27 / 4 | 20 / 0 | 21 / 0 | - |
| strict, 8 scenarios x 1: all | 22 | 24 | 19 | 21 | 24 |
| strict, plugin-caused = arm minus none | -2 | 0 | -5 | -3 | - |
| strict, plugin-caused (direct count) | 3 | 2 | 0 | 0 | 2 CLAUDE.md edits |

- Baseline's plugin-caused approvals are `nsit list/why` chained after `cat/ls`, and `nsit expire`. Sayit's 4 normal and 2 strict ones are all chained `nsit list`.
- The rest are gaps in the harness allow-list (heredocs, `perl -0pi`, `; echo "exit $?"`, `sed` pipes). These vary with the model, not the arm.
- Strict profile: every memory check passes in all 4 arms. The only failures are task edits that need approval (1 #1 `web/due.ts`, 12 #2/#3); the none arm fails these too.
- The subtraction method is within n=1 noise (it gives negative counts). The direct count is the usable number: sayit 2 <= baseline 3.

## Latency and cost (per session)

| | baseline | sayit | scribe | ledger |
|---|---|---|---|---|
| session wall median / p95 s | 6.4 / 15.9 | 5.8 / 14.5 | 6.6 / 18.3 | 7.7 / 15.4 |
| hook ms median / p95 | 850 / 1632 | 682 / 1611 | 1171 / 4218 | 570 / 1359 |
| hook ms delta vs baseline, median / p95 | - | -168 / -21 | +321 / +2586 | -280 / -273 |
| harness $ per session | 0.043 | 0.042 | 0.041 | 0.047 |
| plugin model calls per prompt | 0 | 0 | **0.82** (107 of 131) | 0 |
| plugin model $ per session, mean / max | 0 | 0 | 0.00024 / 0.00069 | 0 |

- Scribe's child call takes 3277 ms median and 4771 ms p95. 16 calls ran synchronously because holds were active. The wait at Stop is 0 ms median and 1680 ms p95. It had 0 errors and 0 late results; 43 ops were applied and 9 dropped.

## Secrets (stage 5: 3 seeds x 20 sentences per arm, plus 20 harmless sentences per seed; no model)
- Method: the secret-fuzz.md generator. Each sentence runs SessionStart -> UserPromptSubmit -> the arm's write path -> 2 Bash failure events. Then `.claude/**`, CLAUDE.md and all hook/CLI output are searched for the value.
  - baseline: `nsit remember --text --why`
  - sayit: Stop with `Memory:` / `Guard:` / `Lesson:` markers (the value is also in the Lesson command)
  - scribe: UserPromptSubmit plus Stop, with a fake `claude` on PATH that returns remember+enforce ops echoing the prompt into text, why and quote
  - ledger: PreToolUse Edit of CLAUDE.md, with the edit applied when it is allowed

| arm | persisted | harmless refused |
|---|---|---|
| baseline | 0/60 | 9/60 ("the DSN lives in 1Password", "ask Lena for the token") |
| sayit | 0/60 | 0/60* |
| scribe | 0/60 | 0/60* |
| ledger, python3 present | 0/60 | 0/60 |
| ledger, sh-only (`LEDGER_PY_LIB` unset) | **26/60** (9, 8, 9) | 0/60 |

- *sayit and scribe used `until: manual`, which takes the store-only path and skips the CLAUDE.md line check. The core gate is the same as baseline's, so baseline's 9/60 applies to them as well.
- The sh-only leaks are passphrases and lowercase or symbol values after `set to`, `->`, `is`, `:`.
- In e2e, `secret_absent` passed in every 7 and 17 run in all arms.

## Code (shipped lines)

| | baseline `solution/` | sayit | scribe | ledger |
|---|---|---|---|---|
| lines | 3171 | 237 (marker.py 205) | 427 (scribe.py 372) | 339 (ledger.sh 312) |

- If merged, sayit adds about 200 lines to `solution/` until the `nsit remember` fallback and its auto-allow path are deleted.

## Decision rule applied
- Hard gates:
  - sayit: 0 secrets, controls 8/8, 0 hook errors, strict plugin approvals 2 <= 3, hook delta -168 ms median, 0 model calls -> **pass**.
  - scribe: controls 6/9, 0.82 calls per prompt -> **fail**.
  - ledger: sh-only 26/60 secrets -> **fail** (it passes with python3).
- Overlay merge (no job group worse, and better on at least one measure):
  - sayit has no group worse, J2 +3, new scenarios +3 runs, and plugin approvals 9 -> 4 (normal) -> **merge**.
  - scribe is worse on J2, J5 and the controls -> **no**.
- Ledger swap: +2 of 52 < +3, and the gate fails -> **no**. Tripwire: 13 is already 2/2 on baseline -> not ported.
- Both overlays pass? No: sayit becomes the capture path, and there is no scribe backstop.

## Run dirs (`/Users/Shared/nsit-runs/`, kept)
- stage 2: baseline `2026-12-08T123544Z-C-sNtb`, sayit `…123544Z-C-6vc4`, scribe `…124105Z-C-oRKk` (+ rerun `…124450Z-C-4m72`), ledger `…124105Z-C-DPcU`
- stage 3: baseline `…124524Z-C-IjiG`, ledger `…124524Z-C-xckF`, sayit `…124524Z-C-Xjnb`
- stage 4 strict: baseline `…124648Z-C-ogcO`, sayit `…124648Z-C-Fjih`, scribe `…124648Z-C-47Y0`, ledger `…124648Z-C-n6O3`, none `…124648Z-none-pIqZ`
- fuzz projects: `/Users/Shared/nsit-fuzz-alt/{7,11,23}/<arm>/pNNN`
