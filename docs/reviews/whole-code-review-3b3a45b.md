# Whole-codebase review at 3b3a45b: BLOCK (findings condensed)

1. BLOCKER capture._allowed_nsit_calls auto-allows chains like `nsit list; cat ~/.aws/credentials`. Allow only a single plain nsit command; delete chain grammar.
2. BLOCKER stale.py writes CLAUDE.md command tokens into stale.json unscrubbed (ghp token persisted). Skip secret tokens; write via scrub.
3. MAJOR Bash writes to CLAUDE.md/.claude/rules skip the secret check. Check write_targets of Bash too.
4. MAJOR render rule-file name from first 5 words; different paths collide in one file with stale paths: header. Name by slug+id; rebuild header from active items each write.
5. MAJOR --replace does not supersede items made by `nsit enforce --rule` (file/line None); dead rule keeps denying. Record file/line in cli_enforce; one supersede helper.
6. MAJOR `learn --replace` never supersedes the old item. Use the helper.
7. MAJOR scope denies the plugin's own `nsit remember --scope-paths "apps/web/**"`. Skip nsit commands in _touched_paths.
8. MAJOR forget/relax denied unless LIFT even for non-blocking rules; doctor's `nsit forget` advice always fails. Gate only blocking items; others go to normal permission prompt.
9. MAJOR CLI root falls back to git toplevel when CLAUDE_PROJECT_DIR is absent from Bash env; hooks use project dir. Monorepo subfolder split. CLI walks up to nearest existing .claude/nsit (or CLAUDE.md) before git toplevel; standing instruction can include root.
10. MAJOR README says v1/v3 are default/exist; code differs. Fix README; delete DECISION path or keep documented.
11. MINOR text_absent offered but never expires. Remove.
12. MINOR non-UTF8/CRLF CLAUDE.md: codec crash leaves orphan item; doctor crashes; CRLF rewritten to LF. One read_lines helper with surrogateescape and newline preservation; place before store.add or roll back.
13. MINOR read-only .claude: no output at all. Still emit STANDING + systemMessage.
14. MINOR commit-msg hook hardcodes plugin cache path; breaks commits after update. Use `command -v nsit || exit 0`.
15. MINOR failures suggests --replace on any line mentioning the tool; learn auto-allowed deletes hand-written line. Only lines naming the failing command/script.

Delete/simplify: Ctx.who; unreachable "not implemented"; DECISION nudge if unused; chain grammar; WRITE_TOOLS dup; 4 item formatters -> 2; 6 git wrappers -> store.git; duplicated "+N more"; PROHIBIT vs HOLD and 3 normalisers -> one; function-local imports via leaf module; store.list -> active; local `scope` shadowing; doctor using store privates; dlx duplicate; enforce status check order.

From regression-3b3a45b: B1 repeated --scope-paths keep last (use action="extend"); B2 brace globs split on commas (split outside {}); B3 same-file --replace keeps stale paths: header; redact._letters false positive "the key is supplied" (skip -ed/-ing/-ly words and words followed by via/by/from/in); `nsit expire` of an item created this session needs approval (allow).
