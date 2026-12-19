# QuantDinger option 2 · M0 infrastructure verification

[简体中文](quantdinger-m0.zh-CN.md) · 2026-12-20 (UTC+8) · Branch `feat/quantdinger-m0-infrastructure` · Code `1c9124af586d` · Base `21fbc2d8`

**M0-01 through M0-09 passed with all 140 new tests green.** Tested on Windows with Python 3.14.7, synthetic data, a fake SDK and temporary SQLite databases. No live data, model or messaging requests. Caching defaults off. Existing monitoring caches remain in place. No production migration was added.

## 1. Results by task

| Task | Evidence |
|---|---|
| M0-01 | Checked 10 source digests at `b7592383` and a byte-identical license. Fixtures contain no accounts or real quotes. |
| M0-02 | Ported 9 modules with `prompt.py` for structure only. All 52 tests passed in isolation. Coverage of 100%, 50%, 25% produced `BUY/90`, `HOLD/35`, `HOLD/35` respectively. Invalid references, fallback prices and short-opening instructions were excluded. |
| M0-03 | 44 configuration tests passed. Legacy settings load with new features off. Proposals alone remain inactive. Destination aliases resolve only local references. |
| M0-04 | Python 3.14.7 with `cachetools==6.2.4` passed 9 identity and policy tests. Configuration tests also enforce strictly positive integer capacity and TTL. |
| M0-05 | 9 memory tests passed. A, B, A, C evicts B at capacity 2. Verified deadlines at 900 and 86400 seconds, rejection of future timestamps, defensive copies and independent clearing. |
| M0-06 | 12 concurrency tests passed. 10 same-key cold reads loaded once. Covered cancellation, immediate retries, revision isolation, late results and cache write failures. |
| M0-07 | 7 SQLite tests passed for middle-row and factor corrections, rollback, competing rebuilds and pinned history. Restarted at second 899. News expired 1 second later with history readable and zero external calls. |
| M0-08 | 6 lifecycle tests passed. App instances are isolated, use startup settings and drain tasks on shutdown. L1 faults preserve SQLite access. Metrics exclude raw keys and content. |
| M0-09 | 1 comparison test passed. Payload loads fell from 20 to 1 over 20 reads. Both modes verified revisions 40 times with zero external requests and matching hashes. |

## 2. V13–V15 · Read comparison

The same temporary database supplied 200 daily bars totaling 47625 bytes. P95 is the 19th fastest of 20 reads. Peak is incremental memory traced by `tracemalloc`. Call counts and output equivalence determine acceptance. Timings and memory describe one run.

| L1 | Payload loads | Revision checks | External calls | Cold ms | P95 ms | Peak bytes |
|---|---:|---:|---:|---:|---:|---:|
| Off | 20 | 40 | 0 | 0.6981 | 0.4172 | 118723 |
| On | 1 | 40 | 0 | 0.5918 | 0.2405 | 63090 |

Both outputs have SHA-256 `8c740f55ef03beef60427e4ae1e7f97efa4c08e521abc2117282cfa8633d9455`. The temporary database uses the actual market repository with test-only revision and immutable series tables. M1 connects real writer and publication transactions. Repeat through application APIs in M5.

## 3. V01, V08, V12, V17 · Applicable M0 checks

- **Packaging.** Built the wheel offline and installed into an isolated directory. Ran `python -I -S` with only the install and local dependency directories added. Confirmed `app`, `flask` and `QuantDinger` were unavailable. Verified license, provenance, cache reads, web assets and 52 research tests.
- **Rollback.** Stop new reads and drain tasks on shutdown. Restart with `cache.enabled=false` to bypass L1 and coalescing. Verified simulated holdings, alert deduplication, online SQLite backup and restore. API snapshots, packaging, runtime lifecycle, AI configuration and backup passed 93 tests. Future V16 migrations are outside this batch.
- **Workspace.** Both OpenAPI checks, type checking, both builds, 2064 frontend unit tests and 2 browser tests passed. Browser cases used an offline service to exercise the existing plan and alert entry points.
- **Existing baselines.** 113 indicator, notification and extraction tests passed. In the sandbox 51 of 52 cache-related tests passed with an initial Shenzhen calendar 503. Sandbox runs also reported permission errors at `os.link`. Rerunning with a separate test directory and temporary hard links allowed passed all 52 cases and all 96 provider contract, calendar and production certification cases. The groups overlap. Calendar fetching was unchanged. M1-06 must still verify research fetching separately.
- **Broader regression limit.** The development run of `tests/unit` recorded 7461 passes, 359 failures and 1 skip. The 18 hard-link failures passed on retest. Another 341 failed reading missing `02-20260928-092555.txt` or `user-confirmation.json` under `data/verification/2026-10-17-predecessor-continuity/`. No historical confirmations were fabricated. Full unit coverage remains unverified.

## 4. Reproduction commands

Use the project virtual environment at the repository root. Report groups separately without adding overlapping tests.

```powershell
.\.venv\Scripts\Activate.ps1
python -B -m pytest -p no:cacheprovider -q -s tests/unit/cache tests/unit/test_option2_config.py tests/unit/research tests/integration/test_cache_sqlite.py tests/integration/test_cache_revision.py tests/integration/test_cache_lifecycle.py tests/integration/test_cache_equivalence.py
python -B -m pytest -p no:cacheprovider -q tests/integration/test_openapi_snapshot.py tests/integration/test_packaging.py tests/integration/test_runtime_lifecycle.py tests/integration/test_configured_ai_web.py tests/integration/test_sqlite_backup.py
python -B -m pytest -p no:cacheprovider -q tests/unit/test_indicators.py tests/unit/test_notification_configuration_authority.py tests/unit/test_notification_outbox.py tests/unit/test_official_close_extraction.py
$base = ".pytest_cache/m0-" + [Guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider --basetemp=$base -q tests/integration/test_market_index_snapshots.py tests/unit/test_tushare_market_index.py tests/integration/test_plan_calendar_preparation.py tests/integration/test_loop_daily_basis_sync.py::test_sync_backfills_factors_without_refetching_cached_prices
$base = ".pytest_cache/m0-" + [Guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider --basetemp=$base -q tests/unit/test_provider_contract.py tests/integration/test_plan_calendar_preparation.py tests/integration/test_production_certification_gate.py
python scripts/generate_frontend_types.py --check
Set-Location web
npm run type-check
npm test -- --run
npm run build:legacy-test
npm run build
npm run test:e2e -- condition-plan.spec.ts
```
