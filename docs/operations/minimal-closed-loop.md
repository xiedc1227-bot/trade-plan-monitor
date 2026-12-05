# Operating the minimal closed loop

Use this workflow to activate a plan, receive an intraday alert and sync the monitor's holdings after a manual fill. The trading application holds the order and execution record.

## Before starting

The local `config/app.yaml` must select `ai.prompt_version: plan-extract-v14` and `ai.accept_ai_clause_treatments: true`. The coverage switch defaults to `false`. Existing versions continue to use their stored coverage rules. A live run using AI, market data or Webhook delivery requires separate authorization. Tasks 1–6 use offline development and tests.

For an authorized run, start the installed Web service from the repository and open `http://127.0.0.1:8765/plans`.

```shell
trade-plan-monitor web --config config/app.yaml --host 127.0.0.1 --port 8765
```

## Approve an ordinary plan

1. Generate the plan with the README's reusable prompt. Supply the stock report, actual holdings, holding cost when available, and maximum planned holdings. Copy only the generated section A, “compact extraction source” (「A：精简提取正文」). Keep section B with the research materials. [Reusable trade-plan generation prompt](../../README.md#reusable-trade-plan-generation-prompt)
2. In **计划工作台**, paste A into **粘贴中文计划原文** and select **生成计划草稿**. This submits one v14 extraction task and automatically saves the successful result as a draft. A retryable provider error follows the configured request retry limit.
3. Read **AI 审核摘要**. **AI 判为不需监控** lists source clauses accepted as background with their reasons. **AI 补充的参数** lists proposed technical parameters, their values and reasons. **剩余阻断** identifies the clauses still requiring attention. If it shows **仍有 N 处需处理**, use **原文条件核对** to inspect the cited text and resolve the blockers. Wait for the complete summary for the saved version before approving.
4. Under **模拟仓位与技术核验**, use **选择独立操作** → **期初模拟仓位** for the initial position. Enter the broker-confirmed opening buckets in **期初模拟CORE（股）** and **期初模拟TACTICAL（股）**, then click **确认登记期初模拟仓位**. Each amount is zero or a multiple of 100 shares. Opening holdings are treated as fully settled. Before the first trade of the day, check the holdings and sellable quantity in the trading application. If same-day purchases are still unsettled, wait for settlement before recording the opening position. For an initialized position, verify the displayed holdings. Subsequent fills are recorded against the applicable signal.
5. Click **批准并启用**. The monitor confirms the source review for the saved version and then activates that version. An unsuccessful confirmation stops activation. If confirmation succeeded and activation failed, retrying can reuse the valid confirmation for that version. Use the activation result to verify the plan is active before relying on alerts.

## Sync the actual fill

6. With monitoring running during the trading session, inspect the alert in `/alerts`. For a trade signal, use **查看计划（模拟须核验当前状态）** to open the bound version at `#daily-operations`. Check the current execution authority. If you decide to trade, place the order manually in the trading application and wait for the fill. **确认已查看（不代表成交）** records acknowledgment only. A reminder-only condition has no fill to register.
7. For a READY signal, enter **实际成交价（元）** in yuan (up to two decimal places) and **实际成交数量（股）** in shares. The price may be blank to use the current quote. A supplied price must be within 30% of that quote, including the endpoints. For an ordinary-plan ordinary signal, use positive whole lots of 100 shares up to the executable quantity. Click **已在交易软件买入，同步 {qty} 股** or **已在交易软件卖出，同步 {qty} 股** according to the fill. Check the receipt and the updated holdings against the trading application.

For example, a 300-share ordinary signal filled for 200 shares at 39.65 yuan is recorded as 200 shares at 3965 fen. The signal is consumed and the remaining 100 shares lapse. A retry of the same request with the same idempotency key returns the original receipt. Same-day purchases become sellable on the next exchange session under T+1.

## Quantity restrictions and expiry

Market-linked, market-exception, P2 pretrade and P3 capital signals keep their full executable quantity locked and permit entry of the actual execution price. A risk exit uses the existing **确认一次模拟风险减仓{qty}股** control for the complete authorized quantity. CORE protection, maximum holdings, version binding and session expiry still apply. Register the fill within the signal's execution window and before the 15:00 close in `Asia/Shanghai`. The workflow does not provide after-close or off-plan fill registration.

[Minimal closed-loop specification](../specifications/monitoring/SPEC-unified-plan.md#minimal-closed-loop)
