# Review of f3fff4e (judge-sim fixes): CONCERNS

1. MAJOR enforce.py:62/79 lift check is a substring test: `--level remind --why 'unblocked by review'` passes ("block" in "unblocked") and is auto-allowed, lifting a block. Parse argv with cli._parser(); lift attempt when args.level != "block" and it targets a blocked item; auto-allow only --level block.
2. MAJOR enforce.py:82 USER_DONE from any broad DONE sentence auto-allows any number of `nsit expire` until next prompt (prompt injection via files). Allow only items whose until.arg (branch/path/name tokens) appears in the done sentence; clear after first allowed expire.
3. MAJOR enforce.py:134-140 correction with nothing named escalates the last broken/attempted item even from days ago ("Not again, the flaky e2e test failed" blocks src/gen). Only when the last break/attempt was in this session; else require a named path/command.
4. MAJOR scope.py:19-22/130-135 implicit Edit guards from HOLD text ("before touching", bare "alone", "never change", "no write") freeze folders after 2 edits. Implicit guards only for items with until (real holds) or enforce.SURE_PATH; drop "before touching" and bare "alone".
5. MAJOR tests: negative rows for 3 and 4 (unrelated "not again", old last_attempt, "before touching" rule).
6. MINOR read_only() passes `git diff --output=`, `git log -p --output f`, `find -fprint/-fprintf/-fls`, `rg --pre`, `--ext-diff`. Reject those.
7. MINOR store.py:175 dedupe on clipped text merges long rules sharing a prefix; clip `why` in update too.
8. MINOR enforce.py:21 _named picks bare file names; basename globs (*.md) blocked by any .md mention.
Extra (from extensions builder): scope injections must stamp `last_used` on hit items so `nsit doctor` does not propose retiring path/task rules in use; doctor._used must read last_used.
