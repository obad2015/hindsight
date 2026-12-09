**Their words:**
- "As some submissions are still coming in, we’ve extended the submission deadline to 12:00 CET"
- "publish on a new github repo, make previous one private"
- "rename never-say-it-twice  here too  /plugin install hindsight@never-say-it-twice  (uneless it was a requirement"
- "why is the @ needed"

**What I did:**
- Created the public repo obad2015/hindsight and pushed the full history unchanged (no rewrite). Kept the old repo as remote `old-origin`, synced it, and made obad2015/never-say-it-twice-starter private.
- README install lines now point at obad2015/hindsight.
- The marketplace name was not a requirement, so I renamed it to `hindsight`: install is now `hindsight@hindsight`. `claude plugin validate` and `./check` pass (no FAIL).
- Tested a real install from GitHub with a throwaway Claude config: the marketplace was added and `hindsight@hindsight` installed (v0.1.0).
- Explained the `@`: it is Claude Code's `plugin@marketplace` id.

**Files changed:** README.md, .claude-plugin/marketplace.json

**Where it stands:** done; the person still has to record the video and submit the hackathons-app entry with https://github.com/obad2015/hindsight before 12:00 CET.
