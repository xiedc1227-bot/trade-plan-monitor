# 方案二开发任务清单 · trade-plan-monitor

[English](quantdinger-development-tasks.md)

<!-- repair-progress -->
## 复审修复与独立验收

**19/19 已通过** · P1 8/8 · P2 11/11 · [评审报告](quantdinger-implementation-review.zh-CN.md)

以下按 F01 至 F19 记录离线复验结果。下方原始记录保留 `f090d3bf` 评审时的状态和行号。每项可用 `git log --grep=F01` 替换编号追溯代码与测试。真实服务试点仍需单独验收。

| 编号 | 等级 | 任务 | 问题 | 复验结果与回归测试 |
|---|---|---|---|---|
| [F01](quantdinger-implementation-review.zh-CN.md#f01) | P1 | M3-06 / M4-06 | 首笔成交冲正后，第二笔仍能模拟成交 | 保存草稿时绑定首笔回执、来源版本和持仓修订。启用、信号和成交均复核。冲正或替换回执后启用返回 409，正常跨版成交通过。旧草稿缺少绑定时需重新生成。 (184 项通过, `test_carried_fill_binding.py`, `test_research_ordinary_flow.py`, `test_tushare_session_open.py`) |
| [F02](quantdinger-implementation-review.zh-CN.md#f02) | P1 | M4-01 / M4-02 / M4-03 | 工作台仍能按已失效的持仓上限保存草稿 | 按建议和输入标识撤销带入。修改持仓或上限、等待提取、账本修订后均无旧草稿请求，原文保留。类型检查通过。 (62 项通过, `researchPositionInvalidation.spec.ts`, `planInputForm.spec.ts`, `usePlanWorkspaceConcurrency.spec.ts`) |
| [F03](quantdinger-implementation-review.zh-CN.md#f03) | P1 | M0-07 / M1-03 / M5-03 | 首次发布时可能把已更正的日线标为当前 | 首次取数前捕获输入，发布写锁内检查日线、日历、停牌。旧结果被拒绝，回滚保留原值，三参数直接发布也复验通过。 (54 项通过, `test_series_store.py`, `test_research_snapshots.py`) |
| [F04](quantdinger-implementation-review.zh-CN.md#f04) | P1 | M1-03 / M5-03 | 生产复权因子更正没有传递到研究序列 | 生产观察器收到同源因子更正后阻止带入，重建前不显示旧图。缓存开关两组均返回 409，历史报告和旧图不变。 (38 项通过, `test_option2_cache.py`, `test_series_store.py`) |
| [F05](quantdinger-implementation-review.zh-CN.md#f05) | P1 | M2N-04 / M2N-05 / M5-03 | 最后一次外发检查会沿用已经失效的准入 | 在发送开始的写事务内复核来源、事件、目标、代次与租约。撤销先提交时未外发，网络传输期间不占写锁。 (243 项通过, `test_external_send_boundary.py`, `test_external_recovery.py`, `test_s3_notification_kill_restart.py`) |
| [F06](quantdinger-implementation-review.zh-CN.md#f06) | P1 | M2N-04 / M2N-08 | 邮件登录期间失效的提醒仍会交付正文 | 两种 SMTP 连接登录后再次核验租约与收件快照。失效时未交付正文，已交付后超时保留 UNKNOWN。 (268 项通过, `test_external_email_final_admission.py`, `test_post_login_authority.py`, `test_external_email.py`) |
| [F07](quantdinger-implementation-review.zh-CN.md#f07) | P1 | M1-04 / M2-01 / M2-03 | 导入摘要中的账号、成本和密钥样例可进入模型请求 | 按字段剔除账户及成本，凭据样例拒绝预览。嵌套、中文及转义测试均未泄漏，普通新闻保留且发送与预览一致。 (485 项通过, `test_cn_prompt.py`, `test_research_report_privacy.py`, `test_research_reports.py`) |
| [F08](quantdinger-implementation-review.zh-CN.md#f08) | P1 | M0-02 / M2-03 / M2-06 | 无依据价位和开空表述能出现在核验后的报告中 | 拒绝无依据价位或开空表述。按指标与证据引用复核数值，缺依据时降级，页面从快照显示数值、日期和引用。后端 654，前端 2199。 (2853 项通过, `test_report.py`, `test_report_numeric_authority.py`, `reportValues.spec.ts`) |
| [F09](quantdinger-implementation-review.zh-CN.md#f09) | P2 | M2N-03 / M2N-05 / M5-04 | 单个目标关闭写入失败后，恢复时可能补发关闭期事件 | 按目标和修订在 SQLite 记录关闭意图。停机及异常重启先完成关闭，再重建游标。旧事件及关闭期事件未投递，新事件仅投递一次。 (90 项通过, `test_target_close_restart.py`, `test_external_recovery.py`) |
| [F10](quantdinger-implementation-review.zh-CN.md#f10) | P2 | M1-02 / M1-06 | 无启用计划的标的缺少独立停牌取证路径 | 无启用计划时，按已有日线权限查询 suspend_d。整日证明通过，盘中、错标的和无证明均被拦截。旧版已核实历史仍可读取。 (124 项通过, `test_research_market_access.py`, `test_verified_history.py`, `test_chart_history.py`) |
| [F11](quantdinger-implementation-review.zh-CN.md#f11) | P2 | M0-04 / M0-07 / M5-01 | 缩短资料有效期后，补采与旧证据校验结果相反 | 取持久化截止与当前配置截止的较早值。缩短到 300 秒后，第 301 秒本地提示过期，授权补采一次，旧证据被拒绝。调长不延寿。 (127 项通过, `test_cache_sqlite.py`, `test_research_supplement_access.py`) |
| [F12](quantdinger-implementation-review.zh-CN.md#f12) | P2 | M1C-01 / M1C-04 / M1C-06 | 分钟图跨缺失交易日连线，尾部缺口也会漏标 | 按开市日历和已完成分钟桶标注整日与尾部缺口，午休、休市和未来时段无误报。后端 33，前端 46。 (79 项通过, `test_chart_history.py`, `test_chart_series.py`, `chartOptions.spec.ts`) |
| [F13](quantdinger-implementation-review.zh-CN.md#f13) | P2 | M1-02 / M1-04 / M2-05 | 手工导入可将深市主板标为科创板 | 复用证券板块映射，拒绝补充资料中的冲突，界面标出无法核验的字段。后端 161，前端 35，另核验 16 组板块组合。 (196 项通过, `test_evidence.py`, `test_supplements.py`, `ResearchSnapshotFacts.spec.ts`) |
| [F14](quantdinger-implementation-review.zh-CN.md#f14) | P2 | M1-04 / M2-05 / M5-01 | 供应商失败后，工作台缺少提示中所说的资料导入入口 | 支持粘贴或选择 JSON，校验标的与版本，供应商拒绝后可在同页仅用本地资料准备。配置禁用和 403 均锁定导入。后端 46，前端 55，契约 20，另验 8 个界面场景。 (121 项通过, `test_research_snapshots.py`, `researchSupplementImport.spec.ts`, `test_review_api_projection.py`) |
| [F15](quantdinger-implementation-review.zh-CN.md#f15) | P2 | M3-03 / M3-04 | B 段可将严重风险退出描述为仅有提醒 | 按实际规则校正冲突备注，空选择、仅提醒、仅退出与混合选择的 A/B 段一致。另验 20 组白名单备注与规则组合。 (155 项通过, `test_render.py`, `test_research_proposals.py`, `test_research_import.py`) |
| [F16](quantdinger-implementation-review.zh-CN.md#f16) | P2 | M2N-06 / M2N-07 / M2N-12 | 底层调试日志可能记录完整通知地址 | 仅在通知发送期间过滤底层 HTTP 日志，真实传输栈配内存网络后端验证重定向回显，未泄露路径、令牌或完整地址。另验 7 个场景和并发普通请求日志。 (95 项通过, `test_external_transport_logs.py`, `test_external_webhook.py`, `test_external_bots.py`, `test_external_chat.py`) |
| [F17](quantdinger-implementation-review.zh-CN.md#f17) | P2 | M2N-05 / M2N-08 | 邮件临时拒绝被归为永久失败 | SMTP 明确临时拒绝按退避重试，最多 4 次。永久拒绝停止，发送后超时或畸形回复保留 UNKNOWN。另在 465 和 587 上离线核验 13 个场景。 (133 项通过, `test_external_email.py`, `test_external_email_final_admission.py`, `test_post_login_authority.py`) |
| [F18](quantdinger-implementation-review.zh-CN.md#f18) | P2 | M2N-09 / M2N-11 | 过期事件始终显示可人工重试 | 原回执与重试限制分开展示。过期、已确认、已撤销、许可被拒或进程不可用时禁用重试，POST 独立复核。GET 不写业务数据，保留配置变化时的撤权保护。后端 97，前端 30，契约 125，另验 8 个场景。 (252 项通过, `test_notification_targets.py`, `targetSettings.spec.ts`, `test_review_api_projection.py`) |
| [F19](quantdinger-implementation-review.zh-CN.md#f19) | P2 | M1-03 / M5-03 | 首次写入相同日历会让同市场多个标的失效 | 逐日比较封存和待处理的日历语义，首次同值写入及重复批次保持修订。真实更正只影响对应市场与日期范围，并随事务回滚。另验 7 个日历场景和 11 个行情更正场景。 (77 项通过, `test_series_store.py`, `test_plan_calendar_preparation.py`, `test_option2_cache.py`, `test_cache_revision.py`) |

### 联合复验与升级提示

- 后端分 5 组执行 75 个测试路径，1901 项通过。双版本接口契约另有 125 项通过。前端单元测试 2249 项、浏览器端到端测试 40 项通过。类型检查、两种构建及 67 个 Python 文件的 Ruff 检查通过。各问题的针对性测试有重叠，不与这些结果累加。
- 复验使用临时数据库和离线替身，未对真实供应商、模型或通知渠道进行业务联调。保留 Starlette 对 `TestClient` 使用 `httpx` 的弃用警告。
- 前后端须同步升级，投递历史要求 `retryBlockReason`。缺少首笔回执绑定的旧 A2 草稿须重新生成。核验停牌缺口需要供应商允许访问 `suspend_d`。

## 原始阶段验收记录
<!-- /repair-progress -->

**56 项开发任务全部完成，离线验收通过。** M0 完成 9/9，M1、M1C、M2、M3、M4 各完成 6/6，M2N 完成 12/12，M5 完成 5/5。2026-12-20（UTC+8）在 `feat/quantdinger-m0-infrastructure` 分支完成 M4 `0d2bb0bb4b51` 和 M5 联合验收，验收版本 `08df9e4165e0`。研究、建议、普通交易、增强图表、外发和新缓存默认关闭。

**验收范围。** M5-05 已归档。全量离线验收记录见[M5 报告](../../docs/verification/option2.zh-CN.md)。真实行情与资料、模型和七类外部渠道尚未试点。

`P/` 代表 `src/trade_plan_monitor/`，`W/` 代表 `web/src/`，其余路径相对于 `trade-plan-monitor/`。`+` 为新增，`~` 为修改，`=` 为只读参考或既有回归。前置项为 `—` 时可直接开始。

### M5 · 补充数据源、联合验收与回退

交付可独立安装的版本、双语指南和分渠道测试证据。

- [x] **M5-01 · 补充经验证的公司、财务和新闻适配器**
  - 前置　M2-06
  - 文件　`+P/research/providers/company.py` `+P/research/providers/news.py` `~P/research/supplements.py` `+tests/unit/research/test_providers.py` `=P/cache/policies.py` `~P/state/research_repository.py` `~tests/integration/test_cache_sqlite.py` `~P/config.py` `~P/runtime/request_control.py` `~P/market_data/tushare.py` `~P/web/research_market_access.py` `~P/research/jobs.py` `~P/research/job_store.py` `~P/research/evidence.py` `~P/research/proposal_store.py` `~P/web/research_lifecycle.py` `~W/components/plans/ResearchSnapshotFacts.vue` `~W/components/plans/ResearchPanel.vue` `~config/app.example.yaml` `~tests/unit/test_option2_config.py` `~P/cache/manager.py` `~P/state/runtime_recovery.py` `~P/web/lifespan.py` `~P/web/monitor_composition.py` `+P/research/providers/__init__.py` `+P/research/supplement_store.py` `+tests/integration/test_research_supplement_access.py` `+docs/verification/option2-sources.md` `+docs/verification/option2-sources.zh-CN.md` `=tests/integration/test_runtime_recovery_storage.py` `=tests/unit/test_request_recovery_admission.py` `=tests/integration/test_production_sdk_call_boundary.py` `=tests/unit/test_permission_reservation_ack.py`
  - 验收　分别记录权限、字段、单位、披露时点和覆盖范围。无权限或供应商故障可退回导入，失败与无新闻可区分。公司与财务资料按 24 小时、新闻按 15 分钟验证过期，过期不自动联网。SQLite 持久化 `fetchedAt`、`expiresAt`。用实际适配器和模拟供应商复测 R11 的 899 秒重启加 1 秒过期。历史可读且无外部请求。
  - 实测　补数、权限、快照、报告与草稿回归 235 项通过，恢复与 SDK 边界另 88 项通过。6 个接口使用模拟响应。新闻在第 899 秒重启、再过 1 秒失效，公司与财务资料在 86400 秒失效，历史读取外部请求 0 次。详见 [M5-01 数据源记录](../../docs/verification/option2-sources.zh-CN.md)。

- [x] **M5-02 · 逐批检查双版本接口与构建，最后全量复跑**
  - 前置　M4-06、M2N-12、M5-01
  - 文件　`=scripts/generate_frontend_types.py` `=openapi.json` `=openapi.runtime-status.json` `=W/api/generated.ts` `=W/api/generated-runtime-status.ts` `+tests/integration/test_option2_profiles.py` `=tests/integration/test_openapi_snapshot.py`
  - 验收　生成后执行 `--check` 无差异。生产 v2 和兼容 v1 均能读写约定资源。类型检查、单测和两版构建通过。每批随接口变更生成并独立检查，完整前置仅用于联合回归。
  - 实测　重新生成后独立执行 `--check`，4 个文件无差异。契约检查 121 项、同库 v1 → v2 → v1 和 v2 → v1 → v2 互操作 2 项、前端单测 2181 项通过。类型检查、兼容与生产构建通过，未启用草稿和通知目标可跨版本读取。

- [x] **M5-03 · 联合验证并发、失效与故障恢复**
  - 前置　M5-02
  - 文件　`+tests/integration/test_option2_isolation.py` `+web/tests/e2e/option2-isolation.spec.ts` `=tests/integration/test_s3_notification_kill_restart.py` `+tests/integration/test_option2_cache.py` `~P/research/imports.py` `~P/web/research_lifecycle.py` `~P/web/routers/research.py` `~P/cache/singleflight.py` `~tests/unit/cache/test_singleflight.py`
  - 验收　模拟并行补数、出图、模型超时、重启及一个通知目标失败。监控仍推进，站内有且仅有原提醒，旧建议不可保存，已成功目标不重发。对图表、报告和建议重复 V13–V15 的冷读、热读和修订对照，核对调用次数与输出。各批试点前按 V17 先验证本批并发、关闭隔离、故障和恢复，未交付模块不参与联调。
  - 实测　修复首个读取者发布前重复加载的问题，缓存与联合回归 124 项、浏览器 40 项、双版本契约复查 121 项通过。图表、报告、建议均在 10 路并发下只加载 1 次，20 次读取的正文加载从 20 降到 1，输出哈希一致。模型超时后未重发，监控推进，站内仅 1 条原提醒，已成功目标未重发，过时建议保存被拒绝。

> **检查点 · V05、V06、V07、V08、V11、V12、V13、V14、V15、V17**　检查日志、审计和模拟请求。对照旧版确认监控、站内提醒和整单模拟交易无回归。

- [x] **M5-04 · 演练逐批关闭、兼容构建启动与重新升级**
  - 前置　M5-03
  - 文件　`~tests/integration/test_option2_migration.py` `=tests/integration/test_sqlite_backup.py` `=P/state/backup.py` `=P/state/database.py` `=P/web/plan_service.py` `=P/web/monitor_composition.py` `+docs/operations/option2.md` `+docs/operations/option2.zh-CN.md` `+tests/integration/option2_compat.py`
  - 验收　每批验证在线备份与独立关闭。按 `7.6` 在隔离副本从 0031 升级至 0032、0033，补写草稿、模拟交易、投递回执后，依次验证同版本关闭、兼容构建双入口启动、重新升级。比对写入后数量、主键、内容哈希、来源及去重，重复发送 0 次。禁止旧 0031 程序直接启动、改迁移标记或用旧备份覆盖新写入。
  - 实测　归档的 M1、M4 安装包按 SHA256 校验，迁移和备份 14 项通过。现场构建另跑 14 项通过。隔离副本验证 0031 → 0032 → 0033、逐批关闭、两个启动入口和重新升级。新增草稿、100 股模拟成交、200 股持仓、回执与来源保留，重复投递 0 次。见[回退指南](../../docs/operations/option2.zh-CN.md)。

- [x] **M5-05 · 发布说明与分项验收记录**
  - 前置　M5-04
  - 文件　`~README.md` `~README.zh-CN.md` `+docs/verification/option2.md` `+docs/verification/option2.zh-CN.md` `+docs/verification/option2-model-timeout.png` `+docs/verification/option2-pilots.md` `+docs/verification/option2-pilots.zh-CN.md`
  - 验收　逐项记录 V01–V17、版本、命令、结果、截图和未验证项。真实行情、模型和渠道测试分开授权与记录。试点止于未启用草稿。分别归档试点与全量验收，逐项关联 R01–R11 的证据。
  - 实测　归档 V01–V17 和 R01–R11 的版本、命令、结果、截图和限制。最终后端联合组 1400 项、隔离安装包 12 项通过。七类外发使用模拟目标，真实权限和收件均未验证。见[联合报告](../../docs/verification/option2.zh-CN.md)与[试点登记](../../docs/verification/option2-pilots.zh-CN.md)。

> **检查点 · V01–V17**　发布前逐项核对验收证据。未验证的供应商或渠道保持关闭，不影响已验收的独立功能。
