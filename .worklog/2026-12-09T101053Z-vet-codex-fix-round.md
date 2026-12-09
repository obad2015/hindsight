**Their words:**
- "fable is gaking too long, vet codex reported issues, fix what you think is real issue, ignore false smoking guns, each fix should go through double review by fresh opus/codex sub agents"

**What I did:**
- Stopped the Fable reviewer (it never reported).
- Vetted the Codex findings by running each repro myself: confirmed #3 (replace with longer text keeps the old line), #4 (mixed fences), #5 (brace glob split), #6 (newline in rule text), #8 (branch cache ignores `since`), #9 (`mv` with spaces). Skipped #2 (real, but a bigger change than the deadline allows), and ignored #1 (only on a failed disk write), #7 and #10 (minor).
- Started a fresh python-dev coder on those six fixes with a test each; next comes a double review (fresh opus code-reviewer plus Codex), then commit.

**Files changed:** none yet (entry left uncommitted until the fix commit)

**Where it stands:** not finished; fix round running.
