# 方案二 · M0 至 M5 真实环境联调与验收方案

[English](quantdinger-live-integration-acceptance.md) · [开发清单](quantdinger-development-tasks.zh-CN.md) · [复审与修复](quantdinger-implementation-review.zh-CN.md) · [试点登记](../../docs/verification/option2-pilots.zh-CN.md)

**状态为待执行。** 基线为 `trade-plan-monitor` 的 `feat/quantdinger-m0-infrastructure`，业务提交 `559bb7d437acb455e48c87324bb931cb25a913fc`。覆盖 56 项任务、V01–V17 和 F01–F19。既有离线通过记录仅作准入依据。每次联调填入实际提交、构建摘要与权限版本，变更后重验受影响批次。

**交付边界。** 独立安装的应用使用本机 SQLite、可选 L1、Tushare 兼容服务、配置的业务模型和逐目标授权的通知渠道。无需启动 QuantDinger、Redis 或独立前端服务器。真实主线从无启用计划的空库到人工触发提取并核对后生成的未启用 `DRAFT` 为止。禁止自动审核、启用、下单或改仓。不得用用户实库做故障注入。

## 1. 执行顺序、责任人与放行条件

| 批次 | 前置与责任人 | 操作与退出条件 | 对照 |
|---|---|---|---|
| P0 | 发布负责人、DBA、验收人 | 冻结构建、校验备份、离线回退、双版本契约及功能全关基线。恢复不成功停止。 | M0-01–M0-09 · V08 V12 V13 V15 V16 |
| P1 | P0，行情管理员 | 完成股票语义认证与授权冷取，沪深各留可核实快照，复核 L1 开关。 | M1-01–M1-06 · V01 V02 V13–V15 |
| P2 | P1，前端和数据验收人 | 日线、分钟线、指标和表格逐点核对。缺少真实分钟数据单列阻塞。 | M1C-01–M1C-06 · V10 V14 V15 |
| P3 | P1，模型负责人、业务复核人 | 先跑只读报告。预览和隐私检查通过后才提交。回看绑定 P2。 | M2-01–M2-06 · V01 V02 V05–V07 V10 V14 V15 |
| P4 | P0，渠道管理员和指定收件人 | 单独库按首批 5 类逐个验证，再分别验 Telegram、Discord。真实事件另批授权。 | M2N-01–M2N-12 · V06 V07 V11 |
| P5 | P3，业务复核人 | 严重风险与提醒建议 → 提取 → 未启用草稿。普通交易在独立批次复跑。 | M3-01–M3-06 · M4-01–M4-06 · V01–V09 V14 V15 |
| P6 | P1，逐源授权人 | 逐个启用 6 个补充接口，再验组合。用增强后的新证据复跑 P3、P5。 | M5-01 · V02 V13–V15 |
| P7 | 全部批次，发布负责人和独立验收人 | 联合故障、切换、回退、重启、重升和签字。 | M5-02–M5-05 · V01–V17 |

每批先跑适用的 M5-02 至 M5-04，另验 V08、V12、V17，涉及迁移加 V16。P4 不依赖模型。若 P3 证据不足以生成 P5 可带入候选，先验 P6 或使用经审核的同股有日期导入，再建快照和报告。保留原降级结果，严禁放宽质量门槛。

### 1.1 授权与预算表

开始前逐行填写审批人、有效期、账号代号、允许内容、次数或费用上限、终止联系人和证据位置。空白即未获该项授权。下列数量是本次建议的起始样本，须经审批后执行，不代表供应商配额。

| 授权单元 | 最小范围和预算依据 |
|---|---|
| A-MKT | 认证用 10 只代码、后台监控日历与分钟访问、单股研究补数分列。正常股票认证约 6 次。单股无缓存研究预估 3 次，缺口最多另 1 次，资料另计 0–6 次。启动、重试、重验、后台与指数单列。 |
| A-AI | 逐模型审批外发字段、是否可发送模拟数量、保留政策和费用。完整主线预计报告、建议、提取各 1 次。复跑和普通规则另计。建议首轮每次只允许 1 个在途任务，超预算立即停。 |
| A-MSG | 逐目标审批测试内容、真实事件内容、标的、时段与尝试上限。合成测试每个目标先发 1 次。事件投递需预留自动重试额度。人工重试另行确认。 |
| A-DB | 许可建立空白试点库、读取脱敏副本、执行迁移和还原演练。签批人核对隔离目录和写入进程。 |

## 2. P0 · 准备可恢复的候选环境

### 2.1 实例与样本

- **LIVE-R** 用独立干净检出和全新空库，测试真实行情、资料和模型。外发始终关闭。**LIVE-N** 用另一个工作目录与空库，只有已授权的测试目标，先不放活动计划。真实提醒用另行授权的隔离监控实例和已有合规样本。**LAB** 用受控时钟、模拟供应商和已校验的脱敏副本，阻断真实外联。所有故障注入、交易执行、冲正和迁移在 LAB 完成。
- 每个实例独立虚拟环境、配置、数据、备份、浏览器配置与凭据。示例使用同一端口，须串行启动。当前工作目录决定默认 `data/monitor.sqlite3`。单改 `--config` 不隔离数据库。认证脚本的输出相对模块路径，Web 按配置文件所在目录的上级定位 `data/live-certification/`。独立检出用可编辑安装，安装包另验模块来源、认证路径和实际库路径。一个库同时只允许一个应用写进程。
- 样本卡记录代码、交易所、板块、已披露名称、交易日 D、独立核对来源。准备沪深主板各一只，另选创业板和科创板。主线选有足够日线、复权因子、近期有效公告及财报的非停牌标的。另备有除权或历史整日停牌的样本、无公告样本、已落库的一分钟和五分钟样本。不可获得的真实样本标为阻塞，合成替身单独计。

### 2.2 可复现的预检

仅在新的候选检出执行。需要 CPython 3.14、Node.js 24.13.1、npm 11.8.0 或仓库兼容版本。以下 PowerShell 示例每条命令失败立即停止，依赖下载另需网络许可。按 [README](../../README.zh-CN.md) 准备固定测试浏览器。

```powershell
git branch --show-current
git rev-parse HEAD
git status --short
if ((Test-Path config/app.yaml) -or (Test-Path data/monitor.sqlite3)) { throw 'Use a fresh pilot directory' }
py -3.14 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -e ".[dev]"
npm --prefix web install --include=optional --no-package-lock
npm --prefix web run type-check
npm --prefix web run build:legacy-test
npm --prefix web run build
& $py -B scripts/generate_frontend_types.py --check
git diff --exit-code HEAD -- openapi.json openapi.runtime-status.json web/src/api/generated.ts web/src/api/generated-runtime-status.ts
& $py -B -c "import sys,trade_plan_monitor,tushare; print(sys.version,trade_plan_monitor.__file__,tushare.__version__)"
```

1. 按[联合验证 §4](../../docs/verification/option2.zh-CN.md#commands)复跑接口投影、前端单测、浏览器、隔离与打包组，加入[复审报告](../../docs/QuantDinger/quantdinger-implementation-review.zh-CN.md)的追加路径。只在 LAB 运行离线命令，排除 `live`。核对归档 wheel 的可信 SHA256。生产安装用 v2，v1 是兼容夹具。验证两向切换，不将 v1 当作 CLI 开关。新前后端一起发布。
2. 检查随包的 `research/qd` 许可、来源清单和本地提示词。跑完整、缺公司与财务、再缺指标三组固定样本。过滤虚构引用。用 [M0 基线](../../docs/verification/quantdinger-m0.zh-CN.md) 的环境与缓存组记录实际结果。独立 wheel 在不含上游代码的目录也要启动成功。 核实上游 `b7592383` 的 10 份文件摘要及许可，固定样本覆盖率依次为 100%、50%、25%，决策依次为 `BUY/90`、`HOLD/35`、`HOLD/35`。另验旧配置加载、双实例隔离、停机清理及统计无原始缓存键。
3. 先按[回退指南 §2、§4](../../docs/operations/option2.zh-CN.md)完成备份与副本恢复，确认旧库可恢复。检查当天的联调审批、剩余额度、时钟与网络白名单。配置含密钥时只在授权的本地编辑器操作，禁用命令回显、请求正文及凭据日志。

### 2.3 严格配置与批次差异

以 [app.example.yaml](../../config/app.example.yaml) 和 [config.py](../../src/trade_plan_monitor/config.py) 为准。以下是可解析的**关闭基线**，在隔离目录新建 `config/app.yaml`。两个 `null` 表示尚未授权。不要以非空占位值冒充可用凭据。严格模型不接受自加的数据库、备份或 Redis 键。

```yaml
web: {host: 127.0.0.1, port: 8765}
tushare:
  api_url: https://api.quicksync.cn
  connect_ip: null
  timeout_seconds: 30
  token: null
  stock_probe_symbols: []
ai:
  profile: DEEPSEEK
  display_name: DeepSeek
  base_url: https://api.deepseek.com
  model: deepseek-flash
  additional_models: []
  api_key: null
  timeout_seconds: 30
  max_retries: 0
  max_input_chars: 100000
  max_output_tokens: 8192
  temperature: 0.0
  prompt_version: plan-extract-v14
  accept_ai_clause_treatments: false
cache:
  enabled: false
  max_entries_per_namespace: 64
  company_ttl_seconds: 86400
  financial_ttl_seconds: 86400
  news_ttl_seconds: 900
research:
  enabled: false
  proposal_enabled: false
  ordinary_rules_enabled: false
  allow_supplement_import: true
  auto_fetch_company_data: false
  tushare_supplements: []
  supplement_scope: ""
  max_concurrent_jobs: 1
  template_version: cn-daily-plan-v1
charts: {enhanced_enabled: false}
notifications: {external_enabled: false, destinations: {}}
```

示例端点、模型名只说明格式。首轮建议禁用传输重试以便核算。逐批修改已有键，不重复添加 YAML 块。改配置前停止任务并等进程退出，改后重启再确认实际能力。每轮备份配置的脱敏差异。

| 批次 | 在基线上逐项变更 | 核对 |
|---|---|---|
| P0/P1 | 仅在授权后填 `tushare.token`、核准 `api_url`、`stock_probe_symbols`。认证后置 `research.enabled=true`。对照 `cache.enabled=false/true`。 | 只切 L1，业务数据与旧监控缓存不变。 |
| P2 | `charts.enhanced_enabled=true` | `enhancedEnabled` 与 `canPrepare` 分开验证，图表不隐含研究权限。 |
| P3 | 核准 `ai.profile`、`base_url`、`model`、`api_key`。 | `RESEARCH_REPORT` 可用，建议仍关闭。 |
| P4 | 按 §6 单独配置 `notifications.destinations`，最后开启 `notifications.external_enabled`。 | 目标、凭据、订阅与收件范围一致。 |
| P5 | 保留研究，置 `research.proposal_enabled=true`、`ai.accept_ai_clause_treatments=true`，确认 v14。普通批次才设 `research.ordinary_rules_enabled=true`。 | 研究关闭会限制建议和自动资料，建议关闭会限制普通规则。 |
| P6 | 保留研究，置 `research.auto_fetch_company_data=true`，按 §8 填白名单与版本。 | 未授权源不在名单中，导入开关独立。 |

只做本地配置解析，输出不包含配置值。

```powershell
& $py -B -c "from trade_plan_monitor.config import load_application_config; load_application_config('config/app.yaml'); print('CONFIG_OK')"
if ($LASTEXITCODE) { throw 'Invalid configuration' }
```

## 3. 权限核验、启动与请求约定

### 3.1 行情与模型权限矩阵

按**当前端点、具体账号、接口、有效期、限频、可用历史跨度和数据使用范围**登记。积分仅供官方账号准备参考，兼容服务按实际授权验收。能登录、看到旧数据或有一种分钟权限均不足以证明其他接口可用。只批准研究单股时，不运行扩大到全批次的探测。

| 功能 | 需要的接口、权限和验据 | 缺失时 |
|---|---|---|
| 股票语义与监控 | 日历 `trade_cal`、涨跌停 `stk_limit`、未复权日线 `daily`、股票实时分钟 `rt_min` 与当日累计 `rt_min_daily`。首个标的须有完整交易，10 只不同的规范 A 股按实际许可填入。 | 认证不完整不得判实时通过。已有兼容语义时仍逐项复核当前权限。 |
| 研究日线 | [trade_cal](https://tushare.pro/document/2?doc_id=26)、[daily](https://tushare.pro/document/2?doc_id=27)、同源 [adj_factor](https://tushare.pro/document/2?doc_id=28)。官方日历和复权因子各标明 2000 积分起。 | 缺日历、正式收盘或因子即阻断。认证不证明因子权限。 |
| 停牌证明 | [suspend_d](https://tushare.pro/document/2?doc_id=214) 官方标明 2000 积分起。中间缺日按 `DAILY_BARS` 共用控制器核实，供应商授权仍需单查。 | `SUSPENSION_PROOF_BLOCKED_PERMISSION` 单列。不得用盘中停牌填全天或将整个日线权限误判为失效。 |
| 分钟和指数 | 股票实时两接口与历史 `stk_mins` 分开。历史分钟仅在相应同步场景核验。指数按需单独审批 `index_daily`、`idx_mins`、`rt_idx_min_daily`。 | 逐指数记就绪。沪深个股研究不要求指数授权。北交所不纳入本轮。 |
| 资料、通知 | §8 按接口、§6 按渠道和目标记录允许的数据、频率、接收权和脱敏回执。 | 缺一项只关闭该范围，完整覆盖仍待验。 |
| AI | 支持 `DEEPSEEK` 或 `OPENAI_COMPATIBLE`。批准实际模型 ID、HTTPS 主机和路径、上下文与输出容量、非流式结构化响应、计费与保存策略。服务端在根地址后附加 `/chat/completions`，避免重复路径。 | 逐操作记录 `reasonCodes`。无授权只能做本地预检。Claude Code 开发中转不自动获准接收业务数据。 |

### 3.2 按时段认证

先停 Web，再按[认证规程](../../docs/operations/live-certification.zh-CN.md)在 `trade_cal` 证明开市的日期执行。以下两条命令会真实联网，各自取得授权后单独运行。股票仅限上海时间 13:02–14:55 或 15:20–16:30。指数另选 09:40–11:25、13:10–14:55 或 15:20–16:30。

```powershell
& $py scripts/run_tushare_live_contract.py stock --authorize LPC005_STOCK_LIVE_CERTIFICATION --config config/app.yaml
```

```powershell
& $py scripts/run_tushare_live_contract.py index --authorize LPC007_BOARD_INDEX_LIVE_CERTIFICATION --config config/app.yaml
```

- 股票要求 `CERTIFIED`、5 项 `READY`、分钟时间标签已验证。复核首只午间 11:30 和 13:01 边界、端点、SDK 1.4.29、时间、范围与完整性。不得只看退出码。遇 `NOT_RUN_MARKET_WINDOW` 改约，`CERTIFIED_VISIBLE_BLOCK`、`BLOCKED_PERMISSION` 分项处理，`RATE_LIMITED` 立即停。认证串行间隔至少 1.25 秒，每次 15 秒超时，重试 0 次。
- 核对 `data/live-certification/tushare-stock-live.json` 和可选的 `tushare-board-index-live.json`。区分原始 profile 的 7 天健康证据与 [运行时持久语义](../../src/trade_plan_monitor/runtime/provider_contract.py) 的 `stock-semantic.json`。兼容语义不因时间推移自动失效，旧状态也不证明今天可取数。语义不符须重新认证，不改时间戳或手工伪造。

### 3.3 启动与观测

先用 P0 无凭据基线。带有效行情认证的进程即使没有启用计划也可能调度日历请求，启动前须批准该后台流量。分别统计启动、监控、研究、模型和通知。本文的零请求只针对指定动作或指定外部服务。

```powershell
.\.venv\Scripts\trade-plan-monitor.exe web --config config/app.yaml --host 127.0.0.1 --port 8765
```

另开 PowerShell 在同机仅读取摘要，避免输出完整配置和响应。

```powershell
$api = 'http://127.0.0.1:8765/api/v1'
$h = @{ 'X-Monitor-Contract-Version' = '2' }
(Invoke-WebRequest "$api/health" -Headers $h -UseBasicParsing).StatusCode
(Invoke-RestMethod "$api/research/capabilities").operations | Select-Object operation,available,canImport,reasonCodes
Invoke-RestMethod "$api/charts/capabilities" | Select-Object enhancedEnabled,canPrepare
(Invoke-RestMethod "$api/notification-targets").externalEnabled
```

- 浏览器用 `http://127.0.0.1:8765` 同源操作。在 `/system` 分别核对依赖、运行进度、数据资格与心跳。P0 缺凭据允许明确降级，实时验收须证明对应能力可用、时间戳推进。健康 200 不能替代数据核验。刷新旧前端，确认不匹配的协议和错误来源在写入前被拒绝。
- 以 [v2 契约](../../openapi.runtime-status.json) 为准。以下表格的路径相对 `/api/v1`。JSON 写请求逐动作生成 `Idempotency-Key`，可用 `[guid]::NewGuid().ToString('N')`。同操作同正文重放须复用原键，禁止重复扣费或落库。换正文沿用旧键应冲突。未知结果先查原记录，禁止换键盲重发。
- 研究请求返回 202 时按 `jobId` 轮询 `GET /research/jobs/{jobId}`。只有 `SUCCEEDED` 且 `resultId` 可读取才进入下一步。留存 `stage/status/errorCode/warnings`。遇 `FAILED` 排查原始原因，`RECONFIRM_REQUIRED` 重新预览确认，`UNKNOWN` 查服务商和本地记录。提取使用独立操作接口。
- 建议用浏览器网络面板现场核对，禁止导出含明文的请求。将重放、错误来源、过期摘要和并发写入放在 LAB。联调记录用同一运行编号关联各阶段，轮询只查状态。超过批准的等待时间先查任务及服务商流水，保留原键，不把客户端超时当作后端撤销。

## 4. P1、P2 · 无计划研究、缓存与图表

### 4.1 P1 · 从空库到可追溯快照

按[数据验证记录](../../docs/verification/quantdinger-m1.zh-CN.md)执行 V01、V02。D 是上海时区已完成且有正式数据的最近目标交易日。15:00 后也要等上游发布。示例代码仅说明格式，换成授权样本。

1. 在 `/plans` 打开 AI 个股投研，确认启用计划数为 0。向 `POST /research/snapshots` 提交下列正文。空库须提示 `RESEARCH_HISTORY_MISSING`，研究联网 0 次，无新快照。

```json
{"symbol":"600000.SH","allowFetch":false}
```

2. 经确认改为 `allowFetch=true` 并换键。按 §3.3 跟踪。核对从目标日前 800 个自然日开始的日历和最多 500 个已收盘交易日的日线及因子。只取选中标的，不混指数、分钟或未来数据。同键重放不新建任务或快照。再用新键关闭补数，应可本地重建，允许 `snapshotId` 改变，相同输入的 `seriesHash` 一致。
3. 用 `GET /research/snapshots/{snapshotId}` 保存字段摘要。核对 `asOf/tradeDate/retrievedAt/snapshotId/snapshotHash/sourceRevision/seriesHash/basisId/formulaVersion` 及 `identity/diagnostics/gaps/quality/levels/evidence`。抽首尾、除权前后及中间日，独立对照原始价元 ×100 转分、手 ×100 转股、千元 ×1000 转元。前复权按原价 ×当日因子 ÷锚日因子。按相同舍入口径重算，前 20、60 日窗口排除 D，预热不足不得补零。
4. F10 用无计划标的验证中间停牌缺口。只接受有全日证据的缺日，部分停牌、缺因子、末日缺失或无权限不得发布不完整序列。留取停牌证明或具体阻断码。F03、F04、F19 的更正与并发在 §9 复验。
5. F13、F14 在资料不可用时，从同一入口分别选文件与粘贴下例结构。接口调用时将该对象作为 `supplement`，并在外层填写同一 `symbol` 与 `allowFetch=false`。下例只用于 LAB，真实材料须换成该股当时可见、已获使用权的资料。关闭联网，核对导入来源与缺口。对沪深主板、科创板和创业板交叉测试 4×4，正确 4 组通过，错配 12 组以 `RESEARCH_IDENTITY_CONFLICT` 拒绝。缺失身份不得猜测。关闭 `research.allow_supplement_import` 后入口不可用，直调返回 403 `RESEARCH_IMPORT_DISABLED`。

```json
{"schemaVersion":"research-supplement-v1","symbol":"600000.SH","company":{"name":"浦发银行","board":"沪市主板","source":"manual-check","exchange":"SSE","asOf":"2026-01-05T15:00:00+08:00"},"news":[]}
```

### 4.2 P2 · 行情对照与浏览器验收

按[图表验证记录](../../docs/verification/quantdinger-m1c.zh-CN.md)执行 V10、F12。先查 `GET /charts/capabilities`，在 `/stocks/:symbol` 和报告回看页用开发者工具核对 `GET /symbols/{symbol}/chart-series`。记录 `interval/startAt/endAt`，时间带偏移并将加号编码为 `%2B`。

分钟正例另用获批隔离监控实例或其停写后经验证的副本。先核实该标的已有完整交易日历和本地 1 分钟及 5 分钟完成记录，记录最早、最晚、数量和时区，再选相同时间区间。认证探测与研究日线补数都不能代填分钟表。无样本时只验空态，分钟正例保留阻塞。

| 用例 | 操作和通过条件 |
|---|---|
| C1 | `DAILY` 比较当前与指定 `snapshotId` 的冻结图。错股或不存在返回 404。校对 `seriesHash`、原价与前复权标签、成交量、K 线顺序 `[open,close,low,high]`，按该版本核算 MA20、MACD、RSI14、ATR14。日线柱为 2×(DIF−DEA)。 |
| C2 | 用已授权监控落库的真实分钟样本切换 `ONE_MINUTE`、`FIVE_MINUTES`，不带快照。分钟用原价和股数。核对五分钟聚合、预热、唯一 `ta-v1` 和 DIF−DEA 柱。只读切图无额外外部补数。LAB 含预热 10000 根成功，10001 根返回 422 `CHART_WINDOW_TOO_LARGE`。 |
| C3 | LAB 移去一个交易日和末段已完结分钟，须断线并标缺口。午休、休市、尚未完结区段无假断档。360、820、1440 px 下快切、缩放、键盘操作、刷新，旧请求不得覆盖新选择，表格每页至多 50 条，页面无横向溢出。关闭增强图后旧分钟图可用。 |

### 4.3 L1 与 SQLite 对照

- V13、V15 在相同冻结数据上分别关闭、开启 L1，重启清除内存后各读 20 次。用 `tests/integration/test_cache_equivalence.py`、`tests/integration/test_option2_cache.py` 的计数口径，正文加载 20 对 1，结果摘要相同，外部调用 0。修订查询另计。实机分别记冷读、热读 p95、峰值内存和 SQL 次数。预先填写性能预算，未达预算可保持 L1 关闭，不宣称必然提速。
- LAB 容量 2，按 A、B、A、C 访问应淘汰 B。每类资源同键 10 路冷读只加载 1 次。取消、异常和主动失效后可重取。L1 故障旁路，分钟缺可信修订时旁路，不得跨账户或版本复用。SQLite 修订核验失败的当前读取返回 503，严禁返回旧值。V14 见 §9。
- 对照[联合基线 §3](../../docs/verification/option2.zh-CN.md)，图表、报告、建议分别采样。另报含首次冷读的全组 p95，取 20 个耗时升序第 19 个，峰值取 `tracemalloc` 增量。两组修订核验基线分别为 140、60、60 次，发生偏差须解释。原建议样本开启 L1 后 p95 从 34.657 ms 变为 37.881 ms，不能用正文加载减少代替时延验收。

## 5. P3 · AI 报告与证据核验

按[报告验收](../../docs/verification/quantdinger-m2.zh-CN.md)执行。建议沪深各 1 份真实报告，另保留 1 个资料不足样本。每份由业务验收人逐条复核，记录通过条数和总条数。

1. 在 `GET /research/capabilities` 分别记录 `RESEARCH_REPORT`、`PLAN_PROPOSAL`、`EXTRACT_PLAN` 的 `providerId/modelBindingHash/available/canImport/reasonCodes`。每次按具体操作取值。切换同名模型或配置后重读能力，不沿用旧摘要。
2. 用 `snapshotId/snapshotHash/providerId/modelBindingHash` 调 `POST /research/report-previews`。本机核对 `requestBody/omissions`，确认标的、时点、裁剪、引用和可外发字段。预览、取消、换股均应推理 0 次。V07、F07 在 LAB 的导入摘要中放入虚构账号、成本、密钥样例，检查阻断或清理后请求及日志均无原值。绝不把探针发给真实模型。
3. 人工批准本次预览后用 `previewId/previewHash/providerId/modelBindingHash` 调 `POST /research/reports`，按 §3.3 读 `GET /research/reports/{reportId}`。与服务商用量核对 1 次提交，记录请求编号代号、耗时、输入输出 token 与费用。并发同键和过期 409 在 LAB 验。
4. V02、F08 比较 `rawDecision/rawConfidence` 与 `decision/confidence`，核实 `gateReasons/directionalAllowed/evidenceClaims/reportHash`。必需证据不全、覆盖率低于 60%、新鲜度低于 50% 或冲突率高于 25% 时禁止方向结论，落为 `HOLD` 且置信度至多 35。LAB 周五至周一 5/8、新鲜度 20%，`BUY/90` 应为 `HOLD/35`。逐条追溯日期、价位类型、单位和风险，剔除无效引用，拒绝无依据价位和开空表述。通过要求关键事实全部可溯源，虚构和未来引用均为 0。
5. 用 `GET /research/reports?symbol=600000.SH` 验证游标翻页、同股两版显式选版、引用跳图和重启回看。切换图表开关，旧报告内容与绑定快照不变，回看不再扣费。检查计划、模拟仓、站内事件和外发计数无新增。

## 6. P4 · 多渠道端到端投递

### 6.1 目标、凭据与权限

按[渠道配置与分批验收](../../docs/verification/quantdinger-m2n.zh-CN.md)，在 LIVE-N 替换同名配置段。示例域名不可用于实发。每个目标独立引用，进程环境变量 `TPM_NOTIFICATION_DESK` 对应 `notifications/desk`，值为下表所列单个 JSON 对象。由凭据管理员安全注入，重启使进程继承。只验存在性，严禁回显。

```yaml
notifications:
  external_enabled: false
  destinations:
    desk:
      channel: WEBHOOK
      destination_id: pilot-1
      destination_revision: 1
      credential_ref: notifications/desk
      allowlisted_hosts: [alerts.example.org]
```

| 顺序 | 凭据字段 | 需验证的权限与收件证据 |
|---|---|---|
| 1 · `WEBHOOK` | `url` | 仅此类设精确 HTTPS 主机白名单。无查询串或跳转。接收端有写入权限，核对入站时间、脱敏摘要和返回码。 |
| 2 · `FEISHU` | `token`，按需 `secret` | 测试群机器人可发言，签名、时钟、来源或关键词规则匹配，核对业务成功及群内消息。 |
| 3 · `DINGTALK` | `token`，按需 `secret` | 独立机器人与安全策略，验签、业务码与群内到达。 |
| 4 · `WECOM` | `token` | 群机器人有效、允许来源，核对业务码、实际群与内容。 |
| 5 · `EMAIL` | `host/port/username/password/sender/recipient` | 开 SMTP、授权发件人与单个收件人。可选整数端口，默认 465 TLS 或 587 STARTTLS。核对收件箱、垃圾箱、退信与脱敏主题。 |
| 6 · `TELEGRAM` | `token/chat_id` | 单独确认网络可达和机器人发言权，数字会话标识可带负号，核对指定会话。 |
| 7 · `DISCORD` | `webhook_id/token` | 单独批准目标频道的 Webhook，核对实际频道、时间和条数。 |

### 6.2 V11 · 测试消息与真实事件分开签收

1. 先在 `/system` 查 `GET /notification-targets`，用 `POST /notification-targets` 创建禁用目标，填写 `alias/channel/categories/symbols/destinationId/destinationRevision/enabled`。只选获批单股和类别，空标的列表代表全部。核对 `TRADE` 对应买卖、`RISK` 对应风险退出、`REMINDER` 对应提醒。
2. **系统没有只发测试的总开关。** 确认无合格事件后才开启全局并重启。用 `PUT /notification-targets/{targetId}` 携完整目标和最新 `expectedRevision`，逐个开启。重读版本，在 `POST /notification-targets/{targetId}/test` 确认 `confirmed=true`、`expectedRevision/destinationId/destinationRevision`。合成消息到达 1 次，不产生业务事件。每个目标单独核收并关闭。
3. 在单独批准的监控实例，等目标启用后自然产生合规的 `DailyAlertEvent`。在 `/alerts` 对照 `GET /notification-deliveries?eventId=...` 的目标、尝试次数、时间和内容。每个应收目标仅到达 1 次，其余 0 次。HTTP 200 仍要核对业务码。`SENT` 仅证明服务受理，须收件人独立确认。无真实触发则记阻塞，禁止补改时间、重放历史或启用本次草稿造事件。
4. 人工重试仅限核实未送达、仍获准且 `canRetry=true` 的单目标。对 `POST /notification-deliveries/{deliveryId}/retry` 用相同确认字段，`expectedRevision` 取投递版本。保留原回执及独立 `retryBlockReason`。结果不明先对账，不自动补发。

### 6.3 LAB · 真实外联断开后复验

- F05、F06、F18 在排队、最后准入、SMTP 登录后分别使事件达到 5 分钟、已读确认、权限撤销或代次变化。失效时正文交付 0 次，终态按钮不可用，绕过界面重试返回 409。多目标失败相互隔离。
- F09、F16 模拟单目标停用持久化失败、崩溃、换绑 A→B 并递增 `destination_revision`。重启后关闭期和旧目标事件均不补投。用假令牌、回显响应、重定向和 DEBUG 日志核实无凭据、完整地址和私有持仓。
- F17 测 SMTP 454、450 临时拒绝，535、550 永久拒绝，正文提交后异常响应或超时为 `UNKNOWN`。可重试故障按 30、60、300 秒退避，含首次至多 4 次。新事件在第 390 秒已过期时仅 3 次，不能为凑次数重发。

## 7. P5 · 从报告到未启用草稿

### 7.1 首批只开严重风险与提醒

参照[建议](../../docs/verification/quantdinger-m3.zh-CN.md)与[工作台](../../docs/verification/quantdinger-m4.zh-CN.md)。在浏览器逐步操作，以下为需核对的网络顺序。界面已发送的请求不再手工重复。

| 步骤 | 输入与操作 | 验收条件 |
|---|---|---|
| D1 | `GET /simulation-position-inventory?symbol=600000.SH&asOfTradeDate=YYYY-MM-DD`，用真实标的和报告日。 | 登记含已知零仓用 `REGISTERED` 和最新 `inventoryRevision`。仅未登记可用 `MANUAL`、修订为 `null`，不自动登记。`UNSUPPORTED` 阻断。未知可卖量不得推定。 |
| D2 | `POST /research/plan-inputs` 传 `reportId/reportHash/providerId/modelBindingHash/asOfTradeDate/positionSource/inventoryRevision`、`templateVersion=cn-daily-plan-v1` 和数量。 | 用建议绑定。按股输入，100 股整倍，`coreQty+tacticalQty=currentQty` 且不超 `maxQty`。登记值服从账本。私有 `costFen` 不外发。核对每个候选的证据、价格单位、取整与用途。 |
| D3 | `POST /research/plan-inputs/{inputId}/confirm` 提交 `inputHash/modelBindingHash/selectedCandidates/excludedCandidateIds`。保留项逐一核对 `candidateId/evidenceRefs/levelId/priceFen/purpose`。 | 保留与排除互斥且完整。仅选 `SEVERE_EXIT` 或 `REMINDER`。未选、全排除、未确认、重复或错引均不得推理。成功后核对最新 `requestBody`，确认只含获批上下文。 |
| D4 | 人工提交 `POST /research/proposals`，取确认返回的 `inputId/inputHash/previewHash/providerId/modelBindingHash`。按任务读 `GET /research/proposals/{proposalId}`。 | 对照 `rules/sectionA/sectionB/issues/proposalHash`。价位、数量、方向和证据逐项一致，B 含标题至多 5 行。F15 严重风险退出不可写成仅提醒。错误结果禁止带入。 |
| D5 | 核对 `importable`、提取模型 `canImport` 与 `requiredInputChars` 容量。用 `proposalHash/providerId/modelBindingHash` 和提取绑定调 `POST /research/proposals/{proposalId}/prepare-import`。 | 先取消覆盖，旧文不变，再明确同意。记录 `importId/sourceHash`，`sourceText` 逐字等于 A，不含 B。v12、条款关闭、容量不足、模型变动均不能截断带入。 |
| D6 | 用户触发 `POST /plan-extractions`，用 `providerId/sourceText/researchImportId`，其中关联值为 `importId`，空库 `expectedRevision=0`。按 202 返回的 `operationId` 查 `GET /plan-extractions/{operation_id}`。 | `SUCCEEDED` 后按原文、提取、结构预览三方核对。比较符、价位、数量、量能窗口、退出范围全部一致。失败或不确定不自动重发。 |
| D7 | 原文未改且核对通过时，观察自动提交 `POST /plan-drafts`，含最新 `expectedRevision/extractionId/sourceText/planJson/dailyMapping/researchImportId`。编辑路径重新提取、核对双摘要与差异，明确确认后手动保存。 | 用 `GET /plan-versions/{version_id}` 核实每条成功路径仅 1 个 `DRAFT`，可回溯快照、报告、输入、建议、带入和提取。刷新及重启后仍未审核、未启用，持仓与外发不变。到此停止。 |

### 7.2 差错与普通规则独立批次

- V03、V04 在 LAB 用固定 v14 样本核对 3 条规则、4 个数量。11.25 和 15.88 元相等时严格比较不触发。前 5 日均量 1000，1499 未达，1500 达标。分别篡改等号、方向、数量放大 100 倍、遗漏、核心仓与映射，每次必须定位差异且草稿增量 0。
- V05、F02 在确认后、提取后、保存前分别变更仓位上限、启用修订、标的、收盘或相同 ID 的模型绑定。旧建议只读，过时写入拒绝，旧摘要 409。并发只留一个有效确认，保存故障时草稿与关联同回滚。刷新不能恢复发送授权。
- V09 独立审批后开启普通规则并复跑 D1–D7，实机仍止于草稿。买入价与开盘上限同取已核验前低，检查低价触及且收盘相等，独立风险价有证据。核对 `A1/A2/REDUCE/ORDINARY_EXIT`。若样本不满足条件，记录拒绝并另选合规样本。
- 仅在 LAB 的模拟账本审核并启用测试版本。上限 1800、核心 600、两笔各 600 股，覆盖空、半、满机动仓、超开盘上限和未知成交。F01 首笔未确认、冲正或被替换，旧第二笔不可执行，冲正或替换后尝试启用返回 409，重新生成再核验。满仓不加买，普通退出保核心，严重风险优先，退出后禁买。

## 8. P6 · 六个补充数据源逐项授权与验证

按[字段和时点对照表](../../docs/verification/option2-sources.zh-CN.md)执行。以下展示全量白名单，单源轮次只留已授权的一项。每项先用独立冷库或无该样本的隔离副本，再验组合。变更账号或权限即更新非敏感的 `supplement_scope`。保留其他批次已批准的配置。

```yaml
research:
  enabled: true
  auto_fetch_company_data: true
  allow_supplement_import: true
  tushare_supplements: [stock_basic, namechange, daily_basic, fina_indicator, income, anns_d]
  supplement_scope: account-v1
```

| 接口及官方参考 | 逐项取样及判定 |
|---|---|
| [stock_basic](https://tushare.pro/document/2?doc_id=25) · 2000 积分，每分钟 50 次 | 查同股名称、交易所、板块、上市日和币种。按实际观察时点，盘后看到的当前名称不能回填盘前。 |
| [namechange](https://tushare.pro/document/2?doc_id=100) · 逐账号确认 | 取唯一有效名称，`start_date`、`ann_date` 均早于 D，`end_date` 为空或不早于 D。核实曾更名样本及冲突。 |
| [daily_basic](https://tushare.pro/document/2?doc_id=32) · 单独验证 | 取 D−10…D−1 最近一条。`total_mv` ×10000 转元，`pe/pb` 为倍数，D 当日数不得前移。 |
| [fina_indicator](https://tushare.pro/document/2?doc_id=79) · 2000 积分 | D−400…D−1，`end_date` ≤ `ann_date` < D。核对年初累计或全年，`or_yoy/roe` 为百分数，`current_ratio` 为倍数。 |
| [income](https://tushare.pro/document/2?doc_id=33) · 2000 积分 | D−400…D−1，选一般企业合并报表 `report_type=1`、`comp_type=1`。`ann_date/f_ann_date` 齐全，较晚者不早于报告期末且早于 D。营收为正时复算 `profit_margin=100*n_income/revenue`。 |
| [anns_d](https://tushare.pro/document/2?doc_id=176) · 单独开通公告数据 | D−6…D，截止取采集时刻与 D 日 15:00 的较早者。缺时间或零点按次自然日 00:00 可用。去重后至多 100 条，只验标题，不下载正文。 |

1. 在 §4.1 使用新键、同一授权股、`allowFetch=true` 且不传 `supplement`。按每源核对请求参数、行数、可见性、单位和 `evidence.collection.supplementSources` 中的 `source/digest/fetchedAt/expiresAt`。成功空集只证明可访问。财务正例应含一般企业，银行样本不能代验。
2. 对照 `diagnostics[].field`、`SUPPLEMENT_DENIED`、`SUPPLEMENT_FETCH_FAILED`。拒权至少等待 300 秒且共享冷却结束才可重新授权取数。核对 `newsStatus` 的 `headline_only/no_matches/fetch_failed/not_configured`。一个源失败不得清空其他证据，失败时可传 §4.1 的同股导入对象跳过自动补采。
3. V13、F11 关闭联网复读及重启。缺失或过期应报 `SUPPLEMENT_MISSING`、`SUPPLEMENT_EXPIRED`，外部请求 0。LAB 公告第 899 秒重启，再过 1 秒过期，公司与财务第 86400 秒过期。将有效期缩短到 300 秒，第 301 秒核对补采和旧证据资格均已过期。采用持久到期与当前策略中更早者，L1 不延长，历史回看保留。组合通过后重跑 P3、P5，比较新旧证据变化。

## 9. P7 · 联合故障、回退与再升级

### 9.1 LAB 联合检查

在候选构建和受控副本上复跑[联合回归](../../docs/verification/option2.zh-CN.md#commands)。按下表保存操作前后摘要、计数和错误码。对真实环境只做批准的正常流程、无副作用回看和受控开关验证。

| 编号 | 故障和通过条件 |
|---|---|
| V14 · F03 F04 F19 | 首次发布前并发更正日线，旧结果须被拦截，检查 `RESEARCH_SOURCE_CHANGED`。使用生产观察器更正中间因子，条数、末日不变。回滚时原图可读，提交后重建前阻断当前图及带入，检查 `SERIES_REFRESH_PENDING`。重建后修订、哈希和 MA20 变化，历史图表报告不变。首次保存等价日历不连带失效，真正更正只影响对应市场。开关 L1、重启各复核。 |
| V06 V07 | 同时阻塞行情和模型，慢目标与快目标并行。按固定样本验证监控心跳推进至修订 2、站内事件 1 个，500 股整单模拟成交重放只记一次。已发请求超时保留不确定状态，重启不盲发，旧报告可读。核查网络、数据库与日志，无未经批准的外发或敏感值。 |
| V08 V12 | 分别从 v1、v2 出发完成双向往返。每轮手工粘贴独立保存，旧计划、图表、回执可读。分别关研究、增强图、外发。浏览、回测、报告、建议、草稿不得带来外发。检查监控继续、无重复提取、站内事件和桌面权限独立。 |

### 9.2 V16 · 备份、切换、恢复

1. 严格按[运维步骤及命令](../../docs/operations/option2.zh-CN.md)演练。升级前、新增写入后、切换前用 `SQLiteBackupService` 建备份，经 `verify_sqlite_backup` 校验，`integrity_check` 为 `ok`、`foreign_key_check` 无记录。记录路径代号、大小、时间、迁移头、哈希，另存轮转 30 份之外。禁止直接复制运行库、`-wal` 或 `-shm`。
2. 在隔离副本走 `0031_official_close_revocation` → `0032_research` → `0033_external_delivery`。按运维文档提供独立可信归档 `TPM_COMPAT_0032_WHEEL/TPM_COMPAT_0032_SHA256` 和 `TPM_COMPAT_0033_WHEEL/TPM_COMPAT_0033_SHA256`，复跑 `tests/integration/test_option2_migration.py`、`tests/integration/test_sqlite_backup.py`。各匹配版本用 `PersistentPlanWebLifecycle`、`create_monitor_composition` 顺序启动，缺归档不得以现场构建替代历史通过。
3. 在新增写入后取基线，核对 20 张业务、5 张研究、3 张投递表的条数、主键、摘要和来源关联。旧构建必须先验证迁移链与头匹配，0031 程序不得打开已升级库。恢复到新路径，关外联，先验兼容构建再升回候选。固定样本中草稿、100 股模拟成交、200 股持仓与回执保留，重复投递 0 次。记录停止至恢复用时、最后写入点和差异。禁止用升级前备份直接覆盖新增写入。 匹配旧模板时移除该构建不识别的配置键，禁止降级迁移或手工修改 `alembic_version`。

### 9.3 紧急停止与恢复顺序

- 发现泄漏、越权、错误交易语义、重复计费或投递、仓位变化、时间穿越、不可恢复写入，立即停止受影响批次并冻结放行。先阻断对应外联、停止新任务，隔离受影响账号和目标，清点在途及未知回执。保存脱敏证据并通知负责人。只删除凭据不足以证明停发。
- 渠道按目标停用，必要时全局关闭。普通规则 → 建议 → 自动资料 → 研究逐级关闭，按需关闭增强图与 L1。每次重启复查能力，保留站内提醒、原分钟图、手工工作台和历史回看。数据库异常按 §9.2 走验证副本。修复后重跑原失败项、相邻链路和 P7，经重新批准按批恢复，历史消息不补发。

## 10. V17 · 验收记录与放行

### 10.1 排期与现场记录单

建议在首个交易日前完成 P0 和 LAB 负例。交易日盘中按批准时段取认证和分钟证据，收盘发布后做 P1–P3。P4 单列收件窗口。下一有效窗口完成 P5、P6 与 P7。若跨日引发版本失效，重建快照与确认链，不改系统时钟。排期和首轮样本量为建议，业务规则与权限限制按前文执行。

将下表按批次、接口、模型、目标及运行编号复制到受控验收记录，全部初始为待执行。对外共享的[试点登记](../../docs/verification/option2-pilots.zh-CN.md)只追加脱敏摘要。记录上海时间及偏移，失败也留证。

| 记录项 | 必填内容 |
|---|---|
| 运行与责任 | 编号 ____，批次及任务 ____，V/F 用例 ____，环境 ____，起止 ____，操作者 ____，独立验收人 ____ |
| 基线 | Git SHA ____，wheel 与前端摘要 ____，依赖版本 ____，配置差异 ____，迁移头 ____，备份与恢复证据 ____ |
| 审批与预算 | A-MKT/A-AI/A-MSG/A-DB 编号与截止 ____，允许内容及收件范围 ____，频率、总次数、费用上限 ____，冷读、热读 p95、内存和恢复时限 ____ |
| 行情与模型 | 标的与 D ____，接口及权限版本 ____，实测请求数与耗时 ____，缺口与逐项对账 ____，模型绑定及用量 ____，核实事实数/总数 ____ |
| 证据链 | 快照与序列摘要 ____ → 预览与报告 ____ → 输入与确认 ____ → 建议 ____ → 带入与原文摘要 ____ → 提取 ____ → 草稿版本与状态 ____ |
| 每个收件目标 | 渠道与目标代号/修订 ____，测试或真实事件 ____，事件及投递代号 ____，尝试与回执 ____，应收/实收/重复 ____，收件人确认时间 ____ |
| 结论与清场 | 预期和实际 ____，证据索引 ____，偏差与负责人 ____，复验日期 ____，通过范围与关闭项 ____，凭据撤回和到期清理 ____，双人签字 ____ |

仅留必要代号、摘要、脱敏截图、命令结果和统计。不得提交真实库、备份、未脱敏请求、完整 HAR、凭据、收件地址、成本或账户。结束后关试点开关、核对未决任务，按批准期限保管证据并清理临时授权。

### 10.2 判定规则

- **通过** 要求范围内全部必验项通过且证据齐全、实际费用和资源消耗在批准预算内，独立复核人签字。真实主线至少完成 1 次空库至未启用草稿闭环，报告、建议和提取各有单独确认与用量。所有批次越权请求、错投、重复副作用和意外启用均为 0。
- **阻塞** 用于缺授权、样本、时段、受信构建、实际到达证据或计量。**失败** 用于行为不符或超预算。记录复现条件、责任人和复验窗口。预期拒绝须证明没有副作用。离线通过不能消除真实阻塞。
- **限定放行** 只覆盖已签字且能独立关闭的能力。失败或阻塞项及其依赖保持关闭，跨模块安全或恢复失败冻结整体。**全量通过** 须 P0–P7、V01–V17、F01–F19 均有对应层级证据，6 个资料源、7 类渠道、普通规则、真实分钟和恢复逐一签字。可选指数未纳入时列明范围。任何放行结论均不赋予启用计划、交易或扩大外发的权限。
