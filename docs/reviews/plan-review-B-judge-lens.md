# Plan review B (judge's-eye), 2026-12-04

Verdict: GO-WITH-CHANGES.

Key findings (condensed):
1. Blocker: plan sized for 4 days; cut to one judgment path, drop bake-off matrix, judge.py abstraction, InstructionsLoaded, PreCompact, caps/retire, git-log rename forensics.
2. Blocker: B = regex prefilter + haiku, so recall is capped by the regex. Default to C: main model records via `nsit` CLI, nudged by a broad prefilter in UserPromptSubmit; haiku only as Stop backstop stretch.
3. Major: CLAUDE.md + `.claude/rules/*.md` (paths:) primary, edited inline by Claude ("replace conflicting line, don't append"); store only for until/task-scoped/matchers/counts/pending lessons. Drop render + reverse sync.
4. Major: no Stop proposals; Stop only for lesson backstop, guarded by stop_hook_active.
5. Blocker: secrets bypass scrub when Claude edits CLAUDE.md/rules itself. PreToolUse on Edit/Write/MultiEdit of CLAUDE.md, .claude/rules/**, .claude/nsit/** -> scrub check, deny on hit. Same for `nsit` argv.
6. Major: job 6 must work on hand-written CLAUDE.md lines; `nsit enforce --rule --tool --match`; block immediately on "again / I told you / every time", else on 2nd breach.
7. Major: 2a re-check typed `until` in PreToolUse (cached git branch --merged); Claude resolves relative dates; done-phrases nudge `nsit expire` with active list.
8. Major: 2b in-session: PostToolUse on Bash mv/git mv/rm and Write/Edit checks backticked/slash tokens in CLAUDE.md/rules for existence; nudge to fix now; works without git; also check commands vs package.json/Makefile/pyproject.
9. Major: job 4 PostToolUseFailure nudge `nsit learn --bad --good --why`; Stop backstop once if fail->success and no learn; lesson -> CLAUDE.md command line + remind matcher.
10. Major: job 3 area phrasing needs main model; PreToolUse(Write) for new files; nudge: scoped rules go to .claude/rules/<slug>.md with paths: or nested CLAUDE.md, never root.
11. Minor: verify protected-dir prompt for .claude/rules edits and `permissionDecision: allow` for nsit in interactive try-plugin.
12. Minor: noise control; systemMessage only after a real write; briefing <= 15 lines.
13. Minor: who fallback git user.name -> $USER -> "user".
14. Minor: README "Try these moments" + "What it writes where"; video shows `nsit why` and the skill.

Judge moments: see harness scenarios (tests/e2e/scenarios).
