# M10 · Live acceptance for a Shenzhen plan

[简体中文](m10-live-acceptance.zh-CN.md) · [Operating guide](minimal-closed-loop.md) · [Extraction evidence](../verification/2026-12-minimal-closed-loop.md)

## 1. Baseline and data retention

**After M10-E.** Continue with M10-F when a rule triggers naturally. Reuse the verified version without repeating extraction, registration or activation. Only proceed to M10-G after the user has independently completed the matching whole trade. See the [monitoring checks](../verification/monitoring-regression.md).

**Baseline before P0-5.** Keep the existing database. The table records the read-only check of `data/monitor.sqlite3` relative to the project root on 2026-12-14 before the workbench saved the draft. Recheck the actual service database before further writes.

| Check | Finding | Action |
| --- | --- | --- |
| Plan history | 3 drafts and 1 superseded version across the database. No active plan. The 2026-12-07 draft for the same symbol is unconfirmed and has a different source hash. | Keep all versions. Identify the new candidate by source hash and version ID. Never approve by symbol alone. |
| Holdings and signals | No daily position, trade, signal, risk or evaluation for this symbol. No pending official close or alert in the database. | Treat the position as unknown until verified. Compare with the trading application before registration. |
| Current source | The successful extraction dated 2026-12-14 exists in private files. No matching source or plan ID in the database. | Keep the A text, response, result and coverage evidence. The old draft does not represent this plan. |
| Calendar | Only `SSE` is stored. No `SZSE` rows. | Resolve the calendar dependency in step 2. A new empty database has the same problem. |

Before live writes, use a verified SQLite online backup and check `PRAGMA integrity_check`. Never delete the database, WAL files, audit records, old alerts or backtests to prepare this case. If later checks find unexplained test holdings or unresolved risks, stop and reconcile. Use a separate temporary database with simulated data and external delivery disabled for destructive tests, forced signals and duplicate submissions.

## 2. Prepare the first Shenzhen position

The current initialization path in [daily_accounting.py](../../src/trade_plan_monitor/state/daily_accounting.py) needs an open session for the symbol’s exchange on or after the registration date. Otherwise it raises `TRADING_CALENDAR_MISSING`. [production.py](../../src/trade_plan_monitor/runtime/production.py) normally refreshes `SSE` and the markets of eligible active plans. A saved draft alone does not trigger a Shenzhen refresh.

On the saved draft, select **模拟仓位与技术核验 → 期初模拟仓位 → 准备交易日历**. This action is separate from registration and activation. The service derives the exchange from the saved version. A verified local calendar returns `CACHE`. If it is incomplete, clicking the button requests only the exchange calendar and returns `PROVIDER` on success. Ensure market access is authorized first.

Check `SZSE`, the Shanghai registration date, the previous open session, the first open session on or after that date and the following session. On a conflict or missing data, stop and inspect the provider and calendar in `/system`. Never substitute `SSE` or guessed dates. Recheck after changing versions or crossing midnight. The ordinary reference refresh continues after activation.

## 3. Execute and record

All times use `Asia/Shanghai`. Keep live AI, live market access, activation and external notifications within their respective permissions. Starting the Web runtime may contact the market provider. Use the in-app alert center for this test.

**Isolated rehearsal before live use.** In a temporary database, replay the saved response with simulated quotes and a test clock. Check the workbench and alert center for the following cases.

- At a price threshold, the corresponding strict comparison fails. Above the rule 3 threshold, test just below and exactly at the volume threshold. A reminder never changes holdings.
- Trigger a full exit and split the test into two independent runs. In the first, confirm the simulated full fill once, refresh, and verify the position is zero and the same signal cannot be used again. In the second, leave the signal unfilled through 15:00, then verify unchanged holdings and no carryover.
- Use a separate synthetic buy plan to check the full buy quantity and next-session sellability. Keep all rehearsal results separate from C4 live evidence.

| Step | Action | Pass condition |
| --- | --- | --- |
| M10-A | In `/system`, check the running service, next poll, calendar, data access and recovery backlog. In `/plans`, confirm the baseline again. | No competing active version or pending action. The service is running. Record any missing exchange calendar for M10-C and resolve other blocking dependencies. |
| M10-B | For a complete Web test, use the exact current A text in `/plans` after obtaining fresh AI authorization. Leave B local. The configured `max_retries=2` permits up to 3 attempts. For a single-call limit, use a separate run configuration with 0 retries. | Reopen the saved draft by version ID. Check all 4 quantities, 3 rules, effective date, 17 source clauses and 0 unresolved blockers. Do not repeat an extraction if the identical saved version exists. |
| M10-C | Prepare the calendar as described in step 2. Check that actual holdings, allocation and sellable quantity still match A. Before the first trade, register the opening CORE and TACTICAL quantities once. The system treats both as settled. | The total, each bucket and sellable amounts match after refresh. If unsettled shares or a mismatch exist, stop. Never initialize over an old position. |
| M10-D | After the user approves activation, select **批准并启用** for the reviewed version. | Read back the exact active version, activation time and next evaluation. A read-only service cannot pass this step. Start observation only after both inventory and inputs are verified. The source start date does not authorize backfilling earlier closes. |
| M10-E | Observe an eligible official close. Default attempts are 15:20, 16:00 and 17:00. Record the actual data time, receipt time, closing price, volume and prior 5 sessions. | Each rule has a verifiable outcome. Missing data stays pending. A completed negative evaluation proves only the negative case. |
| M10-F | On a natural trigger, check `/alerts`, the relevant version, time, direction, quantity and expiry. Record when the user sees the alert. | Acknowledgment alone leaves holdings unchanged. A generated event without a visible alert does not pass delivery. |
| M10-G | Only after the user independently completes the matching whole trade in the trading application, confirm it once on the current alert or plan page. | One receipt, matching position change, no duplicate action after refresh. Check the next evaluation against the updated position. No actual fill means no confirmation. |

**Without another AI call.** A separate manual candidate can be reviewed through `POST /api/v1/plan-drafts` with the unchanged source, draft, daily mapping and `extractionId=null`. Local comparison found 17 obligations and 0 issues for `HUMAN`. This was a read-only check. No candidate was saved. This route tests downstream operation only. A private `result.json` alone cannot supply a server-recorded AI extraction ID.

### M10-D readback for plans that only use official closes

- Refresh monitoring readiness several times within the same background task. Small variations in displayed wall-clock deadlines must leave the result stable. The server compares the original monotonic deadlines. A task change, expiry, or a change in plan or inventory still requires a fresh read.
- On the dashboard and stock detail page, check the date, unadjusted official close, share volume and difference from each fixed close threshold. The v2 `closeOverview` uses `lastSession`, `latestClose`, `priceLevelsFen` and `nextJudgment`. If the latest session is missing, the page identifies the gap and dates any earlier quote. A missing quote does not suppress the schedule.
- A page read uses existing facts only. During quiet periods the running service can fetch a missing official bar in the background and cache it in memory. Display data cannot complete an evaluation, generate an alert, change a position or authorize a trade. A quote from before activation remains historical even when it crosses a threshold.
- On restart, compare each session close with both the plan start and the actual activation of this version. Activation at 15:00 Beijing time includes that close. Later activation excludes it, even during a retry slot. Earlier bars may supply volume history. They cannot confirm risk or create reminders. A stale failed attempt from before activation remains in the audit trail and does not block readiness. Previously confirmed risk still requires follow-up.
- For a completed risk and reminder close, record the version, activation revision, session, original evaluation time, cutoff, holdings and alert count before a planned restart. After restart the process generation changes. A successful check of the original record, holdings, risks, complete daily window and adjustment factors restores `CURRENT` and `READY 1/1` for that same close. Check the original time on the dashboard, plan detail and system health pages. A retry must preserve the judgment and delivery count. Verify notification delivery separately.
- If the evidence is incomplete or has changed, treat the result as historical and read-only. Do not remove the record, register inventory again or reactivate the plan to clear `0/1`. Check the next scheduled attempt. The previous day's evidence cannot certify today. Confirmed next-session exits still require their execution and expiry checks.
- For a fixed-close plan with a five-session volume comparison, verify the first eligible session and five preceding bars. Recovery also needs every eligible session since that first close within the history limit. Verified full-day suspensions do not count as volume bars. Missing required bars or conflicting adjustment factors in this window block the decision. Record the failing stage and provider error code without exposing credentials.
- Inspect `dataBlockers` for the target session. `DAILY_CALENDAR_GAP` indicates missing or disconnected calendar coverage. `DAILY_TARGET_BAR_MISSING` means the response lacked the target close, with no conclusion about provider publication. `DAILY_HISTORY_BAR_MISSING` identifies a gap in the required history. `DAILY_BAR_RESPONSE_INVALID` indicates a malformed response or an invalid session sequence.
- For adjustment factors, distinguish `DAILY_QFQ_FACTOR_MISSING`, `DAILY_QFQ_FACTOR_INVALID` and `DAILY_QFQ_FACTOR_UNAVAILABLE` (request failure). Daily service unavailability retains `DAILY_QFQ_PROVIDER_UNAVAILABLE`. Preserve the original uncertainty of older `DAILY_SESSION_OR_BASIS_UNVERIFIED` records. Never infer a negative condition or a fill from missing data.
- Compare the target and actual assessment with the process status and each rule's delivery record. A healthy queue or an increase in the live list counter cannot establish receipt. If a risk expired, confirm the original date and the one-session window. When the execution date is absent, use the exchange calendar, never the next calendar day.
- Check the next eligible session against the exchange calendar and actual activation time. Beijing time 15:00 is the close. The first scheduled attempt is 15:20, with 16:00 and 17:00 available for retries. A completed close skips further retries. Missing calendar coverage leaves the estimate unavailable. The service wake-up interval of up to 30 seconds is independent of these attempts.
- Deploy the built v2 frontend and matching service together during maintenance. After restart, reload the page and compare the active version and holdings with the last readback. Do not reactivate the plan or repeat opening inventory registration.

## 4. Expected outcomes and closure

- Rule 1 confirms on a single official close strictly below its threshold. Confirm the risk state first. A whole-position exit can become actionable only during the next exchange session with verified tradability, quotes and sellable shares. The alert action reads **已风险减仓 N 股**. It expires at 15:00 with no carryover. If there is no fill, verify unchanged holdings.
- Rule 2 is reminder-only on a strict lower close. A close below the rule 1 threshold also meets rule 2. Check both outcomes separately. Rule 3 needs a strict higher close and volume at least 1.5 times the mean of the prior 5 sessions, excluding today. Neither reminder offers a trade. There is no buy rule.
- Record the version ID, observation time, expected and actual outcomes, event ID, receipt ID if any, inventory before and after, and the next evaluation. Keep missing real triggers and fills pending under C4. Rehearse the buy path and forced expiry only in isolation. Never trade for acceptance.
- Leave the plan in the user’s chosen state. **停用当前计划** supersedes the version and can be blocked by a pending official close. Stopping the process does not deactivate a plan.
