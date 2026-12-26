# trade-plan-monitor development

Keep English documents and their `.zh-CN.md` review copies together. Update plans, specifications, tasks, guides and reports in pairs with equivalent IDs, thresholds, commands, paths and acceptance criteria. Restore parity first if missing or inconsistent. Commit with `type: 中文摘要`, a blank line and Chinese `- ` bullets.

Use Python 3.14 in `.venv` from this repo root. Backend tests use `python -m pytest -m "not live"`. Frontend checks use `npm run type-check` and `npm test -- --run` under `web/`. Live market data, business models and outbound notifications require explicit authorization.

## Codex and Claude Code workflow

Use this workflow for each development task in `trade-plan-monitor/`. The same tool supports another Git project via `--repo` when its owner authorizes the provider and source scope. Keep unrelated projects and private data out of the assignment.

1. From the repository root, run `.\.venv\Scripts\python.exe -m scripts.delegation start ID` with `--risk low|normal|high` and explicit `--edit` paths before development. Use a fresh ID per issue, including direct work. Keep one active task per Codex thread. Close blocked work with `finish ID --blocked`.
2. Codex defines acceptance cases, failure boundaries, test commands and the smallest useful file set. Use `--direct` for simple work. Delegate implementation and regressions for ordinary and complex tasks using `run ID` with the approved HTTPS endpoint and a focused brief via stdin. Use only authorized sources and synthetic fixtures. Never pass credentials, live records or unrelated files. If delegation is unavailable, disclose the cause and keep recording direct work where feasible.
3. Codex independently reads `diff ID --patch`, checks regressions and applies reviewed bytes with `apply ID --review HASH`. Use `check ID -- COMMAND` for reviewer-selected tests. Return concise failures to the same task with `run ID` to resume. Use `--fresh` only for a broken or unsuitable session. Keep raw logs out of model context.
4. Treat trading rules, funds, positions, delivery, privacy, concurrency and migrations as high risk. Verify an independent negative or boundary case. Add specialist review only for a concrete risk. Run focused checks per change and a broader regression suite at the phase boundary. Preserve existing assertions and bilingual documentation.
5. After reviewing the final diff and passing checks, record `finish ID --reviewed` with `--independent` for high risk. Codex controls integration and Git. Only use `publish` or `--push` with corresponding user authorization. Keep separate commits when requested and verify the remote branch.
6. Run `report ID` at handoff. Report Claude calls, Codex main-thread usage, cache reads and known totals. Label partial measurements and missing providers. Refresh `report` on the next turn to settle the previous tail. Never equate token volume with price. See [the operating guide](docs/development/claude-delegation.md).
