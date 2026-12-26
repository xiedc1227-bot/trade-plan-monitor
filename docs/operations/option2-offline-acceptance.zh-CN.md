# 方案二离线验收与样本重建

[English](option2-offline-acceptance.md) · [上线与回退](option2.zh-CN.md) · [真实联调方案](../QuantDinger/quantdinger-live-integration-acceptance.zh-CN.md)

## 1. 从当前项目开始

在项目根目录打开新的 PowerShell 会话，使用 Python 3.14、项目 `.venv`、开发依赖、`web/` 内的依赖和项目固定版本的测试浏览器。环境准备见[联调方案](../QuantDinger/quantdinger-live-integration-acceptance.zh-CN.md)。离线运行阶段不安装联网依赖，不加载真实凭据，不改业务开关。测试自行创建临时 SQLite 库，历史状态由项目合成夹具生成。无需启动或停止业务实例。

原 P0–P7 和各发布阶段的临时环境已退役。每次执行记录当前提交、工作区差异、依赖版本、时间、通过数、失败数与跳过数。失败或跳过时登记受影响项，不沿用上轮结果。

## 2. 重点回归

```powershell
$py = ".\.venv\Scripts\python.exe"
$focus = @(
    "tests/unit/research/test_required_evidence.py"
    "tests/integration/test_research_legacy_quality.py"
    "tests/integration/test_research_supplement_temporal.py"
    "tests/integration/test_calendar_refusal_history.py"
    "tests/unit/research/test_preserve_verified_levels.py"
)
& $py -B -m pytest -p no:cacheprovider -q -m "not live" --tb=short @focus
if ($LASTEXITCODE) { throw "Focused regression failed" }
```

| 验收范围 | 判定标准 |
| --- | --- |
| 必需指标与质量边界 | 8 个指标分别缺 1 个，模型输入 `BUY`、`SELL`、`HOLD` 均不得保留方向权限，结果为 `HOLD`，置信度上限 35。证据完整时新鲜度 50% 和冲突率 25% 可保留方向，低于或高于各自阈值时禁止方向。 |
| 旧快照、旧报告和旧确认 | 仅在第一个测试实例模拟旧校验逻辑。重启后拒绝过期确认，已认领但未发送的任务进入 `RECONFIRM_REQUIRED`，`dispatch_started_at` 为空。旧记录不改写。 |
| 六源时点和缓存 | 仿真时钟覆盖 400 日财务窗口、公告公布时刻、899/900 秒及 86400 秒边界。重开 SQLite 后验证授权范围、股票和日期隔离，分别测试 L1 开与关。 |
| 日历拒权 | 两个接口版本均可读本地分钟行情。模拟上游只请求 1 次，不启动交易调度或研究任务。 |
| 价位精度 | 前高、前低和 ATR14 的原值可引用。无证据的舍入或微调值触发 `RESEARCH_RESPONSE_INVALID`。 |

## 3. 联合回归

在同一会话执行。以下范围包含第 2 节，统计时避免重复相加。浏览器测试使用本机页面和模拟接口。

```powershell
$checks = @("tests/unit/research", "tests/unit/cache", "tests/unit/test_option2_config.py")
$checks += Get-ChildItem tests/integration/test_*.py |
    Where-Object BaseName -Match '^test_(research_.*|external_.*|option2_(cache|isolation|profiles)|chart_series|calendar_refusal_history|cache_(equivalence|revision|lifecycle|sqlite))$' |
    ForEach-Object FullName
$checks += Get-ChildItem tests/contract/test_*.py |
    Where-Object BaseName -Match '^test_(research|report|proposal|research_import)_api_projection$' |
    ForEach-Object FullName
& $py -B -m pytest -p no:cacheprovider -q -m "not live" --tb=short @checks
if ($LASTEXITCODE) { throw "Integration regression failed" }
npm --prefix web run test:e2e -- tests/e2e/chart-series.spec.ts tests/e2e/notification-targets.spec.ts tests/e2e/option2-isolation.spec.ts tests/e2e/research-report.spec.ts tests/e2e/research-import.spec.ts
if ($LASTEXITCODE) { throw "Browser regression failed" }
```

## 4. 数据库兼容与备份

1. 在未设置 `TPM_COMPAT_*` 的新会话下，先执行[运维指南 §4](option2.zh-CN.md)中的迁移与备份测试命令，核对当前源码构建的启动路径。随后按该节设置 0032、0033 两份独立 wheel 的路径和 SHA-256，另建临时目录再执行一次。检查两版输出均包含 `both compatible startup paths passed`。历史包缺失或摘要不匹配时，登记历史兼容验收阻塞。两次使用相同测试集。
2. 仅本机恢复核验需要 `data/p0-archive/verified-backups-20261227.json`。它记录 11 份真实备份的相对位置、字节数及 SHA-256，另含启动器、配置和安装清单的校验值。下列命令只核对备份文件，项目回归不读取业务数据。备份、校验清单和安装包均留在本机。
3. 恢复前先核对摘要，再在隔离副本执行 `PRAGMA integrity_check` 与 `PRAGMA foreign_key_check`，分别要求 `ok` 和 0 行。禁止将演练库覆盖到运行中的业务库。

```powershell
$root = (Resolve-Path -LiteralPath data/p0-archive).Path
$proof = Get-Content -Raw -LiteralPath "$root/verified-backups-20261227.json" | ConvertFrom-Json
$entries = @($proof.files.PSObject.Properties)
if ($entries.Count -ne 11) { throw "Unexpected backup count" }
foreach ($item in $entries) {
    $path = (Resolve-Path -LiteralPath (Join-Path $root $item.Name) -ErrorAction Stop).Path
    if (!$path.StartsWith($root + "\") -or (Get-FileHash -LiteralPath $path).Hash -ne $item.Value.sha256) {
        throw "Backup verification failed"
    }
}
```

## 5. 后续真实验收

- P1、P2、P6 重新确定授权标的、样本时段、逐源权限及请求预算。使用新隔离库生成快照。分钟正例使用获准的新样本，性能复验重新登记预算并在相同输入下对照 L1 开关。
- P3、P5 先核对新快照和预览，经批准后方可调用模型。用审核通过的报告生成建议，旧报告标识、确认及额度不沿用。P4 按目标逐一授权并独立核收。
- 本轮离线结果不证明真实来源可用、投递成功或模型输出合格。按[联调方案](../QuantDinger/quantdinger-live-integration-acceptance.zh-CN.md)登记新证据与签署，不复用旧样本耗时。
