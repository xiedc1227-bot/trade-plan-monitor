# QuantDinger 方案二 · M1 数据准备与证据快照验收

[English](quantdinger-m1.md) · 2026-12-20（UTC+8）· 分支 `feat/quantdinger-m0-infrastructure` · 基线 `2bd422d7` · 实现 `af61fc401bc5` · 回归修正 `6642ff823160`

**M1-01 至 M1-06 全部通过。** 在 Windows、Python 3.14.7 下运行 106 项专项测试和 790 项相关回归。使用合成标的、模拟 SDK、临时 SQLite 库及备份副本。未调用真实行情、模型或消息渠道，未操作用户业务库。

## 1. 逐项验收

| 任务 | 测试文件 | 实测结果 |
|---|---|---|
| M1-01 | `test_research_storage.py` · `test_option2_migration.py` | 5 项通过。`0031_official_close_revocation` 备份副本升级到 `0032_research`，新增 5 张表。双入口重复启动，计划、模拟账本、提醒及升级后新增草稿、成交、回执和来源关联的数量与摘要均保留。 |
| M1-02 | `test_verified_history.py` · `test_research_market_access.py` | 24 项通过。沪深、休市、停牌、未发布收盘和缺因子均有验证。无 `_pipeline` 也可通过本代 `TushareRequestController` 按 `RequestPriority.BACKGROUND` 准备。缺权限、撤销及停机阻断取数或发布。 |
| M1-03 | `test_series_store.py` · `test_cache_revision.py` | 9 项通过。中间行、因子、日历及停牌更正随事务置脏，回滚不改头。修订与哈希比较阻止迟到重建覆盖，提交后失效 L1。进程中断可重建，固定哈希仍读原值。 |
| M1-04 | `test_supplements.py` | 41 项通过。导入 `research-supplement-v1` 样例，逐项诊断披露时间、期间、单位、关联性和重复来源。未知值留空，交易所冲突或带凭据的来源被拒绝。 |
| M1-05 | `test_evidence.py` | 11 项通过。`as_of` 与 `retrieved_at` 分存，前 20/60 日极值排除基准日并去重。周五收盘至周一采集样例为 5/8、20%、`HOLD/35`。无时点和未来证据不计分。 |
| M1-06 | `test_research_snapshots.py` · `test_research_cold_start.py` | 16 项通过。空库无计划时模拟 SDK 调用数依次为 0、3、0。覆盖幂等重放、409、重启、`UNKNOWN`、写入失败、跨日与更正竞态及旧快照回看。原日历另验 `PROVIDER` → `CACHE`。 |

## 2. 验收证据与边界

- **V01 / R09**　`research.enabled` 默认关闭。启用后，以 `001234.SZ` 在无启用计划的真实应用组合提交 `POST /api/v1/research/snapshots`。仅本地请求得到 `RESEARCH_HISTORY_MISSING`。显式 `allowFetch=true` 首次依次调用 `trade_cal`、`daily`、`adj_factor`，截止 `2026-09-07T15:00:00+08:00`。再次授权准备复用同一 `seriesHash`，分配新 `snapshotId`。阻断日线权限得到 `DAILY_BARS_BLOCKED_PERMISSION`，请求 0 次。
- **V02 / R02**　[周五样例](../../tests/fixtures/research/friday_close.json) 在 `2026-11-06T15:00:00+08:00` 收盘，`2026-11-09T09:00:00+08:00` 采集。证据 ID 与周五一致，覆盖率 62.5%，新鲜度 20%。`HOLD/35` 来自本地质量规则的合成输入。未预热的指标不填零。
- **V05 / V10 / V14 / R07**　更正中间日期因子后，本地重建使 `sourceRevision` 加 1，`seriesHash` 与 MA20 改变，原文档及摘要不变。更正基准因子后，缺少独立依据时禁止发布，显式授权重新取证后才恢复。计算后再次更正或等待写锁跨日时，任务以 `RESEARCH_SOURCE_CHANGED` 结束，不写入过时快照。
- **V16 / R08**　校验在线备份后在副本升级，新增 100 股模拟成交，持仓为 200 股。增加 1 份草稿、1 条站内回执和 1 条导入来源。关闭功能后用兼容版本从计划服务和监控入口分别启动两次，重放成交请求，未重复成交或投递。保留研究记录时拒绝破坏性降级。原库始终为 `0031_official_close_revocation`。
- **M1 范围**　取最近 800 天跨度的日历，最多 500 个已收盘交易日。未扩展 `stock_basic` 或 `suspend_d` 权限。名称和板块来自可核验补充资料，缺少时显式保留缺口。仅认可已有整日停牌依据，无法解释的缺行会阻断准备。增强图表、模型报告、外部通知和 `0033_external_delivery` 留待对应阶段。
- **F10 复验**　已核实日线之间存在缺口时，经用户授权，可在没有启用计划时通过 `DAILY_BARS` 控制器查询 `suspend_d`。仅认可已核实的整日停牌记录。盘中停牌、证据矛盾或最后收盘价缺失仍阻断发布。`allowFetch=false` 时不请求供应商。实际使用需具备供应商权限。

## 3. 接口、回归与复现

[双版本契约](../specifications/monitoring/SPEC-unified-plan.zh-CN.md) 增加 3 条路径和 8 个模式。提交需 `Idempotency-Key`，202 返回任务回执。用 `GET /api/v1/research/jobs/{jobId}` 获取 `resultId`，再用 `GET /api/v1/research/snapshots/{snapshotId}` 本地读取。任务派发前中断可恢复，派发后中断不自动重发。队列恢复故障不阻断监控启动。

| 验证组 | 通过 |
|---|---:|
| M1 专项 | 106 |
| 迁移、备份、日历、认证、运行时、配置、缓存与 M0 投研 | 427 |
| OpenAPI 与历史契约还原 | 111 |
| 前端契约、监控循环及运行状态 | 24 |
| 行情联动接口、运行时与回测契约 | 23 |
| 安装与 SDK 调用边界 | 205 |
| **以上 Python 分组总计** | **896** |
| Vitest / Playwright | 2064 / 2 |
| 独立 wheel 复测，单独计数 | 119 |

在 `2bd422d7` 复现了历史字段重复移除和收盘后才启用测试计划造成的失败。`6642ff823160` 保留原字段断言，由共享逻辑还原一次。联动样例改为 10:00 启用、16:00 评估，并按既有编辑器契约断言版本 5 至 10。生产交易逻辑未调整。历史 OpenAPI 和 TypeScript 摘要全部保留。

在 `trade-plan-monitor/` 激活虚拟环境后运行下列 PowerShell 命令。认证用例需要临时硬链接权限。Ruff、两版生成检查、类型检查和两次构建均通过。安装包复测从源码副本离线构建，在隔离目录安装，以 `python -I -S` 加载安装目录及依赖，检查前端资源、两次升级至 `0032_research` 和 `tests/unit/research`。未依赖上游源码。

```powershell
$base = ".pytest_cache/m1-os-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short tests/unit/research/test_verified_history.py tests/unit/research/test_series_store.py tests/unit/research/test_supplements.py tests/unit/research/test_evidence.py tests/integration/test_research_storage.py tests/integration/test_research_market_access.py tests/integration/test_research_snapshots.py tests/integration/test_research_cold_start.py tests/integration/test_cache_revision.py tests/integration/test_option2_migration.py
$base = ".pytest_cache/m1-regression-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short tests/integration/test_index_permission_process_restart.py tests/integration/test_lot_history_indexes.py tests/integration/test_native_fact_lookup_index.py tests/integration/test_plan_buy_suspension_storage.py tests/integration/test_source_coverage_migration.py tests/integration/test_sqlite_repositories.py tests/integration/test_plan_calendar_preparation.py tests/integration/test_production_certification_gate.py tests/integration/test_sqlite_backup.py tests/integration/test_runtime_lifecycle.py tests/integration/test_configured_ai_web.py tests/integration/test_packaging.py tests/unit/research/test_qd_port.py tests/unit/research/test_cn_prompt.py tests/unit/cache tests/unit/test_option2_config.py tests/integration/test_cache_lifecycle.py tests/integration/test_cache_sqlite.py tests/integration/test_cache_equivalence.py
$projections = Get-ChildItem tests/contract -Filter "test_*projection*.py" -File | Select-Object -ExpandProperty FullName
python -B -m pytest -p no:cacheprovider -q --tb=short tests/integration/test_openapi_snapshot.py @projections
python -B -m pytest -p no:cacheprovider -q --tb=short tests/integration/test_frontend_contract_promotion.py tests/integration/test_monitor_loop_contract.py tests/integration/test_runtime_status_routes.py
python -B -m pytest -p no:cacheprovider -q --tb=short tests/integration/test_market_linkage_api.py tests/integration/test_market_linkage_runtime.py tests/integration/test_backtest_service_contract.py
$base = ".pytest_cache/m1-sdk-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short tests/unit/test_package.py tests/unit/test_sdk_call_boundary.py tests/unit/test_current_day_business_sdk_boundary.py tests/unit/test_calendar_history_permission_sdk_boundary.py tests/integration/test_production_sdk_call_boundary.py
python -B scripts/generate_frontend_types.py --check
$changed = git diff --name-only 2bd422d7 6642ff823160 -- "*.py"
ruff check @changed
git diff --check 2bd422d7 6642ff823160
Set-Location web
npm run type-check
npm run build:legacy-test
npm run build
npm test -- --run --reporter=dot
npm run test:e2e -- condition-plan.spec.ts
```

本次为分组回归。既有 Starlette 测试客户端弃用、SQLite 表达式索引反射、隔离运行时 anyio 断言重写警告仍在。未重跑依赖私有历史资料的全部旧测试，背景见 [M0 验收记录](quantdinger-m0.zh-CN.md)。
