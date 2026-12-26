# Option 2 · M5 release notes and integrated acceptance

2026-12-20 (UTC+8) · `feat/quantdinger-m0-infrastructure` · `834d7c1561c4` → `08df9e4165e0`

**Offline acceptance passed.** The release includes a standalone application wheel, 6 grant-controlled supplemental endpoints, expiry across restarts, cross-version read/write checks and rollback tools. Research, proposals, ordinary rules, enhanced charts, supplemental fetches, outbound delivery and L1 default off. Live calls and deployment remain unverified. See the [separate pilot register](option2-pilots.md).

## 1. Scope and versions

| Item | Verification |
|---|---|
| M5-01 · `a37c2b22f7ae` | 235 [source](option2-sources.md) and related cases plus 88 recovery and SDK boundary cases passed. Denials are scoped by endpoint. No new migration. |
| M5-02 · `7a12e658fe5c` | No drift after regeneration. Passed 121 contract checks, 2 bidirectional handoffs, 2181 frontend tests, type checking and both builds. |
| M5-03 · `d7c5ee1d66fa` | Concurrent cold reads initially loaded one report 2 times. Fixed the pre-publication race while retaining failure retries. Passed 124 focused cases, 121 repeated contract checks and 40 browser cases. |
| M5-04 · `08df9e4165e0` | [Rollback drills](../operations/option2.md) passed 14 checks per run with archived and current wheels. Verified the migration chain and both startup paths. |
| M5-05 | 1400 backend cases passed in the final grouped run. Another 12 passed against the installed wheel. Groups overlap and counts are not additive. |

Windows · Python `3.14.7` · pytest `9.1.1` · FastAPI `0.141.1` · SQLAlchemy `2.0.52` · Node.js `24.13.1` · npm `11.8.0` · Vue `3.5.41` · Playwright `1.62.1` · Chrome `157.0.8103.6`.

`trade_plan_monitor-0.1.0-py3-none-any.whl` · `2601341` bytes · SHA256 `4b4bae412d04f79626aabb94559bcb570212d5875467a31ae8c8688628308ea2`

The digest identifies this build only. The wheel contains production v2 web assets, migrations, templates and ported code. Dependencies are declared in `pyproject.toml`. Archived and locally built wheels are outside Git. Tests loaded the isolated installation without upstream source. A 0031-only build must never open an upgraded database.

## 2. Acceptance evidence

All checks used synthetic data, temporary SQLite databases and mock SDK, model transports and notification targets. Draft acceptance ended at `DRAFT`. Simulated fills required explicit actions in separate isolated scenarios.

| ID | Result and evidence |
|---|---|
| V01 | [Installed flow](../../tests/integration/test_research_import.py) reached report, proposal, extraction and draft from an empty database. Calls before grant 0. After grant, `trade_cal`, `daily` and `adj_factor` each received 1 call. Rereads made 0 calls. Existing calendar followed `PROVIDER` → `CACHE`. |
| V02 | [Evidence](quantdinger-m1.md) and [reports](quantdinger-m2.md) covered both exchanges, suspensions, missing factors, unpublished closes, future or unrelated announcements. Friday to Monday yielded 5/8 coverage, 20% freshness and `HOLD/35`. No invented time, price or second snapshot. |
| V03 | [Proposals](quantdinger-m3.md) passed only A to v14. Checked 3 rules and 4 quantities. Equality at CNY 11.25 or 15.88 did not trigger. For the prior 5-day mean of 1000, 1499 failed and 1500 passed. |
| V04 | [Workspace](quantdinger-m4.md) rejected invalid references, truncation, 100× quantities, breached limits, missing rules, reversed comparisons and core-share sales. Zero, unregistered and unsupported positions stay distinct. No model call without confirmation or with all candidates excluded. |
| V05 | Concurrent [confirmation](../../tests/integration/test_research_confirmation.py) kept one version. Old digests returned 409. Changes in symbol, version, position or close left old proposals read-only. Same-key drafts were deduplicated. With a fixed ID and revision 0, changing model and restarting caused 0 replays. |
| V06 | [Joint failure](../../tests/integration/test_option2_isolation.py) blocked a fetch and model together. Heartbeat reached revision 2 with 1 in-app event. Replay did not duplicate the simulated 500-share fill. Timeout stayed `UNKNOWN` and reports survived restart. |
| V07 | Captured logs, mock requests and responses. Private costs, secrets, broker information and excluded context stayed within scope. Research, proposal, extraction and save did not activate plans or alter positions. |
| V08 | [Handoffs](../../tests/integration/test_option2_profiles.py) exercised v1 → v2 → v1 and the reverse. Existing plans, receipts and manual entry survived disablement. v12, disabled clauses or unavailable models blocked transfer. |
| V09 | [Ordinary trades](../../tests/integration/test_research_ordinary_flow.py) covered empty, half, full movable and unknown fill states. Verified first-fill dependencies, opening caps, risk precedence and no buys after exit. |
| V10 | [Charts](quantdinger-m1c.md) matched quotes, studies, zoom, gaps, warmup, minutes and tables by `seriesHash`. Kept only `ta-v1` and rejected duplicates. For 5-minute bars including warmup, 10000 passed and 10001 returned 422 `CHART_WINDOW_TOO_LARGE`. |

| V11 | [Delivery](quantdinger-m2n.md) preserved successful targets when another failed. No misrouting on timeout, restart, rebinding or `RETRY_WAIT`. Historical events, missing admission and disabled delivery made 0 sends. |
| V12 | [Browser isolation](../../web/tests/e2e/option2-isolation.spec.ts) preserved manual input and historical charts in both profiles. Research, charts and delivery could be disabled independently. Backtests, browsing, research and drafts did not send notifications. |
| V13 | At capacity 2, A, B, A, C evicted B. For each resource 10 concurrent same-key reads shared 1 load. Cancellation, failures and invalidation left subsequent reads clean. [Adapters with mock responses](../../tests/integration/test_cache_sqlite.py) expired news 1 second after restart at second 899. History made 0 external calls. Company and financial data expired at second 86400. |
| V14 | [Revision comparison](../../tests/integration/test_option2_cache.py) corrected an intermediate factor without changing the last date or count. Rollback kept the original chart, dirty state blocked the current read and a delayed proposal could not transfer. New MA20 changed. Historical charts and reports remained stable after restart. |
| V15 | See section 3. L1 failure allowed bypass. SQLite revision failure returned 503. Each read rechecked transfer eligibility. |
| V16 | [Migration](../../tests/integration/test_option2_migration.py) covered 0031 → 0032 → 0033 on isolated copies. Counts, keys, hashes and provenance matched across 20 business, 5 research and 3 delivery tables. Drafts, simulated 100-share fill, 200-share holding and receipts survived with 0 duplicate deliveries. |
| V17 | The [batch register](option2-pilots.md) retains prerequisites and offline checks. Integrated results are recorded here separately. No unauthorized pilot ran. |

**Browser evidence from this run** · v2 retained history after an unknown model outcome. Fetch consent remained unchecked.

![Research panel after model timeout](option2-model-timeout.png)

Earlier reference screenshots · [Chart](quantdinger-m1c-daily.png) · [Studies](quantdinger-m1c-studies.png) · [Report](quantdinger-m2-report.png) · [Targets](quantdinger-m2n-system.png) · [Alerts](quantdinger-m2n-alerts.png)

## 3. Cache comparison and review traceability

Each group made 20 reads of the same SQLite sample including the first cold read. P95 is the 19th sorted value. Peak is the increase over the `tracemalloc` baseline. Checks count only series head or document digest queries. There were 0 external connections and model calls. Hashes include run-specific identifiers. Compare the two settings within a run.

| Resource | L1 | Body loads | Checks | First ms | P95 ms | Peak bytes | Response SHA256 |
|---|---|---:|---:|---:|---:|---:|---|
| chart | off | 20 | 140 | 75.472 | 29.205 | 1431129 | `d60d85bc6bfacd3ab1c4bbd62fad066902fca975f86c923d576782dea9b43c4a` |
| chart | on | 1 | 140 | 78.232 | 17.993 | 1475249 | `d60d85bc6bfacd3ab1c4bbd62fad066902fca975f86c923d576782dea9b43c4a` |
| report | off | 20 | 60 | 313.732 | 8.125 | 3159697 | `25a08ed4669dff8ca34f252cd4d9aea1c7e7742b92db904b88303c2bdffc9914` |
| report | on | 1 | 60 | 307.409 | 5.444 | 3169022 | `25a08ed4669dff8ca34f252cd4d9aea1c7e7742b92db904b88303c2bdffc9914` |
| proposal | off | 20 | 60 | 34.657 | 34.657 | 982920 | `96f811ad4dc2a30f39262caee72505b235a36e9ef540da8842bb493e36695736` |
| proposal | on | 1 | 60 | 33.316 | 37.881 | 933272 | `96f811ad4dc2a30f39262caee72505b235a36e9ef540da8842bb493e36695736` |

Proposal body loads fell, while proposal P95 increased from 34.657 ms to 37.881 ms. Current grants, positions, close and inputs still require verification. The local sample does not establish uniform latency or memory gains. L1 stays off by default.

| Review | Evidence and cases |
|---|---|
| R01 | V04, V06, V07 · `test_unified_simulation_transactions.py` / `test_option2_isolation.py` |
| R02 | V02 · `test_evidence.py` / `test_providers.py` |
| R03 | V02, V04 · `test_cn_prompt.py` / `test_report.py` |
| R04 | V04, V05 · `test_research_confirmation.py` / `test_research_proposals.py` |
| R05 | V05, V06, V08 · `test_research_recovery.py` / `test_research_import.py` |
| R06 | V11, V12 · `test_external_admission.py` / `test_external_recovery.py` |
| R07 | V14, V15 · `test_cache_revision.py` / `test_option2_cache.py` |
| R08 | V16 · `test_option2_migration.py` / `option2_compat.py` |
| R09 | V01, V02 · `test_research_cold_start.py` / `test_plan_calendar_preparation.py` |
| R10 | V10 · `test_chart_history.py` / `test_chart_series.py` |
| R11 | V13–V17 · `test_cache_sqlite.py` / `test_option2_cache.py` / `test_option2_migration.py` / `option2-pilots.md` |

<a id="commands"></a>
## 4. Reproduction commands

Run PowerShell from the project root with development dependencies installed in `.venv`. Allow hard links inside temporary test directories. Install the locked frontend dependencies and pinned browser first. Review workspace status before each independent check.

### M5-02 · Contracts and frontend

```powershell
.\.venv\Scripts\python.exe -B scripts/generate_frontend_types.py
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$projections = Get-ChildItem tests/contract -Filter 'test_*projection.py' -File | Select-Object -ExpandProperty FullName
.\.venv\Scripts\python.exe -B scripts/generate_frontend_types.py --check
if ($LASTEXITCODE) { exit $LASTEXITCODE }
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -m "not live" -q --tb=short @projections tests/integration/test_openapi_snapshot.py
git diff --exit-code HEAD -- openapi.json openapi.runtime-status.json web/src/api/generated.ts web/src/api/generated-runtime-status.ts
Set-Location web
npm run type-check
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm run build:legacy-test
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm run build
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm test -- --run --reporter=dot
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm run test:e2e -- research-report.spec.ts condition-plan.spec.ts chart-series.spec.ts symbol-detail.spec.ts legacy-maintenance.spec.ts notification-targets.spec.ts accessibility.spec.ts research-import.spec.ts alerts.spec.ts index-close-display.spec.ts option2-isolation.spec.ts --output=../.tmp/m5-playwright-recheck
Set-Location ..
```

### M5-01 / M5-03 / M5-05 · Data, faults and integrated regression

Run the source and grant checks, recovery cases, measured subset and final integrated group in sequence. The final group deduplicates selectors. Migrations, backups and contract projections run separately. Exclude `live`.

```powershell
function Invoke-OptionTwoChecks([string[]]$Cases) {
    $base = ".pytest_cache/m5-run-" + [guid]::NewGuid().ToString("N")
    .\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short @Cases
    if ($LASTEXITCODE) { throw "Option 2 regression failed" }
}
Invoke-OptionTwoChecks -Cases @(
    "tests/unit/research/test_providers.py"
    "tests/unit/research/test_supplements.py"
    "tests/unit/test_option2_config.py"
    "tests/integration/test_research_market_access.py"
    "tests/integration/test_research_snapshots.py"
    "tests/integration/test_research_reports.py"
    "tests/integration/test_research_import.py"
    "tests/integration/test_cache_sqlite.py"
    "tests/integration/test_research_supplement_access.py"
    "tests/integration/test_index_permission_scope_migration.py"
    "tests/integration/test_index_permission_process_restart.py"
)
Invoke-OptionTwoChecks -Cases @(
    "tests/integration/test_runtime_recovery_storage.py"
    "tests/unit/test_request_recovery_admission.py"
    "tests/integration/test_production_sdk_call_boundary.py"
    "tests/unit/test_permission_reservation_ack.py"
)
Invoke-OptionTwoChecks -Cases @(
    "-s"
    "tests/unit/cache"
    "tests/integration/test_option2_cache.py"
    "tests/integration/test_option2_isolation.py"
    "tests/integration/test_s3_notification_kill_restart.py"
    "tests/integration/test_option2_profiles.py"
    "tests/integration/test_research_import.py"
    "tests/integration/test_research_proposals.py"
    "tests/integration/test_research_reports.py"
)
Invoke-OptionTwoChecks -Cases @(
    "tests/unit/cache"
    "tests/unit/test_option2_config.py"
    "tests/integration/test_cache_sqlite.py"
    "tests/integration/test_cache_revision.py"
    "tests/integration/test_cache_lifecycle.py"
    "tests/integration/test_cache_equivalence.py"
    "tests/integration/test_packaging.py"
    "tests/integration/test_runtime_lifecycle.py"
    "tests/integration/test_configured_ai_web.py"
    "tests/integration/test_research_storage.py"
    "tests/integration/test_research_market_access.py"
    "tests/integration/test_research_snapshots.py"
    "tests/integration/test_research_cold_start.py"
    "tests/integration/test_plan_calendar_preparation.py"
    "tests/integration/test_production_certification_gate.py"
    "tests/integration/test_research_recovery.py"
    "tests/integration/test_research_reports.py"
    "tests/integration/test_research_confirmation.py"
    "tests/integration/test_research_proposals.py"
    "tests/integration/test_research_position_revision.py"
    "tests/unit/research"
    "tests/integration/test_official_close_extraction_flow.py"
    "tests/integration/test_m10_buy_rehearsal.py"
    "tests/integration/test_research_import.py"
    "tests/integration/test_research_ordinary_flow.py"
    "tests/unit/test_indicators.py"
    "tests/unit/test_chart_history.py"
    "tests/integration/test_chart_series.py"
    "tests/unit/test_external_render.py"
    "tests/integration/test_external_delivery_storage.py"
    "tests/integration/test_external_scan.py"
    "tests/integration/test_external_admission.py"
    "tests/integration/test_external_recovery.py"
    "tests/unit/test_external_webhook.py"
    "tests/unit/test_external_bots.py"
    "tests/unit/test_external_email.py"
    "tests/integration/test_notification_targets.py"
    "tests/unit/test_config.py"
    "tests/unit/test_external_chat.py"
    "tests/integration/test_external_chat_delivery.py"
    "tests/integration/test_option2_cache.py"
    "tests/integration/test_option2_isolation.py"
    "tests/unit/test_official_close_extraction.py"
    "tests/integration/test_research_source_authority.py"
    "tests/integration/test_ai_provider_contract.py"
    "tests/integration/test_ai_browser_contract.py"
    "tests/integration/test_current_plan_api.py"
    "tests/integration/test_workbench_plan_selection.py"
    "tests/integration/test_unified_simulation_transactions.py"
    "tests/unit/test_source_tranches.py"
    "tests/unit/test_a1_execution_open_contract.py"
    "tests/integration/test_a1_execution_session_open.py"
    "tests/integration/test_a1_alternate_route_lifecycle.py"
    "tests/integration/test_filled_route_stop.py"
    "tests/unit/test_buy_lifecycle_contract.py"
    "tests/unit/test_plan_buy_suspension_enforcement.py"
    "tests/integration/test_research_supplement_access.py"
    "tests/integration/test_index_permission_scope_migration.py"
    "tests/integration/test_index_permission_process_restart.py"
    "tests/integration/test_runtime_recovery_storage.py"
    "tests/unit/test_request_recovery_admission.py"
    "tests/integration/test_production_sdk_call_boundary.py"
    "tests/unit/test_permission_reservation_ack.py"
    "tests/integration/test_s3_notification_kill_restart.py"
    "tests/integration/test_option2_profiles.py"
)
```

The concurrent read subset also passed 4 additional runs with 4 checks per run.

```powershell
1..4 | ForEach-Object {
    $base = ".pytest_cache/m5-run-" + [guid]::NewGuid().ToString("N")
    .\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short tests/integration/test_option2_cache.py::test_ten_parallel_cold_reads_share_one_load_and_recover_memory_fault tests/unit/cache/test_singleflight.py::test_join_completed_load_before_first_waiter_can_publish
    if ($LASTEXITCODE) { throw "Concurrent load regression failed" }
}
```

### M5-04 / M5-05 · Packaging and rollback

In a separate PowerShell session, set the 4 archive variables and check SHA256 using [section 4 of the operations guide](../operations/option2.md). In a fresh session without those variables, run the following after building production web assets. The migration test builds, installs and starts the current wheel in a temporary directory. `-I -S` disables user site and automatic path configuration. The probe explicitly adds the installation, environment dependencies and project root for tests.

```powershell
$base = ".tmp/m5-release-" + [guid]::NewGuid().ToString("N").Substring(0,10)
Write-Output $base
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q -s --tb=short tests/integration/test_option2_migration.py tests/integration/test_sqlite_backup.py
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$wheel = Get-ChildItem -Path $base -Recurse -Filter "trade_plan_monitor-*.whl" -File
if ($wheel.Count -ne 1) { throw "Expected one current wheel" }
Get-FileHash -Algorithm SHA256 -LiteralPath $wheel.FullName | Select-Object -ExpandProperty Hash
$install = Join-Path $wheel.DirectoryName "install"
$probe = @'
import sys, sysconfig
from pathlib import Path
from uuid import uuid4
sys.path[:0] = [sys.argv[1], sysconfig.get_path("purelib"), str(Path.cwd())]
import pytest, trade_plan_monitor
from trade_plan_monitor.research.providers import normalize
root = Path(trade_plan_monitor.__file__).resolve()
assert root.is_relative_to(Path(sys.argv[1]).resolve()), root
print(root)
raise SystemExit(pytest.main([
    "-q", "-m", "not live", "-p", "no:cacheprovider", "--tb=short",
    "--basetemp=.pytest_cache/m5-wheel-" + uuid4().hex,
    "tests/integration/test_research_import.py::test_production_composition_cold_start_to_draft",
    "tests/integration/test_option2_profiles.py",
    "tests/integration/test_research_supplement_access.py",
]))
'@
.\.venv\Scripts\python.exe -I -S -B -c $probe $install
```

### Limits and pending work

- Scope covers the checklist and adjacent regressions. The [M0 baseline](quantdinger-m0.md) records missing historical archives. Unexecuted repository tests are excluded from the pass counts.
- Starlette `TestClient` emitted a deprecation warning about `httpx`. The pinned versions still ran.
- Live market and supplement grants, model quality, provider receipts and recipient confirmation for seven channels, production performance and deployment are unverified. The user database was untouched.
