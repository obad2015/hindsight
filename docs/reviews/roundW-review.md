# Review of fcbd70d (round W): BLOCK

1. BLOCKER override opens on negated/question prompts ("Don't edit X directly", "Why did you change X manually?", "never edit it by hand"). Require verb + override word + path in one sentence, no prohibition/negation before the verb, not a question.
2. BLOCKER find -name joined to root only covers top level: `find . -name '*.py' -delete`, `-iname`, `-path '*generated*'`, `-not -name`, `\( -name \)` delete guarded files with no decision. Match -name/-iname against guarded basenames (root/**/name), glob-match -path, fall back to roots on -not/!/-o/unknown predicates.
3. BLOCKER opaque check denies read-only commands and git commit heredocs under holds and counts violations (hold becomes permanent block). Skip when read_only or git commit; never count opaque-only hits as violations; heredoc body only when consumed by an interpreter, tee or cat >.
4. MAJOR top-level folder globs (payments/**) never checked by opaque rule (literal loses '/'). Match "payments/" as a path segment.
5. MAJOR USER_DONE skips holds for the whole turn on casual phrases ("PR is approved but don't merge", "done in Figma", path-word match). Only when the done phrase shares an until-arg word in the same sentence with no negation after it; never for auto-checked until types (branch_merged, path_*, tag_exists, date).
6. MAJOR learned guard shortening widens to whole tools (pnpm --filter web test -> ^pnpm, docker compose up, npx prisma migrate, bundle exec rspec). Launchers keep 3+ words; never under 2 non-flag words; else exact.
7. MINOR tests missing for 1-4.
8. MINOR patch/git apply file read limited to paths inside root.
