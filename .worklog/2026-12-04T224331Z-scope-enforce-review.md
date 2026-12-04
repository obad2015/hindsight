**Their words:**
- (none since last entry)

**What I did:**
- Scope-enforce reviewer (code-reviewer) returned BLOCK: the agent could lift its own blocks via an auto-allowed `nsit relax`, auto-guards picked the wrong path from rule text, denials counted as violations, glob/regex confusion, Bash splitting gaps. Saved to docs/reviews/scope-enforce-review-r1.md.
- Started a fresh python-dev (opus) fix round covering those 10 findings plus my 5 round-2 core follow-ups (redaction gaps, enforce None crash, test env hygiene), with decisions: only the user can lift a rule, auto-guard only on high-confidence phrasing, count only real breaks.

**Files changed:** docs/reviews/scope-enforce-review-r1.md

**Where it stands:** not finished; capture fix, expiry-fail and scope-enforce fix builders running.
