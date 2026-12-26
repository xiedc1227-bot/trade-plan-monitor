# Option 2 offline acceptance and sample preparation

[中文](option2-offline-acceptance.zh-CN.md) · [Rollout and rollback](option2.md) · [Live acceptance plan](../QuantDinger/quantdinger-live-integration-acceptance.md)

## 1. Start from the current project

Open a fresh PowerShell session at the project root. Use Python 3.14, the project `.venv`, development dependencies, dependencies in `web/` and the project's pinned test browser. See the [acceptance plan](../QuantDinger/quantdinger-live-integration-acceptance.md) for setup. During the offline run, avoid network installs, live credentials and changes to production switches. Tests create temporary SQLite databases and use the project's synthetic fixtures for historical state. Leave the business service running as configured.

The temporary P0–P7 and rollout environments have been retired. For each run record the commit, local changes, dependency versions, timestamp and counts of passes, failures and skips. Record any affected cases when tests fail or skip. Previous results apply only to their original runs.

## 2. Focused regression

```powershell
$py = ".\.venv\Scripts\python.exe"
$focus = @(
    "tests/unit/research/test_required_evidence.py"
    "tests/integration/test_research_legacy_quality.py"
    "tests/integration/test_research_supplement_temporal.py"
    "tests/integration/test_calendar_refusal_history.py"
    "tests/unit/research/test_preserve_verified_levels.py"
)
& $py -B -m pytest -p no:cacheprovider -q -m "not live" --tb=short @focus
if ($LASTEXITCODE) { throw "Focused regression failed" }
```

| Coverage | Acceptance criteria |
| --- | --- |
| Required metrics and quality thresholds | Omit 1 of the 8 metrics in turn. Model outputs `BUY`, `SELL` and `HOLD` all lose directional authority and yield `HOLD` with confidence capped at 35. With complete evidence, 50% freshness and 25% conflict permit direction. Lower freshness or higher conflict blocks it. |
| Historical snapshots, reports and approvals | Simulate the old gate only in the first test instance. After restart reject stale approvals. Claimed, unsent jobs require `RECONFIRM_REQUIRED` with an empty `dispatch_started_at`. Preserve the original records. |
| Six sources and cache timing | A synthetic clock covers the 400-day financial window, publication times, 899/900 seconds and 86400 seconds. Reopen SQLite and verify isolation by authorization scope, symbol and date with L1 both on and off. |
| Calendar permission refusal | Both API versions can read local minute history. Make only 1 mock upstream request and start no trading schedule or research job. |
| Price precision | Accept exact prior highs, prior lows and ATR14. Reject unsupported rounding or small changes with `RESEARCH_RESPONSE_INVALID`. |

## 3. Integrated regression

Continue in the same session. This scope includes section 2. Count overlapping results only once. Browser tests use local pages and mock APIs.

```powershell
$checks = @("tests/unit/research", "tests/unit/cache", "tests/unit/test_option2_config.py")
$checks += Get-ChildItem tests/integration/test_*.py |
    Where-Object BaseName -Match '^test_(research_.*|external_.*|option2_(cache|isolation|profiles)|chart_series|calendar_refusal_history|cache_(equivalence|revision|lifecycle|sqlite))$' |
    ForEach-Object FullName
$checks += Get-ChildItem tests/contract/test_*.py |
    Where-Object BaseName -Match '^test_(research|report|proposal|research_import)_api_projection$' |
    ForEach-Object FullName
& $py -B -m pytest -p no:cacheprovider -q -m "not live" --tb=short @checks
if ($LASTEXITCODE) { throw "Integration regression failed" }
npm --prefix web run test:e2e -- tests/e2e/chart-series.spec.ts tests/e2e/notification-targets.spec.ts tests/e2e/option2-isolation.spec.ts tests/e2e/research-report.spec.ts tests/e2e/research-import.spec.ts
if ($LASTEXITCODE) { throw "Browser regression failed" }
```

## 4. Database compatibility and backups

1. In a fresh session without `TPM_COMPAT_*` settings, run the migration and backup test command from [operations §4](option2.md) to check startup on a current source build. Then set the paths and SHA-256 digests for the independent 0032 and 0033 wheels as shown there and repeat with a fresh temporary directory. Require `both compatible startup paths passed` for each historical version. Mark historical compatibility blocked if either wheel is missing or its digest mismatches. Both runs exercise the same test set.
2. Only local recovery checks require `data/p0-archive/verified-backups-20261227.json`. It lists relative paths, byte lengths and SHA-256 values for 11 business backups plus the launcher, configuration and installed manifest digests. The command below checks backup files only. Project regression tests do not read business records. Keep the backups, manifest and wheels local.
3. Before restoring, compare digests and run `PRAGMA integrity_check` and `PRAGMA foreign_key_check` on a separate copy. Require `ok` and 0 rows respectively. Never overwrite the running database with a rehearsal copy.

```powershell
$root = (Resolve-Path -LiteralPath data/p0-archive).Path
$proof = Get-Content -Raw -LiteralPath "$root/verified-backups-20261227.json" | ConvertFrom-Json
$entries = @($proof.files.PSObject.Properties)
if ($entries.Count -ne 11) { throw "Unexpected backup count" }
foreach ($item in $entries) {
    $path = (Resolve-Path -LiteralPath (Join-Path $root $item.Name) -ErrorAction Stop).Path
    if (!$path.StartsWith($root + "\") -or (Get-FileHash -LiteralPath $path).Hash -ne $item.Value.sha256) {
        throw "Backup verification failed"
    }
}
```

## 5. Future live checks

- For P1, P2 and P6, establish approved symbols, sample windows, individual source permissions and call budgets again. Create new snapshots in an isolated database. Obtain approved minute evidence and set fresh performance budgets before comparing identical inputs with L1 on and off.
- For P3 and P5, check the new snapshots and previews and obtain approval before invoking a model. Generate proposals from accepted reports. Old report IDs, approvals and budgets do not carry forward. For P4, authorize each destination and independently confirm receipt.
- Offline results do not establish live source availability, successful delivery or acceptable model output. Record fresh evidence and sign-off using the [acceptance plan](../QuantDinger/quantdinger-live-integration-acceptance.md). Measure latency again on the new samples.
