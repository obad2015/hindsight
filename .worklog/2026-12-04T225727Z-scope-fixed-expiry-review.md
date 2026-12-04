**Their words:**
- (none since last entry)

**What I did:**
- Scope-enforce fix builder (python-dev, opus) reported 15 findings fixed: only the user can lift a rule, safer auto-guards, only real breaks count, --glob/--regex, robust Bash splitting incl. Bash writes into guarded paths, redaction gaps closed. Scenarios 3 and 7 pass; 6 failed only because Claude now obeys the rule voluntarily so no denial is observable. One capture test expectation is outdated by design; the builder was blocked from editing that file (outside its brief). I committed the fix round and routed the test update to a new small-fix ticket.
- Started a python-dev small-fix ticket: that test row, capture nudge text for --glob/--regex, an `--env` flag on the e2e runner for the nudge-variant bake-off, scenario 6 wording, then a full e2e run.
- Expiry reviewer (code-reviewer) returned BLOCK: noisy failure pairing, stale-scan false positives, make/yarn misparse, wrong rename hints, slow git calls under the lock, fresh branches counted as merged, loose branch matching, curl credential forms not redacted. Saved to docs/reviews/expiry-fail-review-r1.md and started a fresh python-dev (opus) fix round.

**Files changed:** solution/lib/nsit/{enforce,scope,redact,cli}.py, tests (committed 58d99ad), docs/reviews/expiry-fail-review-r1.md

**Where it stands:** not finished; small-fix, expiry fix and judge simulation running.
