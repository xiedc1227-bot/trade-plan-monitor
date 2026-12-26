# QuantDinger option 2 · M3 trading plan proposal verification

[简体中文](quantdinger-m3.zh-CN.md) · 2026-12-20 (UTC+8) · Branch `feat/quantdinger-m0-infrastructure` · Base `cae41e68774f` · Implementation `30ed5df82fb2`

**M3-01 through M3-06 passed local verification.** The first release exposes only severe exits and observation alerts. Ordinary trades were tested in isolation. Tests used temporary SQLite, synthetic market data and mock models. No live models, market feeds, messaging services or user business databases were accessed. No deployment was performed. Proposals default off.

## 1. Workflow and scope

See the [dual-version API reference](../specifications/monitoring/SPEC-unified-plan.md) and [configuration example](../../config/app.example.yaml). This phase delivers the backend and generated types. Workbench selection, extraction review and saving an inactive draft belong to M4.

1. In an environment with a configured model, enable both `research.enabled` and `research.proposal_enabled` and restart to create proposals. Keep `research.ordinary_rules_enabled=false`. Extraction requires `ai.prompt_version=plan-extract-v14`, `ai.accept_ai_clause_treatments=true` and an available model.
2. Get the `PLAN_PROPOSAL` binding from `GET /api/v1/research/capabilities`. Submit the report version and current ledger values from `GET /api/v1/simulation-position-inventory` to `POST /api/v1/research/plan-inputs`. The server uses the same ledger and activation reads in one SQLite transaction. `asOfTradeDate` supplies calendar and sellability context only.
3. Check evidence, purpose and rounding for each level. Send complete retained and excluded sets to `POST /api/v1/research/plan-inputs/{inputId}/confirm`. Preparation and confirmation make no model request. Reselect from the current input only. Review `requestBody` and use the new `inputId`, `inputHash`, `previewHash` and binding to submit `POST /api/v1/research/proposals`. This may incur model charges. Each mutation requires `Idempotency-Key`.
4. Poll `GET /api/v1/research/jobs/{jobId}` and use `resultId` to read `GET /api/v1/research/proposals/{proposalId}`. `RECONFIRM_REQUIRED` needs new confirmation. `UNKNOWN` never retries automatically. Submit the `EXTRACT_PLAN` binding and `proposalHash` to `POST /api/v1/research/proposals/{proposalId}/prepare-import`. The result contains only `importId`, the A-only `sourceText` and `sourceHash` over its original UTF-8 bytes. This does not extract, save, activate, alter holdings or send alerts.
5. Stop new submissions, reconcile outstanding requests, disable `research.proposal_enabled` and restart safely. Retain research tables, reports and proposal history. The existing `0033_external_delivery` database needs no new migration.

## 2. Verification by task

| Task | Result |
| --- | --- |
| M3-01 | 28 passed. Real SQLite reads matched the inventory and activation APIs. Registered zero was preserved. Manual input did not register holdings or invent sellable quantities. Stale revisions, excessive quantities and `UNSUPPORTED` were blocked. |
| M3-02 | 19 passed. The installed wheel loaded `cn-daily-plan-v1`. Checked 20 and 60 prior sessions on one basis, independent supporting evidence and sub-fen rounding deltas. Quality downgrades retained reminders only and zero holdings excluded exits. |
| M3-03 | 42 passed. `proposal-choices-v1` allowed a confirmed subset or abstention. Forged levels, duplicate references, unauthorized actions, wrong share counts and orders in notes were rejected. Cost and excluded items stayed out of requests. |
| M3-04 | 19 passed. A matched `5.2` exactly. `close_plan_proof` and offline v14 extraction verified 4 quantities, 3 prices and 1.5 times the prior 5-session average. Equality never triggered a price rule. B used at most 5 lines including its title. Empty choices blocked transfer. |
| M3-05 | 62 integration cases passed. Concurrent confirmation produced 1 child and duplicate submission dispatched once. Neither 409 nor 422 initiated a dispatch. Checked cache hits, model drift, unknown outcomes, ledger and activation changes. Exceeding the full v14 prompt budget by 1 character blocked transfer. Only A was prepared. |
| M3-06 | 30 passed. Checked empty, half and full tactical positions, a complete first simulated fill, opening caps, risk priority and post-exit buy blocking. Ordinary rules are tested in isolation with no production entry point. The standard v14 round trip with both opening caps remains in M4-06. |

## 3. Implementation decisions and results

- **V02, V04, V07**　The [versioned template](../../src/trade_plan_monitor/research/templates/cn-daily-plan-v1.txt) fixes supporting evidence thresholds. A same-direction moving average or Bollinger band must be within 1% of the structural level. Alternatively, the level must be 0.5, 1 or 2 ATR14 from the close within a tolerance of 0.1 ATR14. These candidate filters have no live performance evaluation. Only a structured report excerpt, necessary quantities and retained candidates reach the model. `researchNote` accepts preset qualitative phrases or an empty string to prevent prices, quantities or instructions embedded in Chinese words.
- **V03**　Used the synthetic `5.2` fixture. Equality at `1125`, `1230` or `1588` fen never triggered. At `1589` fen and a 5-session mean of `1000`, volume `1499` did not trigger and `1500` did. The draft from mock extraction was used only for in-memory condition checks.
- **V05, V06, V08**　A new input for the same symbol supersedes its predecessor. Checked selling and buying back the same quantity, activation followed by deactivation, corrupt report reads, market revisions, model changes, reselection and late completion. The mock checked the exact outgoing bytes. With provider ID and revision 0 unchanged, a model change on restart sent 0 old requests. Import was blocked for v12, disabled clauses, disabled proposals and insufficient extraction budget.
- **V09**　With an 1800-share cap and 600 core shares, an empty tactical position allows two 600-share entries. The second requires a full first simulated fill. A half position permits up to 600 more shares and a reduction. A full position permits only reduction or protection. The current [`check_daily_entry_routes`](../../src/trade_plan_monitor/domain/unified_plan_models.py) supports `execution_open_max_fen` only on a specific first A1 path. M4-06 must cover the second entry and verify the full standard v14 extraction, save and execution path. Even manually enabling the ordinary rule setting cannot produce ordinary trades from the current proposal API.

### Regression scope

| Scope | Passed |
| --- | ---: |
| M3 focused suite with 138 unit and 62 integration cases | 200 |
| Research, models, close extraction, migration and simulated trading | 175 |
| Research foundations, cache, charts, notifications, trading lifecycle and packaging | 544 |
| 103 dual-version projections and 16 OpenAPI snapshot checks | 119 |
| Frontend unit tests in 115 files | 2,130 |
| Browser regressions for existing reports, workbench, charts, notifications and accessibility | 28 |

The isolated wheel passed the same 200 focused checks, counted once. Built a temporary copy with `pip wheel --no-deps --no-index --no-build-isolation`, installed into a clean directory and ran `python -I -S` with installed package, tests and dependencies only. No dependency on `app`, `flask`, `QuantDinger` or the repository README. Template SHA-256 is `9f541aa47ccc2019d873b5dc1562b44b8c00a555cb2313372b2ae69f56571789`. Type checks, v1 and v2 builds and Ruff checks passed. The environment reported `StarletteDeprecationWarning` and the isolated package also reported `PytestAssertRewriteWarning`. Neither affected assertions.

## 4. Rerun commands

Activate the project Python environment at the `trade-plan-monitor` root with dependencies and the project browser installed. Certification and replay tests need hard links in their temporary directories. The initial sandbox restricted this operation. Both regression groups were rerun in full in isolated directories with hard-link support.

```powershell
New-Item -ItemType Directory -Force .pytest_cache | Out-Null
$base = ".pytest_cache/m3-run-" + [guid]::NewGuid().ToString("N")
$cases = @(
    "tests/unit/research/test_plan_inputs.py"
    "tests/unit/research/test_candidates.py"
    "tests/unit/research/test_proposal.py"
    "tests/unit/research/test_render.py"
    "tests/unit/research/test_ordinary_rules.py"
    "tests/integration/test_research_confirmation.py"
    "tests/integration/test_research_proposals.py"
    "tests/integration/test_research_position_revision.py"
)
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short @cases

$base = ".pytest_cache/m3-run-" + [guid]::NewGuid().ToString("N")
$cases = @(
    "tests/integration/test_research_recovery.py"
    "tests/integration/test_research_reports.py"
    "tests/integration/test_configured_ai_web.py"
    "tests/integration/test_official_close_extraction_flow.py"
    "tests/unit/test_official_close_extraction.py"
    "tests/integration/test_m10_buy_rehearsal.py"
    "tests/integration/test_research_storage.py"
    "tests/integration/test_research_snapshots.py"
    "tests/integration/test_research_cold_start.py"
    "tests/integration/test_research_source_authority.py"
    "tests/integration/test_research_market_access.py"
    "tests/integration/test_option2_migration.py"
    "tests/integration/test_cache_equivalence.py"
    "tests/integration/test_ai_provider_contract.py"
    "tests/integration/test_ai_browser_contract.py"
    "tests/integration/test_cache_revision.py"
)
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short @cases

$base = ".pytest_cache/m3-run-" + [guid]::NewGuid().ToString("N")
$cases = @(
    "tests/unit/research/test_cn_prompt.py"
    "tests/unit/research/test_evidence.py"
    "tests/unit/research/test_provider.py"
    "tests/unit/research/test_qd_port.py"
    "tests/unit/research/test_report.py"
    "tests/unit/research/test_series_store.py"
    "tests/unit/research/test_supplements.py"
    "tests/unit/research/test_verified_history.py"
    "tests/unit/test_option2_config.py"
    "tests/unit/test_config.py"
    "tests/integration/test_packaging.py"
    "tests/integration/test_runtime_lifecycle.py"
    "tests/integration/test_cache_lifecycle.py"
    "tests/integration/test_cache_sqlite.py"
    "tests/integration/test_chart_series.py"
    "tests/integration/test_workbench_plan_selection.py"
    "tests/integration/test_unified_simulation_transactions.py"
    "tests/integration/test_notification_targets.py"
    "tests/integration/test_external_admission.py"
    "tests/integration/test_external_recovery.py"
    "tests/integration/test_external_scan.py"
    "tests/unit/test_source_tranches.py"
    "tests/unit/test_a1_execution_open_contract.py"
    "tests/integration/test_a1_execution_session_open.py"
    "tests/integration/test_a1_alternate_route_lifecycle.py"
    "tests/integration/test_filled_route_stop.py"
    "tests/unit/test_buy_lifecycle_contract.py"
    "tests/unit/test_plan_buy_suspension_enforcement.py"
)
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short @cases

$projections = Get-ChildItem tests/contract -Filter 'test_*projection.py' -File | Select-Object -ExpandProperty FullName
python -B -m pytest -p no:cacheprovider -m "not live" -q @projections
python -B -m pytest -p no:cacheprovider -m "not live" -q tests/integration/test_openapi_snapshot.py
python scripts/generate_frontend_types.py --check
Set-Location web
npm run type-check
npm run build:legacy-test
npm run build
npm test -- --run --reporter=dot
npm run test:e2e -- research-report.spec.ts condition-plan.spec.ts chart-series.spec.ts symbol-detail.spec.ts legacy-maintenance.spec.ts notification-targets.spec.ts accessibility.spec.ts
```
