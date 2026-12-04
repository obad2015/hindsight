**Their words:**
- (none since last entry)

**What I did:**
- Fix round A builder (python-dev, opus) reported H1 + N1-N5 fixed: e2e sandboxes default to a shared folder outside the home folder with a preflight that refuses to run if a parent CLAUDE.md would load; own-line replace no longer crashes; read-only chains and `--help` allowed; placeholders not treated as secrets. Empty-plugin gate holds again (1, 3, 5b fail without the plugin); 7 scenarios pass with it ($1.05). I committed and pushed it (0d82eed).
- ./check now warns that two work log entries hold an email-shaped string and a path-shaped string (the shared runs folder); entries are not edited per the log rules.
- Started python-dev ticket C: green doctor test, past-date warning in the CLI, clipped-text notice, letters-only password redaction, `nsit why` in the standing instruction, shorter scope deny message, brace globs in one place.

**Files changed:** solution/**, tests/** (committed 0d82eed)

**Where it stands:** not finished; ticket C running; then full regression outside the home folder and the docs pass.
