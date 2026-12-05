**Their words:**
- (none since last entry)

**What I did:**
- Round V builder (python-dev) reported: high-entropy values that start with "/" are no longer treated as paths; fuzz on 8 seeds: 0 persisted, 0 false positives; 68 tests pass on both Pythons. I committed and pushed it (65b1d66).
- Started a general-purpose last full regression on HEAD (2 repeats + empty-plugin gate + secret scan) that also refreshes the README results numbers.
- Updated my own memory note for this project (state, test-setup traps, what remains for the person).

**Files changed:** solution/lib/nsit/redact.py, tests/unit/test_redact.py (committed 65b1d66)

**Where it stands:** not finished; last regression running.
