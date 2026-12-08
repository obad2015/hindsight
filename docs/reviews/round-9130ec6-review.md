# Review of 9130ec6: BLOCK

1. BLOCKER unfixed-failure items guard valid commands and escalate to permanent block (typo `ReferenceError: totl is not defined`, TDD `No module named`, `tsc: command not found` before install). Keep only env/script/make-target causes; clear when the same command later succeeds; never escalate failure items.
2. MAJOR failure guard uses program prefix (`npm test --wath` typo guards plain `npm test`). Exact command only.
3. MAJOR dropping test-file args makes lesson guards/text over-broad (`ruby -Ilib -Itest` denies non-test scripts; "Use pytest -p ..., not pytest"). Keep original text; regex requires a test-file-like argument.
4. MAJOR tests missing for 1-2.
5. MINOR task match by 2 shared words is noisy; require a task keyword or a distinctive token; facts no longer get task scope.
6. MINOR widened PROHIBIT matches descriptive text ("Nobody changed config/app.yml since March", "Alice hands off the api/ work").
7. MINOR second env var for the same failing command not added to exemptions.
