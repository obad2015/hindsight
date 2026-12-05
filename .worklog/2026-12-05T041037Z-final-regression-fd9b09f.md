**Their words:**
- (none since last entry)

**What I did:**
- Final regression agent (general-purpose) reported for fd9b09f: 40/40 with the plugin, 0/16 job scenarios without, 926 hook calls all succeeded, only the 4 intended denials, nsit approval prompts in 4/40 runs, secret scan of 192 planted values: 0 hits; $5.94. One near miss: `--replace` on a near-duplicate kept the old reason. Report and README line committed and pushed.
- Started a tiny python-dev fix so a `--replace` with a new reason uses the new reason.

**Files changed:** docs/experiments/regression-fd9b09f.md, README.md, tests/e2e/results (committed)

**Where it stands:** not finished; tiny fix running, then hand-over.
