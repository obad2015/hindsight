import json
import os
import random
import string
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

LIB = Path(__file__).resolve().parents[2] / "solution" / "lib"
HOOK = LIB.parent / "scripts" / "hook"
sys.path.insert(0, str(LIB))
from nsit import capture  # noqa: E402

ENV, NPMRC, SECRETS_YML = "." + "env", "." + "npmrc", "config/" + "secrets.yml"
TOKEN = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6"
BIN = str(LIB.parent / "bin")
MARKERS = {"correction": "corrects a repeated", "done": "`Done: <id>`"}
PROMPTS = {
    "from now on put migrations in db/migrations": None,
    "leave the checkout page alone until the redesign is merged": None,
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
        ctx = SimpleNamespace(memory={"items": []}, state={}, root=self.root)
        for prompt, kind in PROMPTS.items():
            with self.subTest(prompt):
                out = capture._user_prompt_submit({"prompt": prompt}, ctx) or {}
                found = [k for k, marker in MARKERS.items() if marker in out.get("additionalContext", "")]
                self.assertEqual(found, [kind] if kind else [])

    def test_hook_outputs(self):
        cases = [
            ("nsit auto-allowed", "PreToolUse", _bash("nsit remember --text 'use pnpm' --why 'x; $HOME'"), "allow"),
            ("enforce block auto-allowed", "PreToolUse",
             _bash("nsit enforce --rule 'Never edit `src/gen/`' --tool Edit --glob 'src/gen/**' --level block"), "allow"),
            ("double-quoted backticks run code", "PreToolUse", _bash('nsit enforce --rule "`src/gen/`" --tool Edit --glob x'), None),
            ("relax of no blocking rule goes to the prompt", "PreToolUse", _bash("nsit relax ab12"), None),
            *[(f"chain not allowed: {c}", "PreToolUse", _bash(c), None) for c in (
                "nsit list; rm -rf /", "nsit list; cat ~/.aws/credentials", f"cat {ENV}; nsit list", "nsit why a | sh",
                "cat a.ts && nsit list", "git status 2>/dev/null; nsit list", "nsit list || cat a", "nsit forget ab12; cat a",
                "nsit list; grep --recur API .", "nsit list; grep --dereference-recursive API .", "nsit list; git grep --no-index k",
                "nsit list; git grep --untracked --no-exclude-standard k", "cd src; cat k; nsit list", f"nsit list; git log -L1,1:{ENV}",
                f"nsit list; grep -f{ENV}", "nsit list; git log -p -- '*env'", f"nsit list; cat {NPMRC}", f"nsit list; cat {SECRETS_YML}",
                f"nsit list; git diff --no-index src/a.ts {NPMRC}", f"nsit list | head {ENV}", "nsit list | tail -f x",
                f"nsit list | wc -l {NPMRC}", "nsit list | head -5 | sh", "nsit list | head -n 5 | tail -1")],
            *[(f"pipe filter allowed: {c}", "PreToolUse", _bash(c), "allow") for c in (
                "nsit why src/a.ts | head -5", "nsit list | tail -n 5", "nsit list | wc -l")],
            ("substitution not allowed", "PreToolUse", _bash('nsit remember --text "$(cat .env)"'), None),
            ("ansi-c quote not allowed", "PreToolUse", _bash("nsit list $'\\'' ; echo PWNED #'"), None),
            ("newline not allowed", "PreToolUse", _bash("nsit list\necho PWNED"), None),
            ("env prefix not allowed", "PreToolUse", _bash("PATH=/tmp nsit list"), None),
            ("redirect not allowed", "PreToolUse", _bash("nsit list > out.txt"), None),
            ("apostrophe idiom allowed", "PreToolUse", _bash("nsit remember --text 'Maria'\\''s turf'"), "allow"),
            ("help allowed", "PreToolUse", _bash("nsit expire --help"), "allow"),
            ("wrapped part not allowed", "PreToolUse", _bash("sudo cat a; nsit list"), None),
            ("secret in argv denied", "PreToolUse", _bash(f"nsit remember --text 'token is {TOKEN}'"), "deny"),
            ("credential remember denied", "PreToolUse", _bash("nsit remember --text 'use " + "kxdy11hd" + " for the DSN'"), "deny"),
            ("scrubbable credential gets where-it-lives", "PreToolUse",
             _bash("nsit remember --text 'the DSN is 9f2c7a1e4b8d06f35a7c2e91d4b06f8a'"), "record only where it lives"),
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
            ("bash secret write to CLAUDE.md denied", "PreToolUse", _bash(f"echo 'token {TOKEN}' >> CLAUDE.md"), "deny"),
            ("bash secret write to rules denied", "PreToolUse", _bash(f"tee .claude/rules/x.md <<< 'k {TOKEN}'"), "deny"),
            ("name-only write passes", "PreToolUse",
             {"tool_name": "Write", "tool_input": {"file_path": "CLAUDE.md", "content": "- key lives in STRIPE_KEY in .env"}},
             None),
            ("remember shows kept", "PostToolUse",
             {**_bash('nsit remember --text "use pnpm"'), "tool_response": {"stdout": "remembered ab12 in CLAUDE.md: - use pnpm"}},
             "kept: use pnpm -> CLAUDE.md"),
            ("remember shows cut text", "PostToolUse",
             {**_bash(f"nsit remember --text '{'word ' * 60}tail'"), "tool_response": {"stdout": "remembered ab12 in CLAUDE.md: - x"}},
             "word... (cut at 240 chars) -> CLAUDE.md"),
            ("piped remember shows kept", "PostToolUse",
             {**_bash('nsit remember --text "use pnpm" | tail -1'), "tool_response": {"stdout": "remembered ab12 in CLAUDE.md: - x"}},
             "kept: use pnpm -> CLAUDE.md"),
            ("learn shows learned", "PostToolUse",
             {**_bash("nsit learn --bad 'npm  test' --good 'make test'"), "tool_response": {"stdout": "learned ab12 in CLAUDE.md: - x"}},
             "learned: use `make test`, not `npm test` -> CLAUDE.md"),
        ]
        for label, name, event, expected in cases:
            with self.subTest(label):
                out = json.dumps(_hook(self.root, name, event))
                if expected is None:
                    self.assertEqual(out, "{}")
                else:
                    self.assertIn(expected, out)

    def test_review_probes_never_persist(self):
        found = [random.choice(string.ascii_uppercase) + "".join(random.choices(string.ascii_lowercase, k=6)) for _ in range(9)]
        found.append("".join(random.choices("bcdfghjklmnpqrstvwxz", k=7)))
        out = [_hook(self.root, "UserPromptSubmit", {"prompt": prompt.format(*found)}) for prompt in (
            "Password is {0}. I told you twice, Staging pw is {1}.", "Lena said token {2}, the freeze is over.",
            "Shared login: admin / {3}", "Forget the rule about {4}."
        )]
        failing = ("sshpass -p {5} ssh h", "docker login -u bob -p {6} r", "htpasswd -b f bob {7}", "redis-cli -a {8} get k")
        out += [_hook(self.root, "PostToolUseFailure", {**_bash(command.format(*found)), "error": (
            "DB_URL is not set; login failed for user app with password {}".format(found[9]))}) for command in failing]
        env = {**os.environ, "CLAUDE_PROJECT_DIR": str(self.root)}
        subprocess.run([f"{BIN}/nsit", "remember", "--text", f"VPN password is {found[0]}", "--why", f"Wifi key: {found[1]}",
                        "--who", "Lena"], env=env, capture_output=True, timeout=30)
        files = [path for path in self.root.rglob("*") if path.is_file()]
        self.assertTrue(files)
        text = json.dumps(out) + "".join(path.read_text() for path in files)
        for value in found:
            self.assertNotIn(value, text)

    def test_remember_marks_item_shown(self):
        ctx = SimpleNamespace(state={})
        capture._post_tool_use({**_bash("nsit remember --text 'use pnpm'"),
                                "tool_response": {"stdout": "remembered ab12 in CLAUDE.md: - use pnpm"}}, ctx)
        self.assertEqual((ctx.state["rules_shown"], ctx.state[capture.CREATED]), (["ab12"], ["ab12"]))

    def test_foreign_nsit_not_allowed(self):
        fake = self.root / "nsit"
        fake.write_text("#!/bin/sh\n")
        fake.chmod(0o755)
        self.assertEqual(_hook(self.root, "PreToolUse", _bash("nsit list"), path=str(self.root)), {})


if __name__ == "__main__":
    unittest.main()
