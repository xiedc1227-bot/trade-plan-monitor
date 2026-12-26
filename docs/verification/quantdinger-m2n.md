# QuantDinger option 2 · M2N multichannel notification verification

[简体中文](quantdinger-m2n.zh-CN.md) · 2026-12-20 (UTC+8) · Branch `feat/quantdinger-m0-infrastructure` · Base `06beefd36c4f` · Batch one `ca180f886c5d` · Batch two `d7e6bb0de14e`

**M2N-01 through M2N-12 passed local batch verification. Live delivery remains unverified for all seven channels.** Tests used temporary SQLite databases, synthetic data, controlled clocks, mock HTTPS and SMTP receivers. No production credentials, user business database or live recipients were used. No deployment was performed. External delivery defaults off. In-app alerts, desktop permission and simulated trading remain independent.

## 1. Configuration and trial

1. Follow [app.example.yaml](../../config/app.example.yaml) and define aliases in the existing `notifications` section of `config/app.yaml`. The example stays disabled and uses an example domain. Only generic Webhook takes an exact host allowlist.

```yaml
notifications:
  external_enabled: false
  destinations:
    desk:
      channel: WEBHOOK
      allowlisted_hosts: [alerts.example.org]
      destination_id: group-1
      destination_revision: 1
      credential_ref: notifications/desk
```

2. Supply credentials through local environment variables visible to the Web process. `notifications/desk` maps to `TPM_NOTIFICATION_DESK` containing one JSON object. Use a separate reference for each recipient. Use non-sensitive aliases and configuration IDs. Keep keys, complete addresses and email addresses out of aliases, source control and screenshots.

| Channel | Credential JSON fields | Local verification |
| --- | --- | --- |
| `WEBHOOK` | `url` | HTTPS and exact allowlist, no query or redirects |
| `FEISHU` | `token`, optional `secret` | Fixed path, signature and business code |
| `DINGTALK` | `token`, optional `secret` | Fixed path, signature and business code |
| `WECOM` | `token` | Bot key and business code |
| `EMAIL` | `host`, `username`, `password`, `sender`, `recipient`, optional integer `port` | One recipient. Default 465 uses TLS. Port 587 requires STARTTLS |
| `TELEGRAM` | `token`, numeric `chat_id` | Bot, chat ID and message receipt. Negative group IDs supported |
| `DISCORD` | `webhook_id`, `token` | `wait=true`, message and Webhook ID checks, mentions disabled |

3. On `/system`, expand multichannel notifications and select a local alias, trade, risk or reminder categories and symbols. Empty symbols subscribe to all. Saving does not send. To opt in, set `notifications.external_enabled` to `true` and restart the Web service. Select test on the enabled target and confirm the recipient and revision. Synthetic tests do not create market alerts.
4. Expand a single alert's history on `/alerts` to inspect its targets, attempt count and sanitized reasons. `SENT` indicates channel acceptance. An `UNKNOWN` message may already have arrived. Check the recipient first. Confirming a manual retry queues one more attempt with a duplicate delivery risk and requires fresh admission. Delivery does not change read status, positions or simulated fills.

![Synthetic test for one saved target](quantdinger-m2n-system.png)

![Per-target outcomes and manual retry in the alert center](quantdinger-m2n-alerts.png)

### Rebinding and shutdown

- Disable the target before changing recipients. Change the local reference, increment `destination_revision`, restart safely and verify the alias before re-enabling. Identity includes the locally verifiable routing scope. Moving the same Discord webhook on the provider side may leave its local identifier unchanged, so increment the revision explicitly.
- Set `notifications.external_enabled` to `false` and restart safely to disable delivery independently. Reconcile requests already in flight. If shutdown logs report incomplete cleanup, resolve the database issue and restart while disabled before enabling again. Retain the three tables and original receipts. Use a compatible build that recognizes `0033_external_delivery`.

## 2. Acceptance by task

| Task | Result |
| --- | --- |
| M2N-01 | 14 passed. Only current `DailyAlertEvent` records mapped to trade, risk and reminder subscriptions. Exception reviews were reminders. Historical and unknown types stayed local. Messages kept the simulation notice and excluded holdings, cost, raw evidence and links. |
| M2N-02 | 16 storage tests and 1 migration drill passed. All three `0033_external_delivery` tables retain recipient identity and revision. Both entry points, online backup and repeated upgrade preserved drafts, simulated fills, in-app receipts, external attempts and cursors. |
| M2N-03 | 15 passed. Verified two-target routing, concurrent scans, cursor rollback, subscription changes, rebinding and restart. A real `LoopSession` private database yielded 0 external jobs even when explicitly passed to the scanner. |
| M2N-04 | 28 passed. Checked real signals and source changes after claim. Acknowledgement, withdrawal, expiry, rebinding and generation changes blocked sends. Missing positive proof resulted in `HOLD` and 0 attempts. Manual retry remained bound to the recipient and event after clearing L1. |
| M2N-05 | 19 passed. Verified the 4-attempt automatic ceiling and 30, 60 and 300 second backoff with expiry taking precedence. Each of 16 simultaneously due targets sent once. A network timeout allowed other targets and independent writes to proceed. Unknown results never retried automatically. |
| M2N-06 | 30 passed. Verified local references, recipient scope, exact host allowlisting and HTTPS. Queries and redirects were rejected. Dispatch used the verified snapshot. Logs and responses excluded addresses. |
| M2N-07 | 29 passed. Simulated success, business rejection, invalid responses and timeout for Feishu, DingTalk and WeCom. A fixed clock verified Feishu and DingTalk signatures. HTTP 200 with rejection never counted as success. |
| M2N-08 | 25 passed. Covered encrypted SMTP, authentication failure, rejected recipients, interruption, subject cleanup, body escaping and connection release. The first isolated package registered 5 channels. |
| M2N-09 | 20 passed. Both profiles covered 6 operations, idempotency, explicit consent, redaction, stale revisions and disablement. Concurrent tests with the same key sent once to the mock. Synthetic tests created no alert. Stale and rebound commands were rejected. |
| M2N-10 | 17 focused frontend unit tests passed in batch one. Both `/system` profiles support adding, editing and disabling alias-based subscriptions. Saving does not send. Testing requires separate confirmation. Desktop permission is independent. |
| M2N-11 | 4 first-batch notification browser cases passed. Both `/alerts` profiles show attempts and reasons by target. Unknown results warn of duplicate delivery. Confirmation retries only the original target. Refresh shows the final outcome. First-batch V17 ran independently. |
| M2N-12 | 14 Telegram and 13 Discord unit tests plus 2 cross-channel integration tests passed. Added 3 frontend unit cases and 4 browser cases. Removing one credential left the other synthetic delivery operational. Second-batch V17 completed. Live delivery remains unverified for all 7 channels. |

## 3. Batch verification and regressions

Each batch recorded the applicable M5-02, M5-03 and M5-04 evidence for V17. Batch two reran first-batch checks, so the two rows overlap. Full joint acceptance remains in M5.

| Checkpoint | Scope | Backend and configuration | Frontend unit | Browser | Isolated wheel |
| --- | --- | ---: | ---: | ---: | ---: |
| M2N-11 | Webhook, Feishu, DingTalk, WeCom, email | 254 | 2,127 | 10 | 128 |
| M2N-12 | First batch plus Telegram and Discord | 292 | 2,130 | 36 | 160 |

- V06, V07, V11, V12. Both batches tested disabled delivery, privacy, shutdown, recovery, concurrency and fault isolation. SQLite state changes run serially. Network calls run concurrently across targets outside transactions. Withdrawal or disablement during the final check blocked delivery. The second backend run included 226 notification and migration checks and 66 configuration checks. The browser suite included 8 notification target cases.
- Retry policy and admission were checked separately. Storage allows up to 4 automatic attempts with successive delays of 30, 60 and 300 seconds. Current events expire after 5 minutes. In the repeated rate-limit case, the check at 390 seconds found the event expired, leaving 3 network calls and a `SUPPRESSED` result. Exactly-once receipt cannot be guaranteed.
- V08. Both OpenAPI and frontend type generation checks, type checking and the compatibility v1 and production v2 builds passed. Another 140 contract and projection checks and 868 research, cache, chart, migration and lifecycle regressions passed.
- V16. Built both wheels with `pip wheel --no-deps --no-index --no-build-isolation`, installed into clean directories and loaded with `python -I -S`. Verified independence from `app`, `flask` and `QuantDinger`, checked notification assets and ran upgrades twice to `0033_external_delivery`. A separate `0031` → `0032` → `0033` drill checked compatible startup, online backup and new records.

### Existing in-app alerts and private replay

An isolated copy of `06beefd36c4f` reproduced 12 sample failures. Tests activated plans at 16:00 on Friday while relying on the 15:00 close. Existing rules require activation before that close. `f31e93411edd` corrected only fixture timing, moving activation, review and applicable opening snapshots to 10:00 and retaining evidence evaluation at 16:00. Production code and business assertions stayed unchanged.

Of the existing notification cases, 218 passed initially and the remaining 4 passed after correcting the timing, for 222 total. The combined rerun passed all 101 cases, including those 4, 7 plan execution cases and 90 concurrency, replay, frozen data and simulation cases. The environment emitted a `StarletteDeprecationWarning` with no assertion impact.

## 4. Rerun commands

Activate the project Python environment at the `trade-plan-monitor` root with the dependencies and project browser installed. These focused checks target the final version and give each group its own temporary directory. Some frozen dataset tests require hard-link support there.

```powershell
New-Item -ItemType Directory -Force .pytest_cache | Out-Null
$base = ".pytest_cache/m2n-os-" + [guid]::NewGuid().ToString("N")
$cases = @(
    "tests/unit/test_external_render.py"
    "tests/integration/test_external_delivery_storage.py"
    "tests/integration/test_option2_migration.py"
    "tests/integration/test_external_scan.py"
    "tests/integration/test_external_admission.py"
    "tests/integration/test_external_recovery.py"
    "tests/unit/test_external_webhook.py"
    "tests/unit/test_external_bots.py"
    "tests/unit/test_external_email.py"
    "tests/integration/test_notification_targets.py"
    "tests/unit/test_option2_config.py"
    "tests/unit/test_config.py"
    "tests/unit/test_external_chat.py"
    "tests/integration/test_external_chat_delivery.py"
)
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short @cases

$base = ".pytest_cache/m2n-os-" + [guid]::NewGuid().ToString("N")
$cases = @(
    "tests/integration/test_openapi_snapshot.py"
    "tests/contract/test_a1_daily_route_projection.py"
    "tests/contract/test_a1_execution_open_projection.py"
    "tests/contract/test_buy_lifecycle_projection.py"
    "tests/contract/test_close_overview_api_projection.py"
    "tests/contract/test_confirmation_index_projection.py"
    "tests/contract/test_filled_route_stop_projection.py"
    "tests/contract/test_plan_buy_suspension_api_projection.py"
    "tests/contract/test_plan_calendar_projection.py"
    "tests/contract/test_plan_readiness_api_projection.py"
    "tests/contract/test_research_api_projection.py"
    "tests/contract/test_severe_risk_window_projection.py"
    "tests/contract/test_source_coverage_api_projection.py"
    "tests/contract/test_trade_monitoring_projection.py"
    "tests/contract/test_chart_api_projection.py"
    "tests/contract/test_report_api_projection.py"
    "tests/integration/test_market_linkage_api.py"
    "tests/integration/test_market_linkage_runtime.py"
    "tests/integration/test_backtest_service_contract.py"
    "tests/contract/test_notification_api_projection.py"
)
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short @cases

$base = ".pytest_cache/m2n-os-" + [guid]::NewGuid().ToString("N")
$cases = @(
    "tests/unit/research"
    "tests/integration/test_research_storage.py"
    "tests/integration/test_research_market_access.py"
    "tests/integration/test_research_snapshots.py"
    "tests/integration/test_research_cold_start.py"
    "tests/integration/test_cache_revision.py"
    "tests/integration/test_index_permission_process_restart.py"
    "tests/integration/test_lot_history_indexes.py"
    "tests/integration/test_native_fact_lookup_index.py"
    "tests/integration/test_plan_buy_suspension_storage.py"
    "tests/integration/test_source_coverage_migration.py"
    "tests/integration/test_sqlite_repositories.py"
    "tests/integration/test_plan_calendar_preparation.py"
    "tests/integration/test_production_certification_gate.py"
    "tests/integration/test_sqlite_backup.py"
    "tests/integration/test_runtime_lifecycle.py"
    "tests/integration/test_configured_ai_web.py"
    "tests/integration/test_packaging.py"
    "tests/unit/cache"
    "tests/integration/test_cache_lifecycle.py"
    "tests/integration/test_cache_sqlite.py"
    "tests/integration/test_cache_equivalence.py"
    "tests/integration/test_market_history.py"
    "tests/unit/test_indicators.py"
    "tests/unit/test_chart_history.py"
    "tests/integration/test_chart_series.py"
    "tests/integration/test_research_source_authority.py"
    "tests/integration/test_runtime_status_official_close.py"
    "tests/integration/test_unified_simulation_transactions.py"
    "tests/integration/test_official_close_extraction_flow.py"
    "tests/integration/test_workbench_plan_selection.py"
    "tests/integration/test_ai_provider_contract.py"
    "tests/integration/test_ai_browser_contract.py"
    "tests/integration/test_plan_extraction_diagnostics.py"
    "tests/unit/test_ai_output_truncation.py"
    "tests/unit/test_ai_provider_failure_diagnostics.py"
    "tests/unit/test_ai_timeout_diagnostics.py"
    "tests/unit/test_ai_timeout_budget.py"
    "tests/unit/test_ai_plan_drafting.py"
    "tests/integration/test_research_recovery.py"
    "tests/integration/test_research_reports.py"
)
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short @cases

$base = ".pytest_cache/m2n-os-" + [guid]::NewGuid().ToString("N")
$cases = @(
    "tests/integration/test_s3_notification_kill_restart.py"
    "tests/integration/test_plan_readiness_notification_service.py"
    "tests/integration/test_plan_readiness_notification_reads.py"
    "tests/integration/test_plan_readiness_notification_fulfillment.py"
    "tests/integration/test_plan_readiness_notification_races.py"
    "tests/integration/test_notification_delivery.py"
    "tests/integration/test_delivery_eligibility_storage.py"
    "tests/integration/test_delivery_admission.py"
    "tests/integration/test_plan_buy_suspension_notifications.py"
    "tests/integration/test_p3_notifications.py"
    "tests/integration/test_p2_risk_notifications.py"
    "tests/integration/test_p2_chain.py"
    "tests/integration/test_p3_chain.py"
)
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short @cases

$base = ".pytest_cache/m2n-os-" + [guid]::NewGuid().ToString("N")
$cases = @(
    "tests/integration/test_p2_api.py"
    "tests/integration/test_p2_frozen_workers.py"
    "tests/integration/test_p2_concurrency.py"
    "tests/integration/test_p2_replay.py"
    "tests/integration/test_p2_replay_mutations.py"
    "tests/integration/test_p2_simulation.py"
    "tests/integration/test_p3_concurrency.py"
    "tests/integration/test_p3_frozen_admission.py"
    "tests/integration/test_p3_replay.py"
    "tests/integration/test_p3_frozen_workers.py"
    "tests/integration/test_p3_replay_mutations.py"
)
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short @cases

python scripts/generate_frontend_types.py --check
Set-Location web
npm run type-check
npm run build:legacy-test
npm run build
npm test -- --run --reporter=dot
npm run test:e2e -- notification-targets.spec.ts alerts.spec.ts legacy-maintenance.spec.ts accessibility.spec.ts alert-recovery.spec.ts research-report.spec.ts condition-plan.spec.ts chart-series.spec.ts symbol-detail.spec.ts index-close-display.spec.ts
```
