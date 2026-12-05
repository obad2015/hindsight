# Review of ad6f4e8..1f970a5 (fix rounds F+G): BLOCK

1. BLOCKER enforce.py:124-127 user-lift auto-allow does not exclude blocking rules; LIFT is an unanchored substring ("Don't forget...", "Allow users...", "Lift the code...") and one shared word is enough; USER_LIFT never popped. Exclude blocking items; word-bounded lift verb aimed at a rule/what-I-said; 2+ shared non-filler words or the id; pop after one use.
2. MAJOR scope.py:263-267 holds lost protection: `mv src/billing/a.ts old/`, `git checkout -- src/billing/a.ts`, rm, sort -o, pathlib write_text get context only. Count mv/cp sources for mv, rm, git checkout/restore args as writes (or keep any-path deny for non-read-only commands on until-holds).
3. MAJOR failures.py:439 anchored learned guard misses `make lint 2>&1 | tail`, `make lint > out.txt`. Allow trailing redirects or strip redirect words before matching.
4. MAJOR enforce.py:42 `stem in text` substring: "application" matches app/**. Word-boundary match.
5. MINOR scope.py:30 perl -Mwarnings counted as in-place write. Only short-flag clusters without M/I prefix.
6. MINOR README:113 overstates bare pass detection; widen to [A-Za-z0-9!@#$%^&*]{8,} with randomness test or reword.
7. MINOR README test count 54 vs 55.
8. MINOR readability: name intermediates in scope.py:255, 271-276, enforce.py:98, doctor.py:222.
9. MAJOR tests for 1 and 2.
