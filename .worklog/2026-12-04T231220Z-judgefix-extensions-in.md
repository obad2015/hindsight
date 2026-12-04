**Their words:**
- (none since last entry)

**What I did:**
- Judge-sim fix builder (python-dev, opus) reported 7 fixes: rules clipped at a word (240 chars), broader correction phrases that block the named rule, `nsit expire` allowed after the user says the condition is met, one break counter, read-only Bash never denied, comma-split scope paths; 27 unit tests pass; e2e 1, 3, 5b, 6, 8, 10a, 10b pass ($1.26). I committed it (f3fff4e) apart from cli.py, which also held another agent's edits.
- Extensions builder (python-dev) reported `nsit doctor` (retire unused rules, duplicates, contradictions, leftovers; one briefing line per day) and `nsit check` (commit-msg git hook backing enforced rules, `[nsit-allow]` override); 31 unit tests pass. I committed it with the cli.py/hookmain.py wiring (39c0abb).
- Started a python-dev ticket making a hybrid nudge the default (no per-prompt decision nudge, keep correction/done nudges, drop v3) with a 3-repeat confirmation run vs v1; started a fresh code-reviewer on f3fff4e.
- Queued: scope injections should stamp `last_used` so doctor does not propose retiring path/task rules that are in use.

**Files changed:** solution/lib/nsit/*, tests (committed f3fff4e, 39c0abb)

**Where it stands:** not finished; hybrid ticket and review running.
