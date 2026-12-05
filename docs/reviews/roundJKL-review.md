# Review of 8db6f50..38e9dab (rounds J, K, L): CONCERNS

1. MAJOR render: Latin-1 ValueError raised after the --replace line was deleted from another file -> user's line lost. Encode/check target before deleting old line.
2. MAJOR dedupe 0.8 + tokens keeping trailing '.': "Use pnpm, not npm" vs "Use pnpm not npm." and "Use pnpm" vs "Always use pnpm" no longer dedupe. Strip edge punctuation, drop filler (always/the/all/for/please), or treat containment of smaller set as duplicate.
3. MAJOR hooks vs CLI root disagree (Bash has no CLAUDE_PROJECT_DIR): no-git project launched in subfolder; submodule/nested repo with cd.
4. MAJOR $HOME as git repo (dotfiles) -> root = $HOME, writes ~/CLAUDE.md and ~/.claude/rules (user-level rules load everywhere). Never return $HOME or its ancestors.
5. MINOR capture/failures call nsit_argv on raw command; `nsit remember ... | tail -1` loses banner/created state; `nsit learn ... | tail` not seen -> Stop re-asks. Strip PIPE_FILTER via one helper.
6. MINOR sed/awk as READ_ONLY lets awk -i inplace, awk print > file, awk system(), sed w file, sed e through holds. sed read only with -n and no w/e/-i; awk read only with no >, system, -i, getline <.
7. MINOR stale re-flag banner unbounded; cap at 3 lines + "N more"; stop after N ignored sessions.
8. MINOR mixed UTF-8 file with one stray byte decoded whole as Latin-1; mixed bytes written. Refuse non-ASCII new text on mixed files or use surrogateescape.
9. MINOR bare \r line endings and UTF-8 BOM break --replace. utf-8-sig, split \r\n|\r|\n, reuse dominant ending.
10. MINOR README test count.
