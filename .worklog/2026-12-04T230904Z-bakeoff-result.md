**Their words:**
- (none since last entry)

**What I did:**
- Bake-off agent (general-purpose) reported ($13.79): v1 32/32, v2 31/32, v3 32/32 across 16 scenarios x 2 repeats incl. 4 new harder natural-phrasing ones. Decision capture comes from the session-start instruction, not the per-prompt decision nudge (which only fired on noise); the correction nudge matters (v2's one miss); v3's heuristic never fired. Write-up in docs/experiments/nudge-variants.md. I committed and pushed it.
- Decision: next build a hybrid default (standing instruction + correction/done nudges, no decision nudge, drop v3) once the judge-sim fix round releases capture.py, then confirm hybrid vs v1 with 3 repeats.

**Files changed:** docs/experiments/nudge-variants.md, tests/e2e/scenarios/9a-9d, e2e results (committed e090686)

**Where it stands:** not finished; judge-sim fix and extensions running.
