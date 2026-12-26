# QuantDinger 方案二 · M4 工作台带入与未启用草稿验收

2026-12-20 (UTC+8) · `feat/quantdinger-m0-infrastructure` · `afed704256fc` → `0d2bb0bb4b51`

**M4-01 至 M4-06 均通过离线验收。** 用户分别触发报告、建议和提取。原文未改且核对通过时，工作台自动保存未启用草稿。修改原文后需重新提取，查看差异并确认后才能手动保存。审核和启用仍是两个独立操作。

测试使用临时 SQLite、合成行情、离线 SDK、`httpx.MockTransport` 和浏览器拦截。未访问用户业务库、真实模型、外部行情或收件渠道。普通交易执行测试使用独立模拟账本，显式审核并启用测试版本。工作台验收止于未启用草稿。

## 1. 逐项结果

| 任务 | 验收证据 |
| --- | --- |
| M4-01 | 核验已知零仓、未登记与不支持状态，逐项保留或排除候选。选择、模型、标的或持仓变化后须重新确认。刷新仅恢复结果，不恢复发送授权。 |
| M4-02 | 取消覆盖保留原文。仅带入 A，按所选模型和完整 `requiredInputChars` 校验。`plan-extract-v14`、条款开关、容量或绑定不符均阻断。 |
| M4-03 | 核对原文、提取与预览。等值边界放宽、股数放大 100 倍、规则遗漏和窗口变化均能定位并阻断。编辑后保留双摘要和差异，重新提取后须明确核对并手动保存。 |
| M4-04 | `test_research_import.py` 22 项通过。复验模型、来源、登记状态、持仓修订及启用版本。并发重放仅提取一次，保存故障同时回滚草稿和关联。重启不自动重发。 |
| M4-05 | 模拟报告、建议、提取各 1 次。`11.25`、`15.88` 等值不触发。带入与手工粘贴各得到 1 个独立 `DRAFT`，未启用、未改仓、外发 0。 |
| M4-06 | `test_research_ordinary_flow.py` 14 项通过。1800 股上限、600 股核心仓，两笔各 600 股均保留开盘上限。验证首笔整单模拟成交依赖、到期不顺延、风险优先及退出后禁买。复用默认关闭的 `research.ordinary_rules_enabled`。 |

## 2. 验证范围与限制

- **V01、V07**　从无启用计划的 v2 运行时开始，禁止补数时 SDK 请求 0 次。授权后依次调用 `trade_cal`、`daily`、`adj_factor` 各 1 次。之后到保存没有额外行情请求。核对 v1 手工粘贴另存，两个草稿来源相互独立。成本和 B 段未进入提取。
- **V03、V04**　首批使用 `official-close-v1`，验证 3 条规则、4 个持仓数量、前 5 日均量的 1.5 倍与严格比较。浏览器将严格比较改成含等号时，核对会定位两条差异并停止保存。服务端拒绝异股、异仓、附加说明和被替换的提取、草稿或映射。
- **V05、V06、V08**　核对同键并发、丢失回执、延迟响应、超时、重启、配置和启用版本变化。相同带入和原文的最近一次成功提取可换键取回。中断不自动重试。提取前后未登记转已登记、先卖后买恢复原数量仍会使旧建议失效。关闭研究后仍能手工粘贴。`researchImportId` 对两条手工命令均可省略。
- **V09**　`research.ordinary_rules_enabled` 依赖 `research.proposal_enabled`。普通规则使用标准 `plan-extract-v14` 的逐字段声明。只用一个已核验前低作为买入价与开盘上限，当日最低价须触及该价，收盘须等于该价。另列风险线需要独立价位依据。未确认首笔模拟成交时不能执行第二笔。已登记半仓须核对首笔成交记录，满仓只允许减仓或保护性规则。普通风险保留核心仓，严重风险优先。
- **V09、V17**　普通交易原文只允许修改 `.reference.value` 和 `.execution_open_max_fen`，需保持有关价格和开盘上限一致。最终原文摘要决定计划编号。完整提示词的容量按模型单独核验。测试配置为 `max_input_chars=100000`，较小的预算可能不支持普通规则。真实模型的输出长度、准确率和时延尚未实测。
- **V12、V14、V15、V17**　复跑缓存、行情修订、通知恢复、功能关闭、迁移与回退测试。无新增迁移。两版契约生成物、类型检查、两版构建、改动的 Python 文件 Ruff 检查均通过。M5 的资料适配、联合故障演练和真实试点仍待单独验收。

## 3. 复测结果

| 范围 | 通过 |
| --- | ---: |
| M4 源码专项，带入 22 项、普通交易 14 项 | 36 |
| 独立安装包复跑相同专项，单独列示 | 36 |
| 相邻后端回归，53 个测试文件 | 927 |
| 双版本契约投影、OpenAPI 快照 | 121 |
| Vitest，118 个文件 | 2181 |
| Chromium，8 个文件，其中 4 项覆盖 M4 工作台 | 32 |

Windows · Python `3.14.7` · Node.js `24.13.1` · npm `11.8.0`

隔离目录安装 `trade_plan_monitor-0.1.0-py3-none-any.whl` 后以 `python -I -S` 运行，确认模块来自安装目录、前端入口存在，且未加载上游项目。模板 SHA-256 为 `eb42ae1a84cedb141389a522d07a8d1835b7f600dffbfeaecb2d537a29af2371`。出现 `StarletteDeprecationWarning`、`PytestAssertRewriteWarning` 和 Vue Router 未匹配测试路径警告，未影响断言。

## 4. 复验命令

在 `trade-plan-monitor/` 激活项目虚拟环境后执行。认证夹具需在独立临时目录创建硬链接。

```powershell
$cases = @(
    "tests/integration/test_research_import.py"
    "tests/integration/test_research_ordinary_flow.py"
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
    "tests/integration/test_current_plan_api.py"
    "tests/unit/research/test_plan_inputs.py"
    "tests/unit/research/test_candidates.py"
    "tests/unit/research/test_proposal.py"
    "tests/unit/research/test_render.py"
    "tests/unit/research/test_ordinary_rules.py"
    "tests/integration/test_research_confirmation.py"
    "tests/integration/test_research_proposals.py"
    "tests/integration/test_research_position_revision.py"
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
$base = ".pytest_cache/m4-run-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -p no:cacheprovider -m "not live" --basetemp=$base -q --tb=short @cases
$projections = Get-ChildItem tests/contract -Filter 'test_*projection.py' -File | Select-Object -ExpandProperty FullName
python scripts/generate_frontend_types.py --check
if ($LASTEXITCODE) { exit $LASTEXITCODE }
python -m pytest -p no:cacheprovider -m "not live" -q --tb=short @projections tests/integration/test_openapi_snapshot.py
Set-Location web
npm run type-check
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm run build:legacy-test
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm run build
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm test -- --run --reporter=dot
if ($LASTEXITCODE) { exit $LASTEXITCODE }
npm run test:e2e -- research-report.spec.ts condition-plan.spec.ts chart-series.spec.ts symbol-detail.spec.ts legacy-maintenance.spec.ts notification-targets.spec.ts accessibility.spec.ts research-import.spec.ts
Set-Location ..
if (-not (Test-Path .tmp)) { New-Item -ItemType Directory .tmp | Out-Null }
$script = @'
from pathlib import Path
import tempfile,shutil,sys,sysconfig,subprocess,os
root = Path.cwd()
target = Path(tempfile.mkdtemp(prefix="m4-check-", dir=root/".tmp"))
project = target / 'project'
shutil.copytree(root/"src"/"trade_plan_monitor",project/"src"/"trade_plan_monitor",ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
shutil.copy2("pyproject.toml",project/"pyproject.toml")
def pip(*args):
    subprocess.run([sys.executable,"-B","-m","pip","--disable-pip-version-check",*args],cwd=target,check=True)
pip("wheel","--no-deps","--no-index","--no-build-isolation",str(project))
wheel=next(target.glob("*.whl"))
pip("install","--no-deps","--no-index","--target",str(target/'install'),str(wheel))
for name in ["tests","scripts"]:
    shutil.copytree(root/name,target/name,ignore=shutil.ignore_patterns("__pycache__", "*.pyc",".pytest_cache"))
code = """
from pathlib import Path
from importlib.util import find_spec
import sys
sys.path[:0]=[str(Path.cwd()/"install"),str(Path.cwd())]
sys.path.append(sys.argv[1])
assert not any(find_spec(n) for n in ("QuantDinger","flask","app"))
import pytest
assert not any("trade_plan_monitor" in k for k in sys.modules)
import trade_plan_monitor
assert Path(trade_plan_monitor.__file__).is_relative_to(Path.cwd()/"install")
from trade_plan_monitor.research.candidates import TEMPLATE_HASH
print("Installed template",TEMPLATE_HASH,flush=True)
from trade_plan_monitor.web.app import installed_web_assets
with installed_web_assets() as web:
    assert (web/'index.html').is_file()
raise SystemExit(pytest.main(["-q","-m","not live","-p","no:cacheprovider","--tb=short","--basetemp=checkdb",*sys.argv[2:]]))
"""
raise SystemExit(subprocess.call([sys.executable,"-I","-S","-B","-c",code,sysconfig.get_path("purelib"),*"tests/integration/test_research_import.py tests/integration/test_research_ordinary_flow.py".split()],cwd=target))
'@
python -c $script
```
