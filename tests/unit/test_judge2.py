import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

LIB = Path(__file__).resolve().parents[2] / "solution" / "lib"
sys.path.insert(0, str(LIB))
from nsit import cli, doctor, expiry, hookmain, scope, store  # noqa: E402

OLD = "2020-01-01"


class Judge2Test(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def hook(self, name, event, session="s1"):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            hookmain.run(name, {**event, "session_id": session, "cwd": str(self.root)}, self.root)
        return out.getvalue()

    def run_cli(self, *argv):
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": str(self.root)}), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            return cli.main(list(argv)), err.getvalue()

    def test_brace_globs_and_broad_block(self):
        for glob, rel, hit in [("**/*.{js,ts,tsx}", "apps/web/src/App.tsx", True), ("**/*.{js,ts}", "a/App.tsx", False),
                               ("apps/{web,api}/**", "apps/api/x.js", True)]:
            self.assertEqual(scope.glob_match(glob, rel), hit, glob)
        for glob, level, code in [("**/*.{js,ts,tsx}", "block", 1), ("*.ts", "block", 1), ("**/*.ts", "remind", 0),
                                  ("apps/web/**/*.tsx", "block", 0), ("*.lock", "block", 0)]:
            with self.subTest(glob=glob, level=level):
                self.assertEqual(self.run_cli("enforce", "--rule", "x", "--tool", "Edit", "--glob", glob, "--level", level)[0], code)

    def test_enforce_full_rendered_line_reuses_item(self):
        item = store.add(self.root, {"text": "Use named exports", "why": "tree shaking", "who": "Priya", "when": "2026-12-05"})
        line = "- Use named exports: tree shaking (Priya, 2026-12-05)"
        self.assertEqual(self.run_cli("enforce", "--rule", line, "--tool", "Edit", "--glob", "apps/**")[0], 0)
        self.assertEqual([(i["id"], bool(i["enforce"])) for i in store.active(self.root)], [(item["id"], True)])

    def test_doctor_retire_orphan_duplicate(self):
        (self.root / "CLAUDE.md").write_text("- kept line (a, 2026-01-01)\n")
        rows = [
            ("idle store-only", {"target": "store_only"}, "retire"),
            ("temporary", {"target": "store_only", "until": {"type": "date", "arg": "2999-01-01"}}, None),
            ("used", {"target": "store_only", "last_used": "x"}, None),
            ("fresh", {"target": "store_only", "when": "2999-01-01"}, None),
            ("loaded line", {"target": "claude_md", "file": "CLAUDE.md", "line": "- kept line (a, 2026-01-01)"}, None),
            ("hand-written", {"target": "store_only", "source": "claude_md"}, None),
            ("orphan", {"target": "rule_file", "file": ".claude/rules/gone.md", "line": "- x", "hits": 1}, "orphan"),
        ]
        for name, fields, kind in rows:
            with self.subTest(name):
                self.setUp()
                item = store.add(self.root, {"text": f"rule {name}", "when": OLD, **fields})
                (self.root / "CLAUDE.md").write_text("- kept line (a, 2026-01-01)\n")
                found = doctor.proposals(self.root, {"sessions": 9, "seen": {item["id"]: 0}})
                self.assertEqual([p.kind for p in found if item["id"] in p.command], [kind] if kind else [])
        self.setUp()
        first = store.add(self.root, {"text": "Use named exports", "when": OLD, "hits": 1})
        dup = store.add(self.root, {"text": "Use named exports: x (P, 2026-12-05): y", "when": OLD, "hits": 1,
                                    "scope": {"paths": ["a/**"], "commands": [], "task": []},
                                    "enforce": [{"tool": "Edit", "match": "a/**", "level": "remind"}]})
        found = doctor.proposals(self.root, {"sessions": 9, "seen": {}})
        self.assertEqual([(p.kind, p.command) for p in found], [("duplicate", f"nsit forget {first['id']}")])
        self.assertNotEqual(first["id"], dup["id"])

    def test_script_failure_nudges_without_stop(self):
        rows = [("npm run build", "Exit code 1\nbuild: missing --prod; see docs", True),
                ("node scripts/build.js", "Exit code 1\nbuild: missing --prod", True),
                ("make lint", "Exit code 2\nlint.sh: 3 problems", True),
                ("make test", "Exit code 2\nAssertionError: expected 1", False),
                ("python -m pytest", "Exit code 1\nE   assert 1 == 2", False),
                ("node build.js", "Exit code 1\nboom", False)]
        for command, error, nudged in rows:
            with self.subTest(command):
                self.setUp()
                event = {"tool_name": "Bash", "tool_input": {"command": command}, "error": error}
                self.assertEqual("nsit learn" in self.hook("PostToolUseFailure", event), nudged)
        self.setUp()
        self.hook("PostToolUseFailure", {"tool_name": "Bash", "tool_input": {"command": "npm run build"}, "error": "build: bad"})
        self.hook("PostToolUse", {"tool_name": "Bash", "tool_input": {"command": "pnpm run build"}})
        self.assertEqual(self.hook("Stop", {"stop_hook_active": False}), "")

    def test_date_warning(self):
        for arg, warned in [("2020-01-01", "already past"), ("2999-01-01", None), ("monday", "never expires")]:
            got = expiry.date_warning(arg)
            self.assertEqual(got if got is None else warned if warned in got else got, warned, arg)

    def test_deny_lists_two_most_specific(self):
        for glob in ("apps/**", "apps/web/**", "apps/web/src/**"):
            store.add(self.root, {"text": f"Hold {glob}", "enforce": [{"tool": "Edit", "match": glob, "level": "remind"}]})
        event = {"tool_name": "Edit", "tool_input": {"file_path": str(self.root / "apps/web/src/a.ts")}}
        reason = json.loads(self.hook("PreToolUse", event))["hookSpecificOutput"]["permissionDecisionReason"].splitlines()
        self.assertEqual(len(reason), 3)
        self.assertIn("apps/web/src/**", reason[0])
        self.assertIn("apps/web/**", reason[1])
        self.assertTrue(reason[2].startswith("+1 more (nsit why "))

    def test_path_rule_deny_lists_two(self):
        for glob in ("apps/**", "apps/web/**", "apps/web/src/**"):
            store.add(self.root, {"text": f"Leave {glob} alone", "scope": {"paths": [glob], "commands": [], "task": []}})
        event = {"tool_name": "Write", "tool_input": {"file_path": str(self.root / "apps/web/src/a.ts")}}
        reason = json.loads(self.hook("PreToolUse", event))["hookSpecificOutput"]["permissionDecisionReason"].splitlines()
        self.assertEqual(reason[2:], ["+1 more (nsit why apps/web/src/a.ts)"])


if __name__ == "__main__":
    unittest.main()
