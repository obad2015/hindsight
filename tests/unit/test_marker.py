import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parents[2] / "solution" / "lib"
sys.path.insert(0, str(LIB))
from nsit import hookmain, marker, store  # noqa: E402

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
            ("guard command", "Guard", "^npm | rule: use pnpm", ["enforce", "--rule", "use pnpm", "--tool", "Bash", "--regex", "^npm", "--level", "block"]),
            ("guard without rule", "Guard", "src/gen/**", None),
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
        self.assertEqual([item["text"] for item in store.load(self.root)["items"]], ["use pnpm"])
        self.assertNotIn("REDACTED", json.dumps(store.load(self.root)))


if __name__ == "__main__":
    unittest.main()
