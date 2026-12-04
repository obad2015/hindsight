# Plan review A (technical soundness), 2026-12-04

Verdict: GO-WITH-CHANGES. Hook facts verified against docs + claude 2.1.337.

Findings (condensed):
1. Major: PreToolUse additionalContext lands after the call; Bash/new-file reminders arrive too late. Fix: deny first time per session with rule as reason; allow identical retry, count violation.
2. Major: job 6 should not depend on correction phrases; compile matcher at capture; every hit = violation; >=2 or correction -> block.
3. Major: redaction misses "token is X" / "password is pumpkin42". Add natural-phrase pattern + belt.
4. Major: committed memory.json puts any miss in git history. Gitignore all of `.claude/nsit/`.
5. Major: haiku child call unprobed inside hooks; latency + auth risk. Drop B.
6. Major: acceptEdits does not approve Bash in -p; fixture needs permissions.allow.
7. Major: render + Stop proposals + reverse sync too complex; plugin writes its own block/rules directly.
8. Minor: lock must cover full read-modify-write.
9. Minor: Python 3.9 compat; guard with `python3 -c 0`.
10. Minor: drop PreCompact/InstructionsLoaded; prune stale state at SessionStart.
11. Minor: free-text conditions via C nudges + briefing.
12. Minor: keep PEM pattern split for ./check.
13. Minor: systemMessage "remembered" + `nsit list` with who/when/why for the demo.
