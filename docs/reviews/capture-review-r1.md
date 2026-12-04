# capture.py review round 1 (commit a207d61): BLOCK

1. BLOCKER capture.py:54 auto-allow scanner misses ANSI-C `$'...'` quoting: `nsit list $'\'' ; echo PWNED #'` runs arbitrary command. Fix: whitelist chars `[A-Za-z0-9 _./:=,@%+-]` plus plain '..'/".." with no `$`, backslash, backtick inside; reject `$` outside single quotes. Test row.
2. MAJOR capture.py:138 auto-allow only remember|list|why|learn; relax/forget/expire/enforce go through normal permission flow (agent could self-relax a block).
3. MAJOR capture.py:29 CORRECTION fires on "run the tests again", "build keeps failing". Require `again,? (I|we) (said|told)|keeps? (doing|using|adding)|I told you|how many times`; conditional wording.
4. MAJOR capture.py:33 DECISION misses "btw payments is Dana's turf till her refactor lands", "ugh, we log with structlog here", "that's why we pin numpy"; over-fires on "only change the README", "fix the bug because it crashes", "don't forget to run lint". Add till|lands|we (log|test|build|deploy|pin|use) with|that'?s why|turf|owns|owner; drop bare only/because/don't unless near we|always|ever. DONE add lands.
5. MAJOR v3 pending stores noisy hits; only high-precision subset (from now on|always|never|we use|until|till).
6. MAJOR tests: write-guard rows for MultiEdit edits[], NotebookEdit, CLAUDE.local.md, nested pkg/CLAUDE.md, absolute paths; Bash rows $'..', newline, env prefix.
7. MINOR pop pending only on successful `nsit remember`.
8. MINOR realpath + case-insensitive CLAUDE.md match; AGENTS.md.
9. MINOR verify `shutil.which("nsit")` resolves under CLAUDE_PLUGIN_ROOT/bin before allow.
