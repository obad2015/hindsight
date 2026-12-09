**Their words:**
- "did you consider clean up ? after 6 month of working on the project, claude.md would get polluted, we need some sort of cleanup .. the  payments-v2 lock example is just noise after the branch is merged"

**What I did:**
- Checked the code and the demo project. Cleanup is built in: temporary holds never go into CLAUDE.md (only the gitignored memory.json) and are marked expired when their condition is met; a changed decision replaces its line; near-duplicates bump a counter; `nsit doctor` proposes removing unused, duplicate, contradicting, stale and over-200-line content, and SessionStart mentions it at most once a day. In the demo, CLAUDE.md is 9 lines with no billing line; the hold sits in memory.json as `expired`.
- Named the gap: expired items are never pruned from memory.json (gitignored, never loaded into context). Recommended not changing code before the deadline.

**Files changed:** none (entry left uncommitted until the next real commit)

**Where it stands:** waiting for them: whether to add a README line on cleanup.
