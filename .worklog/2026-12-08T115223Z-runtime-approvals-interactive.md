**Their words:**
- [pasted: Slack thread about adding skills for the "Go beyond your stack" challenge, about 8 lines]
- [pasted: Slack thread, organizer answers on runtimes and approvals for "Never say it twice", about 20 lines]
- In “Never say it twice” should we design for headless mode? Or will this only be used in interactive mode (within Claude Code)?
  1 replyJulia Basysta  [10:53 PM]
  Hey Adam. We run it the same way ./try-plugin does, in a normal Claude Code session, hence interactive. But good to use hooks and blocks that work on their own.

**What I did:**
- Skipped the "Go beyond your stack" thread (other challenge).
- Took the official answers: python3 standard library is safe on the macOS/Linux scoring machine (state it in the README and fail gracefully without it, which the plugin already does); judging runs like ./try-plugin with no auto-approve, so the plugin should not depend on a tool call being approved; judging is interactive, with hooks and blocks expected to work on their own.
- Forwarded all three to the running Fable planning agent for the alternatives and the test protocol.

**Files changed:** none (this entry only).

**Where it stands:** not finished; Fable plan still running.
