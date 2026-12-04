# Core round 2 (main model) after fix 9dbaac8

Follow-ups for the next fix ticket:
1. redact: lowercase hex / lowercase alnum tokens >= 32 chars are not redacted unless next to a secret noun (entropy needs upper case). "Use this key for the staging deploy: <32 hex>" leaks. Redact any [a-f0-9]{32,} and [a-z0-9]{32,} containing digits, accept git SHA false positives in memory text.
2. redact: bare "key" noun in prose ("this key ...: X", "the key is X") not covered.
3. redact: .env scan only reads root .env*; monorepos keep apps/*/.env. Scan .env* up to depth 3 (skip node_modules/.git).
4. enforce.py:80 `store.add(...)["id"]` raises TypeError if add returns None (secret drop).
5. tests using hooks must unset CLAUDE_PROJECT_DIR (test_capture, test_scope_enforce) so they never touch the real project.
