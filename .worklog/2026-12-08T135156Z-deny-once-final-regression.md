**Their words:**
- (none since last entry)

**What I did:**
- Small-ticket builder (python-dev) reported: a kept setup failure now denies the exact same command once per session with the cause, never counts violations or escalates, clears on success; 83 tests pass on both Pythons; e2e 5/6 ($1.08). The scenario-14 miss was a test artefact: Claude ran `TEST_DB_URL=... npm test`, a valid fix that the check's regex counted as a bare `npm test`. Committed the change.
- Fixed scenario 14's check myself (test data only): "bare npm test" now means no env prefix, and an env-prefixed run counts as the working command alongside `make test`. Committed.
- Started the final full regression (general-purpose): 26 scenarios x2, empty-plugin gate, strict runs, secret scan, compared with the bake-off and merged-regression numbers; it also updates the README results section.

**Files changed:** solution/lib/nsit/{failures,scope}.py, tests/unit/test_expiry_fail.py, tests/e2e/scenarios/14-fail-then-stop.json (committed)

**Where it stands:** not finished; final regression running.
