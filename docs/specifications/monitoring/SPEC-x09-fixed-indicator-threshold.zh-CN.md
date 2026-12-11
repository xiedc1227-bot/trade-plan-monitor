# X09 无日期固定指标阈值

> 历史验收记录。下文编号的实施步骤和固定原文分析描述原始 X09 证明。固定原文分析器已退役。与个股无关的 Schema 11 指标模型和求值器仍可通过显式离线入口使用。活动路径继续拒绝不受支持的契约。可通过[只读归档查询说明](../../operations/stock-specific-archives.zh-CN.md)查阅归档证明。

用户于 2026-11-25 批准 `schema_version: 11` 与 `execution_version: "condition-plan-v7"` 的离线模型及编解码首片。新格式须经显式离线选择。现有 API、旧计划读法和冻结入口继续拒绝该格式。既有 X09 正例预期、T13 冻结要求及 C05 验收仍然有效。

## X09-FT01 — 原文与实测行为

保留的 [X09 原文](../../../tests/fixtures/plan_assurance/pma-x09-source.txt) 有 795 个 Unicode 码点，UTF-8 SHA-256 为 `cfe5cc3acdc640f4f3e11c82caa329fb54bffaf6c84b92616fc36b66b23cfcb5`。分区为 `PREAMBLE [0,331)`、`A [331,630)` 和 `B [630,795)`。A 中的 `[528,536)` 逐字为 `RSI14>60`。原文给出指标阈值，没有为其提供观测日期或参考日期。分区片通过 560 项定向检查，其证据尚未证明完整计划可加载。参见 [YAR-03](../../verification/pma-yuegui-acceptance-reconciliation-2026-11-24.zh-CN.md#yar-03-x09-来源分区)与 [X09 义务矩阵](../../verification/pma-t13-obligation-matrix-2026-11-16.zh-CN.md#tom-05--x09x12及原始辅助区别)。

| 边界 | 当前行为或兼容要求 |
| --- | --- |
| Schema5 / `condition-plan-v1` 的 `UnifiedPlanDraft`、`UnifiedTradePlan` 和 `load_plan_json` | 保留的完整样例在 `ordinary_rules[0].condition.conditions[2].conditions[1].conditions[1].reference.as_of` 仅有一项类型错误。显式 null 报 `date_type`，公共 JSON 入口包装为 `INVALID_PLAN`。省略叶子中的该键报 `missing`。 |
| 共享日线及统一条件类型 | `DailyIndicatorCompare` 使用日期必填的 `FixedDailyReference`。可为 null 但必填的 `UnifiedFixedReference.as_of` 用于统一价格比较。替换共享指标类型会影响 Schema4 和／或 Schema5–10，取决于改动入口。现有两个 OpenAPI profile 均体现这个区别。 |
| 历史读法与冻结输入 | `load_daily_draft_json` 和 `load_plan_json` 按版本选择现有模型。冻结组合和 loop-session 读取复用 `load_plan_json`。包括 `prepared-loop-plan-v1` 和 `prepared-loop-plan-v2` 在内的旧 codec 保留既有载荷和拒绝行为。直接断言旧入口拒绝本提案格式。保留现有 Schema10 范围及拒绝门禁。 |
| 求值器 | `evaluate_daily_condition` 读取 `FixedDailyReference.value` 并校验指标单位。RSI 从已认证日线序列计算。其默认标准证据模型与 `UnifiedConditionEvidence` 都按现有条件联合类型校验，仅放宽解析入口仍会留下证据构造或重读问题。 |

## X09-FT02 — 拟议格式和准入

**建议审批选项。** 在新版本组合 `schema_version: 11` 与 `execution_version: "condition-plan-v7"` 下扩展原生 Schema5 计划形状。仓库检索未在原生计划契约中找到该组合或任一值的既有归属。Schema6 已占用 `condition-plan-v2`。给 Schema5 增加第二种格式还需改动现有仅按 schema 分派及选择内容哈希域的规则。未占用的组合允许显式选择，保留所有旧计划标识。新组合继承 Schema5 普通、风险和提醒策略，仅引入本提案定义的、由版本独立拥有的指标条件和证据表示。Schema6–10 功能族沿用既有契约。

构建版本专属的递归条件与证据类型。沿用现有条件标签、价格与量能节点、固定值行为、日线序列及 ALL/ANY 求值语义。在现有草案与计划 codec 模块中按完整版本组合分派。最初仅由测试中的当前原生候选入口显式选择。默认读法、通用兜底和未获准的调用方均拒绝新组合。开放保存或审核前，须批准并验证确切的当前审核／保存／读取入口、版本化内容哈希和证据分派。冻结组合及 loop-session 调用方复用计划 codec，共用读法一旦接纳该组合，仅凭标签校验无法隔离它们。让现有冻结读法明确拒绝新组合，并测试在打开任何 dataset 前拒绝。无需新增路由或执行系统。

叶子保留 `type: "DAILY_INDICATOR_COMPARE"`、`indicator: "RSI14"`、`formula_version: "daily-ta-v2"`、`parameters: {"period":14}`、`offset: 0` 及 `comparator: "GT"`。参考值保留 `mode: "FIXED"`，使用规范十进制字符串 `value: "60"`、`unit: "INDICATOR"`、必填的显式 `as_of: null` 和 `source: "RSI14>60"`。根据原文证据核对指标、周期、比较符与有限精确十进制数值。省略 `as_of`、给出日期、使用包括 `FEN` 的其他单位、布尔值、数值强制转换、非有限值及不受支持的参数均无法通过新准入。既有有效参考值的日期保持原样。不从计划、规则、报价、当前时钟或序列取日期。动态参考、已审核事实或价格比较的语义不同，不能满足该谓词。

通过现有来源哈希、映射和审核归属将阈值绑定到原文。使用固定的确切 UTF-8 字节，按从零开始的半开码点跨度定位 A 中的 `[528,536)`，逐字为 `RSI14>60`。调用方提供的标签或引文不能证明对应关系。来源、引文、单位、比较符或数值不一致时拒绝。新草案和计划的规范往返保留显式 null 及完整条件图。拟分配独立的 `plan-review-content-v8` 内容哈希域，并要求草案和可执行表示一致。新表示本身不授予审核、启用、账户或行动权限。

**审批边界。** 首片涵盖新组合、离线模型和显式选择的编解码。用户于 2026-11-25 在查看待确认的内容哈希和日线求值切片后指示继续。该片涵盖专用 `plan-review-content-v8` 哈希和显式选择的离线求值证据。生产条件证据及通过保存、审核、API、提取或冻结入口接纳新格式，均需另行评审和批准。原地放宽 Schema5 会改变其拒绝契约，需要另行决定和兼容性证明。既有 `plan-extract-v12` 继续固定。变更提取传输格式须使用独立归属版本并保留现有验收门禁。

用户也于 2026-11-25 批准 Schema11 纯离线来源分析。首片核对确切留存 X09 在 `[433,588)` 的日线关系，包括 `[528,536)` 的阈值。证明绑定至留存 UTF-8 原文字节及候选的 `plan-review-content-v8` 内容哈希。以原文逐项核对所支持关系的结构和值。独立真值继续作为测试输入。其他来源义务仍须各自核对。分析使用独立结果类型，不能用作存储覆盖、审核回执或回放准入。

显式传入 `alert_span=(588,629)` 时，还会核对候选仅有一条正式日线收盘严格低于 900 分的 `RISK_ALERT`，且无普通 SELL 或清仓分支。离线求值在 899 分时满足、900 分时不满足，缺少正式行情时返回 `MISSING_INPUT`。组合结果将 `[602,608)` 的用途引文保留为待证，下文的独立用途核验可核对其原文。`[302,317)` 的信号失效及实际提醒送达需要单独证据。结果仍为 `PARTIAL_OFFLINE`。 [来源分析](../../../src/trade_plan_monitor/ai/source_coverage.py) · [条件回归](../../../tests/unit/test_daily_conditions.py)

显式传入 `buy_policy_spans=((318,330),(339,432))` 时，核对 1,000 股持仓上限和唯一一条已启用的 `TACTICAL BUY` 100 股。核对 `ONCE_PER_RULE`、`OFFICIAL_DAILY_CLOSE`、`NEXT_EXCHANGE_SESSION_ONLY`、`ONE_PLANNED_QUANTITY`，以及候选计划和规则的日期范围均持续到 2026-12-31 当日。候选无普通 SELL 或清仓分支。以上核对原文及候选声明。实际整笔执行、交易所日历、到期行为和账户影响需要单独证据。该选项可与提醒选项同时启用，并保留提醒用途的待证状态。 [来源边界回归](../../../tests/unit/test_source_coverage_boundaries.py)

显式传入 `preamble_spans=((31,55),(85,167))` 时，核对计划的 `DATE_RANGE` 为 2026-11-02 至 2026-12-31 当日，以及日线监测声明。核对 `QFQ`、`ONE_VERIFIED_PROVIDER`、`CURRENT_QUOTE_BASIS`、`daily-ta-v2`、MACD 的 500 条最低观测要求，以及 MA20、MA60 和 RSI14 在注册表中的 20、60 和 14 周期。结果仍为 `PARTIAL_OFFLINE`。规则起始日继承、实际行情准入、实际人工启用、运行时 `D`／`D-1` 选择、交易单位、账户影响和实际提醒送达仍需单独证据。

显式选项 `trading_rule_spans=((219,226),(232,240),(241,252))` 核对 T+1 声明、1 分价格步长与特殊交易状态未核实则阻断。它将这些原文片段与规范化候选的 `trading_rules` 对照，仍绑定同一原文字节及 v8 候选哈希。后接的可卖库存片段 `[226,231)` 有独立的合成批次核验。实际交易网格、实际结算、账户可卖量和运行阻断仍需独立证据。结果保持 `PARTIAL_OFFLINE`。

在 `1de27e5` 显式传入 `signal_policy_spans=((277,290),(291,301),(302,317))` 时，核对普通买卖冲突双边阻断、严重风险优先，以及风险或复核失效取消唯一待执行 BUY。离线结果将三条原文绑定至同一原文和 v8 候选哈希下的 `BLOCK_BOTH`、`SEVERE_THEN_ORDINARY` 和 `RISK_OR_REVIEWED_INVALIDATION`。区间偏移、原文改写或候选改值均被拒绝。结果仍为 `PARTIAL_OFFLINE`。实际取消、可观察的冲突处理和提醒送达仍需单独证据。干净快照通过 192 项定向测试。[来源边界回归](../../../tests/unit/test_source_coverage_boundaries.py)

## X09-FT03 — 验收用例

| ID | 必需证据 |
| --- | --- |
| FT-A01 | 使用保留原文，在新原生版本组合下解码完整候选，按规范重新编码并重读，保留显式 null。证明 RSI 的唯一跨度、单位、值与比较符。必须显式为 null。拒绝省略、为无日期字面值提供日期、错误单位或值、伪造来源跨度或哈希、重复键和错误版本组合。 |
| FT-A02 | 校验图 `ALL(close>=1000, high<=1200, ANY(volumeD<=prior20MeanExcludingD, ALL(close>=1100, RSI14>60)))` 原样保留全部五个叶子。用已认证的本地序列调用既有日线求值器。正常路径在量能相等时通过，无需 RSI。超量时仅在收盘至少为 1100 且 RSI 严格大于 60 时通过。RSI 等于 60 时例外失败。收盘下限与最高价上限始终为强制条件。缺失输入在带类型的子证据中可见。替换最外层 ALL、将 RSI 提升为共用门槛、豁免任一价格边界或把 D 算入基线均须失败。 |
| FT-A03 | 按完整 X09 判据核验新的完整原生候选。保留单条 `TACTICAL BUY 100`、持仓上限 1000 股、`ONCE_PER_RULE`、正式收盘确认、下一交易所交易日整笔执行、有效至 `2026-12-31` 当日，以及独立的正式收盘 <900 分的 `RISK_ALERT`。通过获准入口证明来源忠实、执行与到期、仅提醒及无账户初始化。单独条件测试无法满足本用例。 |
| FT-A04 | 保留旧有日期计划的确切 JSON、来源／内容／审核哈希、冻结输入及往返。旧读法继续拒绝 null 或缺失的指标日期，以及新的版本组合。未获准的审核和冻结入口拒绝新组合，不进行转换。保留既有权限及 B 分区结果。本片不包含供应商尝试或生产库及用户库操作。 |

专用离线分区诊断核对固定原文和两种确切变体。原文收盘下限位于 A 的 `[439,453)`，无冲突。将 `[433,489)` 的完整一行原样移入 B 并放在既有复述之前，下限位于 `[687,701)`，返回 `CONFLICT` 和 `PARTITION_CONFLICT`。在原文末尾追加 `仅当换手率超过3%才允许买入。`，B 区新增的硬买入条件位于 `[795,810)`，返回相同的状态和诊断码。追加句可直接在 EOF 结束，也可带一个 LF，两种字节序列各有独立的来源哈希。所有诊断结果的可执行绑定均为空，且不授予权限。诊断拒绝其他字节改动，包括改动阈值或在追加句后使用 CRLF。Schema11 来源准入仍要求固定原文字节，两类变体均被拒绝。[定向回归](../../../tests/unit/test_source_coverage_boundaries.py)

对固定 Schema11 候选和留存原文，使用 `historical_buy_exclusion_spans=((638, 689), (771, 794))` 显式选择 B 区尾句。`[638,689)` 的历史买入记录仅作尾句的佐证。分析对 `[771,794)` 返回 `CONTEXT_VERIFIED`，可执行绑定为空，且不授予权限。错绑历史记录跨度、改动股数或将尾句改成前向买入指令均被拒绝。此选项仅将尾句从待证跨度中移除，整体结果仍为 `PARTIAL_OFFLINE`。[定向回归](../../../tests/unit/test_source_coverage_boundaries.py)

对同一候选和原文，使用 `historical_buy_span=(638, 689)` 独立选择历史买入记录。分析在 B 区复用 `HISTORICAL_TRADE_EN`，返回 `CONTEXT_VERIFIED`，可执行绑定为空，且不授予权限。错选相邻零持仓跨度 `[690,736)`、等长改动日期或股数均被拒绝。此选项仅将 `[638,689)` 从待证跨度中移除，可单独使用或与尾句选项组合。整体结果仍为 `PARTIAL_OFFLINE`。[定向回归](../../../tests/unit/test_source_coverage_boundaries.py)

对同一候选和原文，使用 `reported_zero_holdings_span=(690, 736)` 独立选择零持仓报告。分析在 B 区复用 `ACCOUNT_ZERO_EN`，返回 `CONTEXT_VERIFIED`，可执行绑定为空，且不授予权限。错选相邻历史买入跨度 `[638,689)`、将 `0` 等长改为 `1` 均被拒绝。此选项仅将 `[690,736)` 从待证跨度中移除。实际持仓保持未知，整体结果仍为 `PARTIAL_OFFLINE`。[定向回归](../../../tests/unit/test_source_coverage_boundaries.py) · [开仓库存回归](../../../tests/unit/test_unified_plan_domain.py)

对同一候选和原文，使用 `close_floor_restatement_spans=((439, 453), (737, 771))` 选择 B 区对 A 区外层收盘下限的复述。分析复用 A 区关系解析，核对外层条件为收盘价 ≥ 1,000 分（`GTE`）。分析对 `[737,771)` 返回 `CONTEXT_VERIFIED`，可执行绑定为空，且不授予权限。错绑 RSI 例外的收盘门槛、改动比较符或阈值均被拒绝。此选项仅将 `[737,771)` 从待证跨度中移除，整体结果仍为 `PARTIAL_OFFLINE`。[定向回归](../../../tests/unit/test_source_coverage_boundaries.py)

对固定 Schema11 候选和留存原文，`instrument_span=(13, 30)` 将现有来源身份校验记录为证券 `600000.SH` 和市场 `SSE` 的离线证据。不同证券、不同市场或错选跨度均被拒绝。此选项仅将 `[13,30)` 从待证跨度中移除。[定向回归](../../../tests/unit/test_source_coverage_boundaries.py)

`price_denomination_span=(71, 84)` 独立验证原文以人民币元报价、精确到分的声明。分析复用 A 区关系解析的整分换算，记录 `CNY` / `YUAN` / `FEN` 为 `CONTEXT_VERIFIED`，可执行绑定为空。错选市场最小报价单位跨度或将原文从「分」改为「厘」均被拒绝。此选项仅将 `[71,84)` 从待证跨度中移除。两项均保持 `PARTIAL_OFFLINE` 且不授予权限。[定向回归](../../../tests/unit/test_source_coverage_boundaries.py)

对固定的 Schema11 见证，留存 UTF-8 字节的 `source_sha256` 为 `cfe5cc3acdc640f4f3e11c82caa329fb54bffaf6c84b92616fc36b66b23cfcb5`，`plan-review-content-v8` 域的 `candidate_content_hash` 为 `226c133fbe45b1328461dad7025bedc6d5aeb1ed4271299e4996b32a6a5a35c7`。以下每个显式选项均记录 `CONTEXT_VERIFIED`，可执行绑定为空（`paths=()`），且仅从 `unverified_source_spans` 移除自身的跨度。整体结果仍为 `PARTIAL_OFFLINE`，且 `authority_granted=False`。

`no_order_span=(64, 70)` 将「不是下单指令」记录为 `NO_BROKER_ORDER_AUTHORITY`。它拒绝相邻的人工启用跨度 `[56,63)`，也拒绝将原文等长替换为「这是下单指令」，即使重算来源哈希也会拒绝。人工启用声明有独立选项。实际下单门禁仍需单独证据。[定向回归](../../../tests/unit/test_source_coverage_boundaries.py)

`simulation_declaration_span=(4, 12)` 将「独立模拟监控计划」记录为 `SIMULATION_ONLY`。它拒绝证券及市场跨度 `[13,30)`，也拒绝将原文等长替换为「独立实盘监控计划」，即使重算来源哈希也会拒绝。实际模拟运行仍需单独证据。[定向回归](../../../tests/unit/test_source_coverage_boundaries.py)

`account_initialization_exclusion_span=(253, 277)` 将「本源不确认账户持仓、现金或成本，不能初始化库存。」记录为 `NO_ACCOUNT_INITIALIZATION`。它拒绝 B 区零持仓报告跨度 `[690,736)`，也拒绝将「本源不确认」等长替换为「本源已确认」或将「不能初始化库存」等长替换为「可以初始化库存」，即使重算来源哈希也会拒绝。实际持仓、现金、成本及账户初始化行为仍需单独证据。[定向回归](../../../tests/unit/test_source_coverage_boundaries.py)

`human_enablement_span=(56, 63)` 在同一固定原文和 `plan-review-content-v8` 候选哈希下，将「须人工显式启用」记录为 `HUMAN_ENABLEMENT_REQUIRED`。它返回 `CONTEXT_VERIFIED`，`paths=()`，且只从 `unverified_source_spans` 移除 `[56,63)`。它拒绝计划日期跨度 `[31,55)`、相邻的无下单指令跨度 `[64,70)` 和非整数端点，也拒绝将原文等长替换为「可人工显式启用」后重算来源哈希的输入。此选项可单独使用，也可与另外三项声明选项组合。省略此选项时，既有返回类型和字段保持不变。结果仍为 `PARTIAL_OFFLINE`，且 `authority_granted=False`。日期范围有独立选项，实际人工启用仍需单独证据。[定向回归](../../../tests/unit/test_source_coverage_boundaries.py)

`session_offsets_span=(167, 179)` 在同一固定 UTF-8 原文和 `plan-review-content-v8` 候选哈希下，将 `P-SESSION`「D是本日，D-1是前日。」记录为 `EXCHANGE_SESSION_OFFSETS`。它返回 `CONTEXT_VERIFIED`，`paths=()`，且只从 `unverified_source_spans` 移除 `[167,179)`。它拒绝计划日期 `[31,55)`、日线监测 `[85,167)`、买入网格 `[180,219)` 和非整数端点，也拒绝将原文等长替换为「D-1是次日」后重算来源哈希的输入。此选项可单独使用，也可与前言和其他声明选项组合。省略此选项时，既有返回类型和字段保持不变。结果仍为 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[来源定向回归](../../../tests/unit/test_source_coverage_boundaries.py)

本片记录原文声明。运行时 `D`／`D-1` 选择、交易所日历、停牌和缺失观测仍需独立证据。相邻的合成求值回归覆盖从周五跨到周一，以及缺少周五观测时拒绝输入。测试也表明，当前求值器在缺少本日日线棒时可能使用前一棒。[日线条件回归](../../../tests/unit/test_daily_conditions.py)

离线 `analyze_x09_buy_grid_offline` 检查将 `[180,219)` 绑定到留存原文和确切的 `plan-review-content-v8` 候选哈希。它核对候选固定的 100 股是否落在规则库中指定日期的最小买入量及递增单位与正 100 股模拟整手的交集中。结果保留规则日期、规则版本和计划数量。数量不符时返回 `UNSATISFIED`，指定日期的规则不可用时返回 `MISSING_INPUT`。计划数量保持固定，结果仍为 `PARTIAL_OFFLINE`，且 `authority_granted=False`。实际可交易性以及网格规则未知时的运行暂停仍需单独证据。[买入网格回归](../../verification/evidence/2026-12-09-stock-specific-branch-retirement/124-test_x09_buy_grid_source.py.archive)

独立的 `analyze_x09_sellable_inventory_offline` 核验将 `[226,231)`「和可卖库存」、T+1 锚点 `[219,226)`、留存 UTF-8 原文和固定的 `plan-review-content-v8` 候选绑定到一个传入的合成批次。它重新校验开仓批次和正整手请求量，并核对取得日和观测日的交易所开放日历记录。核实的报告量低于请求量时（含零）返回 `UNSATISFIED`，恰好足额时返回 `SATISFIED`。观测当日取得的批次不能具有正可卖量。缺少或不一致的日历证据，以及缺少必要的批次或请求事实，均返回 `MISSING_INPUT`。错绑跨度、改写原文和改变候选均被拒绝。独立结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。实际账户可卖量和提醒取消行为继续待证。[可卖库存回归](../../verification/evidence/2026-12-09-stock-specific-branch-retirement/125-test_x09_sellable_inventory_source.py.archive)

独立的 `analyze_x09_alert_purpose_offline` 核验将 `[602,608)`「取消买入计划」绑定到留存 UTF-8 原文、固定的 `plan-review-content-v8` 候选及其 `alert_rules[0]` 的 `RISK_ALERT`。它复用 `alert_span=(588,629)` 对正式日线收盘严格低于 900 分和仅提醒范围的核对。结果将确切用途引文记为 `CONTEXT_VERIFIED`，`paths=()`，保持 `PARTIAL_OFFLINE` 且 `authority_granted=False`。错选相邻跨度、非整数端点、等长改写后重算来源哈希以及改变候选均被拒绝。组合来源结果仍保留该用途的待证跨度。实际通知文案、送达和取消仍需单独证据。[提醒用途回归](../../verification/evidence/2026-12-09-stock-specific-branch-retirement/122-test_x09_alert_purpose_source.py.archive)

独立的 `evaluate_x09_buy_on_session_offline` 核验将留存的 D 声明 `[167,179)` 和日线 BUY 关系 `[433,588)` 绑定至确切原文和候选哈希。它接收显式目标交易日 `D` 和上海时区截止时点。认证日线序列须以 D 为末棒，使用 D 的复权基准，且所有观测在截止时点前或当时已可用、已接收。D 缺棒、未确认或停牌、观测晚于截止时点，或末棒属于其他交易日时，返回 `MISSING_INPUT`。D 证据有效时，复用已有五叶 BUY 求值，历史停牌和成交量窗口行为沿用既有求值器。结果仍为 `PARTIAL_OFFLINE`，且 `authority_granted=False`。实际运行准入、提醒送达和取消仍需独立证据。[指定交易日回归](../../verification/evidence/2026-12-09-stock-specific-branch-retirement/123-test_x09_buy_daily_offline.py.archive)

独立的 `evaluate_x09_buy_window_offline` 核验将指定 D 的 BUY 结果、留存的下一交易日整笔条款 `[389,407)` 及含当日的到期条款 `[408,431)` 组合为一份证据。它使用传入的同一交易所日历，核对从 D 至第一个后续开放交易日的每个自然日。若该日历跳过日线序列已认证的交易日，核验会记录冲突并将后继交易日保留为待证。两日均须处于固定计划及规则的有效期内，期限含 2026-12-31 当日。BUY 条件满足、后继交易日已核实且日期有效时，按执行日网格及传入的持仓容量核验固定 100 股。结果为 `SATISFIED` 时，假设情形的整笔数量为 100 股，其余结果为零。后继交易日、网格或持仓等输入缺证时返回 `MISSING_INPUT`。已知日期、网格或容量不符时返回 `UNSATISFIED`。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。实际盘中准入、执行、单次消费、提醒送达和取消仍需独立证据。[下一交易日回归](../../verification/evidence/2026-12-09-stock-specific-retirement/tests/unit/test_x09_buy_window_offline.py.txt)

`evaluate_x09_alert_on_session_offline` 将留存提醒用途 `[602,608)` 与指定交易日 `D`、上海时区截止时点及当日认证的正式收盘组合核验。它复用日线证据的交易日、计价基准和可用性校验。收盘为 899 分时条件满足，900 分时不满足。目标日缺棒、未获认证或晚于截止时点时返回 `MISSING_INPUT`，即使前一收盘已满足条件也保持待证。结果仍为 `PARTIAL_OFFLINE`，且 `authority_granted=False`。实际提醒送达和取消仍需单独证据。[指定交易日提醒回归](../../verification/evidence/2026-12-09-stock-specific-retirement/tests/unit/test_x09_alert_daily_offline.py.txt)

## X09-FT04 — 获批后的最小实施片

1. **原生形状与草案／计划解码，5 个路径。** 使用 `src/trade_plan_monitor/domain/unified_plan_models.py`、`src/trade_plan_monitor/domain/unified_plan_validation.py`、`src/trade_plan_monitor/domain/daily_plan_validation.py` 和 `src/trade_plan_monitor/domain/plan_codec.py`。在 `tests/unit/test_unified_plan_domain.py` 先加入失败的完整关系图和确切版本组合用例，原位复用固定夹具。获准分派验证前，默认读法继续拒绝新组合。
2. **离线内容哈希和日线求值证据，4 个路径。** 使用 `src/trade_plan_monitor/domain/plan_hash.py` 和 `src/trade_plan_monitor/decision/daily_conditions.py` 实现专用版本化入口并保留旧默认。扩充 `tests/unit/test_daily_conditions.py` 和 `tests/unit/test_unified_plan_domain.py`，使用认证序列向量，验证证据往返及新旧草案和可执行内容哈希。复用既有日线求值器和合成认证序列。
3. **准入与历史兼容。** 获批后分别推进既有保存／审核／读取／API 允许清单和生命周期用例，每片至多 5 个路径。首批冻结拒绝用例限于 `tests/unit/test_persistent_rule_validity.py`、`tests/unit/test_unified_replay_input.py` 和 `tests/unit/test_plan_buy_suspension_replay_rejection.py`。复用 `tests/integration/test_source_coverage_frozen_compatibility.py`，使用隔离存储。模型与 codec 先于任何 API 或提取发布，本身不能证明执行检查完成。

实施后从仓库根目录执行定向命令：`python -B -m pytest tests/unit/test_unified_plan_domain.py tests/unit/test_daily_conditions.py tests/unit/test_persistent_rule_validity.py tests/unit/test_unified_replay_input.py tests/unit/test_plan_buy_suspension_replay_rejection.py tests/unit/test_source_coverage_boundaries.py tests/integration/test_source_coverage_frozen_compatibility.py -q`。T13、X12、F083、T14/T15 与 C05 的原有前置条件继续有效。
