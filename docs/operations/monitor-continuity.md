# Monitoring continuity

## P0-1 · Check the owner

From the project root, run the following read-only command. It loads no application configuration and starts no service.

~~~powershell
.\.venv\Scripts\python.exe -B -m scripts.audit_monitor_continuity --database data/monitor.sqlite3
~~~

A missing file, a pending journal or inconsistent WAL sidecars give `UNKNOWN`. For WAL databases the normal command requires both `-wal` and `-shm`. Use `--offline-copy` only on a verified, static, checkpointed **copy** with no sidecars. Never remove sidecars. Audit output contains local symbols and dates. Keep it private.

| Exit | Status | Action |
| --- | --- | --- |
| 0 | `CLEAR` | Check the live owner, monitoring readiness and next deadline separately. |
| 1 | `ATTENTION` | Inspect the heartbeat and every date group, even if the other looks healthy. |
| 2 | `UNKNOWN` | Check the file snapshot, supported plans and calendar before drawing conclusions. |

The last committed heartbeat is `RECENT` through 90 seconds and `STALE` beyond that. Investigate `FUTURE` and `MISSING` before recovery. A recent heartbeat can coexist with blocked scheduling. A stopped process cannot emit its own warnings. This command runs once and installs no external watcher.

## P0-2 · Check due closes

The first heartbeat after admission and the first heartbeat after each new 17:05 cutoff (Asia/Shanghai) check the latest 32 calendar dates including today. The cutoff allows 5 minutes after the final scheduled attempt. A failed audit logs `CLOSE_AUDIT_FAILED` and retries after 5 minutes. Watch for `OFFICIAL_CLOSE_GAP` and `OFFICIAL_CLOSE_UNVERIFIED`.

Review `expected` for active unified close-only plans against the exchange calendar, plan eligibility and the 15:00 activation cutoff. Official attempts are scheduled at 15:20, 16:00 and 17:00. Only matching immutable evaluations count. Duplicate retries count once. For supported fixed price and volume rules the audit recomputes comparisons from the target day's certified series.

- `missing` has no matching attempt.
- `incomplete` lacks a complete verified result, including where the price basis differs.
- `late` has a verified outcome only after that session date.
- `unknownCalendar` needs calendar verification. Do not infer market days from weekdays.

Reconcile each missing day in an isolated environment with that day's official close, adjustment basis and required earlier sessions. Report unavailable inputs explicitly. Retrospective calculations cannot prove original publication time, live evaluation or delivery. Never backdate the clock or insert historical signals into the live queue.

### Historical review in System Health

Open **系统健康 → 历史收盘核对** or select **重新核对历史收盘**. `GET /api/v1/system/close-history` reads local records on demand, independently of health polling. It shows the observation time, symbol, number of due sessions and dates for missing decisions, incomplete evidence, late completions and unverified calendars. A failed read or no due sessions cannot establish complete coverage. Compare the official daily prices, volume, rules, alerts and actual holdings manually. Never replay an expired order. This view neither fetches quotes nor changes any records.

While the page is open, a new Shanghai date, the 17:05 cutoff, a new monitor generation or a changed plan binding triggers a fresh read on the next observation. Ordinary heartbeats do not trigger history scans.

## P0-3 · Restore safely

Preserve the last heartbeat and service logs before restarting. Check configuration, provider permissions, calendar coverage and the existing [120-hour admission policy](../specifications/monitoring/SPEC-runtime-recovery.md). Back up the database before an authorized deployment. A stale heartbeat alone does not authorize a restart.

The scheduler drops stale jobs and rechecks dependencies on safe wake or when work crossed a close slot. Due permission probes retain priority when no close was crossed. Look for `SCHEDULE_WAKE_INTERRUPTED`, `SCHEDULE_CLOSE_INTERRUPTED` and `SCHEDULE_WAKE_RECOVERED`. Investigate `PREVIOUS_HEARTBEAT_STALE`, `NEEDS_RESTART` and `MARKET_DEADLINE_REVIEW_UNAVAILABLE`. Clock rollback, a date jump of more than 2 days while executing a job or an observed sleep beyond 120 hours require review.

Recovery uses the existing latest eligible close and risk maintenance paths. Earlier gaps remain visible within the window. The audit grants no execution authority and sends no alerts. Verify the live plan, inventory, completed close, alert ledger and next deadline after recovery.

### Review an interruption over 120 hours

The first pause records `INTERRUPTED_MONITOR_PAUSED` for the exact heartbeat. A clock correction alone cannot release the pause. Explicit confirmation records `INTERRUPTED_MONITOR_REVIEWED`.

When the last committed owner heartbeat is more than 120 hours old and any plan remains active, startup pauses monitoring with `BLOCKED` and `INTERRUPTION_REVIEW_REQUIRED`. The enabled plans, positions, pending closes and queued alerts stay intact. Local reads remain available. The heartbeat does not advance. Repeated restarts cannot clear this pause. If the running process wakes after sleeping for over 120 hours, stop safely and restart to enter this check.

1. Open **系统健康 → 中断后人工复核**. The page previews the interruption via `GET /api/v1/system/interruption-review`. Compare active plans and recorded holdings with the trading client. Review **历史收盘核对** for gaps and unverified dates, then check for expired trade instructions. If anything differs or cannot be verified, leave monitoring paused. Stop here for read-only inspection.
2. Once connected and verified, check the confirmation box and select **确认已复核**. The page submits `POST /api/v1/system/interruption-review`. This writes an audit record only. It cannot resume monitoring, change holdings, erase a gap or authorize a past trade.
3. On the same calendar day in `Asia/Shanghai`, stop safely and restart to recheck admission. Preview and confirm again after a day change or a change to the heartbeat, plan revision or position revision. Verify readiness, data access, the latest eligible close and next deadline independently.

Exactly 120 hours still permits ordinary recovery checks. No active plans means no long-interruption confirmation. A missing, corrupt or future heartbeat requires separate investigation. The legacy invalidation workflow is only for missing heartbeat records with active plans. Previously invalidated versions stay invalid.

## P1-1 · Read history during an authorization failure

Both market transports classify an exact business code `40101` (integer or string) on HTTP 2xx as `BLOCKED_PERMISSION`. If reference refresh is denied at startup, the Web process can keep serving local history and heartbeats. Monitoring stays `DEGRADED` and read-only. The v2 overview and health page report `BLOCKED` with `PERMISSION_DENIED`. A separate daily-bar or adjustment-factor denial appears under `provider:stock:daily` for affected plans. Check the scope and its next retry time.

While reference authorization is blocked, startup skips close evaluation and pending delivery. Recording a manual fact cannot trigger a daily re-evaluation while calendar or daily-bar access is denied. Manual records remain distinct from monitoring authority. Preserve permission checkpoints. After authorization returns, verify the permission probe, reference refresh, recovery and current plan evidence. A heartbeat or a cached close alone cannot establish readiness. Use an authorized restart for changed credentials. Unclassified startup failures still surface.

## P1-2 · Open saved plans without AI

The workbench reads `GET /api/v1/ai-runtime` independently. A pending request, HTTP 503, invalid configuration or no usable provider disables new extraction. Saved versions, source text, inventory and readiness remain accessible when their own reads succeed. Choose **重新读取 AI 配置** to replace even a pending request without reloading the plan or losing edits. Failures of the plan reads remain visible. A read-only browser check of a condition plan needs the non-persisting `POST /api/v1/plan-review-previews` in addition to reads.

## Offline regression

~~~powershell
.\.venv\Scripts\python.exe -B -m pytest -q -m "not live" tests/unit/test_close_gaps.py tests/integration/test_close_coverage.py tests/integration/test_monitor_continuity.py tests/integration/test_runtime_crossed_market_deadline.py tests/integration/test_completed_close_restart.py
.\.venv\Scripts\python.exe -B -m pytest -q -m "not live" tests/unit/test_market_auth_response.py tests/integration/test_authorization_standby.py
.\.venv\Scripts\python.exe -B -m pytest -q -m "not live" tests/integration/test_runtime_plan_expiry.py tests/integration/test_runtime_liveness.py
npm --prefix web run type-check
npm --prefix web test -- --run tests/unit/runtimeOverviewStatus.spec.ts tests/unit/PlanWorkbenchCoverage.spec.ts tests/unit/usePlanWorkspaceConcurrency.spec.ts
~~~
