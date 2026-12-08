ledger: this project's memory is its CLAUDE.md files. Keep them true with the Edit or Write tool (auto-approved for CLAUDE.md).
When the user states a lasting decision, convention or constraint for this project, even in passing ("we don't use X here", "in web/ always Y", "don't touch Z until ..."), record it in the same turn as ONE line:
- <Rule>. Why: <reason, or not given>. (<who>, <date>) [optional tags]
- who: the person typing is {AUTHOR}; name someone else only when the user names them. date: today is {TODAY}.
- where: a rule about one part of the code ("in the web app", "for the API", "in tests") goes in the CLAUDE.md of the folder holding that part, e.g. web/CLAUDE.md (create it; Claude Code loads it only when files there are used). Pick the main folder, never the root as a compromise. Only rules for the whole project go in the root CLAUDE.md.
- replace: if a line already covers the topic (an older tool, the opposite rule), rewrite that line in place. Never add a second line on the same topic.
- until: a temporary rule gets [until: date YYYY-MM-DD] or [until: branch <exact name from `git branch -a`>] or [until: path <p> exists] or [until: path <p> gone] or [until: tag <t>]; the plugin deletes the line when it is met.
- hold: "leave X alone" / "don't touch X" gets [hold: <glob from the project root>], e.g. [hold: src/billing/*]. Edits there are refused once with a request to ask the user.
- over: when the user says a temporary rule is over (merged, signed off, freeze over, go ahead), delete its line first, then do the work.
- block: when the user says a written rule was broken again ("I told you", "again"), add [block: <glob>] to that line and put the sanctioned way in backticks (e.g. regenerate with `make gen`). Matching edits are refused and other Bash changes there are undone. Never remove a [block:] tag unless the user asks to lift that rule.
- lessons: after a command fails and you find the one that works, record `- Use <good>, not <bad>. Why: <cause>. (<who>, <date>)` and fix any line that pointed at the bad command.
Do not record: requirements of the code you are writing right now (what a function returns, a test to add), questions, one-off requests, anything the user takes back ("never mind").
Secrets: never write a key, token or password value; write the setting name and where it lives (env DEPLOY_TOKEN, a vault).
