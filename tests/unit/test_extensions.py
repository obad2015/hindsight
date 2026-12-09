import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parents[2] / "solution" / "lib"
sys.path.insert(0, str(LIB))
from nsit import checks, doctor, hookmain, store  # noqa: E402

GEN = {"text": "Never edit src/gen/", "enforce": [{"tool": "Edit", "match": "src/gen/**", "level": "remind"}]}
NPM = {"text": "Use pnpm, never npm", "enforce": [{"tool": "Bash", "match": r"^npm ", "level": "remind"}]}
RULE_FILE = "---\npaths:\n  - \"src/**\"\n---\n\n- Run the linter before committing (ana, 2026-01-01)\n"


class ExtensionsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def write(self, rel, text):
        (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
        (self.root / rel).write_text(text)

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True)

    def test_doctor_proposals(self):
        cases = [
            ("duplicate across files", "- run the linter before committing\n", None, 0, ["duplicate"]),
            ("contradiction", "- Always use npm for installs\n- Never use npm for installs\n", None, 0, ["contradiction"]),
            ("unused after 5 sessions", "", {"text": "keep the api flat", "when": "2020-01-01"}, 5, ["retire"]),
            ("unused after 4 sessions", "", {"text": "keep the api flat"}, 4, []),
            ("violated is used", "", {"text": "keep the api flat", "violations": 1}, 5, []),
            ("injected is used", "", {"text": "keep the api flat", "last_used": "2026-12-01T00:00:00+00:00"}, 5, []),
            ("expired line left behind", "- old rule (ana, 2026-01-01)\n",
             {"text": "old rule", "status": "expired", "file": "CLAUDE.md", "line": "- old rule (ana, 2026-01-01)"}, 0, ["leftover"]),
            ("over 200 lines", "x\n" * 201, None, 0, ["size"]),
        ]
        for name, claude_md, item, sessions, kinds in cases:
            with self.subTest(name):
                self.setUp()
                self.write("CLAUDE.md", claude_md)
                self.write(".claude/rules/nsit-lint.md", RULE_FILE)
                usage = {"sessions": sessions, "seen": {}}
                if item:
                    usage["seen"][store.add(self.root, item)["id"]] = 0
                self.assertEqual([p.kind for p in doctor.proposals(self.root, usage)], kinds)

    def test_session_start_nudges_once_a_day(self):
        self.write("CLAUDE.md", "- use tabs for indentation\n- use tabs for indentation please\n")
        outputs = []
        for session in ("one", "two"):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                hookmain.run("SessionStart", {"session_id": session}, self.root)
            outputs.append("cleanup proposals" in out.getvalue())
        self.assertEqual(outputs, [True, False])
        self.assertEqual(doctor.load_usage(self.root)["sessions"], 2)

    def test_check_violations(self):
        cases = [
            ("guarded path staged", GEN, "src/gen/a.ts", "wip", 1),
            ("allow marker", GEN, "src/gen/a.ts", "regen [nsit-allow]", 0),
            ("unguarded path", GEN, "src/app.ts", "wip", 0),
            ("bad command in Makefile", NPM, "Makefile", "wip", 1),
            ("non-ascii guarded path", GEN, "src/gen/caf\u00e9.ts", "wip", 1),
        ]
        for name, item, path, message, count in cases:
            with self.subTest(name):
                self.setUp()
                self.git("init", "-q")
                store.add(self.root, item)
                self.write(path, "install:\n\t@npm install\n")
                self.git("add", path)
                self.write("MSG", message)
                self.assertEqual(len(checks.violations(self.root, str(self.root / "MSG"))), count)

    def test_install_hook_leaves_existing_hook(self):
        self.git("init", "-q")
        hook = self.root / ".git/hooks/commit-msg"
        with contextlib.redirect_stdout(io.StringIO()):
            checks.install_hook(self.root)
            installed = hook.read_text()
            hook.write_text("mine\n")
            checks.install_hook(self.root)
        self.assertIn("command -v nsit >/dev/null 2>&1 || exit 0\nexec nsit check --message-file", installed)
        self.assertEqual(hook.read_text(), "mine\n")


if __name__ == "__main__":
    unittest.main()
