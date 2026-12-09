import contextlib
import io
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

LIB = Path(__file__).resolve().parents[2] / "solution" / "lib"
sys.path.insert(0, str(LIB))
from nsit import doctor, expiry, failures, hookmain, stale, store  # noqa: E402

TOKEN = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6"
GIT = ["-c", "user.name=t", "-c", "user.email=t@t"]
CLAUDE = ("# Shop\n- Run tests with `make test`.\n- API handlers live in `src/routes/`.\n- Use `npm run lint`.\n"
          "- Orders: `src/routes/orders.js`, imported as `src/routes/users`.\n- Talk client/server, e.g. `path/to/thing.ts`.\n"
          "```\ncat src/legacy/x.js\n```\n- Seed with `python3 scripts/seed.py`.\n")


class ExpiryFailTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def sh(self, *commands):
        for command in commands:
            subprocess.run(command, shell=True, cwd=self.root, check=True, capture_output=True)

    def git_repo(self):
        self.sh("git init -q -b main", f"git {' '.join(GIT)} commit -q --allow-empty -m init",
                "git checkout -qb maria/billing-refactor", f"git {' '.join(GIT)} commit -q --allow-empty -m wip",
                "git checkout -q main")

    def hook(self, name, event, session="s1"):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            hookmain.run(name, {**event, "session_id": session, "cwd": str(self.root)}, self.root)
        data = json.loads(out.getvalue() or "{}")
        return json.dumps(data)

    def test_expiry_table(self):
        cases = [
            ("date past", {"type": "date", "arg": "2020-01-01"}, None, True),
            ("date future", {"type": "date", "arg": "2999-01-01"}, None, False),
            ("path exists", {"type": "path_exists", "arg": "done.flag"}, "touch done.flag", True),
            ("path absent not yet", {"type": "path_absent", "arg": "old"}, "mkdir old", False),
            ("manual", {"type": "manual", "arg": "redesign"}, None, False),
            ("branch unmerged", {"type": "branch_merged", "arg": "Maria's refactor"}, "GIT", False),
            ("branch merged", {"type": "branch_merged", "arg": "maria/billing-refactor"},
             f"GIT;git {' '.join(GIT)} merge -q --no-ff maria/billing-refactor -m m", True),
            ("manual naming a merged branch", {"type": "manual", "arg": "Maria's refactor is merged"},
             f"GIT;git {' '.join(GIT)} merge -q --no-ff maria/billing-refactor -m m", True),
            ("fresh branch at main", {"type": "branch_merged", "arg": "empty-start"}, "GIT;git branch empty-start", False),
            ("word inside another branch name", {"type": "branch_merged", "arg": "auth"},
             f"GIT;git checkout -qb oauth-cleanup;git {' '.join(GIT)} commit -q --allow-empty -m o;git checkout -q main;"
             f"git {' '.join(GIT)} merge -q --no-ff oauth-cleanup -m m", False),
        ]
        for name, until, setup, expired in cases:
            with self.subTest(name):
                self.setUp()
                for step in (setup or "").split(";"):
                    self.git_repo() if step == "GIT" else self.sh(step) if step else None
                item = store.add(self.root, {"text": "Don't touch src/billing/", "until": until, "target": "store_only"})
                out = self.hook("SessionStart", {})
                self.assertEqual(store.load(self.root)["items"][0]["status"], "expired" if expired else "active")
                self.assertEqual("expired: Don't touch src/billing/" in out, expired)
                self.assertEqual(item["id"] in out, not expired)

    def test_stale_table(self):
        commit = "git init -q -b main && git add -A && git " + " ".join(GIT) + " commit -qm i"
        moved = commit + " && git mv src/routes src/api"
        unseen = " && rm .claude/nsit/stale.json"
        cases = [
            ("fresh tree is quiet", "", None, []),
            ("git mv in session hints new dir", moved,
             ("PostToolUse", {"tool_name": "Bash", "tool_input": {"command": "git mv src/routes src/api"}}),
             ["CLAUDE.md line 3 points at `src/routes/`", "(moved to `src/api/`?)",
              "never-say-it-twice: CLAUDE.md:3 points at `src/routes/` (moved to `src/api/`?)"]),
            ("external rename without git via snapshot", "mv src/routes src/handlers", ("SessionStart", {}),
             ["moved to `src/handlers/`?"]),
            ("missing make target and npm script", "printf 'gen:\\n' > Makefile && echo '{}' > package.json",
             ("SessionStart", {}), ["Makefile has no `test` target", "package.json has no `lint` script",
                                    "never-say-it-twice: CLAUDE.md:2 says `make test` but"]),
            ("make include and multi-target lines", "printf 'include x.mk\\nlint test:\\n' > Makefile", ("SessionStart", {}), []),
            ("same name elsewhere gives no hint", "mkdir other && touch other/orders.js && rm src/routes/orders.js",
             ("SessionStart", {}), ["points at `src/routes/orders.js` which no longer exists."]),
            ("uncommitted mv before first scan", commit + " && mv src/routes src/api" + unseen, ("SessionStart", {}),
             ["points at `src/routes/`", "(moved to `src/api/`?)", "`src/routes/users` which no longer exists"]),
            ("uncommitted delete before first scan", commit + " && rm src/routes/orders.js" + unseen, ("SessionStart", {}),
             ["points at `src/routes/orders.js` which no longer exists."]),
            ("committed repo first scan is quiet", commit + unseen, ("SessionStart", {}), []),
            ("path inside a command, external git mv", commit + " && mkdir tools && git mv scripts/seed.py tools/ && git "
             + " ".join(GIT) + " commit -qm mv", ("SessionStart", {}), ["`scripts/seed.py` which no longer exists (moved to `tools/seed.py`?)"]),
        ]
        for name, change, event, expected in cases:
            with self.subTest(name):
                self.setUp()
                self.sh("mkdir -p src/routes scripts && touch src/routes/orders.js src/routes/users.js scripts/seed.py",
                        "printf 'test:\\nlint:\\n' > Makefile", """echo '{"scripts":{"lint":"x"}}' > package.json""")
                (self.root / "CLAUDE.md").write_text(CLAUDE)
                self.assertNotIn("stale", self.hook("SessionStart", {}, "s0"))
                if change:
                    self.sh(change)
                out = self.hook(*event) if event else ""
                for text in expected:
                    self.assertIn(text, out)
                self.assertEqual("stale" in out, bool(expected))
                if event:
                    self.assertNotIn("stale", self.hook(*event))
                    self.assertEqual("stale" in self.hook("SessionStart", {}, "s9"), bool(expected))

    def test_stale_banner_capped_and_muted(self):
        self.sh("mkdir src && touch src/a.ts src/b.ts src/c.ts src/d.ts src/e.ts")
        (self.root / "CLAUDE.md").write_text("".join(f"- See `src/{name}.ts`.\n" for name in "abcde"))
        self.hook("SessionStart", {}, "s0")
        self.sh("rm src/*")
        banners = [json.loads(self.hook("SessionStart", {}, f"s{n}")).get("systemMessage", "") for n in range(1, 5)]
        self.assertEqual(banners[0].splitlines()[-1], "never-say-it-twice: 2 more")
        self.assertEqual([len(banner.splitlines()) for banner in banners], [4, 4, 4, 0])

    def test_branch_hold_without_own_commits_survives_sessions(self):
        self.sh("git init -q -b main", f"git {' '.join(GIT)} commit -q --allow-empty -m init", "git branch feat")
        store.add(self.root, {"text": "Leave a alone", "until": {"type": "branch_merged", "arg": "feat"}, "target": "store_only"})
        self.hook("PreToolUse", {"tool_name": "Bash", "tool_input": {"command": "ls"}})
        self.assertNotIn("expired", self.hook("SessionStart", {}, "s2"))
        self.assertEqual(store.load(self.root)["items"][0]["status"], "active")

    def test_branch_cache_keyed_by_since(self):
        with mock.patch.object(expiry, "branch_status", side_effect=[{"a": 1}, {"b": 2}]):
            state = {}
            self.assertEqual(expiry._cached_branch(self.root, state, "x", "2026-01-01", True), {"a": 1})
            self.assertEqual(expiry._cached_branch(self.root, state, "x", "2026-02-01", True), {"b": 2})

    def test_git_lines_non_ascii_unquoted(self):
        self.sh("git init -q", "touch café.ts")
        self.assertEqual(stale._git_lines(self.root, "ls-files", "--others"), ["café.ts"])

    def test_mv_quoted_names_map_whole(self):
        self.assertEqual(stale._moves("mv 'old name' 'new name'", self.root, str(self.root)), {"old name": "new name"})
        self.assertEqual(stale._moves("mv old new x'", self.root, str(self.root)), {})

    def test_same_goal(self):
        cases = [("npm test", "make test", True), ("pytest", "PYTHONPATH=. pytest", True),
                 ("pytest", "pytest tests/test_a.py", False), ("git diff --exit-code", "git status", False),
                 ("npm run build", "make test", False)]
        for bad, good, paired in cases:
            with self.subTest(bad=bad, good=good):
                self.assertEqual(failures.same_goal(bad, good), paired)

    def test_failure_without_named_cause_is_quiet(self):
        for command, error in (("pytest", "AssertionError: expected 1, got 2 (TOKEN is not set)"),
                               ("git diff --exit-code", "Exit code 1\nX is not set"), ("node build.js", "Exit code 1\nboom")):
            with self.subTest(command):
                self.assertEqual(self.hook("PostToolUseFailure", {"tool_name": "Bash", "tool_input": {"command": command}, "error": error}), "{}")
        self.assertEqual(self.hook("Stop", {"stop_hook_active": False}), "{}")

    def test_failure_nudge_pair_stop_once_and_learn(self):
        bash = {"tool_name": "Bash", "tool_input": {"command": "npm test"}}
        out = self.hook("PostToolUseFailure", {**bash, "error": "Exit code 1\nError: TEST_DB_URL is not set."})
        self.assertIn("not npm test | why:", out)
        self.assertIn("never-say-it-twice noted: `npm test` failed (Error: TEST_DB_URL is not set.)", out)
        piped = {"tool_name": "Bash", "tool_input": {"command": "cat package.json; npm test 2>&1 | tail -5"},
                 "tool_response": {"stdout": "{}\nError: TEST_DB_URL is not set.", "stderr": ""}}
        self.assertIn("not npm test | why:", self.hook("PostToolUse", piped, "p2"))
        grep_last = {"tool_name": "Bash", "tool_input": {"command": "git mv a b && grep -rn x ."}, "error": "Exit code 1"}
        self.assertEqual(self.hook("PostToolUseFailure", grep_last, "p3"), "{}")
        self.hook("PostToolUse", {"tool_name": "Bash", "tool_input": {"command": "cat Makefile"}})
        self.hook("PostToolUse", {"tool_name": "Bash", "tool_input": {"command": "make test"}})
        self.assertIn("learned: use `make test`, not `npm test` -> CLAUDE.md", self.hook("Stop", {"stop_hook_active": False}))
        self.assertEqual(self.hook("Stop", {"stop_hook_active": False}), "{}")

        (self.root / "CLAUDE.md").write_text("# Shop\n- Use npm for scripts.\n")
        args = type("Args", (), {"bad": "npm test", "good": "make test", "why": "tests need TEST_DB_URL", "replace": "Use npm for scripts."})
        with contextlib.redirect_stdout(io.StringIO()):
            failures.learn(self.root, args)
        self.assertRegex((self.root / "CLAUDE.md").read_text(), r"^# Shop\n- Use `make test`, not `npm test`: tests need TEST_DB_URL \(.*\)\n$")
        match = store.active(self.root)[0]["enforce"][0]["match"]
        self.assertEqual([bool(re.search(match, c)) for c in ("npm test", "npm run test -- -x", "npm testing")], [True, True, False])
        guard = store.active(self.root)[0]["enforce"][0]
        self.assertEqual((guard["dir"], guard["env"]), (".", ["TEST_DB_URL"]))
        for command in ("TEST_DB_URL=x npm test", "npm test --prefix tools", "cd tools && npm test"):
            self.assertNotIn("deny", self.hook("PreToolUse", {"tool_name": "Bash", "tool_input": {"command": command}}, "s4"))
        denied = self.hook("PreToolUse", bash, "s2")
        self.assertIn('"permissionDecision": "deny"', denied)
        self.assertIn("deny", self.hook("PreToolUse", {"tool_name": "Bash", "tool_input": {"command": "echo TEST_DB_URL=x; npm test"}}, "s5"))
        self.assertEqual(failures.MISSING_ENV.findall("API is required. TEST is not set"), [])
        self.sh("printf 'test:\\n' > Makefile")
        self.assertNotIn("stale", self.hook("SessionStart", {}, "s3"))

    def test_failure_without_fix_denies_once_per_session_until_fixed(self):
        bash = {"tool_name": "Bash", "tool_input": {"command": "npm test"}}
        self.hook("PostToolUseFailure", {**bash, "error": "Exit code 1\nError: TEST_DB_URL is not set, see the Makefile"})
        self.assertIn("`npm test` failed with no working command", self.hook("Stop", {"stop_hook_active": False}))
        self.assertEqual(self.hook("Stop", {"stop_hook_active": False}), "{}")
        self.assertIn("failed here last time: Error: TEST_DB_URL is not set", self.hook("SessionStart", {}, "s2"))
        self.assertNotIn("failed here", self.hook("PreToolUse", {"tool_name": "Bash", "tool_input": {"command": "npm test -- -x"}}, "s2"))
        for session in ("s2", "s3"):
            self.assertIn('"deny"', self.hook("PreToolUse", bash, session))
            self.hook("UserPromptSubmit", {"prompt": "No, not again, that is wrong"}, session)
            self.assertEqual(self.hook("PreToolUse", bash, session), "{}")
        self.assertEqual(store.active(self.root)[0]["violations"], 0)
        self.hook("PostToolUse", bash, "s4")
        self.assertEqual(store.active(self.root), [])

    def test_only_setup_failures_kept(self):
        for command, error, kept in (
                ("node app.js", "ReferenceError: totl is not defined", False),
                ("python3 -m pytest", "ModuleNotFoundError: No module named 'shop'", False),
                ("npx tsc", "sh: tsc: command not found", False),
                ("npm test --wath", "npm ERR! Missing script: \"test --wath\"", True),
                ("make tset", "make: *** No rule to make target 'tset'.  Stop.", True)):
            with self.subTest(command):
                session = command.replace(" ", "")
                self.hook("PostToolUseFailure", {"tool_name": "Bash", "tool_input": {"command": command}, "error": error}, session)
                self.assertEqual("kept" in self.hook("Stop", {"stop_hook_active": False}, session), kept)
        self.assertNotIn("failed here", self.hook("PreToolUse", {"tool_name": "Bash", "tool_input": {"command": "npm test"}}, "p2"))

    def test_second_missing_env_joins_exemption(self):
        self.hook("PostToolUseFailure", {"tool_name": "Bash", "tool_input": {"command": "npm test"}, "error": "Error: DB_URL is not set"})
        self.hook("PostToolUseFailure", {"tool_name": "Bash", "tool_input": {"command": "DB_URL=x npm test"},
                                         "error": "Error: API_KEY_ID is not set"})
        self.hook("Stop", {"stop_hook_active": False, "last_assistant_message":
                           "Lesson: use `DB_URL=x API_KEY_ID=y npm test`, not `npm test` | why: needs both"})
        lesson = next(item for item in store.active(self.root) if item["kind"] == "lesson")
        self.assertEqual(lesson["enforce"][0]["env"], ["API_KEY_ID", "DB_URL"])

    def test_ruby_missing_env_lesson_needs_test_file(self):
        bad = "ruby -Ilib -Itest test/serializer_test.rb"
        self.hook("PostToolUseFailure", {"tool_name": "Bash", "tool_input": {"command": bad},
                                         "error": 'Exit code 1\nlib/ledger.rb:3:in `fetch\': key not found: "LEDGER_ENV" (KeyError)'})
        lesson = f"Lesson: use `LEDGER_ENV=test {bad}`, not `{bad}` | why: needs LEDGER_ENV"
        self.hook("Stop", {"stop_hook_active": False, "last_assistant_message": lesson})
        self.assertIn(f"Use `LEDGER_ENV=test {bad}`, not `{bad}`", (self.root / "CLAUDE.md").read_text())
        guard = store.active(self.root)[0]["enforce"][0]
        self.assertEqual(guard["env"], ["LEDGER_ENV"])
        self.assertEqual([bool(re.search(guard["match"], c)) for c in ("ruby -Ilib -Itest test/other_test.rb", "ruby -Ilib -Itest bin/seed.rb")],
                         [True, False])

    def test_chain_failure_with_exit_zero_pairs(self):
        lint = "src/a.js:1: lint: error: unused import\nmake: *** [Makefile:2: lint] Error 1"
        for session, command, output, bad, paired in (
                ("c1", "make lint; cat Makefile; git ls-files", lint, "make lint", True),
                ("c2", "make lint | cat", lint, "make lint", True),
                ("c3", "make lint; cat Makefile; git ls-files", "lint:\n\tnode lint.js", None, False),
                ("c4", "npm run build && grep -n 'error:' src/log.ts", "src/log.ts:3: error: x", None, False),
                ("c5", "npm run lint 2>&1 | tail", "src/a.js:1: error: unused import", "npm run lint", False)):
            with self.subTest(command):
                event = {"tool_name": "Bash", "tool_input": {"command": command}, "tool_response": {"stdout": output, "stderr": ""}}
                out = self.hook("PostToolUse", event, session)
                self.assertIn(f"not {bad} |" if bad else "", out)
                self.assertEqual("Lesson:" in out, bool(bad))
                self.hook("PostToolUse", {"tool_name": "Bash", "tool_input": {"command": "pnpm run lint"}}, session)
                self.assertEqual("use `pnpm run lint`" in self.hook("Stop", {"stop_hook_active": False}, session), paired)

    def test_learn_replace_hint_names_only_the_failing_command(self):
        (self.root / "CLAUDE.md").write_text("- Use npm for scripts.\n- Run tests with `npm test`.\n- Deploy: `node scripts/deploy.js`.\n")
        for bad, line in [("npm test", "Run tests with `npm test`."), ("npm run build", None),
                          ("node scripts/deploy.js --prod", "Deploy: `node scripts/deploy.js`.")]:
            with self.subTest(bad):
                hint = failures._learn_command(self.root, bad, "x")
                self.assertIn(f"| replaces: {line}`" if line else "[| replaces: <exact", hint)

    def test_stale_scan_keeps_no_secret(self):
        (self.root / "CLAUDE.md").write_text(f"- Deploy: `npm run deploy -- --token {TOKEN}`.\n")
        (self.root / "package.json").write_text('{"scripts": {"deploy": "x"}}')
        self.hook("SessionStart", {})
        self.assertFalse(any(TOKEN in path.read_text() for path in (self.root / ".claude/nsit").rglob("*") if path.is_file()))

    def test_output_paths_skipped_and_doctor_saves_nothing(self):
        (self.root / "CLAUDE.md").write_text("- Build: `tsc src/a.ts --outDir dist/x -o out/y.js`, docs `mkdocs build -d site/`.\n")
        self.assertEqual([ref.token for ref in stale.refs(self.root, self.root / "CLAUDE.md")], ["src/a.ts"])
        with contextlib.redirect_stdout(io.StringIO()):
            doctor.run(self.root)
        self.assertFalse((self.root / ".claude/nsit/stale.json").exists())


if __name__ == "__main__":
    unittest.main()
