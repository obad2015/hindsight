**Their words:**
- (none since last entry)

**What I did:**
- Fix-round builder (python-dev, opus) reported: facts never become task rules and task rules also surface on shared words (17 fixed, 15 kept); an unfixed failure with a named cause becomes a reminder before the same command next session (14 now 2/2, still fails without the plugin); harness allow-list covers env-prefixed commands (12 now 2/2); plus judge-sim-7 items: closing backtick kept, Ruby missing-env errors recognised, "nobody edits / hands off / leave alone" guards, lessons drop test-file arguments; README test count 81. Targeted e2e 14/14 ($1.84). Committed (9130ec6).
- Removed experiments/ (the three prototypes) in a normal commit after the merge; they stay in git history (8efe986).
- Started a fresh code-reviewer (opus) on 9130ec6.

**Files changed:** solution/lib/nsit/{failures,marker,scope}.py, tests/e2e/run, tests/unit, README.md (9130ec6); experiments/** removed (8efe986)

**Where it stands:** not finished; review running, then a final full regression and README results refresh.
