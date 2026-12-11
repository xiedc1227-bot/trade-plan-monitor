# PMA-T13 X02 只读准入差距

> X02 历史准入复核。固定原文校验器及案例专用回归用例已退役。复核结论、原文证据和当时的决策均保留。当前产品通过通用审核路径核验原文准入。参见[只读归档查询说明](../operations/stock-specific-archives.zh-CN.md)。

BUY、SELL 和双收盘风险使用同一份完整的 Schema5 合成候选。留存的 X02 原文是构造验收案例，预期仍为 `PASS_FOR_HUMAN_REVIEW`。三项离线证据均返回 `PARTIAL_OFFLINE` 和 `authority_granted=False`。现有准入评估返回 `BLOCKED` 和 `authority_granted=False`。 [独立原文真值](pma-t13-x02-source-truth-2026-11-26.zh-CN.md) · [验收矩阵](../specifications/monitoring/SPEC-extraction-v12-acceptance.zh-CN.md)

## 固定输入

| 输入 | SHA-256 |
| --- | --- |
| `pma-x02-source.txt` 确切 UTF-8 字节 | `de189ccc330601cdb9349f295497f388483dc847f6ee2ee9c18794b63ed11b28` |
| `pma-x02-candidate.json` 确切的规范 Schema5 JSON 字节 | `217a70f627e1250b00b45277e68a191aad904deb21cde5136eae74132ce4bbb8` |
| 候选语义内容，可执行计划与审核草稿一致 | `b6dba5654607d2e08e13888003d935308809bdbe760e7b90133c6201b64e803d` |

样本使用 `schema_version=5` 和 `execution_version=condition-plan-v1`，含一条 BUY、一条 SELL 和一条普通风险分支。三个检查共用从同一份合成计划与规则 ID 解码的计划对象。规范编解码可复现候选字节，两个合同计算的候选内容哈希相同。 [留存原文](../../tests/fixtures/plan_assurance/pma-x02-source.txt) · [固定候选](../../tests/fixtures/plan_assurance/pma-x02-candidate.json)

## 准入差距

下表记录原先未绑定的基线。后续结果另记。[持仓上限证明](#持仓上限证明) · [累计审核映射](#累计审核映射)

半开区间使用留存 ASCII 原文的偏移。计数沿用现有服务端分句，每个分句对应一项 `UNRESOLVED` 义务。分组区间包含段末分隔换行，三项离线绑定在各自段末分隔符之前结束。

| 原文范围 | 义务数 | 固定候选已核验 | 剩余准入差距 |
| --- | ---: | --- | --- |
| `[0,228)` · 证券、日期与仓位 | 4 | `SSE` 的 `600000.SH`，`2026-11-02` 至 `2026-12-31` 两端均含，持仓上限 3,000 股，CORE/TACTICAL 分配未指定。 | 身份、日期、手动激活和仓位声明的正式来源证明。手动激活还需其授权流程的证据。 |
| `[228,596)` · 行情、指标与交收 | 7 | 候选声明一分钱报价单位、QFQ、单一经验证供应商、与当前报价可比、`daily-ta-v2`、MACD 至少 500 个观测、`BLOCK_UNVERIFIED` 和 T+1。BUY 使用周期 20 的 MA20，且 D 偏移为 0。 | 行情与交收声明的正式证明，包括 MA60、RSI14 观测声明及至少 500 个观测的要求。运行时还需要经认证且可比的数据、核实的市场状态和可卖持仓。 |
| `[596,1024)` · BUY | 3 | `[596,1023)` 绑定 100 股 TACTICAL、含端的 1,000–1,100 分收盘价、同一 D 的 MA20 或前 20 个交易时段量能、正式收盘与 `NEXT_EXCHANGE_SESSION_ONLY`。隔离求值使用同一认证序列、截止点和 D。缺少核实成交量时，该叶返回 `MISSING_INPUT`。前 20 个量均核实为零时，D 成交量为 0 满足，为 1 不满足。 | 嵌套关系、精确路径、数量、单次触发、执行窗口和风险或审核失效的正式来源证明。实际行动还需核实的输入及下列数量门槛。 |
| `[1024,1432)` · SELL | 4 | `[1024,1431)` 绑定 100 股 TACTICAL 及 `CURRENT_SESSION`，在同一根已完成的 5 分钟棒上判定收盘严格低于 950 分且成交量至少为前 3 根连续已完成交易棒均量的 1.5 倍，无需进入压力区。 | 同棒身份、阈值、窗口、单次触发和独立范围的正式来源证明。实际行动还需要已完成的行情棒及持仓证据。 |
| `[1432,1978)` · 价格区间与双收盘风险 | 7 | `[1432,1977)` 绑定两次已核实且严格低于 900 分的正式收盘。中间经核实停牌时取复牌后首次正式收盘。CORE/TACTICAL 保留目标为 0/0，最早在随后交易时段退出。原生求值可在更晚时段仍判为可退出，已复现并以 `LATER_RISK_ELIGIBILITY` 跟踪。候选有 0 个严重风险分支和 0 条告警规则。 | 价格区间、严格阈值、确认顺序、停复牌转换和退出范围的正式证明。`X02-R06` 的停牌、交易受限和合成部分成交已通过隔离验收，正式来源准入仍待完成。 [确认记录与隔离验收](#x02-r06) |
| `[1978,2285)` · 冲突、账户与数量 | 6 | 候选声明严重风险优先于普通风险，普通 BUY/SELL 冲突时两边均拦截。构造原文未提供实际账户或成交证据。 | 冲突和数量网格的正式证明。100 股模拟网格须与已核实的官方最低买入量和递增单位取交集。持仓、可卖批次、可用现金、费用、批准及成交证据均缺失。 |

## 只读覆盖检查

使用确切服务端分句、空绑定和空补充材料，得到 **31 项 `UNRESOLVED`、0 个已证明路径**。诊断为 `SOURCE_CONTEXT_UNVERIFIED` 31 条、`DAILY_SOURCE_BINDING_REQUIRED` 94 条及 `DAILY_SOURCE_CLAUSE_REQUIRED` 31 条。另在内存中试用确切分句 `[120,186)` 将 `position.max_qty=3000` 提议为单位 `SHARES` 的 `SOURCE` 绑定，并在试算中将该确切服务端分句对该字段标记为 `POLICY`。结果仍为 **31 项 `UNRESOLVED`、0 个已证明路径**。试绑在该路径触发 `SOURCE_RELATION_MISMATCH`，并有 31 条来源上下文、93 条字段绑定和 30 条分句诊断。固定基线 `20c6a49` 与工作树的来源覆盖实现在两组输入上结果一致。 [覆盖评估](../../src/trade_plan_monitor/ai/source_coverage.py) · [来源分析](../../src/trade_plan_monitor/ai/source_coverage_core.py)

## 持仓上限证明

在 `ef6c6f2`，旧字段审核保留了单位为 `SHARES` 的 `position.max_qty=3000` 的 `SOURCE` 绑定。独立覆盖评估要求 `proven_paths` 中有该路径及其所属分句。既有字面语法和声明解析都未识别这条英文上限。服务端分句 `clause-2f5c3eca523022d4` 的 `[120,186)` 还包含单独的手动激活短语。由于没有独立的路径证明，所提交的绑定返回 `SOURCE_RELATION_MISMATCH`。

`bc8c044` 从完整的 Schema5 模拟计划开头识别持仓上限，并独立核对原文与候选的证券、市场及确切股数。上文的原文和候选哈希保持一致。该检查在原服务端分句中把 `[144,186)` 的 `position.max_qty=3000` 证明为已映射，并将 `[120,144)` 的手动激活保留为 `UNRESOLVED`。沿用原单字段试绑时，确切持仓上限成为唯一的已证明路径，上限绑定不再报 `SOURCE_RELATION_MISMATCH`。绑到其他分句仍报错。数量、证券或市场错配，以及带条件、引述、历史示例框架或开头段落边界变化的文本均无法证明上限。

`bc8c044` 阶段的正式评估为 **1 项 `MAPPED`、31 项 `UNRESOLVED`**，整案状态仍为 `BLOCKED`，且 `authority_granted=False`。运行 `python -m pytest -q tests/unit/test_x02_admission_gap.py` 可复现固定输入检查。干净检出通过 1,032 项定向测试。首个模拟异步提取用例在 Windows 无进展后，重跑时排除了 20 项既有异步提取用例。工作树通过 118 项定向测试。 [固定输入回归](../../tests/unit/test_x02_admission_gap.py)

## 手动激活证据

固定 X02 原文在 `[120,144)` 写明 `with manual activation.`。在 `ab4f4f2` 阶段，覆盖分析对此范围返回 `SOURCE_CONTEXT_UNVERIFIED`。持仓上限证明仅识别随后独立的数量片段。候选的 `activation.mode=DATE_RANGE` 确定 `2026-11-02` 至 `2026-12-31` 的普通规则资格，两端均含。`MANUAL` 是同一日期资格模型中不限制日期窗口的分支，拒绝同时带入起止日期字段。把手动激活短语所属分句试绑到 `activation.mode=DATE_RANGE` 时，返回 `SOURCE_RELATION_MISMATCH`。

| 操作 | 所需证据 |
| --- | --- |
| 通过 `POST /api/v1/plan-review-confirmations` 确认审核 | 确切的 `planVersionId`、`contentHash`、`sourceHash`、`reviewEvidenceHash` 及当前审核修订号 `expectedRevision`。服务端重读完整的当前覆盖并核对 `coverageEvidenceHash` 和 `coverageRulesVersion`。候选须可执行且无待解决的审核问题。首次确认成功后写入审核身份、修订号、时间和来源覆盖回执。 |
| 通过 `POST /api/v1/plan-activations` 激活 | 单独发起显式激活，提交同一版本和哈希、当前的 `reviewId` 与 `reviewRevision`，以及激活状态的 `expectedRevision`。激活事务重读当前来源覆盖回执，核对来源、内容和映射哈希，覆盖修订号及证据包哈希，以及覆盖证据、规则版本和审核绑定。 |

隔离验收用同一原文和候选在临时 SQLite 保存了可查看的草稿。评估时点 `2026-11-03` 位于日期窗口内。读回结果为 `canConfirmReview=false` 和 `canActivate=false`。提交准确的当前审核证据仍返回 `SOURCE_COVERAGE_REQUIRED`，替换原文哈希则返回 `SOURCE_COVERAGE_STALE`。缺少已确认审核时，激活服务拒绝请求。直接调用仓储激活同样返回 `SOURCE_COVERAGE_REQUIRED`。重读数据库确认审核修订号为 0、覆盖回执为 0，且无已激活计划或激活状态。

两项 X02 隔离检查与选定的审核、回执回归均通过。工作树和加入新测试的 `3e1908f` 干净检出各 **35 项通过、8 项未选中**。运行 `python -m pytest -q tests/integration/test_x02_manual_activation.py` 可复现两项 X02 检查。该阶段的手动激活片段为 `UNRESOLVED`，整体来源评估为 `BLOCKED`。 [当前计划声明证据](#计划声明验收) [隔离回归](../../tests/integration/test_x02_manual_activation.py) · [审核写入](../../src/trade_plan_monitor/state/daily_review_store.py) · [激活服务](../../src/trade_plan_monitor/web/plan_service.py) · [来源覆盖回执校验](../../src/trade_plan_monitor/state/source_coverage_authority.py)

## 计划声明验收

沿用确切的固定原文字节及可执行候选。正式覆盖分析按独立原文范围证明以下计划声明，相邻仍缺证据的文字各自保留。

| 实现 | 原文范围 | 已证明要求 |
| --- | --- | --- |
| `a4784fb` | `[120,144)` | `with manual activation.` 是计划级 `RELATION`，处理语义为 `EXPLICIT_REVIEWED_ACTIVATION_REQUIRED`，无候选字段路径。审核回执和单独激活命令仍是必要证据。日期字段错绑、审核证据缺失或过期均被拒绝。 |
| `3311212` | `[0,67)`、`[68,119)` | 证券与市场 `600000.SH / SSE`，以及 `2026-11-02` 至 `2026-12-31` 两端均含的 `DATE_RANGE`。日期字段绑定到日期分句。日期、证券、市场错配或排除端点的改写无法取得相应证明。 |
| `2d0a17a` | `[228,267)`、`[521,557)`、`[558,572)` | 一分报价单位、未知特殊状态阻断与 T+1 交收。相邻的 QFQ 行情声明、D 偏移和可卖持仓短语分别保留为待证。 |

干净副本与工作树均得到 **7 项 `MAPPED`、28 项 `UNRESOLVED`、9 条已证明字段路径**，整案仍为 `BLOCKED`，且 `authority_granted=False`。用同一候选复跑三项离线规则绑定后，确切原文范围内仍有 BUY 3 项、SELL 4 项、双收盘风险 7 项正式义务待证。三项既有离线结果保持 `PARTIAL_OFFLINE`。

干净检出通过 299 项定向回归。审核与回执定向组在工作树和干净检出均为 47 项通过、8 项未选中。运行 `python -m pytest -q tests/unit/test_x02_admission_gap.py tests/integration/test_x02_manual_activation.py` 可复现固定输入检查。 [来源回归](../../tests/unit/test_x02_admission_gap.py) · [审核及激活回归](../../tests/integration/test_x02_manual_activation.py)

## SELL 正式来源证明

`a9cb6af` 用留存 X02 原文及固定的 Schema5 候选重建同一条 SELL 关系，各分句只取得原文明确声明的字段归属。`[1024,1094)`、`[1095,1181)`、`[1182,1391)` 和 `[1392,1431)` 四个服务端分句均为 `MAPPED`。它们证明唯一的独立 100 股 TACTICAL SELL、同一根已完成五分钟棒上的两个条件、收盘价严格低于 950 分、成交量至少为前 3 根连续已完成交易棒均量的 1.5 倍，以及 `CURRENT_SESSION` 和 `ONCE_PER_RULE`。关系无压力区前置，并要求以已完成分钟棒确认。规则 ID、状态、有效期模式和失效策略仍无正式字段证明。四个分句新增 17 条已证明路径，整案为 **11 项 `MAPPED`、24 项 `UNRESOLVED`、26 条已证明路径**，状态为 `BLOCKED`，且 `authority_granted=False`。

准确的价格绑定通过。作用域、分句、窗口、价格、量比门槛、候选形态错配或原文字节被替换时均被拒绝。等价调整两叶顺序后仍能绑定到实际叶路径。独立定向回归在干净检出通过 297 项，在工作树通过 314 项。运行 `python -m pytest -q tests/unit/test_x02_admission_gap.py tests/unit/test_x02_sell_source_offline.py` 可复现固定 SELL 验收。 [固定输入回归](../../tests/unit/test_x02_admission_gap.py)

BUY 只读探针使用同一候选、同一天和同一认证序列，独立复现了剩余运行差距。前 20 个交易时段内有停牌且成交量未核实时，共享求值器返回 `SATISFIED`，固定窗口求值器返回 `MISSING_INPUT`。此前 20 个量均已核实为零时，当前成交量为 0 和 1 的共享求值均返回 `MISSING_INPUT`，固定窗口求值依次返回 `SATISFIED` 和 `UNSATISFIED`。

## BUY 执行与双收盘确认

- `260ea1e` 将固定候选的 BUY 执行条款 `[871,1023)` 映射为独立关系。该关系验证只在下一交易日执行整笔计划数量、每条规则一次，以及风险或经审核的失效条件可取消待执行信号。它仅拥有规则的 `execution_window`、`independent_signal.mode` 与 `invalidation`。前两项 BUY 分句仍待证。共享量能求值仍会跨停牌时段按行情棒计数，并把可信零基准判为缺数据。固定 20 个交易时段的证据仍限于隔离范围。
- `f379228` 映射普通技术风险确认分句 `[1508,1694)`，验证 900 分、严格 `LT` 和 `TWO_OFFICIAL_CLOSES`。门槛错配、含等比较或原文替换均无法取得该来源证明。其余 6 项风险分句仍待证。停牌、交易受限或合成部分成交后的 R06 剩余退出保有单独的隔离验收记录。

两份检出复核了原文、候选字节和语义内容哈希。当前覆盖为 **13 项 `MAPPED`、22 项 `UNRESOLVED`、33 条已证明路径**。三个规则范围依次为 SELL 4 项已映射、BUY 1 项已映射且 2 项待证、风险 1 项已映射且 6 项待证。整案仍为 `BLOCKED`，且 `authority_granted=False`。独立定向回归在干净检出通过 305 项，在工作树通过 322 项，均含 R06 隔离用例。 [固定来源回归](../../tests/unit/test_x02_admission_gap.py) · [R06 隔离回归](../../tests/integration/test_x02_deferred_risk.py)

## X02 MA60 候选字段缺口

留存原文 `[410,425)` 声明 `MA60 period 60,`。核对固定 Schema5 候选及其可执行策略，只有一处动态指标引用，即 BUY 使用周期 `20` 的 `MA20`。候选中没有 MA60 观测字段或条件参数。`[410,425)` 保持 `UNRESOLVED`，无已证明路径。 [固定候选](../../tests/fixtures/plan_assurance/pma-x02-candidate.json) · [监测和引用模型](../../src/trade_plan_monitor/domain/daily_plan_models.py)

基于 `a5f81b8` 的只读复核验证了固定原文、候选字节和语义内容哈希。覆盖仍为 **24 项 `MAPPED`、12 项 `UNRESOLVED`、53 条已证明路径**。整案准入仍为 `BLOCKED`，且 `authority_granted=False`。RSI14 和 MACD 留待单独核对。 [覆盖回归](../../tests/unit/test_x02_admission_gap.py)

## X02 RSI14 候选字段缺口

留存原文 `[426,441)` 声明 `RSI14 period 14`，位于服务端分句 `[426,510)` 内。核对固定 Schema5 候选及其可执行策略，候选中没有 RSI14 观测字段或条件参数，唯一的动态指标引用是 BUY 的 `MA20`。RSI14 片段无已证明路径，`[426,510)` 保持 `UNRESOLVED`。 [固定候选](../../tests/fixtures/plan_assurance/pma-x02-candidate.json)

只读复核验证了固定原文、候选字节和语义内容哈希。覆盖仍为 **24 项 `MAPPED`、12 项 `UNRESOLVED`、53 条已证明路径**。整案准入仍为 `BLOCKED`，且 `authority_granted=False`。MACD 和 D 偏移留待单独核对。 [覆盖回归](../../tests/unit/test_x02_admission_gap.py)

## X02 可卖持仓字段缺口

留存原文 `[572,595)` 写作 ` and sellableinventory.`。固定 Schema5 候选没有对应的策略字段。相邻的 T+1 声明 `[558,572)` 已绑定至 `trading_rules.settlement`。可卖持仓片段保持 `UNRESOLVED`，无已证明路径。 [固定候选](../../tests/fixtures/plan_assurance/pma-x02-candidate.json)

隔离复核使用同一个已确认的 100 股 TACTICAL 卖出信号。持仓未知时返回 `POSITION_UNKNOWN`。持仓已知且可卖量缺失或为 `null` 时返回 `SELLABLE_QUANTITY_UNKNOWN`。核实可卖量为零时返回 `TACTICAL_SELLABLE_INSUFFICIENT`。这几种情况均阻止执行，并保留输入原值。同一测试中，核实可卖量为 100 时可执行计划的 100 股。 [卖出执行校验](../../src/trade_plan_monitor/decision/unified_lifecycle.py)

覆盖仍为 **27 项 `MAPPED`、11 项 `UNRESOLVED`、58 条已证明路径**。整案准入仍为 `BLOCKED`，且 `authority_granted=False`。 [覆盖回归](../../tests/unit/test_x02_admission_gap.py)

## X02 买入数量网格字段缺口

留存分句 `[2132,2243)` 要求经核实的官方最低买入量及递增单位与正 100 股模拟网格取交集。固定 Schema5 候选的 `ordinary_rules[0].quantity=100` 是计划买入数量，满足正 100 股网格。候选没有分别绑定经核实的官方最低买入量、递增单位或两套规则交集的字段。试将计划买入数量绑定到此分句时，返回 `SOURCE_RELATION_MISMATCH`。该分句保持 `UNRESOLVED`，无已证明路径。 [固定候选](../../tests/fixtures/plan_assurance/pma-x02-candidate.json) · [原生数量与交易策略](../../src/trade_plan_monitor/domain/daily_plan_models.py)

只读核对 `quantity_preflight` 时，计划数量固定为 100，最低买入量及递增单位均为合成输入。`60/20` 通过 100 股，`60/30` 在 100 股及以下无合规数量，`75/50` 与模拟网格不相容。以上结果仅说明现有助手行为。本案的官方最低买入量和递增单位仍需适用证券与交易时段的证据。 [数量检查助手](../../src/trade_plan_monitor/decision/quantity_policy.py)

覆盖仍为 **36 项 `MAPPED`、4 项 `CONTEXT_VERIFIED`、6 项 `UNRESOLVED`、77 条已证明路径**。整案准入仍为 `BLOCKED`，且 `authority_granted=False`。缺数据分句 `[2244,2284)` 留待单独核对。 [覆盖回归](../../tests/unit/test_x02_admission_gap.py)

## X02 缺数量数据时的字段缺口

留存分句 `[2244,2284)` 写作 `missing data blocks instead of resizing.`。固定 Schema5 候选没有字段可将这一行为绑定到官方最低买入量或递增单位缺失的情况。试绑 `ordinary_rules[0].quantity`、`trading_rules.special_state_restrictions` 和 `execution_policy.same_signal` 均返回 `SOURCE_RELATION_MISMATCH`。该分句保持 `UNRESOLVED`，无已证明路径。 [固定候选](../../tests/fixtures/plan_assurance/pma-x02-candidate.json)

用固定 BUY 的 100 股计划数量隔离核对现有 `calculate_quantity`。有合成递增单位但缺最低买入量，或有合成最低买入量但缺递增单位时，均返回 `MARKET_RULES_UNKNOWN`。两种情况的基准数量均保持 100 股，候选执行数量均未计算，授权数量均为零。固定 Schema5 BUY 在这些输入缺失时的正式准入仍待证。 [数量检查助手](../../src/trade_plan_monitor/decision/quantity_policy.py)

覆盖仍为 **36 项 `MAPPED`、4 项 `CONTEXT_VERIFIED`、6 项 `UNRESOLVED`、77 条已证明路径**。整案准入仍为 `BLOCKED`，且 `authority_granted=False`。 [覆盖回归](../../tests/unit/test_x02_admission_gap.py)

## X02-R06

2026-11-26，用户确认延后退出口径。两次正式收盘已确认退出后，如果下一交易日因停牌、交易受限或部分成交而未退出完，保留剩余退出义务。后续可交易时段继续退出，数量同时受剩余待退出量和核实的可卖量限制。已成交数量计入已完成退出量，后续退出时予以扣除。

### 隔离验收

沿用同一份固定 Schema5 候选、留存原文及两个候选哈希。测试使用原生风险求值器，并重新打开临时 SQLite 台账，复读已确认的风险、持仓和核实的可卖量。下表数量均为 CORE/TACTICAL 股数。

| 下一交易日 | 后续可交易时段 |
| --- | --- |
| 停牌，可退出 0/0。已确认的风险继续保留。 | 可退出 300/100。记入退出后，台账持仓归零。 |
| 交易受限，无可执行流动性时可退出 0/0。 | 恢复经核实的可交易性后，可退出 300/100。记入退出后，台账持仓归零。 |
| 当日可退出 200/100，记入 100/0 的合成部分成交。 | 可退出 100/100。另有 100 股 CORE 仍不可卖，退出义务保持确认。用旧持仓修订号重放前一笔成交被拒绝。 |

运行 `python -m pytest -q tests/integration/test_x02_deferred_risk.py` 可复现。工作树和加入新测试的 `193b7f5` 干净检出均通过 260 项定向回归，包含这 3 个场景。部分成交证据使用原生隔离记账扣减合成整手持仓。公开模拟接口仍要求完整确认当次可执行数量，正式来源准入仍为 `BLOCKED`。 [R06 回归测试](../../tests/integration/test_x02_deferred_risk.py)

## 累计审核映射

2026-11-27，`a7c0678` 的固定原文和候选通过累计离线审核校验，共 90 项显式绑定。审核缺项由 65 个字段、25 个分句降至 6 个字段、3 个分句。独立来源覆盖为 41 项 `MAPPED`、5 项 `CONTEXT_VERIFIED` 和 84 条已证明来源路径。风险范围引文要求按顺序引用完整的三个分句。干净快照的 X02、日线审核和来源覆盖测试共 507 项通过。原始候选和原文哈希仍与上表一致。[累计回归](../../tests/unit/test_x02_admission_gap.py)

| 剩余要求 | 所需证据 |
| --- | --- |
| 三个规则 ID 和两个普通规则状态值 | 候选内部值的经审核依据。留存原文无对应声明。 |
| 普通 SELL 失效 | SELL 口径的明确审核依据。留存 BUY 失效分句归属 BUY 字段。 |
| 旧审核分句 `[410,425)`、`[2103,2243)`、`[2244,2284)` | 旧审核接纳已证明的 MA60 声明、已核实买入网格及缺网格时阻断的方式。独立来源覆盖已验证这些关系，且它们没有候选字段路径。 |

该阶段的正式审核为 `BLOCKED`，且 `authority_granted=False`。校验未生成审核回执或激活状态，账户事实保持未知。

## 当前审核隔离准入

2026-11-27，用户批准三个无字段路径的分句及六个候选值。隔离 SQLite 先复现历史审核的 6 个字段缺项和 3 个分句缺项。当前审核依照 MA60 注册表接纳 `[410,425)`，依照已核实买入数量网格接纳 `[2103,2243)`，依照网格数据缺失时的阻断接纳 `[2244,2284)`。缺项降为 6 个字段、0 个分句，未新增候选路径。

| 候选路径 | 人工补证 |
| --- | --- |
| `ordinary_rules[0].rule_id` | `x02-buy` |
| `ordinary_rules[1].rule_id` | `x02-sell` |
| `risk_branches[0].rule_id` | `x02-risk` |
| `ordinary_rules[0].status` | `ENABLED` |
| `ordinary_rules[1].status` | `ENABLED` |
| `ordinary_rules[1].invalidation` | `RISK_OR_REVIEWED_INVALIDATION`。按风险失效或复核作废取消 SELL 待执行信号，保留已成交记录。 |

既有补证入口将六项值登记为第 1 版 `EXPLICIT_HUMAN_OPERATION`。再次预览及数据库重读均为 0 个字段、0 个分句缺项。来源覆盖为 `COMPLETE`，版本仍为 `DRAFT`，回执表为空且未产生激活。保存的两个版本均与原始来源字节、候选内容哈希一致。模拟网格缺失时，历史快照可读，当前覆盖返回 `SOURCE_COVERAGE_STALE`。账户事实保持未知。干净快照通过 430 项定向回归。[隔离回归](../../tests/integration/test_x02_manual_activation.py)

## X02 提示和输出预算离线验收

2026-11-28，离线检查沿用上文固定原文、候选及已提交的 [X02 独立真值夹具](evidence/2026-12-09-stock-specific-branch-retirement/017-pma-x02-truth.json.archive)。检查实际组装的完整单条用户消息，其中保留全部原文。X02 无前序载荷。合成请求使用 50,000 字符输入上限、4,096 token 输出上限、30 秒超时和零重试。检查未加载用户配置。

| 提示快照 | 字符数 | UTF-8 字节数 | 剩余字符 | UTF-8 SHA-256 |
| --- | ---: | ---: | ---: | --- |
| 历史 `plan-extract-v12`，由 `81fd9af` 复现 | 47,894 | 47,924 | 2,106 | `556985054b35a57166f7e0d1b77ca9085d808e9cbf45f8b379d1476c43450bf2` |
| 已提交 X02 基线 `b78e18d` | 47,894 | 47,924 | 2,106 | `556985054b35a57166f7e0d1b77ca9085d808e9cbf45f8b379d1476c43450bf2` |
| 2026-11-28 工作树诊断，包含既有未提交改动 | 49,457 | 49,487 | 543 | `b3fe4943afb5931101012e45573a7b9fc664a0961825157b5a1d542e0bbde697` |

三个提示均通过 `PlanExtractionRequest` 输入校验。边界探针接受 50,000 字符，拒绝 50,001 字符。工作树提示多出的 1,563 字符均位于 JSON Schema 摘要。指令、规范分句、审核契约和原文载荷均与已提交基线一致。复算使用 Python 3.14.7 和 Pydantic 2.13.4，在两个干净快照和工作树以同一 UTF-8 原文调用 `build_plan_extraction_prompt(..., prompt_version="plan-extract-v12")`。[提示组装](../../src/trade_plan_monitor/ai/plan_extraction.py#L234) · [请求校验](../../src/trade_plan_monitor/ai/provider.py#L134)

| 以 `b78e18d` 检查的输出 | 义务及结果 | 紧凑 JSON 的 UTF-8 字节数及 SHA-256 |
| --- | --- | --- |
| 合成原始 `CurrentPlanExtractionOutput` | 保留全部 31 个规范分句和 91 项绑定。现有解析与重读通过，候选哈希一致。旧原始审核仍有 6 个字段绑定缺项及 3 个未解决分句。 | 30,393 · `a41bd72527e3e809359d85bae1095f9884e5c7cbdc66a23f573888984de42c6a` |
| 人工辅助 `draft` 加 `daily_mapping` | 97 条必需语义路径各绑定一次，含六项获批 `HUMAN_SUPPLEMENT`。内存复算当前审核为零问题，来源覆盖为 `COMPLETE`。 | 33,009 · `d6f59f15f704059cab53f060bec8c2b9fba27e83e81c5f51c01865dd4b332eca` |

复现原始输出时，对固定草稿调用 `_x02_all_supported_review_mapping` 和 `build_daily_review`，使用 `CurrentPlanExtractionOutput.model_dump_json()` 序列化所得分句、绑定和草稿，再以 `_parse_untrusted_output` 校验。人工辅助检查按夹具顺序加入六项已批准的补证，沿用现有 X02 补证 ID 与理由，再用 `build_current_daily_review` 核对原文和候选哈希。把人工辅助绑定放入 `CurrentPlanExtractionOutput` 会被人工权限校验拒绝。R06 仍单列为用户确认。[映射回归](../../tests/unit/test_x02_admission_gap.py#L2455) · [补证输入](../../tests/integration/test_x02_manual_activation.py#L224) · [原始输出校验](../../src/trade_plan_monitor/ai/plan_extraction.py#L31)

**4,096 token 仍待证。** 留存资料和本地环境中均未找到匹配的 tokenizer，也未找到同模型及同配置下未截断且含输出用量的 X02 响应。本轮证明了 UTF-8 字节数及本地协议校验结果。原始输出仍缺六项字段绑定，人工辅助对象无法证明原始协议可接纳全部 97 项绑定。测量保留全部输出字节。干净快照通过 368 项提示预算、X02 真值和来源准入测试。供应商调用为零，未签发回执，12 例清单仍待冻结。

## X02 原始 v12 六项绑定归属

2026-11-28，使用固定候选和独立真值，在 `b78e18d` 已提交源码快照与工作树复算，结果一致。原始 v12 输出有 91 项绑定，6 个缺项均未出现在 `daily_contract_bindings` 或独立来源证明中。逐项用候选原值和空分句列表试填 `PRODUCT_CONTRACT`，传输对象可解析，审核均以 `trading policy cannot be inferred from product contract` 拒绝。提取结果为 `INVALID_OUTPUT`，诊断为 `AI_FIELD_EVIDENCE_INVALID`。两条普通规则的 `PLAN_ACTIVE` 有效期和普通风险优先级 `3` 均通过产品契约对照。[产品白名单](../../src/trade_plan_monitor/ai/daily_review.py#L306) · [原始审核适配](../../src/trade_plan_monitor/ai/extraction.py#L273)

| 缺项路径 | 固定值 | 独立证据和结论 |
| --- | --- | --- |
| `ordinary_rules[0].rule_id` | `x02-buy` | 原文声明一条 BUY。确切规则标识参与信号归属，无已登记产品值。仍须使用现有人工补证。 |
| `ordinary_rules[1].rule_id` | `x02-sell` | 原文声明一条独立 SELL。确切规则标识无已登记产品值。仍须使用现有人工补证。 |
| `risk_branches[0].rule_id` | `x02-risk` | 普通风险类型和数值优先级有证。省略 ID 后原生回退至 `ORDINARY_TECHNICAL`，会改变固定候选哈希。确切的 `x02-risk` 仍须使用现有人工补证。 |
| `ordinary_rules[0].status` | `ENABLED` | 规则模型接受该字面值。已登记的 `PLAN_ACTIVE` 属于有效期，计划激活另行操作。BUY 状态仍须使用现有人工补证。 |
| `ordinary_rules[1].status` | `ENABLED` | SELL 同样区分状态、有效期和激活。SELL 状态仍须使用现有人工补证。 |
| `ordinary_rules[1].invalidation` | `RISK_OR_REVIEWED_INVALIDATION` | 原文 `[933,1023)` 的待执行取消归属 BUY。借给 SELL 时返回 `SOURCE_RELATION_MISMATCH`。SELL 仍须使用现有人工补证，按确认口径取消待执行信号并保留已成交记录。 |

逐项在内存复算已批准的 `HUMAN_SUPPLEMENT`，每次只将当前审核的 6 个字段缺项降到 5 个。合并全部 6 项后为 0。原始 v12 协议逐项拒绝人工来源。91 项绑定的原始输出仍不完整，保留原始 6 个字段和 3 个分句缺项。干净源码快照通过 397 项 X02 真值、日线审核和来源覆盖测试。4,096 token 继续待证。本轮没有新增补证登记、签发回执、调用供应商、修改契约或执行流程，也未冻结全表。[独立真值](evidence/2026-12-09-stock-specific-branch-retirement/017-pma-x02-truth.json.archive#L316) · [来源归属校验](../../src/trade_plan_monitor/ai/source_coverage.py#L124)

## PMA-X02 的 T13 单例待冻结记录

本记录仅涉及 `PMA-X02)，状态为待冻结。来源是英文 `CONSTRUCTED_NATURAL_LANGUAGE`，对应 Schema5 / `condition-plan-v1`。本地完整原文覆盖码点 `[0,2285)`，无 A/B 分区或前序。原始正例预期保留 `PASS_FOR_HUMAN_REVIEW`，独立真值夹具仍为 `UNFROZEN_INDEPENDENT_OFFLINE_ORACLE`。

| 固定输入 | 以 `b78e18d` 为基准复核的标识 |
| --- | --- |
| [留存原文](../../tests/fixtures/plan_assurance/pma-x02-source.txt) | 2,285 个 UTF-8 字节和码点。SHA-256 `de189ccc330601cdb9349f295497f388483dc847f6ee2ee9c18794b63ed11b28`。 |
| [Schema5 候选](../../tests/fixtures/plan_assurance/pma-x02-candidate.json) | 2,998 字节。JSON SHA-256 `217a70f627e1250b00b45277e68a191aad904deb21cde5136eae74132ce4bbb8`。语义内容 SHA-256 `b6dba5654607d2e08e13888003d935308809bdbe760e7b90133c6201b64e803d`。 |
| [独立真值](evidence/2026-12-09-stock-specific-branch-retirement/017-pma-x02-truth.json.archive) | 已提交 UTF-8 字节的 SHA-256 为 `9ed40705f7009280080a55f934696d8e8ebc89c5164b7ca6bb3029f99b106961`。25 条义务与 31 个原文跨度均已对留存原文复核。 |

| 证据路径 | 字段／分句缺项 | 复核结果 |
| --- | --- | --- |
| 合成原始 v12 输出 | **6 / 3** | 31 个规范分句、91 项绑定。解析和重读通过，候选哈希一致。保留原始审核缺项，无实际供应商运行结果。输出 SHA-256 `a41bd72527e3e809359d85bae1095f9884e5c7cbdc66a23f573888984de42c6a`。 |
| 人工辅助隔离审核 | **0 / 0** | 97 项绑定，来源覆盖 `COMPLETE`。只读重查隔离 SQLite，版本为 `DRAFT`、无审核 ID、0 个回执、0 次激活。人工辅助对象 SHA-256 为 `d6f59f15f704059cab53f060bec8c2b9fba27e83e81c5f51c01865dd4b332eca`。 |

当前审核接纳三个无字段路径分句后、补证前为 **6 / 0**。由人工证据消除缺项的 6 个字段为三个规则 ID、两个普通规则状态和 SELL 失效。均保留 `HUMAN_SUPPLEMENT` 归属。已登记产品默认值单列，`X02-R06` 保留为延后退出的用户确认。BUY 失效原句仍归属 BUY。记录保留原始正例预期，以及分别观测到的原始与人工辅助结果。[证据分类](../specifications/monitoring/SPEC-extraction-v12-acceptance.zh-CN.md#L50)

已提交的完整 v12 提示为 47,894 字符，低于 50,000 字符上限。其 UTF-8 SHA-256 为 `556985054b35a57166f7e0d1b77ca9085d808e9cbf45f8b379d1476c43450bf2`。上文工作树测量仍为单独诊断。**4,096 token 可行性继续待证。** 当前缺匹配的 tokenizer，或同模型、同配置下包含输出用量的完整 X02 响应。12 例清单仍待冻结。本轮复核通过 13 项定向离线测试，供应商调用为 0，未签发回执。

## 复现与边界

在仓库根目录执行 `python -m pytest -q tests/unit/test_x02_admission_gap.py` 可重跑同候选检查。独立干净副本通过 274 项回归，含 5 项新增的同候选检查。排除 2 项既有 Windows 异步用例（`current_persistent_review_and_activation` 和 `current_extraction_keeps_missing_review_and_mixed_conditions_visible`）。合成向量中，BUY 在 D、下一时段、更晚时段的可执行股数为 0/100/0。SELL 在确认时段和下一时段的可执行股数为 100/0。风险从第二次收盘确认当日的 `WAITING` 转为随后交易时段的 `RISK_EXIT`。 [回归测试](../../tests/unit/test_x02_admission_gap.py)

供应商调用 0 次（累计 0/48），自动重试 0 次。原先的试绑在内存中运行。上文的当前审核隔离准入提供覆盖证据。正式审核回执签发、12 例语料冻结、T14/T15 和实际执行仍待完成。
