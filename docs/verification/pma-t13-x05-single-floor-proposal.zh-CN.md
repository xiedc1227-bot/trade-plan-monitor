# PMA-X05 单次取整方案

> X05 历史验收方案。X05 专用 Schema 12 格式、分析器和仓位证明已退役。当前活动计划准入会拒绝该格式。原始证明文件、数据和测试可通过[只读归档查询说明](../operations/stock-specific-archives.zh-CN.md)查阅。

**已批准隔离首片。** 本方案覆盖 X05 普通 BUY 的数量规则及首个隔离验收切片。X05 保留 `PASS_FOR_HUMAN_REVIEW` 正例预期。来源覆盖、输出预算与 T13 冻结仍待完成。

## 原文与方案

沿用留存的 3,388 个 UTF-8 字节（1,522 个 Unicode 码点），SHA-256 为 `042a9306390fe19da801115f26e14ebf951c94dae77bc9fb2b84cba7e6b9cb29`。独立记录 `X05-REL-SIZING-SEQUENCE` 固定 ATR14 输入 `[972,1009)`、1,000 股基数 `[1010,1021)`、档位 `[1025,1073)` 及取整顺序 `[1089,1118)`。留存 Schema8 见证的内容哈希为 `67769d8fd7c344be6d750e28a68320fae6cfba43d8feb145f13f433311c33b4b`，用于旧行为对照。[留存原文](../../tests/fixtures/plan_assurance/pma-x05-source.txt) · [独立关系](evidence/2026-12-09-stock-specific-branch-retirement/055-pma-x05-sizing-truth.json.archive) · [既有回归](evidence/2026-12-09-stock-specific-branch-retirement/109-test_pma_x05_sizing_order.py.archive)

X05 取整顺序使用确切离线组合 `schema_version=12`、`condition-plan-v8` 和 `pretrade-policy-v2`。载体保留完整计划形状，只有一条 TACTICAL BUY，风险和提醒列表为空，两条例外均禁用，无公开权限。显式 JSON 编解码写出键排序的紧凑 UTF-8 JSON。内容哈希使用 `plan-review-content-v9` 域、NUL 分隔符及上述规范 JSON，去除 `plan_id`、`version`、`name` 和 `metadata`。首片涵盖该模型、编解码、哈希和纯数量计算。公开入口和持久化入口分别留待后续评审。[现有 P2 契约](../specifications/monitoring/CONTRACT-market-linkage-p2.zh-CN.md#mlp2-k01--版本及字段归属)

## 计算与保留规则

设 `B = 1000` 股。以同一已核实的完整官方前复权口径计算精确比值 `ATR14(D) / close(D)`，据此选择档位乘数 `v`。档位左闭右开，依次为 `[0, 0.03) → 1`、`[0.03, 0.06) → 0.5`、`[0.06, +∞) → 0.25`。复用既有 ATR14 公式和预热规则。正常或过渡使用 S0 和 `f = 1`。偏弱使用 S1 和 `f = 0.5`。两条普通路径均无额外的相对强势门槛。明显破位或状态未知时阻断该 BUY。两条例外保持 `DISABLED`。[留存原文](../../tests/fixtures/plan_assurance/pma-x05-source.txt) · [既有 ATR 与 P2 数量规则](../specifications/monitoring/SPEC-market-linkage-p2.zh-CN.md#mlp2-s05--数量费用与时间语义)

设 `L` 为已核实的官方网格 `minimum + k × increment` 与正数 100 股倍数的交集，其中 `minimum` 为最低量，`increment` 为递增单位，`k ≥ 0` 且为整数。`floor_L(C)` 取小于或等于确切上界 `C` 的最大合法股数。该集合为空时没有候选量。

| 计算 | 顺序 |
| --- | --- |
| 现有 P2 | 先求 `Q0 = floor_L(B × v)`。正常使用 `Q0`。偏弱再求 `floor_L(Q0 × f)`。 |
| 拟议 X05 | 先求未取整的档位量 `B × v`，再求大盘调整后的确切上界 `C = B × v × f`。最后一次求普通候选量 `q = floor_L(C)`。 |

档位比较和因子相乘均使用精确算术。观察缺失或口径不可比、官方网格缺项、容量未知均阻断。算出 `q` 后再检查 3,000 股持仓上限和整笔容量，保留原候选量 `q`。数量仍为派生量，不添加固定 `base_quantity`。本方案只覆盖 TACTICAL BUY。原文要求冻结入选数量，仅在下一交易所交易时段有效，每个机会只使用一次。`PREVIEW_ONLY` 仍只提供预览，保持无最低净收益或盈亏比门槛，`level_evidence` 为空。这些原文规则在隔离模型中保留。[留存原文](../../tests/fixtures/plan_assurance/pma-x05-source.txt) · [独立关系](evidence/2026-12-09-stock-specific-branch-retirement/055-pma-x05-sizing-truth.json.archive)

`calculate_x05_single_floor` 接收已核实的同一交易时段 ATR14 和收盘价（单位为分）、市场状态、官方网格和已知总持仓。返回确切数量上界、合法候选量和阻断原因。结果不带权限。 [离线数量计算](evidence/2026-12-09-stock-specific-branch-retirement/014-x05_single_floor_sizing.py.archive)

### 已有反例

在 `ATR14 = 60` 分、`close = 1000` 分且市场为 WEAK 时，档位量为 250 股，拟议上界为 125 股。这两项价格是测试输入。[既有回归](evidence/2026-12-09-stock-specific-branch-retirement/109-test_pma_x05_sizing_order.py.archive#L63)

| 最低量／递增单位 | 现有 P2 档位 Q0 | 现有 P2 偏弱上界及结果 | 拟议上界及合法候选 |
| --- | ---: | --- | --- |
| 100 / 100，本地规则表在 2026-11-02 适用 | 200 | 100 → 100 股 | 125 → 100 股 |
| 100 / 200，合成网格 | 100 | 50 → 无普通候选，旧测试授权 0 股 | 125 → 100 股 |

合成网格用于区分两种计算。拟议的 100 股是离线候选量，不带权限。

## 离线来源证据

`analyze_x05_sizing_source_offline` 将 `X05-REL-SIZING-SEQUENCE` 及其四个留存跨度与 Schema12 内容哈希绑定。它核对 1,000 股基数、准确的三档、原生单次取整政策和 3,000 股持仓上限。上限、大盘因子和整笔检查分别引用辅助跨度 `[318,329)`、`[745,780)` 和 `[781,801)`。原文字节、证券、基数、档位或上限被换改，以及传入旧候选时均拒绝。结果为 `PARTIAL_OFFLINE`，无权限。行情观察、账户事实及正式来源准入仍需独立证据。[来源核验](evidence/2026-12-09-stock-specific-branch-retirement/009-source_x05_offline.py.archive) · [定向回归](evidence/2026-12-09-stock-specific-branch-retirement/109-test_pma_x05_sizing_order.py.archive)

`analyze_x05_preview_source_offline` 核对 `X05-REL-PREVIEW-ENTRY-AND-LEVELS`，包括两阶段入场取价、`PREVIEW_ONLY`、1,200 分目标与 800 分风险估算、无经济性门槛及空价位佐证。旧候选的正式覆盖回归拒绝全部五个全局价位字段，也拒绝升级为 `REQUIRED` 并补入两项经济性门槛。试绑分句仍为 `UNRESOLVED`，无绑定路径。旧见证哈希和三项 P2 审核诊断原样保留。本结果覆盖预览价位含义。正式准入和执行各自需要独立证据。[独立预览关系](evidence/2026-12-09-stock-specific-branch-retirement/045-pma-x05-preview-truth.json.archive) · [预览回归](evidence/2026-12-09-stock-specific-branch-retirement/093-test_pma_x05_preview_source.py.archive)

`analyze_x05_fee_source_offline` 将 `X05-REL-FEE-APPLICATION` 与同一 Schema12 内容哈希绑定。身份和适用范围绑定 `[1279,1394)`，收费及滑点绑定 `[1396,1520)`。费用表 `CORPUS_FEE` 版本为 `v1`，币种为 `CNY`，仅适用 `600000.SH`，有效期为 `2026-11-02` 至 `2026-12-31`，含两端。`ESTIMATE` 来源日期为 `2026-11-01`。佣金率为 `0.0003`，最低 500 分。收费组件仅有 `SELL` 侧 `STAMP`（`0.0005`）和 `BOTH` 侧 `TRANSFER`（`0.00001`），两者均为 `included_in=null`。买入和卖出滑点各 1 分。核验拒绝改值、互换组件费率和错绑跨度。结果为 `PARTIAL_OFFLINE`，无权限。[独立费用关系](evidence/2026-12-09-stock-specific-branch-retirement/026-pma-x05-fee-truth.json.archive) · [费用回归](evidence/2026-12-09-stock-specific-branch-retirement/075-test_pma_x05_fee_source.py.archive)

## T13 单例离线证据对账

`PMA-X05` 仍是中文 `CONSTRUCTED_NATURAL_LANGUAGE` 正例，预期为 `PASS_FOR_HUMAN_REVIEW`。留存独立原文覆盖 Unicode 码点 `[0,1522)`，共 3,388 个 UTF-8 字节，无 A/B 分区或前驱。原文 SHA-256 为 `042a9306390fe19da801115f26e14ebf951c94dae77bc9fb2b84cba7e6b9cb29`。[留存原文](../../tests/fixtures/plan_assurance/pma-x05-source.txt) · [验收规范](../specifications/monitoring/SPEC-extraction-v12-acceptance.zh-CN.md#eva-s02--冻结语料与独立真值)

在 `53de19f` 的干净快照中复跑取整、预览和费用回归，69 项定向测试通过。另在内存中向三个核验器传入同一个解码后的 Schema12 候选和同一份留存字节，逐项比对独立重算的原文哈希、候选哈希及真值夹具摘录。三项均返回候选内容 SHA-256 `e20561ecc02e17243e40f52507675c435d54783c33bd17cc663d3d645e2a315b` 和上述原文 SHA-256，状态为 `PARTIAL_OFFLINE`，且 `authority_granted=False`。Schema12 规范 JSON 共 3,386 个字节，字节 SHA-256 为 `ce95083aa322f45112ddc4f61a1d7c5187447a766ed9c2c4133c9c03c28a82ac`。[取整回归](evidence/2026-12-09-stock-specific-branch-retirement/109-test_pma_x05_sizing_order.py.archive) · [预览回归](evidence/2026-12-09-stock-specific-branch-retirement/093-test_pma_x05_preview_source.py.archive) · [费用回归](evidence/2026-12-09-stock-specific-branch-retirement/075-test_pma_x05_fee_source.py.archive)

| 已核验的离线关系 | 原文半开跨度 |
| --- | --- |
| `X05-REL-SIZING-SEQUENCE` | `[972,1009)`、`[1010,1021)`、`[1025,1073)`、`[1089,1118)`。辅助跨度 `[318,329)`、`[745,780)`、`[781,801)`。 |
| `X05-REL-PREVIEW-ENTRY-AND-LEVELS` | `[1163,1180)`、`[1139,1162)`、`[1181,1197)`、`[1212,1229)`、`[1241,1257)`。 |
| `X05-REL-FEE-APPLICATION` | `[1279,1394)`、`[1396,1520)`。 |
| `X05-ASSET`（证券和市场） | `[13,30)`。 |
| `X05-REL-DATE-AND-HUMAN` | `[31,70)`。 |
| `X05-R-DATA-COMPLETE`（官方日线来源声明） | `[85,114)`。 |
| `X05-R-SETTING-FORMULA`（仅公式版本） | `[115,126)`。 |
| `X05-R-SETTING-MA20`（仅 MA20 周期） | `[127,135)`，公式证据为 `[115,126)`，前置 S0 证据为 `[860,883)`。 |
| `X05-R-SETTING-MA60`（仅 MA60 周期） | `[136,144)`，公式证据为 `[115,126)`，前置明显破位证据为 `[478,494)`。 |
| `X05-R-SETTING-RSI14`（仅 RSI14 周期） | `[145,154)`，公式证据为 `[115,126)`，前置 S1 证据为 `[644,720)`。 |
| `X05-R-SETTING-MACD`（仅 MACD 最少观测数） | `[155,166)`。 |
| `X05-R-SESSION-ALIASES`（D 与 D-1 交易所日期） | `[167,179)`，S1 证据为 `[644,720)`，S2 证据为 `[721,743)`。 |
| `X05-R-SETTLEMENT`（仅 T+1） | `[219,226)`，位于 `[219,251)` 内。 |
| `X05-R-SETTLEMENT`（仅可卖库存） | `[226,231)`，前置 T+1 证据为 `[219,226)`。 |
| `X05-R-SETTLEMENT`（仅最小价格单位） | `[232,240)`，位于 `[219,251)` 内。 |
| `X05-R-SETTLEMENT`（仅特殊状态限制） | `[241,251)`，位于 `[219,251)` 内。 |
| `X05-R-NO-ACCOUNT-AUTHORITY`（账户事实保持未知） | `[253,277)`，句号前的独立真值为 `[253,276)`。 |
| `X05-R-CONFLICT-PRIORITY-INVALIDATION`（仅普通买卖冲突） | `[277,290)`，位于 `[277,316)` 内。 |
| `X05-R-CONFLICT-PRIORITY-INVALIDATION`（仅风险优先级） | `[291,301)`，位于 `[277,316)` 内。 |
| `X05-R-CONFLICT-PRIORITY-INVALIDATION`（仅待执行信号失效） | `[302,316)`，位于 `[277,316)` 内。 |
| `X05-R-BOARD-INDEX`（指数归属） | `[331,413)` 中的 `[331,402)`。 |
| `X05-R-BOARD-INDEX`（交易日对齐） | `[331,413)` 中的 `[403,413)`。 |
| `X05-LINK-OFFSETS`（指数回看窗口） | `[458,477)`，M20_5 证据为 `[441,457)`。 |
| `X05-R-BROKEN-LEAVES`（明显破位的严格比较） | `[478,494)`。 |
| `X05-R-WEAK-LEAVES`（偏弱的严格条件） | `[495,520)`。 |
| `X05-R-NORMAL-NOT-UNKNOWN`（两个高态均为假） | `[521,550)` 中的 `[521,535)`。 |
| `X05-R-NORMAL-NOT-UNKNOWN`（缺失输入时暂停买入） | `[521,550)` 中的 `[536,550)`。 |
| `X05-R-STRENGTH-ALL`（相对强势） | `[560,611)`。 |
| `X05-R-NO-EXTRA-STRENGTH`（普通确认组独立于相对强势） | `[612,628)`。 |
| `X05-R-S0-ALL`（S0 官方收盘与同日 MA20） | `[860,883)`，区间证据为 `[840,859)`。 |
| `X05-R-TACTICAL-ONLY-NO-EXIT`（仅普通 BUY 仓位类别） | `[884,897)`，位于 `[884,917)` 内。 |
| `X05-R-TACTICAL-ONLY-NO-EXIT`（仅无普通 SELL） | `[898,905)`，位于 `[884,917)` 内。 |
| `X05-R-TACTICAL-ONLY-NO-EXIT`（仅无风险清仓） | `[906,911)`，位于 `[884,917)` 内。 |
| `X05-R-TACTICAL-ONLY-NO-EXIT`（仅无提醒） | `[912,917)`，位于 `[884,917)` 内。 |
| `X05-R-S1-ALL`（S1 合取） | `[644,720)`，S0 和区间证据为 `[860,883)`、`[840,859)`。 |
| `X05-R-S2-OWN-DAYS`（S1 且两日收盘不低于各自 MA20） | `[721,743)`，S1 证据为 `[644,720)`。 |
| `X05-R-ORDINARY-ROUTES`（S0、S1 路径选择和数量系数） | `[745,780)`。 |
| `X05-R-LEGAL-GRID`（官方买入网格与正 100 股模拟网格） | `[183,218)`。 |
| `X05-R-WHOLE-FROZEN-ONCE`（仅整笔容量） | `[781,801)`，持仓上限证据为 `[318,329)`。 |
| `X05-R-WHOLE-FROZEN-ONCE`（仅信号数量冻结） | `[802,808)`，前置整笔容量证据为 `[781,801)`。 |
| `X05-R-WHOLE-FROZEN-ONCE`（仅下一交易所交易日） | `[809,820)`，前置信号冻结证据为 `[802,808)`。 |
| `X05-R-WHOLE-FROZEN-ONCE`（每个来源机会只用一次） | `[821,838)`，前置信号冻结证据为 `[802,808)`。 |
| `X05-R-EXCEPTIONS-DISABLED`（仅偏弱最低量例外） | `[919,926)`，共用权限证据为 `[937,946)`，前置 S1 证据为 `[644,720)`。 |
| `X05-R-EXCEPTIONS-DISABLED`（仅明显破位强势例外） | `[927,937)`，共用权限证据为 `[937,946)`，前置明显破位、相对强势和 S2 证据分别为 `[478,494)`、`[560,611)` 和 `[721,743)`。 |
| `X05-R-EXCEPTIONS-DISABLED`（人工事实或默认数量不得绕过） | `[947,961)`，共享权限为 `[937,946)`。 |

`analyze_x05_asset_source_offline` 将 `[13,30)` 与同一候选和原文的 `600000.SH`、`SSE` 绑定。同板且指数映射相同的另一只证券 `601288.SH` 仍被拒绝。现有编解码器拒绝与证券代码不一致的市场。改写原文和错绑相邻跨度均被拒绝。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立证券身份真值](evidence/2026-12-09-stock-specific-branch-retirement/020-pma-x05-asset-truth.json.archive) · [证券身份回归](evidence/2026-12-09-stock-specific-branch-retirement/068-test_pma_x05_activation_source.py.archive)

`analyze_x05_activation_source_offline` 将 `[31,70)` 绑定到同一 Schema12 内容哈希和留存原文哈希。计划级 `DATE_RANGE` 为 `2026-11-02` 至 `2026-12-31`，含首尾两日。人工显式启用是独立的原文要求。两个端点的离线用例仅在启用输入为真时通过。即使该输入为真，`2026-11-01` 和 `2027-01-01` 也无法通过日期检查。改动日期、移除完整日期范围、自动启用、改写原文字节和错绑跨度均被拒绝。用例使用假设的启用状态，无权限。结果保持 `PARTIAL_OFFLINE`。[独立启用关系](evidence/2026-12-09-stock-specific-branch-retirement/019-pma-x05-activation-truth.json.archive) · [启用回归](evidence/2026-12-09-stock-specific-branch-retirement/068-test_pma_x05_activation_source.py.archive)

`analyze_x05_daily_source_offline` 将 `[85,114)` 与同一 Schema12 候选和留存原文中的 `monitoring.price_basis=QFQ`、`monitoring.source_requirement=ONE_VERIFIED_PROVIDER` 和 `monitoring.comparability_requirement=CURRENT_QUOTE_BASIS` 绑定。该句要求完整官方日线。原声明通过，改为未复权、未核实、不完整或非官方，以及错绑跨度，均被拒绝。现有准入辅件接受对齐的合成官方数据，拒绝缺因子、报价基准不匹配、临时日线或窗口中间缺日。实际提供方的核实和数据是否到齐仍需独立证据。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立日线来源证据](evidence/2026-12-09-stock-specific-branch-retirement/024-pma-x05-daily-source-truth.json.archive) · [日线来源回归](evidence/2026-12-09-stock-specific-branch-retirement/073-test_pma_x05_daily_source.py.archive)

`analyze_x05_formula_version_offline` 将 `[115,126)` 与同一 Schema12 候选和留存原文中的 `monitoring.indicator_formula_version=daily-ta-v2` 绑定。原版本通过。编解码校验拒绝改动候选版本，来源分析拒绝改写原文版本、错绑相邻分句或合并跨度。该绑定不增加交易谓词或数据门槛。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立公式版本证据](evidence/2026-12-09-stock-specific-branch-retirement/027-pma-x05-formula-version-truth.json.archive) · [公式版本回归](evidence/2026-12-09-stock-specific-branch-retirement/076-test_pma_x05_formula_version.py.archive)

`analyze_x05_ma20_setting_offline` 将 `[127,135)` 与留存 Schema12 候选的 `ordinary_rules[0].condition.conditions[1].reference.parameters.period` 绑定。留存原文、S0 实际引用和 `daily-ta-v2` 注册表的周期均为 20。候选周期改成 19 仍可解码，但无法通过来源校验。改写原文周期、注册周期改成 19、错绑相邻分句或合并跨度均被拒绝。该绑定不增加交易谓词或数据门槛。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立 MA20 设置证据](evidence/2026-12-09-stock-specific-branch-retirement/030-pma-x05-ma20-setting-truth.json.archive) · [MA20 设置回归](evidence/2026-12-09-stock-specific-branch-retirement/077-test_pma_x05_ma20_setting.py.archive)

`analyze_x05_ma60_setting_offline` 将 `[136,144)` 与同一 Schema12 候选、留存原文和 `daily-ta-v2` 注册表绑定。原文与注册周期均为 60。任一改成 59、错绑相邻分句或合并跨度均被拒绝。明显破位沿用独立的 `market-linkage-index-v1` 计算，使用 `D-59` 至 `D` 的 60 个指数收盘。合成用例中，完整窗口得到 99 点，所需首日收盘缺失时返回 `MISSING_INPUT`。该绑定不增加计划字段、谓词或数据门槛。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立 MA60 设置证据](evidence/2026-12-09-stock-specific-branch-retirement/031-pma-x05-ma60-setting-truth.json.archive) · [MA60 设置回归](evidence/2026-12-09-stock-specific-branch-retirement/078-test_pma_x05_ma60_setting.py.archive)

`analyze_x05_rsi14_setting_offline` 将 `[145,154)` 与同一 Schema12 候选、留存原文、`daily-ta-v2` 注册表及 S1 使用的 RSI 周期绑定。原文、注册表和 S1 的周期均为 14。精确算术回归验证 Wilder RSI 用 14 次价格变化初始化，随后用 13/14 的前值权重验证下一次递推。原文或注册周期改成 13、错绑相邻分句或选取合并跨度均被拒绝。该绑定不增加计划字段、谓词或数据门槛。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立 RSI14 设置证据](evidence/2026-12-09-stock-specific-branch-retirement/048-pma-x05-rsi14-setting-truth.json.archive) · [RSI14 设置回归](evidence/2026-12-09-stock-specific-branch-retirement/099-test_pma_x05_rsi14_setting.py.archive)

`analyze_x05_macd_setting_offline` 将 `[155,166)` 与同一 Schema12 候选和留存原文中的 `monitoring.macd_min_observations=500` 绑定。原值通过。候选改成 499 仍可解码，但无法通过来源校验。原文改成 499、错绑相邻分句或选取合并跨度均被拒绝。该设置不增加计划字段、交易谓词或数据门槛。同一候选的 S0 和 S1 分别用 20 和 21 根合成认证日线仍能通过。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立 MACD 设置证据](evidence/2026-12-09-stock-specific-branch-retirement/032-pma-x05-macd-setting-truth.json.archive) · [MACD 设置回归](evidence/2026-12-09-stock-specific-branch-retirement/079-test_pma_x05_macd_setting.py.archive)

`analyze_x05_session_aliases_offline` 将 `[167,179)` 与同一 Schema12 候选和留存原文绑定。`D` 是上海时间评估当日且已到 `15:00` 收盘的开放交易日，`D-1` 是其上一交易所开放日。偏移分别为 `0` 和 `1`。离线核验使用认证日历及休市区间的前驱记录。合成日历跨过周末及一个额外工作日休市。S1 使用相邻交易日，S2 分别使用两日各自的 MA20。错误日期、偏移改动或错绑分句均被拒绝。日历证据缺失或不一致、收盘前评估均返回 `MISSING_INPUT`。日期已核实而官方日线缺失时，日线仍保持未知。该绑定不增加计划字段或交易谓词，结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立交易日别名证据](evidence/2026-12-09-stock-specific-branch-retirement/053-pma-x05-session-aliases-truth.json.archive) · [交易日别名回归](evidence/2026-12-09-stock-specific-branch-retirement/105-test_pma_x05_session_aliases.py.archive)

`analyze_x05_settlement_offline` 将 `[219,226)` 与同一 Schema12 候选和留存原文中的 `trading_rules.settlement=NEXT_EXCHANGE_SESSION` 绑定。对剩余 100 股的合成批次，T+1 校验在买入当日计入 0 股，自其后首个交易所开放日起允许这 100 股计入。隔离用例的认证日历跨过周末和一个额外工作日休市。用休市自然日代替交易日、报告错误数量或错绑相邻跨度均被拒绝。日历证据缺失或不一致、取得日期缺证或批次数量缺失时返回 `MISSING_INPUT`。实际可卖库存、最小价格单位和特殊状态规则分开验收。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立 T+1 证据](evidence/2026-12-09-stock-specific-branch-retirement/054-pma-x05-settlement-truth.json.archive) · [T+1 回归](evidence/2026-12-09-stock-specific-branch-retirement/107-test_pma_x05_settlement.py.archive)

`analyze_x05_sellable_inventory_offline` 将 `[226,231)` 与同一 Schema12 候选和留存原文绑定，复用 `[219,226)` 的 T+1 证据核验单笔合成批次。请求卖出 100 股时，核实可卖 100 或 200 股通过，核实可卖 0 或 99 股时阻断。评估当日买入的批次按 T+1 计入 0 股。取得日期、日历、批次数量或请求量缺证时返回 `MISSING_INPUT`，将未知批次报告为 0 仍保持未知。错绑相邻或合并跨度均被拒绝。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立可卖库存证据](evidence/2026-12-09-stock-specific-branch-retirement/052-pma-x05-sellable-inventory-truth.json.archive) · [可卖库存回归](evidence/2026-12-09-stock-specific-branch-retirement/104-test_pma_x05_sellable_inventory.py.archive)

`analyze_x05_price_tick_offline` 将 `[232,240)` 与同一 Schema12 候选和留存原文中的 `trading_rules.tick_size_fen=1` 绑定。原有 1 分声明通过。原文改成 2 分会被拒绝，候选改成 2 分时 `trading_rules.tick_size_fen` 返回 `INVALID_PLAN`。错绑相邻或合并跨度均被拒绝。该声明保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立最小价格单位证据](evidence/2026-12-09-stock-specific-branch-retirement/046-pma-x05-price-tick-truth.json.archive) · [最小价格单位回归](evidence/2026-12-09-stock-specific-branch-retirement/094-test_pma_x05_price_tick.py.archive)

`analyze_x05_special_state_offline` 将 `[241,251)` 与同一 Schema12 候选和留存原文中的 `trading_rules.special_state_restrictions=BLOCK_UNVERIFIED` 绑定。已核实允许返回 `SATISFIED`，已核实受限返回 `UNSATISFIED`。证据缺失或未经核实返回 `MISSING_INPUT` 并阻断通过，即使输入声称允许。原文改为未核实仍放行会被拒绝，候选改为 `ALLOW_UNVERIFIED` 时 `trading_rules.special_state_restrictions` 返回 `INVALID_PLAN`。错绑相邻或合并跨度均被拒绝。校验仅使用合成证据，保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立特殊状态证据](evidence/2026-12-09-stock-specific-branch-retirement/056-pma-x05-special-state-truth.json.archive) · [特殊状态回归](evidence/2026-12-09-stock-specific-branch-retirement/111-test_pma_x05_special_state.py.archive)

`analyze_x05_account_exclusion_offline` 在同一 Schema12 候选和留存原文上绑定完整句 `[253,277)`。独立断言使用句号前的 `[253,276)`。既有期初账户证据模型将持仓、现金和成本保留为 `None`，无期初库存批次。留存原文无法补出零持仓，既有期初证据校验拒绝虚构的零持仓或零现金。原文改为确认账户事实或初始化库存，以及错绑相邻或合并跨度均被拒绝。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立账户排除证据](evidence/2026-12-09-stock-specific-branch-retirement/018-pma-x05-account-exclusion-truth.json.archive) · [账户排除回归](evidence/2026-12-09-stock-specific-branch-retirement/067-test_pma_x05_account_exclusion.py.archive)

`analyze_x05_ordinary_conflict_offline` 将 `[277,290)` 与同一 Schema12 候选和留存原文中的 `execution_policy.ordinary_conflict=BLOCK_BOTH` 绑定。合成普通条件结果验证，双方均满足时双边阻断。仅 BUY 满足、仅 SELL 满足或双方均不满足时，均不触发本项冲突阻断。留存候选仍只含原有 BUY 规则。原文改写、候选策略改值及错绑相邻或合并跨度均被拒绝。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立普通买卖冲突证据](evidence/2026-12-09-stock-specific-branch-retirement/039-pma-x05-ordinary-conflict-truth.json.archive) · [普通买卖冲突回归](evidence/2026-12-09-stock-specific-branch-retirement/088-test_pma_x05_ordinary_conflict.py.archive)

`analyze_x05_risk_priority_offline` 将 `[291,301)` 与同一 Schema12 候选和留存原文中的 `execution_policy.risk_priority=SEVERE_THEN_ORDINARY` 绑定。两类合成风险同时满足或仅严重风险满足时，隔离校验选择 `SEVERE_TECHNICAL`。仅普通风险满足时选择 `ORDINARY_TECHNICAL`，均不满足时不选择。留存候选仍无风险分支。原文或候选颠倒优先级，以及错绑相邻或合并跨度均被拒绝。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立风险优先级证据](evidence/2026-12-09-stock-specific-branch-retirement/047-pma-x05-risk-priority-truth.json.archive) · [风险优先级回归](evidence/2026-12-09-stock-specific-branch-retirement/098-test_pma_x05_risk_priority.py.archive)

`analyze_x05_pending_invalidation_offline` 将 `[302,316)` 与同一 Schema12 候选和留存原文中的 `ordinary_rules[0].invalidation=RISK_OR_REVIEWED_INVALIDATION` 绑定。校验使用既有整笔信号模型以及归属同一信号的合成失效原因。任一原因获证成立时，为 `CONFIRMED` 或 `READY` 信号生成 `INVALIDATED` 副本，可执行量为 0。两项均明确为假时保留信号。两项均未证实成立且有缺证时返回 `MISSING_INPUT` 并保留信号。已整笔成交的 `SIMULATED` 记录原样保留。原文改写、候选策略改值以及错绑相邻或合并跨度均被拒绝。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立待执行信号失效证据](evidence/2026-12-09-stock-specific-branch-retirement/043-pma-x05-pending-invalidation-truth.json.archive) · [待执行信号失效回归](evidence/2026-12-09-stock-specific-branch-retirement/092-test_pma_x05_pending_invalidation.py.archive)

`analyze_x05_board_source_offline` 用同一 Schema12 候选和本地映射表核对留存分句 `[331,413)`。`AUTO_BOARD` 按 `board-index-map-v1` 将 `600000.SH` 解析为宽基指数 `000001.SH`。结果只绑定 `[331,402)` 的指数归属及禁止行业指数替代的要求。Schema12 拒绝改动映射版本、替换为行业指数或其他板块的宽基指数。离线核验拒绝错绑和改写原文字节。结果为 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立来源证据](evidence/2026-12-09-stock-specific-branch-retirement/021-pma-x05-board-truth.json.archive) · [指数归属回归](evidence/2026-12-09-stock-specific-branch-retirement/069-test_pma_x05_board_source.py.archive)

`analyze_x05_session_alignment_offline` 沿用同一 Schema12 候选、留存原文哈希和已核验的宽基映射，绑定 `[403,413)`。隔离用例中，`600000.SH` 和 `000001.SH` 的官方观测须属于日历核实的同一个决策交易日，并且都在共同截止时点前可用，才通过。提交其他交易日的观测或错绑分句均被拒绝。观测缺失、决策交易日未核实、数据迟到或仅有盘中指数棒时，结果保持 `MISSING_INPUT`。返回 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立来源证据](evidence/2026-12-09-stock-specific-branch-retirement/021-pma-x05-board-truth.json.archive) · [交易日回归](evidence/2026-12-09-stock-specific-branch-retirement/106-test_pma_x05_session_alignment.py.archive)

`analyze_x05_broken_source_offline` 将 `[478,494)` 与同一 Schema12 候选、留存原文和已对齐日线绑定，核验 `I < L20 AND I < M60`。`I` 是指数 `D` 日官方收盘。`L20` 是前 20 个交易时段的最低价，排除 `D`。`M60` 是截至 `D` 的 60 个收盘价的均值。两项严格比较均为真才成立。两项输入齐全时，任一比较等于阈值都不成立。观测缺失时，离线结果保持 `MISSING_INPUT`，即使另一项已明确为假。`OR` 声明、原文改写和错绑分句均被拒绝。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立破位证据](evidence/2026-12-09-stock-specific-branch-retirement/023-pma-x05-broken-truth.json.archive) · [破位回归](evidence/2026-12-09-stock-specific-branch-retirement/070-test_pma_x05_broken_source.py.archive)

`analyze_x05_weak_source_offline` 将 `[495,520)` 与同一 Schema12 候选、留存原文和已对齐日线绑定。从同一快照复用明显破位结果和两条均线，核验 `NOT(BROKEN) AND I < M20 AND M20 < M20_5`。`M20` 取截至 `D` 的 20 个收盘价。`M20_5` 按已核实交易日历取 `D-24` 至 `D-5` 的 20 个收盘价，含首尾。输入齐全时，明显破位为真或任一比较相等均不成立。观测缺失时，离线结果保持 `MISSING_INPUT`，即使另一项已明确为假。`OR` 声明、原文改写和错绑分句均被拒绝。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立偏弱证据](evidence/2026-12-09-stock-specific-branch-retirement/060-pma-x05-weak-truth.json.archive) · [偏弱回归](evidence/2026-12-09-stock-specific-branch-retirement/114-test_pma_x05_weak_source.py.archive)

`analyze_x05_normal_source_offline` 将 `[521,535)` 与同一 Schema12 候选、留存原文和已对齐日线绑定，复用同一快照的明显破位与偏弱结果。只有 `NOT(BROKEN) AND NOT(WEAK)` 才成立。输入齐全时，任一高态为真即不成立。必要观测缺失时保持 `MISSING_INPUT`。`OR` 声明、原文改写和错绑分句均被拒绝。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立正常或过渡证据](evidence/2026-12-09-stock-specific-branch-retirement/037-pma-x05-normal-truth.json.archive) · [正常或过渡回归](evidence/2026-12-09-stock-specific-branch-retirement/086-test_pma_x05_normal_source.py.archive)

`analyze_x05_market_input_pause_offline` 将 `[536,550)` 与同一 Schema12 候选、留存原文和已对齐日线绑定，复用同一快照的市场状态条件。缺少必要输入时保持状态未知，返回 `MISSING_INPUT`，BUY 阻断原因为 `MARKET_INPUT_UNKNOWN`。观测齐全的明显破位、偏弱、正常或过渡用例中，本条暂停均返回 `NOT_TRIGGERED`。两类结果均为 `PARTIAL_OFFLINE`，且 `authority_granted=False`。缺数默认归为正常或过渡、错绑相邻分句或合并分句均被拒绝。[独立暂停买入证据](evidence/2026-12-09-stock-specific-branch-retirement/037-pma-x05-normal-truth.json.archive) · [缺数据暂停买入回归](evidence/2026-12-09-stock-specific-branch-retirement/080-test_pma_x05_market_input_pause.py.archive)

组合离线回归用同一 Schema12 候选、留存原文和对齐快照调用四项已验收核验。输入齐全时，即使 `WEAK` 的两项比较均为真，仍优先判为 `BROKEN`。明确排除破位后才可能判为 `WEAK`。两个高态都明确为假才归 `NORMAL_OR_TRANSITION`。缺少必要观测时，三个状态判断都保持 `MISSING_INPUT`，并以 `MARKET_INPUT_UNKNOWN` 阻断 BUY。四项核验的原文哈希、候选哈希和决策交易日一致，均返回 `PARTIAL_OFFLINE`，且 `authority_granted=False`。`NOT_TRIGGERED` 只表示缺数据暂停未触发。[市场状态组合回归](evidence/2026-12-09-stock-specific-branch-retirement/081-test_pma_x05_market_state_order.py.archive)

`analyze_x05_relative_strength_offline` 将 `[560,611)` 与同一 Schema12 候选、留存原文和已对齐日线绑定。个股 5 日和 20 日收益率须分别严格高于同期指数，且个股当日收盘不低于 `MA20`，三项同时满足才成立。共同交易日历固定收益端点为 `D-20`、`D-5` 和 `D`。收益率相等时对应比较不通过，收盘等于 `MA20` 时价格比较通过。观测不全时保持 `MISSING_INPUT`。窗口错配、`OR` 声明和错绑分句均被拒绝。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立相对强势证据](evidence/2026-12-09-stock-specific-branch-retirement/057-pma-x05-strength-truth.json.archive) · [相对强势回归](evidence/2026-12-09-stock-specific-branch-retirement/096-test_pma_x05_relative_strength_source.py.archive)

`analyze_x05_ordinary_strength_independence_offline` 使用同一 Schema12 候选、留存原文和对齐日线快照绑定 `[612,628)`。在普通数量可用的隔离用例中，相对强势为 `UNSATISFIED` 或 `MISSING_INPUT` 时，核实为 `NORMAL_TRANSITION` 仍选 `S0`，核实为 `WEAK` 仍选 `S1`。Schema12 原生离线数量辅件在这些合成输入下选出同样的确认组。市场状态缺证时不产生普通确认组。新增相对强势门槛或错绑相邻分句均被拒绝。选组结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立普通路径证据](evidence/2026-12-09-stock-specific-branch-retirement/034-pma-x05-no-extra-strength-truth.json.archive) · [普通路径回归](evidence/2026-12-09-stock-specific-branch-retirement/089-test_pma_x05_ordinary_strength_independence.py.archive)

`analyze_x05_s0_source_offline` 使用同一 Schema12 候选和认证的 `D` 日收盘绑定 `[860,883)`，低吸区由 `[840,859)` 支撑。官方收盘须位于 980–1,020 分闭区间且不低于同日 `MA20`，两项同时满足才成立。隔离核验用精确有理数计算最近 20 个认证收盘价的均值，986 分的等值用例通过。共享 `daily-ta-v2` 在该用例存在浮点等值误差。缺失 `D` 日收盘或观测不足时返回 `MISSING_INPUT`。改成 `OR`、排除端点和错绑跨度均被拒绝。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立 S0 证据](evidence/2026-12-09-stock-specific-branch-retirement/049-pma-x05-s0-truth.json.archive) · [S0 回归](evidence/2026-12-09-stock-specific-branch-retirement/101-test_pma_x05_s0_source.py.archive)

`analyze_x05_tactical_scope_offline` 将 `[884,897)` 与同一 Schema12 候选和留存原文中的 `ordinary_rules[0].bucket=TACTICAL` 绑定。普通 `BUY` 的原仓位类别通过。原文改为 `CORE` 会被拒绝，候选改为 `CORE` 时 `ordinary_rules[0].bucket` 返回 `INVALID_PLAN`。相邻跨度和合并跨度均被拒绝。该绑定覆盖 BUY 仓位类别，保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立 BUY 仓位类别证据](evidence/2026-12-09-stock-specific-branch-retirement/058-pma-x05-tactical-scope-truth.json.archive) · [BUY 仓位类别回归](evidence/2026-12-09-stock-specific-branch-retirement/112-test_pma_x05_tactical_scope.py.archive)

`analyze_x05_no_ordinary_sell_offline` 将 `[898,905)` 与同一 Schema12 候选和留存原文绑定。候选的普通规则只有一条 `BUY`，`SELL` 为 0 条。改写原文会被拒绝，追加普通 `SELL` 时 `ordinary_rules` 返回 `INVALID_PLAN`。相邻或合并跨度均被拒绝。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立无普通 SELL 证据](evidence/2026-12-09-stock-specific-branch-retirement/035-pma-x05-no-ordinary-sell-truth.json.archive) · [无普通 SELL 回归](evidence/2026-12-09-stock-specific-branch-retirement/084-test_pma_x05_no_ordinary_sell.py.archive)

`analyze_x05_no_risk_exit_offline` 将 `[906,911)` 与同一 Schema12 候选及留存原文的 `risk_branches=[]` 绑定。独立真值记录 `risk_branch_count=0`。改写分句或错绑普通 SELL、提醒或合并跨度均被拒绝。加入任何风险分支时 `risk_branches` 返回 `INVALID_PLAN`。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立无风险清仓证据](evidence/2026-12-09-stock-specific-branch-retirement/036-pma-x05-no-risk-exit-truth.json.archive) · [无风险清仓回归](evidence/2026-12-09-stock-specific-branch-retirement/085-test_pma_x05_no_risk_exit.py.archive)

`analyze_x05_s1_source_offline` 将 `[644,720)` 与同一 Schema12 候选、原文和认证日线绑定。复用 `S0`，要求相邻两日收盘均在闭区间、`D` 收盘不低于 `D-1`、`D` 成交量不超过排除 `D` 的前 20 个交易日均量、`RSI14` 严格上升，且已核实无更高优先级风险。离线量能使用整数比较，包括已核实的全零基准。离线 Wilder 比较使用精确算术，`D` 日收盘持平时保留 RSI 等值，即使共享浮点公式发生漂移。观测或风险证据缺失时保持 `MISSING_INPUT`，即使另一项已明确为假。改为 `OR`、改写原文或错绑分句均被拒绝。结果为 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立 S1 证据](evidence/2026-12-09-stock-specific-branch-retirement/050-pma-x05-s1-truth.json.archive) · [S1 回归](evidence/2026-12-09-stock-specific-branch-retirement/102-test_pma_x05_s1_source.py.archive)

`analyze_x05_s2_source_offline` 将 `[721,743)` 与同一 Schema12 候选、留存原文和认证日线绑定。要求 `S1` 成立，且 `D` 和 `D-1` 的官方收盘都不低于各自当日 `MA20`。两条均线各自采用截至对应收盘日的 20 个认证交易时段做精确有理数计算。`D-1` 和 `D` 分别等于 1,000 分和 1,001 分均线的用例通过。证据齐全时，任一收盘低于对应均线均不成立。缺失交易日、观测或 S1 证据时保持 `MISSING_INPUT`。跨日偏移、改成 `OR` 和错绑分句均被拒绝。结果为 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立 S2 证据](evidence/2026-12-09-stock-specific-branch-retirement/051-pma-x05-s2-truth.json.archive) · [S2 回归](evidence/2026-12-09-stock-specific-branch-retirement/103-test_pma_x05_s2_source.py.archive)

`analyze_x05_buy_grid_offline` 将 `[183,218)` 与同一 Schema12 候选和留存原文绑定。`2026-11-02` 适用的 `600000.SH` 本地规则为 `cn-equity-buy-grid-2026-07-06`，内容 SHA-256 为 `1d876e3d60ce25581263c35e9a5037933eff827943b553942aa14dfa3327daf4`，最低买入量及递增单位均为 100 股。给定数量须等于官方最低量加上非负整数倍递增单位，并且是 100 的正整数倍，才通过。复用现有向下取整函数核验交集成员，给定数量保持原值。合成诊断规则分别隔离三项约束。规则证据缺失时保持 `MISSING_INPUT`。错绑分句被拒绝。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立买入网格证据](evidence/2026-12-09-stock-specific-branch-retirement/029-pma-x05-legal-grid-truth.json.archive) · [买入网格回归](evidence/2026-12-09-stock-specific-branch-retirement/072-test_pma_x05_buy_grid_source.py.archive)

`analyze_x05_whole_capacity_offline` 将 `[781,801)` 与同一 Schema12 候选和留存原文绑定。先核验给定数量符合有日期的买入网格，再依据 `[318,329)` 的 3,000 股持仓上限检查 `BLOCK_FULL`。现有数量辅件和带原文绑定的核验均保留合法的 100 股计划量。合成持仓为 2,900 股时，剩余 100 股可容纳整笔。持仓 2,901 股时，剩余 99 股，以 `MAX_QUANTITY_CAPACITY` 阻断整笔。持仓未知时保持 `MISSING_INPUT` 和 `POSITION_UNKNOWN`。错绑相邻跨度被拒绝。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立整笔容量证据](evidence/2026-12-09-stock-specific-branch-retirement/061-pma-x05-whole-capacity-truth.json.archive) · [整笔容量回归](evidence/2026-12-09-stock-specific-branch-retirement/115-test_pma_x05_whole_capacity_source.py.archive)

`analyze_x05_signal_quantity_freeze_offline` 将 `[802,808)`、`signal_quantity_policy=FREEZE` 与同一 Schema12 候选和留存原文绑定。隔离首次确认时记录已核验的 100 股。同一合成信号重算得到 200 股时，计划量仍为 100 股。刷新时改写计划量、换用信号 ID 或错绑相邻原文跨度均被拒绝。不可变证据保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立信号数量证据](evidence/2026-12-09-stock-specific-branch-retirement/061-pma-x05-whole-capacity-truth.json.archive) · [信号数量回归](evidence/2026-12-09-stock-specific-branch-retirement/108-test_pma_x05_signal_quantity_freeze.py.archive)

`analyze_x05_next_session_validity_offline` 将 `[809,820)`、`execution_window=NEXT_EXCHANGE_SESSION_ONLY` 与同一 Schema12 候选、留存原文和已冻结的 100 股信号绑定。隔离证据明确提供原确认日期。认证日历须从确认日连续覆盖到其后首个开放日，中间的休市日须有核实记录。仅该后继开放日通过，确认日、休市日和已知窗口之后的日期均被拒绝。日历证据缺失或不一致时保持 `MISSING_INPUT`。错绑相邻跨度被拒绝。日期级结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立下一交易日证据](evidence/2026-12-09-stock-specific-branch-retirement/061-pma-x05-whole-capacity-truth.json.archive) · [下一交易日回归](evidence/2026-12-09-stock-specific-branch-retirement/082-test_pma_x05_next_session_validity.py.archive)

`X05OfflineSourceOpportunityReplay` 将 `[821,838)`、`independent_signal.mode=ONCE_PER_RULE` 与同一 Schema12 候选、留存原文和 BUY 规则绑定。在同一次内存回放中，已冻结的 100 股信号首次符合条件时通过。重复或并发评估均不产生第二次触发。刷新后重算出 200 股或重新生成信号 ID 时，仍不产生第二次触发，并保留原信号 ID 和 100 股计划量。错绑相邻跨度被拒绝。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立来源机会证据](evidence/2026-12-09-stock-specific-branch-retirement/061-pma-x05-whole-capacity-truth.json.archive) · [来源机会回归](evidence/2026-12-09-stock-specific-branch-retirement/110-test_pma_x05_source_opportunity.py.archive)

`analyze_x05_weak_minimum_disabled_offline` 将 `[919,926)` 和 `[937,946)` 与同一 Schema12 候选、留存原文中的 `weak_minimum=DISABLED` 绑定。偏弱隔离用例采用 `Q0=1000`、500 股普通上限、合成 600/100 网格、已核实的 S1、显式提供的 `STRONG` 和无更高优先级风险。现有选择器仅返回 `EXCEPTION_DISABLED`。独立对照只把权限改为 `PER_OCCURRENCE`，此时例外资格成立，授权量仍为 0 股。Schema12 候选拒绝该权限改动。使用普通 100/100 测试网格时，现有 S1 校验继续给出通过、不成立和 `MISSING_INPUT` 三种结果，无额外相对强势门槛。错绑相邻或混合跨度均被拒绝。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立偏弱最低量证据](evidence/2026-12-09-stock-specific-branch-retirement/059-pma-x05-weak-minimum-disabled-truth.json.archive) · [偏弱最低量回归](evidence/2026-12-09-stock-specific-branch-retirement/113-test_pma_x05_weak_minimum_disabled.py.archive)

`analyze_x05_broken_strong_disabled_offline` 将 `[927,937)` 和 `[937,946)` 与同一 Schema12 候选、留存原文中的 `broken_strong=DISABLED` 绑定。同一份已对齐的合成个股与指数快照显示市场为 `BROKEN`，相对强势和 S2 均成立，无更高优先级风险，测试网格为 100/100。现有选择器仅返回 `EXCEPTION_DISABLED`。脱离候选的 `PER_OCCURRENCE` 对照满足例外条件，授权量为 0 股。沿用原候选时，普通 BUY 返回 `MARKET_BROKEN`，确认组和候选量均为空。Schema12 拒绝启用该权限，来源分析拒绝错绑到相邻偏弱最低量跨度 `[919,926)`。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立明显破位强势证据](evidence/2026-12-09-stock-specific-branch-retirement/022-pma-x05-broken-strong-disabled-truth.json.archive) · [明显破位强势回归](evidence/2026-12-09-stock-specific-branch-retirement/071-test_pma_x05_broken_strong_disabled.py.archive)

`analyze_x05_no_alerts_offline` 将 `[912,917)` 与同一 Schema12 候选及留存原文的 `alert_rules=[]` 绑定。独立真值记录 `alert_count=0`。改写分句或错绑普通 SELL、风险清仓或合并跨度均被拒绝。加入任何提醒规则时 `alert_rules` 返回 `INVALID_PLAN`。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立无提醒证据](evidence/2026-12-09-stock-specific-branch-retirement/033-pma-x05-no-alerts-truth.json.archive) · [无提醒回归](evidence/2026-12-09-stock-specific-branch-retirement/083-test_pma_x05_no_alerts.py.archive)

本次单例复核使用同一解码候选和同一份留存原文，执行 `X05-R-TACTICAL-ONLY-NO-EXIT` 的四项校验，结果均与上文的原文及候选内容哈希一致。41 份本地 X05 真值夹具的 69 条引文均与 UTF-8 解码原文一致。留存提案列出 63 条义务和 5 条独立关系，其中 4 条关系有局部离线绑定，P0 关系图现已有隔离组合回归。原始正例预期仍为 `PASS_FOR_HUMAN_REVIEW`。

`analyze_x05_ordinary_routes_offline` 将 `[745,780)` 绑定到同一 Schema12 候选及留存原文。使用合成的 60 分 ATR、1,000 分收盘、100/100 网格及 0 股持仓，现有单次取整在正常或过渡状态选择 S0（系数 1、上限 250 股、合法量 200 股），偏弱状态选择 S1（系数 0.5、上限 125 股、合法量 100 股）。明显破位或市场状态未知时均无普通确认组和数量。改写路径、改动系数或取整规则、错绑相邻跨度均被拒绝。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立普通路径证据](evidence/2026-12-09-stock-specific-branch-retirement/040-pma-x05-ordinary-routes-truth.json.archive) · [普通路径回归](evidence/2026-12-09-stock-specific-branch-retirement/109-test_pma_x05_sizing_order.py.archive)

`analyze_x05_exception_no_bypass_offline` 以两项原有的 `DISABLED` 权限为依据绑定 `[947,961)`。同一内容哈希的通用已核实技术事实不可用。偏弱路径建议的 600 股和明显破位路径提供的合法 100 股均授权 0 股。明显破位路径无显式数量时返回 `EXCEPTION_QUANTITY_REQUIRED`。两条路径的选择结果仍为 `EXCEPTION_DISABLED`。改写或错绑分句，以及注入人工事实或默认数量字段均被拒绝。证据覆盖离线模型及纯校验，状态为 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立禁止绕过证据](evidence/2026-12-09-stock-specific-branch-retirement/025-pma-x05-exception-no-bypass-truth.json.archive) · [禁止绕过回归](evidence/2026-12-09-stock-specific-branch-retirement/074-test_pma_x05_exception_no_bypass.py.archive)

离线组合回归读取留存的 `X05-REL-COMPLETE-P0` 真值，对照同一候选和原文哈希核验全部 13 项输入 ID 及其来源范围。每个用例均使用 `D=2026-11-03` 的对齐合成日线，由同一份个股序列计算 ATR14，并以 `2026-11-04` 核对买入网格和次日窗口。正常状态独立于强势结果选择 S0，合法量 200 股，偏弱选择 S1，合法量 100 股。成功用例覆盖整笔容量、数量冻结、次日有效及来源机会一次。明显破位优先于偏弱比较，缺 MA60 时市场状态保持未知并阻断 BUY。偏弱最低量和明显破位强势例外均返回 `EXCEPTION_DISABLED`。在隔离副本中把偏弱切到 S0 时回归失败。四种用例均保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[留存 P0 图真值](evidence/2026-12-09-stock-specific-branch-retirement/041-pma-x05-p0-composition-truth.json.archive) · [组合回归](evidence/2026-12-09-stock-specific-branch-retirement/090-test_pma_x05_p0_composition.py.archive)

`analyze_x05_index_lookbacks_offline` 将 L20 的 `[458,477)` 和 M20_5 的 `[441,457)` 与同一候选及留存原文绑定。在已对齐的合成交易日上，现有指数公式算出 L20 为 94 点，取不含 D 的此前 20 个交易时段最低价。M20_5 为 106.5 点，取截至 D−5 的 20 个交易时段收盘均值。D 和 D−21 的更低值均在 L20 窗口之外，D−4 的差异值能检出均线窗口错位。必要日期缺失时对应窗口保持未知，改写或错绑任一分句均被拒绝。结果保持 `PARTIAL_OFFLINE`，且 `authority_granted=False`。[独立指数窗口真值](evidence/2026-12-09-stock-specific-branch-retirement/028-pma-x05-index-lookbacks-truth.json.archive) · [指数窗口回归](evidence/2026-12-09-stock-specific-branch-retirement/114-test_pma_x05_weak_source.py.archive)

### 离线提取预算与解析边界

2026-11-28 使用 Python 3.14.7 和 Pydantic 2.13.4 组装了完整单例原文和 108 条规范分句，原文 SHA-256 与上文一致，范围为 `[0,1522)`。本地合成请求采用 50,000 字符输入、4,096 token 输出、30 秒超时和零重试。预检未加载安装配置，发送 0 次。 [提示组装](../../src/trade_plan_monitor/ai/prompts.py) · [请求上限](../../src/trade_plan_monitor/ai/provider.py)

| 组装版本 | 字符数 | UTF-8 字节数 | 输入预算结果 | UTF-8 SHA-256 |
| --- | ---: | ---: | --- | --- |
| 完整 `plan-extract-v12`，干净快照 `81fd9af` 和 `fe317c8` | 52,253 | 56,015 | 拒绝，超 2,253 | `d4f62e47629df396f8e6423b722cf593412b0222dc242c2dd377fab978fc91ec` |
| 完整 v12，工作树诊断 | 53,816 | 57,578 | 拒绝，超 3,816 | `8421113604a1bd763c7116b8b05b9d23c80a9b6224cdc091083c772d98cb5de5` |
| 无损分句跨度原型，干净快照 `fe317c8` | 49,450 | 51,346 | 剩余 550 | `76b33f2ca348ab1d7b89d84948617666cf5d81dc6ed13c0a5780d5d5bfc6e1e3` |
| 无损分句跨度原型，工作树诊断 | 51,013 | 52,909 | 拒绝，超 1,013 | `107866584ebe9e81ecfbf421934266f160449fc9f8c066fe0ab104efdda90fa1` |

工作树中既有改动使命名类型的 JSON Schema 大纲增加了 1,563 字符。原指令、分句表、来源审核契约和原文载荷均与干净快照一致。受信来源审核片段的哈希为 `867d9a2159a5c64feabe6e6fa8abe79a294d8ba1d56cb50bea68442ac65be345`。大纲哈希在干净快照为 `da11e436b3a31b01f8aa44b7ff13e260d165c8d594f26c908e910aaa4aba7860`，工作树为 `75d3bf162c9ec6e0cfe387b35a6a467276c5f5df758ed7744d169fb297ba40d9`。原型只替换规范分句表及其解码说明，两组均减少 2,803 字符，108 条原分句的 ID、偏移和摘录均可精确恢复。原型的 Schema、来源审核片段和原文载荷保持与对应完整组装相同。此结果用于离线诊断。 [无损跨度回归](../../tests/unit/test_preparation_prompt_budget.py)

v12 解析对照使用相同的 108 条 `UNRESOLVED` 分句和 0 条绑定。留存 Schema8 见证可在本地解析。仅换入固定的规范 Schema12 候选后，解析在 `draft` 返回 `union_tag_invalid`。独立的 Schema12 候选为 3,386 UTF-8 字节，哈希见上文。P0 独立真值按夹具字段顺序进行紧凑序列化后为 3,630 UTF-8 字节。两者是独立工件。完整 Schema12 提取响应和全部必需绑定仍待定义和测量。 [解析边界回归](evidence/2026-12-09-stock-specific-branch-retirement/109-test_pma_x05_sizing_order.py.archive) · [P0 独立真值](evidence/2026-12-09-stock-specific-branch-retirement/041-pma-x05-p0-composition-truth.json.archive)

`EVA-S03` 仍定义历史 Schema8 v12 用例，`plan-extract-v13` 属于 Schema10 显式入口。工程默认的 `deepseek-flash`、8,192 输出 token 和两次重试与要求的 4,096 token 和零重试不同。留存材料中未找到获准的 X05 Schema12 提取版本及确切配置组合、匹配的本地 tokenizer，或该组合下带用量的未截断 X05 响应。**4,096 token 可行性继续待证。** 下一步先评审版本化提取表示，并把完整来源关系对照到输出，再按选定模型复算完整提示和响应。 [版本和活动约束](../specifications/monitoring/SPEC-extraction-v12-acceptance.zh-CN.md#eva-s04--版本调用与外部授权) · [配置默认值](../../src/trade_plan_monitor/config.py)

### Schema12 最小输出评审

隔离诊断样本 `x05-offline-output-review-v1` 保留确切 Schema12 候选、留存原文 SHA-256、证据行、关系和未决项。每条证据包含确切的 Unicode 半开跨度，以及实际候选路径、显式语义声明或两者。以证券身份为例，`[13,30)` 绑定两个路径，而现有分句表在 25 和 31 处切分。输出通过显式路径读取候选中的值。独立义务 ID、评审对照表和重复引文均留在输出之外。

留存的 63 条义务中，27 条可由字段或闭合结构表达，32 条需要版本化语义或字段与关系的组合，2 条为账户事实未知的来源声明，2 条涉及人工启用。较早条目和修订条目可复用同一证据。对照表将 63 条逐项对应到 48 组精确跨度和 53 条显式路径引用。5 条关系分别保留人工启用、P0、费用、单次取整和预览所需的有序或关联证据。重读复用 4 个既有关系分析器。P0 组合回归也改用重读的候选，并用独立关系图核对 13 项输入。[义务对照表](evidence/2026-12-09-stock-specific-branch-retirement/038-pma-x05-offline-output-review.json.archive) · [离线输出回归](evidence/2026-12-09-stock-specific-branch-retirement/087-test_pma_x05_offline_output.py.archive) · [P0 组合回归](evidence/2026-12-09-stock-specific-branch-retirement/090-test_pma_x05_p0_composition.py.archive)

候选重复填写的规则级 `ordinary_rules[0].validity` 仍为 `SOURCE_SCOPE_UNVERIFIED`。原文明确的是计划有效期和信号的下一交易日窗口。独立的规则截止日仍需来源证据或获准的继承口径。样本使用原候选，同时固定其语义哈希和完整 JSON 哈希。完整哈希也会拒绝在元数据中虚构报告时间或参考价格。持仓、现金和成本声明保持未知。人工前提保留为要求，实际启用与权限仍需独立证据。

由 `_encode_sample` 生成的规范 JSON 为 11,090 UTF-8 字节，SHA-256 为 `8247d567112c6cdddcec09f33d260d644b4fb3054541a04a8f5ed77bc09dece1`。重读保留空值、数组、跨度和关系顺序。删除绑定、错路径或跨度、将 S1 改成 `ANY`、丢失风险前提、交换取整顺序或把未决项错误标成已处理时均被拒绝。这是面向固定候选的独立评审诊断夹具。字节数与供应商输出 token 分开记录，仍需选定确切提示，并提供匹配的 tokenizer 或同配置下附用量的响应。

随后验收的路径前缀原型用 6 个精确前缀编码 53 条路径引用中的 37 条。规范 JSON 为 **10,051 UTF-8 字节**，减少 1,039 字节，SHA-256 为 `6eef4193419634fb912b91c02ec60fe839447a9fe1b74b995e48836ae2cfb450`。展开可逐字节恢复 11,090 字节样本，再通过同一套证据和候选重读。前缀错序、索引缺失或越界、空后缀以及换成其他有效路径均被拒绝。两份载荷均用于离线诊断，4,096 token 预算仍待证。[前缀往返及拒绝回归](evidence/2026-12-09-stock-specific-branch-retirement/087-test_pma_x05_offline_output.py.archive)

### 规则有效期与计划到期

留存 Schema12 候选在 BUY 规则内复写了计划日期。隔离测试用原候选与另建的 `PLAN_ACTIVE` 变体对比，仅 `ordinary_rules[0].validity` 不同。变体内容 SHA-256 为 `3e7964bbe38fa4d15419241f944a82533ceaefd4c720a9402609e11a250adb5a`，与留存候选不同。两种表示均通过离线编解码往返，使用同一原文字节与计划范围。

用现有准入判断及通过结构校验的 SSE 合成日历，分别核验计划日期和信号窗口。假设已显式启用，`2026-12-30` 确认时，两种表示在 `2026-12-31` 均通过日期门槛。若在计划最后一日 `2026-12-31` 确认，合成夹具的下个开放日 `2027-01-04` 仍匹配信号窗口，但两种表示均因执行日超出计划有效期而阻断。隔离证明保留 100 股冻结计划量，且无执行权限。运行时在普通执行前检查这一计划门槛。[X05 到期回归](evidence/2026-12-09-stock-specific-branch-retirement/100-test_pma_x05_rule_validity.py.archive) · [运行时准入门槛](../../src/trade_plan_monitor/runtime/daily_service.py)

留存证据缺少覆盖 2027 年首次开市的认证 SSE 日历。夹具的休市日期和首个开放日均为合成数据，实际年末开市状态和后续交易日保持未知。原候选仍保留，规则来源范围继续为 `SOURCE_SCOPE_UNVERIFIED`，本片保持 `PARTIAL_OFFLINE`。

后续重读分别覆盖日历缺失、漏掉中间休市行、后继交易日前驱错配，以及把后继开放日换成其他交易所。两种表示均返回 `MISSING_INPUT`，下一交易日保持未知，冻结的 100 股保持原值，仍无权限。完整夹具中的日期门槛结果相同，但两种表示的候选哈希不同，任一版本的冻结信号错绑到另一版本时均被拒绝。[日历和候选边界回归](evidence/2026-12-09-stock-specific-branch-retirement/100-test_pma_x05_rule_validity.py.archive)

### 用户确认的 PLAN_ACTIVE 口径

X05 的用户确认口径为普通 BUY 规则仅继承计划有效期。计划日期 `[31,55)` 与单次信号窗口 `[809,820)` 各自保留精确原文证据。`[56,70)` 的人工显式启用仍为前置要求。候选使用 `ordinary_rules[0].validity.mode=PLAN_ACTIVE`，并单独登记用户确认依据。每个信号仍仅在下一交易所交易日有效，执行还须落在计划日期内。该解释不授予实际启用或执行权限。

新离线样本 `x05-plan-active-output-review-v1` 的候选内容 SHA-256 为 `3e7964bbe38fa4d15419241f944a82533ceaefd4c720a9402609e11a250adb5a`。确切的 3,337 字节候选 JSON 哈希为 `6bc3f84fc05e97efb1f1a690d2bc244f15702db08caaf1d5d83d34cc4b18d494`。11,165 字节的规范输出 SHA-256 为 `7f43fb2f2330edf5423e76ff1dc5e647f5c00a372f27e8a945f798eeda1d18cf`。已用新候选重读 63 条义务和 5 条关系。单次信号窗口使用单独精确证据行，共 49 条来源证据和 53 条路径引用。新样本的规则范围缺项已解决，仍保留 `approval=OFFLINE_ONLY`。留存 `DATE_RANGE` 样本、原未决记录、候选哈希和输出字节均作为历史证据保留。

离线分析器拒绝缺少确认、使用历史规则表示或错绑跨度。同文的费用表日期 `[1318,1342)` 作为计划日期证据时会被拒绝。重读时新旧候选不能互换。两种样本均保持 `PARTIAL_OFFLINE`。实际年末交易所日历、正式提取及 4,096 token 门槛仍待证。[PLAN_ACTIVE 对账输入](evidence/2026-12-09-stock-specific-branch-retirement/044-pma-x05-plan-active-output-review.json.archive) · [离线输出回归](evidence/2026-12-09-stock-specific-branch-retirement/087-test_pma_x05_offline_output.py.archive)

后续紧凑输出继续区分单次信号路径和用户确认口径。规范紧凑载荷为 **10,126 UTF-8 字节**，减少 1,039 字节，SHA-256 为 `4ec2cfb4f5bce2edcf72fb85947b50f1a32acf2e8af795bc8428737fdef3b83a`。展开后逐字节恢复 11,165 字节样本。错用历史样本标签、把 `validity.mode` 绑到信号窗口、错用费用表日期或把用户确认冒充原文证据均被拒绝。v12 默认解析器拒绝两种编码中的 Schema12。输出 token 预算仍待证。[PLAN_ACTIVE 紧凑重读](evidence/2026-12-09-stock-specific-branch-retirement/087-test_pma_x05_offline_output.py.archive)

### 正式提取准入评审

本轮沿用固定的 `PLAN_ACTIVE` 候选及上文单列的用户确认依据。以完整 1,522 码点原文和 108 条规范分句，在干净快照 `3bcc4d9` 离线重组 `plan-extract-v12`，复现 52,253 字符、56,015 UTF-8 字节，SHA-256 为 `d4f62e47629df396f8e6423b722cf593412b0222dc242c2dd377fab978fc91ec`。工作树诊断复现 53,816 字符、57,578 字节，SHA-256 为 `8421113604a1bd763c7116b8b05b9d23c80a9b6224cdc091083c772d98cb5de5`。两种组装均被现有 50,000 字符请求校验拒绝。Schema8 v12 保持历史基线，v13 仍是 Schema10 入口。[提示注册](../../src/trade_plan_monitor/ai/prompts.py) · [请求校验](../../src/trade_plan_monitor/ai/provider.py)

| 准入项 | 最小证据与当前结果 |
| --- | --- |
| 版本和完整输入 | 单独获准的指令／模板及输出版本，含完整原文和用户确认上下文的最终消息、50,000 字符内的长度及精确字节 SHA-256。此前 49,450 字符的跨度原型仍沿用 v12 输出 Schema。未找到获准的 Schema12 组装。 |
| 输出契约 | 固定确切输出 Schema、解析器及覆盖／归一化版本。独立验收须用完整响应核对 63 条义务和 5 条关系，区分用户确认的规则范围、计划日期及信号窗口。10,126 字节紧凑样本已证离线可还原。固定候选和义务对照表由独立验收使用。 |
| 确切模型配置 | 无密钥记录配置的供应商、端点身份、模型及可取得的部署／修订、响应格式、温度和超时。沿用 50,000 输入字符、4,096 输出 token、30 秒截止、应用和传输零重试。工程默认值和其他原文的历史调用尚不能证实这一 X05 配置。 |
| 4,096 token 预算 | 匹配的本地 tokenizer 加确切序列化，可用于测量离线可行性。实际活动证据须在授权后取得同配置、未截断且有完成用量的完整原始响应。留存材料缺少此 X05 配置的上述证据，预算继续待证。 |

原正例预期仍为 `PASS_FOR_HUMAN_REVIEW`，本轮保持 `PARTIAL_OFFLINE`，供应商调用为 0。仍沿用 T13 冻结、T14 独立评分和 T15 授权门槛。[活动约束](../specifications/monitoring/SPEC-extraction-v12-acceptance.zh-CN.md#eva-s04--版本调用与外部授权)

### 完整离线提示预检

后续 `x05-plan-active-input-preflight-v1` 组装全部 1,522 个原文码点及 108 条规范分句，保留原有 ID、偏移和摘录。独立的受信上下文只含已确认的 BUY 规则口径。提示包含确切且完整的紧凑响应 JSON Schema 及有序路径前缀。指令 SHA-256 为 `4a2f64f1464faa71136ece63ade781f255ff97c26bee14127525262c6670fd03`。固定候选、预期响应、独立真值和评分对照表均留在输入之外。

| 组装环境 | 字符数 | UTF-8 字节数 | 剩余字符 | 提示 SHA-256 | 完整输出 JSON Schema SHA-256 |
| --- | ---: | ---: | ---: | --- | --- |
| 干净快照 `3bcc4d9` 加预检测试 | 45,246 | 48,978 | 4,754 | `117264d33922df3cda8f6b9caf5cad5252b74f5ad60c84cf5e821a5888810560` | `169f214a43e0dd3c2a5637119ff003c6b80f5af393f7f7dd0165bceaa18df5e8` |
| 工作树诊断 | 48,458 | 52,190 | 1,542 | `cb62c718b3446e39db48015cb22a0981f4424b8960d1eca82a9e0c4e0e15327e` | `5201b61834dc2b4dff2aca3bd432b92ba3c3f9a178b4722f324d592456153f40` |

两种组装均用禁用的合成配置通过现有 50,000 字符校验。工作树既有扩展使响应 Schema 增加 3,212 字符。两个投影均保留完整原文、Schema 约束和每条分句。原文内嵌标记、原始换行及非 BMP 码点均通过无损编码测试。现有提示注册入口拒绝此离线标识。

输入预检测量了应用消息和完整响应结构。可用于生成的正式契约仍需独立于固定样本，明确语义分组和等价表达，并在计量前记录确切模型和配置。4,096 token 结果继续待证，本轮保持 `PARTIAL_OFFLINE`。[离线提示回归](evidence/2026-12-09-stock-specific-branch-retirement/095-test_pma_x05_prompt_readiness.py.archive)

### 离线响应语义评分

`PLAN_ACTIVE` 评分先核对固定候选的完整 JSON 哈希和内容哈希、原文 SHA-256 及样本标识，再用独立留存对照表核验响应。49 个来源证据用途通过精确跨度定位，5 条关系通过各自算子定位。候选引用必须解析到完整的实际路径。所有检查通过后，按独立对照表核记 63 条义务和 5 条关系，状态保持 `PARTIAL_OFFLINE`。

明确接受的等价形式包括 JSON 格式变化、证据和关系别名及其一致引用、同条证据内的路径换序、已列明的独立 AND 条件或启用前提换序，以及指数 `LT` 比较同时互换两端并改为 `GT`。允许换序的条件清单覆盖破位和偏弱比较、正常状态的两个为假前提、两项强势收益率和 S2 的两项同日比较。其余数组保留各自语义位置，包括 P0 输入约定、市场优先级、取整顺序、费用项目和预览输入。

原样响应与改格式、改别名、换序的等价响应均得到相同的独立评分。逐项反例拒绝缺信号路径、同文费用日期错绑、仅换两端而方向不动、由严格改为含等、丢失 S1 风险前提、S2 跨日均线引用、缺数归为正常、改动市场优先级、提前取整、缺费用或预览依赖及删除 `OFFLINE_ONLY` 记录。原有固定历史输出重读沿用其既有行为。[独立离线评分回归](evidence/2026-12-09-stock-specific-branch-retirement/097-test_pma_x05_response_semantics.py.archive)

后续直接将紧凑响应展开后交给同一评分器，带等价别名的紧凑版仍通过 63/5 核验。重复跨度、路径、关系算子或启用输入均不能补足缺项。缺证据或关系、悬空图引用、S1 自引用、P0 输入换位、用数字 `0` 代替布尔假，以及正确前缀解出错误字段均会被拒绝。重复 JSON 键或冒充确认来源在语义评分前即失败。[紧凑语义评分回归](evidence/2026-12-09-stock-specific-branch-retirement/097-test_pma_x05_response_semantics.py.archive)

### 纳入等价规则的离线提示

`x05-plan-active-input-preflight-v2` 只在离线指令中加入已验收的响应等价规则。规则描述一致的局部别名、路径无重复换序、有限清单中的独立合取项和启用输入换序，以及严格指数比较的镜像形式。策略图输入位置、市场优先级、取整步骤、费用项目和预览输入保持顺序。精确来源绑定、用户确认口径和独立评分继续分别保留。

| 组装环境 | 字符数 | UTF-8 字节数 | 距 50,000 上限的余量 | 完整提示 SHA-256 |
| --- | ---: | ---: | ---: | --- |
| 干净快照 `0ba2f25` 加 v2 提示测试 | 46,191 | 49,923 | 3,809 | `43c1e1e60ecae359301c32baa298a3b6b77120e4460538794b7d749217dcb309` |
| 工作树诊断 | 49,403 | 53,135 | 597 | `36789728a9681fd5f3a2fdd0a34db4ba0f215f0f9b9b06623a50dd162d207911` |

两个投影均增加 945 字符，完整指令 SHA-256 为 `de68ff1210bc0b14902f1b739162563c747e86f2214a4534b0aeca83f193a74c`。确切响应 Schema、用户确认口径和含全部 108 条分句的原文载荷，与各自 v1 投影的哈希一致。两次均在禁用的合成配置下通过原输入上限。草案保持离线，状态为 `PARTIAL_OFFLINE`，4,096 token 仍待证。[完整提示回归](evidence/2026-12-09-stock-specific-branch-retirement/095-test_pma_x05_prompt_readiness.py.archive)

后续将完整组装的 v2 提示与单独构造的合成紧凑响应对照。对照逐项核验确切原文字节与 SHA-256、全部分句记录、响应标识及 Schema、固定前缀顺序和用户确认。无损展开后，等价响应在独立评分中仍通过 63/5。历史提示或响应标识、替换的响应 Schema、改原文仍沿用旧哈希、漏分句、改动确认或响应前缀错序均被拒绝。该对照记录本地兼容性，实际模型生成、用量和输出 token 预算仍待证。[提示与评分对照回归](evidence/2026-12-09-stock-specific-branch-retirement/097-test_pma_x05_response_semantics.py.archive)

### X05 单例待准入记录

单例条目登记留存原文字节、固定 `PLAN_ACTIVE` 候选的内容及传输哈希、独立的用户确认、留存真值提案及实际独立评分对照表。两种环境分别登记完整 v2 提示和确切响应 Schema。干净快照锚定 Git 提交 `b8261e2bf9253b2248aee0d37c3d96d455bd3c76`。同一基线的工作树只记录当时诊断结果。[单例条目](evidence/2026-12-09-stock-specific-branch-retirement/042-pma-x05-pending-admission.json.archive)

| 组装环境 | 提示字符数 | UTF-8 字节数 | 完整 v2 提示 SHA-256 | 完整响应 Schema SHA-256 | 独立评分证据 SHA-256 |
| --- | ---: | ---: | --- | --- | --- |
| 干净快照 | 46,191 | 49,923 | `43c1e1e60ecae359301c32baa298a3b6b77120e4460538794b7d749217dcb309` | `169f214a43e0dd3c2a5637119ff003c6b80f5af393f7f7dd0165bceaa18df5e8` | `4a90ac1397acbbb1bf03edc64169e3eeb655d3925807ca6c6127994fb7611827` |
| 工作树诊断 | 49,403 | 53,135 | `36789728a9681fd5f3a2fdd0a34db4ba0f215f0f9b9b06623a50dd162d207911` | `5201b61834dc2b4dff2aca3bd432b92ba3c3f9a178b4722f324d592456153f40` | `6b3572437427790a2cd59de8cf95cecc2559c6e7798ae88c0f1cdf7ac8d1a98f` |

同一份 10,144 字节的等价紧凑合成响应在两种环境均通过 63 条义务和 5 条关系核验，SHA-256 为 `be120d185bbe89aa76c0614b6abef15aa26e3c648cd54d27c250fd1eb34e2407`。评分证据以规范 JSON 消息计算 SHA-256，纳入案例 ID、合成证据类型、全部共用身份哈希、确切提示和 Schema 哈希，以及评分器返回的两组有序 ID 清单。留存原文按原始字节计，独立确认和实际评分对照表按规范 JSON 计。

两份完整提示均在 50,000 字符内。30 秒期限和零重试上限通过禁用的合成配置核验。X05 的确切供应商、端点、模型、部署或修订版本、响应格式及生成设置均未证实。留存材料缺少匹配的本地 tokenizer 及确切序列化，也缺少匹配且未截断、含完成用量和结束原因的完整原始响应。4,096 token 结果保持 `UNVERIFIED`。本条目保留历史预期 `PASS_FOR_HUMAN_REVIEW`，记录 `PARTIAL_OFFLINE`、供应商调用 0 次及待冻结状态。

后续回归在两个环境分别复算登记项，混用另一环境的 Schema 或评分证据哈希均会失败。另一份合成响应即使同样得到 63/5，也无法替换已登记的响应字节。缺输出计量证据时，将预算标为已验证同样会失败。干净快照的扩展离线回归通过 1,010 项。工作树的 X05 定向回归通过全部 732 项，扩展回归通过 1,006 项，另有 4 项既有盛新 04 输入预算测试仍超过原 50,000 字符上限。[待准入证据回归](evidence/2026-12-09-stock-specific-branch-retirement/091-test_pma_x05_pending_admission.py.archive) · [既有提示预算回归](../../tests/unit/test_preparation_prompt_budget.py)

### X05 留存模型配置和输出计量复核

以单例条目中的固定 `PLAN_ACTIVE` 内容及传输哈希，以及两种环境各自的完整 v2 提示和响应 Schema 哈希检索。核查范围包括 PMA 缓存、留存验证资料、构建证据和测试夹具。命中项为离线对照表、待准入记录和本地生成的评分记录。留存语义真值归档中的 X05 条目记录物理调用 0 次，且无原始响应、结束原因或用量。在已核查材料中未发现匹配的模型或计量记录。干净快照和工作树的定向离线回归分别通过 43 项。[单例条目](evidence/2026-12-09-stock-specific-branch-retirement/042-pma-x05-pending-admission.json.archive) · [证据绑定回归](evidence/2026-12-09-stock-specific-branch-retirement/091-test_pma_x05_pending_admission.py.archive)

| 核查项 | 留存结果和缺口 |
| --- | --- |
| 供应商与端点 | X05 的两种组装均未证实。预检使用位于 `https://ai.example.test/v1` 的禁用测试供应商 `offline-v4`。X05 v2 标识仅用于离线组装。 |
| 模型与修订 | 两种组装均缺少请求模型、解析后的模型身份、部署或修订版本的绑定。配置中的模型别名和较早的回执均无法证明该修订版本。 |
| 生成设置 | 缺少匹配的请求记录来证明实际温度、响应格式、思考模式（若支持）、token 上限、期限及重试设置。离线校验器使用 50,000 输入字符、4,096 输出 token、30 秒和零重试。通用默认的 8,192 输出 token 和两次重试不能证明 X05 配置。 |
| 本地 tokenizer | 未找到匹配该模型的 tokenizer 实现及修订、词表、特殊 token 或完成用量的计量规则。确切模型绑定缺失，无法离线计量。 |
| 完整输出序列化 | 完整的紧凑合成 JSON 可复现，为 10,144 个 UTF-8 字节，SHA-256 见单例条目。序列化使用排序键、紧凑分隔符和原样 Unicode。这是本地构造的应用层 JSON，独立评分索引分开保留。供应商证据中的对应生成文本应取留存返回的 `choices[0].message.content`，外层 HTTP JSON 在该文本之外。未找到匹配的生成文本或特殊 token 的模型计量规则。 |
| 留存响应及用量 | 未找到匹配的完整原始响应、最终结束原因和 `usage.completion_tokens`。留存的 `deepseek-flash` 回执记录 `finish_reason=stop` 和 3,469 个完成 token，归属 `plan-extract-v9`，原文及提示哈希均不同。原始响应的哈希与该历史回执一致。该用量不能归属 X05 v2。 |

结果为 `model_configuration=null`、`output_token_evidence=null`，`output_budget_status=UNVERIFIED`。4,096 token 继续待证。本次核查保持 `PARTIAL_OFFLINE`，供应商调用为 0，T13 全表仍待冻结。[禁用配置预检](evidence/2026-12-09-stock-specific-branch-retirement/095-test_pma_x05_prompt_readiness.py.archive) · [响应序列化](evidence/2026-12-09-stock-specific-branch-retirement/087-test_pma_x05_offline_output.py.archive) · [历史回执](evidence/2026-10-22-ai-source-review-contract/live-verification.json)

### X05 待冻结记录仍缺的证据

| 缺口 | 所需证据 |
| --- | --- |
| 完整独立真值与来源覆盖 | 留存未冻结提案（`corpus-truth-proposal-semantic-review-unfrozen-20261028.json`，SHA-256 `0f31b793289c24cc123bfffb19326ff1719de2de9b531d3d14ce05b459898c07`）定义了 `X05-REL-COMPLETE-P0` 的 13 项输入，普通路径 `[745,780)` 和禁止绕过分句 `[947,961)` 验收后，13 项均可对照到具名的局部证据。普通路径组合回归已按留存真值对照全部 13 项，并核验阻断分支。P0 输入之外，证券身份和两条指数回看声明也已有直接的局部证据。 |
| 版本表示与准入 | `EVA-S03` 保留 Schema8 v12 基线及原始正例预期。确切的 Schema12 单次取整表示已有离线证据，仍缺获准的版本化抽取表示、可复现的完整来源映射，以及输出和来源审核保留全部必要关系的证据。历史 Schema8 见证和三项 P2 诊断仍作为基线记录。 |
| 请求和输出预算 | 上述完整 v12 基线与无损原型测量保留确切原文。选定版本后仍须提供全量组装、提示和契约哈希、原上限内的输入字符数，以及同一模型和配置下完整输出及全部必要绑定能放入 4,096 token 的证据。 |
| 单例清单证据 | 补齐并独立复核单例条目，登记原文及脱敏哈希（留存提案中两者相同）、全文及边界、允许的默认值和排除范围、人工专属步骤，以及确切提示／Schema／覆盖规则版本、供应商／模型和无密钥资源配置。保留原始 v12 基线和 Schema12 离线结果各自的身份。 |

本次 X05 对账结果为 `PARTIAL_OFFLINE`，供应商调用为 0。T13 的 12 例冻结仍开放，独立评分和实际供应商验收分别留在 T14 和 T15。[T13 证据矩阵](pma-t13-obligation-matrix-2026-11-16.zh-CN.md#tom-06--12例准备与活动预算核对) · [T13 至 T15 任务边界](../../tasks/plan-monitor-assurance.zh-CN.md#pma-t13--冻结语料来源分类与独立真值)

## 兼容和准入边界

| 范围 | 验收边界 |
| --- | --- |
| 旧计划和证据 | Schema8 / `condition-plan-v4` / `pretrade-policy-v1` 保留现有计算、规范内容及 `plan-review-content-v5` 哈希。既有 `p2-pretrade-evidence-v1`、`p2-economics-v1`、`p2-consumed-v1`、已持久化审核和冻结的 `backtest-run-v9` 输入在受支持路径中保留原身份和行为。`prepared-loop-plan-v1` 和 `prepared-loop-plan-v2` 保留各自的格式与哈希。Schema9 / `condition-plan-v5` 继续复用现有 P2 准备及 `backtest-run-v10`。 |
| 计划和草稿编解码 | 既有完整计划 JSON/YAML 编解码及通用 JSON 草稿编解码保留各自的支持版本。在既有读写入口验证拟议载体被拒绝。带旧 Schema8 标识的新数量政策也须拒绝。拟议的显式离线读取器只接受确切版本组合，并拒绝旧格式及错配输入。 |
| 公开与持久化路径 | 首片对拟议载体保持草稿保存、审核预览及确认、激活、经济性预览、冻结准备及选择、运行及回放准入关闭。拒绝须发生在持久化、授权、创建信号或执行之前。旧行为及拒绝诊断保留在原受支持路径。 |

此表为拟议载体的兼容验收要求。留存原文和 Schema8 见证已具备。Schema12 使用显式离线入口 `load_schema12_plan_json`、`dump_schema12_plan_json` 和 `schema12_plan_content_sha256`。[计划读取器](../../src/trade_plan_monitor/domain/plan_codec.py) · [草稿读取器](../../src/trade_plan_monitor/domain/daily_plan_validation.py) · [P2 证据契约](../specifications/monitoring/CONTRACT-market-linkage-p2.zh-CN.md#mlp2-k03--依据api及冻结) · [冻结准备](../../src/trade_plan_monitor/backtest/preparation_review.py) · [冻结回放分派](../../src/trade_plan_monitor/backtest/loop_input.py) · [既有隔离模式](../specifications/monitoring/SPEC-x09-fixed-indicator-threshold.zh-CN.md)

留存见证经过现行审核仍返回两项 `P2_LEVEL_EVIDENCE_REQUIRED` 和一项 `P2_LEVEL_REFERENCE_MISMATCH`。这是独立于 `PREVIEW_ONLY` 计算的准入缺口。数量片保留现行审核行为和空价位佐证。[现有 P2 审核](../../src/trade_plan_monitor/ai/p2_review.py)

## 最小离线验收

| 检查 | 必须得到的结果 |
| --- | --- |
| 原文及编解码往返 | 核对原文哈希、四个跨度和确切取整关系。显式 JSON 解码、规范编码和重读保留数量政策及其新内容哈希。留存 Schema8 见证保持原内容哈希和两阶段计算。 |
| 分支及档位边界 | `close = 1000` 分、网格 100/100 时，使用 `29.999, 30, 59.999, 60` 分四个 ATR 值。验证乘数依次为 `1, 0.5, 0.5, 0.25`，正常／S0 候选依次为 `1000, 500, 500, 200`，偏弱／S1 候选依次为 `500, 200, 200, 100`。 |
| 取整顺序和网格 | 复用反例两行并比较确切的未取整上界。在 125 股上界下，最低量／递增单位为 200/100 时无候选量。即使其他输入符合条件，两条例外仍保持禁用。 |
| 未知与整笔容量 | ATR／收盘价缺失或不可比、收盘价为零、市场状态未确定、最低量或递增单位缺失、容量未知均阻断。对 `q = 100`，剩余容量为 100 时整笔可容纳，为 99 时整笔阻断。仅容量阻断时保留计划 100 股。 |
| 预览及旧入口拒绝 | 保留 `PREVIEW_ONLY` 和空 `level_evidence`。缺预览报价或费用表不适用时，估算保持未知，数量计算不增加门槛。用新载体、错配的版本组合及伪装成 Schema8 的新策略验证上述拒绝边界。用留存夹具验证旧 Schema8/9 兼容。所有结果均为离线结果，不产生权限。 |

首片批准范围为离线验证。X05 完整来源准入和 T13 冻结仍开放。
