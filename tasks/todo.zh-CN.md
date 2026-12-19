# 交易计划监控与整笔同步实施清单

2026-12-13 · 已批准实施 · [开发计划及验收示例](plan.zh-CN.md) · [English](todo.md) · [验证记录](../docs/verification/2026-12-13-trade-monitoring.zh-CN.md)

**进度**　M01–M09、M11–M13 已通过离线检查。M10-A–E 已覆盖未触发路径。C4 仍需自然提醒与实际成交同步的证据。M14 已核对本地能力，仍缺少逐笔证据。

按依赖推进。M01 与 M02 可并行，M03 和 M04 可在各自前置项完成后并行。M10 等待实际事件时可开展就绪的 P1 工作。若逐笔触达是原文硬要求，M14 数据验证提前到 P0，并单列该类计划接入与验收。

S 表示小范围调整，M 表示跨文件改动。列出主要文件，Python 模块相对 `src/trade_plan_monitor/`，其他路径相对项目根目录。文档同步更新中英文版本。涉及新契约的任务先拆出模型与验证，再接入接口和页面，同步 OpenAPI 及生成类型。每个检查点保留测试结果、未解决问题及变更评审。

## P0 · 提取与验证基础

### M01 统一整笔同步规则

M · 无依赖 · `docs/specifications/monitoring/SPEC-unified-plan.md` · `docs/operations/minimal-closed-loop.md`

- [x] 将普通信号少填数量后作废余量的做法改为整笔确认，说明分次建仓、风险退出、旧回执和可选成交价的边界。先标记目标行为，发布时同步操作说明。
- [x] **验收**  双语核对 500 股例子、实际接口字段和历史兼容范围。提示、已读、确认成交三者只有最后一步改仓。

### M02 恢复行情准备测试

S · 无依赖 · `tests/integration/test_daily_plan_chain.py` · `tests/integration/test_unified_runtime.py`

- [x] 补齐测试替身对 `_prepare_revocation_closes` 的支持，保留正式收盘、分钟历史复用和无需派生历史的原断言。禁止跳过失败用例。
- [x] **验收**  运行 V1，原 3 项测试均通过。复验无撤销规则时不会增加供应商请求。

### M03 让用户看清提取结果与触发时机

M · 依赖 M01 · `ai/extraction.py` · `ai/plan_extraction.py` · `web/src/components/plans/AiReviewSummary.vue` · `tests/unit/test_prompt_v14.py` · `web/tests/unit/aiReviewSummary.spec.ts`

- [x] 用固定回包覆盖买入、卖出、观察和有歧义的原文。摘要列出原句、方向、股数、价格、确认周期、执行窗口和阻断原因。缺失价格或股数时禁止 AI 猜值。需要逐笔触达但数据不足时指明缺口。
- [x] **验收**  运行 V2、V3。可支持的计划能保存并明确批准启用，无法支持的要求定位到原句，修改原文后旧审核失效。记录首次成功数、总数及失败原因。

- [x] **检查点 C1**  三项行情测试恢复，支持与不支持的原文都能解释处理结果。

## P0 · 整笔同步与提醒入口

### M04 服务端只接受本次整笔数量

M · 依赖 M01, M02 · `web/daily_service.py` · `state/simulation.py` · `tests/integration/test_daily_plan_chain.py` · `tests/integration/test_daily_simulation.py` · `tests/integration/test_unified_simulation_transactions.py`

- [x] 现有幂等回执优先重放。新请求关闭 `allow_partial_signal_fill`，按交易原因和持仓版本复验。少报、超报或版本过期均不写入。保留 T+1、CORE、风险、持仓上限与冻结数量检查。
- [x] **验收**  运行 V1、V4。更新旧的部分成交成功断言，另留历史兼容样例。500 股只接受 500 股。同键同体返回原回执，同键异体冲突，双击、并发和回滚不重复记账。

### M05 计划页按整笔确认买卖

M · 依赖 M04 · `web/src/components/plans/PlanSimulationPanel.vue` · `web/tests/unit/dailySimulation.spec.ts` · `web/tests/e2e/condition-plan.spec.ts`

- [x] 删除可编辑数量，展示已授权股数、买卖方向及可选价格来源。普通操作仅在当前 `READY` 且数量为正时可用。风险退出显示本次实际可卖的授权量。完成后展示回执和变动前后持仓。
- [x] **验收**  运行 V3、V4。验证空价、手填价、超出 30% 限制、联动折减、风险退出和过期。刷新后已消费信号不可再点。

### M06 在提醒中心直接确认

M · 依赖 M05 · `web/src/views/AlertsView.vue` · `web/src/components/alerts/AlertTable.vue` · `web/src/components/plans/PlanSimulationPanel.vue` · `web/tests/unit/AlertsView.spec.ts`

- [x] 复用计划页确认操作，按 `planVersionId`、`causeId` 和当前修订号获取最新状态。可用交易显示「已买入 500 股」或对应卖出动作。保留计划详情链接。仅提醒、旧版、已过期及待复评事件不提供普通确认。
- [x] **验收**  运行 V3。用两个页面同时操作，只产生一条回执。数量已变时提示刷新。模拟响应丢失，恢复后回执、持仓和提醒状态一致，已读操作不触发交易。

- [x] **检查点 C2**  计划页和提醒中心操作同一信号只更新一次，纯提醒不出现买卖按钮。

## P0 · 补录、纠错与隔离回归

### M07 补记已成交的整笔信号

M · 依赖 M04 · `web/routers/daily_plans.py` · `web/daily_service.py` · `state/daily_accounting.py` · `tests/integration/test_daily_simulation.py`

- [x] 先定义独立补记契约，再实现受限写入。绑定原信号、原授权数量、实际成交价和时间、原因。只有原执行窗口内实际成交且尚未登记才可补记。过期信号不会重新变成可执行。无法核实的记录留待核对。
- [x] **验收**  用临时账本验证 14:59 成交、15:00 后补记，按实际交易日核算可卖数量。重复、超量、时间冲突和后续依赖无法重建时不重复或静默写入。正常同步仍校验当前行情。

### M08 提供持仓核对与整笔纠错

M · 依赖 M06, M07 · `web/src/components/plans/PlanSimulationPanel.vue` · `state/daily_accounting.py` · `web/daily_service.py` · `web/tests/unit/dailySimulation.spec.ts` · `tests/integration/test_daily_simulation.py`

- [x] 把补记和纠错放在次级入口，展示证券、原记录、前后持仓与影响。误记通过关联冲正记录更正，保留原凭证、原因与操作时间。禁止重复初始化、直接覆盖余额、拆分或追补余量。
- [x] **验收**  验证漏记、误点、重复冲正和存在后续卖出的情形。可安全重算时刷新持仓、可卖量和依赖规则。无法重算时不写入并指明受影响信号，防止错误提示。

### M09 完成隔离端到端回归

M · 依赖 M03, M06, M08 · `web/tests/e2e/condition-plan.spec.ts` · `tests/integration/test_daily_plan_chain.py` · `tests/integration/test_unified_runtime.py` · `tests/integration/test_plan_risk_exit_buy_lock.py`

- [x] 从原文开始，用固定 AI 回包、可控行情和临时 SQLite 跑通 MTS-05。增加风险卖出、行情缺失、重启、过期、仅查看和重复提交对照组。
- [x] **验收**  运行 V1–V5。核对 100 → 600 → 900 → 700 股、可卖量、回执数和后续规则状态，旧版不能再次触发登记。保留失败样例和修复记录。

- [x] **检查点 C3**  正常与例外路径均无重复入账。旧回执可读，版本切换、重启后持仓正确。

## P0 · 真实运行验收

### M10 单独验收真实运行

S · 依赖 M09 · `docs/verification/2026-12-minimal-closed-loop.md`

- [ ] 在真实服务授权范围内记录一份当前原文从提取到启用的结果、行情时点和用户看到的提醒。只对用户自行决定并实际完成的交易核对回执、持仓及下一次判断。不得为验收要求真实下单。
- [ ] **验收**  分列实际调用、原始回包重放、历史行情和合成场景。记录各步时间与结果，未触发或未成交标记待验证。只有真实正例才关闭对应验收项。

- [ ] **检查点 C4**  标明已验证范围与仍缺的真实证据。没有真实正例时保留开放状态。

#### M10 · P0 修复 · 2026-12-14

以下检查均使用隔离数据，C4 仍需新的真实运行证据。

- [x] P0-1 对完整匹配的 v14 收盘计划使用精简回包 `official-close-v1`。继续拒绝截断回包。
- [x] P0-2 区分当前持仓和退出后的保留量。全部清仓覆盖 CORE 和 TACTICAL，两项目标均为 0。
- [x] P0-3 一次正式收盘即判断价格条件。仅提醒规则不附带交易股数。
- [x] P0-4 区分 `FROM_TRADING_DAY` 和 `NEXT_EXCHANGE_SESSION_ONLY`。后者在执行日 15:00 失效，过期确认被拒绝。
- [x] P0-5 提取或审核时拦截数量冲突、比较符改动、条款错绑和执行期限遗漏。
- [x] P0-6 离线重放截断回包。用合成数据验证成功提取、审核、过期与整笔成交确认。

#### M10 · 真实复验后的股数单位修复 · 2026-12-14

- [x] P0-7 明确 v14 内部提示词。以元表示的价格换算为分，识别到标准头部后按原文照录股数。
- [x] P0-8 逐项对照回包股数与原文条款。发现差异即拦截，不缩放股数，不生成草稿。
- [x] P0-9 提取页对每项 `AI_POSITION_QTY_MISMATCH` 显示原文股数和提取股数。
- [x] P0-10 离线重放完整真实回包，另用模拟股数验证成功路径。
- [x] P0-11 使用 1 次获授权的真实提取验证股数单位修复。对照未经修改的回包、草稿与原文。C4 下的启用及后续真实环节仍待验证。

#### M10 · 正式验收准备 · 2026-12-14

- [x] P0-1 为已保存草稿准备对应交易所日历，不启用计划，不登记持仓。
- [x] P0-2 用原始回包在隔离库演练 T01–T10，使用合成买入计划演练 T11。
- [x] P0-3 核对回滚、重复请求、日历缓存更新、原有 HTTP 422 响应和重启恢复。
- [x] P0-4 单独创建并校验 SQLite 在线备份。离线核对默认数据库和本地数据服务配置的兼容性。
- [x] P0-5 在授权范围内按[实际验收流程](../docs/operations/m10-live-acceptance.zh-CN.md)完成 M10-A–C，启用及后续步骤见 P0-6。
  - [x] P0-5a 保存并重开真实 AI 草稿，对照 A 段核验 4 项股数、3 条规则和 17 个子句。
  - [x] P0-5b 核实已入库的 5 行深交所日历和持仓待初始化状态，保留历史记录。
  - [x] P0-5c 核对服务就绪、调度、输入可用性和期初持仓核对后的回读结果。
- [ ] P0-6 经明确批准启用后，观察真实判断、可见提醒和自主成交。缺少实证的环节在 C4 下保持开放。
  - [x] M10-D/E 核验启用边界及正式收盘未触发路径。
  - [ ] M10-F 自然触发后核对用户可见提醒、时间、方向、股数和期限。仅确认已读不改仓。
  - [ ] M10-G 自主整笔成交后仅同步一次，核对回执、持仓、防重复和后续判断。
- [x] M10-UI 使用隔离测试数据核验提醒阈值、到期、整笔退出与买入。C4 保持开放。

### M10-R · P0 已完成收盘判断的启动恢复

- [x] 重核原始评估、启用版本、持仓、风险、日线和复权因子。重启及同日重试保留原判断和原投递，依据不足时只读展示。
- [x] 总览、计划详情、系统健康页统一目标交易日、判断状态和原评估时间。通知验证保持独立。[隔离回归](../docs/verification/monitoring-regression.zh-CN.md)。
- [x] 确认重启后不会重复评估或投递。M10-F/G 保持开放。

### M10-R · P0 监控状态读取

- [x] P0-1 在 64 MiB 上限内共享并发指数校验。核对全部字节和类型，覆盖完成竞态、取消和原等待期限。
- [x] P0-2 跨过截止时间时在两次尝试内重新采样。调度停滞时保持只读，复核启用和运行身份。
- [x] P0-3 分类记录读取失败原因和耗时，保护计划数据，保持公开错误响应不变。[隔离回归](../docs/verification/monitoring-regression.zh-CN.md)。
- [x] 重启后核对健康接口和总览接口的并发读取。

### M10-R · P0 协调器推进期间的心跳重试

- [x] P0-1 保留前后两次核对，限制等待到期调度的时间，区分进度推进与计划、运行实例或配置变化。
- [x] P0-2 重试时重扫全部历史，仅在同一次读取内复用完全一致的指数校验结果，返回前仍检查原有 15 秒期限。
- [x] P0-3 完成 515 项离线测试、10 组前后对照及三路并发心跳各至少 30 分钟的连续观察。[隔离结果](../docs/verification/monitoring-regression.zh-CN.md)。
- [x] 验证观察窗口内三页的连接连续性。

## P1 · 日常使用增强

### M10-R · P1 休市期间的显示

- [x] P1-1 区分休市、日历缺失、未登记和真实零可卖。仅在持仓一致时显示带日期的上一交易日可卖数量，供核对。
- [x] P1-2 总览、计划详情和系统健康页说明已核实的上次收盘判断，保留本轮就绪限制和故障提示。[隔离回归](../docs/verification/monitoring-regression.zh-CN.md)。
- [x] 核对三页的休市状态，定位独立风险提示。
- [x] P0 并发复现协调器延迟推进和立即安排下一步的情形，限制最后一次读取前的等待时间，补充早期 HTTP 503 诊断。
- [x] P1 独立严重技术风险可显示上次收盘核实的未触发结果，保留本轮操作限制。[后续核验](../docs/verification/monitoring-regression.zh-CN.md)。
- [x] P1 修正 `test_daily_plan_boundaries.py` 中 3 项机动仓卖压及技术风险用例的启用时间，验证收盘后启用的替代计划无法继承当日收盘信号。
- [x] 核对风险卡及三页至少 30 分钟，期间未出现 `AUTHORITY_CHANGED`、`WAIT_EXPIRED` 或 HTTP 503。
- [ ] 开市后核对实际可卖数量和就绪状态，收盘后核对行情、规则、提醒及历史增量。仅在尚未完成时于定时重试后复查。

### M10-R · P1 前端读取与核验提示

- [x] P1-1 合并首次资源读取，稳定时 60 秒后刷新，同一次版本加载复用操作表单配置，指数只跳过已覆盖的观察时点。保留独立持仓读取、运行状态读取和操作前校验。
- [x] P1-2 等待首次心跳时标明历史判断、进度及提醒。三页核对收盘判断恢复和缺少正式日线两种情况。[隔离回归](../docs/verification/monitoring-regression.zh-CN.md)。
- [x] 前端发布后复核三页，并在 M10-R 中跟进心跳稳定性。

### M10-UI · 按优先级排列的问题

勾选范围为开发及[隔离回归](../docs/verification/monitoring-regression.zh-CN.md)。部署与真实 M10-F/G 单独验收。

- [x] P1-1 缺少收盘判断依据时显示等待评估，核实条件不成立后才显示「未触发」。
- [x] P1-2 · UI-3 已触发且过期时说明确认日期、单日执行期限、未成交和不顺延。
- [x] P1-3 · UI-2 核实成交后，其他标签页撤下旧操作并回读持仓。保留提交前复核及后端防重复校验。
- [x] P1-4 区分交易日历缺口、日线缺失、返回异常和复权因子问题。验证按原调度重试后恢复，阻断期间不沿用旧信号。
- [x] P1-5 · UI-1 统计同一查询页实际新增的提醒。同一收盘复查、已阅及筛选均不重复计数。
- [x] P1-6 分开说明监控进程、已完成判断和通知送达待验证。保留服务端综合结论和原有效期。
- [x] 部署后复核前后端兼容性、判断恢复及通知状态。M10-F/G 仍需自然发生的真实证据。

### M11 支持明示的分钟级观察

M · 依赖 M02, M03 · `domain/unified_plan_models.py` · `runtime/service.py` · `runtime/daily_service.py` · `ai/plan_extraction.py` · `tests/integration/test_unified_runtime.py`

- [x] 按明确原文增加 1 分钟收盘或最高价、最低价阈值观察，展示数据时间与延迟。使用独立通知身份，定义去重和再触发条件，保持原 5 分钟与日线逻辑。
- [x] **验收**  用 10:02 达阈值、10:05 已离开及行情断档样例验证。分钟观察不产生买卖授权，不修改持仓，不替代逐笔区间触达。

### M12 增加可选的醒目提醒

S · 依赖 M06 · `web/src/views/AlertsView.vue` · `web/src/components/alerts/AlertRail.vue` · `web/tests/unit/AlertsView.spec.ts`

- [x] 先选择声音或桌面通知中的一个通道。用户可关闭，授权失败时保留应用内提醒。外部通知只引导回到当前提醒。
- [x] **验收**  测试拒绝权限、重连和重复事件。每个事件只提示一次，不代替已读或成交确认。

### M13 换版前展示持仓与规则变化

M · 依赖 M05, M09 · `web/src/components/plans/PlanWorkbench.vue` · `web/src/composables/usePlanWorkspace.ts` · `web/tests/unit/PlanWorkbench.spec.ts`

- [x] 在日常工作台展示前后版本的买卖规则、失效信号、保留持仓与风险义务。继续独立审核，回测计划库不得自动启用日常计划。
- [x] **验收**  重复 MTS-05 的换版步骤。核对换版前后均为 900 股，已失效操作不可用，随后卖出 200 股后为 700 股。

- [x] **检查点 C5**  提醒方式符合原文，通知可控，换版时用户能看清哪些状态延续。

## P2 · 按需调研

### M14 核实逐笔触达所需行情

S · 依赖 M02, M03 · `market_data/tushare.py` · `market_data/sessions.py` · `docs/specifications/monitoring/SPEC-pressure-no-chase.md`

- [ ] 评估可获授权的逐笔成交数据、时间戳、区间边界、断档和延迟。有明确逐笔需求时提前做此项。验证通过后另排接入、规则、提醒和回归，不自动改变旧规则含义。
- [ ] **验收**  对照真实区间内成交、跳价跨越区间、缺失记录。只有证据支持的情况才判定命中，缺失证据保持不可用并说明原因。

- [x] **检查点 C6**  记录行情是否满足需求和受限场景，单独决策后续接入。

## MTS-V 定向验证命令

在 `trade-plan-monitor/` 运行。V1 重跑后端基线，V2 检查提取，V3 覆盖前端，V4 验证交易原子性和受限数量，V5 验证类型、构建和浏览器操作。新功能须补充对应的测试，已有命令仅覆盖现有入口。真实调用与离线测试分别记录。

```powershell
# V1
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -m "not live" tests/integration/test_daily_plan_chain.py tests/integration/test_daily_simulation.py tests/integration/test_unified_runtime.py tests/integration/test_plan_risk_exit_buy_lock.py tests/integration/test_filled_route_stop.py tests/unit/test_ai_treatment_acceptance.py

# V2
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -m "not live" tests/unit/test_prompt_v14.py tests/unit/test_v14_risk_scope_mapping.py tests/integration/test_source_coverage_extraction_api.py tests/unit/test_minute_observation_contract.py

# V3
npm --prefix web run test -- --run tests/unit/AlertsView.spec.ts tests/unit/dailySimulation.spec.ts tests/unit/aiReviewSummary.spec.ts tests/unit/PlanWorkbench.spec.ts tests/unit/tradeReconciliation.spec.ts tests/unit/AlertsRoute.spec.ts tests/unit/usePlanWorkspaceConcurrency.spec.ts

# V4
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider -m "not live" tests/integration/test_unified_simulation_transactions.py tests/integration/test_market_exception_simulation.py tests/integration/test_p2_simulation.py tests/integration/test_p3_simulation.py tests/integration/test_trade_reconciliation.py tests/integration/test_p0_trade_monitoring.py tests/integration/test_minute_observations.py tests/integration/test_plan_readiness_staged_waits.py

# V5
npm --prefix web run type-check
npm --prefix web run build
npm --prefix web run test:e2e -- tests/e2e/condition-plan.spec.ts
```

下方为既有回测任务的历史记录。原完成和取消状态不影响 M01–M14。

---

# 修复任务：按日计划连续回测

当前状态 — 2026-10-18，Asia/Shanghai：**约定范围内功能验收完成**，基线 `7046d2e` 已合入 `main`。[修复方案](plan.zh-CN.md)；[英文权威版](todo.md)。范围和保留限制见 [BA-01–BA-06](../docs/verification/2026-10-18-backtest-functional-acceptance.zh-CN.md)。RP 编号仍独立于历史 ML 完成／取消记录，具体 API 审查仍为 RP-T14/U11。保留下文带日期的历史进度。

## BA-T01 — 验收收尾

| 工作 | 状态 | 当前依据 |
| --- | --- | --- |
| RP-T01–RP-T20 连续性修复 | 完成，20/20 | [验证历史](../docs/verification/monitor-loop-backtest.zh-CN.md)中的 RP-V01–RP-V20 |
| 单份原文准备、日期确认和已审核计划库 | 完成 | BA-S01–BA-S02 |
| 通用继承和有界提取纠正 | 完成，保留明确语义审核 | [GI-03](generic-plan-inheritance.zh-CN.md#gi-03--当前状态)、CR-V01–CR-V02；BA-05 保留审核辅助限制 |
| 日线价格基准和连续账户 | 完成 | BA-S03、CR-V04 |
| 逐份诊断和完整规则对照 | 完成 | BA-S05、CR-V05；旧第四份取消为历史 |
| 按持仓范围执行风险退出 | 完成 | [CR-04](cohort-risk-execution.zh-CN.md#cr-04--完成记录)；替代 RW-03 此前执行不支持的限制 |
| 顶部收益汇总 | 完成 | [PS-02](result-profit-summary.zh-CN.md#ps-02--验证) |
| 精简服务管理 | SC-01–SC-02 内完成；保留扩大浏览器检查失败 | [SC-03](compact-backtest-service.zh-CN.md#sc-03--验证与状态) |
| 精简运行记录筛选及统一截止日期 | RF-01–RF-02 内完成；实际服务验证通过 | [RF-03](run-record-filters.zh-CN.md#rf-03--验证与状态) |
| 临时读取失败及准备进度 | BR-01–BR-02 内完成；实际并发读取和完整准备流程验证通过 | [BR-03](backtest-read-reliability.zh-CN.md#br-03--验证与状态) |
| 自动准备行情及只读数据管理 | 已完成；四份实际计划及缺数据浏览器流程通过，旧报告及 47 份文件未变 | [AD-01–AD-03](automatic-backtest-data.zh-CN.md) |
| 已完成结果读取争用 | 已完成；180 项后端检查通过，相同及混合实际并发读取全部 200，两份报告与 50 份文件未变 | [RR-01–RR-03](result-read-isolation.zh-CN.md) |
| 双语验收记录和任务收尾 | 完成 | BA-01–BA-06；本次更新检查双语一致性、链接和差异 |

BA-02 内没有未完成实施任务。原文定性条件未量化、实际样本零成交及未重新完成全量集成／容量认证，仍为 BA-05 中的明确限制，不标记为已通过保证。此次文档收尾不改变运行行为或验收门槛。


实施进度，2026-10-10：用户已在当前会话授权本受限修复。RP-T01 完成：恢复原始 ML01–ML13、具体编解码/顺序编辑矩阵；11 项夹具检查及 14 项夹具/旧格式兼容检查通过；故意将账本预期 899500 改为 899501 后失败，已恢复精确字节。Ruff、双语章节/链接检查和差异审阅通过。这里只验证基准，不代表运行时连续性通过。**20 项修复任务，完成 1 项。** 下一项 RP-T02。下文历史仅规划授权措辞由本指令覆盖，具体 API 审查仍待完成。

RP-T02 完成：独立的 v2 原文/日程/输入编解码保持 v1 边界，实现规范生效日选择、首日初始账户锚定及因果权限身份。独立审阅发现并修复嵌套子类绕过和跳过首日问题。65 项日程/输入/夹具/旧格式兼容检查通过；后续版本开盘可用性变异被检出并恢复。Ruff 和差异检查通过。**20 项修复任务，完成 2 项。** 下一项 RP-T03；RP-C01 尚未通过。

RP-T03 完成，RP-C01 通过：一个私有会话经共享激活事务遍历已审核版本，保留账户/风险状态，关闭旧普通意图，记录背景差异而不虚构交易。独立审阅修复重复原始快照身份及失效事件权限问题。64 项运行时/账户/循环/报告/夹具/旧格式检查通过，其中包含 10 项切换用例；故意移除普通意图关闭后失败，已恢复精确字节。Ruff 和差异检查通过。**20 项修复任务，完成 3 项。** 下一项 RP-T04。端到端准备、发布及界面验收仍待完成。

RP-T04 完成：v2 有序条目复用既有带标记文档存储，保留 v1 记录/回执，执行原文及前项绑定，只使变更后缀失效。已检查整链审核精确绑定及 UNKNOWN/取消中排他。独立审阅修复持久化前对构造原文对象的重新校验。91 项存储/输入检查通过；移除前项基础绑定校验后按预期失败，已恢复原始字节。Ruff 和差异审阅通过。**20 项修复任务，完成 4 项。** 下一项 RP-T05。顺序提取和冻结仍属 RP-T07/RP-T08。

RP-T05 完成：首份原文提取保持不变；后续提取采用独立受限契约，仅包含本份原文、已校验前项上下文、明确范围/操作及不具账户修改权限的持仓陈述。独立审阅发现并修复跨仓位数量错配及重叠证据。144 项提取/提供方检查通过，其中新增 23 项后续提取用例；两项账户归属回归在修复前失败。Windows 沙箱阻塞 asyncio 本机连接初始化，经批准在沙箱外运行本地模拟提供方检查后通过。Ruff 和差异检查通过。**20 项修复任务，完成 5 项。** 下一项 RP-T06；候选仍须程序整理及显式审核。

RP-T06 完成，RP-C02 通过：确定性的完整替换及显式新增/修改/撤销/保留操作生成完整候选和可审核差异。索引变化后，继承字段仍保留原始来源片段、绑定路径和人工补充哈希；后续持仓只作为比较背景。独立审阅复现并修复否定/假设替换及缺乏依据的账户依赖归属。67 项合并/绑定/夹具/日程检查通过，其中 31 项合并/绑定用例覆盖受限证据经存储重启后的保留。有限的字面范围/依赖检查让其他措辞继续待显式审核。Ruff 和差异审阅通过。**20 项修复任务，完成 6 项。** 下一项 RP-T07；工作线程集成及整链冻结仍待完成。

RP-T07 完成。用户于 2026-10-11 批准 RP05-A01，两项取消不变量回归现已通过。同一自有操作串行处理条目，执行原文/前项/代次校验、逐项重试预算、显式未知结果恢复及精确编辑回执。取消保留已校验前项和原始尝试绑定，实际调用结束前持续全局互斥，并拒绝晚到完成。169 项准备服务/工作线程/存储检查通过，包含重启及实际阻塞模拟提供方的取消。Ruff、双语检查及独立差异审阅通过。**20 项修复任务，完成 7 项。** 下一项 RP-T08。

RP-T08 完成，RP-C03 通过：显式逐项纠正校验原始来源/前项证据，保留前缀并使后项失效；独立的整链显式审核冻结完整版本、来源证据、日程及一份期初账户。整链审核哈希绑定账户和提取身份，与版本因果身份分离。独立测试复现账户/候选篡改及六项已审核候选来源错配，均已修复。194 项审核/存储/工作线程/旧格式检查通过，其中包含 30 项集合用例。Ruff 和独立差异审阅通过。**20 项修复任务，完成 8 项。** 下一项 RP-T09；集合公开端点仍属 RP-T12。

RP-T09 完成：独立的版本链数据编解码冻结相关版本绑定及证据需求并集，不改变 v1 字节。每个版本检查生效时已可用的历史，后续分钟历史不足保留可见提示，不增加准入门槛。回放帧仅跟随当前选中版本，截止范围之后的原文不影响冻结数据集。51 项数据/截止/发布/旧格式检查通过，包含 13 项新增用例；后续分钟历史提示缺失已先复现再修复。Ruff 和独立差异审阅通过。**20 项修复任务，完成 9 项。** 下一项 RP-T10。

RP-T10 完成：独立的存储输入编解码复制完整审核链及不可变行情日，校验账户/日程/需求精确绑定，拒绝行情日顺序调换，并保留 v1 哈希。组装流程在既有预留下使用初始原文和相关需求并集。用户于 2026-10-11 批准 RP05-A02 及后续授权 RP05-A03，两处首项快照读取现已支持集合登记与重新读取。50 项输入存储/提交/旧格式检查全部通过，包含此前失败的两项登记与提交用例。Ruff 和独立差异审阅通过。**20 项修复任务，完成 10 项。** 下一项 RP-T11。

RP-T11 依据 RP05-A03 补充范围：加入 `src/trade_plan_monitor/backtest/loop_replay.py`，仅用于回放发布时按 v1/v2 分派持久化事件解码。报告/事件哈希域保持独立，不新增生产模块或资源所有者。

RP-T11 完成，RP-C04 通过：独立 v5 报告通过既有原子任务完成流程发布完整日程、连续估值/账户和带版本的因果事件。保留 v4 字节/读取及最新 30 次产物留存。独立审阅复现了重算哈希后仍可隐藏中间版本的伪造轨迹，逐个日程生效边界检查现已拒绝该轨迹。报告/发布/留存/切换/工作线程/旧格式六文件测试共 51 项通过，最终边界修复后的 7 项版本链快速检查全部通过。Ruff 和独立差异审阅通过。**20 项修复任务，完成 11 项。** 下一项 RP-T12。

RP-T12 依据 RP05-A03 补充范围：加入 `src/trade_plan_monitor/backtest/preparation_store.py`，仅复用既有不可变回执查询，在全局准入前重放 `CORRECT_ITEM` 命令。不新增表或回执格式。根进度/冻结确认使用有界引用，绑定修订的条目分页在既有 2 MiB 响应限制内提供原文及有类型的候选证据。

RP-T12 完成：显式 v2 准备分支支持批量创建、精确原文/排序编辑、选定条目的提取绑定、整项操作控制、条目纠正和整链审核。绑定修订的分页完整保留原文/证据，并适配既有 2 MiB 上限；非法查询及超限请求体在获取资源前拒绝。精确纠正回执可在全局互斥占用时重放。独立 HTTP 复现最初对合法集合创建返回 422，另有五项分页预校验提前初始化问题均已复现并修复。232 项 API/契约/工作线程/审核检查全部通过，包含两套生成 profile 和嵌套修订安全整数。Ruff 和独立差异审阅通过。**20 项修复任务，完成 12 项。** 下一项 RP-T13。

RP-T13 依据 RP05-A03 补充范围：仅更新 `tests/integration/test_monitor_loop_submission.py` 的两项集合用例，使用现已必需的 `schemaVersion: prepared-loop-plan-v2` 命令，保留原始截止/幂等断言。公开 `monitor-loop-result-v2` 提供轻量有序版本/来源绑定，以及含 `report_schema_version: backtest-report-v5` 的有类型报告头，不重复私有完整日程。投影前仍校验不可变完整报告，公开报告头不是可独立重算哈希的私有报告编解码。这样避免在既有 4 MiB 结果上限内重复最多 256 份快照。

RP-T13 已完成：必须显式使用 prepared-loop-plan-v2 命令提交一条已复核计划链；有界 monitor-loop-result-v2 投影有序来源/版本证据、带类型的 backtest-report-v5 报告摘要和版本事件分页。独立 HTTP 测试复现了旧格式联合解析异常；修复后 4 项连续结果 HTTP 检查和 12 项旧结果接口检查全部通过，提交套件 27 项检查通过。两项未改动的快照检查等待 RP-T14 生成与审查。Ruff 和独立差异审查通过。**20 项修复任务，完成 13 项。** 下一项：RP-T14。

RP-T14 按 RP05-A03 增补：独立具体接口审查发现，批量创建类型把格式标识公布为可选，但 HTTP 实际要求必填。仅增补 `src/trade_plan_monitor/web/preparation_schemas.py` 和 `tests/integration/test_plan_preparation_contract.py`，增加格式标识必填的公开创建类型及回归测试。私有输入默认值与字节保持不变；审批前重新生成并审查具体产物。

RP-T14 已完成，RP-C05 通过：两套实际生成契约的独立审查仅批准一条新条目分页路径、10 个既有操作的增量修改和 36 个新模型；三个旧模型增加联合分支，其余旧接口精确不变。先在两套配置复现公开创建格式标识未必填问题，再完成修复。U11 在持续授权下记录四份已审查产物哈希。54 项快照/准备/结果契约检查及两套生成一致性检查全部通过。Windows 沙箱中的本地契约运行停滞，获准使用隔离环境重新运行后通过。完整前端类型检查发现计划由 RP-T18 处理的新事件联合类型使用处，未屏蔽检查。Ruff 与差异检查通过。**20 项修复任务，完成 14 项。** 下一项：RP-T15。

RP-T15 已完成：现有控制器支持一条有序集合、绑定修订的完整条目分页、保留本地原文修改、稳定变更回执、显式条目修正与精确整链复核。独立测试复现了可变账户数据改变同 key 重试内容，以及合并候选来源身份错配，两项均已修复。128 项准备/控制器/既有复核/创建页面检查全部通过，其中控制器与传输层 82 项。T15 无类型错误；两个已知事件联合类型使用处仍由 RP-T18 适配。Windows 沙箱阻断 Vitest 临时文件重命名，获准本地重跑后通过。差异审查通过。**20 项修复任务，完成 15 项。** 下一项：RP-T16。

RP-T16 按 RP05-A03 增补：`web/src/api/preparationReview.ts` 仅调整检查参数的只读兼容类型，使 Vue 投影复用既有检查，无需复制数据或改变校验行为。

RP-T16 已完成：分组录入保留各原文/日期及文件边界，进度展示有序条目尝试次数，复核展示完整合并计划、继承证据、差异和仅供比较的持仓。初始补充通过显式条目修正提交；修正后的首项必须人工输入唯一期初账户，并确认未知事实。保留可选单份原文录入。独立审查复现上传文件删除已填日期空白来源的问题，修复后保留全部已编写条目。145 项准备/复核/创建页面检查全部通过，其中复核组件 44 项。T16 无类型错误；已知结果事件使用处仍由 RP-T18 适配。独立差异审查通过。**20 项修复任务，完成 16 项。** 下一项：RP-T17。

RP-T17 按 RP05-A03 增补：仅增加 `web/src/views/BacktestNewView.vue`，把已复核集合确认绑定到既有回测表单。

RP-T17 已完成，RP-C06 在控制器/组件层通过：一条已复核集合只生成一次 prepared-loop-plan-v2 请求，绑定唯一清单、期初账户、响应/结束设置及费用。即使外部复核选择变化，未知结果也继续使用不可变的原命令与 key。41 项回测表单/创建页面检查全部通过，其中回测表单 22 项；独立审查无新增阻塞。完整浏览器验收仍待 RP-T19，已知结果事件使用处仍由 RP-T18 适配。**20 项修复任务，完成 17 项。** 下一项：RP-T18。

RP05-A03 下 RP-T18 的必要文件补充：增加 `web/src/api/monitorLoopValues.ts` 和 `web/src/api/backtests.ts` 以读取已批准的 v2 契约；增加 `src/trade_plan_monitor/backtest/loop_publication.py`、`src/trade_plan_monitor/backtest/results.py`、`src/trade_plan_monitor/backtest/composition.py` 和 `tests/integration/test_monitor_loop_result_api.py`，通过现有有界曲线契约投影完整、已验证的 v5 每日权益。保持 v4 行为、未知值、过期状态、2,000 点及 4 MiB 上限。`web/tests/unit/PlanPreparationReview.spec.ts` 仅修正审核测试辅助函数的参数类型。RP-T19 另补充 `tests/integration/test_monitor_loop_production_composition.py`，仅用于真实浏览器的伪供应商夹具。这些是 RP-A08／原 ML07–ML09 所需修复，不扩展产品范围。

RP05-A03 下 RP-T19 的复现补充：真实完整原文提取暴露出显式空规则集合无法使用 SOURCE 证据、明确否定能力的整句被误报不支持两处缺口。仅补充 `src/trade_plan_monitor/ai/daily_review.py`、`src/trade_plan_monitor/ai/loop_plan_extraction.py` 和 `src/trade_plan_monitor/ai/update_review.py`，处理严格的字面证据，并在现有生产组合夹具中加入正反例。不会引入 AI 自行批准、推断空策略或不支持的交易能力。较晚的期初账户快照还必须先通过真实整链提交复现，再做受限的开始时间修正。

RP-T18 已完成：一个连续结果展示有序版本日历、准确的原文与审核绑定、替换／延续／无有效权限事件、账户差异和已关闭意图。此前缺失的 v5 曲线现在先在同一读取快照内验证完整事件链，再投影期初及每日最后估值；保留未知值和过期状态，v4 行为不变。37 项结果／发布检查和 61 项结果组件检查全部通过，完整前端类型检查通过。独立审查通过。测试夹具修正使用规范时间格式、公开权益投影及原有 1,000 行保留批次；没有降低断言或上限。此前审核测试的辅助函数仅修正参数类型。**20 项修复任务，完成 18 项。** 下一项：RP-T19；完整浏览器和业务验收仍待完成。

同一 RP-T19 证据修复的独立反例回归可补充 `tests/unit/test_daily_review.py` 和 `tests/unit/test_monitor_loop_extraction.py`；不改变其他行为或测试阈值。

RP-T19 浏览器复现另需补充 `src/trade_plan_monitor/backtest/preparation_review.py`：原提取重载及已冻结 v1 证据校验须复用同一严格限定的不支持原文检查，否则有效的完整首份原文会在用作后继上下文时被误拒。既有存储字节及哈希域不变。

RP-T19 另复现第三份完整原文因显式闭区间布尔证据失败。既有 `daily_review.py` 补充范围仅包含 v5 `include_low`／`include_high` 完整字面 `path=true`／`path=false` SOURCE 声明，并补充反例单元检查；仍拒绝任意布尔值推断。

RP-T19 已实际复现整链审核 HTTP 409：原始原文前夜可用，期初账户在首个生效日 09:00。补充 `src/trade_plan_monitor/backtest/composition.py` 并延伸既有 `preparation_review.py` 范围，仅让 v2 审核／提交一致地取原文可用时间、首个生效日午夜及期初快照的最大值。开始时间必须仍在首个生效日；保留 v1 语义，并拒绝尚不可用的期初估值。这是恢复声明的 RP-A09 输入，不是平移原文日期。

仅为该 RP-T19 开始时间修正，补充 `tests/integration/test_plan_preparation_review.py` 中独立的首日期初快照、跨日拒绝及不可用期初估值回归。

RP-T19 真实浏览器复现：修改第三份原文后重提取返回 HTTP 409 PREPARATION_ITEM_BINDING_CONFLICT。按 RP05-A03 仅补充 `web/src/composables/usePlanPreparation.ts` 和 `web/tests/unit/PlanPreparation.spec.ts`，从同一修订的完整条目列表取得当前已验证前项候选，作为提取绑定，而不是使用已失效条目被清空的历史 baseHash。服务端检查、未知命令身份与重试次数保持不变。

RP-T19 已完成：最终真实 Chrome 三条流程全部通过（4.0 分钟），覆盖四份完整原文、中间项重试、前项不变／后缀失效、拒绝第二个未完成操作、一次整链审核／提交、字面连续账本及全部 7 个权益点。控制台／页面错误为空。完整前端 1,028 项通过；原 600/600 秒负载门槛通过，完成 5 次回放。独立审查通过。**20 项修复任务，完成 19 项。** 下一项 RP-T20 核对文档；本轮不推送。

RP-T20 已完成，RP-C07 通过：操作指南说明一次有序准备、明确整链审核、一个连续账户／运行、精确 API 判别字段、恢复及完整权益。RP-V20 将 RP-B01–RP-B10 对应原 ML 门槛，保留 ML-A07/ML-A11/ML-A13/ML-A16–ML-A18，不取消验收项。独立双语审查及章节／字面量／数值／命令／链接一致性和差异检查通过；两套生成 API 与 U11 四个哈希保持精确一致。历史失败和无关文件完整保留。**20 项修复任务，完成 20 项。** 所有要求的修复工作已完成，仅本地提交，不推送或部署。

## RP-TASK-RULES. 执行边界

2026-10-10 双语勘误：历史 ML-T35/ML-T36 的中文文件计数纠正为 5/6，与既有确切文件清单及英文记录一致。历史完成状态和验证证据不变。

按下列顺序执行，依赖列同时明确前置条件。每项包含确切文件白名单、验收和验证；P/V 命令按 RP-CHECKS 添加前缀。验证命令中出现的文件仅为读取/测试对象，不自动获得额外编辑权限。计划新增文件已标明。源代码修改不得超出各项清单；本方案/清单及既有验证文档对的常规双语进度/证据更新，须写明实际结果，不得改变基准。每个增量可在不改变行为的前提下拆至约五个手写代码/测试文件，双语文档和机械生成产物单列。

RP-T01 恢复被取消的 ML 要求，同时保留历史完成证据。新增 v2 测试接受连续性，旧格式拒绝测试继续作为兼容检查。集成期间保持既有单份流程可用，未完成候选不能取得执行权限。本任务序列不包含新的全局功能开关框架。

## RP-TASKS. 顺序任务

### RP-T01. 锁定恢复要求与独立夹具

- [x] 实现、验证并完成差异审阅。
- **依赖:** 无; **验收:** RP-A09, RP-A10, RP-A12.
- **允许文件:** `docs/specifications/backtesting/PROPOSAL-monitor-loop-backtest.md`; `docs/specifications/backtesting/PROPOSAL-monitor-loop-backtest.zh-CN.md`; `tests/fixtures/monitor_loop_continuity.json`（新增）; `tests/unit/test_monitor_loop_continuity_fixture.py`（新增）.
- **结果:** 恢复原业务条款并保留后续平台决定；记录 RP04 字段/版本矩阵、夹具字面量预期及旧冻结兼容用例，不修改运行逻辑。
- **验证:** `P: tests/unit/test_monitor_loop_continuity_fixture.py`.

### RP-T02. 恢复日程输入

- [x] 实现、验证并完成差异审阅。
- **依赖:** RP-T01; **验收:** RP-A04, RP-A07, RP-A10.
- **允许文件:** `src/trade_plan_monitor/backtest/plan_schedule.py`; `src/trade_plan_monitor/backtest/loop_input.py`; `tests/unit/test_monitor_loop_schedule.py`; `tests/unit/test_monitor_loop_input.py`.
- **结果:** 新增模式支持版本数组、规范顺序和生效日选择；拒绝日期/冲突/起点/大小违规，保持 v1 解码及同版本延续。
- **验证:** `P: tests/unit/test_monitor_loop_schedule.py tests/unit/test_monitor_loop_input.py`.

### RP-T03. 在同一连续会话中切换

- [x] 实现、验证并完成差异审阅。
- **依赖:** RP-T02; **验收:** RP-A05, RP-A06, RP-A09.
- **允许文件:** `src/trade_plan_monitor/backtest/loop_session.py`; `src/trade_plan_monitor/backtest/loop_runner.py`; `src/trade_plan_monitor/backtest/response_policy.py`; `src/trade_plan_monitor/backtest/loop_report.py`; `tests/integration/test_monitor_loop_plan_switch.py`（新增）.
- **结果:** 评估/执行前替换，保留账户/风险，关闭旧普通意图，记录生命周期事实和账户背景不兼容；证明 RP-A09 字面量账户跨边界保持。
- **验证:** `P: tests/integration/test_monitor_loop_plan_switch.py tests/integration/test_monitor_loop_account.py tests/integration/test_monitor_loop_cycle.py`.

### RP-T04. 持久化有序准备条目

- [x] 实现、验证并完成差异审阅。
- **依赖:** RP-T01; **验收:** RP-A01, RP-A03, RP-A10.
- **允许文件:** `src/trade_plan_monitor/backtest/preparation_models.py`; `src/trade_plan_monitor/backtest/preparation_store.py`; `tests/integration/test_plan_preparation_store.py`; `tests/unit/test_monitor_loop_input.py`.
- **结果:** 在既有文档表保存 v2 条目集合及依赖/修订绑定，执行上限/幂等和后续失效，保留旧记录/回执。
- **验证:** `P: tests/integration/test_plan_preparation_store.py tests/unit/test_monitor_loop_input.py`.

### RP-T05. 提取有来源绑定的后续变化

- [x] 实现、验证并完成差异审阅。
- **依赖:** RP-T04; **验收:** RP-A02, RP-A10.
- **允许文件:** `src/trade_plan_monitor/ai/loop_plan_extraction.py`; `src/trade_plan_monitor/ai/plan_update_extraction.py`（新增）; `src/trade_plan_monitor/web/ai_service.py`; `tests/unit/test_monitor_loop_extraction.py`.
- **结果:** 版本化首份/后续提取契约，仅提供已校验过去上下文和明确变化范围；保留供应商防护及普通在线提取，模型不得产生批准。
- **验证:** `P: tests/unit/test_monitor_loop_extraction.py tests/integration/test_ai_provider_contract.py`.

### RP-T06. 形成完整可审核候选

- [x] 实现、验证并完成差异审阅。
- **依赖:** RP-T05; **验收:** RP-A02, RP-A06.
- **允许文件:** `src/trade_plan_monitor/backtest/plan_updates.py`（新增）; `src/trade_plan_monitor/ai/update_review.py`（新增）; `tests/unit/test_plan_update_merge.py`（新增）; `tests/unit/test_plan_update_bindings.py`（新增）.
- **结果:** 确定性应用支持的变化，显示移除/保留规则及继承字段原始绑定；阻断作用域歧义、未解决前版和编造的账户变更。
- **验证:** `P: tests/unit/test_plan_update_merge.py tests/unit/test_plan_update_bindings.py`.

### RP-T07. 运行及恢复顺序提取

- [x] 实现、验证并完成差异审阅。
- **依赖:** RP-T06; **验收:** RP-A01, RP-A03, RP-A11.
- **允许文件:** `src/trade_plan_monitor/backtest/preparation_service.py`; `src/trade_plan_monitor/backtest/preparation_worker.py`; `src/trade_plan_monitor/backtest/preparation_store.py`; `tests/integration/test_plan_preparation_worker.py`; `tests/integration/test_plan_preparation_api.py`.
- **结果:** 一个操作串行处理条目并在实际结束前持续互斥；只重试受影响工作，以原文/前版/代次拒绝晚到结果并停止依赖提取。
- **验证:** `P: tests/integration/test_plan_preparation_worker.py tests/integration/test_plan_preparation_api.py`.


- **已授权范围:** 用户于 2026-10-11 批准 RP05-A01，将 `src/trade_plan_monitor/backtest/preparation_models.py` 补入范围，仅限取消不变量修正。

### RP-T08. 审核并冻结版本链

- [x] 实现、验证并完成差异审阅。
- **依赖:** RP-T07; **验收:** RP-A02, RP-A03, RP-A06.
- **允许文件:** `src/trade_plan_monitor/backtest/preparation_review.py`; `src/trade_plan_monitor/backtest/preparation_models.py`; `src/trade_plan_monitor/backtest/preparation_store.py`; `tests/integration/test_plan_preparation_review.py`.
- **结果:** 按精确修订冻结已接受完整快照、差异、日程及一份期初账户；校验本身不授权回放，保留不支持条款与旧冻结输入。
- **验证:** `P: tests/integration/test_plan_preparation_review.py`.

### RP-T09. 冻结全部适用数据需求

- [x] 实现、验证并完成差异审阅。
- **依赖:** RP-T03, RP-T08; **验收:** RP-A04, RP-A07, RP-A10.
- **允许文件:** `src/trade_plan_monitor/backtest/loop_dataset.py`; `src/trade_plan_monitor/backtest/loop_replay.py`; `tests/integration/test_monitor_loop_dataset.py`; `tests/unit/test_monitor_loop_cutoff.py`.
- **结果:** 冻结相关需求并集，只提供活动版本证据，展示后继缺口；保留预热、日历、截止及旧数据集字节。
- **验证:** `P: tests/integration/test_monitor_loop_dataset.py tests/unit/test_monitor_loop_cutoff.py`.

### RP-T10. 提交并回放一份冻结链

- [x] 实现、验证并完成差异审阅。
- **依赖:** RP-T09; **验收:** RP-A01, RP-A06, RP-A07, RP-A10.
- **允许文件:** `src/trade_plan_monitor/backtest/loop_input_store.py`; `src/trade_plan_monitor/backtest/composition.py`; `src/trade_plan_monitor/backtest/application.py`; `tests/integration/test_monitor_loop_input_store.py`; `tests/integration/test_monitor_loop_submission.py`.
- **结果:** 存储版本化不可变链包并提交一个有界引用/任务；重试保持运行 ID/截止，回放共用一个账户，不读取可变准备或调用 AI。
- **验证:** `P: tests/integration/test_monitor_loop_input_store.py tests/integration/test_monitor_loop_submission.py tests/integration/test_monitor_loop_worker.py`.

- **已授权范围（2026-10-11）:** RP05-A02 仅补入 `src/trade_plan_monitor/backtest/results.py`，修改集合登记/重读所需的两处初始快照读取。

### RP-T11. 发布连续因果结果

- [x] 实现、验证并完成差异审阅。
- **依赖:** RP-T10; **验收:** RP-A07, RP-A08, RP-A10.
- **允许文件:** `src/trade_plan_monitor/backtest/loop_report.py`; `src/trade_plan_monitor/backtest/loop_publication.py`; `src/trade_plan_monitor/backtest/results.py`; `src/trade_plan_monitor/backtest/loop_input_store.py`; `tests/integration/test_monitor_loop_publication.py`.
- **结果:** 发布一份包含版本的连续估值/因果事件报告，保持原子完成、上限、旧读取器和最新 30 次保留。
- **验证:** `P: tests/unit/test_monitor_loop_report.py tests/integration/test_monitor_loop_publication.py tests/integration/test_monitor_loop_retention.py`.

### RP-T12. 提供有界准备操作

- [x] 实现、验证并完成差异审阅。
- **依赖:** RP-T08, RP-T11; **验收:** RP-A01, RP-A03, RP-A11.
- **允许文件:** `src/trade_plan_monitor/web/preparation_schemas.py`; `src/trade_plan_monitor/web/routers/backtest_preparations.py`; `src/trade_plan_monitor/backtest/preparation_service.py`; `tests/integration/test_plan_preparation_api.py`; `tests/integration/test_plan_preparation_contract.py`.
- **结果:** 仅扩展 RP04 资源/分支，支持条目录入、分页、修正、重试和链审核；验证 4 MiB HTTP/总量上限、修订、互斥和 v1 兼容。
- **验证:** `P: tests/integration/test_plan_preparation_api.py tests/integration/test_plan_preparation_contract.py`.

### RP-T13. 提供一个运行及版本结果

- [x] 实现、验证并完成差异审阅。
- **依赖:** RP-T12; **验收:** RP-A01, RP-A08, RP-A10.
- **允许文件:** `src/trade_plan_monitor/web/backtest_schemas.py`; `src/trade_plan_monitor/web/routers/backtest_runs.py`; `src/trade_plan_monitor/backtest/composition.py`; `tests/integration/test_monitor_loop_result_api.py`; `tests/integration/test_monitor_loop_contract.py`.
- **结果:** 接受一次已审核链提交，返回有界版本/日历/事件投影；保留旧响应分支、错误、历史及不新增导出的边界。
- **验证:** `P: tests/integration/test_monitor_loop_result_api.py tests/integration/test_monitor_loop_contract.py`.

### RP-T14. 生成并核对确切契约差异

- [x] 实现、验证并完成差异审阅。
- **依赖:** RP-T13; **验收:** RP-A10, RP-A12.
- **允许文件:** `openapi.json`; `openapi.runtime-status.json`; `web/src/api/generated.ts`; `web/src/api/generated-runtime-status.ts`; `scripts/generate_frontend_types.py`; `tests/integration/test_openapi_snapshot.py`; `docs/specifications/monitoring/SPEC-unified-plan.md`; `docs/specifications/monitoring/SPEC-unified-plan.zh-CN.md`.
- **结果:** 生成两套契约，仅核对约定新分支/条目读取路径并验证旧分支；生成器仅在这些结构必需时修改。具体差异审阅后才按既有流程记录契约批准，区分审阅证据与用户授权，不手工改生成类型或静默批准摘要。批准文档对与机械产物单独计算。
- **验证:** `G; P: tests/integration/test_openapi_snapshot.py tests/integration/test_plan_preparation_contract.py tests/integration/test_monitor_loop_contract.py`.

### RP-T15. 连接准备控制器与传输

- [x] 实现、验证并完成差异审阅。
- **依赖:** RP-T14; **验收:** RP-A01, RP-A03.
- **允许文件:** `web/src/api/preparations.ts`; `web/src/api/preparationReview.ts`; `web/src/composables/usePlanPreparation.ts`; `web/tests/unit/PlanPreparation.spec.ts`.
- **结果:** 保持一个准备控制器，接收有序条目投影并使用稳定变更键；保留未保存内容、修订防护、轮询清理及结束/未知状态控制。
- **验证:** `V: web/tests/unit/PlanPreparation.spec.ts`.

### RP-T16. 展示整批录入与逐日审核

- [x] 实现、验证并完成差异审阅。
- **依赖:** RP-T15; **验收:** RP-A01, RP-A02, RP-A04.
- **允许文件:** `web/src/components/backtests/PlanPreparationSourceForm.vue`; `web/src/components/backtests/PlanPreparationProgress.vue`; `web/src/components/backtests/PlanPreparationReview.vue`; `web/src/views/BacktestNewView.vue`; `web/tests/unit/PlanPreparationReview.spec.ts`.
- **结果:** 一次录入动作展示明确原文分段、逐项进度/差异、逐日适用情况、期初账户及未解决项，再审核整链；沿用既有布局规范。
- **验证:** `V: web/tests/unit/PlanPreparationReview.spec.ts web/tests/unit/BacktestNewView.spec.ts`.

### RP-T17. 从已审核集合提交一次

- [x] 实现、验证并完成差异审阅。
- **依赖:** RP-T16; **验收:** RP-A01, RP-A07, RP-A11.
- **允许文件:** `web/src/api/backtests.ts`; `web/src/composables/useBacktestRunForm.ts`; `web/src/components/backtests/BacktestRunForm.vue`; `web/tests/unit/MonitorLoopRunForm.spec.ts`.
- **结果:** 绑定一份已审核链清单及数据集/响应/结束设置，只提供一次提交；不逐项循环提交回测，重试复用同一已接受运行。
- **验证:** `V: web/tests/unit/MonitorLoopRunForm.spec.ts`.

### RP-T18. 展示连续结果

- [x] 实现、验证并完成差异审阅。
- **依赖:** RP-T17; **验收:** RP-A08, RP-A10.
- **允许文件:** `web/src/components/backtests/MonitorLoopTimeline.vue`; `web/src/components/backtests/MonitorLoopSummary.vue`; `web/src/views/BacktestRunDetailView.vue`; `web/tests/unit/MonitorLoopResults.spec.ts`.
- **结果:** 在既有报告展示版本切换、账户背景/旧意图说明及一条连续曲线，保留旧结果显示。
- **验证:** `V: web/tests/unit/MonitorLoopResults.spec.ts web/tests/unit/BacktestRunDetailView.spec.ts`.

### RP-T19. 验证原始业务全流程

- [x] 实现、验证并完成差异审阅。
- **依赖:** RP-T18; **验收:** RP-A01–RP-A11.
- **允许文件:** `tests/integration/test_monitor_loop_plan_switch.py`; `tests/integration/test_monitor_loop_parity.py`; `tests/integration/test_monitor_loop_faults.py`; `tests/integration/test_monitor_loop_worker.py`; `web/tests/e2e/monitor-loop-backtest.spec.ts`.
- **结果:** 以独立四版本夹具、未来输入扰动、故障及真实浏览器覆盖 RP-A01–RP-A11，保留原平台阈值，如实记录真实原文仍存在的阻断。
- **验证:** `P: tests/integration/test_monitor_loop_plan_switch.py tests/integration/test_monitor_loop_parity.py tests/integration/test_monitor_loop_faults.py tests/integration/test_monitor_loop_worker.py; E; F`.

### RP-T20. 核对证据与操作指导

- [x] 实现、验证并完成差异审阅。
- **依赖:** RP-T19; **验收:** RP-A12.
- **允许文件:** `docs/operations/monitor-loop-backtest.md`; `docs/operations/monitor-loop-backtest.zh-CN.md`; `docs/verification/monitor-loop-backtest.md`; `docs/verification/monitor-loop-backtest.zh-CN.md`; `docs/specifications/monitoring/SPEC-unified-plan.md`; `docs/specifications/monitoring/SPEC-unified-plan.zh-CN.md`.
- **结果:** 记录一次录入/一次运行及确切证据/限制，通过既有具体契约审阅流程核对原 ML 门槛与双语/API；不编造批准或完成，文档可按成对文件拆分。
- **验证:** `D; G; inspect original ML-A07/ML-A11/ML-A13/ML-A16–ML-A18 evidence`.

## RP-CHECKPOINTS. 必需检查点

| ID | 完成至 | 门槛 |
|---|---|---|
| RP-C01 | RP-T03 | 已审阅基准及实际离线日程/切换/账户连续性，符合 RP-A09 字面量结果。 |
| RP-C02 | RP-T06 | 耐久、带来源绑定的提取/合并，明确未解决情形。 |
| RP-C03 | RP-T08 | 顺序恢复及完整链冻结，无第二个准入操作。 |
| RP-C04 | RP-T11 | 冻结数据/输入经一个工作线程形成原子连续报告，旧模式兼容。 |
| RP-C05 | RP-T14 | 实际 API 和两套生成契约符合受限设计，生成不等于批准。 |
| RP-C06 | RP-T17 | 整批准备/日历/审核最终只产生一个运行。 |
| RP-C07 | RP-T20 | 已通过：RP-V20。原始业务验收、浏览器/故障/兼容证据及双语指导全部核对。 |

## RP-CHECKS. 验证命令

命令从 `trade-plan-monitor/` 执行。上文标明新增的文件为计划产物，不表示已经执行。单项测试通过不能代替原始业务门槛。

- **P:** `.venv/Scripts/python.exe -m pytest <listed paths> -q -m "not live"`。
- **V:** `npm --prefix web run test -- --run <listed paths with the leading web/ removed>`，然后执行 `npm --prefix web run type-check`。
- **G:** `.venv/Scripts/python.exe scripts/generate_frontend_types.py --check`，按 RP04 审阅两套生成 OpenAPI/类型差异；既有批准快照失败须具体审阅，不能静默修改摘要。
- **E:** `npm --prefix web run test:e2e -- tests/e2e/monitor-loop-backtest.spec.ts`，使用既有虚拟供应商浏览器夹具。
- **F:** 受影响的既有共用运行时/记账、单任务/恢复、冻结回放/导出兼容测试；`.venv/Scripts/python.exe -m ruff check src tests scripts`；`npm --prefix web run test -- --run`；`npm --prefix web run type-check`；`npm --prefix web run build`；RP07 要求时执行原负载实验。记录确切选取的测试路径及结果，不声明未执行的检查。
- **D:** `git diff --check`，双语 ID/上限/路径/命令/验收一致性及相对链接检查，并按 RP05 核对最终范围。

编写本方案没有执行任何实现任务/测试。此前五项聚焦检查仅证明固定版本限制，不能作为修复验收。

## RP-TASK-HISTORY. 已被替代的交付记录

下文原任务清单原样保留。其中 37 项完成、ML-T06/ML-T09 取消及此前完成声明描述的是较窄的固定版本实现，不能据此排除本修复的原始要求，也不能计为修复完成。

<!-- prior-delivery-record -->

# 当前任务清单：监控闭环回测

> 已授权实施，更新于 2026-10-09。实施方案：[plan.zh-CN.md](plan.zh-CN.md)；英文权威清单：[todo.md](todo.md)。已实施并验证：ML-T01, ML-T02, ML-T03, ML-T04, ML-T05, ML-T07, ML-T08, ML-T10, ML-T11, ML-T12, ML-T13, ML-T14, ML-T15, ML-T16, ML-T17, ML-T18, ML-T19, ML-T20, ML-T21, ML-T22, ML-T23, ML-T24, ML-T25, ML-T26, ML-T27, ML-T28, ML-T29, ML-T30, ML-T31, ML-T32, ML-T33, ML-T34, ML-T35, ML-T39, ML-T36, ML-T37, ML-T38. 证据：[验证记录](../docs/verification/monitor-loop-backtest.zh-CN.md)。其后保留此前已完成的历史清单。
> 2026-10-07 范围纠正；2026-10-09 进度：ML-T06/ML-T09 已取消；完成 37 项、待完成活动任务 0 项，37 项活动 / 保留 39 个 ID，13 个检查点。ML-A07 不作门槛，每次运行固定一份计划，最多一个未完成任务，证据 MV17–MV46。

所有命令从 `trade-plan-monitor/` 执行；标出的新文件是预期产物。验证命令在对应实现后执行，本次编写文档不代表已运行。每项约五个主要文件以内，超出时先拆分。生成契约/批准摘要分别处理，不能为通过检查静默批准 API。

完整交付缺口按 [MV10](../docs/verification/monitor-loop-backtest.zh-CN.md#mv10-完整验收缺口清单) 分组。仅启动解耦验收见 [MV11](../docs/verification/monitor-loop-backtest.zh-CN.md#mv11-仅启动解耦验收)，不得把待完成业务/资源改造作为其前置条件。两者均引用既有范围，不新增要求。已取消保护项不能重新成为隐含前置条件。

## ML-T01. 定义冻结闭环输入与时间边界

- [x] 完成实现和本项验证.
- **依赖:** `ML-T30`
- **验收:** 严格版本化输入接受恰好一份计划/原文，区分原文/激活/结束时间、成本/市值和零/未知现金。构造/复制/解码拒绝第二条目；保留跨日激活、有效性及确定的结束解析，旧字节不变。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/unit/test_monitor_loop_input.py tests/unit/test_monitor_loop_schedule.py -q -m "not live"`
- **主要文件:** `src/trade_plan_monitor/backtest/loop_input.py`, `src/trade_plan_monitor/backtest/plan_schedule.py`, `tests/unit/test_monitor_loop_input.py`, `tests/unit/test_monitor_loop_schedule.py`
- **范围:** M (4 个主要文件，含测试); **追溯:** ML-A04, ML-A09, ML-A11, ML-A12, ML-A15.
- **进展:** 已实现独立 `monitor-loop-input-v1` / `backtest-run-v5` 契约、精确期初成本、独立市值、未知/零现金、已审核证据及确定边界/日历。2026-10-07 范围纠正将原文/条目数量限为一，移除后继选择。一份激活在有效时跨日延续；仅编写日期输入保持明确。其他批次/安全整数/求值/供应商防护不变。原始证据 MV14，当前范围回归 MV17。

## ML-T02. 提取共用模拟参与者

- [x] 完成实现和本项验证.
- **依赖:** `ML-T01`
- **验收:** 将现有授权/数量/持仓转换封装为应用参与者，由调用方控制事务；在线命令和旧回放的回执、错误与行为保持一致。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/integration/test_simulation_participant.py tests/integration/test_unified_simulation_transactions.py tests/integration/test_unified_replay.py -q -m "not live"`
- **主要文件:** `src/trade_plan_monitor/state/simulation.py`, `src/trade_plan_monitor/web/daily_service.py`, `src/trade_plan_monitor/backtest/research_session.py`, `tests/integration/test_simulation_participant.py`
- **范围:** M (4 个主要文件，含测试); **追溯:** ML-A05, ML-A08, ML-A09.
- **进展:** `state/simulation.py` 承载类型化命令/回执，以及既有授权、完整数量、持仓、信号与风险转换。调用方控制提交/回滚；Web 将领域拒绝映射到既有错误信封，旧研究模拟不再调用私有 HTTP 辅助函数。独立回滚/修订/不导入 Web 测试及在线/旧回放回归通过。本项尚未实现研究资金提交或提醒记录。已执行证据：MV14。

## ML-T03. 在私有闭环会话记录提醒

- [x] 完成实现和本项验证.
- **依赖:** `ML-T01`, `ML-T02`
- **验收:** 使用共用监控/发送资格、隔离仓储和确定时钟/身份；记录有效提醒，拒绝陈旧证据。纯技术提醒不授权执行，不创建真实发送出口。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/integration/test_monitor_loop_reminders.py tests/integration/test_unified_runtime.py -q -m "not live"`
- **主要文件:** `src/trade_plan_monitor/backtest/loop_session.py`, `src/trade_plan_monitor/backtest/reminder_capture.py`, `src/trade_plan_monitor/runtime/daily_service.py`, `src/trade_plan_monitor/state/daily_accounting.py`, `src/trade_plan_monitor/state/daily_state_models.py`, `tests/integration/test_monitor_loop_reminders.py`
- **范围:** M (6 个主要文件，含测试); **追溯:** ML-A02, ML-A03, ML-A06, ML-A08.
- **实施薄片:** ML-T03.1 覆盖期初批次状态模型、账户计算及测试（3 个文件）；ML-T03.2 覆盖私有会话/记录器、运行时 ID/资格注入与同一测试文件（4 个文件）。私有批次保留未知买入日期及可卖量，不包含生产迁移或传输合同变更。
- **进展:** 新建私有 SQLite 状态使用共用监控和发送资格、冻结审阅/激活记录、虚拟时钟及因果提醒 ID。有界分页记录具备事务性和幂等性；陈旧报价/分钟/事实/持仓/审阅/激活证据均被抑制。纯提醒不携带交易授权。普通发送路径现拒绝已修订的来源分钟，与纯提醒既有校验一致。私有循环不加载发送出口、供应商、网络或 Web 参与者。已执行证据：MV15。

### ML-C01. 检查点

- [x] 共用监控参与者保持在线行为。
- [x] 记录实际证据；失败不降低门槛，先修复再继续依赖工作。

## ML-T04. 原子提交账户与库存

- [x] 完成实现和本项验证.
- **依赖:** `ML-T02`, `ML-T03`
- **验收:** 精确计算费用/滑点，先检查完整数量现金，再以同事务写资金、批次、信号消费和回执。保留期初成本 401050 分；失败/重复提交不得产生部分或重复影响。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/unit/test_monitor_loop_costs.py tests/integration/test_monitor_loop_account.py -q -m "not live"`
- **主要文件:** `src/trade_plan_monitor/backtest/loop_account.py`, `src/trade_plan_monitor/backtest/loop_session.py`, `tests/unit/test_monitor_loop_costs.py`, `tests/integration/test_monitor_loop_account.py`
- **范围:** M (4 个主要文件，含测试); **追溯:** ML-A05, ML-A09, ML-A12, ML-A13.
- **进展:** 精确整分结算使用每股绝对滑点及既有费用向上取整。私有资金/批次成本、共用持仓/信号/风险转换和两类回执位于同一调用方控制的事务。资金检查包含全部费用；未知或不足的资金不会提交部分数量。期初成本保持 401050 分，卖出成本跟随实际扣减批次并把尾差留在剩余批次，未知成本保持未知盈亏。重复请求键校验命令/费用绑定；前后阶段故障、陈旧修订及已修订来源分钟均无法提交。已执行证据：MV16。ML-T05 已实现响应时序/自动循环，证据 MV19。

## ML-T05. 运行单计划提醒响应闭环

- [x] 完成实现和本项验证。
- **依赖:** `ML-T01`, `ML-T03`, `ML-T04`
- **验收:** 已审核夹具无需交易脚本即可发现买卖时点；执行后续合格区间、风险优先级、单次消费及有限上限。观察/历史操作模式不添加未要求交易。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/integration/test_monitor_loop_cycle.py -q -m "not live"`
- **主要文件:** `src/trade_plan_monitor/backtest/loop_runner.py`, `src/trade_plan_monitor/backtest/response_policy.py`, `src/trade_plan_monitor/backtest/loop_session.py`, `tests/integration/test_monitor_loop_cycle.py`
- **范围:** M (4 个主要文件，含测试); **追溯:** ML-A01, ML-A02, ML-A03, ML-A04, ML-A06.
- **进展:** 私有帧绑定当前分钟成交证据，合格捕获提醒产生有界意图，下一完整分钟区间遵守响应延迟，共享状态控制风险/冲突及完整数量，每次成交刷新监控。计划到期关闭普通权限并保留风险维护。观察/已记录模式不自动生成交易。ML-T05/ML-C02 通过 MV19；已记录动作导入、冻结数据集读取、工作线程/API/UI/报告集成仍为独立待完成任务。

## ML-T06. 已取消：按日计划切换

- [ ] 用户于 2026-10-07 取消；排除实施和完成门槛，不标记完成。
- **依赖:** 无
- **验收:** 不属单计划版本，保留 ID 供追溯。
- **验证:** 无；取消是范围决定，不是测试通过。
- **主要文件:** 无；不再计划原切换/继承产物。
- **范围:** 已取消；**追溯:** ML-A07。

### ML-C02. 检查点

- [x] 已审核夹具运行完整单计划闭环及原子账户；ML-T06 已取消。
- [x] 在 MV19 记录实际证据；失败不降低门槛，先修复再继续依赖工作。

## ML-T07. 持久化单计划准备及修订状态

- [x] 完成实现和本项验证.
- **依赖:** `ML-T01`
- **验收:** 创建独立标记准备库，恰好一份原文、有界尝试、候选/审核修订及幂等；拒绝跨领域路径。持久化重启状态，校验与批准分开。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/integration/test_plan_preparation_store.py -q -m "not live"`
- **主要文件:** `src/trade_plan_monitor/backtest/preparation_models.py`, `src/trade_plan_monitor/backtest/preparation_store.py`, `tests/integration/test_plan_preparation_store.py`
- **范围:** M (3 个主要文件，含测试); **追溯:** ML-A16, ML-A18.
- **证据:** MV20：53 项准备库案例在 92 项相关集成回归中通过。仅完成私有持久化；MV21 完成 ML-T08 提取及 ML-C03。ML-T10/ML-T11/ML-T12 分别保留工作线程排空/全局准入、语义审核/冻结及 API 集成。

## ML-T08. 提取一份完整计划及期初账户

- [x] 完成实现和本项验证.
- **依赖:** `ML-T07`
- **验收:** 版本化完整计划/期初账户输出，复用供应商/解析防护并保留原文范围。单份原文不含前版上下文/更新操作，缺失事实/不支持语义保持待解决。保留普通提取回归。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/unit/test_monitor_loop_extraction.py tests/unit/test_current_plan_extraction_security.py tests/unit/test_ai_plan_extraction_v4.py -q -m "not live"`
- **主要文件:** `src/trade_plan_monitor/ai/loop_plan_extraction.py`, `src/trade_plan_monitor/ai/extraction.py`, `tests/unit/test_monitor_loop_extraction.py`, `tests/fixtures/ai/monitor-loop-extraction-cases.json`
- **范围:** M (4 个主要文件，含测试); **追溯:** ML-A12, ML-A14, ML-A16, ML-A17.
- **证据:** MV21：70 项新增提取案例，93 项本项门禁及完整相关回归通过。一份版本化 Schema 5 候选保留精确期初事实/原文范围及未知输入，拒绝目标/假想/伪造事实，可通过 ML-T07 存储往返恢复。未增加工作线程、公开入口或批准。

## ML-T09. 已取消：后继继承与合并

- [ ] 用户于 2026-10-07 取消；排除实施和完成门槛，不标记完成。
- **依赖:** 无
- **验收:** 不属单计划版本，保留 ID 供追溯。
- **验证:** 无；取消是范围决定，不是测试通过。
- **主要文件:** 无；不再计划原切换/继承产物。
- **范围:** 已取消；**追溯:** ML-A16, ML-A17。

### ML-C03. 检查点

- [x] 单原文持久化、完整提取及原始证据绑定通过；ML-T09 已取消。
- [x] 记录实际证据；失败不降低门槛，先修复再继续依赖工作。MV20/MV21 记录私有持久化/提取门禁；ML-T10 通过 MV22，ML-T11 通过 MV23，ML-T12/ML-C04 通过 MV24，ML-T13 通过 MV25，ML-T14 通过 MV26，下一项为 ML-T15。

## ML-T10. 安全恢复单原文提取

- [x] 完成实现和本项验证.
- **依赖:** `ML-T07`, `ML-T08`, `ML-T34`
- **验收:** 以代次/原文/修订防护认领一份原文，在调用外持久化进度。复用既有防护及有界可重试尝试，编辑/取消/重启拒绝晚到完成。使用自有回测线程。未知付费结果需明确恢复，不新增全局 AI 预算作为隔离门槛。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/integration/test_plan_preparation_worker.py -q -m "not live"`
- **主要文件:** `src/trade_plan_monitor/backtest/preparation_models.py`, `src/trade_plan_monitor/backtest/preparation_store.py`, `src/trade_plan_monitor/backtest/jobs/repository.py`, `src/trade_plan_monitor/backtest/preparation_service.py`, `src/trade_plan_monitor/backtest/preparation_worker.py`, `src/trade_plan_monitor/web/ai_service.py`, `tests/integration/test_plan_preparation_worker.py`
- **范围:** 拆成两个 M 切片，每个 4 个主要文件（含共用测试共 7 个不同文件）；**追溯:** ML-A16, ML-A18。先持久化工作线程归属/进度并读取既有准入预留以恢复，再接入自有调用和配置 AI。不新增任务类型、队列、数据库或公开路由。
- **证据:** MV22：29 项工作线程检查及 3000 项最终回归通过。自有调用在实际排空前保留既有全局准入；未知付费结果要求明确确认旧工作已结束。读取/旧回执重放不发起调用，已知重试仍限制在三次持久化尝试内。语义审核/冻结及公开准备集成在 MV23/MV24 通过 ML-T11/ML-T12。

## ML-T11. 审核并冻结一份完整准备计划

- [x] 完成实现和本项验证.
- **依赖:** `ML-T08`, `ML-T10`
- **验收:** 明确审核绑定精确原文/内容/账户/证据修订，冻结一份不可变清单。修正原文使其候选/审核失效，已提交运行保持冻结。校验不能产生批准或激活生产计划。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/integration/test_plan_preparation_review.py -q -m "not live"`
- **主要文件:** `src/trade_plan_monitor/backtest/preparation_review.py`, `src/trade_plan_monitor/backtest/preparation_service.py`, `src/trade_plan_monitor/backtest/preparation_store.py`, `tests/integration/test_plan_preparation_review.py`
- **范围:** M (4 个主要文件，含测试); **追溯:** ML-A17, ML-A18.
- **证据:** MV23：51 项审核检查通过。已验证精确修订/原文/计划/账户/证据绑定、清单与声明原子写入、原始收据重放及实际准入保留。期初未知事实继续明确保留，伪造 AI/旧审核标记及未来期初行情不能产生权限。公开准备集成及 ML-C04 在 MV24 通过。

## ML-T12. 接通准备应用接口

- [x] 完成实现和本项验证.
- **依赖:** `ML-T10`, `ML-T11`, `ML-T33`
- **验收:** 将恰好单原文的创建/读取/编辑/提取/取消/审核接入按需能力归属及已取得资源关闭。HTTP 测试证明拒绝第二原文、修订、幂等、有界投影和假 AI 进度，不变更在线计划。守住就绪门槛，准备库失败仅降级回测。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/integration/test_plan_preparation_api.py -q -m "not live"`
- **主要文件:** `src/trade_plan_monitor/web/preparation_schemas.py`, `src/trade_plan_monitor/web/routers/backtest_preparations.py`, `src/trade_plan_monitor/web/app.py`, `src/trade_plan_monitor/backtest/composition.py`, `src/trade_plan_monitor/backtest/preparation_service.py`, `src/trade_plan_monitor/backtest/preparation_store.py`, `tests/integration/test_plan_preparation_api.py`
- **范围:** 两个 M 切片，每个 4 个主要文件（含共用测试共 7 个不同文件）；**追溯:** ML-A10, ML-A16, ML-A18。先补齐创建准入/收据及能力归属，再挂载有界 HTTP 命令。模式发布暂存至 ML-T13，保留已批准契约/摘要。
- **证据:** MV24：53 项任务检查通过，包括真实本地 HTTP 配假 AI 的取消/编辑/提取/审核/重启流程。非法请求不取得资源；准备库按需打开，失败会缓存，读取不激活任务协调器，旧回执在其他工作进行时仍可重放，全局准入持续到实际排空。未知结果恢复不重新提交，旧标记/原始载荷不能产生冻结权限。ML-T13 通过 MV25，ML-T14 通过 MV26，下一项为 ML-T15。

### ML-C04. 检查点

- [x] 真实 HTTP 配虚拟 AI 跑通重启/取消/编辑/审核。
- [x] 在 MV24 记录实际证据；失败不降低门槛，先修复再继续依赖工作。

## ML-T13. 生成准备传输契约

- [x] 完成实现和本项验证.
- **依赖:** `ML-T12`
- **验收:** 从挂载生产路由生成契约，测试新增区分载荷与错误结构。保留未受影响路由/类型，将 API 变化留给 ML-T29 审阅，不提前填批准摘要。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/integration/test_plan_preparation_contract.py -q -m "not live"`; `.venv/Scripts/python.exe scripts/generate_frontend_types.py --check`
- **主要文件:** `src/trade_plan_monitor/web/preparation_schemas.py`, `src/trade_plan_monitor/web/routers/backtest_preparations.py`, `scripts/generate_frontend_types.py`, `openapi.json`, `openapi.runtime-status.json`, `web/src/api/generated.ts`, `web/src/api/generated-runtime-status.ts`, `tests/integration/test_plan_preparation_contract.py`
- **范围:** 三个切片（2 / 2 / 6 个主要文件，含共用测试共 8 个不同文件）；**追溯:** ML-A10, ML-A16。先收窄候选分支及公开修订边界，不改变成功响应值；再发布已挂载路由及实际成功/错误状态；最后规范化新出现的输入/输出模式名称，保留旧响应名称，再生成两种 profile 并验证既有路由/类型不变。发布及生成产物切片在漂移检查通过后共同提交。旧批准摘要/路径门禁保持不动，留待 ML-T29，完整记录实际结果而不抑制。
- **证据:** MV25：20 项准备契约用例通过；两种 profile 新增七项操作，全部旧路径/模式/类型保持一致。候选分支收窄及命令拒绝编译验证通过。最终回归 3509 项通过，恰有两项未改动批准门禁待 ML-T29；前端 807 项测试、类型检查和构建通过。ML-T14 通过 MV26，下一项为 ML-T15，ML-C05 仍需页面/审核 UI。

## ML-T14. 构建单原文上传及进度 UI

- [x] 完成实现和本项验证.
- **依赖:** `ML-T13`
- **验收:** 恰好接受一份原文，显示提取状态/错误并支持稳定重试/取消。空闲或终态且实际排空、隐藏页面及卸载停止轮询；未保存原文先保存才可提取。取消等待、UNKNOWN 及其他未结束工作继续阻止新操作；错误原文/服务错误保持可见可编辑。不含批次排序或多计划选择。
- **验证:** `npm --prefix web run test -- --run tests/unit/PlanPreparation.spec.ts`
- **主要文件:** `web/src/api/preparations.ts`, `web/src/composables/usePlanPreparation.ts`, `web/src/components/backtests/PlanPreparationSourceForm.vue`, `web/src/components/backtests/PlanPreparationProgress.vue`, `web/tests/unit/PlanPreparation.spec.ts`
- **范围:** 三个切片（2 / 2 / 4 个主要文件，含共用测试共 5 个不同文件）；**追溯:** ML-A10, ML-A16, ML-A18。先增加有界同源传输及稳定请求回执；再实现单份准备控制器，保留修订安全重试、实际排空/未知状态保护并停止轮询；最后实现受控单份文本/文件输入及进度组件，并补齐同一控制器的未保存原文/旧读取刷新保护；不同主要文件总数仍为 5。明确结束确认仅恢复 UNKNOWN 工作，不重新提交。页面及审核预览在 ML-T15 接入。复用现有设计变量，通过临时界面验证真实浏览器行为；不改后端、生成契约或批准门禁。
- **证据:** MV26：50 项针对性测试通过，全部前端 857 项 / 58 文件通过，类型检查及构建通过。真实隔离 Chrome 界面验证取消实际结束等待、同请求重试、明确 UNKNOWN 恢复、无效 UTF-8 原文保留及停止轮询；320 / 768 / 1024 / 1440 宽度无溢出、axe 违规或浏览器错误。相关后端检查 92 项通过；原有两项 API 批准门禁仍待 ML-T29。下一项为 ML-T15，ML-C05 仍待页面组合及审核 UI。

## ML-T15. 预览并审核一份准备计划

- [x] 完成实现和本项验证.
- **依赖:** `ML-T14`
- **验收:** 展示期初账户、完整规则、来源证据、历史起点/可用时间及未解决条款。仅精确已审核修订可继续，原文编辑明确使批准失效。不含规则差异、后继日历或后代。
- **验证:** `npm --prefix web run test -- --run tests/unit/PlanPreparationReview.spec.ts`
- **主要文件:** `web/src/api/preparations.ts`, `web/src/api/preparationReview.ts`, `web/src/components/backtests/PlanPreparationReview.vue`, `web/src/views/BacktestNewView.vue`, `web/src/composables/usePlanPreparation.ts`, `web/tests/unit/PlanPreparationReview.spec.ts`, `web/tests/unit/PlanPreparation.spec.ts`, `web/tests/fixtures/plan-preparation-review.json`
- **范围:** 四个切片（5 / 3 / 2 / 5 个主要文件，含共用测试共 8 个不同文件）； **追溯:** ML-A10, ML-A12, ML-A17, ML-A18. 第一个切片包含后端实际生成的候选/冻结样例，并为既有 API 测试替身补齐必需的审核命令。真实 HTTP 验证发现审核凭据使用独立的 `PreparationFrozenView`；第四个切片在最终验证前修正传输、控制器及测试替身，不改服务端契约。

- **实施边界:** 先补齐审核传输与只读预览所需的有界候选/来源/账户形状校验；再增加单份控制器的明确审核及可读完整预览；最后在既有创建页面按明确选择接入原文/进度/审核。未保存原文、未结束工作及不确定操作阻止审核与模式切换；确认随原文/候选/审核修订变化清除。缺失事实保持可见；必需时间/仓位归属缺失及未解决规则阻止冻结，可保留的未知账户事实须明确确认。不补造价格/时间/现金。只提交当前提取内容的明确审核；原文修正后重新提取，复杂语义仍由后端判定。新闭环运行提交留在 ML-T24；不改后端、生成契约或批准门禁。

- **证据:** MV27：27 项审核/页面测试及 96 项相关前端测试通过；全部前端 884 项 / 59 文件、类型检查、构建、124 项准备 API/审核/契约检查及两种生成 profile 通过。真实本地 HTTP 配假 AI 验证上传、提取、逐项确认、冻结与原文编辑失效；四种宽度无溢出、axe 违规或浏览器错误。ML-C05 完成，下一项为 ML-T16；API 批准仍待 ML-T29。

### ML-C05. 检查点

- [x] 上传、进度和审核 UI 使用生成契约。
- [x] 记录实际证据；失败不降低门槛，先修复再继续依赖工作。

## ML-T16. 冻结截至明确时点的证据

- [x] 完成实现和本项验证.
- **依赖:** `ML-T01`, `ML-T05`
- **验收:** 表示部分终端时段而不标为完整，校验所需已结束区间和该单份计划预热。明确当天/节假日/延迟数据，旧清单字节/就绪语义不变。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/integration/test_monitor_loop_dataset.py tests/unit/test_monitor_loop_cutoff.py tests/integration/test_backtest_compatibility.py -q -m "not live"`
- **主要文件:** `src/trade_plan_monitor/backtest/loop_dataset.py`, `src/trade_plan_monitor/backtest/dataset.py`, `src/trade_plan_monitor/backtest/market_store.py`, `tests/integration/test_monitor_loop_dataset.py`, `tests/unit/test_monitor_loop_cutoff.py`
- **范围:** M (5 个主要文件，含测试); **追溯:** ML-A04, ML-A09, ML-A11, ML-A15.
- **实施边界:** 增加独立版本的不可变选择和支持截止点的单日模型；不放松 `FrozenSymbolDay`、历史批次校验或旧目录/清单字节。在同一 SQLite 快照读取既有不可变日历/分钟/涨跌停/日线修订，排除未来可用证据，并保留已可用修正作为后续证据。根据单份已审核快照推导需求，明确缺失闭合区间及初始预热，不把末日部分时段标成完整日。打开冻结选择只读引用产物，不查询可变头部或服务商。ML-T17 随运行输入持久化/复制选择及所需产物；本项不新增数据库/表/迁移或真实采集。
- **证据:** MV28：30 项任务检查及 159 项相关回归通过，覆盖午休/收盘/节假日、缺失分钟/限价/官方收盘、逐分钟修订、完整五分钟预热、引用损坏、取消与旧清单/目录兼容。初始分钟预热不足保持可见，受影响规则等待足够完成区间；日线预热不足拒绝冻结。变异审阅识别少一条组成分钟的错误。ML-T16 完成，下一项为 ML-T17；本项不改变 HTTP 契约或批准。

## ML-T17. 在任务上限内保存冻结运行引用

- [x] 完成实现和本项验证.
- **依赖:** `ML-T01`, `ML-T07`, `ML-T11`, `ML-T16`
- **验收:** 完整已审核输入耐久保存，队列仅传 256 KiB 内已验证不可变引用。准入前复制所需产物，重试、输入缺失/损坏和准备清理不能静默改变运行。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/integration/test_monitor_loop_input_store.py tests/integration/test_backtest_jobs.py -q -m "not live"`
- **主要文件:** `src/trade_plan_monitor/backtest/loop_input_store.py`, `src/trade_plan_monitor/backtest/results.py`, `src/trade_plan_monitor/backtest/jobs/models.py`, `src/trade_plan_monitor/backtest/jobs/repository.py`, `tests/integration/test_monitor_loop_input_store.py`
- **范围:** M (5 个主要文件，含测试); **追溯:** ML-A09, ML-A18.
- **实施边界:** 在配置结果存储拥有的不可变内容寻址目录保存完整已审核原文/账户/计划、规范闭环输入及截止清单；复制每个已验证单日后，在既有结果输入表绑定引用。目录在明确持久化/读取前保持惰性，采用原子且不覆盖的发布，损坏文件明确拒绝。在不变的 256 KiB 上限内排入不含路径的引用；首次准入前，通过现有单任务事务验证。此处不新增数据库/表/迁移、服务商调用、留存政策或工作线程分派；ML-T19 消费引用，ML-T21 处理留存及依赖工件。
- **证据:** MV29：28 项任务检查和 199 项相关回归通过；完整审核输入与所需行情耐久复制，超过 256 KiB 的行情仅以小引用排入任务。源记录清理、重启、重复保存、缺失/损坏、原子发布故障、规范绑定及单任务准入均验证。两种生成契约保持一致，依赖校验变异被识别。ML-T17 完成，ML-T18 接入提交，ML-T19 接入工作线程，ML-T21 完成留存；API 批准仍待 ML-T29。

## ML-T18. 以一次确定的时间边界提交闭环运行

- [x] 完成实现和本项验证.
- **依赖:** `ML-T16`, `ML-T17`, `ML-T33`
- **验收:** 增量提交已审核准备身份和可选结束日期，在幂等预留下冻结输入/截止。跨午夜重复请求复用原结果，拒绝陈旧审核和无效区间。 通过回测服务和自有仓库执行器解析/冻结提交，保持独立存储归属。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/integration/test_monitor_loop_submission.py tests/integration/test_backtest_run_api.py -q -m "not live"`
- **主要文件:** `src/trade_plan_monitor/backtest/composition.py`, `src/trade_plan_monitor/web/backtest_schemas.py`, `src/trade_plan_monitor/web/routers/backtest_runs.py`, `src/trade_plan_monitor/backtest/jobs/repository.py`, `tests/integration/test_monitor_loop_submission.py`
- **范围:** M (5 个主要文件，含测试); **追溯:** ML-A09, ML-A10, ML-A15, ML-A18.
- **验证推动的修正:** 已提交公共请求标识下改变响应必须冲突。在既有预约事务返回已提交绑定前比较保存的意图哈希，保留过期绑定行为及全部准入规则。元数据复制与预约续期使用既有自有线程原语的两个惰性、有界职责，不增加队列或协调器。
- **实施边界:** 在既有 `POST /api/v1/backtest-runs` 增加封闭的 `PreparedBacktestRunCommand` 变体，保留旧 `BacktestRunCommand` 字节/字段。要求 `preparationId`、精确 `manifestHash`、类型化 `response`/`costs` 及可选 `endDate`；开始时间来自已审核原文的可用时间/生效日期。读取准备/数据前先声明不变公共意图，以预约时间解析提交。通过独立归属的准备服务读取审核，通过市场存储推导已有预热时段，并在回测元数据执行器冻结/复制。任何新查询前先重放原收据/引用。准备缺失对应 404，审核陈旧/行情缺失对应 409，时间/费率/范围无效对应 422，自有服务不可用对应 503。生成契约发布仍由 ML-T23 完成，工作线程消费仍由 ML-T19 完成，不调用服务商或新增准入机制。
- **证据:** MV30：75 项最终任务检查、261 项相关回归通过，1 项既有环境条件跳过；改变意图的变异测试预期失败并恢复原始字节。挂载 HTTP、原始截止/跨午夜重试、缺失行情、陈旧审核、精确费率、长复制续期、取消物理排空及单任务互斥均验证。ML-T18/ML-C06 完成，下一项 ML-T19；生成契约与批准分别仍由 ML-T23/ML-T29 完成。

### ML-C06. 检查点

- [x] 冻结截止输入和任务引用通过重试与陈旧审核检查。
- [x] 记录实际证据；失败不降低门槛，先修复再继续依赖工作。

## ML-T19. 通过后台工作者执行冻结闭环输入

- [x] 完成实现和本项验证.
- **依赖:** `ML-T05`, `ML-T17`, `ML-T18`, `ML-T20`, `ML-T21`, `ML-T34`
- **验收:** 按输入区分值分发，沿用租约/取消所有权，只读取冻结产物。不保留回测 CLI 入口、兼容适配器或命令专用协调器。 生命周期/准入门槛后在专用线程分派，保留单槽和原子发布语义。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/integration/test_monitor_loop_worker.py tests/integration/test_backtest_job_coordinator.py -q -m "not live"`
- **主要文件:** `src/trade_plan_monitor/backtest/application.py`, `src/trade_plan_monitor/backtest/loop_replay.py`, `src/trade_plan_monitor/backtest/jobs/operations.py`, `src/trade_plan_monitor/backtest/jobs/coordinator.py`, `tests/integration/test_monitor_loop_worker.py`
- **范围:** M (5 个主要文件，含测试); **追溯:** ML-A01, ML-A09, ML-A10.
- **实施边界:** 新增 `loop_replay.py` 直接从自有冻结副本生成按可用时间排序的市场/日历帧，在临时私有会话及流式审计文件中驱动既有 `LoopRunner`。预热不授予权限；缺少冻结复权证明时，日线技术条件保持明确未知，不伪造认证序列。扩展既有工作请求判别/分派，在同一受生命周期和授权约束的工作线程执行；完成后在该自有线程调用既有有界维护，每段间响应停止。既有 `runner.py` 兼容回放不改，不增加命令入口、队列或调度器。
- **证据:** MV33：最终任务/生产组合门禁 46 项通过、1 项既有环境跳过，相关回归 192 项通过。工作/维护同线程、明确授权、冻结副本独立执行、声明身份绑定、单槽、取消排空及精确回放验证；身份保护变异产生 1 项预期失败、恢复精确字节。ML-T19/ML-C07 完成，下一项 ML-T22。

## ML-T20. 投影因果事件与有效估值

- [x] 完成实现和本项验证.
- **依赖:** `ML-T04`, `ML-T05`
- **验收:** 区分评估/提醒/请求/成交/结果状态并保留因果关联。历史成本盈亏与区间收益分开，未知价格/现金、零分母不编造指标或清仓。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/unit/test_monitor_loop_report.py tests/integration/test_monitor_loop_valuation.py -q -m "not live"`
- **主要文件:** `src/trade_plan_monitor/backtest/loop_report.py`, `src/trade_plan_monitor/backtest/loop_runner.py`, `tests/unit/test_monitor_loop_report.py`, `tests/integration/test_monitor_loop_valuation.py`
- **范围:** M (4 个主要文件，含测试); **追溯:** ML-A01, ML-A03, ML-A09, ML-A12, ML-A13, ML-A15.
- **实施边界:** 为评估、捕获提醒、响应请求、执行、结果状态和估值定义独立的 `backtest-report-v4` 及类型化 `monitor-loop-event-v1` 信封。在 `LoopRunner` 通过可选报告写入者流式计算规范有序事件摘要，保留既有尝试回调和私有循环行为。初始市值权益只用明确有效的初始估值，绝不使用批次成本或稍后报价。分别保留成本损益、区间收益、已付费用和绝对滑点；未知持仓/现金/价格及零分母保留空指标。记录原始边界及实际证据/估值时间，不在结束时清仓。报告物化/留存和工作线程接入仍由 ML-T21/ML-T19 完成。
- **证据:** MV31：24 项报告专项检查及 137 项最终相关回归通过；零分母变异产生 1 项预期失败、恢复精确字节。完整因果链、风险/到期/观察、成本与市值差异、未知/零值、规范摘要、相同回放、写入故障及取消不产生完成报告均验证。ML-T20 完成，下一项 ML-T21，随后 ML-T19；不改变交付数量或验收标准。

## ML-T21. 原子发布与保留闭环结果

- [x] 完成实现和本项验证.
- **依赖:** `ML-T17`, `ML-T20`
- **验收:** 流式类型化事件，验证存储输入/报告哈希，仅发布完整运行。失败/取消/超限不留下已完成部分报告。总共保留最新 30 条已物化历史运行，按发布/保留时间降序、run_id 破同序。发布后既有有界维护删除最旧超额摘要/成交/详情，置顶不绕过上限。保护排队/运行引用、共享数据集/快照及保留冻结单计划输入。既有导出保持字节兼容，不新增清理调度器或资源预算框架。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/integration/test_monitor_loop_publication.py tests/integration/test_monitor_loop_retention.py tests/integration/test_backtest_publication.py -q -m "not live"`
- **主要文件:** `src/trade_plan_monitor/backtest/results.py`, `src/trade_plan_monitor/backtest/loop_publication.py`, `src/trade_plan_monitor/backtest/loop_input_store.py`, `src/trade_plan_monitor/backtest/loop_account.py`, `src/trade_plan_monitor/backtest/jobs/maintenance.py`, `tests/integration/test_monitor_loop_publication.py`, `tests/integration/test_monitor_loop_retention.py`, `tests/integration/test_backtest_results.py`
- **范围:** M，实施前拆为两个分段；**追溯:** ML-A09, ML-A10.
- **实施分段:** ML-T21.1 在 `results.py`、`loop_publication.py`、`loop_input_store.py`、`loop_account.py` 的共用纯期初状态构造及其发布测试完成类型化暂存/发布（5 个文件）。ML-T21.2 在 `results.py`、`loop_input_store.py`、`jobs/maintenance.py` 及其留存测试完成有界整次运行/文件留存（4 个文件）。工作线程调用仍由 ML-T19 完成。既有规范存储信封保持版本兼容，用明确的 `backtest-report-v4`/`monitor-loop-event-v1` 载荷标识新语义。大型报告头部以既有对象边界内的不可变结果文件保存，保留 32 KiB 行限制。既有决策工件族保存有序类型化审计，既有成交账本保存已提交收据；在既有令牌保护的发布前验证输入/报告绑定、逐条审计/成交及暂存修订。复用既有调用者预算的维护事务和归属标记，安全有界清理文件，不增加调度器、数据库或队列。
- **兼容性验证边界：** ML-T21.2 同步更新现有 `tests/integration/test_backtest_results.py` 中被最新 30 次总量策略替代的旧保留数量断言（合计 5 个主要文件）。保留年龄、分批预算、共享输入及导出回归断言，不降低检查要求。
- **证据:** MV32：22 项最终任务检查及 118 项相关回归通过；最近 30 次上限变异产生 1 项预期失败，恢复精确字节。任务令牌原子发布、部分/取消/损坏拒绝、逐条成交审计绑定、总量/时间/并列顺序、置顶不豁免、有界归属文件清理及未完成预留/任务保护已验证。下一项 ML-T19 接入后台消费及完成后的既有维护调用。

### ML-C07. 检查点

- [x] 工作者只发布完整且依赖保留正确的结果。
- [x] 记录实际证据；失败不降低门槛，先修复再继续依赖工作。

## ML-T22. 提供分页闭环结果，保留导出兼容

- [x] 完成实现和本项验证.
- **依赖:** `ML-T21`
- **验收:** 结果/详情以稳定分页/模式标识暴露类型化闭环事件、冻结计划来源及截止覆盖。保留旧摘要及支持模式 CSV/JSON 字节。不新增闭环导出格式/路由/UI/任务/互斥。重投影使用自有线程和有界分页，背压仅影响回测准入。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/integration/test_monitor_loop_result_api.py tests/integration/test_backtest_exports.py -q -m "not live"`
- **主要文件:** `src/trade_plan_monitor/backtest/results.py`, `src/trade_plan_monitor/backtest/composition.py`, `src/trade_plan_monitor/web/backtest_schemas.py`, `src/trade_plan_monitor/web/routers/backtest_runs.py`, `tests/integration/test_monitor_loop_result_api.py`
- **范围:** M (5 个主要文件，含测试); **追溯:** ML-A09, ML-A10, ML-A15.
- **实现边界：** 补齐既有结果行读取和既有运行响应联合类型，同时实现专属线程投影、有界结果类型及聚焦 HTTP 测试。保留既有路由、游标、导出格式和旧模式字节；不增加调度器、队列、锁或批准更新。
- **证据:** MV34：12 项闭环结果检查，最终任务/导出/生产组合门禁 44 项通过、1 项既有环境跳过，相关回归 189 项通过。分页、原生因果哈希、冻结来源、截止时间、未知/零值、详情过期、固定标记及线程背压验证；身份保护变异产生 1 项预期失败并恢复精确字节。旧导出兼容，闭环导出在响应流之前拒绝。下一项 ML-T23，批准保持待 ML-T29。

## ML-T23. 生成最终运行与结果契约

- [x] 完成实现和本项验证.
- **依赖:** `ML-T18`, `ML-T22`
- **验收:** 在真实运行/结果 API 变化后重新生成，校验新旧区分载荷、上限和安全整数。批准摘要留待 ML-T29 审阅，不消除基线批准失败断言。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/integration/test_monitor_loop_contract.py -q -m "not live"`; `.venv/Scripts/python.exe scripts/generate_frontend_types.py --check`
- **主要文件:** `openapi.json`, `openapi.runtime-status.json`, `web/src/api/generated.ts`, `web/src/api/generated-runtime-status.ts`, `tests/integration/test_monitor_loop_contract.py`, `scripts/generate_frontend_types.py`, `web/src/components/backtests/BacktestDetailTable.vue`, `web/src/components/backtests/BacktestFillTable.vue`, `web/src/components/backtests/BacktestRunTable.vue`, `web/tests/unit/backtestsApi.spec.ts`
- **范围:** M (10 个主要文件，分三片实施); **追溯:** ML-A09, ML-A10.
- **实施分片:** ML-T23.1 修正判别标签生成并增加聚焦契约测试（2 个文件）；ML-T23.2 生成既有两套配置（4 个文件）；ML-T23.3 使既有表格及 API 测试夹具准确处理新类型（4 个文件）。不增加完整闭环时间线、新路由/导出、生命周期或批准更新；ML-T25 负责完整结果体验。
- **证据:** MV35：两套真实运行/结果契约生成并保持最新。专项 11 项、相关契约 50 项、前端回归 114 项通过，前端类型检查通过。标签生成变异产生 1 项预期失败并恢复精确字节；2 项既有批准门禁独立验证仍未批准，未改摘要或路径许可。下一项 ML-T24，最终批准保持 ML-T29。

## ML-T24. 从既有运行表单提交一份准备计划

- [x] 完成实现和本项验证.
- **依赖:** `ML-T15`, `ML-T23`
- **验收:** 使用一份已审核快照及提取的期初账户，无需原始操作 JSON。结束在服务端默认解析。展示截止、缺失事实及不支持条款，接入既有任务/结果导航，不含多计划选择。
- **验证:** `npm --prefix web run test -- --run tests/unit/MonitorLoopRunForm.spec.ts`
- **主要文件:** `web/src/components/backtests/BacktestRunForm.vue`, `web/src/composables/useBacktestRunForm.ts`, `web/src/api/backtests.ts`, `web/src/views/BacktestNewView.vue`, `web/tests/unit/MonitorLoopRunForm.spec.ts`, `web/tests/unit/BacktestNewView.spec.ts`, `web/tests/unit/BacktestAccessibility.spec.ts`
- **范围:** M (7 个主要文件，分两片实施); **追溯:** ML-A10, ML-A12, ML-A14, ML-A15.
- **夹具兼容:** 类型检查要求既有无障碍表单夹具包含新增字段。仅补齐其值，保留全部既有无障碍断言。
- **实施分片:** ML-T24.1 扩展既有 API/组合函数及聚焦测试（3 个文件）；ML-T24.2 接入既有表单/页面并修正过时的未知结果替换断言（含共享测试共 4 个文件）。提交待确认时冻结原文/运行控件，保留精确重试身份。表单说明服务端结束时间解析；完成后的既有已验证结果边界提供精确截止时间，完整展示由 ML-T25 接入。提交时保留无关页面标题修改。
- **证据:** MV36：准备提交专项 11 项及相关前端回归共 195 项通过，类型检查通过。待确认结果改写请求的变异检查产生 1 项预期失败，精确字节已恢复。单份冻结计划/账户、服务端默认结束、原请求重试、准备互斥及既有导航已验证；无关页面标题修改保留。ML-C08 完成，下一项 ML-T25，最终批准仍为 ML-T29。

### ML-C08. 检查点

- [x] 结果 API 和运行创建兼容新旧契约，既有导出保持兼容，不新增开发。
- [x] 记录实际证据；失败不降低门槛，先修复再继续依赖工作。

## ML-T25. 在结果中解释计划与执行历史

- [x] 完成实现和本项验证.
- **依赖:** `ML-T22`, `ML-T23`
- **验收:** 将分页因果事件及冻结单计划来源接入结果页，区分持仓、阻断/未成交意图与成交。展示账户演进、有效指标及实际截止，无客户端交易逻辑或版本切换时间线。
- **验证:** `npm --prefix web run test -- --run tests/unit/MonitorLoopResults.spec.ts`
- **主要文件:** `web/src/components/backtests/MonitorLoopTimeline.vue`, `web/src/components/backtests/MonitorLoopSummary.vue`, `web/src/views/BacktestRunDetailView.vue`, `web/src/composables/useBacktestResults.ts`, `web/src/api/backtests.ts`, `web/src/api/monitorLoopValues.ts`, `web/src/components/backtests/BacktestResultActions.vue`, `web/tests/unit/MonitorLoopResults.spec.ts`, `web/tests/fixtures/monitor-loop-results.json`, `web/tests/unit/backtestsApi.spec.ts`
- **范围:** M (10 个主要文件，分三片实施); **追溯:** ML-A01, ML-A10, ML-A13, ML-A15.
- **夹具兼容:** 先收窄一处既有旧 API 断言，再读取旧类型独有的假设；保留该断言及全部旧行为检查。
- **实施分片:** ML-T25.1 用真实后端响应夹具验证既有原生 HTTP 类型（API/校验器/夹具/测试，4 个文件）；ML-T25.2 在既有页面接入只读汇总和时间线（组件/页面/测试，4 个文件）；ML-T25.3 扩展既有结果组合函数及固定操作，隐藏不支持的原生导出（含共享测试共 3 个文件）。保留无关页面标题修改。不增加路由、导出、重放、交易计算或计划切换支持。
- **证据:** MV37：原生结果专项 17 项、相关前端共 157 项通过，类型检查通过。真实 Chrome 验证 1440/390 像素、32 条因果事件及当前资源的 2 次请求，无运行错误或横向溢出。输入/来源绑定变异产生 1 项预期失败并恢复精确字节。实际 HTTP 夹具、分页、固定、过期与未知/零展示已验证；无关页面标题修改保留。下一项 ML-T26，最终批准仍为 ML-T29。

## ML-T26. 证明一致性、因果性与故障原子性

- [x] 完成实现和本项验证.
- **依赖:** `ML-T05`, `ML-T11`, `ML-T16`, `ML-T21`, `ML-T34`
- **验收:** 以独立预期输出对比在线参与者与闭环状态，修改未来证据并注入事务/工作者故障。做一次关键约束变异检查，虚拟 AI/供应商/出口计数证明隔离。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/integration/test_monitor_loop_parity.py tests/integration/test_monitor_loop_faults.py tests/integration/test_plan_preparation_worker.py -q -m "not live"`
- **主要文件:** `tests/integration/test_monitor_loop_parity.py`, `tests/integration/test_monitor_loop_faults.py`, `tests/fixtures/monitor-loop/scenarios.json`, `tests/integration/test_plan_preparation_worker.py`, `src/trade_plan_monitor/backtest/loop_report.py`, `web/tests/fixtures/monitor-loop-results.json`
- **范围:** M (6 个主要文件，分两片实施); **追溯:** ML-A01–ML-A24，排除已取消 ML-A07。
- **实施分片:** ML-T26.1 增加独立在线/预期值与未来证据检查，必要时在证明后最小修正因果事件身份（3 个文件）；ML-T26.2 覆盖事务/工作者/准备故障，并在身份修正后更新真实 HTTP 夹具（3 个文件）。完整事件流摘要和独立运行绑定仍须检出跨运行替换；不增加模式字段、调度器或执行策略。
- **证据:** MV38：89 项后端检查通过，包括独立在线 15 次评估、两笔成交的字面量预期值及账户/发布/工作线程/准备故障。因果身份变异按预期失败并恢复精确字节；实际 HTTP 夹具已刷新。下一项 ML-T35，最终批准仍为 ML-T29。


## ML-T27. 验证完整浏览器流程

- [x] 完成实现和本项验证.
- **依赖:** `ML-T24`, `ML-T25`, `ML-T26`, `ML-T36`
- **验收:** 真实挂载 API/组合配虚拟外部服务，贯通上传→重试/编辑→审核→运行→结果。证明夹具未预写未来交易，不只测假结果页，不访问真实用户库。 加入服务停止/未知取消/恢复导航，监控页面保持可用。
- **验证:** `npm --prefix web run test:e2e -- tests/e2e/monitor-loop-backtest.spec.ts`; `.venv/Scripts/python.exe -m pytest tests/integration/test_monitor_loop_production_composition.py -q -m "not live"`
- **主要文件:** `web/tests/e2e/monitor-loop-backtest.spec.ts`, `web/tests/fixtures/monitor-loop.json`, `tests/integration/test_monitor_loop_production_composition.py`, `web/src/router.ts`, `web/src/views/BacktestNewView.vue`, `src/trade_plan_monitor/web/preparation_schemas.py`, `web/tests/fixtures/plan-preparation-review.json`
- **范围:** M (7 个主要文件，含已验证的导航与冻结身份修正); **追溯:** ML-A10, ML-A16, ML-A18.

- **验证驱动修正:** 真实浏览器证明保存原文后 URL 未绑定准备记录，刷新/返回会丢失目标。仅补充已接受记录的 URL 身份及路由初始载入；共享页面标题修改保留。

冻结身份修正：浏览器证明 FROZEN 进度投影公开了存储候选摘要，而非运行提交要求的权威准备清单摘要。现有 candidateHash 改为由已验证冻结清单投影，保留提取/存储绑定并刷新类型夹具。不改变 API 字段/路径或 Schema。

### ML-C09. 检查点

- [x] 独立故障/一致性与完整浏览器流程通过。
- [x] 记录实际证据；失败不降低门槛，先修复再继续依赖工作。
- **证据:** MV42：2 条真实 Chrome 流程、75 项后端检查、96 项前端检查和类型检查通过。浏览器发现并验证了局部导航与权威冻结身份修正。移除冻结身份投影产生 1 个预期失败，已精确恢复。C09 通过；接续 ML-T37。


## ML-T28. 记录操作指南与实际验证证据

- [x] 完成实现和本项验证.
- **依赖:** `ML-T27`, `ML-T37`
- **验收:** 双语记录实际支持的 API/UI 行为及原文限制。执行方案相关最终检查并记录真实结果、未解决失败和证据范围，不宣称真实 AI/供应商认证。
- **验证:** `git diff --check`
- **主要文件:** `docs/operations/monitor-loop-backtest.md`, `docs/operations/monitor-loop-backtest.zh-CN.md`, `docs/verification/monitor-loop-backtest.md`, `docs/verification/monitor-loop-backtest.zh-CN.md`, `web/tests/e2e/backtests.spec.ts`
- **范围:** M (5 个主要文件，含操作证据及已验证的旧浏览器夹具修正); **追溯:** ML-A01–ML-A24，排除已取消 ML-A07。

最终检查修正：完整真实 Chrome 套件发现旧浏览器夹具未处理新增惰性服务状态读取，主动返回 500。仅补齐明确夹具契约，保留所有错误/请求/缩放/溢出断言及无关界面修改。
- **证据:** MV44：双语操作说明覆盖已实现单计划来源/审核/运行/结果、精确账户/截止语义、单个未完成任务、取消/未知恢复、导出兼容及实测负载边界。最终相关检查通过：58 项后端、935 项前端、类型检查、构建、34 项真实 Chrome 流程、Ruff 及两份生成接口。两项不变的精确接口审批门禁仍待 ML-T29，保留其真实失败。ML-T28 完成，接续 ML-T38。


## ML-T29. 对齐已审阅规格与API批准

- [x] 完成实现和本项验证.
- **依赖:** `ML-T23`, `ML-T28`, `ML-T38`, `ML-T39`
- **验收:** 结合双语契约审阅最终 API/行为差异，仅记录由此批准的快照身份和最终实现范围。保留旧批准历史，明确区分此前已知基线不一致。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/integration/test_openapi_snapshot.py -q -m "not live"`
- **主要文件:** `docs/specifications/backtesting/PROPOSAL-monitor-loop-backtest.md`, `docs/specifications/backtesting/PROPOSAL-monitor-loop-backtest.zh-CN.md`, `docs/specifications/monitoring/SPEC-unified-plan.md`, `docs/specifications/monitoring/SPEC-unified-plan.zh-CN.md`, `tests/integration/test_openapi_snapshot.py`
- **范围:** M (5 个主要文件，含审阅规范及精确批准路径白名单); **追溯:** ML-A09, ML-A10.

### ML-C10. 检查点

- [x] ML-A01–ML-A24 中活动证据（排除已取消 ML-A07）及双语审核契约完整。
- [x] 记录实际证据；失败不降低门槛，先修复再继续依赖工作。
- **证据:** MV46：最终审阅保留全部 52 条原路径，仅批准 10 条新增路径及已记录原生增量分支，并保留历史身份。两份已审阅快照/类型与已提交源码一致。精确白名单、双语批准、公共错误及生成 TypeScript 门禁通过：51 项集成与 18 项服务值检查。删除一条批准路径会失败，精确恢复字节后通过。C10 完成，全部 37 个活动任务及用户要求本轮 20 项完成。


## ML-T30. 冻结按需生命周期与能力契约

- [x] 完成实现和本项验证。
- **依赖:** 无
- **验收:** 定义 NOT_INITIALIZED/READ_READY 与执行就绪，无副作用启动/状态、single-flight 门槛、会话授权任务 ID 和物理排空。保留身份/原子发布，不后台预热、不直接填批准摘要。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/unit/test_backtest_service_lifecycle_contract.py -q -m "not live"`
- **主要文件:** `src/trade_plan_monitor/backtest/service_contract.py`, `src/trade_plan_monitor/backtest/service_config.py`, `tests/unit/test_backtest_service_lifecycle_contract.py`
- **范围:** M (3 个主要文件，含测试); **追溯:** ML-A19, ML-A22, ML-A24.

## ML-T31. 从应用启动移除回测准备

- [x] 完成实现和本项验证。
- **依赖:** `ML-T30`
- **验收:** 应用启动/关闭/状态/OpenAPI/监控导航不调用回测工厂/start/存储/密钥/执行器/供应商、不安排预热。回测专用无效配置不阻止健康监控/Web 启动。仅清理已取得资源，首次使用失败保持局部。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/integration/test_backtest_startup_isolation.py tests/integration/test_backtest_production_composition.py tests/integration/test_monitor_production_composition.py -q -m "not live"`
- **主要文件:** `src/trade_plan_monitor/web/lifespan.py`, `src/trade_plan_monitor/web/app.py`, `src/trade_plan_monitor/backtest/composition.py`, `tests/integration/test_backtest_startup_isolation.py`, `tests/integration/test_backtest_production_composition.py`
- **范围:** M (5 个主要文件，含测试); **追溯:** ML-A19, ML-A20.

## ML-T32. 按需一次初始化有界回测能力

- [x] 完成实现和本项验证。
- **依赖:** `ML-T31`
- **验收:** 受保护 single-flight 管理器处理并发首次使用、按需执行器、等待者取消及代次保护。拆分元数据 READ_READY 与执行 READY，读取/状态不激活协调器。真实返回初始化/不可用，物理排空前保留资源归属。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/integration/test_backtest_thread_ownership.py tests/integration/test_backtest_production_composition.py -q -m "not live"`
- **主要文件:** `src/trade_plan_monitor/backtest/thread_lifecycle.py`, `src/trade_plan_monitor/backtest/thread_ownership.py`, `src/trade_plan_monitor/backtest/service_lifecycle.py`, `src/trade_plan_monitor/web/app.py`, `tests/integration/test_backtest_thread_ownership.py`
- **范围:** M (5 个主要文件，含测试); **追溯:** ML-A19, ML-A20, ML-A22.
- **实际连接改动:** `web/lifespan.py` 导入管理器，`backtest/composition.py` 拥有元数据适配器。用户明确授权 `web/errors.py` 中 503 `Retry-After` 的窄扩展及其响应测试。实际证据见验证记录。

### ML-C11. 检查点

- [x] 无副作用启动/状态/关闭、single-flight 首次使用及读取/执行分离通过。
- [x] 记录实际证据；失败不降低门槛，先修复再继续依赖工作。

## ML-T33. 用明确使用约束任务恢复与取消

- [x] 完成实现和本项验证。
- **依赖:** `ML-T32`
- **验收:** 重启保持积压休眠。读取/就绪不领取/恢复/执行任务，当前会话新任务和明确选择恢复 ID 约束协调器。保留取消/完成/租约保护、30 秒租约/3 个领取代次及排空后替换。不盲目付费重试、不重排失败/取消。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/integration/test_backtest_thread_recovery.py tests/integration/test_backtest_job_coordinator.py tests/integration/test_backtest_jobs.py -q -m "not live"`
- **主要文件:** `src/trade_plan_monitor/backtest/service_lifecycle.py`, `src/trade_plan_monitor/backtest/jobs/coordinator.py`, `src/trade_plan_monitor/backtest/jobs/repository.py`, `src/trade_plan_monitor/backtest/composition.py`, `tests/integration/test_backtest_thread_recovery.py`
- **范围:** M (5 个主要文件，含测试); **追溯:** ML-A09, ML-A20, ML-A21.
- **进展:** 用户于 2026-10-07 的最新纠正覆盖按租约过期释放任务槽：未完成 QUEUED/RUNNING/CANCEL_REQUESTED 任务在终态前占用准入，包括过期/未知租约。明确恢复仅在物理排空后授权一个既有任务，不会授权第二个新任务。既有 30 秒租约/3 代领取、旧 token、取消/发布/幂等保护保留。不新增状态/数据库迁移。证据：MV18、ADR 0009；MV12 保留为历史。

## ML-T34. 保留既有限制并为历史同步限速

- [x] 完成实现和本项验证。
- **依赖:** `ML-T33`
- **验收:** 保留并回归既有有限队列/输入/事件限制、单执行、有界线程/分页及存储领域防护。不新增动态内存/CPU 采样控制器、压力阈值或压力触发的准入/取消。历史同步保留单活跃操作，仅增加本地固定请求开始间隔，初始沿用已有 1.25 秒节奏值。保留既有请求超时/错误映射及等待期间取消，不新增重试策略。监测请求控制保持既有行为。不新增全局额度池、正式容量预留、跨业务调度、共用冷却、账号/接口注册表、动态分配或额度页面。低频 AI 提取保留既有单原文提取防护，不阻塞本项。流式记录、协作取消，不保证每线程硬 CPU/内存上限。回放不构造正式供应商/发送器。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/integration/test_backtest_sync_pacing.py tests/integration/test_backtest_results.py tests/integration/test_backtest_thread_ownership.py -q -m "not live"`
- **主要文件:** `src/trade_plan_monitor/backtest/sync.py`, `tests/integration/test_backtest_sync_pacing.py`
- **范围:** S (2 个主要文件，含测试); **追溯:** ML-A20, ML-A22, ML-A23.
- **范围决策:** 2026-10-07 用户要求最小范围。原正式容量预留项替换为 `backtest/sync.py` 内本地限速及虚拟间隔/取消测试。移除计划中的通用 `backtest/capability_admission.py` 模块及供应商准入测试，本项不要求新增 `web/ai_service.py`、`runtime/request_control.py` 或 `backtest/application.py` 连接。额度认证或共用预算决策不再构成门槛。存储保护仅保留既有独立默认文件、路径规范化及正式表/领域混用防护，不新增深度文件身份或跨文件别名框架。取消磁盘/日志预算及空闲容量准入阈值。历史回测最新 30 个保留策略归 ML-T21，不作为隔离门槛。取消计划中的 `backtest/resource_control.py` 及通用 `test_backtest_resource_boundaries.py`，既有防护只需回归。本地同步限速及既有防护回归已通过，ML-T33 依赖已完成；实际证据见 MV12。用户最新纠正要求一个未完成任务，终态前排除新的互斥准备/同步/验证/回放。通过现有事务准入及准备修订/冻结保护落实，不新增通用锁、队列或调度层。已实现任务准入证据见 MV18；准备入口仍待完成。

### ML-C12. 检查点

- [x] 感知排空恢复/取消、既有防护回归及本地同步限速通过。
- [x] 记录实际证据；失败不降低门槛，先修复再继续依赖工作。

## ML-T35. 公开惰性服务状态与明确恢复 API

- [x] 完成实现和本项验证。
- **依赖:** `ML-T12`, `ML-T23`, `ML-T33`, `ML-T34`
- **验收:** 未使用时状态/停止无副作用，真正数据/操作请求通过 guard/校验后激活所需能力。恢复按 epoch/修订/幂等明确重试准备或已选 resumeJobIds（<=1）。局部 503/Retry-After 表示任务未准入，初始化轮询不能重启失败准备。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/integration/test_backtest_service_api.py -q -m "not live"`
- **主要文件:** `src/trade_plan_monitor/web/routers/backtest_service.py`, `src/trade_plan_monitor/web/backtest_service_schemas.py`, `src/trade_plan_monitor/web/app.py`, `src/trade_plan_monitor/backtest/service_lifecycle.py`, `tests/integration/test_backtest_service_api.py`
- **范围:** M (5 个主要文件，含测试); **追溯:** ML-A19, ML-A21, ML-A24.
- **证据:** MV39：77 项检查通过，另有 1 项既有环境跳过。启动身份/修订/幂等、单个指定恢复、首次失败缓存、实际排空后修复、无启动副作用的状态/停止及 1000 回执上限均通过。移除启动身份保护产生 1 项预期失败并恢复精确字节。下一项 ML-T39。


## ML-T39. 生成独立服务传输契约

- [x] 完成实现和本项验证。
- **依赖:** `ML-T35`
- **验收:** 生成已挂载服务资源及强类型能力/错误，覆盖两种契约 profile。检查监控端点和未受影响载荷语义不变；陈旧批准记录留待明确最终审阅。不手写重复传输模型。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/integration/test_backtest_service_contract.py -q -m "not live"`; `.venv/Scripts/python.exe scripts/generate_frontend_types.py --check`
- **主要文件:** `openapi.json`, `openapi.runtime-status.json`, `web/src/api/generated.ts`, `web/src/api/generated-runtime-status.ts`, `tests/integration/test_backtest_service_contract.py`
- **范围:** M (5 个主要文件，含测试); **追溯:** ML-A19, ML-A24.
- **证据:** MV40：37 项契约检查及前端类型检查通过，两套生成契约均为最新。两项既有批准门禁仍待 ML-T29，快照为 dde2866b81a9710a51bf7817eeeb30513cfb4e844437adba7a2ef202fd52caa0。扩大恢复数量上限产生两项预期失败并恢复精确字节。下一项 ML-T36。


## ML-T36. 网页显示首次使用准备与局部恢复

- [x] 完成实现和本项验证。
- **依赖:** `ML-T39`
- **验收:** 仅活跃回测数据请求触发惰性准备，路由预取/全局状态轮询无副作用。区分未用/初始化/读取就绪/执行就绪/失败，503 保留表单并复用变更键。打开历史不恢复任务/AI，明确重试/恢复展示选中积压，监控可用。
- **验证:** `npm --prefix web run test -- --run tests/unit/BacktestServiceState.spec.ts`; `npm --prefix web run type-check`
- **主要文件:** `web/src/api/backtestService.ts`, `web/src/composables/useBacktestService.ts`, `web/src/components/backtests/BacktestServiceState.vue`, `web/src/layouts/AppShell.vue`, `web/src/composables/useBacktestRunForm.ts`, `web/tests/unit/BacktestServiceState.spec.ts`
- **范围:** M (6 个主要文件；分两个增量); **追溯:** ML-A21, ML-A24.

- **实施分片:** 先完成独立 API/组合函数/状态组件及专项测试，再接入仅活动回测路由的共享布局和既有提交请求的 503 保留；不在预取或监控路由进行服务控制。
- **证据:** MV41：前端全部 935 项检查、类型检查及生产构建通过。真实 Chrome 验证只读历史及一次明确勾选恢复，在 1440/390/320 像素下无运行错误或溢出。移除 503 请求保留产生 1 项预期失败并恢复精确字节。下一项 ML-T27。


## ML-T37. 验证 Windows 惰性激活与线程边界

- [x] 完成实现和本项验证。
- **依赖:** `ML-T26`, `ML-T27`, `ML-T34`, `ML-T36`
- **验收:** 证明应用启动/监控导航/状态/预取/关闭零回测工作、并发首次使用只初始化一次、只读历史不执行积压、明确选择恢复。可控夹具注入首次使用错误/晚到 future/取消竞态，保留 ML17 10 只股票负载门槛及已接受线程限制。
- **验证:** `.venv/Scripts/python.exe -m pytest tests/integration/test_backtest_isolation_fault_matrix.py tests/integration/test_monitor_loop_parity.py -q -m "not live"`; `.venv/Scripts/python.exe scripts/verify_backtest_thread_load.py --profile windows-threads --offline`
- **主要文件:** `tests/integration/test_backtest_isolation_fault_matrix.py`, `tests/fixtures/monitor-loop/isolation.json`, `scripts/verify_backtest_thread_load.py`, `tests/integration/test_backtest_sync_pacing.py`, `src/trade_plan_monitor/backtest/loop_publication.py`, `src/trade_plan_monitor/backtest/composition.py`, `src/trade_plan_monitor/backtest/results.py`, `tests/integration/test_monitor_loop_publication.py`, `src/trade_plan_monitor/state/daily_accounting.py`, `tests/unit/test_daily_safety_boundaries.py`, `src/trade_plan_monitor/runtime/daily_service.py`
- **范围:** M (11 个主要文件，含已验证的发布、繁忙重试及事务内旧数据扫描修正); **追溯:** ML-A08, ML-A19–ML-A24.

验证驱动修正：真实准入负载证明，不同响应延迟的顺序原生运行会在全局回执成交键上碰撞。仅将内部存储成交键绑定 run_id，保留公开回执标识，并严格验证/重放既有旧行。不改变 Schema/API 路径或权限/事件身份。


负载夹具纠正：首次 600/600 秒无节奏回放压力在阶段末超过固定监测节奏。保留失败、全部原有时长/延迟/完整性门禁和完全相同的真实监测负载；仅将离线回放准入起点间隔调整为至少 120 秒，遵循 ML17 允许降低已准入负载的约定。最终断言前记录阶段轮次与耗时，使失败门禁仍保留实际测量。不修改生产监测或资源控制器。


进一步实测纠正：5 秒夹具完成全部评估，但暴露至少 30 份输入维护争用、原始 SQLite 繁忙异常及 7340.370 ms 调度 p99。保留失败报告及严格清理验证。仅将真实 SQLITE_BUSY/SQLITE_LOCKED 元数据调用错误转换为既有 503/Retry-After，保留原意图重试，其他 SQL 故障继续抛出。离线验收 profile 每十分钟最多准入五次原生实验（起点间隔 >=120 秒），全部原监测节奏/延迟/完整性门禁保持。不增加生产节奏、锁或通用资源系统。


实测监测纠正：即使每十分钟五次回放，历史增长仍导致失败。可控十股票单轮耗时 0.964 秒，legacy_reason 占 0.631 秒 / 24,390 次 JSON 解析，每股票扫描两次；写锁仅占 0.119 秒，保持不变。仅利用既有 SQLite JSON 支持筛选 EVALUATION 兼容候选，保留原 Python 判定及损坏/非对象错误语义，增加有界解析/末尾旧记录/损坏数据安全用例。不新增缓存、模式、监测规则、任务框架或质量门槛变化。

事务内扫描修正：真实累计历史剖析证明同一评估事务重复解析历史占据主要耗时。仅在 SQL 中筛去无旧订单标记的当前 EVALUATION 行，保留损坏/非对象/重复键的原 Python 检查，并在同一事务内复用一次旧数据判定；不增加持久缓存、修改历史数据或改变监测规则。准入脚本显式遵守名义阶段截止时间，结束后的排空不再启动额外实验。
- **证据:** MV43：Windows 600/600 秒十股票负载通过，完成 5 次顺序原生运行及精确 12000 次评估，无重复/缺失语义提醒。最终 209 项相关回归及 131 项共享运行时/账本检查通过，1 项既有环境条件跳过；Ruff 通过。公开成交身份稳定，内部存储绑定运行，旧记录精确重试通过。保留首次无节奏失败，全部原有门槛保持。ML-T37 完成，接续 ML-T28。


## ML-T38. 记录按需线程操作指导

- [x] 完成实现和本项验证。
- **依赖:** `ML-T37`
- **验收:** 双语指导解释休眠启动、首次准备、元数据与执行、明确积压恢复、局部修复和感知排空停止。说明共享进程风险，不必升级进程，保留身份及历史基线批准不一致与其审阅修复记录。
- **验证:** `git diff --check`
- **主要文件:** `docs/operations/monitor-loop-backtest.md`, `docs/operations/monitor-loop-backtest.zh-CN.md`, `docs/verification/monitor-loop-backtest.md`, `docs/verification/monitor-loop-backtest.zh-CN.md`
- **范围:** M (4 个主要文件，含测试); **追溯:** ML-A19–ML-A24.

### ML-C13. 检查点

- [x] 服务 API/UI 及有记录的 Windows 线程故障/负载验收通过；ML-C10 仍为最终合并门槛。
- [x] 记录实际证据；失败不降低门槛，先修复再继续依赖工作。
- **证据:** MV45：双语说明记录休眠启动、明确元数据/执行权限、只恢复一个明确选择的任务、局部修复、控制确认与实际排空、启动/修订/幂等防护及已接受共同进程限制。引用实际 MV43 负载及 MV44 最终/浏览器证据，不重跑或扩大其结论。C13 完成，仅余 ML-T29/C10 最终审阅批准。


---

以下为原有已完成历史记录，保留原内容；不代表本次实现已完成。

# 任务清单：market-index-context

> 中文审阅任务清单。英文权威版为 `todo.md`；ID、文件、命令和验收标准必须一致。

> 状态：IDX001–IDX012及WEBF13已完成。本表记录历史验收范围；42路径及当时命令不是当前全量契约。当前日线与运行协议见[文档索引](../docs/README.zh-CN.md)。

## 基础

- [x] `IDX001`——实现封闭板块指数身份映射。
  - 验收：五条映射和所有非法/回退场景均确定；绑定不可变且可重新计算。
  - 验证：`python -m pytest tests/unit/test_market_index_identity.py -q`。
  - 文件：`tests/unit/test_market_index_identity.py`、`src/trade_plan_monitor/market_index/identity.py`、`src/trade_plan_monitor/market_index/__init__.py`。
- [x] `IDX002`——实现指数 K 线、规范哈希、公式和健康状态。
  - 验收：准确完整周期校验、SMA/回看/涨跌幅黄金值、问题代码和内容哈希符合规格。
  - 验证：`python -m pytest tests/unit/test_market_index_data.py -q`。
  - 文件：`tests/unit/test_market_index_data.py`、`market_index/models.py`、`market_index/canonical.py`、`market_index/formulas.py`。
- [x] `IDX003`——实现供应商边界和共用截止时间快照协调器。
  - 验收：合并请求只获取一次；相同并发键共用；板块故障隔离；不泄露供应商密钥。
  - 验证：`python -m pytest tests/integration/test_market_index_snapshots.py -q`。
  - 文件：`tests/integration/test_market_index_snapshots.py`、`market_index/provider.py`、`market_index/requirements.py`、`market_index/snapshots.py`。

## 计划判断

- [x] `IDX004`——增加明确 Schema v2 绑定和六种条件模型。
  - 验收：v1 拒绝新字段/叶子且哈希不漂移；v2 要求重算绑定和准确范围。
  - 验证：`python -m pytest tests/unit/test_plan_index_conditions.py tests/unit/test_plan_domain.py -q`。
  - 文件：`tests/unit/test_plan_index_conditions.py`、`domain/plan_models.py`、`domain/plan_validation.py`、`domain/plan_codec.py`。
- [x] `IDX005`——使用准确计划路径和缺失证据判断指数叶子。
  - 验收：等号、全部策略根、三值组合、两计划分歧和无条件行为通过。
  - 验证：`python -m pytest tests/unit/test_plan_index_conditions.py tests/unit/test_decision_engine.py tests/replay/test_decision_replay.py -q`。
  - 文件：`decision/models.py`、`decision/conditions.py`、`decision/episodes.py`、`decision/risk.py`、`tests/unit/test_plan_index_conditions.py`。

## 监控

- [x] `IDX006`——把共用快照注入实时判断，并分开保存最新共用/计划投影。
  - 验收：每个截止/指数一份快照、无条件故障隔离和运行证据持久化通过。
  - 验证：`python -m pytest tests/integration/test_market_index_runtime.py tests/integration/test_ten_symbol_runtime.py -q`。
  - 文件：`tests/integration/test_market_index_runtime.py`、`runtime/service.py`、`runtime/symbol_service.py`、`web/lifespan.py`。
- [x] `IDX007`——增加监控 API、历史端点、失效通知、OpenAPI 和生成类型。
  - 验收：有界安全 Schema/端点/事件和可空迁移字段通过契约测试。
  - 验证：`python -m pytest tests/integration/test_market_index_web.py tests/integration/test_openapi_snapshot.py tests/integration/test_websocket.py -q`；`python scripts/generate_frontend_types.py --check`。
  - 文件：`web/schemas.py`、`web/routers/market_indexes.py`、`web/app.py`、`web/websocket.py`、生成契约/测试。
- [x] `IDX008`——测试先行增加监控 Vue 组件和序列组合函数。
  - 验收：共用数据和计划结果明显分开；加载/故障/未使用/键盘/响应式状态通过。
  - 验证：`npm --prefix web run type-check`；`npm --prefix web run test -- --run`。
  - 文件：`web/src/components/market-index/*`、`web/src/composables/useMarketIndexSeries.ts`、总览/详情页面、单元测试。

## 回测

- [x] `IDX009`——增加 v2 指数 artifact、动态覆盖/预热、共用回放快照和 v3 运行身份。
  - 验收：禁止未来数据、实时/回放字节一致、旧黄金值不变、无条件覆盖隔离、零网络。
  - 验证：`python -m pytest tests/unit/test_backtest_index_data.py tests/integration/test_backtest_index_dataset.py tests/integration/test_backtest_runner.py -q`。
  - 文件：`backtest/index_data.py`、`backtest/dataset.py`、`backtest/market_store.py`、`backtest/runner.py`、测试。
- [x] `IDX010`——持久化/投影回测指数证据，增加序列 API，并版本化正式导出。
  - 验收：旧运行可空、准确身份/数量、512 点限制、保留明细和稳定导出通过。
  - 验证：`python -m pytest tests/integration/test_backtest_index_api.py tests/integration/test_backtest_export_api.py -q`；OpenAPI 检查。
  - 文件：`backtest/results.py`、`web/backtest_schemas.py`、`web/routers/backtest_results.py`、`web/backtest_export.py`、测试/生成契约。
- [x] `IDX011`——测试先行增加回测指数表单/摘要/页签组件。
  - 验收：后端覆盖只读、摘要/路径身份一致、全部可用状态和无障碍通过。
  - 验证：`npm --prefix web run type-check`；`npm --prefix web run test -- --run`；聚焦 Playwright。
  - 文件：回测指数组件/组合函数、新建/详情页面、API 适配器、单元/E2E 测试。

## 完成

- [x] `IDX012`——完成配对 README/API/测试报告并运行全部离线门禁。
  - 验收：双语一致、记录供应商限制、完整文件/测试/风险报告、密钥扫描干净、全部必需门禁通过。
  - 验证：[项目README](../README.zh-CN.md) 中全部命令、`git diff --check`、`git status --short`。
  - 文件：`README.md`、`README.zh-CN.md`、`docs/README*`、配对验证报告、`openapi.json`、生成 TypeScript。

## WEBF13 路由与旅程收口

- [x] `WEBF13`——证明真实生产路由/新建回测旅程边界，并在不改变冻结契约的前提下记录离线验收证据。
  - 验收：配对规格把曾经的占位路由 `/`、`/stocks/:symbol`、`/plans/:id`、`/alerts` 和 `/system` 标记为真实惰性 SFC；精确的 10 路由地图和 `submit → run+job URL → poll → remove jobId → materialized result` 链路具备单元、浏览器与后端 fake 证据；OpenAPI 继续精确为 42 条路径（27 条实时加 15 条回测）；配对报告状态为 `PASS`。
  - 验证：聚焦后端 pytest 与 production-fake 旅程；Ruff；OpenAPI 快照与生成 TypeScript 一致性；完整 Vitest、`vue-tsc`、构建与 Chromium 套件；`git diff --check`。
  - 文件：`README*`、`docs/README*`、配对 local-Web/backtest/API/ADR 规格、`tasks/plan*`、`tasks/todo*`、`docs/verification/webf13-acceptance*`、`web/tests/unit/BacktestRouter.spec.ts`、`web/tests/e2e/backtests.spec.ts` 和 `web/tests/e2e/accessibility.spec.ts`。


## PUT 任务 — 已确认时间线首期

- [x] PUT-T01 — 聚焦测试证明准确路径／分支／非法关联行为，只读推导时间线路径。文件：展示模型及聚焦测试。
- [x] PUT-T02 — 将手动成员选择改为时间线打开／新增／更新，保留版本／来源详情及安全加载。验证组件及准备竞争／恢复测试。
- [x] PUT-T03 — 回测前自动冻结准确展示路径，不确定重试保留原表单／键／请求体。验证状态控制及运行表单测试。
- [x] PUT-T04 — 结束日期默认 Asia/Shanghai 当前日期且可修改，验证跨日及用户输入保留。
- [x] PUT-T05 — 真实浏览器测试仅调整被替代界面操作；保留原连续性／历史／取消／布局／阈值断言并增加时间线覆盖。
- [x] PUT-T06 — 执行 PUT08 门槛，复核范围，比对原数据库哈希，补齐双语操作／验证证据。
