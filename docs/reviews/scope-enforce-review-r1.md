# scope/enforce review round 1 (8218e89): BLOCK

1. BLOCKER agent can lift its own blocks: deny reason tells model `nsit relax <id>`; relax/forget/enforce-downgrade auto-allowed. Move relax hint to systemMessage (user-facing); relax/forget/enforce downgrade must not be auto-allowed (capture-fix limits auto-allow to remember|list|why|learn) and should deny unless the user asked for it this turn (UserPromptSubmit flag when prompt mentions relax/lift/allow/forget).
2. BLOCKER suggest_matcher guards the wrong path ("Do not modify the DB schema without a migration in db/migrations/" guards db/migrations/; "change `templates/api.tmpl` instead"; "e.g"; "see docs/git.md"). Only path right after the prohibition verb, no without/instead/see/use between; reject non-path tokens; print suggestion rather than silently applying, or apply only for high-confidence pattern.
3. MAJOR deny-once counted as violation; count only allowed hits (actual breaks).
4. MAJOR one --match used as glob and regex; separate --glob / --regex (or per-tool interpretation); fix nudge text in capture.py accordingly (coordinate: capture.py owned by capture-fix agent).
5. MAJOR Bash split misses newline, backticks, bash -c, sudo/env/command prefixes.
6. MAJOR tests missing for cli_enforce, matcher replace/dedup, --item, _remember auto-apply; enforce.py:80 None TypeError.
7. MINOR relax only resets violations; keeps user-set block.
8. MINOR file matchers should also catch Bash writes (sed -i, > , cp/mv into path).
9. MINOR absolute or /-rooted globs; symlink resolve; directory arg matches dir/**.
10. MINOR why errors to stderr.
