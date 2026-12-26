# QuantDinger 方案二分批上线与回退

M5-04 覆盖 R08 及 R11、V16、V17 中的回退检查。每批试点前都要演练，最终联合验收另行留档。试点止于未启用的 `DRAFT`。真实行情、模型调用和各外部收件目标分别授权、分别留证。

## 1. 准备发布

- 在发布归档中保存当前和兼容版本的 wheel、可信 SHA256 摘要及各自的配置模板。两个历史 wheel 文件名相同，按迁移版本分目录存放。
- 按[对应版本模板](../../config/app.example.yaml)维护本地 `config/app.yaml`。密钥和备份不入 Git。暂停新任务，核对在途模型调用和投递，确保同一时间仅有一个写入进程。记录程序构建、迁移头、开启批次及目标修订号。
- 支持的迁移链为 `0031_official_close_revocation` → `0032_research` → `0033_external_delivery`。M5 没有新增迁移。已升级库只允许使用完整迁移链和迁移头均匹配的构建。只识别 0031 的旧程序必须在打开数据库**之前**拦截。

## 2. 每次变更前校验备份

在项目根目录启用发布环境后执行以下 PowerShell 示例。先确认实际数据库和备份目录。升级前、新增写入后、切换构建前都使用[在线备份服务](../../src/trade_plan_monitor/state/backup.py)。仅在校验通过的备份所生成的隔离副本上演练。禁止直接复制运行中的 SQLite 库或其 `-wal`、`-shm` 文件。

```powershell
@'
from contextlib import closing
from pathlib import Path
import sqlite3
from trade_plan_monitor.state.backup import SQLiteBackupService, verify_sqlite_backup

result = SQLiteBackupService(Path("data/monitor.sqlite3"), Path("data/backups")).create()
checked = verify_sqlite_backup(result.path)
with closing(sqlite3.connect(checked.path.resolve().as_uri() + "?immutable=1", uri=True)) as db:
    if checked.integrity_check != "ok" or db.execute("PRAGMA foreign_key_check").fetchone():
        raise RuntimeError("Backup verification failed")
    revision = db.execute("SELECT version_num FROM alembic_version").fetchall()
print(checked.path, checked.size_bytes, checked.integrity_check, revision)
'@ | python -B -
if ($LASTEXITCODE -ne 0) { throw "Stop rollout" }
```

记录路径、大小、`ok` 结果和迁移版本。将恢复所需的已校验副本另存到轮转目录以外。服务保留最近 30 份备份。限制备份数据访问权限。

## 3. 逐批关闭并安全重启

优先沿用当前构建。只调整受影响的批次及其依赖方，正常停止进程后按新配置重启，检查未受影响的流程。保留启用计划、来源、研究历史、模拟账本和回执。

| 批次 | 操作与检查 |
|---|---|
| L1 | 将 `cache.enabled` 设为 `false`，清空进程内缓存。SQLite 和原有监控缓存策略保持不变。 |
| 增强图表 | 将 `charts.enhanced_enabled` 设为 `false`，检查原分钟图。研究和通知保持独立。 |
| 普通交易 | 将 `research.ordinary_rules_enabled` 设为 `false`，保留严重风险和提醒草稿路径。 |
| 建议和带入 | 关闭 `research.proposal_enabled` 及依赖它的普通交易规则。保留只读报告和手工录入。 |
| 报告 | 停止建议后，将 `research.enabled` 设为 `false`，检查监控和手工录入。 |
| 补充资料源 | 将 `research.auto_fetch_company_data` 设为 `false`。撤销全部授权时，将 `research.tushare_supplements` 重置为 `[]`、`research.supplement_scope` 重置为 `""`。手工导入由 `research.allow_supplement_import` 独立控制。 |
| 追加渠道 | 从 `notifications.destinations` 中只移除指定 `TELEGRAM` 或 `DISCORD` 目标。使用合成事件检查未受影响的 `WEBHOOK` 仍能投递。 |
| 外发 | 将 `notifications.external_enabled` 设为 `false`，停止首批（`WEBHOOK`、`FEISHU`、`DINGTALK`、`WECOM`、`EMAIL`）及追加渠道的领取和发送。检查站内提醒、桌面通知和模拟交易。 |

账号、权限或披露版本变化时更新非秘密的 `supplement_scope`，逐一核验所列接口。保留绝对时间 `fetchedAt` 和 `expiresAt`。公司和财务资料默认 86400 秒，新闻默认 900 秒。读库、重启和过期均不续期、不触发补数。

更换收件人前递增 `destination_revision`，核对已存记录中的 `destinationId` 和 `destinationRevision`。出现 `UNKNOWN` 时先向原目标核实结果，再决定是否人工重试。重试可能重复送达。重新启用时，检查游标从当前序号开始，跳过停用期间的事件。

## 4. 离线演练两个兼容构建

[离线验收与样本重建](option2-offline-acceptance.zh-CN.md)

从项目根目录运行，环境使用 Python 3.14、开发依赖、`pip`、`setuptools==84.0.0`，并提前在 `web/` 执行 `npm run build` 准备 Web 资源。[迁移测试](../../tests/integration/test_option2_migration.py)创建临时数据库。[兼容探针](../../tests/integration/option2_compat.py)将每个 wheel 离线安装到独立目录，检查迁移链和随包 Web 资源，再运行 `PersistentPlanWebLifecycle` 和 `create_monitor_composition` 两处数据库启动路径。全程不启动真实外部消费任务。

发布验收须提供两个归档 wheel。请替换为实际归档路径和独立可信的摘要。示例记录了 2026-12-20 演练所用的 M1 和 M4 构建。归档文件不入 Git。每次 pytest 运行均使用新的临时路径。

```powershell
$env:TPM_COMPAT_0032_WHEEL="data/compat-artifacts/0032/trade_plan_monitor-0.1.0-py3-none-any.whl"
$env:TPM_COMPAT_0032_SHA256="24a7829e87af82928cbbbd4539edf5864f64ed1b6e57db06e95089f10382d774"
$env:TPM_COMPAT_0033_WHEEL="data/compat-artifacts/0033/trade_plan_monitor-0.1.0-py3-none-any.whl"
$env:TPM_COMPAT_0033_SHA256="1f1350b7b92fbb95ed41e32973f943bfc602c726052e09e6565d51d0c06fe874"
$base = ".pytest_cache/m5rollback-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -m "not live" -p no:cacheprovider -q -s --tb=short --basetemp=$base tests/integration/test_option2_migration.py tests/integration/test_sqlite_backup.py
if ($LASTEXITCODE -ne 0) { throw "Stop rollout" }
```

核对两条 `archived wheel SHA256` 日志与可信摘要一致。日志应同时包含 `0032_research: both compatible startup paths passed` 和 `0033_external_delivery: both compatible startup paths passed`。四个环境变量均未设置时，开发回归从 0032 用当前代码升级，0033 使用现场构建的当前 wheel。单独记录这次结果，不作为任何历史构建通过验收的凭据。

## 5. 比对新增写入并恢复

1. 从校验通过的 0031 副本开始，每次升级都检查原有业务记录。升级后写入未启用草稿、整单模拟成交和站内回执。0033 另存模拟模型带入的草稿、补充资料快照及合成外发回执。以这些**新增写入后的记录**作为回退基线。
2. 关闭功能，使用默认关闭新增功能的匹配兼容构建启动，再用当前版本重新升级。历史构建使用对应历史模板，去掉不支持的 `tushare_supplements` 和 `supplement_scope` 键。保留现有数据库。禁止降级、修改 `alembic_version` 或用升级前的备份覆盖新增写入。
3. 对 20 张业务表、5 张研究表及 0033 的 3 张投递表逐表核对行数、主键、按主键排序的内容哈希、外键和去重记录。从草稿回查建议、提取及来源哈希。相同请求键重试应保留原返回 ID、100 股成交和 200 股持仓。回读已存快照补数 0 次。
4. 要求重复投递 0 次。重新启用时只允许目标启用状态、修订号和游标按预期变化。未验证的供应商单独记录。任一检查失败，停止受影响批次及其依赖方，保留失败副本和写入后校验通过的备份，查清差异后再重试。已授权的批次逐一恢复。
