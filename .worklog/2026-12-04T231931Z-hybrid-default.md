**Their words:**
- (none since last entry)

**What I did:**
- Hybrid-nudge builder (python-dev) reported: hybrid is the default (session-start instruction + correction/done nudges, no per-prompt decision nudge), v2/v3 removed; confirmation run 3 repeats x 11 scenarios: hybrid 33/33, v1 33/33, with hybrid sending 9 per-prompt nudges vs 27 and none on the noise scenario ($9.11). I committed and pushed it (0b83a8b).
- Round 2 (me): read capture.py's standing instruction and prefilters; no blocking issues. README line on variants needs a refresh (queued for the final docs pass).

**Files changed:** solution/lib/nsit/capture.py, tests/unit/test_capture.py, docs/experiments/nudge-variants.md (committed)

**Where it stands:** not finished; judge-fix review round running; next a second judge simulation and the docs pass.
