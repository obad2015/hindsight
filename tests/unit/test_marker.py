import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parents[2] / "solution" / "lib"
sys.path.insert(0, str(LIB))
from nsit import enforce, hookmain, marker, store  # noqa: E402

TOKEN = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6"


class MarkerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def stop(self, reply):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            hookmain.run("Stop", {"session_id": "s1", "cwd": str(self.root), "last_assistant_message": reply}, self.root)
        return out.getvalue()

    def test_markers(self):
        rows = [
            ("plain", "Memory: use pnpm", [("Memory", "use pnpm")]),
            ("bullet bold", "- **Lesson:** use make test, not npm test", [("Lesson", "use make test, not npm test")]),
            ("mid-line ignored", "I will add Memory: use pnpm", []),
            ("fenced ignored", "```\nMemory: use pnpm\n```\nDone: ab12", [("Done", "ab12")]),
            ("quoted ignored", "> Memory: use pnpm\n    Memory: use pnpm\n`Memory: use pnpm`", []),
            ("pre ignored", "<pre>\nMemory: use pnpm\n</pre>\nDone: ab12", [("Done", "ab12")]),
        ]
        for name, text, expected in rows:
            with self.subTest(name):
                self.assertEqual(marker.markers(text), expected)

    def test_to_argv(self):
        rows = [
            ("memory fields", "Memory", "use pnpm | why: lockfile | where: web/**, *.ts | until: 2027-01-31 | replaces: use npm",
             ["remember", "--text", "use pnpm", "--why", "lockfile", "--scope-paths", "web/**", "*.ts",
              "--until-type", "date", "--until-arg", "2027-01-31", "--replace", "use npm"]),
            ("task scope", "Memory", "add release notes | where: task:release", ["remember", "--text", "add release notes", "--scope-task", "release"]),
            ("free-text until is manual", "Memory", "hold checkout | until: the redesign ships",
             ["remember", "--text", "hold checkout", "--until-type", "manual", "--until-arg", "the redesign ships"]),
            ("lesson", "Lesson", "use `make test`, not `npm test` | why: env",
             ["learn", "--good", "make test", "--bad", "npm test", "--why", "env"]),
            ("lesson without not", "Lesson", "use make test", None),
            ("lesson, not inside the command", "Lesson", "use `git log --not main`, not `git log`",
             ["learn", "--good", "git log --not main", "--bad", "git log", "--why", ""]),
            ("guard command", "Guard", "^npm | rule: use pnpm", ["enforce", "--rule", "use pnpm", "--tool", "Bash", "--regex", "^npm", "--level", "block"]),
            ("guard without rule", "Guard", "src/gen/**", None),
            ("trailing code span kept", "Memory", "regenerate with `make gen` | why: x",
             ["remember", "--text", "regenerate with `make gen`", "--why", "x"]),
            ("one wrapping pair stripped", "Memory", "`use pnpm`", ["remember", "--text", "use pnpm"]),
            ("comma inside braces", "Memory", "use tabs | where: src/*.{js,ts}",
             ["remember", "--text", "use tabs", "--scope-paths", "src/*.{js,ts}"]),
            ("done", "Done", "ab12", ["expire", "ab12"]),
            ("done with prose", "Done", "the freeze", None),
        ]
        for name, kind, body, expected in rows:
            with self.subTest(name):
                self.assertEqual(marker.to_argv(kind, body), expected)

    def test_stop_keeps_once_and_refuses_secrets(self):
        reply = "Done.\nMemory: use pnpm | why: lockfile"
        self.assertIn("kept: use pnpm -> CLAUDE.md", self.stop(reply))
        self.assertEqual(self.stop(reply), "")
        for name, line in [("scrubbed", f"Guard: src/** | rule: never commit {TOKEN}"),
                           ("credential", "Memory: the staging password is " + "kxdy11hd")]:
            with self.subTest(name):
                self.assertIn("record only where it lives", self.stop(line))
                self.assertIn("record only where it lives", self.stop(line))
        self.assertEqual([item["text"] for item in store.load(self.root)["items"]], ["use pnpm"])
        self.assertNotIn("REDACTED", json.dumps(store.load(self.root)))

    def test_stop_lets_only_the_user_end_a_rule(self):
        marker.run_cli(self.root, ["remember", "--text", "never edit src/gen/**", "--why", "generated"])
        rule = store.active(self.root)[0]
        rows = [
            ("not said done", "Done: {id}", {}, 0, False),
            ("blocking, said done", "Done: {id}", {enforce.USER_DONE: ["{id}"]}, 2, False),
            ("replaces blocking line", "Memory: edit src/gen/** freely | replaces: {text}", {}, 2, False),
            ("replaces blocking line, user lifted", "Memory: edit src/gen/** freely | replaces: {text}", {enforce.USER_LIFT: {"{id}": 2}}, 2, True),
            ("said done", "Done: {id}", {enforce.USER_DONE: ["{id}"]}, 0, True),
        ]
        for name, line, state, violations, ends in rows:
            with self.subTest(name):
                store.update(self.root, rule["id"], violations=violations)
                with store.session_state(self.root, "s1") as kept:
                    kept.update(json.loads(json.dumps(state).replace("{id}", rule["id"])))
                out = self.stop(line.format(id=rule["id"], text=rule["text"]))
                self.assertEqual(f"only the user can end rule {rule['id']}" in out, not ends)
                self.assertEqual(rule["id"] in [item["id"] for item in store.active(self.root)], not ends)

    def test_stop_reads_each_block_and_finds_the_target(self):
        transcript = self.root / "t.jsonl"
        entries = [{"type": "user", "message": {"content": "hi"}},
                   {"type": "assistant", "message": {"content": [{"type": "text", "text": "```\nopen fence"},
                                                                 {"type": "text", "text": "Memory: use pnpm"}]}}]
        transcript.write_text("\n".join(json.dumps(entry) for entry in entries))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            hookmain.run("Stop", {"session_id": "s2", "cwd": str(self.root), "transcript_path": str(transcript)}, self.root)
        self.assertIn("kept: use pnpm -> CLAUDE.md", out.getvalue())
        self.assertIn("-> CLAUDE.md", self.stop("Memory: " + "keep the changelog short " * 12))


if __name__ == "__main__":
    unittest.main()
