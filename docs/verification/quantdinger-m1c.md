# QuantDinger option 2 · M1C enhanced chart and indicator verification

[简体中文](quantdinger-m1c.zh-CN.md) · 2026-12-20 (UTC+8) · Branch `feat/quantdinger-m0-infrastructure` · Base `3264adf8bc0c` · Implementation `3ffb7b5160a2`

**M1C-01 through M1C-06 passed.** Verified locally on Windows with Python 3.14.7 and the pinned Chrome using synthetic market data, temporary SQLite databases, a simulated SDK and browser API fixtures. No user business database operations, live market, model or delivery calls, deployment or production configuration changes.

## 1. Results by task

| Task | Primary evidence | Observed result |
|---|---|---|
| M1C-01 | `test_indicators.py` · `test_chart_history.py` | 20 passed. Daily studies share the research calculation with a fixed origin. Slicing after calculation gave identical overlapping points. Five-minute rows are filtered for `ta-v1` before limiting and checked for strict time order after conversion. One-minute data keeps raw prices and shares with gaps left open. |
| M1C-02 | `test_chart_series.py` · `test_chart_api_projection.py` | 18 API integration tests passed, plus contract checks on both profiles. Wrong-symbol and absent snapshots returned 404. Five-minute queries accepted 10000 bars including warm-up. At 10001 the response was 422 with `CHART_WINDOW_TOO_LARGE`. The existing `/bars` contract stays intact. |
| M1C-03 | `chartHistory.spec.ts` | 14 passed. Decimal strings convert to numbers at plot time. Obsolete requests are cancelled and late responses discarded. Successful chart GETs allow 16 MiB and 300000 JSON nodes, supporting 10000 rows. Other routes retain their limits. Capabilities time out to fallback after 3 seconds. |
| M1C-04 | `chartOptions.spec.ts` | 5 passed. Candles use `[open, close, low, high]`. Price, volume, MACD, RSI14 and ATR14 share a linked cursor and zoom across 5 grids. Warm-up and missing values stay empty. Price levels require a matching basis and events require exact timestamps. |
| M1C-05 | `chartPanel.spec.ts` | 11 passed. Toggling studies preserved dates. Symbol or interval changes cleared old ranges and markers. Checked keyboard operation, table pages of up to 50 rows, listener removal and chart disposal. |
| M1C-06 | `chart-series.spec.ts` · `symbol-detail.spec.ts` · `index-close-display.spec.ts` · `condition-plan.spec.ts` | 16 passed across 4 files. Both stock views covered enhanced and original chart paths, including no active plan, empty history, staleness, suspensions and warm-up. The production panel had no horizontal overflow at 360, 820 and 1440 px. The axe scan reported no violations. |

## 2. V10 values and viewport

`test_browser_fixture_matches_actual_chart_api` read five-minute data from temporary SQLite and matched the complete response against [chartSeries.json](../../web/tests/fixtures/chartSeries.json). In the compatibility browser, zooming from 7 to 4 bars preserved the final `003043.SZ` row at `2026-08-24T10:05:00+08:00`. Verified open, high, low and close of 10.24, 10.31, 10.21 and 10.26 yuan, 2246 shares and all 11 study values column by column. The table pads short fractions to two decimal places. Daily MACD uses `2 × (DIF − DEA)` and five-minute MACD uses `DIF − DEA`.

A separate set of 160 synthetic daily bars passed through backend verification and calculation. The production chart received that response. The last bar at `2026-09-11T15:00:00+08:00` closed at 14.41 yuan on 392800 shares. Both images use `daily-ta-v2` and `seriesHash` `fd8d5e914478a6a814af0a3d952192ad264ef4d4f13eb11d1bb1be17f8111d61`.

![Default 120-bar view with moving averages and volume](quantdinger-m1c-daily.png)

![Zoomed 60-bar view with Bollinger bands and all study panes](quantdinger-m1c-studies.png)

## 3. R11 batch checks and operating boundaries

- **V01, V08, V12, V17**　`charts.enhanced_enabled` defaults off. Set it to `true` and restart to read local Shanghai and Shenzhen charts at `/stocks/:symbol`. Reads still work with `research.enabled` off. Disabling enhanced charts or failing the capability check restores the original chart. Beijing retains the original chart. Viewing, switching symbols, zooming and cancelling preparation triggered no fetch jobs, inference or delivery. Only confirmed preparation with research enabled sent one `POST /api/v1/research/snapshots` with `allowFetch=true` and an idempotency key. The empty-database production composition used a mock SDK and made 0 SDK calls on reread.
- **V10, V14**　`GET /api/v1/symbols/{symbol}/chart-series` accepts `snapshotId` only for same-symbol daily queries. A factor correction blocks the current view pending verification. The rebuild reflects the change. After disabling research and reopening the app, historical rows and studies remained identical. Minute data lacks authoritative revisions and bypasses L1. M2-06 binds historical report charts and evidence navigation in `/plans`.
- **V15, V16**　Simulated L1 read failure preserved the response. Failed SQLite revision checks returned 503 without obsolete data. No migration was added. Two upgrades on a temporary database after isolated installation both ended at `0032_research`. Combined M5 acceptance remains pending.

### V15 · 20 consecutive reads of one daily series

| `cache.enabled` | SQLite revision reads | Series loads | Study calculations | P95 (ms) | Peak (bytes) | External requests |
|---|---:|---:|---:|---:|---:|---:|
| `false` | 140 | 20 | 20 | 40.054 | 1703289 | 0 |
| `true` | 140 | 1 | 1 | 21.139 | 1547330 | 0 |

Both groups in `test_chart_cache_measurement_and_authority` returned the same SHA-256 digest `d60d85bc6bfacd3ab1c4bbd62fad066902fca975f86c923d576782dea9b43c4a`. Revision reads are counted separately from body loads. P95 is the 19th sorted observation and `tracemalloc` recorded the peak. These timings and allocations come from one local run and vary by environment.

## 4. Regression results and reproduction

- 722 grouped backend tests passed, comprising 38 focused tests, 548 market, research and related regressions and 136 contract, linkage and related regressions. Ruff passed on 13 changed Python files. Both OpenAPI profiles matched generated types. Reused the [M1 verification](quantdinger-m1.md) isolated installation approach, building and installing a wheel offline and checking bundled web assets, migrations, cache and research samples in isolation. A separate 129 research and chart tests passed with overlap across groups.
- Type checks and both compatibility and production builds passed. Vitest passed 2094 tests in 113 files including 30 chart tests. Playwright passed 16 tests. Backend coverage is scoped to the groups below. Live tests and the full suite requiring private historical archives were excluded.

Activate the project environment in `trade-plan-monitor/` and use a test directory that supports temporary hard links. The commands rerun the groups above with the pinned browser.

```powershell
$base = ".pytest_cache/m1c-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q -s --tb=short tests/unit/test_indicators.py tests/unit/test_chart_history.py tests/integration/test_chart_series.py

$base = ".pytest_cache/m1c-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short tests/unit/research/test_verified_history.py tests/unit/research/test_series_store.py tests/unit/research/test_supplements.py tests/unit/research/test_evidence.py tests/integration/test_research_storage.py tests/integration/test_research_market_access.py tests/integration/test_research_snapshots.py tests/integration/test_research_cold_start.py tests/integration/test_cache_revision.py tests/integration/test_option2_migration.py tests/integration/test_index_permission_process_restart.py tests/integration/test_lot_history_indexes.py tests/integration/test_native_fact_lookup_index.py tests/integration/test_plan_buy_suspension_storage.py tests/integration/test_source_coverage_migration.py tests/integration/test_sqlite_repositories.py tests/integration/test_plan_calendar_preparation.py tests/integration/test_production_certification_gate.py tests/integration/test_sqlite_backup.py tests/integration/test_runtime_lifecycle.py tests/integration/test_configured_ai_web.py tests/integration/test_packaging.py tests/unit/research/test_qd_port.py tests/unit/research/test_cn_prompt.py tests/unit/cache tests/unit/test_option2_config.py tests/integration/test_cache_lifecycle.py tests/integration/test_cache_sqlite.py tests/integration/test_cache_equivalence.py tests/integration/test_market_history.py

$base = ".pytest_cache/m1c-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short tests/integration/test_openapi_snapshot.py tests/contract/test_a1_daily_route_projection.py tests/contract/test_a1_execution_open_projection.py tests/contract/test_buy_lifecycle_projection.py tests/contract/test_close_overview_api_projection.py tests/contract/test_confirmation_index_projection.py tests/contract/test_filled_route_stop_projection.py tests/contract/test_plan_buy_suspension_api_projection.py tests/contract/test_plan_calendar_projection.py tests/contract/test_plan_readiness_api_projection.py tests/contract/test_research_api_projection.py tests/contract/test_severe_risk_window_projection.py tests/contract/test_source_coverage_api_projection.py tests/contract/test_trade_monitoring_projection.py tests/contract/test_chart_api_projection.py tests/integration/test_market_linkage_api.py tests/integration/test_market_linkage_runtime.py tests/integration/test_backtest_service_contract.py
python scripts/generate_frontend_types.py --check
ruff check --output-format concise src/trade_plan_monitor/research/jobs.py src/trade_plan_monitor/state/repositories.py src/trade_plan_monitor/web/lifespan.py src/trade_plan_monitor/web/monitor_composition.py src/trade_plan_monitor/web/routers/symbols.py tests/contract/test_research_api_projection.py tests/integration/test_openapi_snapshot.py src/trade_plan_monitor/market_data/chart_history.py src/trade_plan_monitor/market_data/series_indicators.py src/trade_plan_monitor/web/chart_service.py tests/contract/test_chart_api_projection.py tests/integration/test_chart_series.py tests/unit/test_chart_history.py
Set-Location web
npm run type-check
npm run build:legacy-test
npm run build
npm test -- --run --reporter=dot
npm run test:e2e -- chart-series.spec.ts symbol-detail.spec.ts index-close-display.spec.ts condition-plan.spec.ts
```
