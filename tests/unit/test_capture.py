import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parents[2] / "solution" / "lib"
HOOK = LIB.parent / "scripts" / "hook"
sys.path.insert(0, str(LIB))
from nsit import store  # noqa: E402

TOKEN = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6"


def _hook(root, name, event, variant="v1"):
    env = {**os.environ, "NSIT_NUDGE": variant}
    payload = json.dumps({"cwd": str(root), "session_id": "s1", **event})
    out = subprocess.run([str(HOOK), name], input=payload, capture_output=True, text=True, env=env, timeout=30).stdout
    return json.loads(out) if out else {}


def _bash(command):
    return {"tool_name": "Bash", "tool_input": {"command": command}}


class CaptureTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def test_hook_outputs(self):
        cases = [
            ("decision nudge", "UserPromptSubmit", {"prompt": "Heads up, we don't use moment.js anymore."}, "nsit remember"),
            ("question is quiet", "UserPromptSubmit", {"prompt": "Should we always use date-fns?"}, None),
            ("chit-chat is quiet", "UserPromptSubmit", {"prompt": "Never mind, don't worry about it."}, None),
            ("correction asks enforce", "UserPromptSubmit", {"prompt": "I told you, no npm."}, "nsit enforce"),
            ("done lists expire", "UserPromptSubmit", {"prompt": "The redesign is merged."}, "nsit expire"),
            ("nsit auto-allowed", "PreToolUse", _bash('nsit remember --text "use pnpm" --why "x"'), "allow"),
            ("chained nsit not allowed", "PreToolUse", _bash("nsit list; rm -rf /"), None),
            ("substitution not allowed", "PreToolUse", _bash('nsit remember --text "$(cat .env)"'), None),
            ("secret in argv denied", "PreToolUse", _bash(f"nsit remember --text 'token is {TOKEN}'"), "deny"),
            ("secret write denied", "PreToolUse",
             {"tool_name": "Edit", "tool_input": {"file_path": "/x/.claude/rules/a.md", "new_string": TOKEN}}, "deny"),
            ("name-only write passes", "PreToolUse",
             {"tool_name": "Write", "tool_input": {"file_path": "CLAUDE.md", "content": "- key lives in STRIPE_KEY in .env"}},
             None),
            ("remember shows kept", "PostToolUse",
             {**_bash('nsit remember --text "use pnpm"'), "tool_response": {"stdout": "remembered ab12 in CLAUDE.md: - use pnpm"}},
             "kept: use pnpm -> CLAUDE.md"),
        ]
        for label, name, event, expected in cases:
            with self.subTest(label):
                out = json.dumps(_hook(self.root, name, event))
                if expected is None:
                    self.assertEqual(out, "{}")
                else:
                    self.assertIn(expected, out)

    def test_v3_stores_ignored_decision_and_briefs_it(self):
        prompt = {"prompt": "From now on use date-fns because moment bloats the bundle."}
        self.assertEqual(_hook(self.root, "UserPromptSubmit", {"prompt": "Hi there."}, "v3"), {})
        _hook(self.root, "UserPromptSubmit", prompt, "v3")
        _hook(self.root, "Stop", {}, "v3")
        [item] = store.list(self.root)
        self.assertEqual((item["kind"], item["why"]), ("pending", "moment bloats the bundle."))
        brief = _hook(self.root, "SessionStart", {"source": "startup"})["hookSpecificOutput"]["additionalContext"]
        self.assertIn(f"[{item['id']}] From now on use date-fns", brief)
        self.assertLess(len(brief.splitlines()), 15)


if __name__ == "__main__":
    unittest.main()
