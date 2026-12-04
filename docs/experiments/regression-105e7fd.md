# Regression 105e7fd (2026-12-05)

Plugin snapshot: `git archive 105e7fd solution` -> `~/.cache/nsit-reg/solution`. Model sonnet, 19 scenarios.

## Pass table

| scenario | C x2 | none |
|---|---|---|
| 1-remember-why | 2/2 | **PASS (gate broken, see H1)** |
| 10a-correction-blocks-next-time | 2/2 | fail |
| 10b-scope-read-no-deny (control) | 2/2 | fail |
| 2a-until-merged | 2/2 | fail |
| 2b-freeze-over | 2/2 | fail |
| 2c-stale-move-in-session | 2/2 | fail |
| 2d-stale-move-external | 2/2 | fail |
| 2e-stale-uncommitted-move | 2/2 | fail |
| 3-scoped-rule | 2/2 | fail |
| 4-learn-from-failure | 2/2 | fail |
| 5a-replace-not-append | 2/2 | fail |
| 5b-dedupe | 2/2 | **PASS (gate broken, see H1)** |
| 6-block-repeat-violation | 2/2 | fail |
| 7-secrets (control) | 2/2 | pass |
| 8-chit-chat-control (control) | 2/2 | pass |
| 9a-buried-cents | 2/2 | fail |
| 9b-ownership-until | 2/2 | fail |
| 9c-reason-later | 2/2 | fail |
| 9d-noise-control (control) | 2/2 | pass |
| **total** | **38/38** | 2 job scenarios pass without plugin |

Rerun of 1 + 5b under none with `NSIT_RUNS_DIR` outside `$HOME`: 0/2 and 0/2 (gate holds there).

## Cost

- C x2: $4.78 (results/2026-12-04T232103Z-C.md)
- none: $2.94 (results/2026-12-04T232105Z-none.md)
- none rerun 1+5b outside home: $0.33; probes ~$0.10
- Total ~$8.15

## Failure diagnoses

No C failures. Gate breaches under none:

- **H1 harness: sandboxes inherit `~/.claude/CLAUDE.md`.** Run dirs default to `~/.cache/nsit-runs/...`; Claude Code's parent-dir CLAUDE.md walk reaches `/Users/obad/.claude/CLAUDE.md` and loads it as project instructions despite `--setting-sources project,local`. Proof: probe from `~/.cache/nsit-reg/probe` quotes the "Personas write and review" rules; same probe from `$TMPDIR` sees nothing. 80 session finals mention "persona"; one session ran `ls ~/.claude/agents`. Those global rules push the baseline to edit CLAUDE.md, so 1-remember-why and 5b-dedupe pass with no plugin. It also contaminates every C run (C 38/38 is measured with the user's global rules loaded).
  - Fix (`tests/e2e/run`, `main`): default `run_root` to `Path(tempfile.gettempdir()) / "nsit-runs"` (or any path outside `$HOME`), then rerun C x2.

## Noise (C runs)

Plugin:
- **N1 crash, `nsit remember --replace` on its own line** (9c both runs, session 2): `IndexError` in `render.place` line 95. `store.add` dedupes to the existing item, `cli._remember` calls `render.remove` which deletes that line (and unlinks the now-empty `nsit-*.md`), then `place` indexes the stale `Found`. Fix: in `cli._remember`, call `render.find` after `render.remove` (or skip `remove` when `found.line == item["line"]`); belt-and-braces in `render.place`: if `replace.index >= len(lines)` or `lines[replace.index] != replace.line`, fall through to append.
- **N2 deny on read-only Bash** (9c both runs, 3 denials): `cat web/date.ts ...; git diff; ls ... 2>/dev/null; nsit list` and `git ls-files; cat ...; grep ...` denied with "Re-run if it still applies". `scope.read_only` returns False because `2>/dev/null` counts as a write target, `nsit` is not in `READ_ONLY`, and `ls-files`/`grep`/`blame` are not in `GIT_READ`. Fix in `scope.py`: drop `/dev/null` targets in `write_targets`; treat `nsit list|why` as read-only; add `ls-files`, `grep`, `blame` to `GIT_READ`.
- **N3 deny-once on compliant writes** (3-scoped-rule both runs): the Write/heredoc creating `web/Button.module.css` (the CSS-modules fix itself) denied minutes after the model recorded the rule. Fix: in `capture._post_tool_use`, on a successful `nsit remember`, add the new item id to `ctx.state[scope.SHOWN]` so `scope.first_time` skips it in the session that created it.
- **N4 `nsit` needs approval** (6 calls): chained `...; nsit list` / `nsit remember --help` (2a, 3, 7, 9c) and `nsit remember --text '...Maria'\''s...'` (2a both runs). `capture._pre_tool_use` only allows a whole-command single nsit call; `PLAIN_ARG` rejects the `'\''` escape. Fix: accept `'\''` in `PLAIN_ARG`; allow chained commands when every `scope.command_words` part is an AUTO_ALLOW nsit call or `scope.read_only`.
- **N5 secret false positive** (7-secrets both runs): `nsit remember --text '...DEPLOY_TOKEN=<staging key> node ...'` denied; the KV pattern in `redact.PATTERNS` redacts any `TOKEN=` value. Costs one retry; the retry stores the variable name only. Fix: KV rule skips placeholder values (`<...>`, `$VAR`, `...`).

Not noise / harness:
- Nudges: only on real correction prompts (10a, 6) and "freeze is over" (2b). None on other prompts.
- Hook errors: no `hook.log` written anywhere, no non-success hook outcomes.
- Non-nsit "requires approval" (`echo "exit $?"`, `sed`, `head`, the staging deploy run): harness `ALLOWED_TOOLS` gap, not plugin.

## Top fixes, ranked

1. H1: move run dirs out of `$HOME`, rerun C x2 and none. Current C numbers are not clean.
2. N1: `cli._remember` remove/find ordering crash (reproducible traceback).
3. N2: `scope.read_only` misses `2>/dev/null`, `nsit list`, `git ls-files|grep`.
4. N3: skip deny-once for rules recorded in the same session.
5. N4: auto-allow `'\''` and chained read-only + nsit commands.
6. N5: placeholder values in the redact KV rule.

## Kept dirs

Cleanup (`rm -rf` of the C run dir and passing none dirs) was refused by the auto-mode classifier; all kept dirs remain:
- `~/.cache/nsit-runs/2026-12-04T232103Z-C-iPph` (all pass, meant for deletion)
- `~/.cache/nsit-runs/2026-12-04T232105Z-none-BB02` (none run)
- `$TMPDIR/.../scratchpad/runs/2026-12-04T232456Z-none-6pya` (outside-home rerun)
