**Their words:**
- (none since last entry)

**What I did:**
- Simplification builder (python-dev, opus) reported: one git wrapper, one context-line formatter, one normaliser, shared regexes in one place, a new leaf module for the CLI parser so imports are top-level and acyclic, dead code removed; 2528 -> 2479 lines; 46 unit tests pass on 3.9 and 3.15; full e2e 19/19 ($1.87). I committed and pushed it (5785037).
- Started two general-purpose agents: a README rewrite matched to the current code plus a 3-minute demo video script (docs/demo.md), and a third judge simulation on a Go-style service in the shared folder outside the home folder (clean of personal instructions) with new moments (version-tag holds, retracting a rule, Bash-write violations, code-review "never/always" noise, DSN secret).

**Files changed:** solution/**, tests/unit/** (committed 5785037)

**Where it stands:** not finished; README/demo and judge-sim-3 running.
