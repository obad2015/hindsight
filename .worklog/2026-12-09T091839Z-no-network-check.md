**Their words:**
- "and did you confirm the no model/network calls"

**What I did:**
- Searched solution/ myself: no network modules (urllib, http, socket, ssl, requests), no model or API client, no URLs called; curl/wget appear only as words in lists and in secret-redaction patterns. The only subprocess is `git` in store.py, and every git subcommand used is local (rev-parse, log, branch, diff, rev-list, config, check-ignore, symbolic-ref, diff-tree), with no fetch, pull, push, clone or ls-remote. The shell wrapper starts only python3.
- Earlier e2e runs also showed 0 tool calls by Claude to `nsit` and 0 plugin-caused approvals.

**Files changed:** none (entry left uncommitted, as agreed)

**Where it stands:** done; held-back log entries still need one final commit before 12:00 CET.
