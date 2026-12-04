**Their words:**
- (none since last entry)

**What I did:**
- Capture builder (python-dev) reported jobs 1+5 hooks done: 10 unit tests pass, and in a real 2-session smoke Claude followed the nudge, wrote the CLAUDE.md line, and cited it next session. I committed and pushed it.
- Core reviewer (code-reviewer) returned BLOCK with 16 findings: dedupe merging opposite rules, redaction false positives and misses, unscrubbed fields reaching CLAUDE.md, missing locks, `--replace` not superseding, hook merge dropping decisions, root detection. I started a fresh python-dev (opus) fix round on all of them.
- Removed committed __pycache__ files and added a root .gitignore.
- Started a fresh code-reviewer on the capture commit.

**Files changed:** solution/lib/nsit/capture.py, tests/unit/test_capture.py, tests/unit/test_store.py, .gitignore (committed)

**Where it stands:** not finished; harness, scope-enforce, core fix round and capture review running.
