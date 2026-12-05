**Their words:**
- (none since last entry)

**What I did:**
- Fix round D builder (python-dev, opus) reported all 15 whole-review findings and the regression items fixed: only single plain `nsit` commands auto-approved, no secret in stale.json, Bash writes to memory files secret-checked, one rule file per item, one supersede helper, CLI root walks up to the nearest memory folder, decision-nudge switch deleted, encoding-safe reads, read-only fallback, safe commit-msg hook; 46 unit tests pass on 3.9 and 3.15; full e2e 19/19 ($1.88). I committed and pushed it (1b39003).
- Started a python-dev (opus) simplification pass: the review's delete/simplify list, no behaviour change, line counts before/after, full e2e must stay 19/19.

**Files changed:** solution/**, tests/** (committed 1b39003)

**Where it stands:** not finished; simplification pass running; then README refresh and demo script.
