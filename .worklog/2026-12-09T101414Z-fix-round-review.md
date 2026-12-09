**Their words:**
- (none since last entry)

**What I did:**
- The python-dev coder reported all six fixes done, each with a test: 87 tests pass on Python 3.9 and 3.15, `./check` has no FAIL; 8 files, +38/-16; nothing committed.
- My own check: `--why` defaults to empty so the new whitespace collapse can't crash, a fence with an info string still works, and mixed brace and plain globs split correctly.
- Started two independent reviews of the uncommitted diff in parallel: a fresh opus code-reviewer and the Codex CLI (read-only).

**Files changed:** solution/lib/nsit/{cli,expiry,marker,stale,store}.py, tests/unit/{test_expiry_fail,test_marker,test_store}.py (by the coder, not committed)

**Where it stands:** not finished; waiting for both reviews before committing.
