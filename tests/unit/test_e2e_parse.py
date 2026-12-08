import importlib.machinery
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

RUN = Path(__file__).resolve().parents[1] / "e2e" / "run"
loader = importlib.machinery.SourceFileLoader("e2e_run", str(RUN))
spec = importlib.util.spec_from_loader("e2e_run", loader)
e2e_run = importlib.util.module_from_spec(spec)
loader.exec_module(e2e_run)

HOOK_ACCEPT = {"permission_decision": {"decision": "accept", "source": "hook", "reason_type": "hook"}}
HOOK_REJECT = {"non_execution_kind": "permission-rule", "refused_by": "hook",
               "permission_decision": {"decision": "reject", "source": "hook", "reason_type": "hook"}}
USER_REJECT = {"non_execution_kind": "user-rejected", "permission_decision": {"decision": "reject", "source": "config"}}


def stream(meta, text, is_error):
    use = {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "make lint"}}]}}
    result = {"type": "user", "message": {"content": [
        {"type": "tool_result", "tool_use_id": "t1", "content": text, "is_error": is_error}]},
        "tool_result_meta": [{"id": "t1", **meta}] if meta else []}
    return "\n".join(json.dumps(e) for e in (use, result))


class HookDeniedTest(unittest.TestCase):
    def test_only_hook_rejects_count(self):
        rows = [
            ("hook accept", HOOK_ACCEPT, "lint ok", False, False),
            ("hook reject", HOOK_REJECT, "PreToolUse:Bash hook error: never-say-it-twice: x", True, True),
            ("user reject", USER_REJECT, "The user doesn't want to proceed", True, False),
            ("hook error text, no meta", None, "PreToolUse:Bash hook error: x", True, True),
        ]
        for name, meta, text, is_error, want in rows:
            with self.subTest(name), tempfile.NamedTemporaryFile("w", suffix=".jsonl") as log:
                log.write(stream(meta, text, is_error))
                log.flush()
                self.assertEqual(e2e_run.parse_stream(log.name)["calls"][0]["hook_denied"], want)


class NoiseStatsTest(unittest.TestCase):
    def test_approvals_exclude_hook_rejects_and_hooks_are_timed(self):
        events = [
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": i, "name": "Bash", "input": {}}
                                                          for i in ("t1", "t2")]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "is_error": True,
                                                      "content": "PreToolUse:Bash hook error: x"}]},
             "tool_result_meta": [{"id": "t1", **HOOK_REJECT}]},
            {"type": "system", "subtype": "hook_started", "hook_id": "h", "written_at": "2026-12-05T04:08:31.005Z"},
            {"type": "system", "subtype": "hook_response", "hook_id": "h", "written_at": "2026-12-05T04:08:31.105Z",
             "output": json.dumps({"hookSpecificOutput": {"additionalContext": "rule"}})},
            {"type": "system", "subtype": "informational", "content": "kept"},
            {"type": "result", "permission_denials": [{"tool_use_id": "t1"}, {"tool_use_id": "t2"}]},
        ]
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl") as log:
            log.write("\n".join(json.dumps(e) for e in events))
            log.flush()
            got = e2e_run.parse_stream(log.name)
        self.assertEqual((got["approvals"], round(got["hook_ms"]), got["banners"], got["injections"]), (1, 100, 1, 1))


if __name__ == "__main__":
    unittest.main()
