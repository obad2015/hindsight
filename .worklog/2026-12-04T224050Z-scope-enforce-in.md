**Their words:**
- (none since last entry)

**What I did:**
- Scope-enforce builder (python-dev) reported jobs 3+6 done: scoped reminders (deny-once for Bash and new files), matcher lists per rule, escalation to block, `nsit why/enforce/relax`; 13 unit tests pass; a real 3-session smoke ended with the generated-file Edit denied. It found native .claude/rules files do not load for projects under /private/tmp.
- I committed scope.py, enforce.py and their tests (cli.py wiring waits for the core fix round, which is editing the same file).
- Started a fresh python-dev (opus) fix round on the capture review findings, plus moving the e2e sandbox under the home cache folder; started a fresh code-reviewer on the scope-enforce commit; told the expiry builder about the tmp issue and the matcher list schema.

**Files changed:** solution/lib/nsit/scope.py, solution/lib/nsit/enforce.py, tests/unit/test_scope_enforce.py (committed)

**Where it stands:** not finished; core fix, capture fix, expiry-fail builders and one reviewer running.
