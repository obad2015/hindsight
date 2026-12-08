import io
import sys
from types import SimpleNamespace

from nsit import capture, doctor, enforce, expiry, failures, hookmain, scope, stale

from alt_scribe import scribe


def _no_nudge(handler):
    return lambda event, ctx: {key: value for key, value in (handler(event, ctx) or {}).items() if key != "additionalContext"}


hookmain.MODULES = (
    expiry,
    SimpleNamespace(HANDLERS={"PreToolUse": capture._pre_tool_use, "PostToolUse": capture._post_tool_use,
                              "UserPromptSubmit": lambda event, ctx: capture._user_prompt_submit(event, ctx) and None}),
    scope,
    SimpleNamespace(HANDLERS={"PreToolUse": enforce._on_pre_tool}),
    stale,
    SimpleNamespace(HANDLERS={name: _no_nudge(handler) for name, handler in failures.HANDLERS.items() if name != "Stop"}),
    doctor,
    scribe,
)

if len(sys.argv) > 1 and sys.argv[1] == "Stop":
    data = sys.stdin.read()
    scribe.join(data)
    sys.stdin = io.StringIO(data)
sys.exit(hookmain.main(sys.argv))
