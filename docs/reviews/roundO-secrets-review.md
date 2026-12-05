# Secret-persistence review of 7fad04a..6af3075 (round O): BLOCK

1. BLOCKER prompt_names keeps capitalised short secrets ("password is Vwdxvf", "token Qghfzk", "admin / Rrnrtc"). Store salted hashes (per-session salt in state), compare hashes in cli._remember.
2. MAJOR user_said_done / user_asked_lift store the whole sentence (secrets included). Store matched item ids only.
3. BLOCKER failure nudge carries scrubbed command; scrubber misses `sshpass -p X`, `redis-cli -a X`, `docker/podman login -u bob -p X`, `htpasswd -b f bob X`; following `nsit learn` writes the secret to CLAUDE.md. Add patterns for credential CLIs; consider normalizing recorded commands.
4. MAJOR `nsit remember` stores short letters-only secrets after secret nouns ("Staging pw is Gorllr", "VPN password is Xxxxxxx", "Wifi key: Xxxxxxx", "Shared login: admin / Xxxxxxx", "Use passphrase X for the signing step"). Redact the value after a secret noun regardless of shape (stoplist of common words only); add pw.
5. MAJOR error text "login failed for user app with password <9 letters>" stored in failures and shown. Same rule as 4.
6. MINOR exemption lost for "Don't hand-edit src/gen/, regenerate with `python3 gen.py`." Check prohibition only in the clause around the command.
7. MINOR exemption: ignore `2>&1`/fd dups; resolve redirect target against `cd` folder.
8. MINOR tree writes bypass guards: `mv src src.old`, `find src -delete`, `rsync --delete x/ src/`, `git clean -fdx src`.
Also: uppercase 32+ hex not redacted.
