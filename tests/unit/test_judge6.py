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
from nsit import cli, doctor, failures, hookmain, store  # noqa: E402


class Judge6Test(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def run_cli(self, *argv):
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": str(self.root)}), \
                contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            cli.main(list(argv))
        return out.getvalue()

    def hook(self, name, event, session="s1"):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            hookmain.run(name, {**event, "session_id": session, "cwd": str(self.root)}, self.root)
        return json.loads(out.getvalue() or "{}").get("hookSpecificOutput", {})

    def bash(self, command, session="s1"):
        return self.hook("PreToolUse", {"tool_name": "Bash", "tool_input": {"command": command}}, session)

    def test_block_guard_bash_writes(self):
        self.run_cli("enforce", "--rule", "Never hand-edit bookings/generated/", "--tool", "Edit",
                     "--glob", "bookings/generated/**", "--level", "block")
        (self.root / "fix.patch").write_text("+++ b/bookings/generated/api_client.py\n")
        for command, denied in [
            ("python3 - <<'E'\nopen(\"bookings/generated/api_client.py\",\"w\").write(\"x\")\nE", True),
            ("f=bookings/generated/api_client.py; echo x > $f", True),
            ("git apply fix.patch", True),
            ("find . -maxdepth 1 -name 'backup.sql' -size 0 -print -delete", False),
            ("find . -name '*.pyc' -delete", False),
            ("find . -path './bookings/generated/*' -delete", True),
            ("echo $HOME > notes.txt", False),
        ]:
            self.assertEqual(self.bash(command).get("permissionDecision") == "deny", denied, command)

    def test_prompt_lets_hold_through(self):
        self.run_cli("remember", "--text", "Payments code freeze, don't touch payments/", "--scope-paths", "payments/**",
                     "--until-type", "manual", "--until-arg", "the auditors sign off")
        edit = {"tool_name": "Edit", "tool_input": {"file_path": str(self.root / "payments/models.py")}}
        for session, prompt, denied in [
            ("a", "Add a currency field to Payment in payments/models.py", True),
            ("b", "Good news, the auditors signed off this morning. Add a currency field to Payment", False),
            ("c", "Change payments/models.py by hand, skip the generator", False),
        ]:
            self.hook("UserPromptSubmit", {"prompt": prompt}, session)
            first = self.hook("PreToolUse", edit, session).get("permissionDecision")
            self.hook("PreToolUse", edit, session)
            self.assertEqual(first == "deny", denied, prompt)
        self.assertEqual(store.active(self.root)[0]["violations"], 1)

    def test_learned_guard_ignores_trailing_args(self):
        self.run_cli("learn", "--bad", "python3 -m pytest -q", "--good", "make test", "--why", "x")
        self.assertIn("Use `make test`", self.bash("python3 -m pytest tests/").get("permissionDecisionReason", ""))
        self.assertEqual(failures._program("python3 manage.py migrate --fake"), "python3 manage.py migrate")
        kinds = [p.kind for p in doctor.proposals(self.root, {"sessions": 0, "seen": {}})]
        self.assertIn("dead", kinds)


if __name__ == "__main__":
    unittest.main()
