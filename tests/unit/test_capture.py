import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

LIB = Path(__file__).resolve().parents[2] / "solution" / "lib"
HOOK = LIB.parent / "scripts" / "hook"
sys.path.insert(0, str(LIB))
from nsit import capture  # noqa: E402

TOKEN = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6"
BIN = str(LIB.parent / "bin")
MARKERS = {"decision": "states a lasting", "correction": "corrects a repeated", "done": "nsit expire"}
PROMPTS = {
    "btw payments is Dana's turf till her refactor lands": "decision",
    "ugh, we log with structlog here": "decision",
    "that's why we pin numpy": "decision",
    "Heads up, we don't use pandas in this repo anymore, polars only": "decision",
    "from now on put migrations in db/migrations": "decision",
    "we switched to pnpm last week": "decision",
    "leave the checkout page alone until the redesign is merged": "decision",
    "Reminder: every commit has to pass the test suite before it goes in, no exceptions.": "decision",
    "Never push straight to main.": "decision",
    "Alice owns the billing module.": "decision",
    "We use tabs, not spaces.": "decision",
    "the freeze on checkout is over": "done",
    "The redesign PR was merged this morning.": "done",
    "I told you, don't edit generated files": "correction",
    "how many times do I have to say it": "correction",
    "How many times do I have to tell you?": "correction",
    "You keep adding semicolons.": "correction",
    "you used npm again": "correction",
    "Ugh, I've told you twice now, make sure this can't slip through again.": "correction",
    "I told you before.": "correction",
    "This keeps happening.": "correction",
    "Not again.": "correction",
    "For the third time, use pnpm.": "correction",
    "run the tests again": None,
    "the build keeps failing": None,
    "only change the README": None,
    "fix the bug because it crashes": None,
    "don't forget to run lint": None,
    "never mind, don't worry about the typo": None,
    "can you explain this function?": None,
    "Should we always use date-fns?": None,
    "Give me the exact command to add the zod dependency here.": None,
}


def _hook(root, name, event, path=BIN):
    env = {**os.environ, "PATH": f"{path}:{os.environ['PATH']}"}
    env.pop("CLAUDE_PROJECT_DIR", None)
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

    def test_prefilter(self):
        ctx = SimpleNamespace(memory={"items": []}, state={})
        for variant, prompt, kind in [(v, p, k) for v in ("v1", "hybrid") for p, k in PROMPTS.items()]:
            expected = [] if kind is None or (kind == "decision" and variant != "v1") else [kind]
            with self.subTest(variant=variant, prompt=prompt), mock.patch.dict(os.environ, {"NSIT_NUDGE": variant}):
                out = capture._user_prompt_submit({"prompt": prompt}, ctx) or {}
                found = [k for k, marker in MARKERS.items() if marker in out.get("additionalContext", "")]
                self.assertEqual(found, expected)

    def test_hook_outputs(self):
        cases = [
            ("nsit auto-allowed", "PreToolUse", _bash("nsit remember --text 'use pnpm' --why 'x; $HOME'"), "allow"),
            ("enforce block auto-allowed", "PreToolUse",
             _bash("nsit enforce --rule 'Never edit `src/gen/`' --tool Edit --glob 'src/gen/**' --level block"), "allow"),
            ("double-quoted backticks run code", "PreToolUse", _bash('nsit enforce --rule "`src/gen/`" --tool Edit --glob x'), None),
            ("relax denied to Claude", "PreToolUse", _bash("nsit relax ab12"), "only the user can lift"),
            ("chained nsit not allowed", "PreToolUse", _bash("nsit list; rm -rf /"), None),
            ("substitution not allowed", "PreToolUse", _bash('nsit remember --text "$(cat .env)"'), None),
            ("ansi-c quote not allowed", "PreToolUse", _bash("nsit list $'\\'' ; echo PWNED #'"), None),
            ("newline not allowed", "PreToolUse", _bash("nsit list\necho PWNED"), None),
            ("env prefix not allowed", "PreToolUse", _bash("PATH=/tmp nsit list"), None),
            ("redirect not allowed", "PreToolUse", _bash("nsit list > out.txt"), None),
            ("apostrophe idiom allowed", "PreToolUse", _bash("nsit remember --text 'Maria'\\''s turf'"), "allow"),
            ("read-only chain allowed", "PreToolUse", _bash("cat a.ts; git diff && ls x 2>/dev/null | nsit list"), "allow"),
            ("help allowed", "PreToolUse", _bash("nsit expire --help"), "allow"),
            ("wrapped part not allowed", "PreToolUse", _bash("sudo cat a; nsit list"), None),
            ("secret in argv denied", "PreToolUse", _bash(f"nsit remember --text 'token is {TOKEN}'"), "deny"),
            ("secret write denied", "PreToolUse",
             {"tool_name": "Edit", "tool_input": {"file_path": "/x/.claude/rules/a.md", "new_string": TOKEN}}, "deny"),
            ("multiedit edits denied", "PreToolUse",
             {"tool_name": "MultiEdit", "tool_input": {"file_path": "pkg/CLAUDE.md", "edits": [{"new_string": TOKEN}]}},
             "deny"),
            ("notebook denied", "PreToolUse",
             {"tool_name": "NotebookEdit", "tool_input": {"notebook_path": ".claude/nsit/n.ipynb", "new_source": TOKEN}},
             "deny"),
            *[(f"{name} denied", "PreToolUse", {"tool_name": "Write", "tool_input": {"file_path": name, "content": TOKEN}},
               "deny") for name in ("CLAUDE.local.md", "/abs/agents.md", "Claude.md")],
            ("name-only write passes", "PreToolUse",
             {"tool_name": "Write", "tool_input": {"file_path": "CLAUDE.md", "content": "- key lives in STRIPE_KEY in .env"}},
             None),
            ("remember shows kept", "PostToolUse",
             {**_bash('nsit remember --text "use pnpm"'), "tool_response": {"stdout": "remembered ab12 in CLAUDE.md: - use pnpm"}},
             "kept: use pnpm -> CLAUDE.md"),
            ("remember shows cut text", "PostToolUse",
             {**_bash(f"nsit remember --text '{'word ' * 60}tail'"), "tool_response": {"stdout": "remembered ab12 in CLAUDE.md: - x"}},
             "word... (cut at 240 chars) -> CLAUDE.md"),
        ]
        for label, name, event, expected in cases:
            with self.subTest(label):
                out = json.dumps(_hook(self.root, name, event))
                if expected is None:
                    self.assertEqual(out, "{}")
                else:
                    self.assertIn(expected, out)

    def test_remember_marks_item_shown(self):
        ctx = SimpleNamespace(state={})
        capture._post_tool_use({**_bash("nsit remember --text 'use pnpm'"),
                                "tool_response": {"stdout": "remembered ab12 in CLAUDE.md: - use pnpm"}}, ctx)
        self.assertEqual(ctx.state["rules_shown"], ["ab12"])

    def test_foreign_nsit_not_allowed(self):
        fake = self.root / "nsit"
        fake.write_text("#!/bin/sh\n")
        fake.chmod(0o755)
        self.assertEqual(_hook(self.root, "PreToolUse", _bash("nsit list"), path=str(self.root)), {})


if __name__ == "__main__":
    unittest.main()
