# QuantDinger option 2 · M2 AI stock research report verification

[简体中文](quantdinger-m2.zh-CN.md) · 2026-12-20 (UTC+8) · Branch `feat/quantdinger-m0-infrastructure` · Base `1abbc4a3d80f` · Implementation `2fd2928a2a47`

**M2-01 through M2-06 passed local acceptance for read-only reports.** Tests used Windows, Python 3.14.7, the pinned Chrome, temporary SQLite databases, synthetic quotes and simulated models. No user business database, live quote service, real model or message channel was accessed. Production switches remain off by default. No deployment was performed. Section 4 covers an additional historical buy suspension case.

## 1. Trying the report and its boundaries

1. Configure an available AI model in `config/app.yaml`, set `research.enabled` to `true` and restart the Web service. Enable `charts.enhanced_enabled` separately for historical daily charts.
2. Open AI stock research on `/plans`, enter a Shanghai or Shenzhen symbol and prepare its data. No existing plan is required. Preparation reads local data by default. Fetching missing data requires separate consent.
3. Select the model, inspect omissions and review the complete request. Only explicit consent and submission send data to the model and may incur a charge. `RECONFIRM_REQUIRED` requires another preview. `UNKNOWN` means the outcome after dispatch is uncertain. There is no automatic resend.
4. Choose a specific report in history, follow a citation to its evidence or locate the daily bar. History survives disabling research and restarting. Reports do not write plans, send notifications or execute trades. M3 proposal generation and M4 draft import remain pending.

![Synthetic report with evidence and historical prices](quantdinger-m2-report.png)

## 2. Results by task

| Task | Evidence |
| --- | --- |
| M2-01 | 46 passed. Covered DeepSeek and generic compatibility, truncation, empty results and transport failures. The frozen body matched mock dispatch byte for byte. Model, endpoint, parameters, prompt or clause changes altered the binding even with the same ID and revision 0. |
| M2-02 | 14 passed. Extraction took priority and claimed unsent work resumed. Model drift during lock waits, digest changes and corrections prevented dispatch. Interrupted dispatch entered `UNKNOWN`. Heartbeats could write independently during timeout. Receipt failure rolled the report back. |
| M2-03 | 42 passed. The Friday-close, Monday-collection case had 5/8 coverage and 20% freshness. `BUY/90` became `HOLD/35`. Original evidence IDs, quality and times were preserved. Invalid citations were dropped. Unsupported or mismatched price levels and short opening were rejected. |
| M2-04 | 20 passed. Preview made 0 inference calls, concurrent confirmations with one key dispatched once and stale input returned 409. Verified cursor pagination, restart, two same-symbol snapshots and their charts. Over 20 reads, body loads fell from 20 to 1 with 60 revision checks per group and 0 external requests. |
| M2-05 | 16 workspace unit tests passed. New symbols could prepare independently. Changing the model, digest or symbol cleared consent and late responses were discarded. Reload resumed by job ID. Disabling research paused polling and retained history access. Session state excludes request text and consent. |
| M2-06 | 4 browser report cases passed. Used 89 synthetic daily bars to check preview, explicit version selection, citations and level navigation. Mismatched series were blocked and disabling charts retained the report. Unsaved plan text stayed unchanged. Checked 360, 820 and 1440 px and axe. |

## 3. Data and failure checks

- **V01, V02, V05**　Production wiring on an empty temporary database made 0 SDK calls without fetch consent. After consent it requested only `trade_cal`, `daily` and `adj_factor`. `POST /api/v1/research/report-previews` stores the final request and `previewHash`. `POST /api/v1/research/reports` verifies `previewId`, the model and snapshot before enqueueing. The mock model received 1 request without holdings, cost or secrets. Raw and verified conclusions are distinct. The detail response reproduces `reportHash`.
- **V06, V07, V08, V12**　`GET /api/v1/research/capabilities` returns per-operation bindings. The `/api/v1/ai-runtime` contract is unchanged. Jobs share one extraction slot and revalidate at enqueue, recovery and dispatch. Model drift before dispatch produced `RECONFIRM_REQUIRED` and 0 sends. Simulated transport timeouts, shutdown, late responses and write failures verified heartbeat, receipts and read-only boundaries.
- **V10**　Browser fixture `001234.SZ` as of `2026-11-02` closed at 13.41 with volume 181600. Integration checks verified the preview, report and evidence links from the fixture. A separate SQLite run generated reports before and after a correction to the same symbol. Each reopened against its own `snapshotId` and `seriesHash` after restart. Evidence remained available with charts off.

### V14, V15 · 20 consecutive reads of the same report

| Memory cache | SQLite revision queries | Body loads | P95 (ms) | Python peak (bytes) | External requests |
| --- | ---: | ---: | ---: | ---: | ---: |
| Off | 60 | 20 | 8.727 | 3291036 | 0 |
| On | 60 | 1 | 5.388 | 3222787 | 0 |

Both groups produced response SHA-256 `7be4a6f5b6ea18c7fbd16daeb31bf6b25084babcdd3847ee30865b82ae059dbe` in this run. New report IDs and times vary, so compare within a run. SQLAlchemy events counted queries and `tracemalloc` recorded peak allocation. Memory failure allowed bypass. Revision failure returned 503. Timings and peaks describe this run only.

## 4. V17 · Read-only report batch

The batch covers M0, M1, M1C and M2 with the applicable portions of M5-02 through M5-04. Four backend groups passed 1106 tests. This was a targeted run.

| Check | Result |
| --- | --- |
| M2 focus | 122 passed, with 46, 14, 42 and 20 respectively for M2-01 through M2-04. |
| Related regressions | 813 passed across extraction, monitoring, simulation, evidence, cache, charts, configuration and recovery. |
| Compatibility v1 and production v2 | 138 passed. Generation check clean. Both specification languages match OpenAPI and TypeScript digests. |
| Official close | 33 passed. Readiness distinguishes 0 sockets before navigation from 1 after opening. A missing target bar yields an empty window with `DAILY_TARGET_BAR_MISSING`. Only legacy test expectations changed. |
| Frontend | Type checking, compatibility and production builds and 2110 unit tests in 114 files passed. Chrome passed 4/4 report cases, 23/23 other related cases and 12/13 readiness cases. Total 39/40 unique cases. |
| Disable and recover | Rechecked reads with research, charts or cache disabled independently. Repeated online backup, migration from `0031_official_close_revocation` to `0032_research` and compatible restarts. M2 adds no migration. |
| Isolated package | Built a wheel offline and loaded an isolated installation with `python -I -S`. No `app`, `flask` or `QuantDinger` dependency. Static assets loaded. Both upgrades reached `0032_research`. Coverage of 100%, 50% and 25% produced `BUY/90`, `HOLD/35` and `HOLD/35`. 236 passed. The 1 excluded production SDK fixture ran in the focused group. Overlapping package tests are counted separately. |

### Historical buy suspension compatibility

The `PBS real` case in `plan-readiness.spec.ts` requires the November assets pinned by `build/pbs/t12/a11/build.json`. Both `/api/v1/ai-runtime` calls returned 200. The old page rejected the pre-M2 `activation` field in `/api/v1/plan-versions` and left the source input disabled. The original result remains a failure.

In a temporary copy, built the current frontend using the same isolation approach with environment files disabled and `package-python-web-distribution` excluded. Generated a separate manifest of 77 files. Only two button locators changed in the copy, from “确认一次模拟卖出100股” to “已在交易软件卖出，同步 100 股”. Extraction, review, activation, breach, rebound, simulated sale and replacement passed in 38.5 seconds. The original bundle, manifest and case were preserved. This rerun is separate from 39/40.

### Remaining scope

M2N notifications, M3 proposals, M4 imports, migration `0033` and the combined M5 exercise remain for their respective stages. This record covers local read-only workflows. Real provider output quality and cost remain for a pilot.

## 5. Grouped rerun commands

Activate the project virtual environment in `trade-plan-monitor` with the existing dependencies and pinned browser. Native tests require local hard-link permissions. The last command includes the historical case and requires its isolated bundle.

```powershell
$base = ".pytest_cache/m2-os-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q -s --tb=short tests/unit/research/test_provider.py tests/integration/test_research_recovery.py tests/unit/research/test_report.py tests/integration/test_research_reports.py
$base = ".pytest_cache/m2-os-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short tests/unit/research/test_verified_history.py tests/unit/research/test_series_store.py tests/unit/research/test_supplements.py tests/unit/research/test_evidence.py tests/integration/test_research_storage.py tests/integration/test_research_market_access.py tests/integration/test_research_snapshots.py tests/integration/test_research_cold_start.py tests/integration/test_cache_revision.py tests/integration/test_option2_migration.py tests/integration/test_index_permission_process_restart.py tests/integration/test_lot_history_indexes.py tests/integration/test_native_fact_lookup_index.py tests/integration/test_plan_buy_suspension_storage.py tests/integration/test_source_coverage_migration.py tests/integration/test_sqlite_repositories.py tests/integration/test_plan_calendar_preparation.py tests/integration/test_production_certification_gate.py tests/integration/test_sqlite_backup.py tests/integration/test_runtime_lifecycle.py tests/integration/test_configured_ai_web.py tests/integration/test_packaging.py tests/unit/research/test_qd_port.py tests/unit/research/test_cn_prompt.py tests/unit/cache tests/unit/test_option2_config.py tests/integration/test_cache_lifecycle.py tests/integration/test_cache_sqlite.py tests/integration/test_cache_equivalence.py tests/integration/test_market_history.py tests/unit/test_indicators.py tests/unit/test_chart_history.py tests/integration/test_chart_series.py tests/integration/test_research_source_authority.py tests/integration/test_runtime_status_official_close.py tests/integration/test_unified_simulation_transactions.py tests/integration/test_official_close_extraction_flow.py tests/integration/test_workbench_plan_selection.py tests/integration/test_ai_provider_contract.py tests/integration/test_ai_browser_contract.py tests/integration/test_plan_extraction_diagnostics.py tests/unit/test_ai_output_truncation.py tests/unit/test_ai_provider_failure_diagnostics.py tests/unit/test_ai_timeout_diagnostics.py tests/unit/test_ai_timeout_budget.py tests/unit/test_config.py tests/unit/test_ai_plan_drafting.py
$base = ".pytest_cache/m2-os-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short tests/integration/test_openapi_snapshot.py tests/contract/test_a1_daily_route_projection.py tests/contract/test_a1_execution_open_projection.py tests/contract/test_buy_lifecycle_projection.py tests/contract/test_close_overview_api_projection.py tests/contract/test_confirmation_index_projection.py tests/contract/test_filled_route_stop_projection.py tests/contract/test_plan_buy_suspension_api_projection.py tests/contract/test_plan_calendar_projection.py tests/contract/test_plan_readiness_api_projection.py tests/contract/test_research_api_projection.py tests/contract/test_severe_risk_window_projection.py tests/contract/test_source_coverage_api_projection.py tests/contract/test_trade_monitoring_projection.py tests/contract/test_chart_api_projection.py tests/contract/test_report_api_projection.py tests/integration/test_market_linkage_api.py tests/integration/test_market_linkage_runtime.py tests/integration/test_backtest_service_contract.py
$base = ".pytest_cache/m2-os-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short tests/integration/test_plan_readiness_browser_fixture.py::test_official_wait_preflight_uses_actual_composition_and_original_completion tests/integration/test_plan_readiness_browser_fixture.py::test_missing_required_prior_official_input_never_becomes_future_wait tests/integration/test_close_qfq_window.py
python scripts/generate_frontend_types.py --check
ruff check --output-format concise src/trade_plan_monitor/ai/composition.py src/trade_plan_monitor/ai/models.py src/trade_plan_monitor/ai/openai_compatible.py src/trade_plan_monitor/ai/provider.py src/trade_plan_monitor/research/adapter.py src/trade_plan_monitor/research/cn_prompt.py src/trade_plan_monitor/research/job_store.py src/trade_plan_monitor/research/jobs.py src/trade_plan_monitor/state/research_repository.py src/trade_plan_monitor/web/ai_service.py src/trade_plan_monitor/web/lifespan.py src/trade_plan_monitor/web/routers/research.py tests/contract/test_chart_api_projection.py tests/integration/test_openapi_snapshot.py src/trade_plan_monitor/research/model_binding.py src/trade_plan_monitor/research/report.py src/trade_plan_monitor/research/report_store.py src/trade_plan_monitor/web/research_lifecycle.py tests/contract/test_report_api_projection.py tests/integration/research_report_fixture.py tests/integration/test_research_recovery.py tests/integration/test_research_reports.py tests/unit/research/test_provider.py tests/unit/research/test_report.py tests/integration/test_plan_readiness_browser_fixture.py
Set-Location web
npm run type-check
npm run build:legacy-test
npm run build
npm test -- --run --reporter=dot
npm run test:e2e -- research-report.spec.ts condition-plan.spec.ts plan-library-versions.spec.ts ai-diagnostic-contract.spec.ts chart-series.spec.ts symbol-detail.spec.ts index-close-display.spec.ts
npm run test:e2e -- plan-readiness.spec.ts
```
