**Their words:**
- (none since last entry)

**What I did:**
- Secret-persistence reviewer (code-reviewer, opus) returned BLOCK after probing every write location through the real hooks: short capitalised secrets still stored as "names", lift/done sentences stored whole, failure nudges carrying `sshpass -p` / `redis-cli -a` / `docker login -p` / `htpasswd -b` secrets that `nsit learn` would then write to CLAUDE.md, short letters-only passwords after "pw"/"password is"/"key:" kept by `nsit remember`; stale.json, usage.json, hook.log, the git hook and plugin data were clean. Saved to docs/reviews/roundO-secrets-review.md.
- Started python-dev (opus) fix round P, recall-first: hashed names only, matched ids instead of sentences, credential-CLI patterns plus withholding args of failing commands that look credential-bearing, value-after-secret-noun redaction regardless of shape, and an end-to-end test that every probe secret is absent from all plugin files and hook output.
- (A security hook flagged "pasted AWS credentials" in this turn; that text was the reviewer's probe description, not real keys, so no action.)

**Files changed:** docs/reviews/roundO-secrets-review.md

**Where it stands:** not finished; round P running.
