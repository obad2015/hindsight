**Their words:**
- (none since last entry)

**What I did:**
- The test-pruning coder (python-dev) removed nothing. It read the main tables and found no test or row that checks the same behaviour through the same code path as another (closest pairs listed, kept as unsure); 87 tests pass on both Pythons; its line-coverage check (a settrace script, since coverage.py is not installed) is unchanged at 2,520 lines but cannot see code run through the `nsit` CLI in child processes. Six test files were only scanned by name in the time limit.
- No code or test change to commit; committed and pushed the log entries.

**Files changed:** .worklog/ (held entries)

**Where it stands:** done; everything is pushed before 12:00 CET.
