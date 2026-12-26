# QuantDinger 方案二 · M2 AI 个股投研报告验收

[English](quantdinger-m2.md) · 2026-12-20（UTC+8）· 分支 `feat/quantdinger-m0-infrastructure` · 基线 `1abbc4a3d80f` · 实现 `2fd2928a2a47`

**M2-01 至 M2-06 均通过只读报告的本地验收。** Windows、Python 3.14.7、项目固定的 Chrome、临时 SQLite、合成行情及模拟模型。未连接用户业务库、真实行情、模型或消息渠道。生产开关保持默认关闭，未部署。额外运行的历史禁买用例单列在第 4 节。

## 1. 试用路径与边界

1. 在 `config/app.yaml` 配置可用的 AI 模型，将 `research.enabled` 设为 `true`，重启 Web 服务。需要历史日线时另开 `charts.enhanced_enabled`。
2. 打开 `/plans` 的“AI 个股投研”，输入沪深标的并准备资料。无需预先建计划。默认只读本地数据，允许向供应商补数需单独勾选。
3. 选择报告模型，预览省略项及完整请求。勾选本次同意并提交后，才会向模型发送数据，可能产生费用。`RECONFIRM_REQUIRED` 需要重新预览，`UNKNOWN` 表示发送后的结果不明，系统不会自动重发。
4. 在历史中选择具体报告，从引文回到证据，或定位到对应的日线。关闭研究并重启仍可回看。报告不写入计划，不发通知，不执行交易。M3 建议生成和 M4 草稿导入仍待开发。

![合成样本的报告、证据与历史行情](quantdinger-m2-report.png)

## 2. 逐项结果

| 任务 | 验收记录 |
| --- | --- |
| M2-01 | 46 项通过。覆盖 DeepSeek 与通用兼容模式、截断、空响应及传输异常。逐字节对比冻结正文和模拟出站请求。配置 ID 与修订 0 相同，模型、端点、参数、提示词或条款开关变化均会改变绑定。 |
| M2-02 | 14 项通过。提取优先，已领取未发送任务可恢复。写锁等待期间换模型、摘要变化或行情更正阻止发送，已发送中断进入 `UNKNOWN`。超时期间心跳可独立写库，回执落库失败时报告一同回滚。 |
| M2-03 | 42 项通过。周五收盘、周一采集样本覆盖 5/8，新鲜度 20%，`BUY/90` 降为 `HOLD/35`。复用原证据 ID、质量结果和时点。错误引用剔除，无依据或错类型价位、开空输出拒绝。 |
| M2-04 | 20 项通过。预览 0 次推理，并发同键确认仅发送 1 次，过期返回 409。游标翻页、重启回看、同股两版快照及图表逐项核对。连续回看 20 次，正文加载由 20 次降至 1 次，两组均核验版本 60 次，外部请求 0 次。 |
| M2-05 | 16 项工作台单测通过。新标的独立准备，换模型、摘要或标的清除确认，过期响应丢弃。刷新按任务号续查，关闭研究后暂停查询并保留历史阅读。会话不保存请求正文或同意状态。 |
| M2-06 | 4 项报告浏览器测试通过。用 89 根合成日线核对预览、显式选版、证据跳转和价位定位。错版拒画，关闭图表仍可读，未保存计划原文不变。360、820、1440 px 与 axe 检查通过。 |

## 3. 数据与故障验证

- **V01、V02、V05**　使用生产装配和空临时库，未授权补数时 SDK 调用 0 次。授权后只请求 `trade_cal`、`daily`、`adj_factor`。`POST /api/v1/research/report-previews` 保存最终请求及 `previewHash`。`POST /api/v1/research/reports` 核验 `previewId`、模型及快照后入队，模拟模型收到 1 次请求。请求中无仓位、成本、密钥。报告原始倾向与核验后结论分开，详情可重算 `reportHash`。
- **V06、V07、V08、V12**　`GET /api/v1/research/capabilities` 返回逐操作绑定。既有 `/api/v1/ai-runtime` 契约不变。任务串行使用提取容量，入队、恢复和发送前复核。发送前换模型进入 `RECONFIRM_REQUIRED`，发送 0 次。模拟传输超时、停机、迟到结果和写入失败，核对心跳、回执与只读边界。
- **V10**　浏览器样本 `001234.SZ` 截至 `2026-11-02`，收盘 13.41，成交量 181600。集成测试从样本复核预览、报告及证据的关联。另在 SQLite 中对同股行情更正前后各生成一份报告，重启后按 `snapshotId` 与 `seriesHash` 读取原版本，图表禁用时仍可读证据。

### V14、V15 · 同一份报告连续读取 20 次

| 内存缓存 | SQLite 版本查询 | 正文加载 | P95（ms） | Python 峰值（字节） | 外部请求 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 关闭 | 60 | 20 | 8.727 | 3291036 | 0 |
| 开启 | 60 | 1 | 5.388 | 3222787 | 0 |

本次两组响应的 SHA-256 均为 `7be4a6f5b6ea18c7fbd16daeb31bf6b25084babcdd3847ee30865b82ae059dbe`。每次新建报告的 ID 和时间会改变，应在同一轮内比较。用 SQLAlchemy 事件计数，`tracemalloc` 记录峰值。内存失效可绕过，版本查询失败返回 503。耗时和峰值仅描述本次运行。

## 4. V17 · 只读报告批次

范围为 M0、M1、M1C 和本次 M2，按 M5-02 至 M5-04 的适用部分执行。后端 4 组共 1106 项通过。此次未执行全仓所有测试。

| 检查 | 结果 |
| --- | --- |
| M2 专项 | 122 项通过，按 M2-01 至 M2-04 的顺序为 46、14、42、20 项。 |
| 关联回归 | 813 项通过，含提取、监控、交易、证据、缓存、图表、配置与恢复。 |
| 兼容 v1 和生产 v2 | 138 项通过。生成检查无差异，双语规范、OpenAPI 与 TypeScript 摘要一致。 |
| 正式收盘 | 33 项通过。就绪场景区分导航前 0 条和打开后 1 条连接。缺少目标日时窗口为空，阻断原因为 `DAILY_TARGET_BAR_MISSING`。只修正了旧测试前提。 |
| 前端 | 类型检查、兼容构建、生产构建和 114 个文件中的 2110 项单测通过。Chrome 中报告 4/4，其余关联用例 23/23，计划就绪 12/13。按用例去重后合计 39/40。 |
| 关闭与恢复 | 独立关闭研究、图表或缓存后复查读取。复跑在线备份、`0031_official_close_revocation` 至 `0032_research` 迁移和兼容重启。M2 无新增迁移。 |
| 独立安装包 | 离线构建 wheel，隔离安装，以 `python -I -S` 加载。无 `app`、`flask` 或 `QuantDinger` 依赖，静态资源可读，两次升级均到 `0032_research`。覆盖率 100%、50%、25% 的样本依次为 `BUY/90`、`HOLD/35`、`HOLD/35`。236 项通过，依赖生产 SDK 夹具的 1 项在专项中执行。安装包测试与上表重叠，单独计数。 |

### 历史禁买用例的兼容性

`plan-readiness.spec.ts` 的 `PBS real` 用例强制加载 `build/pbs/t12/a11/build.json` 指向的 11 月冻结页面。两次 `/api/v1/ai-runtime` 均返回 200。旧页面拒绝 `/api/v1/plan-versions` 中早于 M2 的 `activation` 字段，原文输入框保持禁用。原始结果记为失败。

另在临时副本按原隔离方式构建当前前端，禁用环境文件并排除 `package-python-web-distribution`，为 77 个文件生成独立摘要。在副本中仅将两处按钮定位从“确认一次模拟卖出100股”更新为“已在交易软件卖出，同步 100 股”。提取、审核、启用、跌破、反弹、模拟卖出和接替全部通过，耗时 38.5 秒。未替换原冻结包、清单或原用例，未将复验并入 39/40。

### 后续范围

M2N 多渠道通知、M3 建议、M4 导入、`0033` 迁移及 M5 联合演练待相应阶段验收。此记录覆盖本批本地只读路径，真实供应商的输出质量和成本仍待试点核对。

## 5. 分组复验命令

在 `trade-plan-monitor` 下激活项目虚拟环境，使用已安装的项目依赖与固定浏览器。原生测试需要本地硬链接权限。最后一条命令包含上面的历史用例，依赖其独立冻结包。

```powershell
$base = ".pytest_cache/m2-os-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q -s --tb=short tests/unit/research/test_provider.py tests/integration/test_research_recovery.py tests/unit/research/test_report.py tests/integration/test_research_reports.py
$base = ".pytest_cache/m2-os-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short tests/unit/research/test_verified_history.py tests/unit/research/test_series_store.py tests/unit/research/test_supplements.py tests/unit/research/test_evidence.py tests/integration/test_research_storage.py tests/integration/test_research_market_access.py tests/integration/test_research_snapshots.py tests/integration/test_research_cold_start.py tests/integration/test_cache_revision.py tests/integration/test_option2_migration.py tests/integration/test_index_permission_process_restart.py tests/integration/test_lot_history_indexes.py tests/integration/test_native_fact_lookup_index.py tests/integration/test_plan_buy_suspension_storage.py tests/integration/test_source_coverage_migration.py tests/integration/test_sqlite_repositories.py tests/integration/test_plan_calendar_preparation.py tests/integration/test_production_certification_gate.py tests/integration/test_sqlite_backup.py tests/integration/test_runtime_lifecycle.py tests/integration/test_configured_ai_web.py tests/integration/test_packaging.py tests/unit/research/test_qd_port.py tests/unit/research/test_cn_prompt.py tests/unit/cache tests/unit/test_option2_config.py tests/integration/test_cache_lifecycle.py tests/integration/test_cache_sqlite.py tests/integration/test_cache_equivalence.py tests/integration/test_market_history.py tests/unit/test_indicators.py tests/unit/test_chart_history.py tests/integration/test_chart_series.py tests/integration/test_research_source_authority.py tests/integration/test_runtime_status_official_close.py tests/integration/test_unified_simulation_transactions.py tests/integration/test_official_close_extraction_flow.py tests/integration/test_workbench_plan_selection.py tests/integration/test_ai_provider_contract.py tests/integration/test_ai_browser_contract.py tests/integration/test_plan_extraction_diagnostics.py tests/unit/test_ai_output_truncation.py tests/unit/test_ai_provider_failure_diagnostics.py tests/unit/test_ai_timeout_diagnostics.py tests/unit/test_ai_timeout_budget.py tests/unit/test_config.py tests/unit/test_ai_plan_drafting.py
$base = ".pytest_cache/m2-os-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short tests/integration/test_openapi_snapshot.py tests/contract/test_a1_daily_route_projection.py tests/contract/test_a1_execution_open_projection.py tests/contract/test_buy_lifecycle_projection.py tests/contract/test_close_overview_api_projection.py tests/contract/test_confirmation_index_projection.py tests/contract/test_filled_route_stop_projection.py tests/contract/test_plan_buy_suspension_api_projection.py tests/contract/test_plan_calendar_projection.py tests/contract/test_plan_readiness_api_projection.py tests/contract/test_research_api_projection.py tests/contract/test_severe_risk_window_projection.py tests/contract/test_source_coverage_api_projection.py tests/contract/test_trade_monitoring_projection.py tests/contract/test_chart_api_projection.py tests/contract/test_report_api_projection.py tests/integration/test_market_linkage_api.py tests/integration/test_market_linkage_runtime.py tests/integration/test_backtest_service_contract.py
$base = ".pytest_cache/m2-os-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short tests/integration/test_plan_readiness_browser_fixture.py::test_official_wait_preflight_uses_actual_composition_and_original_completion tests/integration/test_plan_readiness_browser_fixture.py::test_missing_required_prior_official_input_never_becomes_future_wait tests/integration/test_close_qfq_window.py
python scripts/generate_frontend_types.py --check
ruff check --output-format concise src/trade_plan_monitor/ai/composition.py src/trade_plan_monitor/ai/models.py src/trade_plan_monitor/ai/openai_compatible.py src/trade_plan_monitor/ai/provider.py src/trade_plan_monitor/research/adapter.py src/trade_plan_monitor/research/cn_prompt.py src/trade_plan_monitor/research/job_store.py src/trade_plan_monitor/research/jobs.py src/trade_plan_monitor/state/research_repository.py src/trade_plan_monitor/web/ai_service.py src/trade_plan_monitor/web/lifespan.py src/trade_plan_monitor/web/routers/research.py tests/contract/test_chart_api_projection.py tests/integration/test_openapi_snapshot.py src/trade_plan_monitor/research/model_binding.py src/trade_plan_monitor/research/report.py src/trade_plan_monitor/research/report_store.py src/trade_plan_monitor/web/research_lifecycle.py tests/contract/test_report_api_projection.py tests/integration/research_report_fixture.py tests/integration/test_research_recovery.py tests/integration/test_research_reports.py tests/unit/research/test_provider.py tests/unit/research/test_report.py tests/integration/test_plan_readiness_browser_fixture.py
Set-Location web
npm run type-check
npm run build:legacy-test
npm run build
npm test -- --run --reporter=dot
npm run test:e2e -- research-report.spec.ts condition-plan.spec.ts plan-library-versions.spec.ts ai-diagnostic-contract.spec.ts chart-series.spec.ts symbol-detail.spec.ts index-close-display.spec.ts
npm run test:e2e -- plan-readiness.spec.ts
```
