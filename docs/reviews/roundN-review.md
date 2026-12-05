# Review of a0cd38e..7fad04a (round N): BLOCK

1. BLOCKER capture stores every prompt word (PROMPT_WORDS) in state before scrubbing; "password is bluemangotree" persists 'bluemangotree'. Scrub first; keep only capitalized name candidates (each checked with contains_secret), or hashes.
2. BLOCKER named_commands exempts forbidden commands ("Do not use `git push --force`", "Don't use `npm`, use `pnpm`"): own guard never fires. Exempt only positive-verb (run/use/with/via) commands in a sentence with no prohibition; never exempt a command the item's own Bash guard matches.
3. MAJOR exemption rebuilds a shell string from shlex words (quoting lost): bypass `python3 gen.py; cp evil 'src/gen/a b.ts'`, false positive `make gen; git commit -m 'gen; rm -rf old'`. Pass kept parts as lists.
4. MAJOR startswith(n + " ") exempts named command with any args/redirects (`make gen -f evil.mk`). Exact match, or named command + redirect only.
5. (pre-existing, not counted) --replace supersedes guards.
6. MINOR `git checkout main -- src` (parent of guarded glob) not guarded: parent dir target counts as hit.
7. MINOR learned-guard scoping: any `NAME=` anywhere skips; MISSING_ENV takes non-env words (API, TEST). Only leading assignments/export; require `_` or known env-like names.
8. MINOR latest_state across sessions; who checked only vs latest prompt; partial overlap passes. Keep capitalized names from last few prompts; match name words.
9. MINOR user/pass redact FPs (`account 1 / build2024a`, `user:abc12345`) and misses (`user root : p4ssw0rdZ`).
10. MINOR stale command args: skip output paths after -o/--out*/--outDir; `-d site/`.
11. MINOR doctor writes stale.json via scan; add read-only flag.
12. MINOR README: 2b example text, job 6 exemption wording, secrets section.
