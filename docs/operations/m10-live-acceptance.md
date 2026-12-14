# M10 · Live acceptance for a Shenzhen plan

[简体中文](m10-live-acceptance.zh-CN.md) · [Operating guide](minimal-closed-loop.md) · [Extraction evidence](../verification/2026-12-minimal-closed-loop.md)

## 1. Baseline and data retention

**Resume P0-5 from the saved draft.** As of 2026-12-14 at 21:03 Asia/Shanghai, open the local `offline-audit.json` and use its `version` field to find the saved draft in the workbench. [The live check](../verification/2026-12-minimal-closed-loop.md) verified the draft and `SZSE` calendar. Skip another extraction or manual copy for this source. The opening position is unknown. Recheck M10-A and the applicable dates in M10-C, then reconcile the settled position before registration. Activation requires separate approval.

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

## 4. Expected outcomes and closure

- Rule 1 confirms on a single official close strictly below its threshold. Confirm the risk state first. A whole-position exit can become actionable only during the next exchange session with verified tradability, quotes and sellable shares. The alert action reads **已风险减仓 N 股**. It expires at 15:00 with no carryover. If there is no fill, verify unchanged holdings.
- Rule 2 is reminder-only on a strict lower close. A close below the rule 1 threshold also meets rule 2. Check both outcomes separately. Rule 3 needs a strict higher close and volume at least 1.5 times the mean of the prior 5 sessions, excluding today. Neither reminder offers a trade. There is no buy rule.
- Record the version ID, observation time, expected and actual outcomes, event ID, receipt ID if any, inventory before and after, and the next evaluation. Keep missing real triggers and fills pending under C4. Rehearse the buy path and forced expiry only in isolation. Never trade for acceptance.
- Leave the plan in the user’s chosen state. **停用当前计划** supersedes the version and can be blocked by a pending official close. Stopping the process does not deactivate a plan.
