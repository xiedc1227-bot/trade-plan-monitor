# QuantDinger option 2 · M1 data preparation and evidence snapshot verification

[简体中文](quantdinger-m1.zh-CN.md) · 2026-12-20 (UTC+8) · Branch `feat/quantdinger-m0-infrastructure` · Base `2bd422d7` · Implementation `af61fc401bc5` · Regression fixes `6642ff823160`

**M1-01 through M1-06 passed.** Ran 106 focused tests and 790 related regressions on Windows with Python 3.14.7. Used synthetic symbols, a simulated SDK, temporary SQLite databases and backup copies. No live market, model or messaging requests or operations on the user’s business database.

## 1. Results by task

| Task | Test files | Observed result |
|---|---|---|
| M1-01 | `test_research_storage.py` · `test_option2_migration.py` | 5 passed. Upgraded a verified `0031_official_close_revocation` backup copy to `0032_research` with 5 new tables. Repeated startup at both entry points preserved counts and digests of plans, the simulation ledger, alerts and subsequent drafts, fills, receipts and provenance. |
| M1-02 | `test_verified_history.py` · `test_research_market_access.py` | 24 passed. Covered both exchanges, holidays, suspensions, unpublished closes and missing factors. Without a `_pipeline`, the active `TushareRequestController` still admits preparation at `RequestPriority.BACKGROUND`. Permission denial, revocation and shutdown block access or publication. |
| M1-03 | `test_series_store.py` · `test_cache_revision.py` | 9 passed. Middle-bar, factor, calendar and suspension corrections mark the head dirty in the same transaction. Rollback preserves the head. Revision and hash checks reject late rebuilds, and L1 invalidation follows commit. Restart recovers the series and pinned reads retain original values. |
| M1-04 | `test_supplements.py` | 41 passed. Imported the `research-supplement-v1` fixture with diagnostics for release timing, period, unit, relevance and duplicates. Unknowns stay empty. Exchange conflicts and credential-bearing sources are rejected. |
| M1-05 | `test_evidence.py` | 11 passed. Separated `as_of` from `retrieved_at`. Deduplicated prior 20/60-day extremes exclude the anchor. Friday close collected on Monday yielded 5/8, 20% and `HOLD/35`. Undated and future evidence adds no score. |
| M1-06 | `test_research_snapshots.py` · `test_research_cold_start.py` | 16 passed. An empty database without a plan produced 0, 3 and 0 simulated SDK calls. Covered idempotent replay, 409, restart, `UNKNOWN`, write failures, date changes, correction races and historical reads. Separately verified the original calendar sequence `PROVIDER` → `CACHE`. |

## 2. Evidence and limits

- **V01 / R09**　`research.enabled` defaults off. With it enabled, prepared `001234.SZ` through `POST /api/v1/research/snapshots` in the production composition without an active plan. A local-only request yielded `RESEARCH_HISTORY_MISSING`. Explicit `allowFetch=true` first invoked `trade_cal`, `daily` and `adj_factor` in order with close `2026-09-07T15:00:00+08:00`. Repeating authorized preparation reused `seriesHash` with a new `snapshotId`. Denied daily permission returned `DAILY_BARS_BLOCKED_PERMISSION` with zero calls.
- **V02 / R02**　The [Friday fixture](../../tests/fixtures/research/friday_close.json) closed at `2026-11-06T15:00:00+08:00` and was collected at `2026-11-09T09:00:00+08:00`. Evidence IDs matched Friday. Coverage was 62.5% and freshness 20%. Local quality rules produced `HOLD/35` for a synthetic input. Indicators without warm-up stay empty.
- **V05 / V10 / V14 / R07**　A middle-date factor correction incremented `sourceRevision` by 1 on local rebuild and changed `seriesHash` and MA20 while preserving the original document and digest. A corrected anchor without independent proof blocked publication until an authorized refresh. Another correction after calculation or a date change while waiting for the write lock produced `RESEARCH_SOURCE_CHANGED` with no stale snapshot.
- **V16 / R08**　Verified an online backup and upgraded its copy. Added a simulated fill of 100 shares, taking inventory to 200, plus 1 draft, 1 in-app receipt and 1 import link. With features disabled, launched each compatible plan and monitor entry twice. Replaying the trade duplicated neither fills nor deliveries. Existing evidence prevented a destructive downgrade. The original remained at `0031_official_close_revocation`.
- **M1 scope**　Request a calendar spanning 800 days and at most 500 completed sessions. No new permissions for `stock_basic` or `suspend_d`. Names and boards use verifiable supplements and remain explicit gaps when absent. Only existing full-session suspension proof is accepted. Unexplained missing bars block preparation. Enhanced charts, model reports, external delivery and `0033_external_delivery` remain in their respective stages.
- **F10 follow-up**　For gaps between verified bars, a user-authorized fetch can now query `suspend_d` through the `DAILY_BARS` controller without an active plan. Only verified full-session records count. Partial sessions, contradictory evidence and a missing final close still block publication. With `allowFetch=false` there is no provider request. Provider permission must be available.

## 3. API, regression and reproduction

The [dual-profile contract](../specifications/monitoring/SPEC-unified-plan.md) adds three paths and eight schemas. Submission requires `Idempotency-Key` and returns a 202 receipt. Use `GET /api/v1/research/jobs/{jobId}` to retrieve `resultId`, then read locally via `GET /api/v1/research/snapshots/{snapshotId}`. Interrupted work can resume before dispatch. Interrupted dispatch is never automatically repeated. Queue recovery errors do not prevent monitor startup.

| Verification group | Passed |
|---|---:|
| Focused M1 | 106 |
| Migrations, backups, calendar, certification, runtime, configuration, cache and M0 research | 427 |
| OpenAPI and historical contract projections | 111 |
| Frontend contract, monitor loop and runtime status | 24 |
| Market linkage API, runtime and backtest contracts | 23 |
| Packaging and SDK admission boundaries | 205 |
| **Python groups above** | **896** |
| Vitest / Playwright | 2064 / 2 |
| Separate wheel rerun, counted independently | 119 |

Reproduced duplicate field removal and late test activation on `2bd422d7`. `6642ff823160` retains the field assertions and delegates removal to the shared projection once. The linkage fixture activates at 10:00 and evaluates at 16:00, asserting versions 5 through 10 per the existing editor contract. Trading logic is unchanged. All historical OpenAPI and TypeScript digests remain intact.

Run these PowerShell commands in `trade-plan-monitor/` with the virtual environment active. Certification fixtures require temporary hard-link support. Ruff, both generation checks, type checking and both builds passed. The wheel rerun built offline from a source copy and installed in isolation. `python -I -S` loaded the installed package and its dependencies, verified web assets, upgraded twice to `0032_research` and ran `tests/unit/research` without upstream sources.

```powershell
$base = ".pytest_cache/m1-os-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short tests/unit/research/test_verified_history.py tests/unit/research/test_series_store.py tests/unit/research/test_supplements.py tests/unit/research/test_evidence.py tests/integration/test_research_storage.py tests/integration/test_research_market_access.py tests/integration/test_research_snapshots.py tests/integration/test_research_cold_start.py tests/integration/test_cache_revision.py tests/integration/test_option2_migration.py
$base = ".pytest_cache/m1-regression-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short tests/integration/test_index_permission_process_restart.py tests/integration/test_lot_history_indexes.py tests/integration/test_native_fact_lookup_index.py tests/integration/test_plan_buy_suspension_storage.py tests/integration/test_source_coverage_migration.py tests/integration/test_sqlite_repositories.py tests/integration/test_plan_calendar_preparation.py tests/integration/test_production_certification_gate.py tests/integration/test_sqlite_backup.py tests/integration/test_runtime_lifecycle.py tests/integration/test_configured_ai_web.py tests/integration/test_packaging.py tests/unit/research/test_qd_port.py tests/unit/research/test_cn_prompt.py tests/unit/cache tests/unit/test_option2_config.py tests/integration/test_cache_lifecycle.py tests/integration/test_cache_sqlite.py tests/integration/test_cache_equivalence.py
$projections = Get-ChildItem tests/contract -Filter "test_*projection*.py" -File | Select-Object -ExpandProperty FullName
python -B -m pytest -p no:cacheprovider -q --tb=short tests/integration/test_openapi_snapshot.py @projections
python -B -m pytest -p no:cacheprovider -q --tb=short tests/integration/test_frontend_contract_promotion.py tests/integration/test_monitor_loop_contract.py tests/integration/test_runtime_status_routes.py
python -B -m pytest -p no:cacheprovider -q --tb=short tests/integration/test_market_linkage_api.py tests/integration/test_market_linkage_runtime.py tests/integration/test_backtest_service_contract.py
$base = ".pytest_cache/m1-sdk-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short tests/unit/test_package.py tests/unit/test_sdk_call_boundary.py tests/unit/test_current_day_business_sdk_boundary.py tests/unit/test_calendar_history_permission_sdk_boundary.py tests/integration/test_production_sdk_call_boundary.py
python -B scripts/generate_frontend_types.py --check
$changed = git diff --name-only 2bd422d7 6642ff823160 -- "*.py"
ruff check @changed
git diff --check 2bd422d7 6642ff823160
Set-Location web
npm run type-check
npm run build:legacy-test
npm run build
npm test -- --run --reporter=dot
npm run test:e2e -- condition-plan.spec.ts
```

These are scoped regressions. Existing Starlette test client deprecation, SQLite expression-index reflection and isolated anyio assertion-rewrite warnings remain. The full legacy suite requiring private historical records was outside this run. See [M0 verification](quantdinger-m0.md) for background.
