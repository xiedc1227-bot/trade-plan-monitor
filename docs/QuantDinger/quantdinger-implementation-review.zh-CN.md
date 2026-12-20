# QuantDinger 方案二 · M0 至 M5 实施复审

[English](quantdinger-implementation-review.md) · [问题明细](#findings) · [逐项核对](#tasks) · [验收判定](#criteria) · [复验记录](#checks)

<!-- repair-progress -->
## 复审修复与独立验收

**19/19 已通过** · P1 8/8 · P2 11/11 · [任务清单](quantdinger-development-tasks.zh-CN.md)

以下按 F01 至 F19 记录离线复验结果。下方原始记录保留 `f090d3bf` 评审时的状态和行号。每项可用 `git log --grep=F01` 替换编号追溯代码与测试。真实服务试点仍需单独验收。

| 编号 | 等级 | 任务 | 问题 | 复验结果与回归测试 |
|---|---|---|---|---|
| [F01](#f01) | P1 | M3-06 / M4-06 | 首笔成交冲正后，第二笔仍能模拟成交 | 保存草稿时绑定首笔回执、来源版本和持仓修订。启用、信号和成交均复核。冲正或替换回执后启用返回 409，正常跨版成交通过。旧草稿缺少绑定时需重新生成。 (184 项通过, `test_carried_fill_binding.py`, `test_research_ordinary_flow.py`, `test_tushare_session_open.py`) |
| [F02](#f02) | P1 | M4-01 / M4-02 / M4-03 | 工作台仍能按已失效的持仓上限保存草稿 | 按建议和输入标识撤销带入。修改持仓或上限、等待提取、账本修订后均无旧草稿请求，原文保留。类型检查通过。 (62 项通过, `researchPositionInvalidation.spec.ts`, `planInputForm.spec.ts`, `usePlanWorkspaceConcurrency.spec.ts`) |
| [F03](#f03) | P1 | M0-07 / M1-03 / M5-03 | 首次发布时可能把已更正的日线标为当前 | 首次取数前捕获输入，发布写锁内检查日线、日历、停牌。旧结果被拒绝，回滚保留原值，三参数直接发布也复验通过。 (54 项通过, `test_series_store.py`, `test_research_snapshots.py`) |
| [F04](#f04) | P1 | M1-03 / M5-03 | 生产复权因子更正没有传递到研究序列 | 生产观察器收到同源因子更正后阻止带入，重建前不显示旧图。缓存开关两组均返回 409，历史报告和旧图不变。 (38 项通过, `test_option2_cache.py`, `test_series_store.py`) |
| [F05](#f05) | P1 | M2N-04 / M2N-05 / M5-03 | 最后一次外发检查会沿用已经失效的准入 | 在发送开始的写事务内复核来源、事件、目标、代次与租约。撤销先提交时未外发，网络传输期间不占写锁。 (243 项通过, `test_external_send_boundary.py`, `test_external_recovery.py`, `test_s3_notification_kill_restart.py`) |
| [F06](#f06) | P1 | M2N-04 / M2N-08 | 邮件登录期间失效的提醒仍会交付正文 | 两种 SMTP 连接登录后再次核验租约与收件快照。失效时未交付正文，已交付后超时保留 UNKNOWN。 (268 项通过, `test_external_email_final_admission.py`, `test_post_login_authority.py`, `test_external_email.py`) |
| [F07](#f07) | P1 | M1-04 / M2-01 / M2-03 | 导入摘要中的账号、成本和密钥样例可进入模型请求 | 按字段剔除账户及成本，凭据样例拒绝预览。嵌套、中文及转义测试均未泄漏，普通新闻保留且发送与预览一致。 (485 项通过, `test_cn_prompt.py`, `test_research_report_privacy.py`, `test_research_reports.py`) |
| [F08](#f08) | P1 | M0-02 / M2-03 / M2-06 | 无依据价位和开空表述能出现在核验后的报告中 | 拒绝无依据价位或开空表述。按指标与证据引用复核数值，缺依据时降级，页面从快照显示数值、日期和引用。后端 654，前端 2199。 (2853 项通过, `test_report.py`, `test_report_numeric_authority.py`, `reportValues.spec.ts`) |
| [F09](#f09) | P2 | M2N-03 / M2N-05 / M5-04 | 单个目标关闭写入失败后，恢复时可能补发关闭期事件 | 按目标和修订在 SQLite 记录关闭意图。停机及异常重启先完成关闭，再重建游标。旧事件及关闭期事件未投递，新事件仅投递一次。 (90 项通过, `test_target_close_restart.py`, `test_external_recovery.py`) |
| [F10](#f10) | P2 | M1-02 / M1-06 | 无启用计划的标的缺少独立停牌取证路径 | 无启用计划时，按已有日线权限查询 suspend_d。整日证明通过，盘中、错标的和无证明均被拦截。旧版已核实历史仍可读取。 (124 项通过, `test_research_market_access.py`, `test_verified_history.py`, `test_chart_history.py`) |
| [F11](#f11) | P2 | M0-04 / M0-07 / M5-01 | 缩短资料有效期后，补采与旧证据校验结果相反 | 取持久化截止与当前配置截止的较早值。缩短到 300 秒后，第 301 秒本地提示过期，授权补采一次，旧证据被拒绝。调长不延寿。 (127 项通过, `test_cache_sqlite.py`, `test_research_supplement_access.py`) |
| [F12](#f12) | P2 | M1C-01 / M1C-04 / M1C-06 | 分钟图跨缺失交易日连线，尾部缺口也会漏标 | 按开市日历和已完成分钟桶标注整日与尾部缺口，午休、休市和未来时段无误报。后端 33，前端 46。 (79 项通过, `test_chart_history.py`, `test_chart_series.py`, `chartOptions.spec.ts`) |
| [F13](#f13) | P2 | M1-02 / M1-04 / M2-05 | 手工导入可将深市主板标为科创板 | 复用证券板块映射，拒绝补充资料中的冲突，界面标出无法核验的字段。后端 161，前端 35，另核验 16 组板块组合。 (196 项通过, `test_evidence.py`, `test_supplements.py`, `ResearchSnapshotFacts.spec.ts`) |
| [F14](#f14) | P2 | M1-04 / M2-05 / M5-01 | 供应商失败后，工作台缺少提示中所说的资料导入入口 | 支持粘贴或选择 JSON，校验标的与版本，供应商拒绝后可在同页仅用本地资料准备。配置禁用和 403 均锁定导入。后端 46，前端 55，契约 20，另验 8 个界面场景。 (121 项通过, `test_research_snapshots.py`, `researchSupplementImport.spec.ts`, `test_review_api_projection.py`) |
| [F15](#f15) | P2 | M3-03 / M3-04 | B 段可将严重风险退出描述为仅有提醒 | 按实际规则校正冲突备注，空选择、仅提醒、仅退出与混合选择的 A/B 段一致。另验 20 组白名单备注与规则组合。 (155 项通过, `test_render.py`, `test_research_proposals.py`, `test_research_import.py`) |
| [F16](#f16) | P2 | M2N-06 / M2N-07 / M2N-12 | 底层调试日志可能记录完整通知地址 | 仅在通知发送期间过滤底层 HTTP 日志，真实传输栈配内存网络后端验证重定向回显，未泄露路径、令牌或完整地址。另验 7 个场景和并发普通请求日志。 (95 项通过, `test_external_transport_logs.py`, `test_external_webhook.py`, `test_external_bots.py`, `test_external_chat.py`) |
| [F17](#f17) | P2 | M2N-05 / M2N-08 | 邮件临时拒绝被归为永久失败 | SMTP 明确临时拒绝按退避重试，最多 4 次。永久拒绝停止，发送后超时或畸形回复保留 UNKNOWN。另在 465 和 587 上离线核验 13 个场景。 (133 项通过, `test_external_email.py`, `test_external_email_final_admission.py`, `test_post_login_authority.py`) |
| [F18](#f18) | P2 | M2N-09 / M2N-11 | 过期事件始终显示可人工重试 | 原回执与重试限制分开展示。过期、已确认、已撤销、许可被拒或进程不可用时禁用重试，POST 独立复核。GET 不写业务数据，保留配置变化时的撤权保护。后端 97，前端 30，契约 125，另验 8 个场景。 (252 项通过, `test_notification_targets.py`, `targetSettings.spec.ts`, `test_review_api_projection.py`) |
| [F19](#f19) | P2 | M1-03 / M5-03 | 首次写入相同日历会让同市场多个标的失效 | 逐日比较封存和待处理的日历语义，首次同值写入及重复批次保持修订。真实更正只影响对应市场与日期范围，并随事务回滚。另验 7 个日历场景和 11 个行情更正场景。 (77 项通过, `test_series_store.py`, `test_plan_calendar_preparation.py`, `test_option2_cache.py`, `test_cache_revision.py`) |

### 联合复验与升级提示

- 后端分 5 组执行 75 个测试路径，1901 项通过。双版本接口契约另有 125 项通过。前端单元测试 2249 项、浏览器端到端测试 40 项通过。类型检查、两种构建及 67 个 Python 文件的 Ruff 检查通过。各问题的针对性测试有重叠，不与这些结果累加。
- 复验使用临时数据库和离线替身，未对真实供应商、模型或通知渠道进行业务联调。保留 Starlette 对 `TestClient` 使用 `httpx` 的弃用警告。
- 前后端须同步升级，投递历史要求 `retryBlockReason`。缺少首笔回执绑定的旧 A2 草稿须重新生成。核验停牌缺口需要供应商允许访问 `suspend_d`。

复现本次后端范围时，在下方原始复验命令构建 `$cases` 后、创建 `$base` 前追加以下 8 个路径。

```powershell
$cases += @(
    'tests/integration/test_external_send_boundary.py'
    'tests/integration/test_external_email_final_admission.py'
    'tests/integration/test_post_login_authority.py'
    'tests/unit/test_external_transport_logs.py'
    'tests/unit/test_tushare_session_open.py'
    'tests/integration/test_research_report_privacy.py'
    'tests/integration/test_target_close_restart.py'
    'tests/integration/test_carried_fill_binding.py'
)
```

## 原始评审记录
<!-- /repair-progress -->

2026-12-20 (UTC+8) · `trade-plan-monitor` · `feat/quantdinger-m0-infrastructure` · `21fbc2d8` → `f090d3bf1f898e4e32690daae294f078217c6004`

**结论　请求修改。** 本轮发现 **19 项问题，其中 P1 有 8 项，P2 有 11 项**。应暂缓普通交易规则、依赖最新行情的自动带入、使用导入文本生成报告以及真实外发的试点。M5 结项时的 56/56 记录说明原验收已执行，新增反例要求重新打开下列验收项。建议保留默认关闭状态，按功能分批复验。

| 首先处理 | 直接影响 | 必须看到的复验结果 |
|---|---|---|
| [F01](#f01) / [F02](#f02) | 首笔冲正后仍可模拟第二笔。改上限后工作台仍提交旧值。 | 无有效首笔凭据时不能执行 A2。失效的提取结果不能触发保存。 |
| [F03](#f03) / [F04](#f04) | 首次发布和日内因子更正可能保留错误的当前行情。 | 真实写入口触发版本变化，迟到结果丢弃，历史仍可回看。 |
| [F05](#f05) / [F06](#f06) | 提醒或目标已失效，传输仍可能开始。 | 交付前已失效的任务发出 0 条正文。 |
| [F07](#f07) / [F08](#f08) | 导入的私有字段可进入模型请求，违规结论可进入报告。 | 模拟出站不含私有样例，无依据价位和开空指令不得进入通过核验的正文。 |

## 1. 评审依据与判定

完整实施方案、任务清单及原评审位于工作区根目录 `docs/QuantDinger/`。仓库内另有 [M5 清单](quantdinger-development-tasks.zh-CN.md)。

- 对照方案第 2 至 9 节、56 项任务、R01–R11 和 V01–V17。分支差异涉及 308 个文件。核对清单的 335 个不同路径，均存在。用 Git 原始内容校验上游 `b7592383` 的 10 个模块及许可证，摘要一致。
- P1 表示可破坏模拟交易前提、当前数据一致性、用户确认、信息边界或发送准入，阻断受影响批次。P2 表示功能、说明或故障恢复偏差，应在相应场景试点前修复。按主要根因计数，同一根因只计一次。
- 使用临时 SQLite、合成数据、模拟 SDK、模型和消息传输，以及 Vue 组件和浏览器检查。F14 为静态核查。其他条目含离线复现，故障注入、纯前端和真实应用组合分别注明。没有真实下单、调用真实模型、向收件人发送消息或写入用户业务库。
- 已有保护值得保留。报告预览的 JSON 内容与模拟请求一致，旧版和生产版接口互通。工作台正常流程止于未启用草稿。已验证的模拟成交与通知历史在兼容启动后保留。无证据的行情缺口仍应拒绝。

<a id="findings"></a>
## 2. 问题、复现及修复验收

代码链接以评审提交为准。`P/` 表示 `src/trade_plan_monitor/`，`W/` 表示 `web/src/`。每项先说明触发条件和结果，再给出修复与回归要求。

<a id="f01"></a>
### F01 · P1 · 首笔成交冲正后，第二笔仍能模拟成交

M3-06 / M4-06 · R01 · V09

在隔离模拟账本完成 A1 的 600 股成交。用半仓状态生成标准 v14 草稿，调用 `POST /api/v1/trade-reconciliations` 冲正 A1，再审核、启用草稿。次日 A1 为 `INVALIDATED`，A2 却为 `READY`，可执行 600 股且没有阻断原因。整单模拟成功，持仓修订从 3 变为 4。

`priorFillConfirmed` 使 A2 降为 `ONCE_PER_RULE`，执行阶段只给 `AFTER_RULE_COMPLETED` 重查前序。半仓路径应绑定原成交 ID、版本和修订，在启用、生成信号和确认成交时复核。覆盖冲正、回执缺失和有效跨版成交，前两种均须阻断。

[P/research/ordinary_rules.py:90-98](../../src/trade_plan_monitor/research/ordinary_rules.py#L90-L98) · [P/decision/unified_lifecycle.py:204-208](../../src/trade_plan_monitor/decision/unified_lifecycle.py#L204-L208) · [P/decision/unified_lifecycle.py:443-446](../../src/trade_plan_monitor/decision/unified_lifecycle.py#L443-L446) · [tests/integration/test_research_ordinary_flow.py:251](../../tests/integration/test_research_ordinary_flow.py#L251)

<a id="f02"></a>
### F02 · P1 · 工作台仍能按已失效的持仓上限保存草稿

M4-01 / M4-02 / M4-03 · R04 · V05

Vue 工作台模拟请求中，带入上限 1800 股的 A 段后将上限改成 1000。建议已只读，原文提取仍可执行，`plan-drafts` 请求仍含 `max_qty=1800`。延迟提取回执、等待期间修改也会触发旧值自动保存请求。该测试确认请求内容，未声称真实库已写入或启用。

输入变更只标记建议卡片，工作台持有独立副本。用 `inputId` 和 `proposalId` 向工作台传播失效，取消在途消费，保留原文待重新确认。在带入后及提取等待中改仓、改上限，旧草稿请求都应为 0。

[W/composables/useResearchProposal.ts:107-114](../../web/src/composables/useResearchProposal.ts#L107-L114) · [W/composables/useResearchProposal.ts:290-293](../../web/src/composables/useResearchProposal.ts#L290-L293) · [W/components/plans/PlanInputForm.vue:27](../../web/src/components/plans/PlanInputForm.vue#L27) · [W/composables/usePlanWorkspace.ts:177](../../web/src/composables/usePlanWorkspace.ts#L177) · [W/composables/usePlanWorkspace.ts:300-325](../../web/src/composables/usePlanWorkspace.ts#L300-L325)

<a id="f03"></a>
### F03 · P1 · 首次发布时可能把已更正的日线标为当前

M0-07 / M1-03 / M5-03 · R07 · V14

临时库无序列头时捕获修订 0 和中间行 1000 分，发布前经 `upsert_daily_bars` 提交同日更正 1030 分。更正只遍历已有序列头，修订仍为 0。旧结果成功发布成干净修订 1，`current()` 返回 1000 分，原始库已是 1030 分。

首次取数前登记可递增的来源修订，或在发布事务中核对期间内已提交的原始数据。增加无头首发时插入日线、日历和停牌更正的竞态测试，旧结果必须被丢弃。

[P/research/jobs.py:175-220](../../src/trade_plan_monitor/research/jobs.py#L175-L220) · [P/state/research_repository.py:254-285](../../src/trade_plan_monitor/state/research_repository.py#L254-L285) · [P/market_data/series_store.py:74-77](../../src/trade_plan_monitor/market_data/series_store.py#L74-L77) · [P/market_data/series_store.py:150-169](../../src/trade_plan_monitor/market_data/series_store.py#L150-L169)

<a id="f04"></a>
### F04 · P1 · 生产复权因子更正没有传递到研究序列

M1-03 / M5-03 · R07 · V14–V15

已发布因子 `[1,1,1]` 后，模拟 SDK 经真实适配器和生产观察器返回 `[1,2,1]`。修订仍为 1，当前序列保留旧因子，`history_is_current` 仍为真。生产观察器只处理买入停牌核验，集成测试直接调用的 `correct_inputs` 在生产代码中没有调用方。

在同源已核验因子变化的写入事务内使研究头失效。回归必须从观察器入口触发，验证重建期间阻断、图表更新、旧建议不可带入、历史报告保持原值。

[P/runtime/production.py:699](../../src/trade_plan_monitor/runtime/production.py#L699) · [P/runtime/production.py:4695-4735](../../src/trade_plan_monitor/runtime/production.py#L4695-L4735) · [P/state/research_repository.py:75-98](../../src/trade_plan_monitor/state/research_repository.py#L75-L98) · [P/research/jobs.py:195-214](../../src/trade_plan_monitor/research/jobs.py#L195-L214) · [tests/integration/test_option2_cache.py:194-214](../../tests/integration/test_option2_cache.py#L194-L214)

<a id="f05"></a>
### F05 · P1 · 最后一次外发检查会沿用已经失效的准入

M2N-04 / M2N-05 / M5-03 · R06 · V11

在原生准入返回后、配置读取时提交新来源评估。重算原生准入已为 `False`，模拟传输仍执行一次并记 `SENT`。在最终租约读取前停用目标也能复现。已标记开始的任务不会被目标修改取消，最后的租约检查没有重看完整来源和目标。

定义可验证的发送开始边界，按同一版本联合核验事件、来源、目标修订、运行代次和租约，与撤销或停用操作确定先后。网络等待不占写锁。两种变更先完成时，发送次数都应为 0。

[P/notifications/external_admission.py:124-170](../../src/trade_plan_monitor/notifications/external_admission.py#L124-L170) · [P/notifications/external_worker.py:126-151](../../src/trade_plan_monitor/notifications/external_worker.py#L126-L151) · [P/state/external_delivery_repository.py:290-298](../../src/trade_plan_monitor/state/external_delivery_repository.py#L290-L298)

<a id="f06"></a>
### F06 · P1 · 邮件登录期间失效的提醒仍会交付正文

M2N-04 / M2N-08 · R06 · V11–V12

在模拟 `SMTP_SSL.login` 中分别确认提醒、停用目标、关闭外发或切换运行代次。4 种情况均进入 `send_message` 并记 `SENT`。登录后只查取消标记。这里尚未提交邮件正文，仍有阻断机会。

登录完成后、交付正文前再用原目标快照执行最终准入。确定未发送可调用 `abort_unsent`，已提交且结果不明保留 `UNKNOWN`。两种加密连接方式都要覆盖 4 种状态变化。

[P/notifications/transports/email.py:27-53](../../src/trade_plan_monitor/notifications/transports/email.py#L27-L53) · [P/notifications/external_worker.py:136-151](../../src/trade_plan_monitor/notifications/external_worker.py#L136-L151)

<a id="f07"></a>
### F07 · P1 · 导入摘要中的账号、成本和密钥样例可进入模型请求

M1-04 / M2-01 / M2-03 · R03 · V07

将含 `brokerAccount`、`costFen`、`apiKey` 的合成 JSON 字符串放入同股新闻摘要，正常预览、确认并提交。`httpx.MockTransport` 捕获的 1 次正文与预览一致，并保留模拟账号和模拟密钥。中文仓位及成本说明也能通过提示词构造。只有输入文本本身携带这些值时才触发，未发现主动读取真实账户。

当前在序列化后做模式匹配，带引号的字段名会漏检。先对各原始文本字段做检查和最小化，不能确认可公开时从出站内容移除并提示，重新生成预览摘要。用嵌套文本、中文标签和普通市场新闻验证模拟传输。

[P/research/cn_prompt.py:28-33](../../src/trade_plan_monitor/research/cn_prompt.py#L28-L33) · [P/research/cn_prompt.py:43-65](../../src/trade_plan_monitor/research/cn_prompt.py#L43-L65) · [P/research/cn_prompt.py:74-78](../../src/trade_plan_monitor/research/cn_prompt.py#L74-L78) · [P/web/research_lifecycle.py:128-140](../../src/trade_plan_monitor/web/research_lifecycle.py#L128-L140)

<a id="f08"></a>
### F08 · P1 · 无依据价位和开空表述能出现在核验后的报告中

M0-02 / M2-03 / M2-06 · R03 · V02 / V04

用 `coverage.json` 的满覆盖样本，仅引用收盘价。直接写“止损 9.60 元”被拒绝，换成“建议在 9.60 元止损，目标看至 12.80 元”或“若失守前低，可考虑新建空单”就保留 `BUY/90`，`directionalAllowed=true`。模拟 HTTP 链也成功保存该摘要。计划阶段仍有结构化候选约束，未证明这些文字可直接成为执行规则。

将可展示数值改为结构化引用，由本地按证据类别、值和日期渲染。对无法核验的交易指令、不支持的观点和未引用的摘要阻断或降级。回归覆盖数字在前、同义句和跨指标错引。

[P/research/report.py:47-87](../../src/trade_plan_monitor/research/report.py#L47-L87) · [P/research/report.py:99-139](../../src/trade_plan_monitor/research/report.py#L99-L139) · [W/components/plans/StockResearchReport.vue:34-60](../../web/src/components/plans/StockResearchReport.vue#L34-L60) · [P/research/validation.py:166-196](../../src/trade_plan_monitor/research/validation.py#L166-L196)

<a id="f09"></a>
### F09 · P2 · 单个目标关闭写入失败后，恢复时可能补发关闭期事件

M2N-03 / M2N-05 / M5-04 · R06 · V11–V12 / V17

故障注入时保持全局外发开启、代次有效，移除一个别名，使首次 `reconcile` 写入失败 1 次。写入恢复后追加事件，在下一次扫描前正常停机。恢复别名并重启，推进 31 秒，原待发和关闭期事件各发送 1 次。

持久化逐目标关闭状态。停机和恢复时先处理未完成的关闭，再按最高序号重建游标。注入一次失败后，两条旧事件发送均应为 0，新事件可投递。

[P/notifications/external_worker.py:54-67](../../src/trade_plan_monitor/notifications/external_worker.py#L54-L67) · [P/notifications/external_worker.py:104-114](../../src/trade_plan_monitor/notifications/external_worker.py#L104-L114) · [P/notifications/external_worker.py:219-227](../../src/trade_plan_monitor/notifications/external_worker.py#L219-L227)

<a id="f10"></a>
### F10 · P2 · 无启用计划的标的缺少独立停牌取证路径

M1-02 / M1-06 · R09 · V01–V02

在无计划、`_pipeline=None` 的生产组合中，模拟 SDK 缺少窗口倒数第 5 条日线。仅调用 `trade_cal` 和 `daily` 即报 `DAILY_SESSION_OR_SUSPENSION_UNVERIFIED`。代码只查启用版本的整日停牌事实，无计划标的研究没有补证入口。M1 报告已披露限制，未覆盖清单要求的完整路径。

保留对未知缺口的拒绝。通过现有控制器按权限核验停牌，或支持独立已核实的停牌依据。分别测试有证明、无证明、无权限和 `allowFetch=false`。

[P/web/research_market_access.py:156-176](../../src/trade_plan_monitor/web/research_market_access.py#L156-L176) · [P/web/research_market_access.py:185-201](../../src/trade_plan_monitor/web/research_market_access.py#L185-L201) · [P/market_data/verified_history.py:93-116](../../src/trade_plan_monitor/market_data/verified_history.py#L93-L116) · [docs/verification/quantdinger-m1.zh-CN.md:24](../../docs/verification/quantdinger-m1.zh-CN.md#L24)

<a id="f11"></a>
### F11 · P2 · 缩短资料有效期后，补采与旧证据校验结果相反

M0-04 / M0-07 / M5-01 · R11 · V13–V15

公告按 900 秒入库，第 301 秒重启并调为 300 秒。L1 开关与 `allowFetch` 的 4 种组合均报 `RESEARCH_SOURCE_CHANGED`，显式授权仍无补采。`verify_sources` 却认可旧引用。前者取新旧截止的较早值，后者只看原 `expiresAt`。

统一取证、复核和缓存的截止计算。缩短后本地返回 `SUPPLEMENT_EXPIRED`，授权后可补采，旧证据仅供历史回看。调长配置不得延长已保存的截止。

[P/research/supplement_store.py:38-62](../../src/trade_plan_monitor/research/supplement_store.py#L38-L62) · [P/research/supplement_store.py:175-189](../../src/trade_plan_monitor/research/supplement_store.py#L175-L189) · [P/cache/policies.py:35](../../src/trade_plan_monitor/cache/policies.py#L35) · [P/cache/manager.py:115-116](../../src/trade_plan_monitor/cache/manager.py#L115-L116) · [P/research/jobs.py:145-146](../../src/trade_plan_monitor/research/jobs.py#L145-L146)

<a id="f12"></a>
### F12 · P2 · 分钟图跨缺失交易日连线，尾部缺口也会漏标

M1C-01 / M1C-04 / M1C-06 · V10

测试日历标记 11 月 2 至 4 日均开市。5 分钟数据只有 2 日 15:00 和 4 日 09:35。接口返回 `gaps=[]`。实际前端配置只有两个横轴点，`DIF=[0,0]`，`connectNulls=false` 也无法断线。只查询 4 日至 15:00 同样漏掉尾部缺口。

现有算法只遍历已有柱的日期并止于末柱。按已核实日历和已完成时间桶核对请求区间，前端插入缺口。分别验证 1 分钟、5 分钟、整日、尾部、午休、休市和未来时段。

[P/market_data/chart_history.py:103-116](../../src/trade_plan_monitor/market_data/chart_history.py#L103-L116) · [P/market_data/chart_history.py:238-248](../../src/trade_plan_monitor/market_data/chart_history.py#L238-L248) · [W/composables/useChartSeries.ts:418-445](../../web/src/composables/useChartSeries.ts#L418-L445) · [W/components/symbol/chartOptions.ts:143-147](../../web/src/components/symbol/chartOptions.ts#L143-L147)

<a id="f13"></a>
### F13 · P2 · 手工导入可将深市主板标为科创板

M1-02 / M1-04 / M2-05 · R09 · V02

`001234.SZ` 的本地映射为 `SZSE_MAIN`。导入日期有效、板块为“科创板”的资料，实际快照成功，身份同时显示 `SZSE` 和“科创板”，没有板块冲突诊断。生产行情的 `identity` 默认为空，只比较已提供的同名字段。

复用现有证券板块映射，对合法显示名做规范化。矛盾时拒绝提交，无法核验时明确显示缺口。增加沪深主板、创业板和科创板的正确与错配组合。

[P/web/research_market_access.py:207-212](../../src/trade_plan_monitor/web/research_market_access.py#L207-L212) · [P/research/supplements.py:336-364](../../src/trade_plan_monitor/research/supplements.py#L336-L364) · [P/market_index/identity.py:92-117](../../src/trade_plan_monitor/market_index/identity.py#L92-L117) · [W/components/plans/ResearchSnapshotFacts.vue:25-30](../../web/src/components/plans/ResearchSnapshotFacts.vue#L25-L30)

<a id="f14"></a>
### F14 · P2 · 供应商失败后，工作台缺少提示中所说的资料导入入口

M1-04 / M2-05 / M5-01 · V02 / V12

静态核查。接口支持 `supplement`，模拟接口回退已测通。页面提示可改用导入资料，但准备操作只组装 `symbol` 和 `allowFetch`，用户只能自行调用接口。清单没有指定文件控件形式，问题是页面承诺的操作无法完成。

提供粘贴或选择 JSON 的入口，先核对标的、版本和诊断。导入时不自动补采。禁用导入时解释原因。覆盖权限拒绝后从原页面完成一次本地准备。

[P/web/routers/research.py:37-45](../../src/trade_plan_monitor/web/routers/research.py#L37-L45) · [W/components/plans/ResearchSnapshotFacts.vue:8-18](../../web/src/components/plans/ResearchSnapshotFacts.vue#L8-L18) · [W/components/plans/ResearchPanel.vue:97-109](../../web/src/components/plans/ResearchPanel.vue#L97-L109) · [W/composables/useResearchWorkspace.ts:337-342](../../web/src/composables/useResearchWorkspace.ts#L337-L342)

<a id="f15"></a>
### F15 · P2 · B 段可将严重风险退出描述为仅有提醒

M3-03 / M3-04 · V03–V04

离线模型保留严重风险退出和放量提醒，同时返回 `researchNote=仅保留观察提醒`。结果 `importable=true`，B 段首行同时称仅提醒和严重风险退出。备注通过短语白名单但未和实际选择核对。A 段规则仍存在。

按实际规则生成摘要，或拒绝冲突备注。覆盖空选择、仅提醒、仅退出以及混合选择，确保 A/B 一致。

[P/research/validation.py:12-18](../../src/trade_plan_monitor/research/validation.py#L12-L18) · [P/research/validation.py:200-220](../../src/trade_plan_monitor/research/validation.py#L200-L220) · [P/research/render.py:163-177](../../src/trade_plan_monitor/research/render.py#L163-L177)

<a id="f16"></a>
### F16 · P2 · 底层调试日志可能记录完整通知地址

M2N-06 / M2N-07 / M2N-12 · V07

开启 `httpcore` 的 DEBUG 日志，用内存后端返回 307，`Location` 含合成目标地址。应用拒绝跳转，但响应头日志保留完整路径。现有模拟替换整个传输层，未覆盖该日志。触发需要底层调试日志和回显地址的响应。

过滤通知调用范围内的底层请求与响应日志。保留真实传输层、替换网络后端，断言日志中无路径、令牌和完整地址。

[P/notifications/transports/webhook.py:67-75](../../src/trade_plan_monitor/notifications/transports/webhook.py#L67-L75) · [tests/unit/external_transport_fixture.py:40-53](../../tests/unit/external_transport_fixture.py#L40-L53)

<a id="f17"></a>
### F17 · P2 · 邮件临时拒绝被归为永久失败

M2N-05 / M2N-08 · V11

分别模拟认证返回 454、单收件人拒收返回 450。两个专用异常都先于通用响应码检查进入 `FAILED`，没有进入计划的 30、60、300 秒退避。

读取明确的临时拒绝码。确定没有受理的临时错误进入 `RETRY_WAIT`，永久拒绝停止重试，结果不明仍归 `UNKNOWN`。增加两类异常和最大尝试次数回归。

[P/notifications/transports/email.py:54-61](../../src/trade_plan_monitor/notifications/transports/email.py#L54-L61)

<a id="f18"></a>
### F18 · P2 · 过期事件始终显示可人工重试

M2N-09 / M2N-11 · V11

模拟 `UNKNOWN` 后将时钟推进到 5 分钟。列表显示 `canRetry=true`，重试被 `EXPIRED` 拒绝并返回 409，刷新仍可点击。写入端正确阻断，问题在于读模型只核对目标和结果状态。

保留投递回执，另返回当前不可重试的原因。过期、已确认和已撤销应禁用入口，POST 继续独立复核。

[P/web/notification_service.py:121-143](../../src/trade_plan_monitor/web/notification_service.py#L121-L143) · [P/web/notification_service.py:163-179](../../src/trade_plan_monitor/web/notification_service.py#L163-L179) · [W/components/notifications/DeliveryHistory.vue:24-31](../../web/src/components/notifications/DeliveryHistory.vue#L24-L31) · [W/components/notifications/DeliveryHistory.vue:76-77](../../web/src/components/notifications/DeliveryHistory.vue#L76-L77)

<a id="f19"></a>
### F19 · P2 · 首次写入相同日历会让同市场多个标的失效

M1-03 / M5-03 · R07 · V14–V15

先发布两只深市和一只沪市标的，再向日历表首次写入和封存日历相同的一条深市日期。两只深市修订都由 1 变 2，`current()` 返回空，重建哈希与原值相同。沪市不受影响。首次落表被当作实质更正，导致图表待刷新及旧建议失效。

比较受影响日期的实际日历语义或已缓存摘要。相同首次写入和重叠批次不改变修订，真实更正仍须同事务置脏。

[P/state/repositories.py:3368-3397](../../src/trade_plan_monitor/state/repositories.py#L3368-L3397) · [P/state/research_repository.py:265-285](../../src/trade_plan_monitor/state/research_repository.py#L265-L285) · [P/web/plan_calendar.py:125](../../src/trade_plan_monitor/web/plan_calendar.py#L125)

<a id="tasks"></a>
## 3. 全部 56 项任务核对

表中列出直接关联的反例和影响下游的依赖。其余项只表示在本轮范围内未发现新增阻断。

| 任务 | 清单内容 | 复审结果 |
|---|---|---|
| M0-01 | 固定上游清单、许可声明与三组合成样本 | 上游清单、归属、许可及样本可核对。 |
| M0-02 | 移植报告函数并建立独立 A 股提示词入口 | 三组基线可重现，报告自由文本另见 [F08](#f08)。 |
| M0-03 | 扩展严格配置并定义按功能关闭的行为 | 旧配置、默认关闭和依赖校验有回归。 |
| M0-04 | 定义缓存键、策略和配置边界 | 常规缓存键可用，缩短有效期见 [F11](#f11)。 |
| M0-05 | 实现有界 LRU、TTL 和主动失效 | 淘汰和常规到期有覆盖，跨配置到期见 [F11](#f11)。 |
| M0-06 | 合并并发读取并保护取消、失败与版本切换 | 并发合并、取消和失败重试回归通过。 |
| M0-07 | 验证 SQLite 读取、事务提交与重启后的恢复顺序 | 首发修订和跨重启截止须复验 [F03](#f03)、[F11](#f11)。 |
| M0-08 | 接入应用生命周期、独立旁路与脱敏统计 | 实例隔离、旁路、停机与统计有覆盖。 |
| M0-09 | 建立启用、关闭、冷启动与热读取对照基线 | 读取次数与响应哈希有对照，性能限制见第 4 节。 |
| M1-01 | 建立本地不可变行情与研究存储 | 0032 归档构建及迁移复验通过。 |
| M1-02 | 核验证券身份和正式日线，隔离读取与补数 | 空库一般路径通过，独立停牌和板块见 [F10](#f10)、[F13](#f13)。 |
| M1-03 | 封存前复权序列和指标输入 | 当前版本的发布与失效须复验 [F03](#f03)、[F04](#f04)、[F19](#f19)。 |
| M1-04 | 实现本机资料导入与财务期间校验 | 导入 API 可用，敏感内容、身份和页面回退见 [F07](#f07)、[F13](#f13)、[F14](#f14)。 |
| M1-05 | 构建证据、质量限制与候选价位依据 | 正式收盘、披露时点、预热和 5/8 降级样本通过。 |
| M1-06 | 提交资料准备任务并读取快照 | 幂等与冷启动有覆盖。无计划中间停牌见 [F10](#f10)。 |
| M1C-01 | 实现三周期只读序列和全量预热 | 公式、预热上限和版本过滤通过，缺日见 [F12](#f12)。 |
| M1C-02 | 增加图表查询与快照校验 | 历史归属与 10001 根拒绝通过。 |
| M1C-03 | 加载图表数据并对齐时间、单位与事件 | 窗口切换、取消及单位转换有覆盖。 |
| M1C-04 | 扩展主图与副图，保留价位和提醒标记 | 指标与主副图可用，跨缺口连线见 [F12](#f12)。 |
| M1C-05 | 增加指标开关、视窗恢复与可读表格 | 视窗、指标开关和表格有浏览器覆盖。 |
| M1C-06 | 接入生产和兼容版个股详情 | 双版本入口正常，缺失交易日的提示见 [F12](#f12)。 |
| M2-01 | 扩展模型操作类型与结构化请求 | 结构化请求和绑定通过，出站文本见 [F07](#f07)。 |
| M2-02 | 实现持久化任务和模型调用调度 | 排队、发送标记、重启与未知结果回归通过。 |
| M2-03 | 生成报告并核对证据与质量限制 | 有效引用及置信度限制有覆盖。隐私和观点见 [F07](#f07)、[F08](#f08)。 |
| M2-04 | 增加模型能力、报告预览、提交、历史与详情接口 | 能力、预览、历史及重放有覆盖，资料准入受 [F11](#f11) 影响。 |
| M2-05 | 在计划工作台增加准备、预览、提交和进度显示 | 切股和预览有覆盖，标的及导入入口见 [F13](#f13)、[F14](#f14)。 |
| M2-06 | 展示投研证据、限制和冻结图表 | 历史图可定位，报告文字风险见 [F08](#f08)。 |
| M2N-01 | 定义渠道目标、订阅分类和最小消息 | 事件类型与最小消息有测试。 |
| M2N-02 | 保存目标修订、待投递记录与尝试历史 | 0033 迁移、独立目标和去重通过。 |
| M2N-03 | 按目标游标读取已提交事件并冻结订阅修订 | 正常扫描通过，关闭写失败后恢复见 [F09](#f09)。 |
| M2N-04 | 接入实时投递准入与失效检查 | 最终发送前失效见 [F05](#f05)、[F06](#f06)。 |
| M2N-05 | 实现独立投递循环、租约和结果恢复 | 状态恢复与重试例外见 [F05](#f05)、[F09](#f09)、[F17](#f17)。 |
| M2N-06 | 实现凭据引用与通用 HTTPS Webhook | 常规地址限制通过，调试日志见 [F16](#f16)。 |
| M2N-07 | 适配飞书、钉钉、企业微信机器人 | 机器人模拟响应有覆盖，共用传输见 [F16](#f16)。 |
| M2N-08 | 接入邮件和第一批渠道注册表 | 登录后失效和临时拒绝见 [F06](#f06)、[F17](#f17)。 |
| M2N-09 | 提供目标管理、测试、明细与人工重试接口 | 写入端拒绝已过期重试，读模型见 [F18](#f18)。 |
| M2N-10 | 在两版系统页提供目标配置、订阅和显式测试 | 两版设置页与合成测试有浏览器覆盖。 |
| M2N-11 | 提醒中心展示投递明细和重试结果 | 投递明细可查，重试提示见 [F18](#f18)。 |
| M2N-12 | 增加 Telegram 和 Discord 并分别验收 | 两类追加渠道已做模拟，关闭与共用日志见 [F09](#f09)、[F16](#f16)。 |
| M3-01 | 冻结报告、模拟持仓及启用修订 | 冻结模拟仓、未登记和修订核验有覆盖。 |
| M3-02 | 固化中文模板和首批候选动作 | 双重依据、股数和风险模板有回归。 |
| M3-03 | 约束模型只从候选中选择 | 候选集受限，备注冲突见 [F15](#f15)。 |
| M3-04 | 按固定模板生成 A/B 并在本机验证 | A 段语义通过，B 段一致性见 [F15](#f15)。 |
| M3-05 | 确认候选、提交建议并准备带入原文 | 确认、提交和带入复核有覆盖，上游版本依赖 [F03](#f03)、[F04](#f04)。 |
| M3-06 | 扩展普通买卖与风险模板，单独控制开放 | 半仓 A2 的前置条件见 [F01](#f01)。 |
| M4-01 | 核对模拟仓位、选择候选并确认出站预览 | 候选确认可撤销，带入副本失效见 [F02](#f02)。 |
| M4-02 | 展示 A/B、逐条依据和带入确认 | 仅带入 A，带入后的上限变化见 [F02](#f02)。 |
| M4-03 | 在提取、预览与保存之间增加语义核对 | 规则核对可用，提取等待中的修改见 [F02](#f02)。 |
| M4-04 | 服务端复核并与草稿原子保存来源 | 带来源的原子保存和手工兼容通过，边界见第 4 节。 |
| M4-05 | 贯通首批计划到草稿，保留手工路径 | 三次用户触发和未启用草稿路径通过。 |
| M4-06 | 验证普通交易扩展并控制发布范围 | 常规买卖样例通过，冲正后依赖见 [F01](#f01)。 |
| M5-01 | 补充经验证的公司、财务和新闻适配器 | 六个接口模拟可用，动态时效和人工回退见 [F11](#f11)、[F14](#f14)。 |
| M5-02 | 逐批检查双版本接口与构建，最后全量复跑 | 双版本生成物、交接、类型与前端测试通过。 |
| M5-03 | 联合验证并发、失效与故障恢复 | 联合测试未覆盖 [F03](#f03)、[F04](#f04)、[F05](#f05)、[F06](#f06)、[F11](#f11)、[F19](#f19) 的时序。 |
| M5-04 | 演练逐批关闭、兼容构建启动与重新升级 | 历史包与现场包通过，单目标关闭故障见 [F09](#f09)。 |
| M5-05 | 发布说明与分项验收记录 | 双语交付和分批登记齐全。新反例需追加证据后再结项。 |

<a id="criteria"></a>
## 4. 验收结论与证据边界

| 验收项 | 判定与原评审项 |
|---|---|
| V01 | R09 · 常规空库路径和安装有证据，无计划停牌需复验 [F10](#f10)。 |
| V02 | R02 / R03 / R09 · 观测时点与 5/8、20%、`HOLD/35` 基线通过。复验 [F08](#f08)、[F10](#f10)、[F13](#f13)、[F14](#f14)。 |
| V03 | A 段严格比较可保留，B 段复验 [F15](#f15)。 |
| V04 | R01 / R03 / R04 · 数量和候选约束有效，补 [F08](#f08)、[F15](#f15) 的语义检查。 |
| V05 | R04 / R05 · 模型换绑与重复确认有覆盖，复验 [F02](#f02) 及 [F03](#f03)、[F04](#f04) 对下游的影响。 |
| V06 | R01 / R05 · 模型超时、重启、监控推进未发现新增阻断。 |
| V07 | R01 · 模拟持仓隔离有覆盖。出站资料和日志复验 [F07](#f07)、[F16](#f16)。 |
| V08 | R05 · 双契约、关闭研究和原手工入口未发现新增阻断。 |
| V09 | R01 · 暂缓普通交易，补 [F01](#f01) 的成交冲正路径。 |
| V10 | R10 · 公式与 10000 / 10001 根边界通过。复验 [F12](#f12) 和 [F04](#f04) 的行情修订。 |
| V11 | R06 · 复验 [F05](#f05)、[F06](#f06)、[F09](#f09)、[F17](#f17)、[F18](#f18)。 |
| V12 | R06 · 独立开关正常路径通过。故障关闭及降级复验 [F06](#f06)、[F09](#f09)、[F14](#f14)。 |
| V13 | R11 · 899 秒重启再过 1 秒的默认策略通过。复验 [F11](#f11)。 |
| V14 | R07 / R11 · 复验 [F03](#f03)、[F04](#f04)、[F11](#f11)、[F19](#f19)，包含生产写入口。 |
| V15 | R07 / R11 · 固定输入的加载合并通过。不同修订与降级复验 [F04](#f04)、[F11](#f11)、[F19](#f19)。 |
| V16 | R08 · 独立副本、双入口、已有写入及去重复查通过。 |
| V17 | R11 · 保留已有分批记录。受影响批次修复后独立重跑，再做联合复验。 |

**不另计为缺陷的边界**

- `stock_basic` 使用实际采集时刻。16:00 采集的名录相对于 15:00 收盘被标为 `FUTURE_OBSERVATION`，不会回填历史名称。单独启用这个接口无法保证名称覆盖，需核验有披露日期的 `namechange` 或导入资料。保留禁止回填的规则。
- 保留 `researchImportId` 或 `extractionId` 时，换模型后的旧请求被拒绝。去掉两个标识，原手工接口仍可创建无来源的 `DRAFT`。这是手工兼容边界，审计应区分已关联带入和独立手工文本。
- [原联合报告](../../docs/verification/option2.zh-CN.md)中的建议正文加载由 20 次降至 1 次，P95 从 34.657 ms 增至 37.881 ms。此为原批次测量。不得据此推断全链路提速。`market_data/series_store.py` 与 `web/research_lifecycle.py` 的同步修订核验仍应单独测量。
- [试点登记](../../docs/verification/option2-pilots.zh-CN.md)中的真实行情与资料授权、模型成本和质量、七类渠道受理及收件确认仍未验证。本轮没有部署。归档包按本机工件校验，仓库没有提交 wheel，换环境复验需要另取匹配摘要的构建。

<a id="checks"></a>
## 5. 本轮验证记录

| 范围 | 结果 |
|---|---|
| Python 3.14.7 · pytest 9.1.1 | 联合组加现场构建的迁移和备份共 1414 项通过，522.03 秒。出现 1 条 Starlette `TestClient` 与 `httpx` 弃用警告。 |
| 0032 / 0033 | [回退指南](../../docs/operations/option2.zh-CN.md)第 4 节的历史包校验通过，两个启动入口成功，14 项通过。 |
| OpenAPI | 生产 v2、兼容 v1 的 `--check` 无差异，投影及快照 121 项通过。 |
| Vue 3.5.41 · Node.js 24.13.1 | 类型检查、两版构建通过。118 个测试文件的 2181 项单测通过，Playwright 40 项通过。 |

各组有交集，不能相加。上述是既有测试的结果，新增反例是临时定向验证，尚未写入回归套件。未覆盖整个仓库的历史归档测试。GitHub 对此提交未返回状态检查，未查到该分支的开放 PR。本次判定以本地证据为准。

### 5.1 复跑现有检查

在 `trade-plan-monitor/` 使用项目虚拟环境。下方从同一提交的英文验收记录读取最后一组路径，追加迁移和备份。另开 PowerShell 会话按回退指南核对历史包。浏览器使用已固定的 Chrome，生产组合的认证测试需允许在临时目录创建硬链接。

```powershell
$report = Get-Content -Raw -Encoding utf8 docs/verification/option2.md
$groups = [regex]::Matches($report, '(?ms)^Invoke-OptionTwoChecks -Cases @\(\r?\n(.*?)^\)')
$cases = @([regex]::Matches($groups[-1].Groups[1].Value, '"(tests/[^"]+)"') | ForEach-Object { $_.Groups[1].Value })
if ($cases.Count -ne 65) { throw "Unexpected selector list" }
$cases += 'tests/integration/test_sqlite_backup.py', 'tests/integration/test_option2_migration.py'
$base = ".pytest_cache/review-" + [guid]::NewGuid().ToString("N")
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short @cases
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$projections = Get-ChildItem tests/contract -Filter 'test_*projection.py' -File | Select-Object -ExpandProperty FullName
.\.venv\Scripts\python.exe -B scripts/generate_frontend_types.py --check
if ($LASTEXITCODE) { exit $LASTEXITCODE }
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -m "not live" -q --tb=short @projections tests/integration/test_openapi_snapshot.py
if ($LASTEXITCODE) { exit $LASTEXITCODE }
Set-Location web
npm run type-check
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm run build:legacy-test
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm run build
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm test -- --run --reporter=dot
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm run test:e2e -- research-report.spec.ts condition-plan.spec.ts chart-series.spec.ts symbol-detail.spec.ts legacy-maintenance.spec.ts notification-targets.spec.ts accessibility.spec.ts research-import.spec.ts alerts.spec.ts index-close-display.spec.ts option2-isolation.spec.ts
Set-Location ..
```

### 5.2 将反例纳入回归的入口

以下入口可用于复现第 2 节中的时序。直接运行原测试不会自动插入这些变化。

| 场景 | 建议使用的夹具和断言 |
|---|---|
| [F01](#f01) / [F15](#f15) | 在 [普通交易用例](../../tests/integration/test_research_ordinary_flow.py)的 `_chain`、`_approved_plan(600, "COMPLETE")` 上补冲正。另用 [渲染测试](../../tests/unit/research/test_render.py) 比对每组备注和动作集合。 |
| [F02](#f02) / [F14](#f14) | 用 [带入夹具](../../web/tests/unit/researchImportFixture.ts) 挂载 `PlanWorkbench`，暂停提取轮询，核对真实请求体和保存次数。用 [投研测试](../../web/tests/unit/researchWorkspace.spec.ts) 覆盖供数失败后导入。 |
| [F03](#f03) / [F04](#f04) / [F19](#f19) | [序列夹具](../../tests/unit/research/test_series_store.py) 分别注入首次发布前写入、生产因子回调和相同日历首次写入。逐次比对来源行、`sourceRevision`、`publishedRevision`、`seriesHash`。 |
| [F05](#f05) / [F06](#f06) / [F09](#f09) / [F16](#f16)–[F18](#f18) | 用 [通知场景](../../tests/integration/notification_fixture.py) 的 `Scenario` 注入停用、来源变化及写失败。分别统计邮件正文、HTTP 请求、投递尝试、目标游标和日志。 |
| [F07](#f07) / [F08](#f08) / [F13](#f13) | 用 [模拟报告客户端](../../tests/integration/research_report_fixture.py) 和 [导入样本](../../tests/fixtures/research/supplement.json)。修改 `company.board`，使用有效日期，加入同股新闻摘要。分别断言快照诊断、预览、模拟传输及保存后报告。 |
| [F10](#f10) / [F11](#f11) / [F12](#f12) | 在 [行情组合](../../tests/integration/test_research_market_access.py)、[重启测试](../../tests/integration/test_cache_sqlite.py)、[图表接口](../../tests/integration/test_chart_series.py) 分别改变缺失日期、TTL 和查询结束时刻。 |

### 5.3 修复顺序

1. 同步处理模拟交易、行情、通知和模型边界的 [F01](#f01)–[F08](#f08)。每个问题先固化失败样例，再验证修复，不放宽原有断言。
2. 资料与图表批次补 [F10](#f10)–[F14](#f14)、[F19](#f19)，通知补 [F09](#f09)、[F16](#f16)–[F18](#f18)，计划建议补 [F15](#f15)。每批单独检查关闭、重启和旧版本回看。
3. 按第 4 节复验受影响的 V 项，重新执行 M5-02 至 M5-04，并在 M5-05 追加新版本、失败用例、修复提交和实测结果。保留原验收记录，真实试点另行授权。
