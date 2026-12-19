# QuantDinger 方案二 · M1C 增强图表与技术指标验收

[English](quantdinger-m1c.md) · 2026-12-20（UTC+8）· 分支 `feat/quantdinger-m0-infrastructure` · 基线 `3264adf8bc0c` · 实现 `3ffb7b5160a2`

**M1C-01 至 M1C-06 全部通过。** 在 Windows、Python 3.14.7 和项目固定的 Chrome 上使用合成行情、临时 SQLite、模拟 SDK 和浏览器接口样本。未读写用户业务库，未调用真实行情、模型或外发渠道。此次为本地分组验收，未部署或开启生产开关。

## 1. 逐项验收

| 任务 | 主要证据 | 实测结果 |
|---|---|---|
| M1C-01 | `test_indicators.py` · `test_chart_history.py` | 20 项通过。日线与研究共用固定起点指标，先计算再裁剪，重叠点完全相同。5 分钟按 `ta-v1` 过滤后限量，转换后检查时间严格递增。1 分钟仅提供原价和股数，缺口不补值。 |
| M1C-02 | `test_chart_series.py` · `test_chart_api_projection.py` | 18 项接口集成测试通过，另验两版契约。错股或不存在的快照返回 404。5 分钟含预热 10000 根通过，10001 根返回 422 和 `CHART_WINDOW_TOO_LARGE`。旧 `/bars` 不变。 |
| M1C-03 | `chartHistory.spec.ts` | 14 项通过。十进制字符串到绘图时才转数值。取消旧请求并丢弃迟到响应。成功的图表 GET 允许 16 MiB 和 300000 个 JSON 节点，10000 根可读。其他接口保留原限制。能力查询超过 3 秒回退。 |
| M1C-04 | `chartOptions.spec.ts` | 5 项通过。K 线按 `[open, close, low, high]` 渲染。主图和成交量、MACD、RSI14、ATR14 共 5 个坐标区联动。预热和断档留空，异基准价位不叠加，事件只匹配精确时间。 |
| M1C-05 | `chartPanel.spec.ts` | 11 项通过。切指标保留视窗，切股、切周期清理视窗和旧标记。核对键盘操作、每页最多 50 行的数据表、卸载时监听及实例释放。 |
| M1C-06 | `chart-series.spec.ts` · `symbol-detail.spec.ts` · `index-close-display.spec.ts` · `condition-plan.spec.ts` | 4 个文件共 16 项通过。两版个股页覆盖增强和原图路径，含无启用计划、无数据、陈旧、停牌和预热。生产版面板在 360、820、1440 px 无横向溢出，axe 扫描未发现违规。 |

## 2. V10 数值与视窗核对

`test_browser_fixture_matches_actual_chart_api` 从临时 SQLite 读取 5 分钟样本，核对完整响应与 [chartSeries.json](../../web/tests/fixtures/chartSeries.json) 相同。兼容版浏览器从 7 根放大到 4 根，逐列核对末根 `003043.SZ` 在 `2026-08-24T10:05:00+08:00` 的开、高、低、收 10.24、10.31、10.21、10.26 元，成交量 2246 股和全部 11 个指标值。表格只补齐不足两位的小数。日线 MACD 柱为 `2 × (DIF − DEA)`，5 分钟为 `DIF − DEA`。

另用 160 根合成日线经后端核验和计算，将响应交给生产版图表。末根为 `2026-09-11T15:00:00+08:00`，收盘 14.41 元、成交量 392800 股。两图使用相同的 `daily-ta-v2` 和 `seriesHash` `fd8d5e914478a6a814af0a3d952192ad264ef4d4f13eb11d1bb1be17f8111d61`。

![默认视窗 120 根，均线和成交量](quantdinger-m1c-daily.png)

![放大到 60 根并开启布林带和全部副图](quantdinger-m1c-studies.png)

## 3. R11 本批检查与使用边界

- **V01、V08、V12、V17**　`charts.enhanced_enabled` 默认关闭。设为 `true` 并重启应用后，`/stocks/:symbol` 的沪深个股可读本地数据。关闭 `research.enabled` 仍能读图，关闭增强图表或能力查询失败恢复原图。北京市场沿用原图。查看、切股、缩放和取消准备均未发起补数、推理或通知。仅研究开启且用户确认后提交一次 `POST /api/v1/research/snapshots`，携带 `allowFetch=true` 和幂等键。空库生产组合使用模拟 SDK，准备后再读的 SDK 调用为 0。
- **V10、V14**　`GET /api/v1/symbols/{symbol}/chart-series` 只接受同股日线的 `snapshotId`。因子更正后当前图等待重新核验，重建后反映新值。关闭研究、重新打开应用后，旧快照的行情和指标仍逐项相同。分钟数据没有可信修订，旁路 L1。`/plans` 中报告和历史图表的绑定及证据定位按 M2-06 交付。
- **V15、V16**　模拟 L1 读取故障仍返回相同响应，SQLite 版本核验故障返回 503，不返回旧行情。无新增迁移，独立安装后在临时库连续升级两次均为 `0032_research`。M5 联合验收仍待后续阶段。

### V15 · 同一份日线连续读取 20 次

| `cache.enabled` | SQLite 修订查询 | 行情正文加载 | 指标计算 | P95（ms） | 峰值（字节） | 外部请求 |
|---|---:|---:|---:|---:|---:|---:|
| `false` | 140 | 20 | 20 | 40.054 | 1703289 | 0 |
| `true` | 140 | 1 | 1 | 21.139 | 1547330 | 0 |

`test_chart_cache_measurement_and_authority` 两组响应的 SHA-256 均为 `d60d85bc6bfacd3ab1c4bbd62fad066902fca975f86c923d576782dea9b43c4a`。修订查询与正文加载分别计数。P95 取排序第 19 项，峰值由 `tracemalloc` 记录。以上为单轮本地样本，时延及内存随环境变化。

## 4. 回归结果与复验

- 后端分组 722 项通过，含 38 项专项、548 项行情与研究等回归、136 项契约与联动等回归。13 个变更的 Python 文件通过 Ruff。两版 OpenAPI 与生成类型一致。沿用 [M1 验收](quantdinger-m1.zh-CN.md) 的独立安装方式，离线构建并安装 wheel，在隔离进程中验证内置网页、迁移、缓存和研究样本，另跑研究与图表单测 129 项通过。该组与前述回归有重叠。
- 前端类型检查、兼容版与生产版构建均通过。Vitest 113 个文件共 2094 项通过，包含图表专项 30 项。Playwright 16 项通过。后端仅运行下列针对性分组，未运行实盘或依赖私有历史归档的全库测试。

在 `trade-plan-monitor/` 激活项目环境，使用支持临时硬链接的测试目录。以下命令按上述分组复验，浏览器使用项目固定版本。

```powershell
$base = ".pytest_cache/m1c-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q -s --tb=short tests/unit/test_indicators.py tests/unit/test_chart_history.py tests/integration/test_chart_series.py

$base = ".pytest_cache/m1c-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short tests/unit/research/test_verified_history.py tests/unit/research/test_series_store.py tests/unit/research/test_supplements.py tests/unit/research/test_evidence.py tests/integration/test_research_storage.py tests/integration/test_research_market_access.py tests/integration/test_research_snapshots.py tests/integration/test_research_cold_start.py tests/integration/test_cache_revision.py tests/integration/test_option2_migration.py tests/integration/test_index_permission_process_restart.py tests/integration/test_lot_history_indexes.py tests/integration/test_native_fact_lookup_index.py tests/integration/test_plan_buy_suspension_storage.py tests/integration/test_source_coverage_migration.py tests/integration/test_sqlite_repositories.py tests/integration/test_plan_calendar_preparation.py tests/integration/test_production_certification_gate.py tests/integration/test_sqlite_backup.py tests/integration/test_runtime_lifecycle.py tests/integration/test_configured_ai_web.py tests/integration/test_packaging.py tests/unit/research/test_qd_port.py tests/unit/research/test_cn_prompt.py tests/unit/cache tests/unit/test_option2_config.py tests/integration/test_cache_lifecycle.py tests/integration/test_cache_sqlite.py tests/integration/test_cache_equivalence.py tests/integration/test_market_history.py

$base = ".pytest_cache/m1c-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short tests/integration/test_openapi_snapshot.py tests/contract/test_a1_daily_route_projection.py tests/contract/test_a1_execution_open_projection.py tests/contract/test_buy_lifecycle_projection.py tests/contract/test_close_overview_api_projection.py tests/contract/test_confirmation_index_projection.py tests/contract/test_filled_route_stop_projection.py tests/contract/test_plan_buy_suspension_api_projection.py tests/contract/test_plan_calendar_projection.py tests/contract/test_plan_readiness_api_projection.py tests/contract/test_research_api_projection.py tests/contract/test_severe_risk_window_projection.py tests/contract/test_source_coverage_api_projection.py tests/contract/test_trade_monitoring_projection.py tests/contract/test_chart_api_projection.py tests/integration/test_market_linkage_api.py tests/integration/test_market_linkage_runtime.py tests/integration/test_backtest_service_contract.py
python scripts/generate_frontend_types.py --check
ruff check --output-format concise src/trade_plan_monitor/research/jobs.py src/trade_plan_monitor/state/repositories.py src/trade_plan_monitor/web/lifespan.py src/trade_plan_monitor/web/monitor_composition.py src/trade_plan_monitor/web/routers/symbols.py tests/contract/test_research_api_projection.py tests/integration/test_openapi_snapshot.py src/trade_plan_monitor/market_data/chart_history.py src/trade_plan_monitor/market_data/series_indicators.py src/trade_plan_monitor/web/chart_service.py tests/contract/test_chart_api_projection.py tests/integration/test_chart_series.py tests/unit/test_chart_history.py
Set-Location web
npm run type-check
npm run build:legacy-test
npm run build
npm test -- --run --reporter=dot
npm run test:e2e -- chart-series.spec.ts symbol-detail.spec.ts index-close-display.spec.ts condition-plan.spec.ts
```
