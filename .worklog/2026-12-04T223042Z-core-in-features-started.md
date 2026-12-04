**Their words:**
- (none since last entry)

**What I did:**
- Core builder (python-dev) reported: hooks wiring, handler registry, locked store, redaction, `nsit` CLI with remember/list/expire/forget writing CLAUDE.md and rules files; 8 unit tests pass on Python 3.15 and 3.9; a real smoke session wrote a CLAUDE.md line. I committed and pushed it.
- Started a fresh code-reviewer on that commit, and two python-dev builders: capture (jobs 1+5: briefing, nudges, nudge variants, secret write-guard) and scope-enforce (jobs 3+6: scoped injection, deny-once reminders, enforcement matchers, `nsit why`).
- Noted: ./check warns one earlier work log entry contains an email-shaped string (likely the git clone URL). Earlier entries are not edited per the log rules.

**Files changed:** solution/**, tests/unit/** (committed f95d517)

**Where it stands:** not finished; harness builder, reviewer and two feature builders running.
