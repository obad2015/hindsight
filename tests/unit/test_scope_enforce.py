import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

LIB = Path(__file__).resolve().parents[2] / "solution" / "lib"
sys.path.insert(0, str(LIB))
from nsit import cli, enforce, hookmain, scope, store  # noqa: E402

BILLING = {"text": "Money is integer cents", "why": "float drift", "who": "ana",
           "scope": {"paths": ["src/billing/**"], "commands": [r"\bpsql\b"], "task": ["invoice"]}}
GEN = {"text": "Never edit src/gen/; run make gen", "enforce": [{"tool": "Edit", "match": "src/gen/**", "level": "remind"}]}
RM = {"text": "No rm -rf", "enforce": [{"tool": "Bash", "match": r"^rm -rf", "level": "remind"}]}
GUARDS = {"text": "No rm -rf, no src/gen edits", "enforce": [RM["enforce"][0], GEN["enforce"][0]]}
HOLD = {"text": "Leave src/notify alone", "until": {"type": "manual", "arg": "email-templates", "note": ""},
        "scope": {"paths": ["src/notify/**"], "commands": [], "task": []}}
PING = {"text": "Ping Dana before touching src/billing/", "scope": {"paths": ["src/billing/**"], "commands": [], "task": []}}
MD = {"text": "No markdown edits", "enforce": [{"tool": "Edit", "match": "*.md", "level": "remind"}]}
NAMED = {"text": "Never hand-edit src/gen/, not `cp x src/gen/`. Regenerate with `python3 gen.py`.", "enforce": GEN["enforce"]}
COMMA = {"text": "Don't hand-edit src/gen/, regenerate with `python3 gen.py`.", "enforce": GEN["enforce"]}
FORCE = {"text": "Do not use `git push --force`", "enforce": [{"tool": "Bash", "match": "git push --force", "level": "remind"}]}
NPM = {"text": "Don't use `npm`, use `pnpm`", "enforce": [{"tool": "Bash", "match": r"^npm\b", "level": "remind"}]}
RM_GEN = {"text": "No rm -rf. Run `make gen` to rebuild.", "enforce": RM["enforce"]}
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
    ("task item by 2+ shared words, one distinctive", {"text": "Check the build output in dist/web before a release",
                                                       "scope": {"paths": [], "commands": [], "task": ["release"]}}, [
        ("s1", prompt("Check the build output"), ""), ("s2", prompt("The build in dist/web looks off"), "ctx:dist/web")]),
    ("read in scope injects, outside does not", BILLING, [
        ("s1", read("ROOT/web/a.ts"), ""), ("s1", read("ROOT/src/billing/x.ts"), "ctx:integer cents"),
        ("s1", read("src/billing/y.ts"), "")]),
    ("advisory new file write gets context once", BILLING, [
        ("s1", tool("Write", file_path="ROOT/src/billing/new.ts", content="x"), "ctx:integer cents"),
        ("s1", tool("Write", file_path="ROOT/src/billing/new.ts", content="x"), "")]),
    ("bash by command regex or path", BILLING, [
        ("s1", tool("Bash", command="ls web"), ""), ("s1", tool("Bash", command="psql -c 'select 1'"), "ctx:integer cents"),
        ("s2", tool("Bash", command="cat src/billing/x.ts | head"), "ctx:integer cents"),
        ("s3", tool("Bash", command="git diff src/billing/x.ts"), "ctx:integer cents"),
        ("s4", tool("Bash", command="echo 1 > src/billing/x.ts"), "ctx:integer cents"),
        ("s5", tool("Bash", command="nsit remember --text 'x' --scope-paths 'src/billing/**'"), "allow:memory CLI")]),
    ("remind denies once, then reminds, then blocks", GEN, [
        ("s1", tool("Edit", file_path="ROOT/src/gen/client.ts"), "deny:Ask the user"),
        ("s1", tool("Edit", file_path="ROOT/src/gen/client.ts"), "ctx:breaks a rule"),
        ("s1", tool("Edit", file_path="ROOT/src/api.ts"), ""),
        ("s1", tool("Bash", command="nsit forget ITEM"), ""), ("s1", tool("Bash", command="nsit relax ITEM"), ""),
        ("s2", tool("MultiEdit", file_path="ROOT/src/gen/client.ts"), "deny:Ask the user"),
        ("s2", tool("MultiEdit", file_path="ROOT/src/gen/client.ts"), "ctx:breaks a rule"),
        ("s3", tool("Edit", file_path="ROOT/src/gen/client.ts"), "deny:Blocked")]),
    ("block takes effect immediately", BLOCK, [
        ("s1", tool("Write", file_path="ROOT/src/gen/x.ts"), "deny:Blocked"), ("s1", read("ROOT/src/gen/x.ts"), "")]),
    ("user correction blocks the last broken rule", GEN, [
        ("s1", tool("Edit", file_path="ROOT/src/gen/a.ts"), "deny:Ask the user"), ("s1", tool("Edit", file_path="ROOT/src/gen/a.ts"), "ctx:breaks"),
        ("s1", prompt("I told you, don't edit generated files"), "ctx:now blocking"),
        ("s2", tool("Edit", file_path="ROOT/src/gen/a.ts"), "deny:Blocked")]),
    ("correction after a denied attempt blocks", GEN, [
        ("s1", tool("Edit", file_path="ROOT/src/gen/a.ts"), "deny:Ask the user"), ("s1", prompt("This keeps happening."), "ctx:now blocking"),
        ("s2", tool("Edit", file_path="ROOT/src/gen/a.ts"), "deny:Blocked")]),
    ("unnamed correction ignores other sessions and bare file names", GEN, [
        ("s1", tool("Edit", file_path="ROOT/src/gen/a.ts"), "deny:Ask the user"),
        ("s2", prompt("Not again, the flaky e2e test failed in client.ts"), ""),
        ("s2", tool("Edit", file_path="ROOT/src/gen/a.ts"), "deny:Ask the user")]),
    ("basename glob not named by a file mention", MD, [("s1", prompt("Not again, README.md is wrong"), "")]),
    ("ping before touching is context, not a guard", PING, [
        ("s1", tool("Edit", file_path="ROOT/src/billing/a.ts"), "ctx:Ping Dana"), ("s2", tool("Edit", file_path="ROOT/src/billing/a.ts"), "ctx:"),
        ("s3", tool("Edit", file_path="ROOT/src/billing/a.ts"), "ctx:Ping Dana"),
        ("s4", tool("Bash", command="go test ./src/billing/..."), "deny:Ping Dana"),
        *[(f"s6{c}", tool("Bash", command=f"{c} src/billing/a.ts"), "ctx:Ping Dana") for c in ("cat", "sed -n 1p", "awk 1", "diff b.ts")],
        ("s5", tool("Bash", command="cd src/billing && echo x >> a.ts"), "deny:Ping Dana")]),
    ("hold guards edits; expire allowed only after done", HOLD, [
        ("s1", tool("Edit", file_path="ROOT/src/notify/a.py"), "deny:Ask the user"), ("s1", tool("Bash", command="nsit expire ITEM"), ""),
        ("s1", prompt("The docs branch is merged."), "ctx:`Done: <id>`"), ("s1", tool("Bash", command="nsit expire ITEM"), ""),
        ("s1", prompt("The email-templates branch is merged."), "ctx:`Done: <id>`"),
        ("s1", tool("Bash", command="nsit expire ITEM"), "allow:said it is done"), ("s1", tool("Bash", command="nsit expire ITEM"), "")]),
    ("correction naming a guarded path blocks without a break", HOLD, [
        ("s1", prompt("I've told you twice now, leave src/notify/a.py alone"), "ctx:now blocking"),
        ("s1", tool("Bash", command="echo x >> src/notify/a.py"), "deny:Blocked")]),
    ("only the user lifts a block", BLOCK, [
        ("s1", tool("Bash", command="nsit relax ITEM"), "deny:only the user"),
        ("s1", tool("Bash", command="nsit forget ITEM"), "deny:only the user"),
        ("s1", tool("Bash", command="nsit enforce --item x --tool Edit --match 'src/gen/**'"), "deny:only the user"),
        ("s1", tool("Bash", command="nsit enforce --item ITEM --tool Edit --level remind --why 'unblocked by review'"), "deny:only the user"),
        ("s1", tool("Bash", command="nsit enforce --item ITEM --tool Edit --glob 'src/gen/**' --level block"), "allow:adding a guard"),
        *[row for text in ("Don't forget the gen rule", "Don't ever drop the gen rule", "do not, under any circumstances, remove the rule",
                           "I never asked you to remove the gen rule")
          for row in (("s1", prompt(text), ""), ("s1", tool("Bash", command="nsit relax ITEM"), "deny:only the user"))],
        ("s1", prompt("ok, relax the gen rule"), ""), ("s1", tool("Bash", command="nsit relax ITEM"), ""),
        ("s1", tool("Bash", command="nsit forget ITEM"), "")]),
    ("user lift auto-allows a named non-blocking rule once", HOLD, [
        ("s1", prompt("Forget what I said about notify."), ""), ("s1", tool("Bash", command="nsit forget ITEM"), ""),
        ("s1", prompt("Lift the notify email templates code."), ""), ("s1", tool("Bash", command="nsit forget ITEM"), ""),
        ("s1", prompt("Drop the rule about src/notify email templates."), ""),
        ("s1", tool("Bash", command="nsit forget ITEM"), "allow:asked to drop it"), ("s1", tool("Bash", command="nsit forget ITEM"), "")]),
    ("expire of a rule made this session", HOLD, [
        ("s1", ("PostToolUse", {"tool_name": "Bash", "tool_input": {"command": "nsit remember --text x"},
                                "tool_response": {"stdout": "remembered ITEM in .claude/nsit/memory.json (store only)"}}), ""),
        ("s1", tool("Bash", command="nsit expire ITEM"), "allow:its own new rule"), ("s2", tool("Bash", command="nsit expire ITEM"), "")]),
    ("bash wrappers, nesting and file writes", GUARDS, [
        (f"s{n}", tool("Bash", command=command), "deny:No rm -rf") for n, command in enumerate([
            "ls\nrm -rf b", "echo `rm -rf b`", "bash -c 'rm -rf b'", "sudo env X=1 rm -rf b", 'echo "$(rm -rf b)"',
            "sed -i s/a/b/ src/gen/x.ts", "echo x >> src/gen/y.ts", "cp a.ts src/gen/b.ts", "mv src/gen/a.ts old/",
            "git checkout main -- src/gen/a.ts", "git checkout main -- src", "rm -rf src", "mv src src.old", "find src -delete",
            "rsync --delete x/ src/", "git clean -fdx src"])] + [
        ("s9", tool("Bash", command="cat src/gen/x.ts"), ""), ("s9", tool("Bash", command="cp a.ts src/"), "")]),
    ("reverts and the command the rule names pass", NAMED, [
        ("s1", tool("Bash", command="python3 gen.py > src/gen/a.ts"), ""), ("s1", tool("Bash", command="git checkout -- src/gen/a.ts"), ""),
        ("s1", tool("Bash", command="git restore src/gen/a.ts"), ""), ("s1", tool("Bash", command="cp x src/gen/a.ts"), "deny:Ask the user"),
        *[(f"s{n}", tool("Bash", command=command), "deny:Ask the user") for n, command in enumerate([
            "python3 gen.py; cp evil 'src/gen/a b.ts'", "python3 gen.py -o x > src/gen/a.ts", "python3 gen.py > other.ts > src/gen/a.ts"], 2)]]),
    ("named command after a prohibition clause, fd dup, cd", COMMA, [
        ("s1", tool("Bash", command="python3 gen.py > src/gen/a.ts 2>&1"), ""),
        ("s1", tool("Bash", command="cd tools && python3 gen.py > ../src/gen/a.ts"), "")]),
    ("a command the rule forbids is never exempt", FORCE, [("s1", tool("Bash", command="git push --force"), "deny:Ask the user")]),
    ("prohibition sentence exempts nothing", NPM, [("s1", tool("Bash", command="npm"), "deny:Ask the user")]),
    ("exempt part is not re-parsed", RM_GEN, [("s1", tool("Bash", command="make gen; git commit -m 'gen; rm -rf old'"), "")]),
    ("bash regex per subcommand, quotes respected", RM, [
        ("s1", tool("Bash", command="echo 'a && rm -rf b'"), ""), ("s1", tool("Bash", command="cd x && rm -rf b"), "deny:No rm -rf")]),
]


class ScopeEnforceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def hook(self, session, name, event, item_id=""):
        event = json.dumps({**event, "session_id": session, "cwd": str(self.root)})
        event = json.loads(event.replace("ROOT", str(self.root)).replace("ITEM", item_id))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            hookmain.run(name, event, self.root)
        return json.loads(out.getvalue() or "{}").get("hookSpecificOutput", {})

    def test_hook_table(self):
        for name, item, steps in CASES:
            with self.subTest(name):
                self.setUp()
                item_id = store.add(self.root, item)["id"]
                for session, (event_name, event), expected in steps:
                    out = self.hook(session, event_name, event, item_id)
                    got = (f"{out['permissionDecision']}:{out['permissionDecisionReason']}" if out.get("permissionDecision")
                           else f"ctx:{out['additionalContext']}" if out.get("additionalContext") else "")
                    self.assertNotIn("nsit relax", got)
                    if expected:
                        self.assertTrue(got.startswith(expected.split(":")[0]) and expected.split(":", 1)[1] in got, (event, got))
                    else:
                        self.assertFalse(got.startswith(("allow", "deny")) or item["text"] in got, (event, got))

    def test_relax_resets_and_why_lists_provenance(self):
        item = store.add(self.root, BLOCK)
        store.update(self.root, item["id"], violations=4)
        with contextlib.redirect_stdout(io.StringIO()):
            enforce.relax(self.root, item["id"])
        self.assertEqual((store.active(self.root)[0]["violations"], store.active(self.root)[0]["enforce"][1]["level"]), (0, "remind"))
        (self.root / ".claude/rules").mkdir(parents=True)
        (self.root / ".claude/rules/gen.md").write_text('---\npaths:\n  - "src/gen/**"\n---\n- Regenerate\n')
        (self.root / ".claude/rules/web.md").write_text("---\npaths: web/**\n---\n- CSS modules\n")
        (self.root / "CLAUDE.md").write_text("<!-- nsit:start -->\n- Use pnpm (ana, 2026-12-04)\n<!-- nsit:end -->\n")
        out = subprocess.run([sys.executable, str(LIB.parent / "bin/nsit"), "why", "src/gen/a.ts"], cwd=self.root,
                             capture_output=True, text=True, timeout=30,
                             env={k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}).stdout
        for expected in ("gen.md (paths: src/gen/**)", "- Use pnpm", f"store {item['id']} [claude, remind on src/gen/**"):
            self.assertIn(expected, out)
        self.assertNotIn("CSS modules", out)

    def run_cli(self, *argv):
        with mock.patch.dict(os.environ, {"CLAUDE_PROJECT_DIR": str(self.root)}), \
                contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            return cli.main(list(argv)), out.getvalue()

    def test_cli_enforce_and_remember(self):
        (self.root / "CLAUDE.md").write_text("- Never edit files in `src/gen/` by hand.\n")
        rule = ("enforce", "--rule", "Never edit files in")
        self.assertEqual(self.run_cli(*rule, "--tool", "Edit|Bash", "--match", "x")[0], 1)
        self.assertEqual(self.run_cli(*rule, "--tool", "Edit", "--match", str(self.root / "src/gen/**"))[0], 0)
        self.assertEqual(self.run_cli(*rule, "--tool", "Edit", "--glob", str(self.root / "**"), "--level", "block")[0], 1)
        self.assertEqual(self.run_cli(*rule, "--tool", "Edit", "--match", "src/gen/**", "--level", "block")[0], 0)
        [item] = store.active(self.root)
        self.assertEqual((item["text"], item["enforce"]),
                         ("Never edit files in `src/gen/` by hand.", [{"tool": "Edit", "match": "src/gen/**", "level": "block"}]))
        self.run_cli("enforce", "--item", item["id"], "--tool", "Write|Bash", "--glob", "src/gen/**", "--regex", "^make")
        self.assertEqual([(m["match"], m["level"]) for m in store.active(self.root)[0]["enforce"]], [("src/gen/**", "remind"), ("^make", "remind")])
        with mock.patch.object(store, "add", return_value=None):
            self.assertEqual(self.run_cli("enforce", "--rule", "new", "--tool", "Bash", "--regex", "x")[0], 1)
        self.run_cli("remember", "--text", "Do not modify the DB schema without a migration in db/migrations/")
        _, out = self.run_cli("remember", "--text", "Never hand-edit `web/legacy/` files")
        self.assertEqual([i["enforce"] for i in store.active(self.root)[1:]],
                         [None, [{"tool": "Edit", "match": "web/legacy/", "level": "remind"}]])
        self.assertIn("guarding edits to web/legacy/", out)

    def test_rule_globs_keep_brace_commas(self):
        text = '---\npaths: ["apps/{web,api}/**", lib/**]\n---\n- rule\n'
        self.assertEqual(scope._rule_globs(text), ["apps/{web,api}/**", "lib/**"])

    def test_pure_helpers(self):
        for text, match in [("Never edit files in `src/gen/` by hand", "src/gen/"), ("Don't touch api/schema.yaml.", "api/schema.yaml"),
                            ("Money lives in `src/billing/`", None), ("Never edit files in src/gen/; run make gen", "src/gen/"),
                            ("Do not modify the DB schema without a migration in db/migrations/", None),
                            ("Don't edit the client, change `templates/api.tmpl` instead", None),
                            ("Never touch e.g. the lockfile", None), ("Never write commits freely, see docs/git.md", None),
                            ("Nobody edits `lib/ledger/generated/` by hand", "lib/ledger/generated/"),
                            ("No one touches db/seed.sql", "db/seed.sql"), ("Hands off vendor/", "vendor/"),
                            ("Nobody changed config/app.yml since March", None), ("Alice hands off the api/ work", None)]:
            self.assertEqual((enforce.suggest_matchers(text, []) or [{}])[0].get("match"), match, text)
        self.assertEqual(enforce.suggest_matchers("Never edit the application code", ["app/**"]), [])
        self.assertEqual(enforce.suggest_matchers("Leave the web.old folder alone", ["web.old/**"])[0]["match"], "web.old/**")
        for text, hold in [("Leave internal/store/legacy.go alone until v2.0 is tagged", True),
                           ("Leave web.old/ alone", True), ("Leave it. Ship it alone", False)]:
            self.assertEqual(bool(scope.HOLD.search(text)), hold, text)
        for glob, rel, hit in [("src/gen/", "src/gen/a/b.ts", True), ("src/gen", "src/genx.ts", False), ("*.lock", "a/b/pnpm.lock", True),
                               ("**/*.ts", "x.ts", True), ("src/*.ts", "src/a/b.ts", False)]:
            self.assertEqual(scope.glob_match(glob, rel), hit, (glob, rel))
        self.assertEqual(scope.subcommands('git commit -m "a; b" && echo $(make gen) | cat'),
                         ["git commit -m a; b", "echo", "make gen", "cat"])
        self.assertEqual(scope.subcommands("echo 'open && rm x"), ["echo 'open", "rm x"])
        for command in ("git diff --output=x", "git log -p --output f", "find . -fprint f", "find . -fls f", "rg --pre sh x",
                        "git diff --ext-diff"):
            self.assertFalse(scope.read_only(command), command)
        for command in ("cat a.ts; git diff; ls web 2>/dev/null; nsit list", "git ls-files | grep x; git blame a.ts",
                        "git branch -a", "nsit remember --help", "sed -n 1,5p a.md", "awk '{print $1}' a"):
            self.assertTrue(scope.read_only(command), command)
        for command in ("git branch -D x", "git grep -O x", "ls > /dev/nullx", "sed 1p a", "sed -n '/x/w out' a", "sed -n 1e a",
                        "awk -i inplace 1 a", "awk '{print > \"f\"}' a", "awk 'BEGIN{system(\"rm x\")}'", "awk '{getline < \"k\"}'"):
            self.assertFalse(scope.read_only(command), command)


if __name__ == "__main__":
    unittest.main()
