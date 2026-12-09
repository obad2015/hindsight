**Their words:**
- "still try: Pruning duplicate tests: I haven't done it. Cutting safely means mapping which tests overlap, reviewing the cut and rerunning everything, and that doesn't fit before 12:00. Squeezing it into the last 30 minutes risks deleting a test that guards something real. What gets scored is the main branch at the deadline, so after 12:00 any pruning would be for the repo's own sake, not the score."

**What I did:**
- Started a fresh python-dev coder to remove only clearly duplicated tests or table rows (12-minute cap), with a required check: line coverage of solution/lib/nsit before and after must be equal, and both Pythons stay green. Plan: quick review of the cut, then commit by about 11:52, or drop it if it isn't clean.

**Files changed:** none yet (entry left uncommitted until the next real commit)

**Where it stands:** not finished; pruning and README round 3 running.
