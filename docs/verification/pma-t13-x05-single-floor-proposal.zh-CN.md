# PMA-X05 单次取整方案

**已批准隔离首片。** 本方案覆盖 X05 普通 BUY 的数量规则及首个隔离验收切片。X05 保留 `PASS_FOR_HUMAN_REVIEW` 正例预期。来源覆盖、输出预算与 T13 冻结仍待完成。

## 原文与方案

沿用留存的 3,388 个 UTF-8 字节（1,522 个 Unicode 码点），SHA-256 为 `042a9306390fe19da801115f26e14ebf951c94dae77bc9fb2b84cba7e6b9cb29`。独立记录 `X05-REL-SIZING-SEQUENCE` 固定 ATR14 输入 `[972,1009)`、1,000 股基数 `[1010,1021)`、档位 `[1025,1073)` 及取整顺序 `[1089,1118)`。留存 Schema8 见证的内容哈希为 `67769d8fd7c344be6d750e28a68320fae6cfba43d8feb145f13f433311c33b4b`，用于旧行为对照。[留存原文](../../tests/fixtures/plan_assurance/pma-x05-source.txt) · [独立关系](../../tests/fixtures/plan_assurance/pma-x05-sizing-truth.json) · [既有回归](../../tests/unit/test_pma_x05_sizing_order.py)

X05 取整顺序使用确切离线组合 `schema_version=12`、`condition-plan-v8` 和 `pretrade-policy-v2`。载体保留完整计划形状，只有一条 TACTICAL BUY，风险和提醒列表为空，两条例外均禁用，无公开权限。显式 JSON 编解码写出键排序的紧凑 UTF-8 JSON。内容哈希使用 `plan-review-content-v9` 域、NUL 分隔符及上述规范 JSON，去除 `plan_id`、`version`、`name` 和 `metadata`。首片涵盖该模型、编解码、哈希和纯数量计算。公开入口和持久化入口分别留待后续评审。[现有 P2 契约](../specifications/monitoring/CONTRACT-market-linkage-p2.zh-CN.md#mlp2-k01--版本及字段归属)

## 计算与保留规则

设 `B = 1000` 股。以同一已核实的完整官方前复权口径计算精确比值 `ATR14(D) / close(D)`，据此选择档位乘数 `v`。档位左闭右开，依次为 `[0, 0.03) → 1`、`[0.03, 0.06) → 0.5`、`[0.06, +∞) → 0.25`。复用既有 ATR14 公式和预热规则。正常或过渡使用 S0 和 `f = 1`。偏弱使用 S1 和 `f = 0.5`。两条普通路径均无额外的相对强势门槛。明显破位或状态未知时阻断该 BUY。两条例外保持 `DISABLED`。[留存原文](../../tests/fixtures/plan_assurance/pma-x05-source.txt) · [既有 ATR 与 P2 数量规则](../specifications/monitoring/SPEC-market-linkage-p2.zh-CN.md#mlp2-s05--数量费用与时间语义)

设 `L` 为已核实的官方网格 `minimum + k × increment` 与正数 100 股倍数的交集，其中 `minimum` 为最低量，`increment` 为递增单位，`k ≥ 0` 且为整数。`floor_L(C)` 取小于或等于确切上界 `C` 的最大合法股数。该集合为空时没有候选量。

| 计算 | 顺序 |
| --- | --- |
| 现有 P2 | 先求 `Q0 = floor_L(B × v)`。正常使用 `Q0`。偏弱再求 `floor_L(Q0 × f)`。 |
| 拟议 X05 | 先求未取整的档位量 `B × v`，再求大盘调整后的确切上界 `C = B × v × f`。最后一次求普通候选量 `q = floor_L(C)`。 |

档位比较和因子相乘均使用精确算术。观察缺失或口径不可比、官方网格缺项、容量未知均阻断。算出 `q` 后再检查 3,000 股持仓上限和整笔容量，保留原候选量 `q`。数量仍为派生量，不添加固定 `base_quantity`。本方案只覆盖 TACTICAL BUY。原文要求冻结入选数量，仅在下一交易所交易时段有效，每个机会只使用一次。`PREVIEW_ONLY` 仍只提供预览，保持无最低净收益或盈亏比门槛，`level_evidence` 为空。这些原文规则在隔离模型中保留。[留存原文](../../tests/fixtures/plan_assurance/pma-x05-source.txt) · [独立关系](../../tests/fixtures/plan_assurance/pma-x05-sizing-truth.json)

`calculate_x05_single_floor` 接收已核实的同一交易时段 ATR14 和收盘价（单位为分）、市场状态、官方网格和已知总持仓。返回确切数量上界、合法候选量和阻断原因。结果不带权限。 [离线数量计算](../../src/trade_plan_monitor/decision/x05_single_floor_sizing.py)

### 已有反例

在 `ATR14 = 60` 分、`close = 1000` 分且市场为 WEAK 时，档位量为 250 股，拟议上界为 125 股。这两项价格是测试输入。[既有回归](../../tests/unit/test_pma_x05_sizing_order.py#L63)

| 最低量／递增单位 | 现有 P2 档位 Q0 | 现有 P2 偏弱上界及结果 | 拟议上界及合法候选 |
| --- | ---: | --- | --- |
| 100 / 100，本地规则表在 2026-11-02 适用 | 200 | 100 → 100 股 | 125 → 100 股 |
| 100 / 200，合成网格 | 100 | 50 → 无普通候选，旧测试授权 0 股 | 125 → 100 股 |

合成网格用于区分两种计算。拟议的 100 股是离线候选量，不带权限。

## 离线来源证据

`analyze_x05_sizing_source_offline` 将 `X05-REL-SIZING-SEQUENCE` 及其四个留存跨度与 Schema12 内容哈希绑定。它核对 1,000 股基数、准确的三档、原生单次取整政策和 3,000 股持仓上限。上限、大盘因子和整笔检查分别引用辅助跨度 `[318,329)`、`[745,780)` 和 `[781,801)`。原文字节、证券、基数、档位或上限被换改，以及传入旧候选时均拒绝。结果为 `PARTIAL_OFFLINE`，无权限。行情观察、账户事实及正式来源准入仍需独立证据。[来源核验](../../src/trade_plan_monitor/ai/source_x05_offline.py) · [定向回归](../../tests/unit/test_pma_x05_sizing_order.py)

`analyze_x05_preview_source_offline` 核对 `X05-REL-PREVIEW-ENTRY-AND-LEVELS`，包括两阶段入场取价、`PREVIEW_ONLY`、1,200 分目标与 800 分风险估算、无经济性门槛及空价位佐证。旧候选的正式覆盖回归拒绝全部五个全局价位字段，也拒绝升级为 `REQUIRED` 并补入两项经济性门槛。试绑分句仍为 `UNRESOLVED`，无绑定路径。旧见证哈希和三项 P2 审核诊断原样保留。本结果覆盖预览价位含义。正式准入和执行各自需要独立证据。[独立预览关系](../../tests/fixtures/plan_assurance/pma-x05-preview-truth.json) · [预览回归](../../tests/unit/test_pma_x05_preview_source.py)

`analyze_x05_fee_source_offline` 将 `X05-REL-FEE-APPLICATION` 与同一 Schema12 内容哈希绑定。身份和适用范围绑定 `[1279,1394)`，收费及滑点绑定 `[1396,1520)`。费用表 `CORPUS_FEE` 版本为 `v1`，币种为 `CNY`，仅适用 `600000.SH`，有效期为 `2026-11-02` 至 `2026-12-31`，含两端。`ESTIMATE` 来源日期为 `2026-11-01`。佣金率为 `0.0003`，最低 500 分。收费组件仅有 `SELL` 侧 `STAMP`（`0.0005`）和 `BOTH` 侧 `TRANSFER`（`0.00001`），两者均为 `included_in=null`。买入和卖出滑点各 1 分。核验拒绝改值、互换组件费率和错绑跨度。结果为 `PARTIAL_OFFLINE`，无权限。[独立费用关系](../../tests/fixtures/plan_assurance/pma-x05-fee-truth.json) · [费用回归](../../tests/unit/test_pma_x05_fee_source.py)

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
