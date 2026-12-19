# QuantDinger 方案二 · M2N 多渠道消息通知验收

[English](quantdinger-m2n.md) · 2026-12-20（UTC+8）· 分支 `feat/quantdinger-m0-infrastructure` · 基线 `06beefd36c4f` · 首批 `ca180f886c5d` · 第二批 `d7e6bb0de14e`

**M2N-01 至 M2N-12 通过本地分批验收。七类渠道均未验证真实送达。** 使用临时 SQLite、合成数据、受控时钟、模拟 HTTPS 和 SMTP 收件端。未使用生产凭据、用户业务库或真实收件人，未部署。外发默认关闭，站内提醒、桌面权限和模拟交易保持独立。

## 1. 配置与试用

1. 参考 [app.example.yaml](../../config/app.example.yaml)，在 `config/app.yaml` 的现有 `notifications` 节配置本机别名。下例保留关闭状态，使用无业务含义的示例域名。只有通用 Webhook 配置精确主机白名单。

```yaml
notifications:
  external_enabled: false
  destinations:
    desk:
      channel: WEBHOOK
      allowlisted_hosts: [alerts.example.org]
      destination_id: group-1
      destination_revision: 1
      credential_ref: notifications/desk
```

2. 将凭据放在 Web 进程可读取的本机环境变量中。`notifications/desk` 对应 `TPM_NOTIFICATION_DESK`，值为单个 JSON 对象。每个收件目标使用独立引用。别名和配置 ID 仅填非敏感标识。不要将密钥、完整地址或邮箱放进别名、版本库或截图。

| 渠道 | 凭据 JSON 字段 | 本地核验 |
| --- | --- | --- |
| `WEBHOOK` | `url` | 限 HTTPS 和白名单，拒绝查询串和重定向 |
| `FEISHU` | `token`，可选 `secret` | 固定路径、签名、业务码 |
| `DINGTALK` | `token`，可选 `secret` | 固定路径、签名、业务码 |
| `WECOM` | `token` | 机器人密钥和业务码 |
| `EMAIL` | `host`、`username`、`password`、`sender`、`recipient`，可选整数 `port` | 单一收件人，默认 465 使用 TLS，587 强制 STARTTLS |
| `TELEGRAM` | `token`、数字 `chat_id` | 核对机器人、聊天 ID 和消息回执，可用负群 ID |
| `DISCORD` | `webhook_id`、`token` | `wait=true`，核对消息和 Webhook ID，禁用提及 |

3. 在 `/system` 展开“多渠道消息通知”，选择本机别名、买卖或风险或提醒分类和标的。留空标的订阅全部。保存不会发送。对确需外发的环境，将 `notifications.external_enabled` 改为 `true` 后重启 Web 服务。在已启用目标上点击“发送测试”，核对目标和版本后确认。合成测试不会创建行情提醒。
4. 在 `/alerts` 展开单条提醒的投递明细，核对目标、尝试次数与脱敏原因。`SENT` 表示渠道已受理。`UNKNOWN` 可能已送达，先核对收件端。确认人工重试会再排队一次，有重复送达风险，仍须实时准入。投递不改变已读状态、持仓或模拟成交。

![系统页单目标合成测试](quantdinger-m2n-system.png)

![提醒中心的目标状态与人工重试](quantdinger-m2n-alerts.png)

### 换绑与关闭

- 变更收件人前停用对应目标，修改本机引用并递增 `destination_revision`，安全重启后核对别名再启用。收件身份包含本地可核验的路由范围。同一个 Discord Webhook 在供应商后台移动时，本地标识可能不变，需主动递增修订。
- 将 `notifications.external_enabled` 改为 `false` 并安全重启即可独立关闭。已发出的请求仍需核对结果。若日志提示停用清理失败，先排除数据库故障，在关闭状态重新启动并确认清理完成后再启用。保留三张表和旧回执。仅使用识别 `0033_external_delivery` 的兼容构建。

## 2. 逐项验收

| 任务 | 结果 |
| --- | --- |
| M2N-01 | 14 项通过。仅为当前 `DailyAlertEvent` 映射买卖、风险和提醒。例外复核归提醒，历史和未知类型不外发。消息保留模拟交易声明，剔除持仓、成本、原始证据和链接。 |
| M2N-02 | 16 项存储测试和 1 项迁移演练通过。`0033_external_delivery` 的三表保留收件身份和修订。双入口重启、在线备份和再次升级后，草稿、模拟成交、站内回执、外发尝试及游标一致。 |
| M2N-03 | 15 项通过。两目标分发、并发扫描、游标写失败回滚、改订阅、换绑与重启均核对。真实 `LoopSession` 私有库即使误接扫描器也创建 0 条外发任务。 |
| M2N-04 | 28 项通过。真实买卖信号与领取后的来源变化已复核。确认、撤销、过期、换绑和代次变化均阻断发送。缺少肯定准入进入 `HOLD`，尝试次数为 0。清空 L1 后人工重试仍受原凭据和事件约束。 |
| M2N-05 | 19 项通过。共 4 次自动尝试的上限和 30、60、300 秒退避已核验，过期优先阻断。16 个同时到期的目标各发送 1 次。网络超时不阻塞其他目标和独立写入，未知结果不自动重发。 |
| M2N-06 | 30 项通过。校验本机引用、实际收件范围、精确主机白名单与 HTTPS，拒绝查询串和重定向。请求只用核验过的地址快照，日志与响应不回显地址。 |
| M2N-07 | 29 项通过。飞书、钉钉和企业微信模拟成功、业务拒绝、无效响应和超时。固定时钟核对飞书与钉钉签名，HTTP 200 业务拒绝不计成功。 |
| M2N-08 | 25 项通过。SMTP 加密连接、认证失败、收件人拒绝、途中断开、主题清理、正文转义和释放连接均覆盖。首批独立安装包注册 5 类渠道。 |
| M2N-09 | 20 项通过。两版 6 个操作覆盖幂等、显式确认、脱敏、过期修订和关闭外发。并发同键测试仅模拟发送 1 次，测试消息不创建提醒，旧修订与换绑均拒绝。 |
| M2N-10 | 首批 17 项前端专项单测通过。两版 `/system` 均按本地别名配置订阅，可新增、编辑、停用。保存不发送，测试需另行确认。桌面权限保持独立。 |
| M2N-11 | 首批 4 项通知浏览器用例通过。两版 `/alerts` 可查看各目标尝试与原因。未知结果提示可能重复送达，确认后仅重试原目标，刷新显示最终结果。首批 V17 独立完成。 |
| M2N-12 | Telegram 14 项、Discord 13 项单测及 2 项跨渠道集成测试通过。新增 3 项前端单测与 4 项浏览器用例。移除一方凭据，另一方仍能接收合成内容。第二批 V17 已完成。7 类渠道均未验证真实送达。 |

## 3. 分批验收与回归

两批分别按 V17 留存 M5-02、M5-03 和 M5-04 中适用于本批的证据。第二批数字包含首批复跑，两行不能相加。全量联合验收留在 M5。

| 检查点 | 目标范围 | 后端专项与配置 | 前端单测 | 浏览器 | 独立安装包 |
| --- | --- | ---: | ---: | ---: | ---: |
| M2N-11 | Webhook、飞书、钉钉、企业微信、邮件 | 254 | 2,127 | 10 | 128 |
| M2N-12 | 首批加 Telegram 和 Discord | 292 | 2,130 | 36 | 160 |

- V06、V07、V11、V12。两批均验证外发关闭、隐私、进程停止、恢复、并发和失败隔离。SQLite 状态变更依次执行，网络请求在事务外按目标并行。最后一次准入期间撤销提醒或停用目标会阻断发送。第二批后端包含 226 项通知与迁移检查及 66 项配置检查。浏览器用例中有 8 项专测通知目标。
- 重试上限与准入分开核验。存储层在 30、60、300 秒分段退避后最多记录 4 次自动尝试。当前事件在 5 分钟后过期，连续限流的样本在第 390 秒到期复查时已失效，仅调用 3 次并转为 `SUPPRESSED`。外发无法保证收件人只收到一次。
- V08。两版 OpenAPI 与前端类型生成检查、类型检查、兼容 v1 和生产 v2 构建均通过。另有 140 项接口契约和投影检查、868 项研究、缓存、图表、迁移与生命周期回归通过。
- V16。两批均用 `pip wheel --no-deps --no-index --no-build-isolation` 构建，安装到空目录并用 `python -I -S` 加载安装包。验证不依赖 `app`、`flask` 或 `QuantDinger`，静态页面包含通知功能，连续升级两次均停在 `0033_external_delivery`。另在 `0031` → `0032` → `0033` 的迁移演练中核验兼容启动、在线备份和新增记录。

### 既有站内通知与私有回放

在 `06beefd36c4f` 的隔离副本上复现 12 个失败样本。测试原先在周五 16:00 激活计划，同时要求使用 15:00 的收盘证据。现有规则要求计划在该次收盘前生效。`f31e93411edd` 仅校正测试时序，将启用、审核及所需期初快照设在 10:00，仍在 16:00 评估证据。生产代码与业务断言未改。

站内通知相关用例首轮 218 项通过，另 4 项修正时序后通过，共 222 项。合并复跑包含这 4 项、7 项计划执行用例、90 项并发、回放、冻结数据和模拟交易用例，101 项全部通过。测试环境报告 `StarletteDeprecationWarning`，未影响断言。

## 4. 复验命令

在 `trade-plan-monitor` 根目录激活项目 Python 环境，使用已安装依赖与项目浏览器。以下是最终版本的定向回归，分组执行并为每组创建独立临时目录。部分冻结数据用例要求临时目录支持硬链接。

```powershell
New-Item -ItemType Directory -Force .pytest_cache | Out-Null
$base = ".pytest_cache/m2n-os-" + [guid]::NewGuid().ToString("N")
$cases = @(
    "tests/unit/test_external_render.py"
    "tests/integration/test_external_delivery_storage.py"
    "tests/integration/test_option2_migration.py"
    "tests/integration/test_external_scan.py"
    "tests/integration/test_external_admission.py"
    "tests/integration/test_external_recovery.py"
    "tests/unit/test_external_webhook.py"
    "tests/unit/test_external_bots.py"
    "tests/unit/test_external_email.py"
    "tests/integration/test_notification_targets.py"
    "tests/unit/test_option2_config.py"
    "tests/unit/test_config.py"
    "tests/unit/test_external_chat.py"
    "tests/integration/test_external_chat_delivery.py"
)
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short @cases

$base = ".pytest_cache/m2n-os-" + [guid]::NewGuid().ToString("N")
$cases = @(
    "tests/integration/test_openapi_snapshot.py"
    "tests/contract/test_a1_daily_route_projection.py"
    "tests/contract/test_a1_execution_open_projection.py"
    "tests/contract/test_buy_lifecycle_projection.py"
    "tests/contract/test_close_overview_api_projection.py"
    "tests/contract/test_confirmation_index_projection.py"
    "tests/contract/test_filled_route_stop_projection.py"
    "tests/contract/test_plan_buy_suspension_api_projection.py"
    "tests/contract/test_plan_calendar_projection.py"
    "tests/contract/test_plan_readiness_api_projection.py"
    "tests/contract/test_research_api_projection.py"
    "tests/contract/test_severe_risk_window_projection.py"
    "tests/contract/test_source_coverage_api_projection.py"
    "tests/contract/test_trade_monitoring_projection.py"
    "tests/contract/test_chart_api_projection.py"
    "tests/contract/test_report_api_projection.py"
    "tests/integration/test_market_linkage_api.py"
    "tests/integration/test_market_linkage_runtime.py"
    "tests/integration/test_backtest_service_contract.py"
    "tests/contract/test_notification_api_projection.py"
)
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short @cases

$base = ".pytest_cache/m2n-os-" + [guid]::NewGuid().ToString("N")
$cases = @(
    "tests/unit/research"
    "tests/integration/test_research_storage.py"
    "tests/integration/test_research_market_access.py"
    "tests/integration/test_research_snapshots.py"
    "tests/integration/test_research_cold_start.py"
    "tests/integration/test_cache_revision.py"
    "tests/integration/test_index_permission_process_restart.py"
    "tests/integration/test_lot_history_indexes.py"
    "tests/integration/test_native_fact_lookup_index.py"
    "tests/integration/test_plan_buy_suspension_storage.py"
    "tests/integration/test_source_coverage_migration.py"
    "tests/integration/test_sqlite_repositories.py"
    "tests/integration/test_plan_calendar_preparation.py"
    "tests/integration/test_production_certification_gate.py"
    "tests/integration/test_sqlite_backup.py"
    "tests/integration/test_runtime_lifecycle.py"
    "tests/integration/test_configured_ai_web.py"
    "tests/integration/test_packaging.py"
    "tests/unit/cache"
    "tests/integration/test_cache_lifecycle.py"
    "tests/integration/test_cache_sqlite.py"
    "tests/integration/test_cache_equivalence.py"
    "tests/integration/test_market_history.py"
    "tests/unit/test_indicators.py"
    "tests/unit/test_chart_history.py"
    "tests/integration/test_chart_series.py"
    "tests/integration/test_research_source_authority.py"
    "tests/integration/test_runtime_status_official_close.py"
    "tests/integration/test_unified_simulation_transactions.py"
    "tests/integration/test_official_close_extraction_flow.py"
    "tests/integration/test_workbench_plan_selection.py"
    "tests/integration/test_ai_provider_contract.py"
    "tests/integration/test_ai_browser_contract.py"
    "tests/integration/test_plan_extraction_diagnostics.py"
    "tests/unit/test_ai_output_truncation.py"
    "tests/unit/test_ai_provider_failure_diagnostics.py"
    "tests/unit/test_ai_timeout_diagnostics.py"
    "tests/unit/test_ai_timeout_budget.py"
    "tests/unit/test_ai_plan_drafting.py"
    "tests/integration/test_research_recovery.py"
    "tests/integration/test_research_reports.py"
)
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short @cases

$base = ".pytest_cache/m2n-os-" + [guid]::NewGuid().ToString("N")
$cases = @(
    "tests/integration/test_s3_notification_kill_restart.py"
    "tests/integration/test_plan_readiness_notification_service.py"
    "tests/integration/test_plan_readiness_notification_reads.py"
    "tests/integration/test_plan_readiness_notification_fulfillment.py"
    "tests/integration/test_plan_readiness_notification_races.py"
    "tests/integration/test_notification_delivery.py"
    "tests/integration/test_delivery_eligibility_storage.py"
    "tests/integration/test_delivery_admission.py"
    "tests/integration/test_plan_buy_suspension_notifications.py"
    "tests/integration/test_p3_notifications.py"
    "tests/integration/test_p2_risk_notifications.py"
    "tests/integration/test_p2_chain.py"
    "tests/integration/test_p3_chain.py"
)
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short @cases

$base = ".pytest_cache/m2n-os-" + [guid]::NewGuid().ToString("N")
$cases = @(
    "tests/integration/test_p2_api.py"
    "tests/integration/test_p2_frozen_workers.py"
    "tests/integration/test_p2_concurrency.py"
    "tests/integration/test_p2_replay.py"
    "tests/integration/test_p2_replay_mutations.py"
    "tests/integration/test_p2_simulation.py"
    "tests/integration/test_p3_concurrency.py"
    "tests/integration/test_p3_frozen_admission.py"
    "tests/integration/test_p3_replay.py"
    "tests/integration/test_p3_frozen_workers.py"
    "tests/integration/test_p3_replay_mutations.py"
)
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short @cases

python scripts/generate_frontend_types.py --check
Set-Location web
npm run type-check
npm run build:legacy-test
npm run build
npm test -- --run --reporter=dot
npm run test:e2e -- notification-targets.spec.ts alerts.spec.ts legacy-maintenance.spec.ts accessibility.spec.ts alert-recovery.spec.ts research-report.spec.ts condition-plan.spec.ts chart-series.spec.ts symbol-detail.spec.ts index-close-display.spec.ts
```
