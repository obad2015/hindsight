**Their words:**
- (none since last entry)

**What I did:**
- Final regression agent (general-purpose) reported for db030c0: 39/40 with the plugin (2 repeats), 0/16 job scenarios pass without it (gate holds), 883 hook calls with no errors, no denials on legitimate actions, nsit approval prompts in 7/40 runs, briefing ~1.3k chars, $5.88. The one failure: in scenario 2c Claude legitimately learned an unrelated npm-test lesson, which broke a too-strict line-count check. Report committed as docs/experiments/regression-final.md.
- Started a python-dev ticket to make scenario 2c's check precise and put the final numbers in the README, and a general-purpose dry run of the demo video script (play every shot headless, fix docs/demo.md where reality differs).

**Files changed:** docs/experiments/regression-final.md, tests/e2e/results (committed)

**Where it stands:** not finished; scenario/README ticket and demo dry run running.
