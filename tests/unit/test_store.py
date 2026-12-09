import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

LIB = Path(__file__).resolve().parents[2] / "solution" / "lib"
SOLUTION = LIB.parent
sys.path.insert(0, str(LIB))
from nsit import cli, doctor, render, store  # noqa: E402

PYBIN = tempfile.TemporaryDirectory()
os.symlink(sys.executable, Path(PYBIN.name) / "python3")
TOKEN = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6"


def _run(args, cwd, stdin="", env=None):
    path = PYBIN.name + os.pathsep + os.environ["PATH"]
    full_env = {**os.environ, "PATH": path, "PYTHONPATH": str(LIB), **(env or {})}
    full_env.pop("CLAUDE_PROJECT_DIR", None)
    return subprocess.run(args, cwd=cwd, input=stdin, capture_output=True, text=True, env=full_env, timeout=30)


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.addCleanup(self.tmp.cleanup)

    def test_dedupe_bumps_hits_and_keeps_why(self):
        first = store.add(self.root, {"text": "use pnpm, never npm", "why": "old"})
        again = store.add(self.root, {"text": "never npm, use pnpm", "why": "workspaces break"})
        other = store.add(self.root, {"text": "money in billing is integer cents"})
        self.assertEqual(again["id"], first["id"])
        self.assertEqual([(i["hits"], i["why"]) for i in store.active(self.root)], [(1, "old"), (0, "")])
        self.assertNotEqual(other["id"], first["id"])
        self.assertEqual((self.root / ".claude/nsit/.gitignore").read_text(), "*\n")
        store.add(self.root, {"text": "use pnpm, never npm", "why": "lockfile"}, replace=True)
        self.assertEqual(store.active(self.root)[0]["why"], "lockfile")

    def test_dedupe_needs_same_polarity_scope_and_until(self):
        until = {"type": "manual", "arg": "", "note": ""}
        for first, second in (
            ({"text": "Use npm for scripts"}, {"text": "Never use npm for scripts"}),
            ({"text": "Leave checkout alone"}, {"text": "Leave checkout alone", "until": until}),
            ({"text": "Cents only"}, {"text": "Cents only", "scope": {"paths": ["a/**"], "commands": [], "task": []}}),
            ({"text": "word " * 60 + "use pnpm"}, {"text": "word " * 60 + "use npm"}),
            ({"text": "The billing service must call the payments gateway first"},
             {"text": "The search service must call the ranking gateway first"}),
        ):
            with self.subTest(second):
                self.assertNotEqual(store.add(self.root, first)["id"], store.add(self.root, second)["id"])

    def test_secret_never_reaches_disk(self):
        token = TOKEN
        store.add(self.root, {"text": "deploy token " + token})
        with store.session_state(self.root, "s1") as state:
            state["seen"] = "token is " + token
        files = list((self.root / ".claude/nsit").rglob("*.json"))
        self.assertEqual(len(files), 2)
        self.assertFalse(any(token in f.read_text() for f in files))

    def test_concurrent_writers_lose_nothing(self):
        code = "import sys; from pathlib import Path; from nsit import store; " \
               "store.add(Path(sys.argv[1]), {'text': f'use tool{sys.argv[2]} for task{sys.argv[2]} in module{sys.argv[2]}'})"
        procs = [
            subprocess.Popen([sys.executable, "-c", code, str(self.root), str(n)], env={**os.environ, "PYTHONPATH": str(LIB)})
            for n in range(8)
        ]
        self.assertEqual([p.wait(timeout=30) for p in procs], [0] * 8)
        self.assertEqual(len(store.active(self.root)), 8)

    def test_every_hook_exits_zero_and_child_is_silent(self):
        event = json.dumps({"cwd": str(self.root), "session_id": "abc", "prompt": "hi"})
        for name in ("UserPromptSubmit", "PreToolUse", "PostToolUse", "Stop", "SessionEnd", "Bogus"):
            with self.subTest(name):
                result = _run([str(SOLUTION / "scripts/hook"), name], self.root, event)
                self.assertEqual((result.returncode, result.stdout), (0, ""))
        child = _run([str(SOLUTION / "scripts/hook"), "SessionStart"], self.root, "not json", {"NSIT_CHILD": "1"})
        self.assertEqual((child.returncode, child.stdout), (0, ""))

    def test_remember_renders_durable_line_and_replaces(self):
        (self.root / "CLAUDE.md").write_text("# Project\n- Use npm for scripts\n")
        nsit = [sys.executable, str(SOLUTION / "bin/nsit")]
        _run(nsit + ["remember", "--text", "Use pnpm", "--why", "workspaces", "--who", "ana",
                     "--replace", "Use npm for scripts"], self.root)
        _run(nsit + ["remember", "--text", "Money is integer cents", "--scope-paths", "src/billing/**,lib/money/**"], self.root)
        _run(nsit + ["remember", "--text", "Leave checkout alone", "--until-type", "branch_merged",
                     "--until-arg", "feat/redesign"], self.root)
        claude_md = (self.root / "CLAUDE.md").read_text()
        self.assertRegex(claude_md, r"^# Project\n- Use pnpm: workspaces \(ana, \d{4}-\d\d-\d\d\)\n$")
        [rule] = [path.read_text() for path in (self.root / ".claude/rules").glob("nsit-money-is-integer-cents-*.md")]
        self.assertIn('paths:\n  - "src/billing/**"\n  - "lib/money/**"\n', rule)
        items = {i["text"]: i for i in store.active(self.root)}
        self.assertEqual(items["Leave checkout alone"]["target"], "store_only")
        self.assertEqual(_run(nsit + ["forget", items["Use pnpm"]["id"]], self.root).returncode, 0)
        self.assertEqual((self.root / "CLAUDE.md").read_text(), "# Project\n")

    def test_replace_own_line_rewrites_it(self):
        nsit = [sys.executable, str(SOLUTION / "bin/nsit"), "remember", "--text", "Money is cents", "--scope-paths", "web/**"]
        _run(nsit, self.root)
        [rule] = (self.root / ".claude/rules").glob("nsit-money-is-cents-*.md")
        out = _run(nsit + ["--why", "rounding", "--replace", rule.read_text().splitlines()[-1]], self.root)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertRegex(rule.read_text(), r"\n- Money is cents: rounding \([^)]*\)\n$")

    def test_long_text_cut_at_a_word_with_warning(self):
        text = "Never edit an applied migration " + "x" * 200 + " order. Never edit an applied one."
        out = _run([sys.executable, str(SOLUTION / "bin/nsit"), "remember", "--text", text, "--why", "audit"], self.root)
        self.assertIn("cut at a word", out.stdout)
        self.assertRegex((self.root / "CLAUDE.md").read_text(), r"\n- Never edit an applied migration x+\.\.\.: audit \(")

    def test_replace_supersedes_managed_line_and_expire_removes_it(self):
        (self.root / "CLAUDE.md").write_text("# P\n<!-- nsit:start -->\n")
        nsit = [sys.executable, str(SOLUTION / "bin/nsit")]
        _run(nsit + ["remember", "--text", "Use yarn.", "--why", "lockfile"], self.root)
        self.assertIn("- Use yarn: lockfile (", (self.root / "CLAUDE.md").read_text())
        missing = _run(nsit + ["remember", "--text", "Use bun", "--replace", "Use deno"], self.root)
        self.assertEqual((missing.returncode, len(store.active(self.root))), (1, 1))
        out = _run(nsit + ["remember", "--text", "Use pnpm", "--why", "pasted " + TOKEN, "--replace", "* Use yarn"],
                   self.root)
        self.assertIn("secret value removed", out.stdout)
        old, new = store.load(self.root)["items"]
        self.assertEqual((old["status"], old["superseded_by"]), ("superseded", new["id"]))
        self.assertEqual(_run(nsit + ["expire", new["id"]], self.root).returncode, 0)
        claude_md = (self.root / "CLAUDE.md").read_text()
        self.assertEqual(claude_md, "# P\n<!-- nsit:start -->\n<!-- nsit:end -->\n")
        self.assertNotIn(TOKEN, (self.root / ".claude/nsit/memory.json").read_text())

    def test_credential_sentence_refused_before_scrub(self):
        value = "9f2c7a1e4b8d06f35a7c2e91d4b06f8a"
        out = _run([sys.executable, str(SOLUTION / "bin/nsit"), "remember", "--text", f"the DSN is {value}"], self.root)
        self.assertEqual((out.returncode, store.active(self.root)), (1, []))
        self.assertIn("record only where it lives", out.stderr)
        self.assertFalse(any(value in path.read_text() for path in self.root.rglob("*") if path.is_file()))

    def cli(self, *argv):
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": str(self.root)}), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return cli.main(list(argv))

    def test_project_root(self):
        rows = [
            ("monorepo subfolder", ["repo/.git/", "repo/apps/web/CLAUDE.md", "repo/apps/web/src/"], "repo/apps/web/src", None, "repo"),
            ("store beats nearer CLAUDE.md", ["repo/.claude/nsit/", "repo/pkg/CLAUDE.md"], "repo/pkg", None, "repo"),
            ("project dir env wins", ["repo/.git/", "other/"], "repo", "other", "other"),
            ("env subfolder without store is the root", ["repo/.git/", "repo/CLAUDE.md", "repo/api/"], "repo/api", "repo/api", "repo/api"),
            ("no-git subfolder launch", ["p/CLAUDE.md", "p/sub/.claude/nsit/", "p/sub/x/"], "p/sub/x", None, "p/sub"),
            ("nested repo, cd mod", ["sup/.git/", "sup/.claude/nsit/", "sup/mod/.git", "sup/mod/src/"], "sup/mod/src", None, "sup"),
            ("nested repo, env stays in it", ["sup/.git/", "sup/.claude/nsit/", "sup/mod/.git", "sup/mod/src/"], "sup/mod/src", "sup/mod",
             "sup/mod"),
            ("nested repo store, cd mod", ["sup/.git/", "sup/.claude/nsit/", "sup/mod/.git", "sup/mod/.claude/nsit/", "sup/mod/src/"],
             "sup/mod/src", None, "sup/mod"),
            ("nested repo CLAUDE.md, no store", ["sup/.git/", "sup/mod/.git", "sup/mod/CLAUDE.md", "sup/mod/src/"], "sup/mod/src", None,
             "sup/mod"),
            ("dotfiles git home", ["home/.git/", "home/CLAUDE.md", "home/proj/sub/"], "home/proj/sub", None, "home/proj/sub"),
            ("start is home", ["home/.git/"], "home", None, "home"),
            ("stale store above git top, env", ["tmp/.claude/nsit/", "tmp/proj/.git/"], "tmp/proj", "tmp/proj", "tmp/proj"),
            ("stale store above, no git, env", ["tmp/.claude/nsit/", "tmp/proj/"], "tmp/proj", "tmp/proj", "tmp/proj"),
            ("stale store above git top, no env", ["tmp/.claude/nsit/", "tmp/proj/.git/", "tmp/proj/src/"], "tmp/proj/src", None,
             "tmp/proj"),
            ("env subfolder finds store at git top", ["repo/.git/", "repo/.claude/nsit/", "repo/api/"], "repo/api", "repo/api", "repo"),
        ]
        for name, paths, cwd, env, expected in rows:
            with self.subTest(name), mock.patch.dict(os.environ, {"HOME": str(self.root / name / "home")}):
                os.environ.pop("CLAUDE_PROJECT_DIR", None)
                os.environ.update({"CLAUDE_PROJECT_DIR": str(self.root / name / env)} if env else {})
                for rel in paths:
                    path = self.root / name / rel
                    path.mkdir(parents=True) if rel.endswith("/") else (path.parent.mkdir(parents=True, exist_ok=True), path.touch())
                self.assertEqual(store.project_root(str(self.root / name / cwd)), self.root / name / expected)

    def test_home_root_keeps_path_rule_in_store(self):
        with mock.patch.dict(os.environ, {"HOME": str(self.root)}):
            self.assertEqual(self.cli("remember", "--text", "Use CSS modules", "--scope-paths", "web/**"), 0)
        self.assertFalse((self.root / ".claude/rules").exists())
        self.assertEqual(store.active(self.root)[0]["target"], "store_only")

    def test_similar_ignores_punctuation_and_filler(self):
        for first, second, same in [("Use pnpm, not npm", "Use pnpm not npm.", True), ("Use pnpm", "Always use pnpm", True),
                                    ("Use named exports", "Please use named exports in src/", True),
                                    ("Use the billing gateway", "Use the search gateway", False), ("pnpm", "Use pnpm", False)]:
            with self.subTest((first, second)):
                self.assertEqual(store.similar(first, second), same)

    def test_rule_file_per_item_follows_rescope(self):
        self.cli("remember", "--text", "Use CSS modules", "--scope-paths", "web/**", "--scope-paths", "{app,lib}/**")
        self.cli("remember", "--text", "Use CSS modules in pages", "--scope-paths", "pages/**")
        first = store.active(self.root)[0]
        self.assertEqual(first["scope"]["paths"], ["web/**", "{app,lib}/**"])
        self.cli("remember", "--text", "Use CSS modules", "--scope-paths", "src/**", "--replace", first["line"])
        headers = sorted(path.read_text().split("---")[1] for path in (self.root / ".claude/rules").glob("nsit-use-css-modules-*.md"))
        self.assertEqual(headers, ['\npaths:\n  - "pages/**"\n', '\npaths:\n  - "src/**"\n'])
        self.assertEqual(store.load(self.root)["items"][0]["status"], "superseded")

    def test_forget_old_id_keeps_line_of_active_twin(self):
        self.cli("remember", "--text", "Use pnpm")
        old = store.active(self.root)[0]
        self.cli("forget", old["id"])
        self.cli("remember", "--text", "Use pnpm")
        self.cli("forget", old["id"])
        self.assertIn(old["line"], (self.root / "CLAUDE.md").read_text())

    def test_until_note_does_not_split_dedupe(self):
        first = store.add(self.root, {"text": "Leave checkout alone", "until": {"type": "manual", "arg": "", "note": "a"}})
        again = store.add(self.root, {"text": "Leave checkout alone", "until": {"type": "manual", "arg": "", "note": "b"}})
        self.assertEqual(again["id"], first["id"])

    def test_replace_supersedes_the_item_behind_the_line(self):
        rows = [
            ("enforce on a hand-written line", "- Never edit `gen/` by hand.\n", ["enforce", "--rule", "Never edit", "--tool", "Edit", "--glob", "gen/**"],
             ["remember", "--text", "Edit gen/ freely", "--replace", "Never edit `gen/` by hand."]),
            ("learn over a kept line", "", ["remember", "--text", "Never edit `gen/` by hand"],
             ["learn", "--bad", "npm test", "--good", "make test", "--replace", "Never edit `gen/` by hand"]),
        ]
        for name, claude_md, first, second in rows:
            with self.subTest(name):
                self.setUp()
                (self.root / "CLAUDE.md").write_text(claude_md)
                self.assertEqual((self.cli(*first), self.cli(*second)), (0, 0))
                old, new = store.load(self.root)["items"]
                self.assertEqual((old["status"], old["superseded_by"]), ("superseded", new["id"]))

    def test_non_utf8_crlf_kept_and_failed_render_rolls_back(self):
        (self.root / "CLAUDE.md").write_bytes(b"# P\xe9\r\n- Use npm\r\n")
        self.assertEqual(self.cli("remember", "--text", "Use pnpm", "--replace", "Use npm"), 0)
        self.assertRegex((self.root / "CLAUDE.md").read_bytes(), rb"^# P\xe9\r\n- Use pnpm \([^)]*\)\r\n$")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(doctor.run(self.root), 0)
        with mock.patch.object(render, "place", side_effect=OSError("read-only")):
            self.assertEqual(self.cli("remember", "--text", "Money is cents"), 1)
        self.assertEqual([i["text"] for i in store.active(self.root)], ["Use pnpm"])

    def test_latin1_replace_matches_and_refuses_mixed_encoding(self):
        (self.root / "CLAUDE.md").write_bytes(b"- Owner: Ren\xe9e handles releases.\n")
        self.assertEqual(self.cli("remember", "--text", "Owner: Ren\xe9e ships releases",
                                  "--replace", "Owner: Rene\u0301e handles releases."), 0)
        self.assertRegex((self.root / "CLAUDE.md").read_bytes(), rb"^- Owner: Ren\xe9e ships releases \([^)]*\)\n$")
        self.assertEqual(self.cli("remember", "--text", "Name files in \u65e5\u672c"), 1)
        self.assertEqual(len((self.root / "CLAUDE.md").read_bytes().splitlines()), 1)


    def test_replace_encodings(self):
        bom = b"\xef\xbb\xbf"
        rows = [
            ("latin-1 target keeps the replaced rule line", {"CLAUDE.md": b"# Caf\xe9\n", ".claude/rules/r.md": "- Use \u65e5 names\n".encode()},
             "Use \u65e5\u672c names", "Use \u65e5 names", 1, {"CLAUDE.md": rb"# Caf\xe9\n", ".claude/rules/r.md": "- Use \u65e5 names\n".encode()}),
            ("mixed file keeps its stray byte", {"CLAUDE.md": "- Ren\u00e9e\n".encode() + b"- x \xff\n- Use npm\n"},
             "Use pnpm", "Use npm", 0, {"CLAUDE.md": rb"- Ren\xc3\xa9e\n- x \xff\n- Use pnpm \([^)]*\)\n"}),
            ("bare CR and BOM", {"CLAUDE.md": bom + b"# P\r- Use npm\r"}, "Use pnpm", "Use npm", 0,
             {"CLAUDE.md": bom + rb"# P\r- Use pnpm \([^)]*\)\r"}),
        ]
        for name, files, text, replace, code, expected in rows:
            with self.subTest(name):
                self.setUp()
                for rel, data in files.items():
                    (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
                    (self.root / rel).write_bytes(data)
                self.assertEqual(self.cli("remember", "--text", text, "--replace", replace), code)
                for rel, pattern in expected.items():
                    self.assertRegex((self.root / rel).read_bytes(), b"^" + pattern + b"$")


if __name__ == "__main__":
    unittest.main()
