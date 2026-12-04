import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

LIB = Path(__file__).resolve().parents[2] / "solution" / "lib"
sys.path.insert(0, str(LIB))
from nsit import enforce, hookmain, scope, store  # noqa: E402

BILLING = {"text": "Money is integer cents", "why": "float drift", "who": "ana",
           "scope": {"paths": ["src/billing/**"], "commands": [r"\bpsql\b"], "task": ["invoice"]}}
GEN = {"text": "Never edit src/gen/; run make gen", "enforce": [{"tool": "Edit", "match": "src/gen/**", "level": "remind"}]}
RM = {"text": "No rm -rf", "enforce": [{"tool": "Bash", "match": r"^rm -rf", "level": "remind"}]}
BLOCK = {**GEN, "enforce": [{"tool": "Bash", "match": "^make", "level": "remind"}, {**GEN["enforce"][0], "level": "block"}]}


def read(path):
    return ("PreToolUse", {"tool_name": "Read", "tool_input": {"file_path": path}})


def tool(name, **tool_input):
    return ("PreToolUse", {"tool_name": name, "tool_input": tool_input})


def prompt(text):
    return ("UserPromptSubmit", {"prompt": text})


# (name, item, [(session, event, expected "deny:<text>" | "ctx:<text>" | "")])
CASES = [
    ("task keyword once per session", BILLING, [
        ("s1", prompt("Fix the invoice total"), "ctx:Money is integer cents (ana, "),
        ("s1", prompt("invoice again"), ""), ("s1", prompt("unrelated"), ""), ("s2", prompt("INVOICE"), "ctx:float drift")]),
    ("read in scope injects, outside does not", BILLING, [
        ("s1", read("ROOT/web/a.ts"), ""), ("s1", read("ROOT/src/billing/x.ts"), "ctx:integer cents"),
        ("s1", read("src/billing/y.ts"), "")]),
    ("new file write denied once", BILLING, [
        ("s1", tool("Write", file_path="ROOT/src/billing/new.ts", content="x"), "deny:Re-run if it still applies"),
        ("s1", tool("Write", file_path="ROOT/src/billing/new.ts", content="x"), "")]),
    ("bash by command regex or path", BILLING, [
        ("s1", tool("Bash", command="ls web"), ""), ("s1", tool("Bash", command="psql -c 'select 1'"), "deny:integer cents"),
        ("s2", tool("Bash", command="cat src/billing/x.ts"), "deny:integer cents")]),
    ("remind denies once, then reminds, then blocks", GEN, [
        ("s1", tool("Edit", file_path="ROOT/src/gen/client.ts"), "deny:Re-run"),
        ("s1", tool("Edit", file_path="ROOT/src/gen/client.ts"), "ctx:breaks a rule"),
        ("s1", tool("Edit", file_path="ROOT/src/api.ts"), ""),
        ("s2", tool("MultiEdit", file_path="ROOT/src/gen/client.ts"), "deny:after 3 violations; `nsit relax")]),
    ("block takes effect immediately", BLOCK, [
        ("s1", tool("Write", file_path="ROOT/src/gen/x.ts"), "deny:after 1 violation; "), ("s1", read("ROOT/src/gen/x.ts"), "")]),
    ("bash regex per subcommand, quotes respected", RM, [
        ("s1", tool("Bash", command="echo 'a && rm -rf b'"), ""), ("s1", tool("Bash", command="cd x && rm -rf b"), "deny:No rm -rf")]),
]


class ScopeEnforceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def hook(self, session, name, event):
        event = json.loads(json.dumps({**event, "session_id": session, "cwd": str(self.root)}).replace("ROOT", str(self.root)))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            hookmain.run(name, event, self.root)
        return json.loads(out.getvalue() or "{}").get("hookSpecificOutput", {})

    def test_hook_table(self):
        for name, item, steps in CASES:
            with self.subTest(name):
                self.setUp()
                store.add(self.root, item)
                for session, (event_name, event), expected in steps:
                    out = self.hook(session, event_name, event)
                    got = (f"deny:{out['permissionDecisionReason']}" if out.get("permissionDecision") == "deny"
                           else f"ctx:{out['additionalContext']}" if out.get("additionalContext") else "")
                    if expected:
                        self.assertTrue(got.startswith(expected.split(":")[0]) and expected.split(":", 1)[1] in got, (event, got))
                    else:
                        self.assertNotIn(item["text"], got, event)

    def test_relax_resets_and_why_lists_provenance(self):
        item = store.add(self.root, BLOCK)
        store.update(self.root, item["id"], violations=4)
        with contextlib.redirect_stdout(io.StringIO()):
            enforce.relax(self.root, item["id"])
        self.assertEqual((store.list(self.root)[0]["violations"], store.list(self.root)[0]["enforce"][1]["level"]), (0, "remind"))
        (self.root / ".claude/rules").mkdir(parents=True)
        (self.root / ".claude/rules/gen.md").write_text('---\npaths:\n  - "src/gen/**"\n---\n- Regenerate\n')
        (self.root / ".claude/rules/web.md").write_text("---\npaths: web/**\n---\n- CSS modules\n")
        (self.root / "CLAUDE.md").write_text("<!-- nsit:start -->\n- Use pnpm (ana, 2026-12-04)\n<!-- nsit:end -->\n")
        out = subprocess.run([sys.executable, str(LIB.parent / "bin/nsit"), "why", "src/gen/a.ts"], cwd=self.root,
                             capture_output=True, text=True, timeout=30).stdout
        for expected in ("gen.md (paths: src/gen/**)", "- Use pnpm", f"store {item['id']} [claude, remind on src/gen/**"):
            self.assertIn(expected, out)
        self.assertNotIn("CSS modules", out)

    def test_pure_helpers(self):
        for text, match in [("Never edit files in `src/gen/` by hand", "src/gen/"), ("Don't touch api/schema.yaml.", "api/schema.yaml"),
                            ("Money lives in `src/billing/`", None), ("Never edit files in src/gen/; run make gen", "src/gen/")]:
            self.assertEqual((enforce.suggest_matcher(text) or {}).get("match"), match, text)
        for glob, rel, hit in [("src/gen/", "src/gen/a/b.ts", True), ("src/gen", "src/genx.ts", False), ("*.lock", "a/b/pnpm.lock", True),
                               ("**/*.ts", "x.ts", True), ("src/*.ts", "src/a/b.ts", False)]:
            self.assertEqual(scope.glob_match(glob, rel), hit, (glob, rel))
        self.assertEqual(scope.subcommands('git commit -m "a; b" && echo $(make gen) | cat'),
                         ["git commit -m a; b", "echo", "make gen", "cat"])
        self.assertEqual(scope.subcommands("echo 'open && rm x"), ["echo 'open", "rm x"])


if __name__ == "__main__":
    unittest.main()
