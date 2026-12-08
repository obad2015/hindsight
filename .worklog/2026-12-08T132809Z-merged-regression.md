**Their words:**
- (none since last entry)

**What I did:**
- Regression agent (general-purpose) reported for the merged plugin: 46/52 (equal to the old baseline, 2 below the sayit arm); the empty-plugin gate holds; scenario 15 now passes 2/2 but control 17 regressed to 0/2 (Claude stored the staging port as a deploy-only task rule, which is now hidden from the briefing); 12 failed only on a harness allow-list gap; 14 fails in every arm; 1016 hook calls without errors, only intended denials, 2 plugin-caused approvals, 0 secrets found; $9.55. Report committed as docs/experiments/regression-merged.md.
- Started a python-dev (opus) fix round: facts never become task rules and task rules also surface when the prompt shares words with them (fixes 17 while keeping 15); a failed command with a named cause and no fix becomes a reminder before the same command next session (scenario 14); env-prefixed commands added to the harness allow-list (12).

**Files changed:** docs/experiments/regression-merged.md, tests/e2e/results (committed)

**Where it stands:** not finished; fix round and judge-sim-7 running.
