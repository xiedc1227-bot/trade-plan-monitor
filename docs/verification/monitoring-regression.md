# Monitoring regression checks

[简体中文](monitoring-regression.zh-CN.md)

## Official close and restart

- Check the exchange session, adjusted daily bars, adjustment factors and the five preceding volume observations. A missing or unverified input must leave the result pending.
- Verify that a close before activation cannot create an actionable signal. Reuse an eligible completed evaluation only after verifying its inputs, ownership, inventory and risk state. Keep the original timestamp and prevent duplicate events or deliveries.

## Heartbeats and historical results

- Exercise concurrent reads when the coordinator wakes late and when it immediately schedules another step. The retry must stay within the existing deadline and recheck the complete snapshot.
- In a closed session, show the date of the last sellable quantity and distinguish the last verified risk comparison from the current cycle. Missing or conflicting evidence must keep the comparison unverified.
- In the three-page observation of at least 30 minutes, the dashboard, plan details and system health remained connected. No `AUTHORITY_CHANGED`, `WAIT_EXPIRED` or HTTP 503 was observed. This result covers the observation window only.

## Acceptance boundary

The isolated workflow checks reminder-only rules, expiry, a full simulated exit, a synthetic purchase and duplicate protection. M10-F and M10-G still require independent evidence of a natural trigger and a user-confirmed whole fill. Keep account details, request identifiers and raw evidence outside the repository.
