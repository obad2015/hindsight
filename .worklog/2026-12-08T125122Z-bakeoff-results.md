**Their words:**
- (none since last entry)

**What I did:**
- Bake-off agent (general-purpose, opus) reported on 26 scenarios x 2 x 4 arms plus strict runs and a secret fuzz ($28.96 + $0.03 model calls): stage 2 baseline 46/52, sayit 48/52, ledger 48/52, scribe 45/52; on the 6 new scenarios baseline 7/15, sayit 10/15, ledger 9/15, scribe 6/13. sayit passes every hard gate (0 secrets, controls 8/8, fewer plugin-caused approvals, faster hooks, no model calls) and the merge rule (no group worse, J2 +3). Scribe fails control 17 and the model-call rate cap; ledger misses the swap bar and leaks 26/60 secrets without python3. Recommendation: merge sayit's capture path, with two fixes. Results committed as docs/experiments/alternatives-results.md (d49d768).
- Started a python-dev (opus) merge: sayit's marker capture into solution/, the two fixes (no task rules in unrelated briefings; refuse scrubbed markers), the stale-ancestor project-root bug, unit rows, README update, then the full suite and strict runs.

**Files changed:** docs/experiments/alternatives-results.md, tests/e2e/results (committed d49d768)

**Where it stands:** not finished; merge running.
