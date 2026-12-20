# Option 2 development checklist · trade-plan-monitor

[简体中文](quantdinger-development-tasks.zh-CN.md)

<!-- repair-progress -->
## Review fixes and independent verification

**15/19 passed** · P1 8/8 · P2 7/11 · [Review report](quantdinger-implementation-review.md)

These rows track offline verification from F01 through F19. The original records below retain the status and line numbers at `f090d3bf`. Substitute the finding ID in `git log --grep=F01` to locate each change and its tests. Live pilots require separate acceptance.

| ID | Priority | Tasks | Finding | Result and regression tests |
|---|---|---|---|---|
| [F01](quantdinger-implementation-review.md#f01) | P1 | M3-06 / M4-06 | A reversed first fill still unlocks the second buy | Drafts bind the receipt, source version and inventory revision. Activation, signals and fills recheck the binding. Reversal or replacement returned 409 at activation. Valid cross-version fills passed. Regenerate older drafts that lack a binding. (184 passed, `test_carried_fill_binding.py`, `test_research_ordinary_flow.py`, `test_tushare_session_open.py`) |
| [F02](quantdinger-implementation-review.md#f02) | P1 | M4-01 / M4-02 / M4-03 | The workspace can save an obsolete position cap | Revoke transfers by proposal and input ID. Position or cap edits, pending extraction and ledger changes issued no stale draft requests. The source was retained. Type checks passed. (62 passed, `researchPositionInvalidation.spec.ts`, `planInputForm.spec.ts`, `usePlanWorkspaceConcurrency.spec.ts`) |
| [F03](quantdinger-implementation-review.md#f03) | P1 | M0-07 / M1-03 / M5-03 | Initial publication can mark superseded bars current | Capture inputs before the first fetch and check bars, calendar and suspensions under the publication lock. Stale results were rejected, rollback preserved the original and direct three-argument publication passed. (54 passed, `test_series_store.py`, `test_research_snapshots.py`) |
| [F04](quantdinger-implementation-review.md#f04) | P1 | M1-03 / M5-03 | Production factor corrections do not invalidate research series | A same-source correction through the production observer blocked transfer and hid the stale chart pending rebuild. Transfer returned 409 with cache on and off. Historical reports and charts stayed intact. (38 passed, `test_option2_cache.py`, `test_series_store.py`) |
| [F05](quantdinger-implementation-review.md#f05) | P1 | M2N-04 / M2N-05 / M5-03 | The final delivery check can use stale approval | Recheck source, event, target, generation and lease in the send-start transaction. Earlier revocation prevented delivery. Network I/O held no writer lock. (243 passed, `test_external_send_boundary.py`, `test_external_recovery.py`, `test_s3_notification_kill_restart.py`) |
| [F06](quantdinger-implementation-review.md#f06) | P1 | M2N-04 / M2N-08 | SMTP can deliver an alert invalidated during login | Both SMTP modes recheck lease and recipient after login. Invalidation stopped submission. A timeout after submission retained UNKNOWN. (268 passed, `test_external_email_final_admission.py`, `test_post_login_authority.py`, `test_external_email.py`) |
| [F07](quantdinger-implementation-review.md#f07) | P1 | M1-04 / M2-01 / M2-03 | Account, cost and key fields in imported text can reach the model | Withhold account and cost fields and reject previews containing credentials. Nested, Chinese and escaped samples stayed private. Public news remained and outbound bytes matched the preview. (485 passed, `test_cn_prompt.py`, `test_research_report_privacy.py`, `test_research_reports.py`) |
| [F08](quantdinger-implementation-review.md#f08) | P1 | M0-02 / M2-03 / M2-06 | Unsupported prices and short-entry language survive report checks | Reject unsupported levels and short entries. Check values by metric and evidence reference, downgrade unsupported claims and render values, dates and citations from the snapshot. Backend 654, frontend 2199. (2853 passed, `test_report.py`, `test_report_numeric_authority.py`, `reportValues.spec.ts`) |
| [F09](quantdinger-implementation-review.md#f09) | P2 | M2N-03 / M2N-05 / M5-04 | Failed target disablement can replay events from the disabled interval | Persist close intent by target and revision in SQLite. Finish pending closes before reopening after shutdown or crash. Old and disabled-period events stayed suppressed and a fresh event was sent once. (90 passed, `test_target_close_restart.py`, `test_external_recovery.py`) |
| [F10](quantdinger-implementation-review.md#f10) | P2 | M1-02 / M1-06 | Symbols without active plans lack independent suspension proof | Without an active plan, request suspend_d under existing daily permissions. Full-day proof passed. Partial, mismatched and unproved gaps were blocked. Previously verified history remained readable. (124 passed, `test_research_market_access.py`, `test_verified_history.py`, `test_chart_history.py`) |
| [F11](quantdinger-implementation-review.md#f11) | P2 | M0-04 / M0-07 / M5-01 | A reduced TTL blocks refresh while allowing old evidence | Use the earlier of stored and configured expiry. After shortening to 300 seconds, at second 301 local reads flagged expiry, authorization refreshed once and old evidence was denied. Longer settings did not extend validity. (127 passed, `test_cache_sqlite.py`, `test_research_supplement_access.py`) |
| [F12](quantdinger-implementation-review.md#f12) | P2 | M1C-01 / M1C-04 / M1C-06 | Minute charts bridge missing sessions and omit trailing gaps | Use the exchange calendar and completed buckets to mark missing sessions and tails without marking breaks, closures or future buckets. Backend 33, frontend 46. (79 passed, `test_chart_history.py`, `test_chart_series.py`, `chartOptions.spec.ts`) |
| [F13](quantdinger-implementation-review.md#f13) | P2 | M1-02 / M1-04 / M2-05 | An imported board can contradict the symbol | Use the security board mapping to reject conflicting supplements and flag unverified fields in the UI. Backend 161, frontend 35, plus 16 independent board combinations. (196 passed, `test_evidence.py`, `test_supplements.py`, `ResearchSnapshotFacts.spec.ts`) |
| [F14](quantdinger-implementation-review.md#f14) | P2 | M1-04 / M2-05 / M5-01 | The workspace lacks the advertised supplement-import fallback | Paste or select JSON, check symbol and version, and prepare locally on the same page after vendor denial. Configuration and 403 both lock import. Backend 46, frontend 55, contracts 20, plus 8 independent UI scenarios. (121 passed, `test_research_snapshots.py`, `researchSupplementImport.spec.ts`, `test_review_api_projection.py`) |
| [F15](quantdinger-implementation-review.md#f15) | P2 | M3-03 / M3-04 | Section B can describe a severe exit as alerts only | Align conflicting notes with the actual rules in sections A/B for empty, alert-only, exit-only and mixed selections. Independently checked 20 allowed note and rule combinations. (155 passed, `test_render.py`, `test_research_proposals.py`, `test_research_import.py`) |
| [F16](quantdinger-implementation-review.md#f16) | P2 | M2N-06 / M2N-07 / M2N-12 | Low-level debug logs can contain full notification URLs | Pending |
| [F17](quantdinger-implementation-review.md#f17) | P2 | M2N-05 / M2N-08 | Temporary mail refusals are treated as permanent failures | Pending |
| [F18](quantdinger-implementation-review.md#f18) | P2 | M2N-09 / M2N-11 | Expired events continue to offer manual retry | Pending |
| [F19](quantdinger-implementation-review.md#f19) | P2 | M1-03 / M5-03 | An identical calendar insert invalidates multiple symbols | Pending |

## Original stage verification record
<!-- /repair-progress -->

**All 56 development tasks completed and verified offline.** M0 passed 9/9. M1, M1C, M2, M3 and M4 passed 6/6 each. M2N passed 12/12. M5 passed 5/5. Completed M4 `0d2bb0bb4b51` on `feat/quantdinger-m0-infrastructure` on 2026-12-20 (UTC+8). M5 integrated checks passed that day on `08df9e4165e0`. Research, proposals, ordinary proposals, enhanced charts, external delivery and the new cache default off.

**Scope.** M5-05 recorded offline results. See the [M5 report](../../docs/verification/option2.md) for integrated offline results. Live market and supplemental data, model and seven-channel pilots remain pending.

`P/` expands to `src/trade_plan_monitor/` and `W/` to `web/src/`. Other paths are relative to `trade-plan-monitor/`. `+` means new, `~` edit, `=` reference or existing regression. A dependency of `—` means work can start immediately.

### M5 · Additional providers, integrated acceptance and rollback

Deliver a standalone package, bilingual guides and channel-specific evidence.

- [x] **M5-01 · Add verified company, financial and news providers**
  - Requires　M2-06
  - Files　`+P/research/providers/company.py` `+P/research/providers/news.py` `~P/research/supplements.py` `+tests/unit/research/test_providers.py` `=P/cache/policies.py` `~P/state/research_repository.py` `~tests/integration/test_cache_sqlite.py` `~P/config.py` `~P/runtime/request_control.py` `~P/market_data/tushare.py` `~P/web/research_market_access.py` `~P/research/jobs.py` `~P/research/job_store.py` `~P/research/evidence.py` `~P/research/proposal_store.py` `~P/web/research_lifecycle.py` `~W/components/plans/ResearchSnapshotFacts.vue` `~W/components/plans/ResearchPanel.vue` `~config/app.example.yaml` `~tests/unit/test_option2_config.py` `~P/cache/manager.py` `~P/state/runtime_recovery.py` `~P/web/lifespan.py` `~P/web/monitor_composition.py` `+P/research/providers/__init__.py` `+P/research/supplement_store.py` `+tests/integration/test_research_supplement_access.py` `+docs/verification/option2-sources.md` `+docs/verification/option2-sources.zh-CN.md` `=tests/integration/test_runtime_recovery_storage.py` `=tests/unit/test_request_recovery_admission.py` `=tests/integration/test_production_sdk_call_boundary.py` `=tests/unit/test_permission_reservation_ack.py`
  - Accept when　Record permission, field, unit, publication and coverage by source. Fall back to import on unavailable access or provider failure. Distinguish failure from no news. Test 24-hour company and financial expiry and 15-minute news expiry. Never fetch automatically on expiry. Persist `fetchedAt` and `expiresAt` in SQLite. Repeat R11 with actual adapters and fake providers. Restart at 899 seconds and expire 1 second later, preserving historical reads without external requests.
  - Verified　235 supplement, grant, snapshot, report and draft tests plus 88 recovery and SDK boundary checks passed. All 6 endpoints used mock responses. News expired 1 second after restart at second 899. Company and financial records expired at 86400 seconds. History issued 0 external requests. See the [M5-01 provider record](../../docs/verification/option2-sources.md).

- [x] **M5-02 · Check both contracts and builds per batch and repeat in full**
  - Requires　M4-06, M2N-12, M5-01
  - Files　`=scripts/generate_frontend_types.py` `=openapi.json` `=openapi.runtime-status.json` `=W/api/generated.ts` `=W/api/generated-runtime-status.ts` `+tests/integration/test_option2_profiles.py` `=tests/integration/test_openapi_snapshot.py`
  - Accept when　Run `--check` after generation with no drift. Production v2 and compatibility v1 support agreed reads and writes. Pass type checks, unit tests and both builds. Generate with each batch’s API changes and check independently. Full dependencies apply only to integrated regression.
  - Verified　A fresh `--check` after regeneration found no changes in all 4 files. Passed 121 contract checks, 2 shared database round trips (v1 → v2 → v1 and v2 → v1 → v2), 2181 frontend tests, type checking, compatibility and production builds. Disabled drafts and notification targets remained readable across versions.

- [x] **M5-03 · Verify concurrent operations, invalidation and recovery**
  - Requires　M5-02
  - Files　`+tests/integration/test_option2_isolation.py` `+web/tests/e2e/option2-isolation.spec.ts` `=tests/integration/test_s3_notification_kill_restart.py` `+tests/integration/test_option2_cache.py` `~P/research/imports.py` `~P/web/research_lifecycle.py` `~P/web/routers/research.py` `~P/cache/singleflight.py` `~tests/unit/cache/test_singleflight.py`
  - Accept when　Simulate concurrent ingestion, rendering, model timeout, restart and one failed target. Monitoring advances, original in-app alerts stay unique, stale proposals cannot save and successful targets avoid replay. Repeat V13–V15 on charts, reports and proposals. Compare call counts and outputs across cold, warm and revised reads. Under V17 test each batch’s concurrency, disabled-feature isolation, faults and recovery before its pilot. Exclude unshipped modules.
  - Verified　Fixed duplicate loading before the first reader published. Passed 124 cache and joint checks, 40 browser cases and 121 contract rechecks. For charts, reports and proposals, 10 concurrent requests shared 1 load. In 20 reads, body loads fell from 20 to 1 with equal output hashes. No model replay after timeout. Monitoring progressed with 1 original in-app alert, no resend to the successful target and no stale draft save.

> **Checkpoint · V05, V06, V07, V08, V11, V12, V13, V14, V15, V17**　Inspect logs, audits and mock calls. Verify monitoring, in-app alerts and whole simulated trades against the previous release.

- [x] **M5-04 · Rehearse batch disablement, compatible startup and re-upgrade**
  - Requires　M5-03
  - Files　`~tests/integration/test_option2_migration.py` `=tests/integration/test_sqlite_backup.py` `=P/state/backup.py` `=P/state/database.py` `=P/web/plan_service.py` `=P/web/monitor_composition.py` `+docs/operations/option2.md` `+docs/operations/option2.zh-CN.md` `+tests/integration/option2_compat.py`
  - Accept when　Verify online backup and independent disablement per batch. Under `7.6` upgrade an isolated copy from 0031 to 0032 and 0033. Add drafts, simulated trades and delivery receipts. Disable in place, start both entry points on a compatible build and upgrade again. Compare post-write counts, keys, hashes, provenance and deduplication. Zero duplicate sends. Prohibit direct 0031-only startup, migration marker edits and overwriting new writes with old backups.
  - Verified　Verified archived M1 and M4 wheels by SHA256. All 14 migration and backup checks passed, plus 14 in a separate current-build run. Isolated copies covered 0031 → 0032 → 0033, per-batch disablement, both startup paths and re-upgrade. New drafts, the 100-share simulated fill, 200-share holding, receipts and provenance survived with 0 duplicate deliveries. See the [rollback guide](../../docs/operations/option2.md).

- [x] **M5-05 · Publish user guidance and acceptance evidence**
  - Requires　M5-04
  - Files　`~README.md` `~README.zh-CN.md` `+docs/verification/option2.md` `+docs/verification/option2.zh-CN.md` `+docs/verification/option2-model-timeout.png` `+docs/verification/option2-pilots.md` `+docs/verification/option2-pilots.zh-CN.md`
  - Accept when　Record V01–V17, versions, commands, results, screenshots and unverified items. Authorize and record live data, model and channel trials separately. Stop the pilot at an inactive draft. Archive pilot and full acceptance separately with evidence for R01–R11.
  - Verified　Recorded versions, commands, results, screenshots and limits for V01–V17 and R01–R11. Passed 1400 cases in the final backend group and 12 on the isolated installation. All seven channels used mock targets. Live grants and receipt remain unverified. See the [integrated report](../../docs/verification/option2.md) and [pilot register](../../docs/verification/option2-pilots.md).

> **Checkpoint · V01–V17**　Review evidence item by item before release. Keep unverified providers or channels disabled and retain validated independent features.
