**Their words:**
- (none since last entry)

**What I did:**
- Capture fix builder (python-dev, opus) reported all 9 findings fixed: allowlist-based auto-allow (only remember/list/why/learn), rebalanced prefilter over a 27-phrase table, conditional nudge wording; 23 unit tests pass on 3.9 and 3.15; e2e scenarios 1, 5a, 5b, 7 (secrets), 8 (chit-chat) all pass on the main-model approach for about $1. E2e sandboxes now live under the home cache folder. I committed and pushed it.
- Started a general-purpose agent drafting the submission README from the actual code (old brief kept as docs/challenge-brief.md) and setting the marketplace owner.

**Files changed:** solution/lib/nsit/capture.py, tests/unit/test_capture.py, tests/e2e/run (committed 00cfa30)

**Where it stands:** not finished; expiry-fail, scope-enforce fix and README agents running.
