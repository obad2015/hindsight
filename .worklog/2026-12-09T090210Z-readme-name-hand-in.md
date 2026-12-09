**Their words:**
- "I have to sumbit in less than 2 hours, find the requirements and get ready for them, also pick a proper name"
- "write a good readme draft, use codex to review it"
- Deadline extended to 12:00 CET.

**What I did:**
- Read the starter's submission checklist: public repo with plugin in `solution/` installable via `/plugin install <name> --marketplace <owner>/<repo>`, README (what it does, install, what it writes where), demo video of up to 3 min (link in the hackathons app), `.worklog/` and untouched git history, `./check` with no FAIL. Repo is already public.
- Picked the name Hindsight: renamed the plugin in `solution/.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json` (marketplace stays `never-say-it-twice`, so the hook message prefixes still match). `claude plugin validate` passes on both.
- Rewrote the README top: a pitch, a short example session, install and requirements first, a diagram of how it works, the marker grammar, and a short table of the six jobs with the detail folded away. The rest is kept.
- OpenAI Codex CLI (read-only) reviewed the draft against the code and found 15 issues, saved in docs/reviews/readme-codex-review.md. Applied: the deny-then-block wording, the real block and stale message texts, the marker example split up, a broken table row fixed, the network wording, the start-a-new-session step, no "nowhere else" claim, the regression sentence, and the PATH wording for auto-approval. Not applied: the very detailed rewrites of the root and secret wording.
- `./check`: no FAIL. 83 unit tests OK. Committed and pushed eb7fbef.

**Files changed:** README.md, .claude-plugin/marketplace.json, solution/.claude-plugin/plugin.json, docs/reviews/readme-codex-review.md

**Where it stands:** README and name done. Left for the person: record the video (docs/demo.md) and submit the repo and video links in the hackathons app before 12:00 CET.
