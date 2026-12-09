**Their words:**
- "have a sanity check review of the video shots frames to make sure the logical thread between the shots is valid"

**What I did:**
- Pulled the held frame of every clip in v3 and checked the story step by step. Found and fixed three gaps:
  - the CLAUDE.md diff froze on a frame where the next prompt was already typed, so I moved it earlier;
  - the "broken once" step froze after the `rule broken 1x ... next break or a correction blocks it` warning had scrolled away, so it now freezes on that warning;
  - the "I told you" prompt and its `now blocking` reply were never on screen before the block, so they now get their own 5-second freeze before Claude reverts and sets the guard.
- Rebuilt as hindsight-demo-v4.mp4 (2:49, silent) on the Desktop and checked each changed freeze frame.
- Left as known: one freeze shows a stray "Pattern not found" from the right pane, and the learn shot shows the false "make test failed" note.

**Files changed:** none in the repo (entry left uncommitted until the next real commit)

**Where it stands:** video done; Fable review still running.
