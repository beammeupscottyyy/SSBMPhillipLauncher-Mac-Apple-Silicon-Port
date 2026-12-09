# SSBM Phillip Launcher: macOS port (action phase)

Goal: native arm64 `.app` for macOS 14.1 on an M3. **The plan is in `PORT_MACOS_PLAN.md`.**
Do not re-research: findings there are verified. Read only the phase you are working on.

## Rules (keep sessions cheap and correct)
- Work one phase at a time, in order (Phase 0 → 5). Tick the box in `PORT_MACOS_PLAN.md` when done.
- Use `uv venv --python 3.12 .venv`; PySide6 must stay pinned to 6.9.3 (macOS 14.1; 6.12 needs 14.4).
- Keep Windows behavior intact: branch on `sys.platform`, put OS code behind `launcher/platform_*.py`.
- Never read all of `launcher/app.py` (1301 lines): `grep -n` for the symbol, then read ±40 lines.
- Use `Edit` for small changes, never rewrite whole files. Don't paste logs: `tail -40`, or `grep -i error`.
- Test headless first: `QT_QPA_PLATFORM=offscreen`, and `bot_runner.py --test-cpu 3`.
- Dolphin is x86_64 (Rosetta): expected. Don't try to rebuild it.
- Ask before: pushing, opening PRs, installing system software (brew, Rosetta), `pkill` of the user's own Dolphin.
- Commit per phase on branch `macos-port` with a short message.

## Token-saving tips for the user
1. Start each phase in a **fresh session** (`/clear`) and say "Do Phase N of PORT_MACOS_PLAN.md". Context stays small.
2. Use a cheaper model (Sonnet or Haiku) for Phases 0, 4 and 5 (mechanical); keep the strongest for Phases 1-3.
3. Use plan-first for Phase 2/3, then let it run; avoid chatty back-and-forth mid-edit.
4. Paste only the failing 20 lines of an error, not whole terminal output.
5. Run the manual game tests yourself (Phase 3) and report results in one line; don't have Claude drive the GUI by screenshots.
6. Run `/compact` when a session passes ~50% context; `/cost` shows usage.
7. Don't re-run research subagents; the plan is the source of truth. Update it when facts change.
