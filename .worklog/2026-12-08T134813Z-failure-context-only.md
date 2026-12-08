**Their words:**
- (none since last entry)

**What I did:**
- Fix-round builder (python-dev, opus) reported all 7 review items fixed: unfixed failures kept only for a missing env var / npm script / make target, context only, exact command, cleared on later success; lesson text keeps the original commands and guards need a test-file argument; task items need a keyword or a distinctive shared word; prohibition patterns tightened; env names merged. 83 tests pass on both Pythons; e2e 13/14 ($1.47). The one miss: scenario 14, because a context-only note did not stop Claude from running the failing command once. Committed (f4b35e8).
- Decision on its open question: a kept setup failure denies the exact same command once per session with the cause (never counts violations, never escalates, cleared on success); started a small python-dev ticket for that.

**Files changed:** solution/lib/nsit/{failures,marker,scope}.py, tests/unit, README.md (committed f4b35e8)

**Where it stands:** not finished; small ticket running, then final regression and README results.
