**Their words:**
- (none since last entry)

**What I did:**
- Harness builder (python-dev) reported: runner, 2 fixtures (Node+git, Python no-git), 12 scenarios; with an empty plugin all 10 job scenarios fail and both controls pass (validity gate holds), about $4.3 spent. Learned project allow-lists are ignored in untrusted -p runs, so the runner passes --allowedTools. I committed and pushed it.
- Started a python-dev builder on jobs 2+4 (expiry, staleness, failure lessons), told to iterate on the matching e2e scenarios.
- Capture reviewer (code-reviewer) returned BLOCK: a quoting trick lets a crafted `nsit` command run anything without a prompt; relax/forget should not be auto-allowed; prefilter too noisy and misses natural phrasing. Saved to docs/reviews/capture-review-r1.md; fix queued for the next free builder slot.

**Files changed:** tests/e2e/**, tests/fixtures/** (committed), docs/reviews/capture-review-r1.md

**Where it stands:** not finished; scope-enforce, core fix round and expiry-fail builders running.
