**Their words:**
- [pasted: Slack thread, organizer answer that voiceover is not required, about 6 lines]
- [pasted: Slack thread, organizer answer that a 3:16 video is fine, about 5 lines]

**What I did:**
- Fable planning agent (tech-lead persona, Fable model, max effort) delivered docs/experiments/alternatives-plan.md; its persona could not write the repo, so it staged the file in the scratchpad and I copied it in and committed it. It verified features from the installed Claude Code binary and changelog, not by running commands or docs (stated in the plan).
- The three alternatives: `sayit` (Claude writes a `Memory:` line in its reply; the Stop hook stores it, no tool call, no model call), `scribe` (a small haiku child call on detected moments returns typed memory operations that hooks verify and write; replaces the English phrase lists), `ledger` (CLAUDE.md is the only store, tagged lines, ~330 lines of POSIX sh, a tripwire instead of a shell parser). Plus 6 new harder scenarios, a strict no-auto-approve profile, a $40 budget and a decision rule (merge parts only if no job group gets worse; freeze Tue 23:00 CET).
- Started three agents (opus): harness deltas + 6 new scenarios with baseline numbers, the scribe prototype, the ledger prototype. sayit starts when a slot frees.

**Files changed:** docs/experiments/alternatives-plan.md (committed eec129d)

**Where it stands:** not finished; three builders running.
