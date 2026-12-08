**Their words:**
- (none since last entry)

**What I did:**
- Sayit builder (python-dev, opus) reported: probe passed (Stop hook sees markers both in the final reply and earlier in the turn); 236 lines overlaying the core; smoke 10/10 with zero `nsit` calls by Claude and zero plugin-caused approvals in both profiles (strict 1-remember-why failed only because strict mode refused the task's own file write; memory checks passed); 14/14 capture moments got a marker, 0 false markers on the noise controls; secrets stored only as setting names. Weak spots: `until` sometimes typed as manual, one misattributed `who`, no detection of "acknowledged but no marker". Committed (14a9aa8).
- Started the full comparison (general-purpose, opus): all 26 scenarios x 2 x 4 arms (baseline, sayit, scribe, ledger), a third repeat on capture-heavy scenarios for the top arms, strict-profile runs, a 60-sentence secret fuzz through each arm's write path, scored per job group with the plan's hard gates and decision rule; budget about $35; writes docs/experiments/alternatives-results.md.

**Files changed:** experiments/sayit/** (committed 14a9aa8)

**Where it stands:** not finished; bake-off running.
