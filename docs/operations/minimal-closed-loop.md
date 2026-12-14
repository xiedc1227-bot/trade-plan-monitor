# Operating the minimal closed loop

Use this workflow to activate a plan, receive an intraday alert and sync the monitor's holdings after a manual fill. The trading application holds the order and execution record.

## Before starting

The local `config/app.yaml` must select `ai.prompt_version: plan-extract-v14` and `ai.accept_ai_clause_treatments: true`. The coverage switch defaults to `false`. Existing versions continue to use their stored coverage rules. A live run using AI, market data or Webhook delivery requires separate authorization. Tasks 1–6 use offline development and tests.

For an authorized run, start the installed Web service from the repository and open `http://127.0.0.1:8765/plans`.

```shell
trade-plan-monitor web --config config/app.yaml --host 127.0.0.1 --port 8765
```

## Approve an ordinary plan

1. Generate the plan with the README's trade-plan generation prompt in a new conversation, supplying the prompt, the stock report and this request's inputs (actual holdings, holding cost, maximum planned holdings). Copy only the generated section A, “compact extraction source” (「A：精简提取正文」). Keep section B for human reading. [Trade-plan generation prompt](../../README.md#generic-trade-plan-prompt)
2. In **计划工作台**, paste A into **粘贴中文计划原文** and select **生成计划草稿**. This submits one v14 extraction task and automatically saves the successful result as a draft. A retryable provider error follows the configured request retry limit.
3. Read **AI 审核摘要**. **AI 判为不需监控** lists source clauses accepted as background with their reasons. **AI 补充的参数** lists proposed technical parameters, their values and reasons. **剩余阻断** identifies the clauses still requiring attention. If it shows **仍有 N 处需处理**, use **原文条件核对** to inspect the cited text and resolve the blockers. Wait for the complete summary for the saved version before approving.
4. Under **模拟仓位与技术核验**, use **选择独立操作** → **期初模拟仓位** for the initial position. On a saved draft, click **准备交易日历** to verify the previous, first eligible and next open sessions. Missing dates require authorized market data access. If the calendar is already available, registration can proceed directly. This check does not change holdings or enable monitoring. Enter the broker-confirmed opening buckets in **期初模拟CORE（股）** and **期初模拟TACTICAL（股）**, then click **确认登记期初模拟仓位**. Each amount is 0 or a multiple of 100 shares. Opening holdings are treated as fully settled. Before the first trade of the day, check the holdings and sellable quantity in the trading application. If same-day purchases are still unsettled, wait for settlement before recording the opening position. For an initialized position, verify the displayed holdings. Subsequent fills are recorded against the applicable signal.
5. Click **批准并启用**. The monitor confirms the source review for the saved version and then activates that version. An unsuccessful confirmation stops activation. If confirmation succeeded and activation failed, retrying can reuse the valid confirmation for that version. Use the activation result to verify the plan is active before relying on alerts.

## Review a close-only plan

For a first run on a new exchange, check the calendar before registering holdings. See the [M10 live acceptance procedure](m10-live-acceptance.md) for the initial checks, the first Shenzhen registration and how to record unobserved outcomes.

When v14 recognizes the section A header, it copies the cap, current holdings, core and tactical counts in shares. Only prices in yuan convert to fen. A multiple of 100 is a validity check on share counts. Keep current holdings separate from the amounts retained after an exit.

If you see `AI_POSITION_QTY_MISMATCH`, compare the source and AI values shown for each field. The compact response provides all 4 counts. The standard response provides the cap and both allocations without a separate current total. A mismatch blocks draft creation. The system leaves holdings unchanged and never rescales share counts. If the source is correct, keep it unchanged.

For a dated section A with an explicit symbol, cap and current allocation, v14 can request the compact `official-close-v1` response when every rule fits the supported close-only format. It supports strict price comparisons, optional simultaneous volume thresholds on reminders and a full exit on the next session only. Other plans continue through the standard extraction flow. A truncated response cannot create a draft. A full exit that retains shares is rejected with `AI_FULL_EXIT_TARGET_MISMATCH`.

Check the plan start separately from the exit window. `FROM_TRADING_DAY` permits monitoring from the specified day once approved and activated, until deactivation or replacement. It does not backfill confirmations before activation. The older `TRADING_DAY` still covers just one day. Extracted holdings do not initialize or change the ledger.

For a severe exit with `NEXT_EXCHANGE_SESSION_ONLY`, one qualifying official close schedules a single execution day. Check the next exchange session and the current sellable quantity. Confirm only the displayed whole quantity after a real fill. At 15:00 the old action expires even if no new close has arrived. A subsequent qualifying close can create a separate exit. No trade is sent to a broker.

## Sync the actual fill

6. With monitoring running, check the symbol, condition, side and shares in `/alerts`. The plan link also opens `#daily-operations`. If you decide to trade, place the order manually in the trading application and wait for the fill. **确认已查看（不代表成交）** only records acknowledgement. Observation reminders have no trade button.
7. For a `READY` signal, check the fixed share count against the external fill. Optionally enter **实际成交价（元）** in yuan with up to two decimal places. The normal path accepts a price within 30% of the current quote, inclusive, or uses the quote when blank. Confirm the displayed purchase or sale only once the entire quantity has filled. Check the receipt and updated holdings.

For a 500-share purchase at 39.65 yuan, confirm 500 shares at 3965 fen. A 300-share request is rejected. Replaying the same request and key returns the original receipt. Same-day purchases become sellable on the next exchange session under T+1. Each later entry requires its own signal. Historic partial fills remain recorded at their original size.

## Quantity restrictions and expiry

Click **已买入 500 股** or the corresponding sale button in the alert center, or register once on the plan page. Both refer to the same fill. Market-linked, market-exception, P2 pretrade and P3 capital signals require the full executable quantity. Risk exits use the authorized CORE plus TACTICAL amount and retain any remaining risk obligations. CORE protection, maximum holdings and version checks still apply. Normal registration requires the original execution window and must precede the 15:00 close in `Asia/Shanghai`.

## Reconcile missing and incorrect entries

Expand **核对持仓 · 暂停普通买卖提醒、漏记补录与整笔冲正** on the active plan. When holdings differ, first give a reason and pause ordinary trade alerts and confirmations. The pause persists for that symbol and preserves observations and risk alerts. Explicitly resume after checking holdings. Pause, resume and rejected requests leave inventory unchanged.

- **Missed fill**. For a 14:59 fill reported at 15:01, select the original signal and enter the actual execution time, price and reason. T+1 uses the trade date. Saved permission and quote evidence at execution must support the fill. Late registration never extends the trading window.
- **Mistaken confirmation**. Select the original receipt and give a reason. A whole reversal restores the original lots, keeps both records and invalidates the signal. Verify holdings and sellable quantities against the trading application.
- Only ordinary signals on the current version with sufficient evidence and safe reconstruction qualify. Replaced versions, dependent trades, a separate capital book, risk exits and complex policies need further review. After rejection keep the pause in place and check the signal and trade records. Avoid reinitialization, remainder fills and off-plan trades.

## Alerts and replacement

An explicit single threshold such as “1分钟最低价不高于39.80元时提醒我” uses the completed one-minute close, high or low. Each rule on each version notifies on the first match per exchange day. The alert shows the bar time, receipt time and delay. Missing minutes cannot establish a match. Five-minute and daily periods retain their meanings. Minute extremes cannot prove trades inside a tick-level interval.

Enable optional desktop notifications for the current tab in the alert center. Refreshing resets the default to off. Denied permission leaves in-app alerts available. Clicking only opens the alert page. Before replacement compare rules, retained holdings and risk obligations, then approve and activate the new version separately.

[Minimal closed-loop specification](../specifications/monitoring/SPEC-unified-plan.md#minimal-closed-loop)
