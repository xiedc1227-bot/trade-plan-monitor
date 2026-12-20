# QuantDinger Option 2 · M0 through M5 implementation review

[简体中文](quantdinger-implementation-review.zh-CN.md) · [Findings](#findings) · [Tasks](#tasks) · [Criteria](#criteria) · [Checks](#checks)

<!-- repair-progress -->
## Review fixes and independent verification

**19/19 passed** · P1 8/8 · P2 11/11 · [Task list](quantdinger-development-tasks.md)

These rows track offline verification from F01 through F19. The original records below retain the status and line numbers at `f090d3bf`. Substitute the finding ID in `git log --grep=F01` to locate each change and its tests. Live pilots require separate acceptance.

| ID | Priority | Tasks | Finding | Result and regression tests |
|---|---|---|---|---|
| [F01](#f01) | P1 | M3-06 / M4-06 | A reversed first fill still unlocks the second buy | Drafts bind the receipt, source version and inventory revision. Activation, signals and fills recheck the binding. Reversal or replacement returned 409 at activation. Valid cross-version fills passed. Regenerate older drafts that lack a binding. (184 passed, `test_carried_fill_binding.py`, `test_research_ordinary_flow.py`, `test_tushare_session_open.py`) |
| [F02](#f02) | P1 | M4-01 / M4-02 / M4-03 | The workspace can save an obsolete position cap | Revoke transfers by proposal and input ID. Position or cap edits, pending extraction and ledger changes issued no stale draft requests. The source was retained. Type checks passed. (62 passed, `researchPositionInvalidation.spec.ts`, `planInputForm.spec.ts`, `usePlanWorkspaceConcurrency.spec.ts`) |
| [F03](#f03) | P1 | M0-07 / M1-03 / M5-03 | Initial publication can mark superseded bars current | Capture inputs before the first fetch and check bars, calendar and suspensions under the publication lock. Stale results were rejected, rollback preserved the original and direct three-argument publication passed. (54 passed, `test_series_store.py`, `test_research_snapshots.py`) |
| [F04](#f04) | P1 | M1-03 / M5-03 | Production factor corrections do not invalidate research series | A same-source correction through the production observer blocked transfer and hid the stale chart pending rebuild. Transfer returned 409 with cache on and off. Historical reports and charts stayed intact. (38 passed, `test_option2_cache.py`, `test_series_store.py`) |
| [F05](#f05) | P1 | M2N-04 / M2N-05 / M5-03 | The final delivery check can use stale approval | Recheck source, event, target, generation and lease in the send-start transaction. Earlier revocation prevented delivery. Network I/O held no writer lock. (243 passed, `test_external_send_boundary.py`, `test_external_recovery.py`, `test_s3_notification_kill_restart.py`) |
| [F06](#f06) | P1 | M2N-04 / M2N-08 | SMTP can deliver an alert invalidated during login | Both SMTP modes recheck lease and recipient after login. Invalidation stopped submission. A timeout after submission retained UNKNOWN. (268 passed, `test_external_email_final_admission.py`, `test_post_login_authority.py`, `test_external_email.py`) |
| [F07](#f07) | P1 | M1-04 / M2-01 / M2-03 | Account, cost and key fields in imported text can reach the model | Withhold account and cost fields and reject previews containing credentials. Nested, Chinese and escaped samples stayed private. Public news remained and outbound bytes matched the preview. (485 passed, `test_cn_prompt.py`, `test_research_report_privacy.py`, `test_research_reports.py`) |
| [F08](#f08) | P1 | M0-02 / M2-03 / M2-06 | Unsupported prices and short-entry language survive report checks | Reject unsupported levels and short entries. Check values by metric and evidence reference, downgrade unsupported claims and render values, dates and citations from the snapshot. Backend 654, frontend 2199. (2853 passed, `test_report.py`, `test_report_numeric_authority.py`, `reportValues.spec.ts`) |
| [F09](#f09) | P2 | M2N-03 / M2N-05 / M5-04 | Failed target disablement can replay events from the disabled interval | Persist close intent by target and revision in SQLite. Finish pending closes before reopening after shutdown or crash. Old and disabled-period events stayed suppressed and a fresh event was sent once. (90 passed, `test_target_close_restart.py`, `test_external_recovery.py`) |
| [F10](#f10) | P2 | M1-02 / M1-06 | Symbols without active plans lack independent suspension proof | Without an active plan, request suspend_d under existing daily permissions. Full-day proof passed. Partial, mismatched and unproved gaps were blocked. Previously verified history remained readable. (124 passed, `test_research_market_access.py`, `test_verified_history.py`, `test_chart_history.py`) |
| [F11](#f11) | P2 | M0-04 / M0-07 / M5-01 | A reduced TTL blocks refresh while allowing old evidence | Use the earlier of stored and configured expiry. After shortening to 300 seconds, at second 301 local reads flagged expiry, authorization refreshed once and old evidence was denied. Longer settings did not extend validity. (127 passed, `test_cache_sqlite.py`, `test_research_supplement_access.py`) |
| [F12](#f12) | P2 | M1C-01 / M1C-04 / M1C-06 | Minute charts bridge missing sessions and omit trailing gaps | Use the exchange calendar and completed buckets to mark missing sessions and tails without marking breaks, closures or future buckets. Backend 33, frontend 46. (79 passed, `test_chart_history.py`, `test_chart_series.py`, `chartOptions.spec.ts`) |
| [F13](#f13) | P2 | M1-02 / M1-04 / M2-05 | An imported board can contradict the symbol | Use the security board mapping to reject conflicting supplements and flag unverified fields in the UI. Backend 161, frontend 35, plus 16 independent board combinations. (196 passed, `test_evidence.py`, `test_supplements.py`, `ResearchSnapshotFacts.spec.ts`) |
| [F14](#f14) | P2 | M1-04 / M2-05 / M5-01 | The workspace lacks the advertised supplement-import fallback | Paste or select JSON, check symbol and version, and prepare locally on the same page after vendor denial. Configuration and 403 both lock import. Backend 46, frontend 55, contracts 20, plus 8 independent UI scenarios. (121 passed, `test_research_snapshots.py`, `researchSupplementImport.spec.ts`, `test_review_api_projection.py`) |
| [F15](#f15) | P2 | M3-03 / M3-04 | Section B can describe a severe exit as alerts only | Align conflicting notes with the actual rules in sections A/B for empty, alert-only, exit-only and mixed selections. Independently checked 20 allowed note and rule combinations. (155 passed, `test_render.py`, `test_research_proposals.py`, `test_research_import.py`) |
| [F16](#f16) | P2 | M2N-06 / M2N-07 / M2N-12 | Low-level debug logs can contain full notification URLs | Filter low-level HTTP logs only during notification calls. Real transports with an in-memory network backend exposed no paths, tokens or full addresses on echoed redirects. Also checked 7 scenarios and concurrent ordinary request logs. (95 passed, `test_external_transport_logs.py`, `test_external_webhook.py`, `test_external_bots.py`, `test_external_chat.py`) |
| [F17](#f17) | P2 | M2N-05 / M2N-08 | Temporary mail refusals are treated as permanent failures | Retry explicit temporary SMTP refusals with backoff up to 4 attempts. Stop on permanent refusals and retain UNKNOWN after a send timeout or malformed reply. Independently verified 13 scenarios offline on 465 and 587. (133 passed, `test_external_email.py`, `test_external_email_final_admission.py`, `test_post_login_authority.py`) |
| [F18](#f18) | P2 | M2N-09 / M2N-11 | Expired events continue to offer manual retry | Display retry restrictions separately from the original receipt. Disable retries for expired, acknowledged or revoked events, denied permission or unavailable runtime. POST rechecks eligibility. GET leaves business data unchanged and retains permission revocation on configuration drift. Backend 97, frontend 30, contracts 125, plus 8 independent scenarios. (252 passed, `test_notification_targets.py`, `targetSettings.spec.ts`, `test_review_api_projection.py`) |
| [F19](#f19) | P2 | M1-03 / M5-03 | An identical calendar insert invalidates multiple symbols | Compare sealed and staged calendar facts per day. Initial equal inserts and overlapping batches preserve revisions. Corrections affect only the relevant market and period and roll back with the transaction. Also checked 7 calendar and 11 market correction scenarios. (77 passed, `test_series_store.py`, `test_plan_calendar_preparation.py`, `test_option2_cache.py`, `test_cache_revision.py`) |

### Joint verification and upgrade notes

- The backend ran in 5 groups across 75 test paths with 1901 passes. Both API profiles passed 125 separate contract checks. The frontend passed 2249 unit tests and 40 browser tests. Type checking, both builds and Ruff checks on 67 Python files passed. Targeted tests overlap with these runs and should not be added to the totals.
- Verification used temporary databases and offline substitutes. Live data, model and notification providers were outside this run. Starlette still warns that `TestClient` support for `httpx` is deprecated.
- Upgrade the server and frontend together. Delivery history requires `retryBlockReason`. Regenerate older A2 drafts without a first-fill binding. Suspension gap verification requires vendor access to `suspend_d`.

To reproduce this backend selection, append these 8 paths after building `$cases` and before creating `$base` in the original verification commands below.

```powershell
$cases += @(
    'tests/integration/test_external_send_boundary.py'
    'tests/integration/test_external_email_final_admission.py'
    'tests/integration/test_post_login_authority.py'
    'tests/unit/test_external_transport_logs.py'
    'tests/unit/test_tushare_session_open.py'
    'tests/integration/test_research_report_privacy.py'
    'tests/integration/test_target_close_restart.py'
    'tests/integration/test_carried_fill_binding.py'
)
```

## Original review record
<!-- /repair-progress -->

2026-12-20 (UTC+8) · `trade-plan-monitor` · `feat/quantdinger-m0-infrastructure` · `21fbc2d8` → `f090d3bf1f898e4e32690daae294f078217c6004`

**Verdict　Request changes.** This review found **19 issues, 8 at P1 and 11 at P2**. Hold pilots of ordinary rules, automatic transfer dependent on current market data, report generation from imported text and real outbound delivery. The original 56/56 record reflects the checks performed at M5. The new counterexamples warrant reopening the affected criteria. Keep features off by default and retest by batch.

| First action | Direct impact | Required retest outcome |
|---|---|---|
| [F01](#f01) / [F02](#f02) | A reversed fill still unlocks a second simulated buy. An edited cap leaves a stale draft request. | A2 requires valid first-fill proof. Invalidated extraction cannot trigger a save. |
| [F03](#f03) / [F04](#f04) | Initial publishing and intraday factor changes can leave current market data incorrect. | Real write paths advance revisions, reject stale publication and retain history. |
| [F05](#f05) / [F06](#f06) | Transmission can start after the alert or target loses eligibility. | Tasks invalidated before handoff deliver 0 bodies. |
| [F07](#f07) / [F08](#f08) | Imported private fields reach model requests and unsupported conclusions reach reports. | Mock requests exclude private samples. Validated prose excludes unsupported levels and short-entry instructions. |

## 1. Scope and criteria

The full plan, checklist and original review are under `docs/QuantDinger/` at the workspace root. The repository also has the [M5 checklist](quantdinger-development-tasks.md).

- Reviewed sections 2 through 9, all 56 tasks, R01–R11 and V01–V17. The branch changes 308 files. All 335 distinct checklist paths exist. Original Git blobs match the recorded digests for 10 upstream modules and the license at `b7592383`.
- P1 means a broken simulation precondition, data consistency, confirmation, information boundary or delivery check that blocks the affected batch. P2 denotes a functional, presentation or recovery discrepancy to fix before the relevant pilot. Each primary cause counts once.
- Checks used temporary SQLite databases, synthetic data, mock SDKs, model and delivery transports, Vue components and browser tests. F14 is static review. Other findings include offline reproductions with fault injection, frontend-only checks and production composition distinguished below. No real order, model request, recipient message or user database write occurred.
- Retain the existing protections. Preview content matched the mock request. Legacy and production contracts interoperate. The normal workspace stops at a disabled draft. Verified simulation and delivery history survived compatible startup. Continue refusing unexplained market gaps.

<a id="findings"></a>
## 2. Findings, reproduction and acceptance

Code locations refer to the reviewed commit. `P/` means `src/trade_plan_monitor/` and `W/` means `web/src/`. Each finding gives the trigger and result followed by the fix and regression criteria.

<a id="f01"></a>
### F01 · P1 · A reversed first fill still unlocks the second buy

M3-06 / M4-06 · R01 · V09

Fill 600 shares on A1 in an isolated ledger. Generate a standard v14 draft from the half position, reverse A1 via `POST /api/v1/trade-reconciliations`, then review and activate the draft. On the next session A1 was `INVALIDATED` but A2 was `READY` with 600 executable shares and no blockers. The simulated fill succeeded and inventory revision advanced from 3 to 4.

With `priorFillConfirmed`, A2 becomes `ONCE_PER_RULE`. Only `AFTER_RULE_COMPLETED` rechecks its predecessor. Bind the original fill ID, version and revision to half-position entries. Recheck at activation, signal generation and fill confirmation. Block reversed and missing receipts and test valid cross-version fills.

[P/research/ordinary_rules.py:90-98](../../src/trade_plan_monitor/research/ordinary_rules.py#L90-L98) · [P/decision/unified_lifecycle.py:204-208](../../src/trade_plan_monitor/decision/unified_lifecycle.py#L204-L208) · [P/decision/unified_lifecycle.py:443-446](../../src/trade_plan_monitor/decision/unified_lifecycle.py#L443-L446) · [tests/integration/test_research_ordinary_flow.py:251](../../tests/integration/test_research_ordinary_flow.py#L251)

<a id="f02"></a>
### F02 · P1 · The workspace can save an obsolete position cap

M4-01 / M4-02 / M4-03 · R04 · V05

In the Vue workspace with mock requests, transfer A with a cap of 1800, then change it to 1000. The proposal becomes read-only, but extraction still submits `plan-drafts` with `max_qty=1800`. Editing during a delayed extraction also triggers the stale automatic save request. The observation covers the request, without asserting a production write or activation.

Edits invalidate only the proposal card. Propagate invalidation to the workspace copy by `inputId` and `proposalId`, discard late results and keep the text for reconfirmation. Editing holdings or the cap after transfer or during extraction must issue 0 stale draft requests.

[W/composables/useResearchProposal.ts:107-114](../../web/src/composables/useResearchProposal.ts#L107-L114) · [W/composables/useResearchProposal.ts:290-293](../../web/src/composables/useResearchProposal.ts#L290-L293) · [W/components/plans/PlanInputForm.vue:27](../../web/src/components/plans/PlanInputForm.vue#L27) · [W/composables/usePlanWorkspace.ts:177](../../web/src/composables/usePlanWorkspace.ts#L177) · [W/composables/usePlanWorkspace.ts:300-325](../../web/src/composables/usePlanWorkspace.ts#L300-L325)

<a id="f03"></a>
### F03 · P1 · Initial publication can mark superseded bars current

M0-07 / M1-03 / M5-03 · R07 · V14

With no series head, capture revision 0 and an intermediate bar at 1000 fen. Before publication commit 1030 fen for the same session through `upsert_daily_bars`. Invalidation visits existing heads only, so the revision remains 0. The old result publishes as clean revision 1 and `current()` returns 1000 fen against 1030 in SQLite.

Create a revision record before the first fetch or compare committed source rows in the publication transaction. Race the first publication against bar, calendar and suspension corrections. Reject the old result.

[P/research/jobs.py:175-220](../../src/trade_plan_monitor/research/jobs.py#L175-L220) · [P/state/research_repository.py:254-285](../../src/trade_plan_monitor/state/research_repository.py#L254-L285) · [P/market_data/series_store.py:74-77](../../src/trade_plan_monitor/market_data/series_store.py#L74-L77) · [P/market_data/series_store.py:150-169](../../src/trade_plan_monitor/market_data/series_store.py#L150-L169)

<a id="f04"></a>
### F04 · P1 · Production factor corrections do not invalidate research series

M1-03 / M5-03 · R07 · V14–V15

After publishing `[1,1,1]`, the real adapter and production observer received `[1,2,1]` from a mock SDK. Revision stayed at 1, the old factors remained current and `history_is_current` returned true. The observer handles buy-suspension checks only. Production has no caller for `correct_inputs` used directly by the integration tests.

Invalidate the research head transactionally when certified same-source factors change. Test through the observer. Block reads during rebuilding, update current charts, reject old transfers and retain historical reports.

[P/runtime/production.py:699](../../src/trade_plan_monitor/runtime/production.py#L699) · [P/runtime/production.py:4695-4735](../../src/trade_plan_monitor/runtime/production.py#L4695-L4735) · [P/state/research_repository.py:75-98](../../src/trade_plan_monitor/state/research_repository.py#L75-L98) · [P/research/jobs.py:195-214](../../src/trade_plan_monitor/research/jobs.py#L195-L214) · [tests/integration/test_option2_cache.py:194-214](../../tests/integration/test_option2_cache.py#L194-L214)

<a id="f05"></a>
### F05 · P1 · The final delivery check can use stale approval

M2N-04 / M2N-05 / M5-03 · R06 · V11

Commit a new source evaluation during configuration lookup after native approval. Native admission now returns `False`, but the mock transport runs once and records `SENT`. Disabling the target just before the lease read reproduces the issue. Target edits skip started attempts and the last lease check omits full source and destination authority.

Define a verifiable dispatch boundary. Order it against revocation or disablement by checking the event, source, target revision, generation and lease together. Release the writer before network waits. Both earlier changes must yield 0 sends.

[P/notifications/external_admission.py:124-170](../../src/trade_plan_monitor/notifications/external_admission.py#L124-L170) · [P/notifications/external_worker.py:126-151](../../src/trade_plan_monitor/notifications/external_worker.py#L126-L151) · [P/state/external_delivery_repository.py:290-298](../../src/trade_plan_monitor/state/external_delivery_repository.py#L290-L298)

<a id="f06"></a>
### F06 · P1 · SMTP can deliver an alert invalidated during login

M2N-04 / M2N-08 · R06 · V11–V12

During mocked `SMTP_SSL.login`, acknowledge the alert, disable the target, switch off delivery or rotate the generation. All 4 variants called `send_message` and recorded `SENT`. Only cancellation is checked after login, when the body can still be withheld.

Recheck the same destination snapshot after login and before handing over the body. Use `abort_unsent` only for proven non-delivery. Preserve `UNKNOWN` after uncertain handoff. Exercise all 4 changes with both encrypted connection modes.

[P/notifications/transports/email.py:27-53](../../src/trade_plan_monitor/notifications/transports/email.py#L27-L53) · [P/notifications/external_worker.py:136-151](../../src/trade_plan_monitor/notifications/external_worker.py#L136-L151)

<a id="f07"></a>
### F07 · P1 · Account, cost and key fields in imported text can reach the model

M1-04 / M2-01 / M2-03 · R03 · V07

Put a synthetic JSON string containing `brokerAccount`, `costFen` and `apiKey` in a same-symbol news summary. Preview, confirm and submit. `httpx.MockTransport` captured 1 request. The body matched the preview and retained the synthetic account and key. Chinese position and cost text also passed prompt construction. This requires those values in imported text. No automatic access to a real account was observed.

Matching serialized JSON misses quoted keys. Inspect and minimize each original text field before serialization. Exclude questionable material with a visible omission and recompute the preview digest. Test nested text, Chinese labels and ordinary market news at transport level.

[P/research/cn_prompt.py:28-33](../../src/trade_plan_monitor/research/cn_prompt.py#L28-L33) · [P/research/cn_prompt.py:43-65](../../src/trade_plan_monitor/research/cn_prompt.py#L43-L65) · [P/research/cn_prompt.py:74-78](../../src/trade_plan_monitor/research/cn_prompt.py#L74-L78) · [P/web/research_lifecycle.py:128-140](../../src/trade_plan_monitor/web/research_lifecycle.py#L128-L140)

<a id="f08"></a>
### F08 · P1 · Unsupported prices and short-entry language survive report checks

M0-02 / M2-03 / M2-06 · R03 · V02 / V04

With the full-coverage `coverage.json` sample and a close-only citation, “止损 9.60 元” was rejected. “建议在 9.60 元止损，目标看至 12.80 元” and “若失守前低，可考虑新建空单” retained `BUY/90` and `directionalAllowed=true`. The mock HTTP flow also saved the summary. Structured candidates still constrain the plan stage. No direct conversion of this prose into executable rules was demonstrated.

Render numbers locally from structured references checked by evidence kind, value and date. Reject or downgrade unverifiable instructions, unsupported claims and uncited summaries. Test reversed word order, synonyms and wrong-metric citations.

[P/research/report.py:47-87](../../src/trade_plan_monitor/research/report.py#L47-L87) · [P/research/report.py:99-139](../../src/trade_plan_monitor/research/report.py#L99-L139) · [W/components/plans/StockResearchReport.vue:34-60](../../web/src/components/plans/StockResearchReport.vue#L34-L60) · [P/research/validation.py:166-196](../../src/trade_plan_monitor/research/validation.py#L166-L196)

<a id="f09"></a>
### F09 · P2 · Failed target disablement can replay events from the disabled interval

M2N-03 / M2N-05 / M5-04 · R06 · V11–V12 / V17

With delivery enabled and a valid generation, remove an alias and inject 1 write failure on the first `reconcile` call. Restore writes, add an event and stop before the next scan. Restore the alias, restart and advance 31 seconds. The pending and disabled-period events each sent 1 time.

Persist unfinished closures per target. Resolve them at shutdown and restart before resetting the cursor to the highest sequence. After an injected failure, require 0 old sends and successful new delivery.

[P/notifications/external_worker.py:54-67](../../src/trade_plan_monitor/notifications/external_worker.py#L54-L67) · [P/notifications/external_worker.py:104-114](../../src/trade_plan_monitor/notifications/external_worker.py#L104-L114) · [P/notifications/external_worker.py:219-227](../../src/trade_plan_monitor/notifications/external_worker.py#L219-L227)

<a id="f10"></a>
### F10 · P2 · Symbols without active plans lack independent suspension proof

M1-02 / M1-06 · R09 · V01–V02

In production composition with no active plan and `_pipeline=None`, omit the 5th daily bar from the end. Only `trade_cal` and `daily` run before `DAILY_SESSION_OR_SUSPENSION_UNVERIFIED`. Proof depends on full-session facts for an active version. The M1 report discloses this limitation. The checklist also calls for independent preparation.

Keep rejecting unexplained gaps. Obtain authorized proof through the existing controller or support independently verified suspension facts. Test proven and unknown gaps, denial and `allowFetch=false`.

[P/web/research_market_access.py:156-176](../../src/trade_plan_monitor/web/research_market_access.py#L156-L176) · [P/web/research_market_access.py:185-201](../../src/trade_plan_monitor/web/research_market_access.py#L185-L201) · [P/market_data/verified_history.py:93-116](../../src/trade_plan_monitor/market_data/verified_history.py#L93-L116) · [docs/verification/quantdinger-m1.md:24](../../docs/verification/quantdinger-m1.md#L24)

<a id="f11"></a>
### F11 · P2 · A reduced TTL blocks refresh while allowing old evidence

M0-04 / M0-07 / M5-01 · R11 · V13–V15

Store news for 900 seconds. Restart at second 301 with a 300-second TTL. All 4 combinations of L1 and `allowFetch` return `RESEARCH_SOURCE_CHANGED` without a new fetch even when authorized. `verify_sources` still admits the old reference. Cache access uses the earlier deadline while verification uses only persisted `expiresAt`.

Use one effective deadline across collection, verification and caching. Return `SUPPLEMENT_EXPIRED` locally, permit authorized refresh and keep old evidence historical. Longer settings must never extend the saved deadline.

[P/research/supplement_store.py:38-62](../../src/trade_plan_monitor/research/supplement_store.py#L38-L62) · [P/research/supplement_store.py:175-189](../../src/trade_plan_monitor/research/supplement_store.py#L175-L189) · [P/cache/policies.py:35](../../src/trade_plan_monitor/cache/policies.py#L35) · [P/cache/manager.py:115-116](../../src/trade_plan_monitor/cache/manager.py#L115-L116) · [P/research/jobs.py:145-146](../../src/trade_plan_monitor/research/jobs.py#L145-L146)

<a id="f12"></a>
### F12 · P2 · Minute charts bridge missing sessions and omit trailing gaps

M1C-01 / M1C-04 / M1C-06 · V10

The test calendar marks 11/2 through 4 as open sessions. The only 5-minute bars are at 15:00 on day 2 and 09:35 on day 4. The API returns `gaps=[]`. The chart has two axis points and `DIF=[0,0]`. Even `connectNulls=false` cannot break this line. A day 4 query through 15:00 also misses the trailing gap.

Current logic iterates observed dates through the last bar. Check completed buckets in the requested window against the verified calendar and insert visual gaps. Test 1-minute and 5-minute series, missing days, trailing gaps, lunch, holidays and future times.

[P/market_data/chart_history.py:103-116](../../src/trade_plan_monitor/market_data/chart_history.py#L103-L116) · [P/market_data/chart_history.py:238-248](../../src/trade_plan_monitor/market_data/chart_history.py#L238-L248) · [W/composables/useChartSeries.ts:418-445](../../web/src/composables/useChartSeries.ts#L418-L445) · [W/components/symbol/chartOptions.ts:143-147](../../web/src/components/symbol/chartOptions.ts#L143-L147)

<a id="f13"></a>
### F13 · P2 · An imported board can contradict the symbol

M1-02 / M1-04 / M2-05 · R09 · V02

The local mapping for `001234.SZ` is `SZSE_MAIN`. An in-time import specifying the STAR Market produced a successful snapshot with both `SZSE` and the STAR board and no board-conflict diagnostic. Production market `identity` starts empty and only populated fields are compared.

Reuse board resolution and normalize approved labels. Reject contradictions and expose unknowns. Test matching and conflicting imports for both main boards, ChiNext and STAR.

[P/web/research_market_access.py:207-212](../../src/trade_plan_monitor/web/research_market_access.py#L207-L212) · [P/research/supplements.py:336-364](../../src/trade_plan_monitor/research/supplements.py#L336-L364) · [P/market_index/identity.py:92-117](../../src/trade_plan_monitor/market_index/identity.py#L92-L117) · [W/components/plans/ResearchSnapshotFacts.vue:25-30](../../web/src/components/plans/ResearchSnapshotFacts.vue#L25-L30)

<a id="f14"></a>
### F14 · P2 · The workspace lacks the advertised supplement-import fallback

M1-04 / M2-05 / M5-01 · V02 / V12

Static review. The API accepts `supplement` and the mock API fallback works. The page suggests importing data but submits only `symbol` and `allowFetch`. Users must call the API separately. The gap concerns the advertised action, with no required widget design.

Accept pasted or selected JSON, check symbol, version and diagnostics, and avoid automatic supplement fetches. Explain disabled imports. Test local preparation from the same page after denial.

[P/web/routers/research.py:37-45](../../src/trade_plan_monitor/web/routers/research.py#L37-L45) · [W/components/plans/ResearchSnapshotFacts.vue:8-18](../../web/src/components/plans/ResearchSnapshotFacts.vue#L8-L18) · [W/components/plans/ResearchPanel.vue:97-109](../../web/src/components/plans/ResearchPanel.vue#L97-L109) · [W/composables/useResearchWorkspace.ts:337-342](../../web/src/composables/useResearchWorkspace.ts#L337-L342)

<a id="f15"></a>
### F15 · P2 · Section B can describe a severe exit as alerts only

M3-03 / M3-04 · V03–V04

The offline model selected a severe exit and a volume alert with `researchNote=仅保留观察提醒`. The result was `importable=true`. Section B simultaneously asserted alerts only and a severe exit. The allow-listed note was never checked against the chosen actions. Section A still contained the rule.

Derive summaries from the actual rules or reject contradictory notes. Test empty, alert-only, exit-only and mixed selections for agreement between A and B.

[P/research/validation.py:12-18](../../src/trade_plan_monitor/research/validation.py#L12-L18) · [P/research/validation.py:200-220](../../src/trade_plan_monitor/research/validation.py#L200-L220) · [P/research/render.py:163-177](../../src/trade_plan_monitor/research/render.py#L163-L177)

<a id="f16"></a>
### F16 · P2 · Low-level debug logs can contain full notification URLs

M2N-06 / M2N-07 / M2N-12 · V07

Enable `httpcore` DEBUG and return 307 from an in-memory backend with a synthetic destination in `Location`. The redirect is rejected but the response-header log retains the full path. Existing mocks replace the entire transport. This requires low-level debugging and a response echoing the URL.

Filter low-level request and response logging for notification calls. Keep the transport and replace the network backend. Assert no path, token or full destination in logs.

[P/notifications/transports/webhook.py:67-75](../../src/trade_plan_monitor/notifications/transports/webhook.py#L67-L75) · [tests/unit/external_transport_fixture.py:40-53](../../tests/unit/external_transport_fixture.py#L40-L53)

<a id="f17"></a>
### F17 · P2 · Temporary mail refusals are treated as permanent failures

M2N-05 / M2N-08 · V11

Simulated authentication 454 and single-recipient refusal 450 both reached `FAILED` through specific exception handlers before generic response-code classification, skipping the planned 30, 60 and 300 second backoff.

Inspect explicit temporary refusal codes. Use `RETRY_WAIT` for proven temporary non-acceptance, stop on permanent refusals and retain `UNKNOWN` for uncertain outcomes. Test both exception types and the maximum attempt count.

[P/notifications/transports/email.py:54-61](../../src/trade_plan_monitor/notifications/transports/email.py#L54-L61)

<a id="f18"></a>
### F18 · P2 · Expired events continue to offer manual retry

M2N-09 / M2N-11 · V11

Advance the clock to 5 minutes after a simulated `UNKNOWN`. The list says `canRetry=true`. Retry is rejected with `EXPIRED` and 409, yet the action returns on refresh. The write guard works. The read model checks only destination and outcome.

Keep delivery history and expose current retry blockers separately. Disable expired, acknowledged and revoked actions while retaining independent checks on POST.

[P/web/notification_service.py:121-143](../../src/trade_plan_monitor/web/notification_service.py#L121-L143) · [P/web/notification_service.py:163-179](../../src/trade_plan_monitor/web/notification_service.py#L163-L179) · [W/components/notifications/DeliveryHistory.vue:24-31](../../web/src/components/notifications/DeliveryHistory.vue#L24-L31) · [W/components/notifications/DeliveryHistory.vue:76-77](../../web/src/components/notifications/DeliveryHistory.vue#L76-L77)

<a id="f19"></a>
### F19 · P2 · An identical calendar insert invalidates multiple symbols

M1-03 / M5-03 · R07 · V14–V15

Publish two Shenzhen symbols and one Shanghai symbol. Insert a Shenzhen calendar day identical to the frozen calendar into the previously empty table. Both Shenzhen revisions advance from 1 to 2 and `current()` returns nothing. Rebuilt hashes are identical. Shanghai is unaffected. First persistence is treated as a material correction, invalidating charts and proposals.

Compare calendar semantics or stored digests per affected date. Identical first writes and overlapping batches must preserve revisions. Real corrections must still invalidate transactionally.

[P/state/repositories.py:3368-3397](../../src/trade_plan_monitor/state/repositories.py#L3368-L3397) · [P/state/research_repository.py:265-285](../../src/trade_plan_monitor/state/research_repository.py#L265-L285) · [P/web/plan_calendar.py:125](../../src/trade_plan_monitor/web/plan_calendar.py#L125)

<a id="tasks"></a>
## 3. All 56 tasks reviewed

Rows list direct counterexamples and affected dependencies. Other rows indicate no new blocker within the reviewed scope.

| Task | Checklist item | Assessment |
|---|---|---|
| M0-01 | Pin upstream files, notices and three synthetic cases | Upstream manifest, attribution, license and fixtures matched. |
| M0-02 | Port report functions and isolate the A-share prompt | The three baselines hold. See [F08](#f08) for report prose. |
| M0-03 | Extend strict configuration and define disabled behavior | Legacy config, default-off settings and dependencies are covered. |
| M0-04 | Define cache identity, policies and configuration | Usual key behavior held. See [F11](#f11) for shorter lifetimes. |
| M0-05 | Implement bounded LRU, TTL and explicit invalidation | Eviction and normal expiry are covered. See [F11](#f11) for settings changes. |
| M0-06 | Coalesce reads and handle cancellation, errors and version changes | Coalescing, cancellation and failure retry passed. |
| M0-07 | Verify SQLite reads, transaction order and restart recovery | Retest first publication and restart expiry in [F03](#f03), [F11](#f11). |
| M0-08 | Wire application lifecycle, independent bypass and sanitized counters | Instance isolation, bypass, shutdown and metrics are covered. |
| M0-09 | Establish enabled, disabled, cold and warm baselines | Loads and response hashes are compared. Performance limits appear in section 4. |
| M1-01 | Create immutable market and research storage | 0032 archive and migration checks passed. |
| M1-02 | Verify instrument and official bars, separating reads and fetches | Ordinary cold start passed. See [F10](#f10), [F13](#f13) for suspensions and board. |
| M1-03 | Freeze adjusted series and indicator inputs | Retest publication and invalidation in [F03](#f03), [F04](#f04), [F19](#f19). |
| M1-04 | Implement supplement import and period validation | Import API works. See [F07](#f07), [F13](#f13), [F14](#f14) for privacy, identity and UI fallback. |
| M1-05 | Build evidence, quality limits and candidate level provenance | Close, disclosure, warm-up and the 5/8 downgrade passed. |
| M1-06 | Submit preparation jobs and retrieve snapshots | Idempotency and cold start are covered. See [F10](#f10) for an intervening suspension. |
| M1C-01 | Build read-only series with full warm-up for three intervals | Formula, warm-up cap and version filter passed. See [F12](#f12) for missing days. |
| M1C-02 | Expose chart queries and verify snapshots | Snapshot ownership and rejection at 10001 bars passed. |
| M1C-03 | Load series and align timestamps, units and events | Window changes, cancellation and conversion are covered. |
| M1C-04 | Extend price and study panes while retaining levels and alerts | Studies and panes work. See [F12](#f12) for lines bridging gaps. |
| M1C-05 | Add study controls, viewport restoration and an accessible table | Viewport, indicator toggles and tables have browser coverage. |
| M1C-06 | Integrate production and compatibility stock views | Both entry points work. See [F12](#f12) for missing-session warnings. |
| M2-01 | Extend model operations and structured requests | Structured requests and binding passed. See [F07](#f07) for outbound text. |
| M2-02 | Persist jobs and schedule model calls | Queue, dispatch mark, restart and unknown-outcome checks passed. |
| M2-03 | Generate reports with evidence and quality checks | References and confidence limits are covered. See [F07](#f07), [F08](#f08) for privacy and claims. |
| M2-04 | Expose capabilities, report preview, submission, history and detail | Capabilities, previews, history and replay are covered. [F11](#f11) affects admission. |
| M2-05 | Add preparation, preview, submission and progress to the plan workspace | Symbol change and preview are covered. See [F13](#f13), [F14](#f14) for identity and import. |
| M2-06 | Show evidence, limitations and a frozen chart | Pinned charts support navigation. See [F08](#f08) for narrative risk. |
| M2N-01 | Define destinations, subscription categories and minimal messages | Event types and minimal messages are covered. |
| M2N-02 | Store target revisions, deliveries and attempt history | 0033 migration, independent targets and deduplication passed. |
| M2N-03 | Scan committed events by target cursor and bind subscription revisions | Normal scan passed. See [F09](#f09) for failed disablement. |
| M2N-04 | Apply current delivery authority and invalidation | See [F05](#f05), [F06](#f06) for invalidation before handoff. |
| M2N-05 | Implement independent delivery, claims and recovery | See [F05](#f05), [F09](#f09), [F17](#f17) for recovery and retry exceptions. |
| M2N-06 | Resolve credentials and support generic HTTPS Webhook | Normal destination limits passed. See [F16](#f16) for debug logging. |
| M2N-07 | Adapt Feishu, DingTalk and WeCom bots | Bot responses are covered with mocks. See [F16](#f16) for shared transport. |
| M2N-08 | Add email and register first-batch transports | See [F06](#f06), [F17](#f17) for post-login revocation and temporary refusals. |
| M2N-09 | Expose target management, tests, history and manual retry | Writes reject expired retries. See [F18](#f18) for the read model. |
| M2N-10 | Provide targets, subscriptions and explicit tests on both system pages | Both settings pages and synthetic tests have browser coverage. |
| M2N-11 | Show delivery history and retry outcomes in the alert center | History is visible. See [F18](#f18) for the retry action. |
| M2N-12 | Add Telegram and Discord with independent verification | Both additional channels have mocks. See [F09](#f09), [F16](#f16) for closure and logging. |
| M3-01 | Freeze report, simulated holdings and activation revision | Frozen inventory, unregistered state and revisions are covered. |
| M3-02 | Package the Chinese template and initial candidate actions | Two evidence classes, quantities and risk templates are covered. |
| M3-03 | Restrict model choices to eligible candidates | Choice boundaries hold. See [F15](#f15) for contradictory notes. |
| M3-04 | Render A/B deterministically and validate locally | Section A semantics passed. See [F15](#f15) for section B consistency. |
| M3-05 | Confirm candidates, submit proposals and prepare transfer | Confirmation, submit and transfer checks exist. See [F03](#f03), [F04](#f04) for source dependencies. |
| M3-06 | Extend ordinary and risk rules behind a separate release gate | See [F01](#f01) for the half-position A2 prerequisite. |
| M4-01 | Check simulated holdings, select candidates and confirm the outbound preview | Candidate confirmation can be revoked. See [F02](#f02) for copied input. |
| M4-02 | Show A/B, rule evidence and transfer confirmation | Only A transfers. See [F02](#f02) for subsequent cap edits. |
| M4-03 | Compare semantics between extraction, preview and save | Rule matching works. See [F02](#f02) for edits during extraction. |
| M4-04 | Revalidate and atomically save provenance with drafts | Atomic traced saves and manual compatibility passed. See section 4. |
| M4-05 | Connect initial proposals to drafts and preserve manual input | The three user-triggered calls and disabled draft flow passed. |
| M4-06 | Verify ordinary trade extension and gate release scope | Ordinary scenarios passed. See [F01](#f01) for dependency after reversal. |
| M5-01 | Add verified company, financial and news providers | Six endpoints have mocks. See [F11](#f11), [F14](#f14) for TTL and fallback. |
| M5-02 | Check both contracts and builds per batch and repeat in full | Both generated profiles, handoffs, types and frontend tests passed. |
| M5-03 | Verify concurrent operations, invalidation and recovery | Joint checks miss the timing of [F03](#f03), [F04](#f04), [F05](#f05), [F06](#f06), [F11](#f11), [F19](#f19). |
| M5-04 | Rehearse batch disablement, compatible startup and re-upgrade | Historical and current wheels passed. See [F09](#f09) for per-target shutdown failure. |
| M5-05 | Publish user guidance and acceptance evidence | Bilingual delivery and registers exist. Add evidence for counterexamples before closure. |

<a id="criteria"></a>
## 4. Acceptance decisions and limits

| Criterion | Decision and earlier review references |
|---|---|
| V01 | R09 · Normal cold start and installation have evidence. Retest [F10](#f10). |
| V02 | R02 / R03 / R09 · Observation times and the 5/8, 20%, `HOLD/35` baseline passed. Retest [F08](#f08), [F10](#f10), [F13](#f13), [F14](#f14). |
| V03 | Retain strict comparisons in A. Retest [F15](#f15) for B. |
| V04 | R01 / R03 / R04 · Quantity and choice limits hold. Add semantic checks for [F08](#f08), [F15](#f15). |
| V05 | R04 / R05 · Binding changes and duplicate confirmations are covered. Retest [F02](#f02) and downstream effects of [F03](#f03), [F04](#f04). |
| V06 | R01 / R05 · No new blocker for model timeout, restart and monitoring progress. |
| V07 | R01 · Ledger isolation is covered. Retest outbound data and logs in [F07](#f07), [F16](#f16). |
| V08 | R05 · No new blocker for both contracts, disabled research or original manual entry. |
| V09 | R01 · Hold ordinary trades pending the reversal case in [F01](#f01). |
| V10 | R10 · Formula and 10000 / 10001 bar limits passed. Retest [F12](#f12) and market revision in [F04](#f04). |
| V11 | R06 · Retest [F05](#f05), [F06](#f06), [F09](#f09), [F17](#f17), [F18](#f18). |
| V12 | R06 · Normal independent switches passed. Retest failure and fallback in [F06](#f06), [F09](#f09), [F14](#f14). |
| V13 | R11 · Restart at 899 seconds plus 1 second passed with defaults. Retest [F11](#f11). |
| V14 | R07 / R11 · Retest [F03](#f03), [F04](#f04), [F11](#f11), [F19](#f19) through production writers. |
| V15 | R07 / R11 · Coalescing passed for fixed inputs. Retest revisions and degradation in [F04](#f04), [F11](#f11), [F19](#f19). |
| V16 | R08 · Isolated copies, both startup paths, retained writes and deduplication passed. |
| V17 | R11 · Keep batch records. Rerun each affected batch after fixes, then repeat integrated acceptance. |

**Boundaries outside the issue count**

- `stock_basic` uses actual collection time. A directory fetched at 16:00 is a `FUTURE_OBSERVATION` for the 15:00 close. This endpoint alone cannot guarantee historical name coverage. Check dated `namechange` data or imports. Retain the rule against backdating.
- After a model change, stale requests retaining `researchImportId` or `extractionId` were rejected. Without either ID the original manual API can create an unlinked `DRAFT`. Treat linked imports and independent manual text separately in audit records.
- The [earlier joint report](../../docs/verification/option2.md) measured proposal body loads falling from 20 to 1 and P95 increasing from 34.657 ms to 37.881 ms. Those earlier results do not establish end-to-end acceleration. Measure synchronous revision checks in `market_data/series_store.py` and `web/research_lifecycle.py` separately.
- The [pilot register](../../docs/verification/option2-pilots.md) still lacks live market and supplement grants, model cost and quality, provider acceptance and recipient confirmation for seven channels. No deployment occurred. Archived wheels were checked locally. They are outside Git and a new environment needs the matching artifacts.

<a id="checks"></a>
## 5. Verification in this review

| Scope | Result |
|---|---|
| Python 3.14.7 · pytest 9.1.1 | The integrated group with current-build migration and backup passed 1414 cases in 522.03 seconds. 1 Starlette `TestClient` and `httpx` deprecation warning. |
| 0032 / 0033 | Archived wheels verified per section 4 of the [rollback guide](../../docs/operations/option2.md). Both startup paths succeeded. 14 cases passed. |
| OpenAPI | Production v2 and compatibility v1 `--check` found no drift. 121 projection and snapshot cases passed. |
| Vue 3.5.41 · Node.js 24.13.1 | Type checking and both builds passed. 2181 unit tests across 118 files and 40 Playwright cases passed. |

Groups overlap and are not additive. These are existing suite results. The new counterexamples were targeted probes and have not been added to the suite. Historical archive tests across the entire repository were outside scope. GitHub returned no commit statuses and no open PR for this branch. This assessment uses local evidence.

### 5.1 Rerun existing checks

Use the project virtual environment under `trade-plan-monitor/`. The commands read the last group of paths from the English acceptance record at the same commit and append migration and backup checks. Verify historical packages in a separate PowerShell session per the rollback guide. Browser tests use pinned Chrome. Production certification tests require hard links within temporary directories.

```powershell
$report = Get-Content -Raw -Encoding utf8 docs/verification/option2.md
$groups = [regex]::Matches($report, '(?ms)^Invoke-OptionTwoChecks -Cases @\(\r?\n(.*?)^\)')
$cases = @([regex]::Matches($groups[-1].Groups[1].Value, '"(tests/[^"]+)"') | ForEach-Object { $_.Groups[1].Value })
if ($cases.Count -ne 65) { throw "Unexpected selector list" }
$cases += 'tests/integration/test_sqlite_backup.py', 'tests/integration/test_option2_migration.py'
$base = ".pytest_cache/review-" + [guid]::NewGuid().ToString("N")
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short @cases
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$projections = Get-ChildItem tests/contract -Filter 'test_*projection.py' -File | Select-Object -ExpandProperty FullName
.\.venv\Scripts\python.exe -B scripts/generate_frontend_types.py --check
if ($LASTEXITCODE) { exit $LASTEXITCODE }
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -m "not live" -q --tb=short @projections tests/integration/test_openapi_snapshot.py
if ($LASTEXITCODE) { exit $LASTEXITCODE }
Set-Location web
npm run type-check
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm run build:legacy-test
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm run build
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm test -- --run --reporter=dot
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm run test:e2e -- research-report.spec.ts condition-plan.spec.ts chart-series.spec.ts symbol-detail.spec.ts legacy-maintenance.spec.ts notification-targets.spec.ts accessibility.spec.ts research-import.spec.ts alerts.spec.ts index-close-display.spec.ts option2-isolation.spec.ts
Set-Location ..
```

### 5.2 Where to add regression cases

Use these fixtures to reproduce the timing in section 2. Running the existing tests alone does not inject these changes.

| Cases | Suggested fixtures and assertions |
|---|---|
| [F01](#f01) / [F15](#f15) | Use `_chain` and `_approved_plan(600, "COMPLETE")` in [ordinary flow](../../tests/integration/test_research_ordinary_flow.py) for reversal. In [render tests](../../tests/unit/research/test_render.py) compare notes with each action set. |
| [F02](#f02) / [F14](#f14) | Mount `PlanWorkbench` with [import fixtures](../../web/tests/unit/researchImportFixture.ts). Pause polling and inspect actual request bodies and save counts. Test fallback with [workspace cases](../../web/tests/unit/researchWorkspace.spec.ts). |
| [F03](#f03) / [F04](#f04) / [F19](#f19) | Use [series fixtures](../../tests/unit/research/test_series_store.py) for a pre-publication write, production factor callback and identical calendar insertion. Compare source rows, `sourceRevision`, `publishedRevision` and `seriesHash` each time. |
| [F05](#f05) / [F06](#f06) / [F09](#f09) / [F16](#f16)–[F18](#f18) | Inject disablement, source changes and write failure through `Scenario` in the [delivery fixture](../../tests/integration/notification_fixture.py). Count mail bodies, HTTP requests and attempts. Inspect cursors and logs. |
| [F07](#f07) / [F08](#f08) / [F13](#f13) | Use the [mock report client](../../tests/integration/research_report_fixture.py) and [import sample](../../tests/fixtures/research/supplement.json). Change `company.board`, set an admissible date and add a same-symbol summary. Check diagnostics, preview, mock transport and persisted report separately. |
| [F10](#f10) / [F11](#f11) / [F12](#f12) | Change the missing date, TTL and query endpoint in [market composition](../../tests/integration/test_research_market_access.py), [restart tests](../../tests/integration/test_cache_sqlite.py) and the [chart API](../../tests/integration/test_chart_series.py) respectively. |

### 5.3 Fix order

1. Address [F01](#f01)–[F08](#f08) across simulation, market data, delivery and model boundaries in parallel. Capture each failing scenario before the fix and retain existing assertions.
2. Add [F10](#f10)–[F14](#f14) and [F19](#f19) for evidence and charts, [F09](#f09) and [F16](#f16)–[F18](#f18) for delivery and [F15](#f15) for proposals. Check disablement, restart and historical views per batch.
3. Retest the affected V criteria in section 4, rerun M5-02 through M5-04 and append the new build, failing cases, fix commits and measured outcomes to M5-05. Preserve previous evidence and obtain separate authorization for live pilots.
