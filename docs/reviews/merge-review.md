# Review of 0eabdd0 (marker capture merge): BLOCK

1. BLOCKER `Done: <id>` expires any rule incl. blocking ones with no user say-so (skips the PreToolUse lift gates); continue message tells Claude to do the blocked edit. Expire only if id in USER_DONE or CREATED this session and not _blocking; else banner "only the user can end rule <id>"; gate continue the same. Rows.
2. MAJOR `Memory: ... | replaces: <blocking rule line>` supersedes a block. Refuse replaces resolving to a _blocking item unless USER_LIFT names it.
3. MAJOR blockquote `> Memory:` (quoted README/user), 4-space indented code, inline-backtick line, `<pre>` count as markers. Drop `>` prefix; skip indented code and <pre>.
4. MAJOR project_root now walks to outermost repo for every caller: nested repo with own CLAUDE.md -> parent; CLI without env and hooks with env diverge. With env: stop at env's nearest .git. Without env: nearest-repo logic, outermost repo only to find an existing store. Rows.
5. MINOR fence state carries across joined text blocks; reset per block, parse last_assistant_message alone.
6. MINOR banner target taken from first stdout line; search for ^remembered \w+ in.
7. MINOR hash of refused credential body stored before gate; gate first, do not record refused bodies.
8. MINOR LESSON greedy on "not" (multiple "not" clauses).
9. MINOR explicit Lesson why loses to the automatic Stop lesson; explicit wins; restore the test assertion.
10. MINOR README: lifting/ending text accurate after fix 1.
