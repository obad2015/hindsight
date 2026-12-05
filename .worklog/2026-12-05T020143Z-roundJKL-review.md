**Their words:**
- (none since last entry)

**What I did:**
- Reviewer (code-reviewer, opus) on rounds J+K+L returned CONCERNS: a Latin-1 refusal could delete the replaced line from another file first; the stricter dedupe misses "Use pnpm" vs "Always use pnpm"; hooks and the CLI can still disagree on the project root (no-git subfolder, nested repos), and a dotfiles git repo at $HOME could make rules land in the user-level folder; piped nsit calls lose their banner/state; sed/awk "read-only" allowed write tricks past holds; unbounded stale banners; mixed-encoding and bare-CR files. The new pipe filter held against 25 probes and banners stay scrubbed. Saved to docs/reviews/roundJKL-review.md.
- Started python-dev (opus) fix round M with one root rule for hooks and CLI (walk to the nearest .claude/nsit below $HOME, SessionStart creates it eagerly, never write rules into $HOME) and filler-aware dedupe.

**Files changed:** docs/reviews/roundJKL-review.md

**Where it stands:** not finished; round M running.
