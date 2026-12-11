# Schema 10 盘中压力区不追限制

`pressure_no_chase` 是 Schema 10 `BUY` 规则的可选字段。它只接受 `TRADED_PRICE_TOUCH_UNTIL_CLOSE`，并要求明确的 `levels.pressure` 区间。字段缺省时，保留既有计划和草稿的存储字节及哈希。

## 来源审核

已登记的人工补充绑定原始来源字节、首个义务 ID、完整候选内容哈希、唯一归属的 `BUY` 规则及准确字段值。审核核验压力区和不追指令两部分，包含经审核的端点。字段未解决或缺少归属绑定时，该限制的来源覆盖无法通过。提取提示词将字段保留为待审核。

## 求值与启用

经验证的区间内成交触发限制，限制持续至当日交易所收盘，包含午休。盘中判定限制未触发，需要从当日开盘至求值时刻完整覆盖成交价格。五分钟 K 线和 OHLC 汇总无法证明成交价触及区间。限制在该交易日收盘时解除。

本次范围支持草稿保存、来源审核和对所提供成交观察的确定性求值。当前应用缺少这些观察所需的受信生产行情源。启用就绪检查报告 `PRESSURE_NO_CHASE_TRADE_SOURCE_REQUIRED`，即使来源审核通过，启用写入入口也会拒绝带该限制的计划。已登记的人工补充只提供该限制的来源覆盖。

## API 契约

`GET /api/v1/plan-editor-schema` 在 `buySuspensionCandidateSchema` 中返回更新后的 Schema 10 模型。两套 OpenAPI 契约都将该成员定义为 schema 字典，两套生成的 TypeScript 客户端均动态使用它。重新生成后四份产物的哈希一致。[统一计划契约](SPEC-unified-plan.zh-CN.md)
