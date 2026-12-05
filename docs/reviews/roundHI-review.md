# Review of 1f970a5..8db6f50 (rounds H+I): BLOCK

1. BLOCKER chain auto-allow leaks secrets with no prompt: `grep --recur API .`, `grep --dereference-recursive`, `git grep --no-index`, `git grep --untracked --no-exclude-standard`, `cd src; cat k` (symlink to ../.env), `git log -L1,1:.env`, `grep -f.env`, `git log -p -- '*env'`, `.npmrc`, `config/secrets.yml`, `git diff --no-index src/a.ts .npmrc`. Fix: remove chain auto-allow; allow only `nsit <AUTO_ALLOW> [| head|tail|wc with no file args]`.
2. MAJOR README claims about chains wrong; rewrite after 1.
3. MAJOR failures.py `.*\berror:` + named=True: `npm run build && grep -n 'error:' src/log.ts` (exit 0) recorded as build failure, Stop asks to learn, guard against working build. Take error text only when the runner is the last pipe part, or a make `*** [t] Error N` names the runner; drop named=True for chains.
4. MINOR hold deny hits viewers (sed -n, awk, diff, npx prettier --check, go test). Deny only on write_targets or non-viewer commands; add sed -n/awk/diff to read set.
5. MINOR LIFT negation lookbehind only checks the previous word: "Don't ever drop the rule...", "do not, under any circumstances, remove the rule", "I never asked you to remove the rule" set USER_LIFT. Reject if any negation precedes the verb in the sentence.
6. MINOR README test count.
