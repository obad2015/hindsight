**Their words:**
- (none since last entry)

**What I did:**
- Small-fix builder (python-dev) reported: capture test updated, nudge text uses --glob/--regex, e2e runner gained --env, scenario 6 now shows a real hook denial. Full e2e suite on the main-model approach: 12/12 pass, $1.62. I committed and pushed it (9dc64a6).
- Started a general-purpose agent on the approach bake-off: nudge variants v1/v2/v3 x 2 repeats on a snapshot of that commit, plus 4 harder natural-phrasing scenarios and noise counts, write-up to docs/experiments/nudge-variants.md, budget $18.

**Files changed:** capture.py, test_capture.py, tests/e2e/run, scenario 6, e2e results (committed)

**Where it stands:** not finished; expiry fix, judge simulation and bake-off running.
