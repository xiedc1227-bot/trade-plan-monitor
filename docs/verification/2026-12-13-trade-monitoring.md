# Trade monitoring and whole-fill verification · 2026-12-13

[简体中文](2026-12-13-trade-monitoring.zh-CN.md) · [Checklist](../../tasks/todo.md) · [Operating guide](../operations/minimal-closed-loop.md)

## C1–C3 · P0 offline results

| Stage | Evidence and result |
| --- | --- |
| M01–M03 | Repaired 3 market-preparation fixture failures without suppressing checks. In the MTS-05 run, 2/2 fixed v14 responses passed extraction on the first attempt, one for each version. Both saved drafts required separate review and activation. Literal price and quantity checks, ambiguous instructions and unsupported tick requirements have negative tests. These counts describe deterministic fixtures only. |
| M04–M06 | A 500-share alert accepts only 500. Both 300 and 600 were rejected. Reading the alert left the position unchanged. The plan page and alert center share a confirmation and receipt. The same key and payload replay the original receipt. Historical partial entries never reopen. Risk exits use the quantity actually authorized. |
| M07–M08 | A 14:59 execution reported at 15:01 retained the actual trade date for T+1. A whole reversal restored the original lots and sellability. Later dependent fills, an existing capital book, stale revisions, incompatible history and missing evidence block unsafe changes. A user can pause ordinary alerts and confirmations across versions of the symbol. A rejected correction does not silently turn that pause on. |
| M09 | Fixed responses, synthetic market minutes, application APIs and isolated SQLite verified CORE 100 and TACTICAL 0 → total 600 → restart → 900 → replacement still 900 → sale of 200 → total 700, including CORE 100. The second same-day signal could use 09:45 after a 09:40 confirmation. It could not reuse 09:35 or 09:40, or use a reversed receipt. |

The browser fixture initially failed to offer the alert action because its minute rows had never been persisted. It now stores the same evidence as the runtime. The SQL writer still verifies permissions. The diagnostic test now replaces only Web assets so that the real local compression dictionary remains readable. Both API profiles project to the exact prior OpenAPI and TypeScript digests. Historical checks also verify the intervening price, expiry, coverage and history-limit extensions.

## C4 · M10 live scope remains open

No current source text was supplied in this run. The user authorized one AI extraction after supplying the text. Calls used 0/1. Activation is deferred. No external quote, Webhook, broker operation, production ledger mutation, archived response replay or new historical-market run took place. [Earlier December results](2026-12-minimal-closed-loop.md) remain separate. Live extraction, activation, observed alert, external fill, matching receipt and subsequent evaluation are unverified. Never place a real order for acceptance.

## C5–C6 · P1 and data limits

- M11 checks completed 1-minute CLOSE, HIGH or LOW against an explicit inclusive threshold. Tests cover a 10:02 match gone by 10:05, a missing minute, mixed 5-minute decisions, deduplication across restart and eligibility on another day or version. Observations have no trading or inventory effects. The UI shows the bar time and receipt delay.
- M12 uses opt-in desktop notifications for the current tab. Permission denial, reconnect, repeated events, click navigation and disable were tested using browser substitutes. Actual OS delivery remains unverified. M13 compares the proposed and current rules and carries holdings through explicit activation. Stale evaluation revisions require a refresh.
- M14 local assessment only. The [adapter](../../src/trade_plan_monitor/market_data/tushare.py) provides minute OHLC and a separate opening snapshot. The [session logic](../../src/trade_plan_monitor/market_data/sessions.py) defaults to a 12-second grace period, which does not guarantee delivery latency. Price extremes cannot distinguish a trade in a band from a jump across it. [Synthetic tick tests](../../tests/unit/test_pressure_no_chase.py) cover hits, gaps and missing coverage. Authorized tick access, completeness, ordering and actual latency remain unproven. Keep tick-dependent activation blocked.

## Verification runs

Counts overlap. Each row is an independent run. No repository-wide backend result is claimed.

| Check | Result |
| --- | --- |
| V1, V2, V4 plus market, API, extraction and readiness checks | 617 passed, 1 skipped |
| Source coverage and prompt regression after the minute source check | 626 passed, 1 skipped |
| Both API profiles and historical contract projections | 89 passed |
| V3 and all frontend unit tests | 177 passed in 7 focused files, 1933 passed in 105 files overall |
| V5 | Type check, production build and 2 Chrome scenarios passed |
| Generated types and edited files | `scripts/generate_frontend_types.py --check`, Ruff and `git diff --check` passed |

The same optional archive case requires `TPM_YUEGUI_V14_REGRESSION_ARCHIVE` and was skipped in both backend runs. FastAPI reported an existing Starlette deprecation warning. Several unit-test routers logged missing mock routes. The browser checks used a temporary database and no external service.

In each Chrome run, both views displayed the same 100-share opportunity. One scenario confirmed on the plan page, the other in the alert center. Refreshing the other page removed the action and replaying the request returned the same receipt. Closing the tabs initially produced a Windows socket reset at shutdown. The local browser fixture now uses a selector event loop on Windows. Both cases passed again without a reset.
