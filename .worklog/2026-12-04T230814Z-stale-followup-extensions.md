**Their words:**
- (none since last entry)

**What I did:**
- Stale follow-up builder (python-dev) reported: paths tracked in git HEAD but missing now count as having existed, uncommitted moves get a hint; new scenario 2e passes 4 of 5 runs on the main-model approach and fails with an empty plugin; 2c/2d still pass ($0.71). I committed and pushed it.
- Started a python-dev extensions ticket: `nsit doctor` (propose retiring unused rules, duplicates, contradictions, leftovers) and `nsit check` (turn enforced rules into a git pre-commit check).

**Files changed:** solution/lib/nsit/stale.py, tests/unit/test_expiry_fail.py, tests/e2e/scenarios/2e-stale-uncommitted-move.json (committed 7ae2756)

**Where it stands:** not finished; judge-sim fix, extensions and bake-off running.
