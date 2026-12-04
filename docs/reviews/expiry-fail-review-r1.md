# expiry/stale/failures review round 1 (6850488): BLOCK

1. BLOCKER failures pairing: any later success sharing one word becomes a fix pair ("pytest" fail -> "pytest tests/test_a.py" ok; "git diff --exit-code" -> "git status"); Stop asks to learn; learned matcher then blocks a valid command. Nudge fires on every non-zero exit. Fix: pair only same-goal commands (same tool different args where error names env/config/tool cause, or different tool same goal like npm test -> make test); skip test runners failing on assertions, --exit-code, test/[, grep no match; Stop ask only when error text names a config/env/missing-tool cause.
2. MAJOR stale false positives: prose "client/server", dist/ on fresh clone, placeholder path/to/thing.ts, paths in code fences, extensionless imports; repeats every session. Fix: skip fences, bare paths only when they existed before (snapshot), skip gitignored, try extensions, persist shown keys per repo.
3. MAJOR command_problem: make -C dir, yarn workspace, multi-target lines "test unit:", GNUmakefile/makefile/include. Fix as named.
4. MAJOR basename hint picks first same-name file anywhere. Only unique and parent-similar.
5. MAJOR perf: git renames + walk per missing ref inside store lock; compute once per scan; cap by commits.
6. MAJOR branch_merged: fresh branch at main counts as merged. Store tip at creation / require branch tip != default tip and had commits beyond default.
7. MAJOR _resolve_branch substring match ("auth" -> oauth-cleanup); grep fallback on one word. Token match; no grep for one-word args.
8. MAJOR redact misses `curl -u admin:pass`, `-H "Authorization: token abc"`; failing commands persisted. Redact -u/--user x:y and Authorization values; or do not persist such commands.
9. MINOR contains_secret on scrubbed text never fires.
10. MINOR shlex.quote in suggested nsit learn command.
11. MINOR nested CLAUDE.md move hints use root not ref.base.
12. MINOR instruction_files walk on every Edit; check name first.
13. MAJOR tests for 1-7.
