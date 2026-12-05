# Review of d08627c (round X): CONCERNS (no blocker; code-read only, reviewer could not run probes)

All 8 round-W findings verified fixed by reading. New:
A. MAJOR find `-not`/`!`/`-mtime -7` drop -name/-path filters -> `find . -name '*.pyc' -not -path './.venv/*' -delete` hits every guard; under a hold escalates.
B. MAJOR repeated opaque hit under a hold passes silently (should keep the note, just not count).
C. MINOR on-disk glob walk repeated per item/guard; node_modules/.venv not pruned; fails open past cap.
D. MINOR until-arg equal to the done phrase never matches.
E. MINOR `yarn workspace web test`, `kubectl apply -f x` shorten to 2 words.
F. MINOR any negation in the sentence cancels a real override ("Edit X directly, don't run the generator").
G. MINOR -iname case, -path ignoring roots, -maxdepth ignored.
