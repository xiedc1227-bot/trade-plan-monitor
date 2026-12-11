# PMA-X02 独立来源真值复核

> X02 历史原文复核。固定原文分析器及其回归测试已退役。归档保留原始字节，供复核下文的比对证据。查阅方法见[只读归档查询说明](../operations/stock-specific-archives.zh-CN.md)。

## X02-T01 — 来源身份与范围

本复核覆盖 2026-11-26 在 `3d25b74aa78fd2b4193714461a02ed27c2980fa4` 核对的英文构造正例 `PMA-X02`。留存条目为 `.pytest_cache/pma/corpus-truth-proposal-semantic-review-unfrozen-20261028.json` 中的 `cases["PMA-X02"].source_text`。归档 SHA-256 为 `0f31b793289c24cc123bfffb19326ff1719de2de9b531d3d14ce05b459898c07`。将解码字段按 UTF-8 编码得到 2,285 字节、2,285 码点，SHA-256 为 `de189ccc330601cdb9349f295497f388483dc847f6ee2ee9c18794b63ed11b28`。以下均为该精确文本从零开始的半开跨度。六行含 LF 的范围依次为 `[0,228)`、`[228,596)`、`[596,1024)`、`[1024,1432)`、`[1432,1978)` 和 `[1978,2285)`。

断言及向量预期由原文导出。本地见证在预期确定后组装，用于核对既有代码。案例预期仍为 `PASS_FOR_HUMAN_REVIEW`。本次可签收下列原文断言和限定范围内的本地结果。完整原生来源证明与 12 例冻结仍开放。 [验收矩阵](../specifications/monitoring/SPEC-extraction-v12-acceptance.zh-CN.md#L24) · [T13 证据矩阵](pma-t13-obligation-matrix-2026-11-16.zh-CN.md#L105)

## X02-T02 — 计划边界

| ID | 原文跨度 | 独立断言与原生边界 |
| --- | --- | --- |
| X02-P01 | `[0,143)` | 独立模拟标的为 `600000.SH / SSE`。计划 `activation` 使用 `DATE_RANGE`，`2026-11-02` 至 `2026-12-31` 两端均包含。人工显式启用是独立的复核动作。见证中的普通规则使用 `validity.mode=PLAN_ACTIVE`。原文未给单独的规则日期。 |
| X02-P02 | `[144,227)` | `position.max_qty=3000`。CORE/TACTICAL 分配、分配来源和证据均留空。原文没有初始持仓或目标分配。 |
| X02-P03 | `[228,267)` | 价格为元，最小报价变动为一分。元精确换算为分。 `trading_rules.tick_size_fen=1`。 |
| X02-P04 | `[268,376)` | 使用同一已核实供应方的完整正式 QFQ 日线，且与当前报价可比。 `monitoring` 承载 `QFQ`、`ONE_VERIFIED_PROVIDER`、`CURRENT_QUOTE_BASIS`。实际供应方与基准准入需独立行情证据。 |
| X02-P05 | `[377,472)` | 使用 `daily-ta-v2`，MA20/MA60/RSI14 周期为 `20/60/14`，`macd_min_observations=500`。周期属于公式注册表。本例指标谓词只使用 MA20。 |
| X02-P06 | `[473,520)` | `D` 是最近已完成交易时段，偏移为 `0`。运行须确认正式时段和完整行情。 |
| X02-P07 | `[521,595)` | 未知特殊状态阻断。 `trading_rules.special_state_restrictions=BLOCK_UNVERIFIED`。卖出遵守 T+1 和可卖库存。 `settlement=NEXT_EXCHANGE_SESSION` 表达结算策略。已核实交易日历、批次和可卖数量仍需单独证明。 |
| X02-P08 | `[1978,2071)` | `risk_priority=SEVERE_THEN_ORDINARY`、`ordinary_conflict=BLOCK_BOTH`。优先级策略不产生严重风险分支。 |
| X02-P09 | `[2072,2132)` | 原文未提供持仓、现金、成本、批准或成交。任何动作前均需要单独核实账户及复核证据。 |
| X02-P10 | `[2133,2284)` | 整笔 100 股 BUY 必须同时满足经核实的官方最低数量和递增单位、正 100 股模拟网格。未知时阻断，不调整数量。固定规则数量和既有网格助手本身不足以证明 Schema5 的运行准入已接入网格。 |

[原生计划契约](../../src/trade_plan_monitor/domain/unified_plan_models.py#L282) · [公式注册表](../../src/trade_plan_monitor/market_data/daily_indicators.py#L10) · [交易策略字段](../../src/trade_plan_monitor/domain/daily_plan_models.py#L145) · [显式启用](../../src/trade_plan_monitor/web/plan_service.py#L421) · [数量检查助手](../../src/trade_plan_monitor/decision/quantity_policy.py#L56)

## X02-T03 — 普通 BUY

| ID | 原文跨度 | 独立断言与原生表示 |
| --- | --- | --- |
| X02-BS01 | `[596,653)` | 仅一条普通 `TACTICAL BUY 100`。本地见证使用原文的收盘区间叶子，命名观察区留在 `levels`。增加执行时报价区间门槛会添加谓词。 |
| X02-BS02 | `[654,704)`、`[705,715)`、`[740,742)`、`[801,837)` | 外层 `ALL` 要求价格区间和内层 `ANY` 同时满足。价格叶为 `DAILY_PRICE_IN_RANGE`，`field=close`、`offset=0`、`low_fen=1000`、`high_fen=1100`，含两端。 |
| X02-BS03 | `[716,739)` | 替代分支 M 使用 `DAILY_PRICE_COMPARE`，收盘 `GTE` 当日 MA20。价格偏移 `0`，`reference.mode=DYNAMIC`、`indicator=MA20`、`formula_version=daily-ta-v2`、周期 `20`、引用偏移 `0`。 |
| X02-BS04 | `[743,800)` | 替代分支 V 使用 `DAILY_VOLUME_RATIO`，`offset=0`、`baseline=MEAN`、`window=20`、`comparator=LTE`、`ratio="1"`。均量取此前 20 个交易时段且排除 D。本地向量使用完整且可比的观察值。 |
| X02-BS05 | `[838,870)`、`[871,932)` | `OFFICIAL_DAILY_CLOSE`、`NEXT_EXCHANGE_SESSION_ONLY`、`ONE_PLANNED_QUANTITY`。D 可形成信号，只有下一交易所交易时段可以整笔执行 100 股。 |
| X02-BS06 | `[933,1023)` | `ONCE_PER_RULE` 和 `RISK_OR_REVIEWED_INVALIDATION`。符合条件的风险或复核失效取消待执行 BUY。 |

真值公式为 `P AND (M OR V)`，两个替代分支可以同时满足。在数据完整时，`(P AND M) OR (P AND V)` 布尔等价。原文明确规定外层 AND 和内层 OR，因此本例保留精确的 Schema5 嵌套 `ALL(P,ANY(M,V))`。平铺 ALL 会漏掉仅一路满足的正例。平铺 ANY 会绕过强制价界或错误接受只满足价界的样本。

向量中的 D 收盘、其他收盘和门槛均以分计。每条序列为截至 D 的 `n` 个完整观察值。最早收盘使用表中值，中间收盘均填其他收盘，D 收盘单独取表中值。此前成交量除表中指定的最早量外均为 100，D 成交量单独给定。 `n=20` 时 D 前只有 19 个观察值。全程使用同一 QFQ 基准。

| ID | n | D 收盘 | 其他收盘 | 最早收盘 | D 成交量 | 最早成交量 | 预期根结果及区分点 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| X02-B01 | 21 | 1000 | 1000 | 1000 | 101 | 100 | `SATISFIED`。价界和 MA20 等值通过，V 失败。平铺 ALL 失败。 |
| X02-B02 | 21 | 1100 | 1120 | 1120 | 100 | 100 | `SATISFIED`。上端点与 V 等值通过，M 失败。平铺 ALL 失败。 |
| X02-B03 | 21 | 999 | 900 | 900 | 100 | 100 | `UNSATISFIED`。价界以下两个替代分支均通过。平铺 ANY 错误通过。 |
| X02-B04 | 21 | 1101 | 1150 | 1150 | 90 | 100 | `UNSATISFIED`。价界以上 V 通过。平铺 ANY 错误通过。 |
| X02-B05 | 21 | 1050 | 1060 | 1060 | 101 | 100 | `UNSATISFIED`。只有价界通过。平铺 ANY 错误通过。 |
| X02-B06 | 21 | 1000 | 1050 | 1050 | 100 | 80 | `UNSATISFIED`。此前均量为 99。纳入 D 并挤掉最早一根后变成 100，使 V 错误通过。 |
| X02-B07 | 20 | 1000 | 1100 | 1100 | 99 | 100 | `MISSING_INPUT`。M 失败且缺失一个此前成交量。 |
| X02-B08 | 20 | 1000 | 1000 | 1000 | 101 | 100 | `SATISFIED`。M 通过，V 缺历史。 |
| X02-B09 | 21 | 1000 | 1000 | 1300 | 101 | 100 | `SATISFIED`。当日 MA20 为 1000。仅将引用偏移改为 1 后变成 1015，根条件失败。 |

[日线价格和量能叶子](../../src/trade_plan_monitor/domain/daily_plan_models.py#L179) · [日线求值器](../../src/trade_plan_monitor/decision/daily_conditions.py)

## X02-T04 — 普通 SELL

| ID | 原文跨度 | 独立断言与原生表示 |
| --- | --- | --- |
| X02-SS01 | `[1024,1129)` | 仅一条独立的普通 `TACTICAL SELL 100`。原文排除压力区门槛，因此 `zone=null`。无需先发生 BUY，可卖库存仍是独立执行要求。 |
| X02-SS02 | `[1130,1193)`、`[1194,1197)` | 本时段当前已完成五分钟棒的收盘严格低于 950 分。使用 `MINUTE_CLOSE_BELOW`、`timeframe_minutes=5`、`price_fen=950`。 |
| X02-SS03 | `[1198,1278)`、`[1279,1326)` | `ALL` 结合价格叶和 `MINUTE_VOLUME_TO_MEAN_GTE`，`timeframe_minutes=5`、`window_bars=3`、`minimum_ratio="1.5"`、`history_scope=CONTIGUOUS_TRADING_BARS`。两叶使用同一目标棒结束时间。量能与此前三个完整交易棒均值比较，排除目标棒。跨午间休市或时段边界须有交易时序邻接证据。 |
| X02-SS04 | `[1327,1431)` | 五分钟 `COMPLETED_BAR_CLOSE`、`CURRENT_SESSION` 和 `ONCE_PER_RULE`。改为日线确认或下一交易时段执行会改变原规则。 |

9.50 元等于 950 分。 `1.5`、`1.50` 和 150% 表达同一数值比率。原始复核版本的 Schema5 编解码器接受并保留 `"1.50"`，五分钟适配器会报规范十进制校验错误。自 `2dad6ed` 起，五分钟适配器在求值前移除小数末尾填充零，`"1.5"` 与 `"1.50"` 得到相同结果。编解码保留各自的原有表示，求值不改变计划哈希。百分比在录入比率字段前须换算成 1.5。原文比较排除 950，尽管在正整数分报价域中 `<=949` 数学等价。

使用本地测试时段 Asia/Shanghai 09:35、09:40、09:45、09:50 收尾的完整棒。价格单位为分，成交量单位为股。前三根收盘可均为 1000。X02-S05 的第五根在 09:55 收尾。

| ID | 此前成交量 | 目标收盘 / 成交量 | 预期和区分点 |
| --- | --- | --- | --- |
| X02-S01 | `100,100,100` | `949/150` | 比率恰等于门槛，`SATISFIED`。两叶证据有相同的目标棒结束时间。 |
| X02-S02 | `100,100,100` | `950/150` | 收盘等于界值，`UNSATISFIED`。 |
| X02-S03 | `100,100,100` | `949/149` | 量能低于门槛一股，`UNSATISFIED`。 |
| X02-S04 | `50,100,100` | `949/130` | 与门槛 125 比较得 `SATISFIED`。纳入目标棒得到 165 并错误失败。 |
| X02-S05 | 初始 `100,100,100` | `949/100`，随后 `950/150` | 两根目标棒均为 `UNSATISFIED`。借前棒价格和后棒量能会错误通过。 |
| X02-S06 | `100,100,100` | `949/150`，移除一根中间棒或目标棒 | 两种情况均为 `MISSING_INPUT`。 |
| X02-S07 | 同 X02-S01 | 原生比率文本换成 `"1.50"` | 编解码往返保留 `"1.50"`。原始复核版本会触发规范十进制校验错误。自 `2dad6ed` 起，两种写法均为 `SATISFIED`，并保留各自的计划表示。 |

[Schema5 五分钟叶子](../../src/trade_plan_monitor/domain/unified_plan_models.py#L59) · [五分钟适配器](../../src/trade_plan_monitor/decision/unified_conditions.py#L139) · [连续窗口](../../src/trade_plan_monitor/decision/explicit_conditions.py#L198) · [规范十进制校验器](../../src/trade_plan_monitor/domain/plan_models.py#L99)

## X02-T05 — 普通技术风险

| ID | 原文跨度 | 独立断言与原生表示 |
| --- | --- | --- |
| X02-RS01 | `[1432,1533)` | `levels.low_buy=1000..1100`、`levels.pressure=1200..1300` 均含两端。 `risk_line_fen=900`。 |
| X02-RS02 | `[1534,1677)` | 仅一条独立的 `ORDINARY_TECHNICAL` 分支，`TWO_OFFICIAL_CLOSES`。两次正式收盘均须 `LT 900`。除规定的停牌例外外，第二次在下一交易所交易时段。Schema5 使用风险引擎，`condition=null`、`levels.risk_comparison=LT`、普通风险优先值 `3`。 |
| X02-RS03 | `[1678,1778)` | 双收盘成立后，安排在随后交易所交易时段退出全部 CORE 和 TACTICAL。 `involves_core=true`，保留目标 `0/0`，无更窄的持仓作用域。实际可卖批次、价格、可交易性和执行须另证。 |
| X02-RS04 | `[1779,1917)` | `RESUME_FIRST_CLOSE` 保留经核实停牌前的待确认首收盘，并取复牌后的首次正式收盘。未核实的收盘缺口不能充当停牌。 |
| X02-RS05 | `[1918,1977)` | 无严重风险单收盘分支，`alert_rules=[]`。 |

使用合成日历中连续列出的时段 `d0=2026-11-02`、`d1=2026-11-03`、`d2=2026-11-04`、`d3=2026-11-05`。价格为分，除变异情况外使用稳定基准。

| ID | 输入序列 | 预期原生检查 |
| --- | --- | --- |
| X02-R01 | `d0=900` 或 `d0=899` | 等值为 `CLEAR`，899 为 `PENDING` 且无执行日期。 |
| X02-R02 | `d0=899, d1=898` | `CONFIRMED`，两个保留目标均为零，最早在 `d2` 执行。已知可卖测试批次在 `d1` 为 `WAITING`，在 `d2` 为 `RISK_EXIT`。 |
| X02-R03 | `d0=899, d1=900` | `OBSERVATION`，无退出。 |
| X02-R04 | `d0=899`，`d1` 核实停牌，`d2=898` | 复牌首次收盘时 `CONFIRMED`，最早执行在 `d3`。变更为 `RESTART_ADJACENT_PAIR` 时仍为 `PENDING`。 |
| X02-R05 | `d0=899, d2=898` 且无停牌证明，或 `d1=898` 但基准改变 | 未核实缺口保持 `PENDING`，返回 `NEXT_OFFICIAL_CLOSE_UNVERIFIED`。基准变异返回 `PERSISTED_RISK_BASIS_EQUIVALENCE_REQUIRED`。 |
| X02-R06 | X02-R02 使用同一已知可卖批次，在较晚的 `d3` 核对 | 原生 `RISK_EXIT` 仍有资格。模型提供最早日期，因此本检查证明首次安排的可执行时间，延后或未成交风险的生命周期留待核验。 |

[风险模型](../../src/trade_plan_monitor/domain/unified_plan_models.py#L338) · [双收盘与复牌求值器](../../src/trade_plan_monitor/decision/daily_risk.py#L80) · [最早执行与保留目标](../../src/trade_plan_monitor/decision/daily_risk.py#L301)

## X02-T06 — 本地检查与待证证据

- **X02-W01 和 X02-W02。** 将 X02-B01 日线输入和 X02-S01 分钟输入定位于 `2026-11-05`，合成日历的后续时段为 `2026-11-06` 和 `2026-11-09`。纯确认及执行检查在三个日期得到 BUY 数量 `0/100/0`、SELL 数量 `100/0/0`。SELL 在无日线且已有 BUY 信号时仍能确认。各规则已有自身信号时均抑制第二次出现。SELL 的 949 分测试报价在压力区外。合成库存、可交易性和 ID 未提供实际账户或批准证据。
- **X02-W03 和 X02-W04。** 计划日期检查对 `2026-11-01`、`2026-11-02`、`2026-12-31` 和 `2027-01-01` 依次返回假/真/真/假。对纯 BUY 执行检查显式输入 `risk_invalidated` 得到 `INVALIDATED/0`。实际复核失效、人工启用和执行接线仍待证明。 [生命周期](../../src/trade_plan_monitor/decision/unified_lifecycle.py#L23) · [日期准入](../../src/trade_plan_monitor/runtime/daily_service.py#L232)
- **X02-G01 和 X02-G02。** 原生比率窗口回取此前可用棒。用 22 个合成交易所时段，前 20 个时段中有一个核实停牌，D 收盘 1000、此前收盘 1050、成交量均为 100，原生窗口可回取更早一根并通过。原文此前 20 个时段在该缺口下的严格日历语义仍待证明。用 21 根同基准、D 和此前成交量均为零的棒时，字面 `0 <= 0` 成立，而 M 失败时原生比率给出 `MISSING_INPUT / ZERO_VOLUME_BASELINE`。普通正例向量使用正分母。 [量能窗口](../../src/trade_plan_monitor/decision/daily_conditions.py)
- **X02-G03。** 完整 Schema5 本地见证经解码、重编码后字节稳定。留存原文的 `literal_sentences` 返回 0 个匹配。 `analyze_source` 使用精确服务端子句和刻意未绑定的映射，返回 31 条 `UNRESOLVED` 义务及 0 个已证明路径。此为可复现的基线测量。完整映射来源证明、来源准入和其余真值义务仍须复核。 [来源分析](../../src/trade_plan_monitor/ai/source_coverage_core.py#L139)

精确本地探针在仓库根以 `& .venv/Scripts/python.exe -B $x02Audit` 运行，输入为以上独立向量和一个临时脚本。重算两个 SHA，核对 28 个原文锚点跨度，读取三个逻辑连接词，并使用 `load_plan_json`、`evaluate_unified_condition`、`confirm_signal`、`check_execution`、`advance_daily_risks`、`analyze_source`。工作区有修改的模块从 `git show <revision>:<path>` 以内存载入，因此检查使用所列提交。探针退出码为 0，保留上述明确缺口。

第二个临时入口脚本用相同的已提交模块覆盖方式调用 `pytest.main`。实际命令如下。在所列提交的干净检出中，同一组测试参数可接在 `python -B -m pytest` 后。

```powershell
& .venv/Scripts/python.exe -B $x02Pytest -p no:cacheprovider --basetemp $x02Temp -q tests/unit/test_explicit_conditions.py tests/unit/test_daily_risk.py tests/unit/test_daily_lifecycle.py tests/unit/test_unified_plan_domain.py::test_current_codec_roundtrip_and_separate_semantic_hash tests/unit/test_unified_plan_domain.py::test_one_condition_tree_preserves_daily_and_minute_timeframes tests/unit/test_unified_plan_domain.py::test_minute_condition_cannot_infer_a_timeframe_or_accept_one_minute --tb=short
```

结果为 `22 passed`。临时脚本和目录均隔离。输入上限保持 50,000 字符，输出上限保持 4,096 token，超时 30 秒，共享上限 48 次物理尝试，自动重试为零。本片发送 0 个请求。12 例语料保持未冻结，保留 10 个正例和 2 个阻断预期。精确来源准入、完整请求组装和输出可行性、真实提取、真实执行及账户效果仍待证明。本片未授予新权限，不能关闭 T13 或启动 T14/T15。 [活动限制](../specifications/monitoring/SPEC-extraction-v12-acceptance.zh-CN.md#L42) · [T13 待证项](pma-t13-obligation-matrix-2026-11-16.zh-CN.md#L117)

## X02-T07 — SELL 离线绑定与日线量能复查

`2dad6ed` 只在已校验的原生分钟量比进入求值时移除小数末尾填充零。干净检出通过 96 项回归，扩展运行停滞后排除 2 项既有 Windows 异步用例。工作区通过 125 项相关测试。定向检查确认原计划 JSON、计划哈希和旧显式分钟校验器对非规范原始输入的拒绝保持一致。

`15d5cc7` 把确切留存原文的 `[1024,1431)` 绑定到唯一的 Schema5 SELL、实际价格叶与量能叶路径以及候选内容哈希。两叶可换序。隔离检查拒绝替换来源、错阈值、跨棒拼接、错窗口和额外 SELL。干净检出通过 124 项回归，排除同样的 2 项用例。结果为 `PARTIAL_OFFLINE`，`authority_granted=False`。未绑定原文的历史基线仍为 31 项 `UNRESOLVED` 义务和 0 条已证明路径。 [SELL 离线绑定](evidence/2026-12-09-stock-specific-branch-retirement/008-source_x02_sell_offline.py.archive) · [留存构造原文](../../tests/fixtures/plan_assurance/pma-x02-source.txt)

BUY 量能条款 `[743,800)` 明确将 D 成交量与前 20 个时段的均量比较，并排除 D。原文未定义停牌时段的量能如何处理。单独的复牌条款适用于正式收盘风险确认。合成探针包含一个停牌时段，原生求值回取更早的一根棒得到均量 105。若固定窗口并把缺失时段假设为零，均量为 95。D 成交量为 100 时，两种口径产生不同结果。若前 20 根均有可信的零成交量，直接比较在 D 成交量为 0 时成立，为 1 时不成立。既有比率叶两种情况均返回 `MISSING_INPUT / ZERO_VOLUME_BASELINE`。日线求值行为未变。

## X02-T08 — BUY 原文离线绑定

`1c45a63` 把确切留存的 BUY 原文 `[596,1023)` 和 MA20、D 声明 `[377,408)`、`[473,520)` 绑定至 Schema5 候选内容哈希及实际叶路径。检查覆盖 X02-BS01–06，包括 1,000–1,100 分含端点、当日 MA20、外层 `ALL` 与内层 `ANY`，以及正式收盘后在下一交易日整笔执行 100 股。量能叶核对前 20 个时段且排除 D 的声明。隔离检查验证两条替代分支都必须满足收盘区间，拒绝错偏移和错窗口。等价换序后仍记录实际路径。独立干净检出通过 183 项回归，排除 2 项既有 Windows 异步用例。 [BUY 离线绑定](evidence/2026-12-09-stock-specific-branch-retirement/005-source_x02_buy_offline.py.archive) · [BUY 回归](evidence/2026-12-09-stock-specific-branch-retirement/117-test_x02_buy_source_offline.py.archive)

结果仍为 `PARTIAL_OFFLINE`，`authority_granted=False`。前 20 个时段内有一个停牌时段时，复现的原生样本回取更早一根得到均量 105。若固定前 20 个时段并假设停牌量为零，均量为 95。若此前 20 个时段及 D 的成交量均已核实，直接与零均量比较时，D 成交量为 0 则通过，为 1 则失败。原生比率在两种情况下均返回 `MISSING_INPUT / ZERO_VOLUME_BASELINE`。在该片验收时，停牌取样与可信零均量的处理仍需明确案例口径。现有日线求值器和历史来源覆盖基线保持原样。

## X02-T09 — 固定交易时段的量能验收

2026-11-26，用户确认 X02 BUY 量能条款 `[743,800)` 的口径。D 为认证日历中截至该时点最近已完成的交易时段，基准固定取 D 前 20 个交易所交易时段。窗内停牌且无可核实成交量时，量能叶返回 `MISSING_INPUT`。窗外更早的棒无法补足缺失时段，停牌本身不构成零量证据。D 缺自己的可核实成交量时也返回 `MISSING_INPUT`。

D 及此前 20 个时段的成交量全部核实时，离线量能叶用整数比较 `20 * volume(D) <= sum(prior_volumes)`。此前 20 个量均已核实为零时，D 成交量为 0 得到 `SATISFIED`，为 1 得到 `UNSATISFIED`。隔离样本还覆盖正均量等值、超出一股、非整数均量、停牌缺量但窗外更早一根放量，以及 15:00 截止边界。

`ba3d4c3` 将结果绑定到确切 X02 原文、候选哈希、实际量能叶路径、截止时点、认证交易时段及观测的棒 ID 和成交量。独立干净检出通过 200 项定向回归，排除 2 项既有 Windows 异步用例。结果为 `PARTIAL_OFFLINE`，`authority_granted=False`。现有 `DailySeries` 契约没有单独承载停牌日可信成交量的字段。当前验收覆盖隔离的量能叶及获准输入形态。共用日线求值和 T13 冻结门槛维持原有行为。 [隔离量能入口](evidence/2026-12-09-stock-specific-branch-retirement/006-source_x02_buy_volume_offline.py.archive) · [隔离回归](evidence/2026-12-09-stock-specific-branch-retirement/118-test_x02_buy_volume_offline.py.archive)

## X02-T10 — 同日 BUY 条件组合

`cf9eeb7` 在同一份重验的 `DailySeries`、同一截止时点和同一个 D 上求值来源已绑定的收盘区间、当日 MA20 和固定前序时段量能。结果在 `P AND (M OR V)` 下保留各叶的实际路径和结果。收盘价越界时，即使量能满足，组合也不满足。价区内 MA20 满足时，量能缺失仍可使内层 OR 成立。MA20 不满足且量能缺失时，返回 `MISSING_INPUT`。D 缺少核实的日线棒时，3 个叶子均返回缺输入，不回退到旧 D。

干净检出通过 212 项定向回归，排除 2 项既有 Windows 异步用例。另有六组独立向量与新入口一致，包含可信零量和 D 缺棒。结果为 `PARTIAL_OFFLINE`，`authority_granted=False`。本片验收范围为 BUY 条件。 [同日 BUY 入口](evidence/2026-12-09-stock-specific-branch-retirement/004-source_x02_buy_condition_offline.py.archive) · [组合测试](evidence/2026-12-09-stock-specific-branch-retirement/116-test_x02_buy_condition_offline.py.archive)

## X02-T11 — 双收盘风险离线绑定

`560b6ab` 把确切留存原文 `[1432,1977)` 和 X02-RS01–05 绑定到候选内容哈希、原生分支路径及实际阈值和比较符路径。隔离检查核对含端点的观察区间和唯一普通技术风险分支，要求 2 次正式收盘严格低于 900 分。检查覆盖全部 CORE 和 TACTICAL 退出、保留目标 `0/0`、`RESUME_FIRST_CLOSE`，以及无额外分支或提醒。符合原文的分支覆盖指向其真实字段。冲突覆盖、缩窄范围、更换目标、更换停牌口径或替换来源会被拒绝。

合成原生引擎在 2 次相邻收盘低于门槛时确认，经核实停牌后取首次复牌正式收盘。等于阈值或缺口未核实时，双收盘不获确认。最早可退出时段为随后交易日。X02-R06 同时复现了更晚时段仍有资格，延后执行保留为 `LATER_RISK_ELIGIBILITY` 待证。组合干净检出共通过 246 项定向回归，排除 2 项既有 Windows 异步用例。结果为 `PARTIAL_OFFLINE`，`authority_granted=False`。正式来源准入和 T13 冻结仍待完成。 [风险离线绑定](evidence/2026-12-09-stock-specific-branch-retirement/007-source_x02_risk_offline.py.archive) · [风险回归](evidence/2026-12-09-stock-specific-branch-retirement/120-test_x02_risk_source_offline.py.archive)

未绑定原文的历史基线仍为 31 项未解决义务。新增的离线检查各有明确的原文跨度。剩余工作包括其他计划级声明、正式映射和来源审核，以及运行输入和执行证据。
