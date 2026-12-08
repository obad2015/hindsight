import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "solution" / "lib"))
from nsit import hookmain  # noqa: E402

TOKEN = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6"
ALLOW = {"permissionDecision": "allow", "permissionDecisionReason": "a"}
ASK = {"permissionDecision": "ask", "permissionDecisionReason": "q"}
DENY = {"permissionDecision": "deny", "permissionDecisionReason": "d"}


class HookMainTest(unittest.TestCase):
    def test_merge_precedence(self):
        for outputs, expected in (
            ([ALLOW, ASK], ("ask", "q")),
            ([ALLOW, DENY, ASK], ("deny", "d")),
            ([DENY, {**DENY, "permissionDecisionReason": "e"}], ("deny", "d\ne")),
            ([{}, ALLOW], ("allow", "a")),
        ):
            with self.subTest(expected):
                merged = hookmain.merge(outputs)
                self.assertEqual((merged["permissionDecision"], merged["permissionDecisionReason"]), expected)

    def test_hook_json_shape(self):
        outputs = [{"additionalContext": "c", "systemMessage": "m"}, {"decision": "block", "reason": "r1"},
                   {"decision": "block", "reason": "r2"}]
        for event in ("UserPromptSubmit", "PostToolUse", "SessionStart"):
            with self.subTest(event):
                self.assertEqual(hookmain.to_hook_json(event, hookmain.merge(outputs)), {
                    "systemMessage": "m", "decision": "block", "reason": "r1\nr2",
                    "hookSpecificOutput": {"hookEventName": event, "additionalContext": "c"},
                })

    def test_secret_in_reason_keeps_deny(self):
        out = hookmain.to_hook_json("PreToolUse", hookmain.merge([{**DENY, "permissionDecisionReason": TOKEN}]))
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            hookmain.emit(out, None)
        specific = json.loads(buffer.getvalue())["hookSpecificOutput"]
        self.assertEqual(specific["permissionDecision"], "deny")
        self.assertNotIn(TOKEN, buffer.getvalue())

    def test_read_only_project_still_briefs(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        claude = Path(tmp.name, ".claude")
        claude.mkdir(mode=0o500)
        self.addCleanup(claude.chmod, 0o700)
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            hookmain.run("SessionStart", {"session_id": "s1"}, Path(tmp.name))
        out = json.loads(buffer.getvalue())
        self.assertIn("cannot write", out["systemMessage"])
        self.assertIn("Memory: <rule>", out["hookSpecificOutput"]["additionalContext"])


if __name__ == "__main__":
    unittest.main()
