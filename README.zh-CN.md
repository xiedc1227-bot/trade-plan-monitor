# 交易计划监控系统（Trade Plan Monitor）

当前本地验证：[单一计划流程验收](docs/verification/2026-10-03-unified-plan.zh-CN.md)。真实供应商就绪度与部署是单独验证工作。

> 当前计划流程：[单一交易计划流程](docs/specifications/monitoring/SPEC-unified-plan.zh-CN.md)。在 /plans 粘贴原文、提取单一草稿、修改/审核、明确启用、按条件周期监测并明确模拟完整交易。不存在独立日线计划产品。基本面只在生成计划时审核；提醒和已读绝不改变持仓。已执行证据与范围限制见当前验证报告。

Trade Plan Monitor 是一款本地优先、AI 辅助、面向确定性 A 股交易计划的监控工具。它把经审核的计划和规范化行情转化为可解释提醒，不会自动下单。

[English](README.md)

## QuantDinger 方案二 · 可选投研与提醒

在 `/plans` 选择标的并准备资料。核对收盘时点、证据和模型请求后生成报告，再确认交易条件。工作台只带入建议的 A 段。核对提取结果后，流程止于未启用的 `DRAFT`。后续审核、启用与整单模拟交易都需要单独操作。

研究、计划建议、普通交易规则、增强图表、补充资料采集、对外通知和 L1 缓存默认关闭。SQLite 保存历史和回执。打开资料采集前需逐项授权。模型结果未知时请先查历史记录，系统不会自动重发。

- [配置与回退](docs/operations/option2.zh-CN.md) · [数据源与过期规则](docs/verification/option2-sources.zh-CN.md)
- [M5 开发清单](docs/QuantDinger/quantdinger-development-tasks.zh-CN.md) · [版本与联合验收记录](docs/verification/option2.zh-CN.md) · [分渠道配置](docs/verification/quantdinger-m2n.zh-CN.md)

## 现有交易计划版本

Schema9 新增明确的单证券模拟 OPEN_COST_CAP/MARKET_VALUE_CAP 上限，支持纯金额与股数金额并用。数量保持冻结，在批准前和整笔执行前分别检查当前完整金额条件。开仓成本须另行明确确认。参见 [P3 操作说明](docs/operations/market-linkage-p3.zh-CN.md)、[规格](docs/specifications/monitoring/SPEC-market-linkage-p3.zh-CN.md)及[当前验收状态](docs/verification/2026-10-26-market-linkage-p3.zh-CN.md)。

Schema 8 新增审核过的 ATR14／收盘档位（先于大盘折减）、明确费用估算和可选 REQUIRED 买入门槛。确认时冻结 Q0，当前报价只重算费用、不改量；P1 批准与整笔模拟仍分开。参见 [P2 操作说明](docs/operations/market-linkage-p2.zh-CN.md)、[规格](docs/specifications/monitoring/SPEC-market-linkage-p2.zh-CN.md)及[验收证据](docs/verification/2026-10-26-market-linkage-p2.zh-CN.md)。

## 交易计划

当前 Schema 5 计划也可通过既有隔离回测入口使用明确的冻结研究输入。无需真实激活，服务器审核仍是权威。空操作脚本只产生证据，不改变库存。参见[回放指南与合成分钟/日线示例](docs/operations/unified-replay.zh-CN.md)及[回放验证](docs/verification/2026-10-03-unified-replay.zh-CN.md)。

在本地 Web 界面打开 `/plans`，提取单一 `plan-extract-v12` 候选，修改原文定义的条件和参数，登记明确的人工补充，保存、审核并启用。缺失的策略定义保持可见并阻止启用。修改原文或参数后，必须重新审核并绑定准确的保存版本。没有计划类型选择器或独立日线计划工作台。

原文覆盖展示强制条件遗漏，并将修复绑定准确保存版本的审核；只读就绪分别解释当前条件、执行及通知。定义完整的受支持条件可以反复求值，澄清、必要事实及批准仍须明确完成。缺值草稿就绪仅支持合法、未审核、未启用且owner完整唯一的Schema5草稿；Schema6–9不完整草稿或owner缺失／重复的草稿仍不可用／503（[R141](docs/verification/2026-10-27-plan-monitor-assurance.zh-CN.md#pma-r141--有界缺值草稿就绪查询不缩小规则范围)）。参见[操作指南](docs/operations/plan-monitor-assurance.zh-CN.md)及[指南交付](docs/verification/2026-10-27-plan-monitor-assurance.zh-CN.md#pma-r143--双语保证操作指南交付)。

[完整冻结回归仍为FAILED](docs/verification/2026-10-27-plan-monitor-assurance.zh-CN.md#pma-r140--完整冻结回归保留七项失败)，后续[完整来源浏览器验证](docs/verification/2026-10-27-plan-monitor-assurance.zh-CN.md#pma-r142--完整来源浏览器正例保留原计划阻断)属于人工辅助的定向证据。完整T22/A12、F083／原始03/04／C05及最终验收仍开放，真实提取为0/48。唯一一次实际安装审计在打开SQLite前停止，事实未采集，空数组不能证明没有计划。工程证据不代表语料验收、实际安装就绪或迁移用户数据库的许可。

Schema 7 新增原文许可、逐机会人工审核的两条日线联动 BUY 例外。`WEAK_MINIMUM` 仅在 `0.5*Q0 < minimum <= Q0`、STRONG 和 S1 成立时，批准恰好为兼容官方最小量的数量。`BROKEN_STRONG` 要求 STRONG、S2，以及人工明确填写不超过 Q0 和整笔容量的合法 Qe，输入框初始为空。批准冻结数量但不改变库存；另一次整笔模拟在原下一交易日窗口内消耗它一次。冻结研究使用明确事件及操作脚本，区分记录来源和研究假设。参见 [P1 操作说明](docs/operations/market-linkage-p1.zh-CN.md)、[任务](tasks/market-linkage-p1.zh-CN.md)及[当前验收状态](docs/verification/2026-10-24-market-linkage-p1.zh-CN.md)。

各条件声明所需证据周期。正式日线收盘确认的规则使用下一个交易所交易日，完整五分钟确认使用当前交易日；同一条件树可以组合两个周期，并使用同一个证据截止时间。可选价格区间、仓位分配元数据和技术风险分支依据原文，不强制补齐模板字段。先初始化独立 CORE/TACTICAL 模拟持仓，再明确确认当前提供的完整交易，数量固定为100股整数倍。服务端在同一事务中重新校验当前报价、日历、T+1、CORE保护、最大持仓、审核、原因和版本。提醒和已阅绝不交易。已确认技术风险义务保留原文规定的时序和经审核的解除方式。模拟库存与历史登记真实持仓及回测组合隔离；券商报告、部分成交和未知订单不属于此流程。

基本面由用户在生成计划时审核，不进入运行或模拟门禁。基本面与公告原文作为绑定审核的背景保留展示；混合句保留技术剩余片段及参数绑定。这种有限原文处理不能证明任意自然语言分类正确。Schema 1–4 原始字节、哈希和历史证据仍可读取，不进行转换；旧启用计划必须创建重新审核的当前版本。历史指数研究与回测保持隔离。

详见[当前规格](docs/specifications/monitoring/SPEC-unified-plan.zh-CN.md)及[最新本地验收](docs/verification/2026-10-03-unified-plan.zh-CN.md)。确定性离线检查不认证当前实时供应商，也不批准用户的来源计划。

## 运行恢复修订

正常安装式 Web 入口及打包前端现使用监控协议 `2`。兼容的行情源语义不因时间经过而失效；当前依赖可用性、恢复进展及逐计划数据资格分别核验。安全停止后，重启接续持久工作，不重放已完成判断，也不将提醒视为成交。配置变更采用安全停止 → 编辑 → 新进程。准确证据和限制见[操作指南](docs/operations/live-certification.zh-CN.md#运行恢复与正常重启)及[最终验收记录](docs/verification/2026-10-03-unified-plan.zh-CN.md)。当前计划操作使用独立库存上的明确整单模拟；当前 API 和界面不再提供真实成交登记。



## 产品状态

安装式命令在回环地址提供 Vue SPA、REST 和 WebSocket。后端负责持久计划/审核状态、监测证据、恢复进展和原子隔离模拟；浏览器展示后端投影。`/plans` 提供当前原文到启用流程，`/alerts` 提供受审计幂等已读，`/system` 解释运行进展与不可用依赖。缺少投影是类型化不可用响应；真实存储/服务故障仍是错误。

总览保留共用指数图表与成交额事实，并与计划判断分离。冻结指数条件计划与隔离回测保留原有研究解释；当前计划统一不新增指数判断。历史供应商观察不等于当前就绪度。`899050.BJ` 保留为已知 `DEFERRED` 身份，不属于当前交易范围。

回测 `sync`、`verify`、`run`、`list` 和 `prune` 使用隔离行情/结果库。[回测验收契约](docs/verification/backtest-acceptance.zh-CN.md) 保留固定回归预算。默认自动测试使用确定性供应商；真实 Tushare、AI 和 Webhook 操作需要各自授权。配置、认证及安全重启见[操作指南](docs/operations/live-certification.zh-CN.md)。

## 安全边界

- 实时系统是监控和提醒软件，不是券商、订单路由或投资顾问。每条可操作提醒都包含“仅提醒，不会自动下单”；隔离的离线 `BACKTEST` 生成明确标注的研究成交；当前计划流程只在隔离模拟库存中记录用户明确确认的整单模拟交易（保留已有 `daily-simulation-v1` 回执格式）。
- 计划必须类型化、经审核、版本化，并在激活后保持不可变。AI 输出在确定性校验和用户审核通过前始终是不可信草稿；提取和草稿保存都不会自动启用它。
- 价格按整数“分”保存，数量按整数“股”保存，A 股时间戳必须是带 `Asia/Shanghai` 时区的值。
- 行情缺失、过期、无权限或来源语义未验证时安全阻断。
- 板块指数数据不会生成统一大盘强弱观点或隐藏交易规则。没有指数条件的计划在参考指数数据缺失时保持原有判断。
- 这款个人工具的所有供应商凭证都直接保存在被 Git 忽略的 `config/app.yaml`；不读取环境变量或独立凭证文件。
- Web 监听只接受字面量 `127.0.0.1`；系统未实现登录鉴权。

## 快速开始

以下 PowerShell 流程从全新的源码检出启动已打包本地界面。依赖安装首次需要访问包注册表；验证和启动步骤不会调用真实 Tushare、AI 或 Webhook。

### 1. 环境要求

- CPython 3.14.x（`>=3.14,<3.15`）；当前开发验证版本为 Python 3.14.7。
- Node.js `^20.19.0`、`^22.13.0` 或 `>=24.0.0`，以及 npm 11.8.0。
- Windows PowerShell，当前目录为 `trade-plan-monitor/`。

### 2. 从全新检出安装

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Push-Location web
npm install --include=optional --no-package-lock
npm run build
Pop-Location
```

`npm run build` 保留常规 `web/dist/index.html` 输出，并将同一份完整构建复制到被忽略的 Python 包暂存目录。缺少这些资源时，安装式 Web 命令不会回退到当前工作目录或前端源码树。

### 3. 配置本地凭证

```powershell
Copy-Item config\app.example.yaml config\app.yaml
```

YAML 保存供应商设置以及直接配置的 Tushare/AI 凭证。纳入版本控制的示例使用可替换占位值，
选择已验证的 Tushare 兼容端点 `https://api.quicksync.cn`，并选择 DeepSeek 的 OpenAI 格式端点
`https://api.deepseek.com`、主模型 `deepseek-v4-flash` 和附加模型 `deepseek-v4-pro`。AI profile、
显示名称、Base URL、主模型和附加模型、超时、重试次数、输入上限、输出上限、温度和凭证都可以
修改。同一 `ai` 配置段下的所有模型共享该段的传输设置和凭证。本地副本 `config/app.yaml` 会被
Git 忽略。直接替换以下字段：

```yaml
tushare:
  token: replace-with-your-tushare-token
ai:
  api_key: replace-with-your-deepseek-api-key
```

`config/app.yaml` 是唯一凭证来源。不要提交它、数据库、备份或构建输出。

Web 启动时会校验严格 YAML，并为本次服务生命周期创建不可变的 AI 模型绑定。计划工作台会在
供应商下拉中列出每个已配置模型。通用监控的 `DEGRADED` 状态与此独立，也不能证明 Tushare
已就绪。

### 4. 启动已打包本地 Web 界面

```powershell
trade-plan-monitor web --config config/app.yaml --host 127.0.0.1 --port 8765
```

在同一台计算机上打开 `http://127.0.0.1:8765/`。使用 `Ctrl+C` 停止前台进程。必需的已认证 profile 缺失、过期、被篡改、端点/schema/范围不匹配或未就绪时，监控标题会诚实显示 `DEGRADED`、只读状态和没有下次轮询；打开 `/plans` 可使用 AI 草稿与持久计划管理。首次 lifespan 启动会创建或升级 `data/monitor.sqlite3`；之后启动时，计划保存、查询、导入、启用和停用都使用同一 SQLite 文件。数据库及其 WAL/SHM 伴随文件必须保持私密，且不得直接复制正在使用的 WAL 数据库作为备份。修改 `config/app.yaml` 时，先停止前台 Web/监控进程并等待其退出，再编辑文件并启动新进程。运行时不要编辑行情配置。启动因配置无效而拒绝时，在停止状态修正文件后重新启动。停止失败时，必须先解决故障，才能让另一实例使用同一数据库。仅刷新语义文件元数据无需重启。

### 5. 离线验证

```powershell
python -m trade_plan_monitor --help
python -m pytest tests/unit/test_package.py tests/integration/test_packaging.py -q
Push-Location web
npm test -- --run
npm run type-check
npm run build
Pop-Location
```

这些检查会验证安装入口、包内资源、前端测试、类型和生产构建，不会连接真实供应商。

### 浏览器、NVDA 与性能闸门

真实浏览器闸门使用确定性假 REST 契约，运行时不得提供供应商令牌。它在 Chromium 中覆盖
`/backtests`、`/backtests/new`、`/backtests/data` 与
`/backtests/:runId`，且不联系 Tushare、AI、Webhook 或任何其他外部服务。结果链路覆盖后端解析的参考市场覆盖、冻结指数资源、准确计划路径，以及跳转到持久化逐决策证据：

```powershell
Push-Location web
npm run build
npm run test:e2e -- tests/e2e/backtests.spec.ts tests/e2e/accessibility.spec.ts
Pop-Location
```

浏览器闸门必须在 320、768、1024 和 1440 CSS 像素下，以纯键盘导航、200% 文本和减少
动态效果运行。只有同时满足以下条件才算通过：无控制台或 API 失败、无 serious 或 critical
级 axe 违规、每个资源最多一个在途请求、每个活动任务只有一个且间隔至少两秒的轮询计时器、
任务终态或视图隐藏/卸载后不再轮询、每个结果表格页最多 100 行、权益点最多 2,000 个，并且
选择权益页签前 ECharts 字节数为零。已批准的验收配置仅包含 Chromium，不声称提供
Gecko/Firefox 兼容性证据。

在 Windows 上，对相同四条路由完成一次 NVDA 纯键盘检查。确认页面标题与标题层级、地标与
导航名称、字段标签与获得焦点的错误摘要链接、有标签的表格滚动、模态框焦点约束与恢复、页签
和分页状态、导出控件，以及作为图表精确替代的权益表格。轮询状态发生变化时只能播报一次，
不得抢夺焦点或重复播报未变化状态。把日期、浏览器/NVDA 版本、路由/清单结果及审核人记录在
Git 外；截图、追踪、下载、性能 profile 及其他原始证据也必须留在仓库外。

性能必须从生产构建开始测量：仅在精确回环地址提供服务，使用干净 Chromium profile、
1440×900 视口、4× CPU 降速和 20 ms 回环延迟。四条路由各执行 5 次预热导航和 20 次测量
导航。固定 p75 上限为 LCP ≤ 2.5 秒、INP ≤ 200 毫秒、CLS ≤ 0.10；交互延迟还必须满足
p95 ≤ 200 毫秒。排除 ECharts 的入口/共享包必须 ≤ 150 KiB gzip，每条非图表路由必须
≤ 100 KiB gzip，异步 ECharts 分块必须 ≤ 450 KiB gzip。性能 profile 与测量输出必须存放
在 Git 外；测量环境不可用或不稳定时应阻断闸门，不能降低阈值。

已审核原文回测自动检查数据，仅在需要时执行 `DATA_SYNC`，验证后离线执行 `BACKTEST_RUN`。点击开始授权本次数据准备；只读访问页面不授权。同步仍使用 `allowNetwork: true`、有界任务和取消机制。合成供应商与浏览器测试通过，不证明真实 Tushare 可用性或语义。

## 命令

除非命令本身切换目录，后端命令从 `trade-plan-monitor/` 运行，前端命令从 `web/` 运行。

| 命令 | 用途 | 当前可用性 |
|---|---|---|
| `trade-plan-monitor web --config config/app.yaml --host 127.0.0.1 --port 8765` | 提供已打包 SPA、API、WebSocket、配置文件驱动的 AI 草稿和持久计划管理 | 可用；WEBF05 惰性组合监控，并在实时前置条件验证前诚实报告只读 `DEGRADED`；缺失权威投影时保持不可用 |
| `python -m trade_plan_monitor --help` | 显示稳定的安装式命令面 | 可用 |
| `python -m pytest -q` | 运行完整后端测试 | 可用；离线 |
| `python -m ruff check --no-cache src tests` | 运行后端代码检查 | 可用；离线 |
| `python -m compileall -q src/trade_plan_monitor` | 编译检查后端模块 | 可用；离线 |
| `python scripts/generate_frontend_types.py --check` | 检测 OpenAPI/生成 TypeScript 漂移 | 可用；离线 |
| `npm test -- --run` | 运行前端单元测试 | 在 `web/` 中可用；离线 |
| `npm run type-check` | 检查 Vue 和 TypeScript | 在 `web/` 中可用；离线 |
| `npm run build` | 构建并暂存生产 SPA 资源 | 在 `web/` 中可用；安装依赖后离线 |
| `python -m trade_plan_monitor validate` | 分派配置/计划校验 | 注入式边界；独立控制台要求显式服务工厂 |
| `python -m trade_plan_monitor monitor --once` | 分派一次无界面监控周期 | 注入式边界；独立控制台要求显式服务工厂 |
| `python -m trade_plan_monitor replay` | 分派确定性回放 | 注入式边界；独立控制台要求显式服务工厂 |
| `python -m trade_plan_monitor backup` | 分派已验证在线备份 | 注入式边界；独立控制台要求显式服务工厂 |

当前独立控制台调用注入式边界命令时会抛出 `runtime service factory is not configured`。这是明确的组合未完成信号，不是成功的空操作。

## 架构

```text
经审核文本 ─→ AI 草稿 ─→ 类型化计划校验 ─→ 不可变活动计划
                                │                    │
Tushare ─→ 规范化完整 K 线 ─────┴──→ 确定性决策引擎
                                            │
                                            ▼
                                      事务 Outbox
                                            │
                                            ▼
                                        监控运行时
                                            │
                                            ▼
                       FastAPI REST/WebSocket + 已打包 Vue SPA
                                            │
                                            ▼
                                 仅 127.0.0.1:8765
```

目标运行时由一个 Python 进程统一管理 FastAPI 生命周期、监控运行时、确定性决策引擎、SQLite WAL 状态和本地 Vue SPA。同步 Tushare 工作和异步 AI 工作使用彼此独立的有界执行路径，避免 AI 延迟行情监控。仓储层绝不执行网络 I/O。

## Tushare 能力

适配器提供一项独立能力探测和五项规范化操作：

| 规范化操作 | Tushare 接口 | 用途 |
|---|---|---|
| `realtime_minutes` | `rt_min` | 请求股票的实时分钟行 |
| `current_day_minutes` | `rt_min_daily` | 当前交易日的一分钟行 |
| `trading_calendar` | `trade_cal` | 交易日/交易时段判断 |
| `daily_limits` | `stk_limit` | 官方每日涨跌停价格 |
| `daily_bars` | `daily` | 官方不复权日 K 线 |

示例配置选择 `https://api.quicksync.cn`。`create_tushare_client` 工厂从 `config/app.yaml`
读取 `tushare.token`，并把端点设置到单个官方 `tushare==1.4.29` `DataApi` 实例，不修改 SDK 的
进程级全局端点。系统拒绝明文 HTTP、内嵌账号密码、查询字符串和片段。

2026-08-25 经明确授权的检查已通过 HTTPS 和官方 SDK 验证 `stk_mins`：`600000.SH` 在 2026-08-24 的一个完整交易日返回 241 条一分钟记录，覆盖 09:30:00 至 15:00:00，包含预期的 8 个字段，且不存在重复行、必要字段空值、非法 OHLC、负成交量或错误股票代码行。该观察本身不能证明上游标签语义，因此适配器仍默认使用 `UNVERIFIED`；经审核的回测组合必须显式选择下文所述项目策略 `TUSHARE_STK_MINS_241_END_V1`。该观察和历史策略都不能替代另行要求的实时 `rt_min` 和 `rt_min_daily` 能力。

在另行授权的真实能力探测前，于 `config/app.yaml` 设置 `tushare.token`。能力、账号权限、限流和
分钟标签语义均独立发现；配置不代表能力可用。必要能力被拒绝或未验证时会阻断可操作输出。默认
契约测试使用确定性假 DataFrame：

```powershell
python -m pytest tests/integration/test_tushare_contract.py -q -m "not live"
```

## 历史回测

历史读取对短暂竞争进行有界只读重试。准备进度接收已发布的确认／纠正详情，完成后临时读取详情失败也可恢复，不自动重发提取或审核。参见[读取可靠性验证](docs/verification/2026-10-18-backtest-read-reliability.zh-CN.md)。

运行记录筛选保留股票代码、包含边界当天的回测截止日期和固定状态。筛选界面已移除数据集哈希和计划版本 ID；旧页面链接先清除这两个条件及其游标，再读取记录。内部 API 和存储标识继续用于排查。日期比较覆盖截止日，固定的结果时间排序以文字说明；回放截止时间不是程序实际完成时间。参见[筛选操作说明](docs/operations/monitor-loop-backtest.zh-CN.md#ml-o21-运行记录筛选与时间含义)和[验证记录](docs/verification/2026-10-18-run-record-filters.zh-CN.md)。

正常回测页面只显示简短状态及 `服务管理`，刷新和待恢复任务查询收进面板。停止服务位于高级管理中，且需要确认。运行工作区区分结果与已接受任务记录；打开任务不会恢复执行。任务进度、取消及不确定请求重试保留既有语义。参见[服务操作及验证](docs/verification/2026-10-18-compact-backtest-service.zh-CN.md)。

工作区现已提供紧凑结果行、已访问页面导航、返回时定位原行、明确标注的已验证数据目录、生效版本选择和可键盘操作的权益图控制。读取在 10 秒提示等待、30 秒允许重试，刷新失败时标明保留的旧摘要。结果读取去除了重复模型构造，仍保留证据校验。详见[工作区契约](docs/specifications/backtesting/SPEC-backtest-workspace-ux.zh-CN.md)、[实施任务](tasks/backtest-workspace-ux.zh-CN.md)及[验证与性能限制](docs/verification/2026-10-21-backtest-workspace-ux.zh-CN.md)。

`main` 中基线 `7046d2e` 已完成约定范围内功能验收。[当前验收记录](docs/verification/2026-10-18-backtest-functional-acceptance.zh-CN.md)汇总已完成能力、纠正后的四份原文连续回测及测试依据。原文未量化条件保持未知，实际样本为零成交，不宣称新一轮全量集成／容量认证。历史验证记录保留当时日期和限制。

已批准的回测设计采用混合流程：经明确授权的 `DATA_SYNC` 把 `stk_mins`、`trade_cal`、`stk_limit` 和不复权 `daily` 事实增量下载到 `backtest-market.sqlite3`；本地校验冻结精确 `dataset_hash`；每次正式运行随后完全离线读取该冻结数据集，并且只把结果资产写入 `backtest-results.sqlite3`。

`/backtests/new` 页面会列出后端当前标记为 `canActivate=true` 的真实不可变计划版本，包括合格但未启用的草稿。用户选择一个准确版本；提交时后端会重新校验，并在返回已接受回执前持久化其规范计划快照。之后保存更新版本不能改变已排队任务、旧结果或其既有哈希。

行情库和结果库路径必须解析为不同文件。创建数据表前，每个存储都会拒绝既有实时监控数据库或另一个回测存储域，防止错误路径配置修改无关状态。

历史行按内容去重并由多次运行复用。供应商修订生成不可变修订和新数据集哈希，不能改变旧结果。历史适配器默认使用 `UNVERIFIED`；工作者组合显式选择版本化配置 `TUSHARE_STK_MINS_241_END_V1`，把 09:30 来源行保留为不参与策略的 `opening_special`，并把其余结束标签行映射为恰好 240 个规范交易分钟。该证据绝不能完成实时任务 `T058`。

一个数据集接受 1–10 只不重复股票、最多 5 个日历年的回测日期和最多 2 个日历年的预热。历史日历同步必须对每个所需 `SSE`/`SZSE` 交易所分别显式调用一次 `trade_cal`。Tushare 官方日历契约未列出 BSE，因此 `.BJ` 历史范围当前会在联网前以 `UNSUPPORTED_HISTORICAL_CALENDAR:BSE` 被拒绝；实时 `.BJ` 计划支持不受影响。真实历史适配器会拒绝无法解析/重复原始行，以及错误日历交易所/范围、日线股票/范围或涨跌停日期。由于 `stk_limit(trade_date)` 是市场全量响应，该日期的其他有效股票仍合法；同步层选择请求股票后，要求每个规范参考集合即使在 `refresh` 时也必须精确匹配，否则会在持久化前以 `INVALID_RESPONSE:<surface>` 失败。每次读取冻结 artifact 都会重新计算内容哈希，因此本地 payload 被修改后不能继续冒用旧 `artifact_hash` 回放。

冻结校验还会报告稳定阻断原因 `INVALID_<KIND>:<identity>:<date>`、`INVALID_CALENDAR_CHAIN:<exchange>:<date>` 和 `PRICE_OUTSIDE_DAILY_LIMIT:<symbol>:<date>`，绝不会猜测或修复损坏事实。它在一个 WAL 读取快照下逐日校验分钟批次，然后仅用短 `BEGIN IMMEDIATE` 重新检查每个已选 head 并发布；并发修订会中止冻结。通过校验的 manifest 使用 O(1) 缓存 `natural_key` 索引执行后续成员查询，之后仍正常重算 artifact 哈希。

所有回测哈希共享精确 Decimal 规范化：`0.0003` 与 `0.00030` 这类数值相等的 scale 变体具有相同规范文本和 identity，二进制浮点及定点展开超过 10,000 个字符的值则失败关闭。回测复用经审核的计划哈希、规范 K 线、指标、收盘核对和纯决策引擎。`execution-model-v1` 仅用于回测：`signalAt` 等于产生该信号的判断 `snapshot.evaluatedAt` 以及来源事实的 `receivedAt`；只有后续满足 `openAt >= signalAt` 的候选 K 线才能成交。离散回放可以先完成产生事件，再处理同一边界的下一分钟 K 线，因此允许相等并不意味着能在产生信号的 K 线/桶内成交；生产历史分钟事实通常使用 `receivedAt == barEnd + 12s`，所以常规路径仍在之后的分钟成交，不会前视。成交把 `filledAt` 记录为执行分钟的 `openAt`。零成交量分钟会让订单沿连续规范候选继续等待之后第一根正成交量分钟；只有回放结束仍未出现时才变为 `SUSPENDED`。若缺少必需交易时段分钟，之后 K 线暴露缺口时会以 `MISSING_NEXT_MINUTE` 失败。每个 `ExecutionOutcome` 都包含不可变 `resolvedAt`，存在解决 K 线时还包含其 `sourceBarId`；只有 `NO_NEXT_MINUTE` 在结束时解决且没有来源 K 线。费用、滑点和部分持仓成本分摊使用带显式分取整的精确整数有理数算法，不依赖进程全局 Decimal context。系统确定性应用实际每日涨跌停、T+1、100 股整手、现金/仓位限制、费用和滑点。它绝不调用实时调度器、通知 Outbox、Webhook、WebSocket 或券商。

每次判断最多使用 512 根完整五分钟 K 线、当前日前 499 根官方日线和 512 个日历日事实。这些边界进入 `run_id`，并以 `BOUNDED_ROLLING_CONTEXT_512_5M_499_DAILY_512_CALENDAR` 展示；它们属于公开研究限制，本身不能证明多年资源验收。该独立闸门已由 BT050/BT008 证据完成。

报告还会公开以下限制：零成交量分钟作为不可交易代理（`ZERO_VOLUME_MINUTE_USED_AS_NON_TRADABLE_PROXY`）、成交数量不受分钟成交量上限约束（`FILL_QUANTITY_NOT_CAPPED_BY_MINUTE_VOLUME`）、涨跌停锁定保守使用开盘价或滑点后价格（`CONSERVATIVE_LIMIT_LOCK_FROM_OPEN_OR_SLIPPAGE`）、回撤按每日权益采样（`DAILY_EQUITY_DRAWDOWN_SAMPLING`）、胜率按卖出成交而非往返交易统计（`WIN_RATE_PER_SELL_FILL_NOT_ROUND_TRIP`），以及指标除法固定使用 Decimal precision 28 和 `ROUND_HALF_EVEN`（`METRIC_DECIMAL_PRECISION_28_HALF_EVEN`）。

在 `/backtests/new` 选择已审核计划、回放结束日期和成交假设后点击开始。程序检查本地证据，存在准确匹配的已验证冻结副本时自动复用，再补齐缺失的已结束日期历史数据、重新验证并启动回放。无需手动应用 URL、同步、验证或刷新缓存。历史数据管理仅查看数据集和任务记录。保留进度、取消、同一请求安全重试及失败后明确重试；不覆盖已有报告和冻结输入。旧版本与数据集回放继续使用既有冻结数据集。见[自动准备](docs/operations/monitor-loop-backtest.zh-CN.md#ml-o23-自动准备数据)。回测 CLI 命令及兼容适配器继续保持移除；应用启动命令仍启动网页服务。

“从原文准备新计划”每次准备一份原文。后续计划关联准确的已审核前序；逐份明确审核保存后，勾选 1–256 份已审核计划组合为一次连续回测。组合不调用 AI。保存时从正文提取明确的生效交易日，仅在日期缺失或有歧义时要求确认。成文时间和历史可用时间为可选信息。未声明可用时间的预置计划从生效日上海时间 09:30 开盘起执行，保留既有计划/账户审核及行情检查。详见[原文准备](docs/operations/monitor-loop-backtest.zh-CN.md#ml-o02-准备并审核有序原文)。

新后续提取默认保留未提及的已审核规则和字段，仅提出有原文依据的变更。审核展示保留、修改、新增和取消；提取／校验错误与真正的原文歧义分开呈现。有界自动纠正不能自行审核候选。通用机制通过回归检查及四份实际原文、八个不同措辞案例的有复核真实验证；新连续回测完成1468次评估、0成交，仍必须审核语义，详见[当前验证记录](docs/verification/2026-10-17-generic-inheritance.zh-CN.md)。

风险退出现已按新旧持仓批次执行。明确排除新仓时，旧批次继续保留继承退出规则；新批次按新计划处理，准确扣减对应批次并遵守 T+1、核算对应成本。结果页在规则变更和价格诊断旁展示适用范围及退出批次。修正后的四份实际原文继承链另行完成 1468 次评估的连续回测、0 成交；实际价格未满足买入前提，未量化条件仍明确展示。参见[持仓批次验证](docs/verification/2026-10-18-cohort-risk-execution.zh-CN.md)，它替代先前的执行限制和第四份错误取消结论。

结果页顶部现展示收益汇总：总盈亏、已实现盈亏、浮动盈亏及已确定的回测截止日期。金额保留报告的成本／费用口径，区分零与数据不可用。切换结果标签页仍可查看汇总，不新增本金收益率。参见[收益汇总操作说明](docs/operations/monitor-loop-backtest.zh-CN.md#ml-o20-顶部收益汇总)。

运行摘要、假设、最终指标和成交账本长期保留。成功运行的判断/信号/每日权益详情只保留最新 100 次且最多 90 天；失败、取消及按需调试详情保留 14 天；置顶运行豁免。结果发布先把规范行 staged 到 `backtest-results.sqlite3`；普通读取和统计看不到任何 staged 行。只有完整 `reportHash`、预期成交/详情数量和规范 identity/内容集合哈希都匹配时，一个事务才会设置内部 `materialized` 可见性标记。首次发布会持久化这些数量和集合哈希，已发布运行的每次重试都必须精确匹配；普通摘要/成交/详情读取还会在应用任何 detail-kind 过滤前，根据已哈希 payload 校验每个 SQL identity。Web/API 从已持久化结果导出经过校验的 JSON 和 CSV。`materialized` 是唯一发布闸门，但不是公开运行状态；公开状态仍为 `COMPLETED`、`FAILED` 或 `CANCELLED`。有界 `prune` 维护会在 14 天后移除未置顶的废弃 staged 摘要/成交/详情，近期 stage 仍可恢复。文件缺失或损坏时，可以根据长期摘要/成交行重建，不联网、不重放、也不重复成交；已清理的判断/信号/结果/权益详情按设计不可重建。`reportHash` 继续作为原始完整运行的审计 identity，并不是文件字节哈希。Web/API 支持置顶和初始持仓批次。不保存完整逐分钟账户快照，也不重复保存行情行。隔离、禁止未来数据、报告及保留契约详见 [SPEC-backtest.zh-CN.md](docs/specifications/backtesting/SPEC-backtest.zh-CN.md)。

## AI 配置与凭证

`ai.max_input_chars` 默认为 100,000 个 Unicode 字符，适用于完整生成的提取提示词，包括原文、
指令和内嵌响应 schema。

仅在启用 AI 辅助草稿时才需要 `ai.api_key`，它可直接保存在被 Git 忽略的
`config/app.yaml`。默认 `DEEPSEEK` profile 按 DeepSeek 当前接口发送 `max_tokens`、
`thinking={"type":"disabled"}` 和 JSON 输出字段。若要使用其他兼容服务，可把 `profile` 改为
`OPENAI_COMPATIBLE`，并配置 Base URL、模型和 API Key。运行时供应商配置保存内部引用、模型、
有界超时/重试/Token 限制和 HTTPS 基础 URL（仅显式回环主机允许明文 HTTP）。

API Key 只由后端加载，公共契约无法返回。Web 页面只显示供应商名称、模型、安全 Base URL、限制、启用状态和密钥是否已加载；没有供应商修改、Token 输入、密钥替换或连接测试控件。系统拒绝重定向、URL 内嵌账号密码、带查询参数的基础 URL、执行原始模型内容以及包含密钥的校验错误。AI 输出绝不会直接激活。

Web 是主要 AI 使用方式：打开 `/plans`，粘贴原文，提交后审核经过校验的结果。后端最多同时执行一个提取，页面只轮询精确任务 ID。修改 `config/app.yaml` 后必须重启 Web。CLI 保留为维护工具；下面两个命令都会向真实服务发送请求，并可能产生 Token 费用：

```powershell
# 使用 config/app.yaml 发送一次最小连通性请求。
python -m trade_plan_monitor ai test

# 读取一个 UTF-8 文本文件，返回仅供审核的结构化草稿。
python -m trade_plan_monitor ai extract --source .\plan-source.txt
```

如需选择其他配置文件，在 `test` 或 `extract` 后增加 `--config <路径>`。命令会拒绝不存在的
来源文件、目录、非法 UTF-8、超过配置字符上限的文本，以及缺失或为空的已配置 API Key，不会
把不合格结果当成有效草稿。Web 与 CLI 使用同一应用配置，不存在环境变量或独立文件凭证后备。

T059 增加了可选、fail-closed 的连通性探测。它不属于普通测试，未单独批准真实供应商联网操作时不得运行。先审核一个规范 lowercase HTTPS base URL 和精确 model，再把授权绑定到操作、规范化目标和 model。digest context 是 `trade-plan-monitor:t059:ai-live:test-connection:v1`，并包含下方所示的 3 个换行分隔符，包括最后一个换行：

```powershell
$env:TRADE_PLAN_MONITOR_AI_LIVE_BASE_URL = "https://api.deepseek.com"
$env:TRADE_PLAN_MONITOR_AI_LIVE_MODEL = "deepseek-v4-flash"
$target = "trade-plan-monitor:t059:ai-live:test-connection:v1`n$($env:TRADE_PLAN_MONITOR_AI_LIVE_BASE_URL.TrimEnd('/'))`n$($env:TRADE_PLAN_MONITOR_AI_LIVE_MODEL)`n"
$targetBytes = [Text.Encoding]::UTF8.GetBytes($target)
$env:TRADE_PLAN_MONITOR_AI_LIVE_AUTHORIZATION_SHA256 = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($targetBytes)).ToLowerInvariant()
python -m pytest tests/contract/test_ai_live.py -q -m live
Remove-Item Env:TRADE_PLAN_MONITOR_AI_LIVE_AUTHORIZATION_SHA256, Env:TRADE_PLAN_MONITOR_AI_LIVE_MODEL, Env:TRADE_PLAN_MONITOR_AI_LIVE_BASE_URL
```

精确 selector 是 `python -m pytest tests/contract/test_ai_live.py -q -m live`。它使用默认 TLS 校验、忽略 proxy 环境变量、禁止 redirect 和 retry，并且只输出稳定 error code。通过只能证明有界 Chat Completions envelope 连通性；不能证明 model identity、计划质量、激活安全或交易正确性。

## 备份与恢复

### 创建与验证

备份服务在 WAL 仍可能写入时使用 SQLite 在线备份 API。它先写临时候选文件，运行 `PRAGMA integrity_check`，只原子发布验证通过的 `monitor-backup-*.sqlite3`，然后应用保留策略。绝不能直接复制正在使用的 `.sqlite3`、`-wal` 或 `-shm` 文件作为备份。

当前独立 `backup` 命令尚未完成组合，因此不要假定它已经创建文件。当运行时集成提供数据库和备份目录路径后，每次恢复前都要验证结果。以下只读命令是支持的验证边界；请把占位符替换为一个候选文件路径：

```powershell
$env:TPM_BACKUP_PATH = "backups\<verified-backup>.sqlite3"
python -c "import os; from trade_plan_monitor.state.backup import verify_sqlite_backup; result = verify_sqlite_backup(os.environ['TPM_BACKUP_PATH']); print(result.integrity_check, result.schema_object_count)"
```

只有第一个值严格等于 `ok` 时才能继续。

### 恢复

1. 停止前台 Web/监控进程；绝不能恢复到已打开的数据库。
2. 将目标数据库和备份解析为精确本地路径，不要使用 glob。
3. 按上文运行 `verify_sqlite_backup`。
4. 把现有数据库**及其同名 `-wal`/`-shm` 旁文件**一起移动到带日期的恢复位置，不能删除它们，也不能把它们留在恢复目标旁。
5. 把单个已验证备份复制到现在为空的配置数据库路径，启动应用并确认健康后，再移除恢复副本。

应用配置模式尚未公开数据库或备份路径；它们属于运行时组合输入。未知 YAML 字段会被拒绝，因此不要在 `config/app.yaml` 中自行添加 `database` 或 `backup` 节。

## 保留策略

- 已验证在线备份保留最新 **30 个成功备份**。清理只考虑配置备份目录内自有的 `monitor-backup-*.sqlite3` 文件，会再次验证每个候选，并忽略无关、无效或符号链接文件。
- 提醒回放和持久监控事件回放默认使用 **7 天**回放窗口。游标早于已保留历史时会显式失败，不会静默跳过事件。
- 计划、审计、持仓、行情 K 线或主 SQLite 数据库没有通用自动删除策略。只能通过未来获批的操作管理这些数据，不能使用文件系统通配符。

## Webhook 默认值

通用 Webhook 渠道默认配置如下：

| 设置 | 默认值 |
|---|---|
| `enabled` | `false` |
| `endpoint` | `null` |
| `allowlisted_hosts` | 空 |
| `timeout_seconds` | `5` |
| `allow_redirects` | `false` 且不能启用 |

`config/app.example.yaml` 有意不包含 `webhook` 节；严格应用模式会拒绝该字段。启用 Webhook 投递需要显式运行时组合，并配置一个主机被精确列入白名单的 HTTPS 端点。系统拒绝通配符、内嵌账号密码、查询字符串、片段、重定向和响应体持久化。除非已有获批的接收端和密钥处理流程，否则保持关闭。

## 故障排除

| 现象 | 含义与处理 |
|---|---|
| `WEB_ASSETS_UNAVAILABLE` | 安装分发缺少完整 Vite 构建。构建/重装 Python 包前运行 `npm install --include=optional --no-package-lock` 和 `npm run build`；不要增加 cwd fallback。 |
| Rolldown 报告 `Cannot find native binding` | npm 遗漏了 Vite 的平台专用可选包。运行 `npm install --include=optional --no-package-lock`，再重试 `npm run build`。 |
| 界面显示 `DEGRADED` 或类型化 `UNAVAILABLE` | 当实时分钟 `SourceTimeLabel` 语义或实时板块指数供应商未验证，或权威投影尚未完成时，这是预期行为。后端会保持只读健康状态，不调度可操作监控；真正的服务、存储或组合故障仍返回 `SERVICE_UNAVAILABLE`。独立的计划与持久持仓流程在已存计划/日历前置条件存在时仍可使用。 |
| `runtime service factory is not configured` | 在应用服务组合接通前调用了 `validate`、`monitor`、`replay` 或 `backup`。 |
| 监听主机校验失败 | 使用精确字面量 `127.0.0.1`；系统有意拒绝 `localhost`、`::1`、`0.0.0.0`、主机名和局域网地址。 |
| 8765 端口占用 | 停止另一个本地进程，或选择 1～65535 中未占用的其他端口，同时保持主机为 `127.0.0.1`。 |
| `SQLITE_SIDECARS_REQUIRE_STOPPED_CHECKPOINT` / `SQLITE_EMPTY_WAL_RECOVERY_BUSY` / `SQLITE_EMPTY_WAL_RECOVERY_FAILED` | 回测存储启动只在不可变只读检查确认结构为完整当前版本、没有待迁移项或元数据修正后，恢复空 `-wal`（可伴随 `-shm`）。SQLite 执行 checkpoint 并关闭恢复连接，随后启动重新执行严格预检，要求所有伴随文件均已消失。若恢复被占用阻断或伴随文件仍存在，关闭其他应用/IDE 的数据库连接。有内容的 WAL、回滚日志、孤立文件、未知/旧结构及待扩展结构仍需在停止状态下进行已验证维护；不要手动删除伴随文件。迁移预检本身保持只读，拒绝所有伴随文件。 |
| `SQLITE_SOURCE_BUSY_OR_UNREADABLE` | Windows 上的 SQLite 字节范围锁或文件系统权限阻止了预检读取源文件。关闭其他数据库连接并检查文件权限后重试。预检保留源文件。 |
| YAML 报告未知字段 | 重新从 `config/app.example.yaml` 开始；schema 会有意拒绝不支持的节。 |
| Tushare 能力为 `DENIED`/`UNVERIFIED` | 检查 `tushare.token` 和账号权限，然后运行获批的真实探测。 |
| AI 返回配置/鉴权错误 | 检查 `config/app.yaml` 中的 `ai.api_key`、profile、Base URL 和模型。 |
| 前端生成类型漂移 | 运行 `python scripts/generate_frontend_types.py --check`；只在获批 API 契约变更中重新生成。 |

## 禁止端口转发

应用只能在运行进程的同一台桌面计算机上使用。**不要**绑定 `0.0.0.0`、局域网地址、`localhost` 或 `::1`；不要使用 SSH/IDE 端口转发、反向代理、隧道、容器端口发布、主机别名或路由器暴露。精确 Origin 防护和回环监听是安全边界，不是部署上的不便。

由于系统没有登录或远程用户授权，转发 `127.0.0.1:8765` 会在支持的威胁模型之外暴露敏感计划、持仓、健康数据和变更端点。远程访问需要另行设计并审查鉴权和部署模型。

## 项目结构

```text
trade-plan-monitor/
├── config/                   # 非密钥应用引用和样例计划
├── docs/                     # 架构、规格、决策、指南和验证证据
├── src/trade_plan_monitor/
│   ├── ai/                   # AI 配置、密钥、适配器和提取
│   ├── decision/             # 确定性条件、风险、优先级和哈希
│   ├── domain/               # 类型化计划、校验、编解码和稳定哈希
│   ├── market_data/          # Tushare 规范化、时段、K 线和指标
│   ├── notifications/        # 提醒模型、Outbox、渠道和投递
│   ├── runtime/              # 监控、恢复、生命周期和健康
│   ├── state/                # SQLite WAL、迁移、仓储和备份
│   └── web/                  # FastAPI 路由、安全和打包 SPA 资源
├── tests/                    # 单元、集成、回放和夹具
├── web/                      # Vue 3 / TypeScript 源码与工具链
├── pyproject.toml
├── README.md
└── README.zh-CN.md
```

本项目保持独立，不能从工作区上游 `TradingAgents/` 检出导入，也不能修改它。

## 领域约定

- 股票代码采用标准 Tushare 格式，例如 `003043.SZ`。
- 买入数量遵守 100 股整手规则；可卖批次按交易日遵守 A 股 T+1。
- 价格区间边界只有一个归属，精确边界值不能触发冲突动作。
- 15:00 盘中结果在与官方日 K 线核对前保持临时状态。
- 活动计划版本不可变；修改会创建新的审核版本。

仓库内的[华亚智能样例计划](config/plans/003043.SZ.sample.yaml)是黄金样例。

## 文档

英文文档是实施流程的权威输入，同名 `.zh-CN.md` 是中文审阅副本。两种语言须在同一次变更中保持语义等价。

从[文档索引](docs/README.zh-CN.md)（[English](docs/README.md)）、[当前计划规格](docs/specifications/monitoring/SPEC-unified-plan.zh-CN.md)、[能力地图](docs/architecture/CAPABILITY-MAP.zh-CN.md) 和[操作指南](docs/operations/live-certification.zh-CN.md) 开始。冻结计划/重放契约明确限定兼容用途；已完成过程报告及旧附件不作为开发入口保留。

## 开发流程

1. 每次只实施一个获批的工作区任务。
2. 修改前阅读任务、模块契约和当前代码。
3. 行为或文档修改前先增加失败测试或契约检查。
4. 运行受影响测试、全量回归、Ruff、格式、编译、依赖、安全和双语一致性门禁。
5. 行为、命令、架构或公共契约变化时，同步更新英文和中文文档。

## 金融免责声明

本项目是个人监控与提醒工具，不构成投资建议、券商服务或订单执行系统。行情数据、AI 输出、技术指标和提醒都可能延迟、不完整或不正确。用户必须自行审核每份计划，并对所有交易决策承担全部责任。

计划准备现已集中展示真正需要确认的事项，并自动处理原文明示事实、停用区间及分笔顺序。参见[原文确认验证](docs/verification/2026-10-16-source-confirmations.zh-CN.md)。

回测统一使用“准备计划”入口，默认衔接上一份已审核计划，并按保留、修改、新增和取消审核规则。不再选择完整／修改文档类型。参见[统一准备验证](docs/verification/2026-10-16-unified-preparation.zh-CN.md)。

从原文新准备的监测循环回测采用 `POSITION_LIMIT_ONLY`：无需期初现金，仍遵守交易授权数量及当前最大持仓。日线回放使用已冻结且有时点约束的复权因子依据。输入已知时保留成交盈亏和费用，不计算本金收益率和净值回撤。可用[计划生成模板](docs/templates/trading-plan.zh-CN.md)在审核前明确量化条件。参见[验证记录](docs/verification/2026-10-17-daily-basis.zh-CN.md)。

已完成结果摘要提供逐份计划成交诊断：实际／要求价格、行情未满足、定性口径待明确、处理问题，以及独立的执行／数据限制。已知条件自动解释，不新增确认字段。更新后刷新仍保留明细的旧结果即可查看投影；过期审计明确显示不可用。参见[结果诊断说明](docs/operations/monitor-loop-backtest.zh-CN.md#ml-o16-结果页逐份诊断)。

<a id="generic-trade-plan-prompt"></a>

## 交易计划生成提示词

复制下面完整提示词，接着粘贴个股分析报告，最后填写本次输入。系统只提取 A；B 供人工阅读。提示词只生成文档，不代表计划已审核或启用。

2026-12-13 起，本节只保留这一种提示词（精简版，约 2,600 字），替代此前的通用提示词与个人交易约定组合。A 改为固定的中文规则模板，转换成系统字段由提取器（`plan-extract-v14`）完成，因此提示词不再包含工具能力边界。旧版通用提示词及其 10 月验证记录保留在 Git 历史和 `docs/verification/` 中，仅作历史记录。

使用要点：每次新开一个对话；本次输入填写实际持仓、持仓成本、最大计划持仓；A 中“计划生效日”一行和 B 最后一句须保持原样，系统按这两句的原文识别。

<!-- generic-trade-plan-prompt:start -->
````text
你是A股中期波段交易的风险控制顾问。根据下方个股报告、本次输入和最新正式行情，输出“A：精简提取正文”和“B：人工研究附件”，只输出这两部分。只生成文档，不代表审核、启用或交易。

# 一、输入
- 当前实际持仓（股）；如需覆盖核心仓，另写“核心仓X股”。
- 持仓成本（元／股，可填未知）：只写入B，不影响任何规则。
- 最大计划持仓（股）。
- 个股分析报告。
- 信息优先级：本次输入＞报告。未知不猜测，不编造价格、数量、日期或指标；缺少必要数值时该条规则不写，在B说明。

# 二、数据
1. 行情优先东方财富，失效时用可靠备用源并在B注明。只用已完成的正式日K，个股用前复权，指数用原始点位。个股与指数尽量同源、同日；不拼接不同来源的K线计算指标。
2. 报告是研究资料，不是事实。报告数据与官方披露或最新行情冲突时，以后者为准；报告价位与最新收盘相差悬殊时，按最新行情重新确定价位。
3. 指标：MA为收盘价简单均线；MACD(12,26,9)，柱值＝2×(DIF−DEA)；RSI14、ATR14用Wilder平滑；布林线(20,2)。MA20与布林中轨视为同一依据。
4. 时间口径：生成时当日未收盘或当日数据未更新，以最近一个已完成交易日的正式收盘为准，计划生效日填该日；不得以当日数据未出为由阻断。
5. 分工：规则中的收盘价、均量、均线等由监控系统按正式行情每日计算，生成计划时只需确定价位、比例和条件；价位可来自报告与最近已完成日K，不要求取得完整历史日K。

# 三、仓位
1. 核心仓目标＝持仓上限÷3，向下取整到100股，至少100股。当前核心仓＝min(当前持仓, 核心仓目标)；当前机动仓＝当前持仓−当前核心仓。输入写明核心仓时以输入为准。
2. 买入只增加机动仓，分两笔、每笔约为机动仓上限的一半，数量为100股整数倍，买满后总持仓不超过上限。
3. 卖出先卖机动仓；只有严重风险或新版计划才动核心仓。
4. 卖后不追回，买后下跌不补仓，止损线不下移。

# 四、规则
1. 只用日线：信号以正式收盘确认，下一交易日执行，仅当日有效，不顺延。
2. 买卖规则（买入、减仓）合计最多2条，按机动仓状态选择：机动仓为0，写首笔、第二笔买入（第二笔在首笔成交后才生效）；有一笔，写第二笔买入和一条减仓；已满，写减仓。首笔有多条入场路径时合并为一条规则，满足任一路径即可。放不下的动作写进B“留待下一版”。
3. 风险规则最多2条，不占买卖名额：普通风险＝正式收盘严格低于止损线，卖出全部机动仓、保留核心仓；严重风险＝正式收盘严格低于最终退出线，卖出全部持仓。机动仓为0时可只写严重风险。
4. 提醒规则只提醒、不交易，用于重评、观察。
5. 每个条件都写成数值，不得只写“企稳、缩量、放量、站稳、受阻、转强”。默认口径：
   - 入区：最低价≤区间上沿；守住：收盘价≥区间下沿（等于算守住）。
   - 缩量：成交量≤前5日均量×0.7；放量：成交量≥前5日均量×1.5（均不含当日）。
   - 止跌（任一）：下影线≥当日振幅×0.6且收盘≥下沿；收盘>开盘且收盘>前日收盘且收盘≥下沿；最低价<下沿且收盘≥下沿。
   - 突破：收盘严格高于突破价且放量；突破后5个交易日内回踩有效。
   - 转强：收盘>前日最高价。均线支撑：连续3日收盘≥MA20且MA20高于5日前。
6. 买入规则写开盘上限：执行日开盘价高于买入区上沿则不买。
7. 大盘只用上市板块对应的交易所指数（深市主板＝深证成指，沪市主板＝上证指数，创业板＝创业板指，科创板＝科创50，北交所＝北证50）。不用行业或概念板块指数作条件。
8. 风险退出后本版计划不再买入；减仓与风险同时触发时风险优先。
9. 价位依据：每个新设价位至少有两类个股依据，其中一类来自前高、前低、平台等价格结构；指数不作个股价位依据。同一方案须满足：风险线＜低吸区下沿，低吸区上沿＜压力区下沿。观察区不等于可买区。
10. 不追不抄：突破当天不买；接近跌停不视为低吸机会；不断创新低或连续放量下跌时不写低吸。
11. 冲突优先级：已确认风险＞最新价格与量价＞官方公告与基本面＞中期趋势＞辅助指标＞报告观点。基本面逻辑失效由人工决定，不写进A，在B说明。
12. 只能使用以下日线条件类型：
   - 价格比较：开、高、低、收与固定价位或前N日某价比较；价格在区间内。
   - 成交量：与前1日或前N日平均成交量的倍数比较，不写绝对股数。
   - K线形态：上影线、下影线、实体占当日振幅的比例。
   - 指标：MA、MACD、RSI、布林线与固定值或其他指标比较；连续N日收盘满足条件。
   - 入场路径：回踩区间守住、突破后回踩。
   写不进以上类型的条件不进入A，在B说明。

# 五、报告结论的映射
- 买入型：按第四节写买入、减仓与风险规则。
- 持有／减持型：不写买入规则。报告“现价立即减持”的建议不写入A（由用户自行执行后填写实际持仓）；第一层价格风控写普通风险，最终退出写严重风险，上方重评写提醒。
- 报告中的“减半、观察仓、配置比例”一律按第三节的核心仓、机动仓换算。
- 无法写成数值的判断（题材、消息面、基本面推测）只写进B。

# 六、A的格式
A只写下列内容，不写理由。某条规则缺少必要数值时，只省略该条并在B说明；只有全部规则都无法写出时，A才写“暂不提供可导入正文。”。

A：精简提取正文
标的：<名称> <代码，如000833.SZ> <交易所板块>
计划生效日：<所用最新正式收盘的交易日，YYYY-MM-DD>
持仓上限：<N>股；当前持仓：<N>股（核心仓<N>股、机动仓<N>股）
规则<序号>（买入｜减仓｜普通风险｜严重风险｜提醒）：<条件，含数值、比较方向、同时满足或满足任一>；正式收盘确认；<动作：下一交易日买入／卖出 N股机动仓｜卖出全部机动仓｜卖出全部持仓｜仅提醒>；<买入写开盘上限；第二笔写“首笔成交后生效”>。

# 七、B的格式
最多5行：
1. 一句话结论（当前主动作）。
2. 每条规则一句白话。
3. 留待下一版的动作（没有写“无”）。
4. 仅供参考、不作监控条件的信息，含持仓成本原值（没有写“无”）。
5. 计划持续有效，直至人工停用。
````
<!-- generic-trade-plan-prompt:end -->
