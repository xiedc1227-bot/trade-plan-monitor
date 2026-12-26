# Claude Code delegation and token tracking

[中文](claude-delegation.zh-CN.md) · [Agent instructions](../../AGENTS.md)

## Start with the smallest useful scope

Use Python 3.14, Git and a local Claude Code CLI supporting `--restricted` and `--safe-mode`. The helper has no Python package dependencies. Run from the project root. To reuse the helper from this checkout for another Git project, put `--repo PATH` before the subcommand. Review that project's authorization and instructions first.

Choose one ID per issue. Record simple work with `--direct`. For larger work Codex defines the goal, allowed files, one positive and one negative case, invariants and non-goals. Keep the brief under 8000 characters. Give Claude narrow implementation and regression work. Keep unrelated tasks in separate threads to reduce cached context. Process tasks serially within a thread.

## Delegate, inspect and verify

The following commands show the lifecycle. Run one step at a time. Substitute real paths, an authorized HTTPS base URL in `$endpoint`, the prompt in `$brief` and the inspected digest in `$review`. No prompt should contain a secret. Use UTF-8 for stdin. A typical brief asks for regression coverage of mixed exit and alert rules, preservation of all existing assertions and no network access.

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python -m scripts.delegation start DEMO-01 --risk normal --edit tests/unit/test_example.py --read src/trade_plan_monitor/research/render.py
$brief | & $python -m scripts.delegation run DEMO-01 --endpoint $endpoint
& $python -m scripts.delegation diff DEMO-01 --patch
& $python -m scripts.delegation apply DEMO-01 --review $review
& $python -m scripts.delegation check DEMO-01 -- $python -B -m pytest -q -m "not live" tests/unit/test_example.py
& $python -m scripts.delegation finish DEMO-01 --reviewed
& $python -m scripts.delegation report DEMO-01
```

- `start` accepts explicit files, each up to 1 MiB of UTF-8 text. Existing sources must be clean and tracked. New edit targets may be absent. The candidate uses copies and excludes Git metadata. Check the content yourself for sensitive material, including test fixtures. Extension and path filters cannot classify arbitrary text.
- `run` reads only the approved routing and authentication keys from the environment or the user settings file. The default endpoint is `https://api.anthropic.com`. A custom endpoint must match the configured HTTPS URL. Use only the provider the user authorized. The CLI can read, edit and write in its isolated working directory. It cannot run project commands. A resumed invocation uses the same task session. Allow up to 900 seconds by default, or set `--timeout`.
- Read the entire relevant diff. `apply` checks the digest, read-only files and local baseline. Unknown files, deletion, links and drift block integration. Application changes the selected working files locally. Failed checks leave changes in place for review. After failure, pipe the smallest useful failure description into the same `run`, inspect and apply again. Use `--fresh` for a lost session. To change scope, close the old task as blocked and reassess current files.
- Only the reviewer supplies `check` commands. They run on the host after review. The CLI returns the exit code and a short output tail. Do not pass secrets. Rerun each registered command after changing scoped files. Mark high-risk work with `--risk high` and record `--independent` at finish only after a separate boundary check. These flags attest to human or Codex review. The helper cannot decide business correctness.
- Use `finish ID --blocked` for unfinished work. After interruption, first check whether the process is still running. An unresolved attempt stays unknown. For direct work, make and review the edits between start and check. The example below shows a whitespace check. Also verify bilingual content and add any relevant tests.

```powershell
& $python -m scripts.delegation start DEMO-02 --direct --risk low --edit README.md README.zh-CN.md
& $python -m scripts.delegation check DEMO-02 -- git diff --check -- README.md README.zh-CN.md
& $python -m scripts.delegation finish DEMO-02 --reviewed
& $python -m scripts.delegation report
```

## Read usage and limits

`finish` and `report` write local `.delegation/usage.md` and `.delegation/usage.zh-CN.md`. The SQLite ledger is `.delegation/ledger.sqlite3`. `report ID` shows individual attempts, exit codes, per-agent counters, known subtotal and total. `report` lists all tasks. The ledger does not keep prompts, credentials or raw test logs. The separate CLI session under `.delegation/ID/session/` can contain prompts and code. Keep the entire local directory private. After closure, the disposable `work/` and `session/` subdirectories may be removed while retaining the ledger.

- Codex reads only the current `CODEX_THREAD_ID` session's usage events. The first task starts at the turn boundary. Subsequent tasks in that turn start at the prior task's sampled end. `input` excludes `cache_read`. Reasoning is included in output. A new thread needs a prior counter or a verified first request. The latest task is provisional until `task_complete`. Run `report` in the same thread on the next turn to include the response tail. Keep each task within one turn. Separate Codex subagents and other threads are outside this measurement.
- Claude counts each invocation's `usage` once, including reported failed attempts. The sum is `input + cache_read + cache_write + output`. Model breakdowns and cache subcategories are never added again. A direct task has zero Claude calls.
- Missing or inconsistent measurements produce `null` totals and a separate `known` subtotal. `settled` identifies the Codex interval boundary. Counts include cached tokens and do not represent charges. Do not compare providers by raw totals alone.

## Publish only with authorization

Update the project's bilingual task list and review report when applicable. `publish` handles only the original clean `--edit` scope, on the same branch and commit, after acceptance. Use an independently reviewed, explicitly scoped Git commit if other documentation must ship in the same change. Never include the local ledger. Use `--push` only with prior authorization for this remote and branch. It requires an existing matching branch on `origin`, uses no force and verifies the remote commit. Omit the flag for local commit only.

```powershell
& $python -m scripts.delegation publish DEMO-01 --subject "test: 补充投研规则回归" --bullet "覆盖空选择与边界输入" --push
```

## Test the helper

The tests use synthetic sessions and temporary Git repositories, including a local bare remote. They need local hard-link support. They do not require real API calls.

```powershell
& $python -B -m pytest -q tests/unit/test_delegation.py tests/unit/test_delegation_accounting.py
.\.venv\Scripts\ruff.exe check scripts/delegation tests/unit/test_delegation.py tests/unit/test_delegation_accounting.py
```
