# Option 2 · Pilot register

2026-12-20 (UTC+8) · `feat/quantdinger-m0-infrastructure` · `08df9e4165e0` · V17 / R11

**No live pilot has run.** This register preserves offline readiness evidence by batch. The original records cover the features available at the time. M5 checked switches, contracts, failure recovery and rollback on the candidate. See [integrated acceptance](option2.md). Repeat affected checks before piloting a different build, account, grant or destination.

## 1. Batch readiness

Each row includes V08, V12 and V17. Migrations also require V16. The candidate was checked with the M5-02 through M5-04 commands in [section 4 of integrated acceptance](option2.md#commands). Keep undelivered features disabled.

| Batch and earliest prerequisite | Original record and build | Offline result |
|---|---|---|
| L1 · M0-09 | [M0](quantdinger-m0.md) `1c9124af` | V13–V15 passed for cold reads, expiry, disablement, bypass and restart. |
| Enhanced charts · M1C-06 | [M1](quantdinger-m1.md) `af61fc40` / [M1C](quantdinger-m1c.md) `3ffb7b51` | V01, V10, V14 and V15 passed. The original minute chart survived disablement. |
| Reports · M2-06 | [M2](quantdinger-m2.md) `2fd2928a` | V01–V02, V05–V07, V10, V14 and V15 passed for frozen evidence, model requests, timeouts and restart. |
| First 5 channels · M2N-11 | [M2N](quantdinger-m2n.md) `ca180f88` | V06, V07 and V11 passed. No misdelivery after rebinding or shutdown. |
| Severe risk and alert drafts · M4-05 | [M3](quantdinger-m3.md) `30ed5df8` / [M4](quantdinger-m4.md) `0d2bb0bb` | V01–V07, V14 and V15 passed. Transfer produced disabled drafts only. |
| Telegram / Discord · M2N-12 | [M2N](quantdinger-m2n.md) `d7e6bb0d` | Repeated delivery checks and V11. Independent revocation without backfill passed. |
| Ordinary trades · M4-06 | [M4](quantdinger-m4.md) `0d2bb0bb` | Repeated draft checks and V09. Execution passed on isolated simulated ledgers only. |
| Supplemental data · M5-01 | [M5-01](option2-sources.md) `a37c2b22` | V02 and V13–V15 passed. Explicit grants, no automatic fetch after expiry or restart. |

## 2. Authorization and delivery evidence

No live calls were authorized. Keep them disabled. Mock market SDK checks covered cold start and denial. See the [source record](option2-sources.md) for the 6 mock endpoints. Models used simulated transports. Live market availability, supplement timeliness, model quality, cost and latency are unverified.

| Channel | Mock | Provider accepted | Test recipient confirmed |
|---|---|---|---|
| `WEBHOOK` | Passed | Unsent | Unconfirmed |
| `FEISHU` | Passed | Unsent | Unconfirmed |
| `DINGTALK` | Passed | Unsent | Unconfirmed |
| `WECOM` | Passed | Unsent | Unconfirmed |
| `EMAIL` | Passed | Unsent | Unconfirmed |
| `TELEGRAM` | Passed | Unsent | Unconfirmed |
| `DISCORD` | Passed | Unsent | Unconfirmed |

After separate approval, append date, build, scope, masked target and revision, synthetic message ID, attempts, provider receipt and recipient feedback per batch. Record one symbol and available dates for market data. Record model binding, usage, elapsed time, discrepancies and `DRAFT` state. End the pilot there without activation or execution.
