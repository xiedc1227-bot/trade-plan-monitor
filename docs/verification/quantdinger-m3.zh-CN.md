# QuantDinger 方案二 · M3 交易计划建议验收

[English](quantdinger-m3.md) · 2026-12-20（UTC+8）· 分支 `feat/quantdinger-m0-infrastructure` · 基线 `cae41e68774f` · 实现 `30ed5df82fb2`

**M3-01 至 M3-06 通过本地验收。** 首批接口只提供严重风险退出和观察提醒。普通买卖仅做隔离测试。使用临时 SQLite、合成行情和模拟模型，未连接真实模型、行情、消息服务或用户业务库，未部署。建议生成功能默认关闭。

## 1. 调用路径与边界

见[双版本接口说明](../specifications/monitoring/SPEC-unified-plan.zh-CN.md)和[配置示例](../../config/app.example.yaml)。本阶段交付后端与生成类型。工作台选择、提取结果核对和保存未启用草稿属于 M4。

1. 在已配置模型的环境中，`research.enabled` 与 `research.proposal_enabled` 同时开启并重启后才能创建建议。保留 `research.ordinary_rules_enabled=false`。提取要求 `ai.prompt_version=plan-extract-v14`、`ai.accept_ai_clause_treatments=true` 和可用模型。
2. 从 `GET /api/v1/research/capabilities` 获取 `PLAN_PROPOSAL` 绑定。将报告版本和 `GET /api/v1/simulation-position-inventory` 的当前模拟账本信息提交到 `POST /api/v1/research/plan-inputs`。服务端在同一 SQLite 事务复用账本和启用状态的读取逻辑。`asOfTradeDate` 只提供日历和可卖量上下文。
3. 核对每个价位的证据、用途和取整差额。向 `POST /api/v1/research/plan-inputs/{inputId}/confirm` 提交完整保留及排除集合。准备和确认均不会发送模型请求。改选须从最新输入开始。核对 `requestBody` 后使用新的 `inputId`、`inputHash`、`previewHash` 和模型绑定提交 `POST /api/v1/research/proposals`。此操作可能产生模型费用。每次写入需 `Idempotency-Key`。
4. 在 `GET /api/v1/research/jobs/{jobId}` 查询任务，按 `resultId` 读取 `GET /api/v1/research/proposals/{proposalId}`。`RECONFIRM_REQUIRED` 要求重新确认。`UNKNOWN` 不自动重发。用 `EXTRACT_PLAN` 绑定及 `proposalHash` 调用 `POST /api/v1/research/proposals/{proposalId}/prepare-import`。只返回 `importId`、A 段原文 `sourceText` 和原始 UTF-8 字节的 `sourceHash`。不提取、不保存、不启用、不改仓、不发通知。
5. 停止提交新请求，核对在途结果，关闭 `research.proposal_enabled` 并安全重启。保留研究表、投研报告与历史建议。复用现有 `0033_external_delivery` 数据库，无新增迁移。

## 2. 逐项验收

| 任务 | 结果 |
| --- | --- |
| M3-01 | 28 项通过。真实 SQLite 读数与模拟持仓和启用状态接口一致。已登记含零仓，手填不登记，未知可卖量不补值。旧修订、超限数量及 `UNSUPPORTED` 均被阻止。 |
| M3-02 | 19 项通过。安装包可加载 `cn-daily-plan-v1`。复核前 20、60 日同基准结构、第二类依据、分以下取整及差额。质量降级仅保留提醒，零仓无卖出。 |
| M3-03 | 42 项通过。`proposal-choices-v1` 仅接受确认子集或空选择。伪造价格、重复引用、越权动作、错股数及备注夹带的交易指令均拒收。出站不含成本和排除项。 |
| M3-04 | 19 项通过。A 与 `5.2` 逐字一致，`close_plan_proof` 和模拟 v14 提取核对 4 个数量、3 个价位及前 5 日均量 × 1.5。等值均不触发，B 含标题最多 5 行。空选择禁止带入。 |
| M3-05 | 62 项集成测试通过。并发确认仅 1 个子版本，重复提交只派发 1 次。409、422 均不触发新派发。复核缓存命中、模型变更、未知结果及账本和启用修订。完整 v14 提示词超限 1 字即阻断，仅带入 A。 |
| M3-06 | 30 项通过。验证空、半、满机动仓、首笔整单模拟成交、开盘上限、风险优先与退出后禁买。普通规则独立测试，未接生产入口。两笔开盘上限的标准 v14 往返仍由 M4-06 验收。 |

## 3. 关键判断与复验结果

- **V02、V04、V07**　[版本化模板](../../src/trade_plan_monitor/research/templates/cn-daily-plan-v1.txt)规定辅助证据选择参数。同向均线或布林轨与结构价偏差不超过 1%，或结构价距收盘约为 0.5、1、2 倍 ATR14，允许偏差 0.1 倍 ATR14。该参数用于限制候选，未评估实盘效果。模型只收到结构化报告摘录、必要数量和保留项。`researchNote` 限定为预设定性短句或空串，以免用中文数字夹带价格、股数或指令。
- **V03**　使用 `5.2` 的合成样本。`1125`、`1230`、`1588` 分相等时均不触发。收盘 `1589` 分、过去 5 日均量 `1000` 时，成交量 `1499` 不触发，`1500` 触发。模拟提取返回的草稿仅用于内存中的条件核对。
- **V05、V06、V08**　同股新输入取代旧输入。持仓先卖后买回相同数量、启用后停用、报告读取损坏、行情修订、换模型、重新选择及结果迟到均不能绕过复核。模拟端核对请求字节。固定供应商 ID 和修订 0，重启换模型后旧请求发送 0 次。v12、条款关闭、建议关闭或提取预算不足均不能带入。
- **V09**　上限 1800 股、核心仓 600 股。空机动仓两笔各 600 股，第二笔依赖首笔整单模拟成交。半仓最多再买 600 股，可减仓。满仓只减仓或保护。现有 [`check_daily_entry_routes`](../../src/trade_plan_monitor/domain/unified_plan_models.py) 仅支持特定首笔 A1 路径的 `execution_open_max_fen`。M4-06 需补齐第二笔约束并验证标准 v14 提取、保存和执行全程。当前即使手动开启普通规则配置，建议接口也不会生成普通买卖。

### 回归范围

| 范围 | 通过 |
| --- | ---: |
| M3 专项，138 项单测、62 项集成 | 200 |
| 投研、模型、收盘提取、迁移和模拟交易 | 175 |
| 研究基础、缓存、图表、通知、交易生命周期和打包 | 544 |
| 双版本接口投影 103 项、OpenAPI 快照 16 项 | 119 |
| 前端单测，115 个文件 | 2,130 |
| 既有报告、工作台、图表、通知及可访问性浏览器回归 | 28 |

独立安装包复跑上述 200 项专项，全部通过，不重复计数。使用 `pip wheel --no-deps --no-index --no-build-isolation` 在临时副本构建，安装到空目录，`python -I -S` 仅加入安装目录、测试和已安装依赖，确认不依赖 `app`、`flask`、`QuantDinger` 或仓库 README。模板 SHA-256 为 `9f541aa47ccc2019d873b5dc1562b44b8c00a555cb2313372b2ae69f56571789`。类型检查、v1 和 v2 构建、Ruff 检查均通过。测试环境报告 `StarletteDeprecationWarning`，独立包额外报告 `PytestAssertRewriteWarning`，均未影响断言。

## 4. 复验命令

在 `trade-plan-monitor` 根目录激活项目 Python 环境，使用已安装依赖和项目浏览器。认证和回放回归要求测试临时目录允许创建硬链接。沙箱首次限制该操作，随后在允许硬链接的独立临时目录中完整复跑两组回归。

```powershell
New-Item -ItemType Directory -Force .pytest_cache | Out-Null
$base = ".pytest_cache/m3-run-" + [guid]::NewGuid().ToString("N")
$cases = @(
    "tests/unit/research/test_plan_inputs.py"
    "tests/unit/research/test_candidates.py"
    "tests/unit/research/test_proposal.py"
    "tests/unit/research/test_render.py"
    "tests/unit/research/test_ordinary_rules.py"
    "tests/integration/test_research_confirmation.py"
    "tests/integration/test_research_proposals.py"
    "tests/integration/test_research_position_revision.py"
)
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short @cases

$base = ".pytest_cache/m3-run-" + [guid]::NewGuid().ToString("N")
$cases = @(
    "tests/integration/test_research_recovery.py"
    "tests/integration/test_research_reports.py"
    "tests/integration/test_configured_ai_web.py"
    "tests/integration/test_official_close_extraction_flow.py"
    "tests/unit/test_official_close_extraction.py"
    "tests/integration/test_m10_buy_rehearsal.py"
    "tests/integration/test_research_storage.py"
    "tests/integration/test_research_snapshots.py"
    "tests/integration/test_research_cold_start.py"
    "tests/integration/test_research_source_authority.py"
    "tests/integration/test_research_market_access.py"
    "tests/integration/test_option2_migration.py"
    "tests/integration/test_cache_equivalence.py"
    "tests/integration/test_ai_provider_contract.py"
    "tests/integration/test_ai_browser_contract.py"
    "tests/integration/test_cache_revision.py"
)
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short @cases

$base = ".pytest_cache/m3-run-" + [guid]::NewGuid().ToString("N")
$cases = @(
    "tests/unit/research/test_cn_prompt.py"
    "tests/unit/research/test_evidence.py"
    "tests/unit/research/test_provider.py"
    "tests/unit/research/test_qd_port.py"
    "tests/unit/research/test_report.py"
    "tests/unit/research/test_series_store.py"
    "tests/unit/research/test_supplements.py"
    "tests/unit/research/test_verified_history.py"
    "tests/unit/test_option2_config.py"
    "tests/unit/test_config.py"
    "tests/integration/test_packaging.py"
    "tests/integration/test_runtime_lifecycle.py"
    "tests/integration/test_cache_lifecycle.py"
    "tests/integration/test_cache_sqlite.py"
    "tests/integration/test_chart_series.py"
    "tests/integration/test_workbench_plan_selection.py"
    "tests/integration/test_unified_simulation_transactions.py"
    "tests/integration/test_notification_targets.py"
    "tests/integration/test_external_admission.py"
    "tests/integration/test_external_recovery.py"
    "tests/integration/test_external_scan.py"
    "tests/unit/test_source_tranches.py"
    "tests/unit/test_a1_execution_open_contract.py"
    "tests/integration/test_a1_execution_session_open.py"
    "tests/integration/test_a1_alternate_route_lifecycle.py"
    "tests/integration/test_filled_route_stop.py"
    "tests/unit/test_buy_lifecycle_contract.py"
    "tests/unit/test_plan_buy_suspension_enforcement.py"
)
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short @cases

$projections = Get-ChildItem tests/contract -Filter 'test_*projection.py' -File | Select-Object -ExpandProperty FullName
python -B -m pytest -p no:cacheprovider -m "not live" -q @projections
python -B -m pytest -p no:cacheprovider -m "not live" -q tests/integration/test_openapi_snapshot.py
python scripts/generate_frontend_types.py --check
Set-Location web
npm run type-check
npm run build:legacy-test
npm run build
npm test -- --run --reporter=dot
npm run test:e2e -- research-report.spec.ts condition-plan.spec.ts chart-series.spec.ts symbol-detail.spec.ts legacy-maintenance.spec.ts notification-targets.spec.ts accessibility.spec.ts
```
