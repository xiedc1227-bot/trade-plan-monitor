# 方案二 · M5 发布说明与联合验收

2026-12-20 (UTC+8) · `feat/quantdinger-m0-infrastructure` · `834d7c1561c4` → `08df9e4165e0`

**离线验收通过。** 本次交付单应用安装包、6 个按权限采集的资料接口、跨重启时效检查、双版本读写回归及回退工具。研究、建议、普通交易规则、增强图表、补数、外发和 L1 默认关闭。真实调用与部署尚未验证，见[独立试点登记](option2-pilots.zh-CN.md)。

## 1. 交付范围和版本

| 项目 | 验收结果 |
|---|---|
| M5-01 · `a37c2b22f7ae` | [数据源](option2-sources.zh-CN.md)及相关回归 235 项、恢复与 SDK 边界 88 项通过。权限拒绝按接口隔离。无需新迁移。 |
| M5-02 · `7a12e658fe5c` | 重新生成后无差异。121 项契约、2 项双向交接、2181 项前端单测、类型检查及两版构建通过。 |
| M5-03 · `d7c5ee1d66fa` | 并发报告冷读首次发现正文加载 2 次。修复发布前的重复加载并保留失败重试。124 项专项、121 项契约复查和 40 项浏览器用例通过。 |
| M5-04 · `08df9e4165e0` | [回退演练](../operations/option2.zh-CN.md)使用历史包与现场包各通过 14 项。校验迁移链和两个启动入口。 |
| M5-05 | 重新汇总清单指定的后端用例，1400 项通过。当前安装包另跑 12 项通过。各组存在重叠，不能相加。 |

Windows · Python `3.14.7` · pytest `9.1.1` · FastAPI `0.141.1` · SQLAlchemy `2.0.52` · Node.js `24.13.1` · npm `11.8.0` · Vue `3.5.41` · Playwright `1.62.1` · Chrome `157.0.8103.6`.

`trade_plan_monitor-0.1.0-py3-none-any.whl` · `2601341` bytes · SHA256 `4b4bae412d04f79626aabb94559bcb570212d5875467a31ae8c8688628308ea2`

该摘要只标识本次构建。安装包包含生产 v2 网页、迁移、模板和移植代码，依赖由 `pyproject.toml` 声明。历史 wheel 和本地构建产物均未提交。测试从隔离安装目录加载模块，无需上游源码。旧版 0031 程序禁止直接打开升级后的数据库。

## 2. 逐项证据

全部使用合成数据、临时 SQLite、模拟 SDK、模型传输和通知目标。草稿验收止于 `DRAFT`。模拟成交用例在另一个隔离场景显式操作。

| 编号 | 结果与定位 |
|---|---|
| V01 | [安装包测试](../../tests/integration/test_research_import.py)从空库完成报告、建议、提取和草稿。未授权调用 0 次。授权后 `trade_cal`、`daily`、`adj_factor` 各 1 次，复读 0 次。原日历 `PROVIDER` → `CACHE`。 |
| V02 | [证据](quantdinger-m1.zh-CN.md)和[报告](quantdinger-m2.zh-CN.md)覆盖沪深输入、停牌、缺因子、未发布收盘及未来或无关公告。周五到周一覆盖 5/8，新鲜度 20%，降为 `HOLD/35`。不补造时点、价位或二次快照。 |
| V03 | [建议](quantdinger-m3.zh-CN.md)只将 A 段带入 v14，核对 3 条规则、4 个数量。11.25 和 15.88 元相等时不触发。前 5 日均量 1000 时，1499 未达标，1500 达标。 |
| V04 | [工作台](quantdinger-m4.zh-CN.md)拦截错引、截断、数量放大 100 倍、超限、漏项、反向比较和误卖核心仓。区分零仓、未登记和不支持。未确认或全排除时不发模型。 |
| V05 | [确认](../../tests/integration/test_research_confirmation.py)并发只保留一个版本，旧摘要返回 409。换股、换版、仓位或收盘变化使旧建议只读。相同键未重复写草稿。固定 ID 和修订 0 下换模型，重启重发 0 次。 |
| V06 | [联合故障](../../tests/integration/test_option2_isolation.py)中，补数与模型同时阻塞。心跳推进至修订 2，监控只产生 1 个站内事件。500 股整单模拟成交重放不重复入账。超时保留 `UNKNOWN`，重启后报告可读。 |
| V07 | 捕获日志、模拟请求及响应。私有成本、密钥、券商信息和未选上下文未越界。研究、建议、提取和保存不启用、不改仓。 |
| V08 | [双向交接](../../tests/integration/test_option2_profiles.py)覆盖 v1 → v2 → v1 和反向。关闭研究保留原计划、回执和手工流程。v12、禁用条款或模型不可用时拒绝带入。 |
| V09 | [普通交易](../../tests/integration/test_research_ordinary_flow.py)核对空仓、半仓、满机动仓和未知成交，首笔依赖、开盘上限、风险优先及退出后禁买均通过。 |
| V10 | [图表](quantdinger-m1c.zh-CN.md)按 `seriesHash` 核对行情、指标、缩放、断档、预热、分钟图及表格。只保留 `ta-v1`，同版重复拒绝。5 分钟含预热 10000 根通过，10001 根返回 422 `CHART_WINDOW_TOO_LARGE`。 |

| V11 | [多目标投递](quantdinger-m2n.zh-CN.md)在一个目标失败时保留已成功目标。超时、重启、换绑和 `RETRY_WAIT` 不误投，历史事件、无准入和关闭状态发送 0 次。 |
| V12 | [浏览器隔离](../../web/tests/e2e/option2-isolation.spec.ts)验证两版手工输入和历史图。研究、图表及外发分别关闭可回退。回测、浏览、研究和生成草稿无外发。 |
| V13 | 容量 2 的 A、B、A、C 淘汰 B。每种资源 10 路同键并发仅加载 1 次。取消、异常和失效不污染后读。[真实适配器与模拟响应](../../tests/integration/test_cache_sqlite.py)验证公告第 899 秒重启，再过 1 秒失效，历史外部请求 0 次。公司与财务第 86400 秒失效。 |
| V14 | [修订对照](../../tests/integration/test_option2_cache.py)在条数和末日不变时更正中间复权因子。回滚保留原图，脏版阻断，迟到建议不能带入。新图 MA20 变化，历史图和报告不变。重启复核一致。 |
| V15 | 第 3 节逐项核对。L1 故障可旁路，SQLite 修订核验失败返回 503。带入资格逐次复核。 |
| V16 | [迁移](../../tests/integration/test_option2_migration.py)在隔离副本依次验证 0031 → 0032 → 0033。比对 20 张业务表、5 张研究表及 3 张投递表的数量、主键、哈希和来源。草稿、100 股模拟成交、200 股持仓与回执保留，重复投递 0 次。 |
| V17 | [分批记录](option2-pilots.zh-CN.md)保留各批前置和离线检查。全量结果单独记录于此。未授权的试点均未执行。 |

**本轮浏览器截图** · v2 在模型返回未知状态后保留历史报告，补数授权框未选中。

![模型超时后的投研面板](option2-model-timeout.png)

既有截图供对照 · [K 线](quantdinger-m1c-daily.png) · [技术指标](quantdinger-m1c-studies.png) · [报告](quantdinger-m2-report.png) · [通知目标](quantdinger-m2n-system.png) · [提醒](quantdinger-m2n-alerts.png)

## 3. 缓存对照与评审追踪

同一 SQLite 样本每组连续读 20 次，包含首次冷读。P95 取排序后第 19 个值。峰值为 `tracemalloc` 相对基线的增量。核验列只计序列头或文档摘要查询。外部连接和模型调用均为 0。每组哈希包含该次运行的标识，跨次运行仅比较同组开关结果。

| 资源 | L1 | 正文加载 | 核验 | 首次 ms | P95 ms | 峰值 bytes | 响应 SHA256 |
|---|---|---:|---:|---:|---:|---:|---|
| chart | off | 20 | 140 | 75.472 | 29.205 | 1431129 | `d60d85bc6bfacd3ab1c4bbd62fad066902fca975f86c923d576782dea9b43c4a` |
| chart | on | 1 | 140 | 78.232 | 17.993 | 1475249 | `d60d85bc6bfacd3ab1c4bbd62fad066902fca975f86c923d576782dea9b43c4a` |
| report | off | 20 | 60 | 313.732 | 8.125 | 3159697 | `25a08ed4669dff8ca34f252cd4d9aea1c7e7742b92db904b88303c2bdffc9914` |
| report | on | 1 | 60 | 307.409 | 5.444 | 3169022 | `25a08ed4669dff8ca34f252cd4d9aea1c7e7742b92db904b88303c2bdffc9914` |
| proposal | off | 20 | 60 | 34.657 | 34.657 | 982920 | `96f811ad4dc2a30f39262caee72505b235a36e9ef540da8842bb493e36695736` |
| proposal | on | 1 | 60 | 33.316 | 37.881 | 933272 | `96f811ad4dc2a30f39262caee72505b235a36e9ef540da8842bb493e36695736` |

建议正文加载减少，但建议 P95 从 34.657 ms 增至 37.881 ms。当前权限、仓位、收盘与输入仍需核验。单机样本不能证明所有请求更快或更省内存，L1 保持默认关闭。

| 评审项 | 证据与用例 |
|---|---|
| R01 | V04、V06、V07 · `test_unified_simulation_transactions.py` / `test_option2_isolation.py` |
| R02 | V02 · `test_evidence.py` / `test_providers.py` |
| R03 | V02, V04 · `test_cn_prompt.py` / `test_report.py` |
| R04 | V04, V05 · `test_research_confirmation.py` / `test_research_proposals.py` |
| R05 | V05, V06, V08 · `test_research_recovery.py` / `test_research_import.py` |
| R06 | V11, V12 · `test_external_admission.py` / `test_external_recovery.py` |
| R07 | V14, V15 · `test_cache_revision.py` / `test_option2_cache.py` |
| R08 | V16 · `test_option2_migration.py` / `option2_compat.py` |
| R09 | V01, V02 · `test_research_cold_start.py` / `test_plan_calendar_preparation.py` |
| R10 | V10 · `test_chart_history.py` / `test_chart_series.py` |
| R11 | V13–V17 · `test_cache_sqlite.py` / `test_option2_cache.py` / `test_option2_migration.py` / `option2-pilots.md` |

<a id="commands"></a>
## 4. 复验命令

从项目根目录运行 PowerShell，使用已安装开发依赖的 `.venv`，确保测试环境能在临时目录创建硬链接。前端需事先安装锁定依赖和固定浏览器。每次独立检查前确认工作区状态。

### M5-02 · 双版本接口和前端

```powershell
.\.venv\Scripts\python.exe -B scripts/generate_frontend_types.py
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$projections = Get-ChildItem tests/contract -Filter 'test_*projection.py' -File | Select-Object -ExpandProperty FullName
.\.venv\Scripts\python.exe -B scripts/generate_frontend_types.py --check
if ($LASTEXITCODE) { exit $LASTEXITCODE }
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -m "not live" -q --tb=short @projections tests/integration/test_openapi_snapshot.py
git diff --exit-code HEAD -- openapi.json openapi.runtime-status.json web/src/api/generated.ts web/src/api/generated-runtime-status.ts
Set-Location web
npm run type-check
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm run build:legacy-test
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm run build
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm test -- --run --reporter=dot
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm run test:e2e -- research-report.spec.ts condition-plan.spec.ts chart-series.spec.ts symbol-detail.spec.ts legacy-maintenance.spec.ts notification-targets.spec.ts accessibility.spec.ts research-import.spec.ts alerts.spec.ts index-close-display.spec.ts option2-isolation.spec.ts --output=../.tmp/m5-playwright-recheck
Set-Location ..
```

### M5-01 / M5-03 / M5-05 · 数据、故障和联合回归

依次运行资料与权限回归、恢复回归、带测量输出的专项和最后的联合组。联合组去除重复选择，迁移、备份和接口投影另列。排除 `live`。

```powershell
function Invoke-OptionTwoChecks([string[]]$Cases) {
    $base = ".pytest_cache/m5-run-" + [guid]::NewGuid().ToString("N")
    .\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short @Cases
    if ($LASTEXITCODE) { throw "Option 2 regression failed" }
}
Invoke-OptionTwoChecks -Cases @(
    "tests/unit/research/test_providers.py"
    "tests/unit/research/test_supplements.py"
    "tests/unit/test_option2_config.py"
    "tests/integration/test_research_market_access.py"
    "tests/integration/test_research_snapshots.py"
    "tests/integration/test_research_reports.py"
    "tests/integration/test_research_import.py"
    "tests/integration/test_cache_sqlite.py"
    "tests/integration/test_research_supplement_access.py"
    "tests/integration/test_index_permission_scope_migration.py"
    "tests/integration/test_index_permission_process_restart.py"
)
Invoke-OptionTwoChecks -Cases @(
    "tests/integration/test_runtime_recovery_storage.py"
    "tests/unit/test_request_recovery_admission.py"
    "tests/integration/test_production_sdk_call_boundary.py"
    "tests/unit/test_permission_reservation_ack.py"
)
Invoke-OptionTwoChecks -Cases @(
    "-s"
    "tests/unit/cache"
    "tests/integration/test_option2_cache.py"
    "tests/integration/test_option2_isolation.py"
    "tests/integration/test_s3_notification_kill_restart.py"
    "tests/integration/test_option2_profiles.py"
    "tests/integration/test_research_import.py"
    "tests/integration/test_research_proposals.py"
    "tests/integration/test_research_reports.py"
)
Invoke-OptionTwoChecks -Cases @(
    "tests/unit/cache"
    "tests/unit/test_option2_config.py"
    "tests/integration/test_cache_sqlite.py"
    "tests/integration/test_cache_revision.py"
    "tests/integration/test_cache_lifecycle.py"
    "tests/integration/test_cache_equivalence.py"
    "tests/integration/test_packaging.py"
    "tests/integration/test_runtime_lifecycle.py"
    "tests/integration/test_configured_ai_web.py"
    "tests/integration/test_research_storage.py"
    "tests/integration/test_research_market_access.py"
    "tests/integration/test_research_snapshots.py"
    "tests/integration/test_research_cold_start.py"
    "tests/integration/test_plan_calendar_preparation.py"
    "tests/integration/test_production_certification_gate.py"
    "tests/integration/test_research_recovery.py"
    "tests/integration/test_research_reports.py"
    "tests/integration/test_research_confirmation.py"
    "tests/integration/test_research_proposals.py"
    "tests/integration/test_research_position_revision.py"
    "tests/unit/research"
    "tests/integration/test_official_close_extraction_flow.py"
    "tests/integration/test_m10_buy_rehearsal.py"
    "tests/integration/test_research_import.py"
    "tests/integration/test_research_ordinary_flow.py"
    "tests/unit/test_indicators.py"
    "tests/unit/test_chart_history.py"
    "tests/integration/test_chart_series.py"
    "tests/unit/test_external_render.py"
    "tests/integration/test_external_delivery_storage.py"
    "tests/integration/test_external_scan.py"
    "tests/integration/test_external_admission.py"
    "tests/integration/test_external_recovery.py"
    "tests/unit/test_external_webhook.py"
    "tests/unit/test_external_bots.py"
    "tests/unit/test_external_email.py"
    "tests/integration/test_notification_targets.py"
    "tests/unit/test_config.py"
    "tests/unit/test_external_chat.py"
    "tests/integration/test_external_chat_delivery.py"
    "tests/integration/test_option2_cache.py"
    "tests/integration/test_option2_isolation.py"
    "tests/unit/test_official_close_extraction.py"
    "tests/integration/test_research_source_authority.py"
    "tests/integration/test_ai_provider_contract.py"
    "tests/integration/test_ai_browser_contract.py"
    "tests/integration/test_current_plan_api.py"
    "tests/integration/test_workbench_plan_selection.py"
    "tests/integration/test_unified_simulation_transactions.py"
    "tests/unit/test_source_tranches.py"
    "tests/unit/test_a1_execution_open_contract.py"
    "tests/integration/test_a1_execution_session_open.py"
    "tests/integration/test_a1_alternate_route_lifecycle.py"
    "tests/integration/test_filled_route_stop.py"
    "tests/unit/test_buy_lifecycle_contract.py"
    "tests/unit/test_plan_buy_suspension_enforcement.py"
    "tests/integration/test_research_supplement_access.py"
    "tests/integration/test_index_permission_scope_migration.py"
    "tests/integration/test_index_permission_process_restart.py"
    "tests/integration/test_runtime_recovery_storage.py"
    "tests/unit/test_request_recovery_admission.py"
    "tests/integration/test_production_sdk_call_boundary.py"
    "tests/unit/test_permission_reservation_ack.py"
    "tests/integration/test_s3_notification_kill_restart.py"
    "tests/integration/test_option2_profiles.py"
)
```

并发专项另行复跑 4 轮，每轮 4 项均通过。

```powershell
1..4 | ForEach-Object {
    $base = ".pytest_cache/m5-run-" + [guid]::NewGuid().ToString("N")
    .\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short tests/integration/test_option2_cache.py::test_ten_parallel_cold_reads_share_one_load_and_recover_memory_fault tests/unit/cache/test_singleflight.py::test_join_completed_load_before_first_waiter_can_publish
    if ($LASTEXITCODE) { throw "Concurrent load regression failed" }
}
```

### M5-04 / M5-05 · 安装包与回退

历史安装包在单独的 PowerShell 会话按[运维指南第 4 节](../operations/option2.zh-CN.md)设置 4 个环境变量并校验 SHA256。另开未设置这些变量的会话，在生产网页构建完成后运行以下命令。首条命令在临时目录构建、安装并启动当前包。`-I -S` 禁用用户站点和自动加载的路径配置，显式加入安装目录、虚拟环境依赖与用于导入测试的项目根目录。

```powershell
$base = ".tmp/m5-release-" + [guid]::NewGuid().ToString("N").Substring(0,10)
Write-Output $base
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q -s --tb=short tests/integration/test_option2_migration.py tests/integration/test_sqlite_backup.py
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$wheel = Get-ChildItem -Path $base -Recurse -Filter "trade_plan_monitor-*.whl" -File
if ($wheel.Count -ne 1) { throw "Expected one current wheel" }
Get-FileHash -Algorithm SHA256 -LiteralPath $wheel.FullName | Select-Object -ExpandProperty Hash
$install = Join-Path $wheel.DirectoryName "install"
$probe = @'
import sys, sysconfig
from pathlib import Path
from uuid import uuid4
sys.path[:0] = [sys.argv[1], sysconfig.get_path("purelib"), str(Path.cwd())]
import pytest, trade_plan_monitor
from trade_plan_monitor.research.providers import normalize
root = Path(trade_plan_monitor.__file__).resolve()
assert root.is_relative_to(Path(sys.argv[1]).resolve()), root
print(root)
raise SystemExit(pytest.main([
    "-q", "-m", "not live", "-p", "no:cacheprovider", "--tb=short",
    "--basetemp=.pytest_cache/m5-wheel-" + uuid4().hex,
    "tests/integration/test_research_import.py::test_production_composition_cold_start_to_draft",
    "tests/integration/test_option2_profiles.py",
    "tests/integration/test_research_supplement_access.py",
]))
'@
.\.venv\Scripts\python.exe -I -S -B -c $probe $install
```

### 限制与待验证项

- 本次覆盖任务清单指定路径及相邻回归。项目历史数据归档的缺失记录见 [M0 基线](quantdinger-m0.zh-CN.md)。本轮未把未执行的全仓用例计为通过。
- Starlette 的 `TestClient` 对 `httpx` 发出弃用警告。当前锁定版本仍可运行。
- 真实行情和资料权限、模型输出质量、七类渠道的供应商回执和收件人确认、生产环境性能及生产部署均未验证。未改动用户业务数据库。
