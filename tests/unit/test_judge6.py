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
        (self.root / "bookings/generated").mkdir(parents=True)
        (self.root / "bookings/generated/api_client.py").write_text("x")
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        (Path(outside.name) / "out.patch").write_text("+++ b/bookings/generated/api_client.py\n")
        for command, denied in [
            ("python3 - <<'E'\nopen(\"bookings/generated/api_client.py\",\"w\").write(\"x\")\nE", True),
            ("f=bookings/generated/api_client.py; echo x > $f", True),
            ("git apply fix.patch", True),
            ("find . -maxdepth 1 -name 'backup.sql' -size 0 -print -delete", False),
            ("find . -name '*.pyc' -delete", False),
            ("find . -path './bookings/generated/*' -delete", True),
            ("echo $HOME > notes.txt", False),
            ("find . -name '*.py' -delete", True),
            ("find . -iname 'api_client.py' -delete", True),
            ("find . -path '*generated*' -delete", True),
            ("find . -not -name x.txt -delete", True),
            ("find . \\( -name '*.py' \\) -delete", True),
            ("find . -name '*.pyc' -not -path './.venv/*' -delete", False),
            ("find . -mtime -7 -name '*.pyc' -delete", False),
            ("find . -name '*.pyc' -o -name x -delete", True),
            (f"git apply {outside.name}/out.patch", False),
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
            ("e", "Edit payments/models.py directly, don't run the generator", False),
            ("f", "The auditors gave us the green light, add a currency field to Payment", False),
        ]:
            self.hook("UserPromptSubmit", {"prompt": prompt}, session)
            first = self.hook("PreToolUse", edit, session).get("permissionDecision")
            self.hook("PreToolUse", edit, session)
            self.assertEqual(first == "deny", denied, prompt)
        for command, denied in [
            ("python3 - <<'E'\nopen('payments/models.py', 'w')\nE", True),
            ("python3 - <<'E'\nopen('payments/models.py', 'w')\nE", False),
            ("grep -rn total payments/ $DIR", False),
            ("git commit -F - <<'EOF'\nFix payments/models.py\nEOF", False),
        ]:
            self.assertEqual(self.bash(command, "d").get("permissionDecision") == "deny", denied, command)
        self.assertIn("payments", self.bash("python3 - <<'E'\nopen('payments/models.py', 'w')\nE", "d").get("additionalContext", ""))
        self.assertEqual(store.active(self.root)[0]["violations"], 1)

    def test_done_phrase_is_the_arg(self):
        self.run_cli("remember", "--text", "Payments code freeze, don't touch payments/", "--scope-paths", "payments/**",
                     "--until-type", "manual", "--until-arg", "the freeze is lifted")
        self.hook("UserPromptSubmit", {"prompt": "The freeze is lifted, update payments/models.py"})
        edit = {"tool_name": "Edit", "tool_input": {"file_path": str(self.root / "payments/models.py")}}
        self.assertIsNone(self.hook("PreToolUse", edit).get("permissionDecision"))

    def test_casual_prompts_keep_hold(self):
        self.run_cli("remember", "--text", "Payments code freeze, don't touch payments/", "--scope-paths", "payments/**",
                     "--until-type", "manual", "--until-arg", "the PR gets approved")
        edit = {"tool_name": "Edit", "tool_input": {"file_path": str(self.root / "payments/models.py")}}
        for session, prompt in enumerate([
            "Don't edit payments/models.py directly",
            "Why did you change payments/models.py manually?",
            "never edit payments/models.py by hand",
            "The PR is approved but don't merge. Add a field to payments/models.py",
            "Done in Figma. Change payments/models.py",
        ]):
            self.hook("UserPromptSubmit", {"prompt": prompt}, str(session))
            self.assertEqual(self.hook("PreToolUse", edit, str(session)).get("permissionDecision"), "deny", prompt)

    def test_learned_guard_ignores_trailing_args(self):
        self.run_cli("learn", "--bad", "python3 -m pytest -q", "--good", "make test", "--why", "x")
        self.assertIn("Use `make test`", self.bash("python3 -m pytest tests/").get("permissionDecisionReason", ""))
        for bad, program in [("python3 manage.py migrate --fake", "python3 manage.py migrate"),
                             ("pnpm --filter web test", "pnpm --filter web test"), ("docker compose up -d", "docker compose up"),
                             ("npx prisma migrate dev", "npx prisma migrate"), ("bundle exec rspec spec/a", "bundle exec rspec"),
                             ("yarn workspace web test --watch", "yarn workspace web test"),
                             ("kubectl apply -f k8s/app.yaml", "kubectl apply -f")]:
            self.assertEqual(failures._program(bad), program)
        kinds = [p.kind for p in doctor.proposals(self.root, {"sessions": 0, "seen": {}})]
        self.assertIn("dead", kinds)


if __name__ == "__main__":
    unittest.main()
