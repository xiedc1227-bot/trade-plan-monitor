# PMA-T13 X02 只读准入差距

BUY、SELL 和双收盘风险使用同一份完整的 Schema5 合成候选。留存的 X02 原文是构造验收案例，预期仍为 `PASS_FOR_HUMAN_REVIEW`。三项离线证据均返回 `PARTIAL_OFFLINE` 和 `authority_granted=False`。现有准入评估返回 `BLOCKED` 和 `authority_granted=False`。 [独立原文真值](pma-t13-x02-source-truth-2026-11-26.zh-CN.md) · [验收矩阵](../specifications/monitoring/SPEC-extraction-v12-acceptance.zh-CN.md)

## 固定输入

| 输入 | SHA-256 |
| --- | --- |
| `pma-x02-source.txt` 确切 UTF-8 字节 | `de189ccc330601cdb9349f295497f388483dc847f6ee2ee9c18794b63ed11b28` |
| `pma-x02-candidate.json` 确切的规范 Schema5 JSON 字节 | `217a70f627e1250b00b45277e68a191aad904deb21cde5136eae74132ce4bbb8` |
| 候选语义内容，可执行计划与审核草稿一致 | `b6dba5654607d2e08e13888003d935308809bdbe760e7b90133c6201b64e803d` |

样本使用 `schema_version=5` 和 `execution_version=condition-plan-v1`，含一条 BUY、一条 SELL 和一条普通风险分支。三个检查共用从同一份合成计划与规则 ID 解码的计划对象。规范编解码可复现候选字节，两个合同计算的候选内容哈希相同。 [留存原文](../../tests/fixtures/plan_assurance/pma-x02-source.txt) · [固定候选](../../tests/fixtures/plan_assurance/pma-x02-candidate.json)

## 准入差距

半开区间使用留存 ASCII 原文的偏移。计数沿用现有服务端分句，每个分句对应一项 `UNRESOLVED` 义务。分组区间包含段末分隔换行，三项离线绑定在各自段末分隔符之前结束。

| 原文范围 | 义务数 | 固定候选已核验 | 剩余准入差距 |
| --- | ---: | --- | --- |
| `[0,228)` · 证券、日期与仓位 | 4 | `SSE` 的 `600000.SH`，`2026-11-02` 至 `2026-12-31` 两端均含，持仓上限 3,000 股，CORE/TACTICAL 分配未指定。 | 身份、日期、手动激活和仓位声明的正式来源证明。手动激活还需其授权流程的证据。 |
| `[228,596)` · 行情、指标与交收 | 7 | 候选声明一分钱报价单位、QFQ、单一经验证供应商、与当前报价可比、`daily-ta-v2`、MACD 至少 500 个观测、`BLOCK_UNVERIFIED` 和 T+1。BUY 使用周期 20 的 MA20，且 D 偏移为 0。 | 行情与交收声明的正式证明，包括 MA60、RSI14 观测声明及至少 500 个观测的要求。运行时还需要经认证且可比的数据、核实的市场状态和可卖持仓。 |
| `[596,1024)` · BUY | 3 | `[596,1023)` 绑定 100 股 TACTICAL、含端的 1,000–1,100 分收盘价、同一 D 的 MA20 或前 20 个交易时段量能、正式收盘与 `NEXT_EXCHANGE_SESSION_ONLY`。隔离求值使用同一认证序列、截止点和 D。缺少核实成交量时，该叶返回 `MISSING_INPUT`。前 20 个量均核实为零时，D 成交量为 0 满足，为 1 不满足。 | 嵌套关系、精确路径、数量、单次触发、执行窗口和风险或审核失效的正式来源证明。实际行动还需核实的输入及下列数量门槛。 |
| `[1024,1432)` · SELL | 4 | `[1024,1431)` 绑定 100 股 TACTICAL 及 `CURRENT_SESSION`，在同一根已完成的 5 分钟棒上判定收盘严格低于 950 分且成交量至少为前 3 根连续已完成交易棒均量的 1.5 倍，无需进入压力区。 | 同棒身份、阈值、窗口、单次触发和独立范围的正式来源证明。实际行动还需要已完成的行情棒及持仓证据。 |
| `[1432,1978)` · 价格区间与双收盘风险 | 7 | `[1432,1977)` 绑定两次已核实且严格低于 900 分的正式收盘。中间经核实停牌时取复牌后首次正式收盘。CORE/TACTICAL 保留目标为 0/0，最早在随后交易时段退出。原生求值可在更晚时段仍判为可退出，已复现并保留为未决的 `LATER_RISK_ELIGIBILITY`。候选有 0 个严重风险分支和 0 条告警规则。 | 价格区间、严格阈值、确认顺序、停复牌转换和退出范围的正式证明。`X02-R06` 涉及已确认退出义务在随后交易日无法完成时是否可延后，仍待单独确认。 |
| `[1978,2285)` · 冲突、账户与数量 | 6 | 候选声明严重风险优先于普通风险，普通 BUY/SELL 冲突时两边均拦截。构造原文未提供实际账户或成交证据。 | 冲突和数量网格的正式证明。100 股模拟网格须与已核实的官方最低买入量和递增单位取交集。持仓、可卖批次、可用现金、费用、批准及成交证据均缺失。 |

## 只读覆盖检查

使用确切服务端分句、空绑定和空补充材料，得到 **31 项 `UNRESOLVED`、0 个已证明路径**。诊断为 `SOURCE_CONTEXT_UNVERIFIED` 31 条、`DAILY_SOURCE_BINDING_REQUIRED` 94 条及 `DAILY_SOURCE_CLAUSE_REQUIRED` 31 条。另在内存中试用确切分句 `[120,186)` 将 `position.max_qty=3000` 提议为单位 `SHARES` 的 `SOURCE` 绑定，并在试算中将该确切服务端分句对该字段标记为 `POLICY`。结果仍为 **31 项 `UNRESOLVED`、0 个已证明路径**。试绑在该路径触发 `SOURCE_RELATION_MISMATCH`，并有 31 条来源上下文、93 条字段绑定和 30 条分句诊断。固定基线 `20c6a49` 与工作树的来源覆盖实现在两组输入上结果一致。 [覆盖评估](../../src/trade_plan_monitor/ai/source_coverage.py) · [来源分析](../../src/trade_plan_monitor/ai/source_coverage_core.py)

## 复现与边界

在仓库根目录执行 `python -m pytest -q tests/unit/test_x02_admission_gap.py` 可重跑同候选检查。独立干净副本通过 274 项回归，含 5 项新增的同候选检查。排除 2 项既有 Windows 异步用例（`current_persistent_review_and_activation` 和 `current_extraction_keeps_missing_review_and_mixed_conditions_visible`）。合成向量中，BUY 在 D、下一时段、更晚时段的可执行股数为 0/100/0。SELL 在确认时段和下一时段的可执行股数为 100/0。风险从第二次收盘确认当日的 `WAITING` 转为随后交易时段的 `RISK_EXIT`。 [回归测试](../../tests/unit/test_x02_admission_gap.py)

本轮供应商调用 0 次（累计 0/48），自动重试 0 次。覆盖评估与试绑均在内存中运行。正式审核及来源准入、12 例语料冻结、T14/T15 和实际执行仍待完成。
