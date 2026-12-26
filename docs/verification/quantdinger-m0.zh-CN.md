# QuantDinger 方案二 · M0 基础设施验收

[English](quantdinger-m0.md) · 2026-12-20（UTC+8）· 分支 `feat/quantdinger-m0-infrastructure` · 代码 `1c9124af586d` · 基线 `21fbc2d8`

**M0-01 至 M0-09 验收通过，新增 140 项测试全部通过。** 基于 Windows 和 Python 3.14.7。使用本地合成数据、模拟 SDK 和临时 SQLite 库，未请求真实行情、模型或消息渠道。缓存默认关闭，未替换既有监控缓存。未增加生产迁移。

## 1. 分项结果

| 任务 | 验收证据 |
|---|---|
| M0-01 | 核对 `b7592383` 的 10 个源码摘要，许可文件逐字节一致。合成样本无账号或真实行情。 |
| M0-02 | 移植 9 个模块，`prompt.py` 仅供结构参考。隔离安装后 52 项通过，覆盖率 100%、50%、25%，依次为 `BUY/90`、`HOLD/35`、`HOLD/35`。无效引用、缺项补价及开空指令均被拦截。 |
| M0-03 | 44 项配置测试通过。旧配置可加载，新增开关默认关闭，孤立开启建议无效。目标别名只解析本机引用。 |
| M0-04 | Python 3.14.7 使用 `cachetools==6.2.4`。9 项键与策略测试通过，配置用例另验容量和 TTL 严格为正整数。 |
| M0-05 | 9 项内存测试通过。容量 2 时 A、B、A、C 淘汰 B。验证 900、86400 秒截止、未来时点拒绝、防御性复制及独立清理。 |
| M0-06 | 12 项并发测试通过。10 个同键冷读只加载 1 次。取消、立即重试、修订切换、迟到结果与写缓存失败均隔离。 |
| M0-07 | 7 项 SQLite 测试通过。中间行或因子更正、回滚、重建竞争与历史读取一致。第 899 秒重启，1 秒后新闻过期，历史可读，外部请求 0 次。 |
| M0-08 | 6 项生命周期测试通过。应用实例隔离，复用启动配置，停机清理任务，L1 故障时继续读 SQLite，统计不含原始键或正文。 |
| M0-09 | 1 项对照测试通过。20 次读取的正文加载从 20 降至 1。两组均核验修订 40 次，外部请求 0 次，输出摘要相同。 |

## 2. V13–V15 · 读取对照

同一临时库的 200 根日线，共 47625 字节。P95 取 20 次中按耗时从小到大排序的第 19 次。峰值为 `tracemalloc` 记录的增量。只用调用次数及输出一致性判定通过，耗时与内存为单次实测。

| L1 | 正文加载 | 修订核验 | 外部请求 | 冷读 ms | P95 ms | 峰值字节 |
|---|---:|---:|---:|---:|---:|---:|
| 关闭 | 20 | 40 | 0 | 0.6981 | 0.4172 | 118723 |
| 开启 | 1 | 40 | 0 | 0.5918 | 0.2405 | 63090 |

两个结果的 SHA-256 均为 `8c740f55ef03beef60427e4ae1e7f97efa4c08e521abc2117282cfa8633d9455`。临时库使用实际行情仓储，当前修订和不可变行情表只在测试中模拟。M1 接入正式写入与发布事务，M5 再用正式接口复测。

## 3. V01、V08、V12、V17 · M0 适用部分

- **打包。** 离线构建 wheel 并安装至隔离目录，使用 `python -I -S` 仅添加安装目录与本机依赖目录。确认 `app`、`flask`、`QuantDinger` 均不可导入。许可、来源清单、缓存读取、Web 资源及 52 项投研测试通过。
- **回退。** 停机前停止新读取并清理在途任务。设 `cache.enabled=false` 后重新启动，旁路 L1 和并发合并。验证模拟持仓、提醒去重、SQLite 在线备份及恢复。接口快照、打包、运行时生命周期、AI 配置和备份共 93 项通过。未执行 V16 的未来迁移。
- **工作台。** 两版 OpenAPI 生成物检查、类型检查、两版构建、2064 项前端单测及 2 项浏览器用例通过。浏览器使用离线测试服务，从计划与提醒入口验证原工作台。
- **既有基线。** 指标、通知和提取 113 项通过。缓存相关 52 项在沙箱内 51 项通过，深圳日历首次读取返回 503。沙箱内还观察到 `os.link` 权限错误。在允许临时硬链接的环境用独立测试目录复测，52 项全部通过，供应商契约、日历及生产认证组合 96 项全部通过。两组有重叠，未修改日历取数逻辑。M1-06 仍须单独验收研究取数。
- **扩大回归的限制。** 开发期间执行 `tests/unit` 得到 7461 通过、359 失败、1 跳过。其中 18 个硬链接权限失败复测通过，另 341 项读取 `data/verification/2026-10-17-predecessor-continuity/` 下缺失的 `02-20260928-092555.txt` 或 `user-confirmation.json` 时失败。未补造历史确认材料，未将全量单测记为通过。

## 4. 复测命令

从项目根目录使用项目虚拟环境。各组结果单独记录，重复用例不累加。

```powershell
.\.venv\Scripts\Activate.ps1
python -B -m pytest -p no:cacheprovider -q -s tests/unit/cache tests/unit/test_option2_config.py tests/unit/research tests/integration/test_cache_sqlite.py tests/integration/test_cache_revision.py tests/integration/test_cache_lifecycle.py tests/integration/test_cache_equivalence.py
python -B -m pytest -p no:cacheprovider -q tests/integration/test_openapi_snapshot.py tests/integration/test_packaging.py tests/integration/test_runtime_lifecycle.py tests/integration/test_configured_ai_web.py tests/integration/test_sqlite_backup.py
python -B -m pytest -p no:cacheprovider -q tests/unit/test_indicators.py tests/unit/test_notification_configuration_authority.py tests/unit/test_notification_outbox.py tests/unit/test_official_close_extraction.py
$base = ".pytest_cache/m0-" + [Guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider --basetemp=$base -q tests/integration/test_market_index_snapshots.py tests/unit/test_tushare_market_index.py tests/integration/test_plan_calendar_preparation.py tests/integration/test_loop_daily_basis_sync.py::test_sync_backfills_factors_without_refetching_cached_prices
$base = ".pytest_cache/m0-" + [Guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider --basetemp=$base -q tests/unit/test_provider_contract.py tests/integration/test_plan_calendar_preparation.py tests/integration/test_production_certification_gate.py
python scripts/generate_frontend_types.py --check
Set-Location web
npm run type-check
npm test -- --run
npm run build:legacy-test
npm run build
npm run test:e2e -- condition-plan.spec.ts
```
