**Their words:**
- (none since last entry)

**What I did:**
- The Codex CLI returned a rewritten README: 109 lines and 1,049 words, down from 208 lines and 3,450 words, with short sections and tables. I checked its facts against the code and the old README and found nothing false, so I applied it unchanged.
- Flagged two omissions without changing them: the "Private by design" section no longer lists "no model calls / no network / no external memory" as bullets (only the Network section says it), and the line saying the plugin turns itself off with a message when python3 >= 3.9 is missing is gone.
- `./check` passes the README.

**Files changed:** README.md (not yet committed)

**Where it stands:** waiting for them to decide on the two omissions; Codex round 1 of the review loop is still running.
