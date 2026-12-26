# 规格：单一交易计划流程

当前扩展（2026-10-24）：已批准的[大盘联动P0](SPEC-market-linkage-p0.zh-CN.md)在同一流程中增加显式选择的Schema 6 / `condition-plan-v2`分支。下文Schema 5描述其保持不变的固定数量契约，不会自动升级已保存计划。

已批准的[大盘联动 P1](SPEC-market-linkage-p1.zh-CN.md)另提供显式选择的 Schema 7 / `condition-plan-v3`，要求逐次人工批准例外。最终 API 批准记录见 U-MLP1；Schema 6 保留例外阻断。

> 英文规范文件为 `SPEC-unified-plan.md`，本文件为对应的中文审阅副本。

## U01. 权威来源与边界

用户于 2026-10-02 的纠正恢复原设计中的单一计划能力：粘贴原文 → AI 草稿 → 修改与审核 → 明确启用 → 监测条件 → 提醒和用户明确请求的模拟交易。本规格替代独立日线计划产品和在线旧版/显式规则类型选择。条件的周期是取数需求，不能成为独立计划业务类型。现有指数研究和回测是独立能力；本次不新增指数判断。

基本面由用户在生成计划时审核，不作为监测事实、运行阻断项或模拟门槛。原文排除范围保持可见并绑定审核。不引入券商下单、执行跟踪、部分成交、未知订单、占额或客户分配。

## U02. 当前模型

唯一新建可执行格式为 Schema 5、`CONDITION_PLAN`、`condition-plan-v1`。冻结的 Schema 1–4 字节、哈希和审计记录保持原有解释；格式编号仅用于内部历史信息，不能作为产品选择。新提取只使用一个服务端提示词和审核路径。旧草稿必须重新提取、修改并审核新版本；不得静默转换或重新计算其历史哈希。

每个普通规则包含一个明确的条件树、数量、有效期、独立信号策略、确认方式和执行窗口。保留原文定义的 ALL/ANY 组合。条件可以组合既有已完成日线叶子和已完成五分钟叶子。可选 `alert_rules` 保留原文规定的纯技术提醒条件，具有明确确认方式，不包含交易数量、退出目标或库存变更，不能授权模拟。可选价位、价格区域和技术退出分支仅由原文或明确审核的人工补充支持。缺失含义保留为未解决项；不得编造策略阈值、分支、数量、日期或组合。只有 `position.max_qty` 为必填；可选 CORE/TACTICAL 分配元数据是策略，不会初始化库存。

## U03. 时间与证据

`OFFICIAL_DAILY_CLOSE` 使用正式已完成日线证据确认，普通模拟窗口为 `NEXT_EXCHANGE_SESSION_ONLY`。`COMPLETED_BAR_CLOSE` 且 `timeframe_minutes=5` 使用完整五分钟 K 线确认，窗口为 `CURRENT_SESSION`。这些值必须明确且一致。混合条件树使用同一个评估截止时点：日线叶子不能读取盘中暂定收盘或未来正式日线；分钟叶子不能读取未完成、有缺口或在截止后接收的分钟。固定/动态引用、复权、公式版本和预热保持既有已验证语义。

取数前冻结计划版本、哈希及激活修订，并在提交事务中复核。恢复只获取所需证据和有效分钟报价；只有日线条件的计划不得依赖旧 `ta-v1` 五分钟指标。缺失数据阻断其依赖条件，不能编造通过结果。技术风险锁存保留正式收盘确认、T+1、优先级及审核后的解除。无法量化的技术判断需要计划明确指定范围的人工证据；技术解除证据不要求公告机构、标题或 HTTPS 链接。

有明确范围的技术审核事实显式记录 `satisfied=true` 或 `satisfied=false`；缺失事实仍为未知。使用截止时点前最新的有效审核，同一截止时点存在矛盾断言则阻断评估。技术否定事实不能否定可交易、全日停牌、独立事件或信号失效控制证据。组合风险条件保留每个已消费叶子证据 ID，防止后续风险重审重放已消费证据。

只有持久化来源 K 线、计划/审核/激活、有明确范围的事实、风险及相关库存仍为当前状态时，分钟重放才能复用已有决策。后续来源更正必须重新评估。提醒发送前复核限定范围的事实及当前来源证据；其证据陈旧或不成立后，此前排队的正向提醒不能继续获准发送。

当前运行状态需要已提交的完成证明，绑定运行代次、配置修订、激活计划身份、最新适用的完整目标，以及日历和已消费来源/状态证据。读取时必须复核该证明；依据缺失或变化时，保留的评估只能显示为缓存且只读。状态读取不能取数或改变业务记录。条件仅包含已审核技术事实时，规则的明确确认周期也必须决定其目标。

## U04. 单一操作路径

`/plans` 是唯一当前工作台，展示原文、结构化候选、遗漏、绑定、审核、已保存版本、激活和模拟状态。保存只创建未激活草稿。审核绑定原文/内容/证据/修订。激活使用独立命令。改变原文或内容会使先前审核失效。提取、提醒、已读、审核和刷新均不能改变持仓。

当前正式 API 操作使用 `/api/v1/plan-extractions`、`/api/v1/plan-drafts`、`/api/v1/plan-review-previews`、`/api/v1/plan-review-supplements`、`/api/v1/plan-review-confirmations`、`/api/v1/plan-activations`、`/api/v1/plan-deactivations`、`/api/v1/plan-facts`、`/api/v1/simulation-position-confirmations`、`/api/v1/simulation-position-inventory`、`/api/v1/plan-risk-reassessments`、`/api/v1/simulated-trades` 和 `/api/v1/plan-runtime/{symbol}`。当前路由没有独立 `/daily-*` 操作族。AI 供应商配置在 API 中只读，并从项目文件一次加载。旧 `dailyMapping` 传输字段和内部 `Daily*` 名称作为共用审核/记账兼容细节保留，不能构成第二套当前流程。

历史审阅 OpenAPI 快照 SHA-256：`8da41a7d8d06f6a4e114570b52e88c894d0f817de365dc062bee08b28989e833`。于 2026-10-07（Asia/Shanghai）依据 [SPEC-unified-replay](../backtesting/SPEC-unified-replay.zh-CN.md) UR01/UR03/UR04/UR05/UR06/UR08 审阅，覆盖已在 `7a92f75` 提交的既有统一研究扩展：增量 `researchInput`、强类型研究决策/操作详情、指标/权益投影及其有界支持结构。路由、操作参数/响应和其他全部既有监测/错误/任务结构不变，生成物与实际路由一致。[MV12](../../verification/monitor-loop-backtest.zh-CN.md#mv12-隔离收尾与契约审阅) 记录全部 37 处 schema 差异及实际检查。原批准 `4d1ff1d58e37b764aa057415cee1418298bc05bedbd360fbec60202f1f7cd255` 保留为 `a0915f7` 的历史身份，不再视为当前批准。此次纠正仅批准当时既有统一研究契约，保留其历史范围；现有监控闭环准备/服务 API 的最终审阅和批准见 U09。

模拟交易必须明确操作，与登记的真实持仓和离线研究成交隔离，一次完整应用正数 100 股整数倍数量。初始模拟库存、持有/可卖数量及计划目标也必须为 100 股整数倍。服务端在单股票事务内复核激活身份、审核、信号/风险依据、库存修订、报价、日历、T+1、CORE 保护、最大持仓和幂等。完整授权数量不可执行时不得替代为部分交易。

当前纯提醒计划只依赖当前计划身份、自身激活窗口及条件证据，不依赖模拟库存权限。既有不兼容记账记录不能阻止提醒，评估也不能修改此前持仓、信号、风险或模拟记录。历史风险不能延长提醒计划的激活窗口；缺少兼容记账权限时模拟仍须阻断。

通知中心展示当前纯提醒事件，并将其纳入 `RISK_ALERT` 筛选。保留的 `REMINDER` 消息标识及 `alertKind=RISK_ALERT` 仅标识审核证据；不包含数量、执行日期、风险范围或模拟权限。已读仍为独立且幂等的阅读标记。

## U05. 删除与保留

删除独立日线路由、页面和提取工作台、当前目标格式选择器及未使用的 AI 配置写入/测试方法。从当前计划流程移除普通真实成交登记及持续基本面/事件风险操作。冻结模型编解码和历史审核读取仅为解释既有字节而保留；旧决策逻辑仅在隔离历史回测重放依赖时保留。单一当前评估器实际依赖的已核验分钟规范化、日线指标、风险时序、模拟记账及恢复继续保留。验证报告必须列明保留理由。历史日线验收不能证明本次完成。

## U06. 验收

1. 一个真实浏览器路径通过正式 API 服务完成提取、修改、审核、保存和明确启用。
2. 一个当前计划包含日线和分钟条件；生产评估证明截止时序隔离及激活竞争保护。
3. 提醒/已读/审核/刷新不改变持仓。明确整手完整模拟保留 T+1、CORE、上限和幂等；拒绝不兼容数量及部分数量。
4. 无第二套提取工作台或在线类型选择器。历史字节及哈希不变；旧格式不能绕过当前基本面边界。
5. 适用 Python、前端、正式 API、生产组合及浏览器检查通过。报告区分本地确定性证据、尚未取得的外部供应商核验和未解决失败。

## U07. 文档一致性

两种语言保持 U01–U12、字段名、格式号、API 路径、时序、边界与验收标准一致。当前索引指向本文。保留有用的冻结兼容约束及必要验收证据；从维护目录删除被替代规格与已完成过程记录。历史 Git 证据不授权当前行为。

## U08. 普通规则持续有效（2026-10-03 限范围方案）

**决策与字段契约。** 新编写的普通规则通常显式使用 `validity: {"mode":"PLAN_ACTIVE"}`，跟随所属计划，直到人工停用或明确启用已审核的新版本替换。此模式没有规则起止日期字段。这是 Schema 5 的增量契约，不是另一套计划类型：保留 `CONDITION_PLAN` 和 `condition-plan-v1`。`UnifiedRule` 与 `UnifiedDraftRule` 在既有 `DailyValidity` 的 `DATE_RANGE` 表达之外接受新值。缺失/null 的 validity 仍不完整；只有新提取/编写选择明确的产品默认值。加载、导入、保存或迁移不得把此默认值填入旧数据。

**计划激活与原文期限。** 原文没有计划激活窗口时，新提取默认 `activation.mode=MANUAL`。既有计划级 `TRADING_DAY` 和 `DATE_RANGE` 仍有效，并约束普通交易权限。原文明示的规则截止日期保留为可见的 `DATE_RANGE` 兼容例外，保持原日期；无法忠实表达时保留为未解决项，绝不丢弃或自动提升为整份计划的期限。编辑器将该例外标为保留的原文/历史约束。改为持续有效必须有可见的原文/候选修改、新证据绑定、人工审核和明确启用。该规则 `validity.mode` 的 `HUMAN_SUPPLEMENT` 理由须引用每个冲突条款的完整原句，并明确写明 `改为持续有效` 或 `convert to PLAN_ACTIVE`；未获该作用域补充的期限仍阻断审核。产品默认绑定只允许精确的新模式/默认值，不能解决与其矛盾的期限条款。日期限制识别是完整条款审核之外的保守检查，不是通用自然语言解析器。报告/证据日期和单次信号窗口不属于普通规则期限。

**生命周期与兼容。** `PLAN_ACTIVE` 仅在确认新信号时取消逐规则日期过滤。日线信号仍在下一交易日收盘过期；五分钟信号保留 `CURRENT_SESSION`。同一信号只授权一笔完整计划数量；仅更换日期不能构成独立信号。既有身份、审核、修订及发送前检查在停用/替换后拒绝旧普通交易权限。保存草稿不替换活动版本。风险记录跨这些操作继续锁存，沿用明确重评/解除规则；不引入新风险生命周期。共用 Schema 4 `DailyValidity`、历史原文/JSON/哈希/审核/审计字节以及既有日期授权保持不变。历史审核重建不能仅因规则含日期而新增问题。

**实现范围与顺序。** (1) 扩展 `domain/unified_plan_models.py` 和 `domain/unified_plan_validation.py`，覆盖旧规范字节和新显式有效性。(2) 更新 `ai/plan_extraction.py`、提示词版本声明/消费方和 `ai/daily_review.py`，支持精确默认绑定与可见原文期限。(3) 在 `decision/unified_lifecycle.py` 区分规则有效性；仅在直接日期依赖需要时修改运行/服务路径。(4) 按需更新 `web/src/components/plans/planSchema.ts` 和当前模式驱动编辑器/说明，重新生成受影响 API 快照/类型，更新当前提示词引用。(5) 限范围修改仓库上级工作区的 `../docs/TradingAgents/reports/新提示词.txt` 措辞。(6) 扩展针对性领域、提取/审核、API、生产运行/状态及浏览器测试，在既有中英验证报告记录实际结果，再独立审核。

**验收。** 无规则日期的原文产生可审核候选，不编造日期，其余参数/证据完整后可启用。后续交易日可发现新独立信号，旧信号仍过期且不可重复使用。停用/替换阻断旧规则/信号/排队普通提醒；仅保存无影响；内容修改必须重新审核。覆盖风险锁存与明确解除、T+1、CORE、最大数量、完整正数 100 股模拟与幂等。旧含日期的规范字节/哈希及授权边界完全不变。明确和含糊期限保持可见，不能被新默认值隐藏。正式 API 与单一 `/plans` 浏览器流程一致。中文生成模板不再把缺截止日期视为遗漏，同时保留单次信号窗口与其他参数缺失语义。

**验证与排除项。** 仅用确定性的临时数据库/虚拟供应商：`.venv/Scripts/python.exe -m pytest <affected tests> -q -m 'not live'`、`.venv/Scripts/python.exe scripts/generate_frontend_types.py --check`、受影响 Ruff 检查、`npm run test -- --run`、`npm run type-check`、`npm run build` 及当前 Playwright 流程。复用未受影响验收，不重复高成本回测容量测试。其他策略、指标、供应商、恢复架构、指数功能、基本面边界、记账设计、券商执行、生产配置/数据库、提交、推送与部署均不在范围。


## U09. 单计划监控闭环最终 API 审阅（2026-10-09）

OpenAPI 快照 SHA-256：`dde2866b81a9710a51bf7817eeeb30513cfb4e844437adba7a2ef202fd52caa0`。本次限范围最终批准依据已实施的[监控闭环提案](../backtesting/PROPOSAL-monitor-loop-backtest.zh-CN.md)、[操作指南](../../operations/monitor-loop-backtest.zh-CN.md)及 MV46 证据。用户授权完成剩余 20 项并逐项推送 GitHub；此处在门禁通过后记录具体已审阅实现，不将授权本身当作验证。

当前监测 v2 快照 SHA-256：`d34ffd622021a50127a6f92cbf81be8323884f1f5b2dc36e529a7ca2c0b9c807`。上方批准身份对应兼容监测 v1；两种 profile 的已审阅回测差异一致，各自原监测接口保持精确。

与此前已审阅的 `7a92f75` 统一研究快照相比，挂载契约共有 62 条路径：52 条原路径全部保留，新增下列 10 条。七条准备路径覆盖创建/读取/原文/提取/审核/取消/明确恢复，三条服务路径覆盖惰性状态及明确修复/恢复/停止。不增加第二种计划类型、每日后继、批量运行、同时任务、监测控制或原生导出路径。

| 新增路径 | 已审阅操作 |
|---|---|
| `/api/v1/backtest-preparations` | POST：201 耐久单原文准备 |
| `/api/v1/backtest-preparations/{preparation_id}` | GET：200 耐久进度 |
| `/api/v1/backtest-preparations/{preparation_id}/source` | PUT：200 绑定修订的编辑 |
| `/api/v1/backtest-preparations/{preparation_id}/extractions` | POST：202 明确自有提取 |
| `/api/v1/backtest-preparations/{preparation_id}/reviews` | POST：200 已审核不可变清单 |
| `/api/v1/backtest-preparations/{preparation_id}/cancellations` | POST：200 / 202 已结束或等待排空的取消 |
| `/api/v1/backtest-preparations/{preparation_id}/recoveries` | POST：200 明确确认已结束的恢复 |
| `/api/v1/backtest-service` | GET：200 惰性状态/能力 |
| `/api/v1/backtest-service/recovery-requests` | POST：202 局部修复或恰好一个所选任务恢复 |
| `/api/v1/backtest-service/stop-requests` | POST：202 接受自有停止 |

既有操作差异仅限 `POST /api/v1/backtest-runs` 接受增量 `PreparedBacktestRunCommand`，以及 `/api/v1/backtest-runs/{run_id}` 的 GET/PATCH 接受增量 `BacktestLoopRunView` 响应。原请求参数、收据/状态/错误结构、PATCH 命令及旧分支保持精确一致。三个改动的原模式为 `BacktestDetailView`、`BacktestFillPage` 和 `BacktestRunPage`，仅增加原生事件/成交/汇总分支，其他属性及 100 项上限保持一致。新增 108 个可达模式，涵盖有界准备/原文审核、共用 Schema 5 条件、期初账户/已知未知事实、原生因果报告及封闭服务命令。没有原模式被删除或发生其他修改。两套生成 profile 均对照挂载路由检查。

准备变更沿用本地来源/幂等保护、严格修订绑定、单原文输入、3 次尝试、封闭候选分支及未知/取消调用排空保护。提交冻结一份已审核计划/账户及一次确定的截止，回放消费复制证据，不新增提供方/AI 工作。原生结果保留精确金额、来源、因果收据身份及有序分页。内部成交存储键绑定运行，公开收据标识及精确旧记录验证保持稳定。原生闭环导出继续在流响应前返回 409，既有支持模式冻结导出保持兼容。

服务状态保持惰性，控制绑定启动 `epoch`、`expectedRevision`、原始请求体/键及最多一个所选 `resumeJobIds` 条目。接受 202 控制收据不代表清理完成。READ_READY/READY 均不自动授权待恢复任务。一个未完成任务会阻止新建及互斥操作，直至最终状态或明确有证据的恢复。取消中及未知工作保留槽位，自有晚完成工作实际排空前阻止替换。真实有界 SQLite BUSY/LOCKED 元数据冲突使用既有 503/Retry-After 错误结构，保留原始请求重试，不改变其他 SQL 故障。服务/线程上限及每十分钟五次实验的实测负载边界保持 ML15–ML17/ML-O08/ML-O09 的说明。

U04/MV12 保留历史 `a0915f7` 批准不一致及针对 `7a92f75` 单独审阅的纠正。此 U09 批准仅在 MV46 记录的最终接口检查通过后替代当前契约身份，不抹去先前失败、不认证真实 AI/行情提供方、不批准生产迁移/部署，也不扩展已接受的同进程限制。

## U10. 已授权的指数总览契约扩展（2026-10-09）

OpenAPI 快照 SHA-256：`76a63344e2ff29ed50c44d4ff7a5fa1e5f5f2faf938274991f8b0b6edd194c29`。当前监测 v2 快照 SHA-256：`a2d99ac2c89cca1dd031cf2045251be24524550da80f1012df1e36cb0a4d595f`。用户于 2026-10-09 授权实施并验收 [SPEC-index-close-display-repair](SPEC-index-close-display-repair.zh-CN.md) ICDR01–ICDR10。U09 保留原有监控闭环历史批准及其范围。

相对于 U09 快照的限范围比较证明，两种 profile 的全部既有路径和结构均保持不变。每种 profile 现有 63 条路径：唯一新增操作为只读 `GET /api/v1/market-indexes/overview`，支持结构共五个：`MarketIndexLatestAcquisition`、`MarketIndexOverviewData`、`MarketIndexOverviewItem`、`MarketIndexOverviewResponse`、`MarketSessionView`。不增加计划、记账、供应商或执行操作。生成快照／类型与实际路由一致。已执行的验收和发布结果记录在[配套验收报告](../../verification/2026-10-09-index-close-display-repair.zh-CN.md)。

## U11. 按日连续回测具体 API 审查（2026-10-11）

OpenAPI 快照 SHA-256：`7fc0340a8b2a07414f09dc09f2fd894f4be6aeb3aa4401323cea8c0c691f4a43`。规范监控 v2 快照 SHA-256：`b9d8b1e79b3c0b4637c91095ad34cff671b96c3d6cc39150eefd05218cacbf65`。生成 TypeScript SHA-256：兼容版 `5dccf9683a0def43a65dcee44fcbeddb6b0b212c70b7b0139a0cd5d18461b047`；规范版 `80d3a8e49f490a26f3daee1ed5411caf0f1eae27d281c548a21c7e21a03bb477`。

依据 RP05-A03 持续授权，本审批记录两套实际生成差异相对 U10 的独立审查，实施基于 `05cad3e` 加公开创建格式标识修正。授权与验证相互独立，保留 U09/U10 历史身份。每套配置现有 64 条路径：仅新增只读 `GET /api/v1/backtest-preparations/{preparation_id}/items`。七个既有准备操作和运行 POST/GET/PATCH 增加显式 v2 分支（共 10 个既有操作）；操作 ID 与错误响应精确不变。没有删除路径或旧模型。仅 `PreparationCreateCommand`、`BacktestRunPage`、`BacktestDetailView` 增加联合分支；其余 397/410 个旧模型及全部监控操作保持不变。

36 个新增模型覆盖有界集合创建/进度/分页、条目修正/整链审核、来源绑定候选证据、版本切换与连续结果。创建必须使用 `schema_version: backtest-preparation-v2`；其他集合变更必须使用 `schemaVersion: backtest-preparation-v2`；连续运行提交必须使用 `schemaVersion: prepared-loop-plan-v2`。来源/版本最多 256 项，条目页最多 100 项，精确绑定 expectedRevision，并通过 nextOffset 自适应返回完整条目。修订号仍为 JavaScript 安全整数。继续遵守 4 MiB 请求/结果和 2 MiB 准备投影限制；生成数组类型无法自行约束运行时长度。

`monitor-loop-result-v2` 提供有序版本/来源证据，以及通过 `report_schema_version` 标识的 `backtest-report-v5` 类型化报告摘要。公开摘要不含私有完整计划表和原始来源，不能作为完整私有报告独立重算哈希；后台仍必须验证不可变报告与输入。旧 v1 准备、v4 报告字节/哈希、受支持导出、唯一未完成操作、取消/未知工作排空互斥、同进程唯一工作线程及最近 30 份保留规则不变。循环回测导出仍返回 409。不批准新增全局资源、配额、实时监控控制、生产迁移或部署。

独立审查先在两套配置中复现创建格式标识可省略的问题，再以公开子类型修正，使契约匹配 HTTP 分派，同时保持私有默认值精确不变。两份生成 TypeScript 与各自生成器一致。实际接口门禁及待完成的前端验收记录在 RP-V14；本 API 审批不代表 RP-T15–RP-T20 已完成。

## U12. 每日连续功能操作收尾（2026-10-11）

RP-T01–RP-T20 及 RP-C01–RP-C07 已依据 RP05-A03 完成。原 ML-A07、ML-A11、ML-A13 和 ML-A16–ML-A18 仍是有效验收，并通过已记录离线检查。一个有序原文集合串行提取、整链审核并提交一次；每日替换／延续使用一个连续账户和一份结果。后续账户陈述不能覆盖账本。精确字面原文审核及首日期初时点修复保留已审核证据边界和原服务端权限。

[操作指南](../../operations/monitor-loop-backtest.zh-CN.md)与[验证报告](../../verification/monitor-loop-backtest.zh-CN.md) RP-V19/RP-V20 记录真实 Chrome 业务／重试／编辑／互斥、完整权益、兼容／故障测试及未降低的 600/600 秒负载门槛，并区分合成 AI／行情输入、实测同进程边界与真实供应商或最大容量认证。U09/U10/U11 保留历史范围；U11 四个批准哈希保持精确一致，两套生成契约均通过。本收尾不改变公开 API 形状或批准身份，不进行生产迁移／部署，也不授权新平台范围。修改为本地提交，本轮不推送。

## U13. 已授权的单份计划库契约（2026-10-16）

用户明确要求一次准备一份、组合已审核计划，因此授权两个监控配置中的以下具体路径：`GET /api/v1/backtest-plan-library`、`POST /api/v1/backtest-plan-library/preparations`、`POST /api/v1/backtest-plan-library/compositions`。保留准确路径白名单和现有公开错误结构。不修改监控启用契约。

创建请求为 `SingleSourcePreparationInput`（`preparation_id`、一份 `source`、可选准确 `reviewed_base`）。组合接受 `PreparedPlanCompositionInput`（`preparation_id`、1–256 个不重复 `plans` 引用）。两类写入均要求来源／幂等保护并返回 201。计划库读取使用 `offset`、`limit`（1–100）和 `no-store`，返回已审核身份、哈希、来源 ID、生效日期、代码／名称、前序引用和审核时间。集合进度增加 `workflow`、`editableSourceId` 及可选 `baseAccount`。保存时来源日期仍可选；提取前执行生效日期预检。审核和回测路由保留原有版本契约。

时间顺序、不可变前序证据、审核、组合及连续账户权限均由服务端负责。原始写入回执可准确幂等重放。已确认行为、边界和验证见 ML21、SP01–SP05。中英文版本描述相同字段和路径。

OpenAPI 快照 SHA-256：`dfdf2e1a1d33cc1f7023720c814b03ce8e8b982f6bb42ec8faeb79abfb2957be`

规范监控 v2 OpenAPI 快照 SHA-256：`c436a671a1734240fce9c4c758d366afb50e4e0f16e4b218117ff288a9ce41fb`

## U14. 原文确认契约（2026-10-16）

用户授权修复来源支持的信息并集中确认。新增可选 `confirmationSummary` 投影（`automaticFacts`、`questions`、`processingIssues`）、`CONTEXT` 分类、待审核 `SOURCE_INTERPRETATION`、可为空的停用区间及固定价格引用日期、分笔信号顺序。旧版格式保持原编解码，不推定审核或执行授权。参见 [SC-01–SC-03](../../../tasks/source-confirmations.zh-CN.md) 及验证报告。

OpenAPI 快照 SHA-256：`2d1a16ef1d13d3112abc4c3635f033ee8377c782c0c3679b97f8330b3f0a94e3`

规范监控 v2 OpenAPI 快照 SHA-256：`34d509fab8aa647e3404f74060d721c2cf0a2267bd6fc70738e3fa6e29b9bded`

## U15. 统一准备与规则变更（2026-10-16）

用户授权移除完整／修改类型选项。准备下一份默认关联刚审核的前序；新页面可默认关联单一标的、最新生效日唯一的版本，计划库存在歧义时才需选择。仍可明确开始新计划链。沿用可选的 `reviewed_base` 固定准确的不可变前序，API 路径和模式不变。

审核展示 `RETAIN`、`MODIFY`、`ADD`、`REVOKE` 及前后值和依据。具备来源绑定的重述可以确认变更，无需原文包含内部规则编号。未提及的每个策略字段必须具有明确继承范围，或由当前有效依据重述相同值，或属于相同的固定产品常量，否则继承仍待确认。取消必须唯一对应前序规则，不能从未提及推断。同一 compact-wire 操作重复出现时合并依据，冲突动作仍报错。账户上下文只有在没有事实、依赖和额外键时才能将空对象视为 null。已表达的未核验条件仍保持未核验；描述这些条件或停用区间的提示不会单独阻止审核。

仅现金未知不再使已审核策略失去后续提取资格。来源／候选哈希、原始证据、整体审核和连续账户规则仍为权威。参见 [UP01–UP03](../../../tasks/unified-preparation.zh-CN.md) 和[验证报告](../../verification/2026-10-16-unified-preparation.zh-CN.md)。

## U16. 仅按仓位约束的研究资金模式与日线依据（2026-10-17）

OpenAPI 快照 SHA-256：`de10c595c26c0ae375e3d895f28ba2b2cab8e929dba412de4aa005d1efd0f7fa`

规范监控 v2 OpenAPI 快照 SHA-256：`07d2b38c4eda309f402fa7540b944aaf7c92e08e2953ea082089efcb9e20763d`

用户明确要求取消期初现金要求。新原文审核在原现金判别字段中使用 `PositionLimitFunding`，`kind: POSITION_LIMIT_ONLY`，不增加接口或资金模式选择控件。历史 `KNOWN`、`UNKNOWN` 输入及其来源证据校验仍按原语义读取。新买入仍严格执行计划授权、最大持仓、T+1 和数量规则。费用／成本及成交盈亏连续保留，不计算本金收益率／净值回撤。冻结回放数据集可选嵌入有界复权因子依据；省略时保留旧哈希。参见[操作指南 ML-O14](../../operations/monitor-loop-backtest.zh-CN.md)及[验证记录](../../verification/2026-10-17-daily-basis.zh-CN.md)。

## U17. 原文明确的先行收盘条件（2026-10-17）

用户要求分析零成交并自动处理原文明确信息，授权增量添加 Schema 5 条件 `DailyPriorClose`（`type: DAILY_PRIOR_CLOSE`、`since_date`、`price_fen`、`comparator: GT | GTE`）。不修改接口路径。仅从 `since_date` 当日开始、更早交易日的完整收盘可满足先行条件；最新日线所属交易日用于后续判断，不能同时证明两个阶段。必须有已准入的价格基准和历史依据。历史缺失或截断保持 `MISSING_INPUT`；完整窗口内没有合格先行收盘则为 `UNSATISFIED`，原因 `PRIOR_CLOSE_NOT_SATISFIED`。

自动规范化要求原文明确唯一的收复门槛、先收复再回踩的顺序、尚未收复的现状，以及已确认生效日。该日期作为准备元数据界定新的收复窗口；未修改的继承规则保留原窗口。收复条款和回踩条款均绑定原文证据；不为回踩、蜡烛形态、量能和相对指数描述补造数值阈值。已知不满足的前置条件决定 `ALL` 结果时，未知子条件仍可见。审核把已知前提展示为自动处理事实，业务问题仅保留待明确口径。已审核版本和结果保持不可变，采用新表达需要重新提取、审核和回测。

请求压缩移除重复的 schema 标题和判别注解，保留联合类型约束、原文、字面值及服务器校验。两份生成契约及 TypeScript 类型均包含新条件。验证另见 [ZF-V01–ZF-V04](../../verification/2026-10-17-zero-fill-audit.zh-CN.md)。

OpenAPI 快照 SHA-256：`fb3f08ff3826ae1d07be99c994565bea70d1667344280b966afe5579b9845df5`

规范监控 v2 OpenAPI 快照 SHA-256：`172d21503bca7283c5a6eea6d0279770187c0c16e43317854e0ed0ba828e41ba`

## U18. 逐份计划结果诊断（2026-10-17）

用户的结果页需求授权在已有 `BacktestLoopRunView`、`BacktestScheduledRunView` 中增加可选 `planDiagnostics: LoopDiagnostics | null`；接口路径、冻结报告格式、报告哈希及执行行为不变。诊断内部字段沿用原生 snake_case。`availability` 为 `AVAILABLE | EXPIRED | UNAVAILABLE`；`plans` 按冻结顺序包含 1–256 份身份。每份包含来源／版本／生效日、买入规则及成交／评估数量、根条件结果统计、`review_status: PASSED`、分类、示例和抽样标识。保留的审计明细不可用时，逐份成交数为 null，不补造成零。

示例将审计序号／时间及根条件结果，与要求、实际依据和原因绑定。分类区分 `MARKET_UNMET`、`QUALITATIVE_UNRESOLVED`、`PROCESSING_ERROR`、`DATA_UNAVAILABLE`、`EXECUTION_BLOCKED`、`NO_BUY_RULE`、`NO_EVALUATION`、`CONDITION_MET`。每份最多八条示例，总计最多 256 条；统计所有保留评估，合并按日重复条件，示例排除旧日线的重复延续。十进制价格保留不足一分的精度。先行收盘要求旁的当前行情价明确标注，不得当作合格先行收盘。`ANY` 已有备选满足时，不把未采用分支的未知条件展示成阻断。

在同一只读事务内读取结果持有的不可变输入和保留审计，校验记录／事件身份和已发布完整事件流摘要后返回有界投影；发布阶段的语义校验保持权威。失败／未审核准备记录不属于已完成回测，不能将其缺席诊断为当前提取失败。明细缺失时明确返回可用性。读取诊断不调用 AI、不修改策略、不要求手工确认、不新建回测。原生视图校验版本、来源日期和成交总数绑定；前端也支持合法 `POSITION_LIMIT_ONLY` 及独立审核计划库成员的 null `baseHash`，非空前序关联校验保留。参见 [RD01–RD03](../../../tasks/result-plan-diagnostics.zh-CN.md)。

OpenAPI 快照 SHA-256：`4875f2c9c4404909ea78e285bccb0d92896675e0ad5dc7554acfdf3931f016d2`

规范监控 v2 OpenAPI 快照 SHA-256：`1a38659bbb064a60c9c604089d2b8479d0f51bda1eff8bed36da11662a67786d`

## U19. 通用前序继承与有界纠正（2026-10-17）

用户的通用流程请求授权有版本的 `PREDECESSOR_PATCH` 解释：准确的已审核前序默认提供全部未提及规则和字段。仅对新增量候选替代 U15 的明确保留要求；历史冻结输入保留原解释。引用原文的语义变化按稳定身份表达 `RETAIN`、`MODIFY`、`ADD`、`REVOKE`，不增加接口或自动审核权限。

增量可选元信息包括操作的 `intent`／`rationale`、条款的 `semantic_role`、`SOURCE_SEMANTIC` 绑定及准备解释契约。每次失败的准备调用可保留最多 64 条、每条最多 512 字符的 `repair_feedback`，以及最多 32000 字符的 `repair_context_json`。最多两次自动纠正与原三次调用上限共享预算；每次仍绑定原文、前序和工作进程占用。诊断描述处理错误。真实原文歧义仍是业务问题，未提及的未变规则无需确认。前次未审核候选仍是不可信纠正上下文，不能自行批准。

内部 AI 传输现请求 `monitor-loop-delta-wire-v3`，包含执行授权和时间先后结构检查，不增加公开接口。候选存储使用无损 `source-clause-pool-v2` 证据／路径去重，限制展开体积并兼容历史读取；公开格式及下方哈希不变。明确撤销的规则在最终数量校验及证据索引解析前移除。

两套生成接口及前端契约均反映这些增量内容。此处记录契约范围，不代表真实模型验收通过或已部署。参见 [GI-01–GI-02](../../../tasks/generic-plan-inheritance.zh-CN.md) 和[验证记录](../../verification/2026-10-17-generic-inheritance.zh-CN.md)。

OpenAPI 快照 SHA-256：`f0a049aaacea9bf5d9371bc6402c5954cd8bb4c83097cf9aa18d55e63432d0c8`

规范监控 v2 OpenAPI 快照 SHA-256：`bfeab749334df8adbd2324be09ab2b3e1153d3b8d6928c53928f06a49e9f44b1`


## U20 — 冻结结果规则对照

已完成的连续回测提供只读、单份响应 `GET /api/v1/backtest-runs/{run_id}/rule-changes/{source_id}`。`BacktestRuleChangesView` 绑定 `runId`、`manifestHash`、`sourceId`、`versionId`、`previousSourceId` 和 `previousVersionId`；`relationship` 为 `INITIAL`、`INHERITED` 或 `INDEPENDENT`。`changes` 最多包含 64 项 `PlanChange`，提供完整 `before`／`after` 值及 `RETAIN`／`MODIFY`／`ADD`／`REVOKE` 分类。比较最终冻结的政策区块和稳定规则标识（风险分支使用 kind），忽略计划身份字段及列表重排。不重新解读原文，也不依赖纠正前已过期的变更清单。旧独立版本比较相邻政策，但不宣称审核继承。运行、原文不存在或不支持的单计划运行返回 404。

结果界面一次加载一份，校验运行／清单／版本／前序标识，拒绝过期响应，并提供明确重试。显示所有分类和完整字段，区分修改规则中的未变化字段，将整数分值和固定 FEN 参照换算为元。现有结果汇总大小边界及冻结报告身份不变。不调用 AI、不回放、不迁移数据库、不新增交易授权。验收及双语验证遵循 `tasks/result-rule-comparisons.zh-CN.md`。

OpenAPI 快照 SHA-256：`cbc73be169c2f0a9b2758f8f93655813a6b8d17279a1340457ac30a4a320ae38`

规范监控 v2 OpenAPI 快照 SHA-256：`6dd7e9edf672b427782a9714e86e5bf364d50381a85b1963301914639a2b5f2c`


## U21 — 风险取消的适用范围

本次原文复核授权为 `PlanUpdateOperation` 增加可选 `scope_assessment`：`ENTIRE_RULE | PARTIAL_RULE | CONTEXT_ONLY | UNCLEAR`。旧序列化未提供时继续省略。新的私有 `monitor-loop-delta-wire-v4` 要求逐条判断前序风险分支的适用范围；缺少判断属于次数受限的 AI 自动纠正，不是原文缺失问题。携带适用范围的保留操作不能在背景归一化时丢失。整体取消需要整条规则的授权，排除新仓不等于删除所有持仓的保护。当部分范围无法表达时，在不可执行候选中保留前序风险／价格证据。`UPDATE_PARTIAL_SCOPE_UNSUPPORTED` 表示系统执行能力限制，不是需要手工补填的事实，也不授权不加限制地执行继承退出。

历史冻结读取保留原哈希。新计划库前序／组合使用重新校验，旧范围问题返回 `REVIEWED_RISK_SCOPE_RECHECK_REQUIRED`。仅已审核记录可请求历史校验。本次不增加端点或按持仓范围执行的引擎。参见 [RW-01–RW-03](../../../tasks/risk-withdrawal-scope.zh-CN.md) 和[原文核对](../../verification/2026-10-17-risk-scope-audit.zh-CN.md)。

OpenAPI 快照 SHA-256：`ddeb1af3aec464d7ac62410df7b3fba991994626555c12b8eb104897d474fe28`

规范监控 v2 OpenAPI 快照 SHA-256：`dff005b984e4c76406c7529306f7fbb88f3bd75a17036cbf2966dc1f6725c891`

## U22. 按持仓批次执行风险退出（2026-10-18）

用户授权补齐 U21 记录的范围执行边界。Schema 5 风险分支增加可选 `holding_scope`（`mode: BEFORE_TRADE_DATE | FROM_TRADE_DATE`、`trade_date`、可选且不包含该日的 `end_trade_date`）、稳定 `rule_id`，以及普通风险成对的 `risk_line_fen` / `risk_comparison`。最多支持 64 个不同风险标识。Schema 4 契约不变；可选字段缺省时保留历史序列化。后续限制取持仓日期窗口的交集，不能悄悄扩大继承保护的范围。

原文明示排除新仓时，转换为有原文证据的适用范围修改，保留前序价格、目标、确认及停牌政策。未提到旧仓指令时继承已审核前序。`scope_change: EXISTING_POSITIONS_ONLY | NEW_POSITIONS_ONLY` 为可选操作元数据。私有 `monitor-loop-delta-wire-v5` 和次数受限的专项范围纠正区分新旧仓适用性与整条规则取消。缺少方向属于自动处理的提取纠正；真正的原文歧义单独保留。不要求用户手工确认以弥补引擎限制。不为新仓编造止损。

风险判断、买入阻断及义务完成只针对适用持仓。初始持仓可以通过更早的期初观察时间归类，不编造买入日期。新模拟批次及回测批次可选记录 `plan_version_id`。风险动作、模拟状态及回执可选保留 `lot_allocations`（`id`、`bucket`、`quantity`），沿用最多 500 批次的边界。执行时原子重算授权分配，遵守 T+1 和已知可卖数量，扣减准确批次并释放对应实际成本。旧批次不可卖时不能改卖被排除的新仓。计划切换保留已锁定确认；适用持仓退出后，即使还有其他持仓，该义务也正常完成。

既有 API 路径提供这些增量字段；不增加端点或交易审批。结果页在完整规则对照旁展示适用范围及实际退出批次。完整对照边界为 192 项，覆盖最多 64 个风险分支中新旧标识互不相同及政策区块的情况；变更提案仍最多 64 个操作。历史冻结结果保持原样；修改后的已审核政策产生新的输入／运行身份。参见 [CR-01–CR-03](../../../tasks/cohort-risk-execution.zh-CN.md) 和[实际验证](../../verification/2026-10-18-cohort-risk-execution.zh-CN.md)。

OpenAPI 快照 SHA-256：`5d6dff24961ae06dafe422211775851ff1fc55cbb91267e9d5b79f8a58261404`

规范监控 v2 OpenAPI 快照 SHA-256：`4c033709abf001c88e6a1ae9ee667b90359b51a3f34b6d34ad63edc9ef3b73d9`

## U23. 运行记录覆盖日期筛选（2026-10-18）

用户授权简化运行记录筛选，并区分回放截止与实际执行完成。所有结果类型的常用日期均指包含边界当天的覆盖结束日 `eventEnd`。`GET /api/v1/backtest-runs` 增加可选 `eventEndFrom` / `eventEndTo`，分别为有效 `YYYY-MM-DD`；逆序区间、无效日期、重复键和未知查询键仍拒绝。与既有条件使用 AND 组合，在 SQL 分页前参与签名游标上下文。存储比较规范摘要的 `event_end`，不比较 `completed_at`、任务完成时间或今天日期。

既有筛选响应增加可选可空日期字段，未使用时省略，因此旧无日期筛选响应和游标上下文不变。前端核对回显日期条件及每项返回结果的覆盖日期。旧 API 客户端／链接的 `completedFrom` / `completedTo` 保持原结果时间语义，不重新定义为实际任务完成时间。历史连续回测的 `completedAt` 是证据截止时间。冻结报告、哈希、存储时间戳、保留规则和固定 `completedAt:desc,runId:desc` 顺序不变。表格将该值标为结果时间，静态文字说明排序；实际任务完成仍是独立任务事实。

界面包含股票、覆盖截止日期及保留状态。结果操作使用“保留”／“取消保留”，已保留明细免于常规过期清理。本次只调整界面文案，`pinned` 及存储语义保持不变。根据用户进一步简化要求，数据集哈希和单版本 ID 不再提供筛选控件或折叠入口。页面 URL 在首次列表读取前清除 `datasetHash` / `planVersionId` 及其游标，保留其他条件并返回第 1 页；内部 API 筛选和存储标识不变。旧时间链接条件仅在已有条件时明确标为“旧链接时间条件”，不静默转换为覆盖日期。参见 [RF-01–RF-03](../../../tasks/run-record-filters.zh-CN.md)及[验证记录](../../verification/2026-10-18-run-record-filters.zh-CN.md)。

OpenAPI 快照 SHA-256：`a94974a7d4b7ec26239b72574d87b4a97fd3dbda353833b5a7eb7056e398d67b`

规范监控 v2 OpenAPI 快照 SHA-256：`a3833f1fac7735528866dd2ab3a6989ce519657c45c9e044871a626d51784e7d`

## U24. 历史读取与准备进度可靠性（2026-10-18）

只读元数据调用可等待既有归属线程：最多 8 个等待读取，每个准入等待最多 5 秒。每个元数据归属者仍最多执行一个物理调用。写操作继续在占用时立即拒绝；重任务准入、线程数量、控制响应、初始化看门狗及物理排空规则不变。等待中取消／超时不会事后提交工作，取消正在执行的 HTTP 等待者也不释放物理线程。完成／清理在获取元数据槽位前会观察已准入的读取。SQL BUSY/LOCKED、过载及停止服务保留既有 503 契约。

回测历史及计划库 GET 传输仅重试明确的 `SERVICE_UNAVAILABLE` / 503，最多 3 次总尝试，间隔 1 秒，等待可取消。不重试 POST/PUT、其他错误或无效成功响应。计划准备轮询独立保留：已有工作进行时每 2 秒读取；首次读取或终态详情不完整时，对临时 503／修订 409 最多增加 3 次刷新。只有摘要和详情完整读取成功才重置恢复次数。导航／卸载会中止计时器及过期读取。GET 不重发提取、审核、取消或执行。

前端准备校验接收既有可选 `confirmationSummary`、`repair_feedback` 和 `repair_context_json`，保留封闭字段、原文／修订绑定及诊断上限（64 条反馈，每条 512 字符；上下文 32000 字符）。准备投影在 2 MiB 之外同时执行前端既有的 50000 节点／32 深度预算；详情自适应分页通过 `nextOffset` 返回剩余完整条目，不截断原文证据或提高上限。不补造原文事实或跳过语义审核。旧候选存在必需补充项时，即使有确认汇总也继续展示对应控件；仅供展示的汇总不能隐藏未完成审核要求。准备初始化日志区分看门狗超时和失败类型，不记录原文正文或凭据。

公开模式、OpenAPI 快照、哈希、存储候选和冻结报告均不变。参见 [BR-01–BR-03](../../../tasks/backtest-read-reliability.zh-CN.md)和[验证记录](../../verification/2026-10-18-backtest-read-reliability.zh-CN.md)。

## U25. 开始时自动准备数据（2026-10-18）

用户已授权移除四个人工准备入口。已审核原文回测在开始后检查本地证据、补齐已结束日期的历史数据、重新验证，再提交冻结计划回测命令。开始操作授权本次有界数据准备；访问页面、读取 URL 不下载数据或授权 AI。现有同步、验证 API 保持兼容。旧版本与数据集回放继续使用其已冻结的数据集。

增量只读契约为 `GET /api/v1/backtest-run-data?preparationId=...&manifestHash=...&endDate=YYYY-MM-DD`。可选 `endDate` 保留既有上海提交日期默认值。`PreparedBacktestDataView` 返回 `preparationId`、`manifestHash`、`endDate`、`ready`、`syncScope` 和 `blockers`，设置 `Cache-Control: no-store`。必须绑定准确的已审核清单；无效、重复、未知查询和过期绑定失败。股票、开始日期、预热和可同步结束日期由服务端规则与日历推导。最终提交重新校验执行依据、边界和证据后复制输入。不增加工作线程、任务种类、数据库迁移或 AI 调用。

只有明确开始且数据缺失时才串联现有持久化 `DATA_SYNC`，使用 `allowNetwork: true` 和 `refresh: false`。权威进度采用既有串行 2 秒轮询。验证失败阻止 `BACKTEST_RUN`。变更回执丢失时保留原请求体和键，结果不明时不得替换为新操作。明确重试会重新检查缓存，保留已完成下载。即使同步迟到成功，取消也阻止后续执行。卸载页面中止读取并阻止后续命令；已接收的服务端任务仍可通过记录查看和取消。刷新页面不静默续接流程或恢复历史任务。

可变缓存缺失时，准备流程可复用结果自带且校验通过的事实。最多检查 20 个首份计划匹配的输入。计划日历与审核依据、期初账户、数据要求、股票日期口径和准确证据截止时间必须一致；保留预热可以更长，不能更短。每个复制日和 artifact 哈希均须校验。新提交单独绑定自己的边界、输入和数据集标识，复制相同事实字节，不修改旧输入、复制日或报告。不同截止时间、不同规则依据或损坏证据不得复用。现有保留与维护机制不变。

历史数据管理改为只读：移除 `应用到当前 URL`、`同步历史数据`、`本地验证数据集` 和 `刷新已缓存表面`，保留筛选、分页和任务查看、取消。见 [AD-01–AD-03](../../../tasks/automatic-backtest-data.zh-CN.md)。用户已批准该具体行为，下方哈希标识增量数据检查契约，不代表交易规则或历史报告发生变化。

OpenAPI 快照 SHA-256：`6de1b8500f2b6bb217e419c191861579bb27cdaa8ee40078c1b6e566ddee2228`

规范监控 v2 OpenAPI 快照 SHA-256：`6a49893bef934394a1034eed225711cc152fb47684322878b2c84b6e08f9ad95`

## U26. 隔离已验证结果读取（2026-10-18）

剩余已完成结果 503 是已测量确认的元数据队头等待超时。汇总投影必须在同一保留一致快照中，只读取校验一次复制输入、原生报告与诊断。保留复制日规范字节及哈希检查、报告输入汇总绑定、类型化保留事件及其完整已发布摘要、诊断预算与过期状态。不改写证据、规则、历史输入、报告或 SQL 投影。

区别于 U24 的短元数据重叠修复，本次跟进增加一个惰性有所有者的结果读取线程，不增加重执行工作线程。汇总、规则对照和权益投影使用该通道，最多一个物理调用、8 个观察者及 8 个不同进行中键，不同排队工作准入等待 60 秒。元数据保留 8 个等待读取及 5 秒；写操作准入与重任务槽位不变。相同并发结果读取按操作、运行、来源键共享活动工作，汇总键还包含固定状态。完成后移除共享工作，后续请求重新校验当前存储证据，不得用持久响应缓存隐藏保留或损坏变化。

取消观察者绝不取消其他观察者或释放物理工作。停服、排空统计纳入新所有者，保留脱敏 SQL BUSY/LOCKED、停止及过载 503/Retry-After 行为。公开路由和 schema、OpenAPI、依赖、数据库 schema 及 AI/联网权限不变。实际验证对比新旧报告完整响应及保存哈希的全部 50 份自有文件；[RR-01–RR-03](../../../tasks/result-read-isolation.zh-CN.md) 及[验证记录](../../verification/2026-10-18-result-read-isolation.zh-CN.md) 记录本次范围内结果，不保证永无 503，也不代表负载认证。

## U27. 已审核计划统一复用，2026-10-19

OpenAPI 快照 SHA-256：`2b5963fcb0b5445fac66a4e701b608b22f0a441949da81956345a2c33a1c3985`。Canonical monitor v2 snapshot SHA-256: `ed664052450bd40c9978571c855ee4ed704d369d4853a667877277bbc8ed262f`。用户批准 PRU01–PRU11 的有界实施，并明确授权删除 JSON/YAML 导入接口。参见[规格](../backtesting/SPEC-plan-reuse-unification.zh-CN.md)及[验证记录](../../verification/2026-10-19-plan-reuse-unification.zh-CN.md)。

新增 `POST /api/v1/backtest-plan-selections` 和 `GET /api/v1/backtest-plan-selections/{selection_id}`，在现有数据检查／运行命令及结果联合类型增加绑定选择的工作台分支。冻结原审核计划身份与单独确认的历史研究上下文，无需重新提取或实时启用。新增复制输入使用 `monitor-loop-stored-input-v3` 和 `workbench-loop-input-v1`；旧编解码、哈希、结果字节及准备多计划执行保持权威。仅带标记准备存储增加一张不可变选择表（schema 1 → 2），旧程序会拒绝升级后的存储。

删除 `POST /api/v1/plan-imports`、`PlanImportCommand`、`PlanDocumentFormat` 及直接前端客户端／表单。已删除端点返回现有 404 信封。内部 JSON/YAML 编解码、原文准备、已有计划和结果继续可用。其他全部 API 路径、监控／供应商／错误／安全语义保持不变。生成产物与两套挂载契约一致；审批仅覆盖本次增加／删除，不代表真实供应商或部署认证。


## U28. 已审核计划库身份展示，2026-10-19

OpenAPI 快照 SHA-256：`282b181606f85de400008eaf1ca44d396567f6348572d27f7f5807109be8260f`。当前监控 v2 快照 SHA-256：`8d1bdf473c23f89d6c15635d1e60cd3cf713a92e62c2bef50c4054c0cf684591`。用户授权清楚展示八条既有记录的计划链／前序／版本。仅新增可选可空 `ReviewedPlanLibraryItem.identity`，包含 `sourceHash`、`planHash`、`planVersionId` 和 `reviewedVersionHash`，从既有不可变已审核输入投影。不修改路由、写入、存储格式／哈希、组合规则或历史结果。见[验证与只读核查](../../verification/2026-10-19-plan-library-versions.zh-CN.md)。

## U-MLP — 已批准的日线大盘联动扩展（2026-10-24）

用户已批准MLP-D01–MLP-D06并授权全部P0任务。实现按[契约清单](CONTRACT-market-linkage-p0.zh-CN.md)扩展既有流程，没有新增或删除路由。两套生成profile均新增26个可达模型，仅通过显式联动草稿／执行变体、可选决策／指数证据和编辑器能力字段修改15个既有模型。Schema 5模型定义及路由签名保持精确一致；`test_market_linkage_api.py`将两套profile的旧契约投影与`c7378a4`比较。既有review-context路由已经由[BR02](../backtesting/SPEC-backtest-review.zh-CN.md#br02-读取契约)批准，本次仅纠正旧测试白名单遗漏，没有修改路由。

OpenAPI 快照 SHA-256：`e0ebc4c27b89f22159afcdd912b6d24007722cdf07ea9c32d734551c6e50ac19`

规范监控v2 OpenAPI快照SHA-256：`e839b080b322445052fa34e135a777d8b29244e9ad519959b730e222ccaaac0b`

生成TypeScript SHA-256：兼容版`6ae388bd5d528ea240793f43433f614c996c818f1e14c65a965c64518170e36c`；规范版`9c3b26bfbdf4e07cf15f9181d6abe78264fb64681d81ccff94b392722b87a7e0`。

## U-MLP1 — 已批准的逐次例外（2026-10-24）

用户已批准全部六项 MLP1 决策，并授权实施及分阶段验收。既有流程新增 `POST /api/v1/plan-exception-previews`、`POST /api/v1/plan-exception-decisions`、`POST /api/v1/plan-exception-revocations`，与已批准的 [MLP1-09](SPEC-market-linkage-p1.zh-CN.md#mlp1-09--api-与诊断) 一致。Schema 7 路径许可本身不授予批准。精确数量、当前证据、修订及原下一交易日窗口仍由服务端拥有；批准与撤销不改变仓位，明确模拟仍是独立操作。

增量草稿／运行／编辑器／命令／报告联合类型携带候选和批准证据，以及必填事件 `actor_kind`；冻结研究使用明确的 v8 输入和来源事件，并有独立执行脚本和来源标签。[MLC1-02–MLC1-07](CONTRACT-market-linkage-p1.zh-CN.md) 记录准确编码。既有 Schema 1–6 语义、旧组件投影及公开错误契约继续由测试覆盖；不删除路径，不静默升级旧计划。本记录将最终产物与已批准 P1 范围对齐，不扩大真实数据商或部署授权。

OpenAPI 快照 SHA-256：`8d0a3bf2cad7272b41cb6d0e644b12593f4a422b738f0b7492c521e8742a6d82`

规范监控v2 OpenAPI快照SHA-256：`5ee3f6311aa13d37e615438d25d741a8568811eb609eca3caa830659236ba9b0`

生成TypeScript SHA-256：兼容版`0db9c542dc72d30f0fccb29902c8a7670a3c9cee3bf0da47b23cc41df3f3f468`；规范版`5a95e2d2311fa6fc505f962c8f5c0ddbf1dc4c807a7d1895293261ced343fc5a`。

## U-MLP2 — 已批准的交易前政策（2026-10-26）

用户已批准 MLP2-D01–MLP2-D06 及实施。仅新增 [MLP2-S06](SPEC-market-linkage-p2.zh-CN.md) 规定的 `POST /api/v1/plan-economics-previews`：读取服务端当前依据，校验准确普通／例外数量，以字面值 `authorityGranted=false` 返回估算，不创建候选、批准、模拟或库存写入。沿用原同源准入及公开错误契约。

Schema 8 / condition-plan-v4 / plan-extract-v11 增加严格政策、可空审核候选、可选冻结数量／费用及编辑器能力。Backtest-run-v9 和引用校验报告保留冻结政策及分离的例外事件／操作权限。新可选字段不写入历史记录。两种配置仅剥离枚举列出的已批准新增项后，保留原路由／模型投影，不删除路由。[MLP2-K01–MLP2-K05](CONTRACT-market-linkage-p2.zh-CN.md) 定义传输细节。本记录对齐已批准范围和生成产物，不代表 live 数据或部署批准。

OpenAPI 快照 SHA-256：`e1f840fbf03fcc868753b98e78185a6060e31ff9c46270a7d1e66b13c969c749`

规范监控v2 OpenAPI快照SHA-256：`4149e96e4ce54f76bab84d0f36d6e9465040e3c9801732a413023015e3e87f80`

生成TypeScript SHA-256：兼容版`931d2db0738738e47254afa858f26115fb531ba80f8cd3bf10bc9043e2d2f97a`；规范版`6f485c92d4470f4521b68d51a85f9be8af670ac4153ebf9a6ee9087abf7a7b0c`。

## U-MLP3 — 已批准的当前金额政策（2026-10-26）

用户已批准 MLP3-D01–MLP3-D06 及实施。仅新增 [MLP3-K05/K08](CONTRACT-market-linkage-p3.zh-CN.md) 的三条金额路由：有界当前模拟预算读取、明确审核的开仓／校正、只读金额预览。预览与开仓回执携带字面值 authorityGranted=false；开仓同时携带 inventoryChanged=false。原同源、幂等、准入与公开错误控制保留。Schema9 当前审核、运行与例外联合类型增加明确金额政策与容量证据；不虚构 max_qty、不缩量、不隐式批准。冻结9使用 backtest-run-v10 以及显式 unified-research-input-v3 和预算程序。来源记录按可用时间排序，准确批次引用与校验报告证据保持账户隔离，禁止读取当前可变预算账。两套配置仅剥离枚举的 P3 新增项后保留历史投影。

OpenAPI 快照 SHA-256：`4bd255a77fe39fb647a0475df4368bf5c32ff04c8da2ad8416f45fafdb32d148`

规范监控v2 OpenAPI快照SHA-256：`076ca6e32306c7cbe1fc3b2b2788ded8a36d823fe93d901fdefaa479b9e78c46`

生成TypeScript SHA-256：兼容版`d76bca93615eb6c82c479228404916b5f70e26303cb11eef764f511e303c5ad6`；规范版`24d090d32d7ed32b15c98c7b4efc695f017364b724022acccaad0922f0a49829`。

## U-PMA — 已批准的来源覆盖 API 扩展（2026-10-28）

用户已批准 PMA-D01–D06，以及[plan-monitor-assurance](SPEC-plan-monitor-assurance.zh-CN.md)、[source-condition-coverage](SPEC-source-condition-coverage.zh-CN.md)和[当前契约](CONTRACT-plan-monitor-assurance.zh-CN.md)的实施。本归属记录仅登记已实现的 T10a/T10b API 范围：只新增 `GET /api/v1/plan-versions/{version_id}/source-coverage`。分页与摘要均携带字面值 `authorityGranted=false`。读取校验实际来源／候选／映射及适用审核证据，不调用供应商、不写业务数据、不更新心跳、不迁移、不启用、不投递。

按顺序返回的 `OBLIGATION`、`ISSUE`、`NORMALIZATION_CHANGE` 行流保留准确来源跨度、全局阻断项、与 `serverState` 分离的已保存映射建议、准确登记的人工补参链接，以及当前与保留的历史归一化变化。仅有 `HUMAN` 来源并不确认某行。即使被建议标为背景／上下文，未证实的前向交易条件仍然阻断，处理依据是受支持的有限服务端注册表。供应商原始响应／上下文／派生载体继续私有。分页默认50行、最多100行，完整 UTF-8 页限1MiB；签名游标最多512字符，绑定完整当前证据／修订。整行不得截断，单行超限返回422 `SOURCE_COVERAGE_LIMIT_EXCEEDED`。游标格式／签名无效返回422；签名有效但绑定过期返回409 `SOURCE_COVERAGE_STALE`。新建生命周期实例会重置其内存密钥游标范围，需要重新载入第一页。150000码点分析上限保持不变：超过该范围但符合原生保存校验的来源，仍完整保留来源／映射，以 `BLOCKED` 和全局 `SOURCE_COVERAGE_LIMIT_EXCEEDED` 标记，不保存部分义务清单，也不声称自动忠实性。

两套配置仅向 `PlanVersionSummary`、`PlanVersionView`、`PlanExtractionView` 新增可选可空 `sourceCoverage`，向 `PlanReviewConfirmationCommand` 新增可选可空 `coverageEvidenceHash` / `coverageRulesVersion`。既有必填字段数组保持不变。首次确认的原生证据其他部分匹配时，缺少／传入null的覆盖字段或覆盖被阻断返回409 `SOURCE_COVERAGE_REQUIRED`；格式合法但来源／内容／审核／覆盖哈希或规则过期时返回409 `SOURCE_COVERAGE_STALE`；请求格式错误仍返回422，已存证据损坏仍返回脱敏500。传输状态 `SUCCEEDED` 可以同时具有被阻断的覆盖。`coverageComplete`、`currentReviewBound`、`canConfirmReview`、`canActivate` 相互独立；历史完整的 `ACTIVE` 版本可以不具有当前依据，且 `canActivate=false`。旧保存回执省略不存在的 `sourceCoverage`；来源读取不升级历史回执，也不制造自动忠实性。

十个新增组件严格限定为 `SourceCoverageIssueView`、`SourceCoveragePage`、`SourceCoverageSummaryView`、`SourceHumanSupplementLinkView`、`SourceIssueRow`、`SourceMappingProposalView`、`SourceNormalizationChangeView`、`SourceNormalizationRow`、`SourceObligationRow`、`SourceObligationView`。`test_source_coverage_api_projection.py` 仅剥离这组组件、单条 GET 及上述五个属性新增项，然后在两套配置中精确复原 U-MLP3 的 OpenAPI 和 TypeScript 哈希。较早的 P0–P3 投影检查先组合这层来源专用投影。既有路由、无关模型、资源限制、冻结载荷及历史哈希继续保持原意；上方 U-MLP3 及其哈希保留为历史审批。

四份产物由 `.\.venv\Scripts\python.exe -X utf8 scripts/generate_frontend_types.py` 一起生成；默认 `--check` 仅读验证规范监控v2和兼容监控v1。本次 API 范围记录不代表后续 UI、monitor-readiness、真实提取验收或实际安装就绪检查点已完成，也不增加部署或外部操作授权。

OpenAPI 快照 SHA-256：`c426102e7f9815b549a463a4fb4c38ec3c15c97213cd09864e65147a9a935cd7`

规范监控v2 OpenAPI快照SHA-256：`0361f3b1b69a23399ee8e3ec89cce87ef832c04980e7bcc88aeba72b2c0fd1f9`

生成TypeScript SHA-256：兼容版`7db80baf8b0a53b837795ac1a0ae0bb8362c390af491068d5bbfc2a201d45256`；规范版`8fdce46fec658cacfb7b782bcc91163c1ec0fa4b02d441c5d3c7356d114b5ddc`。

## U-H04 — 已实施的准确普通事实选择（2026-11-01）

本实施owner记录依据用户在PMA范围内既有H04实施授权，不是新的人类签字、策略批准，也不替换上方历史U-PMA／U-MLP3批准。[PMA-K45](CONTRACT-plan-monitor-assurance.zh-CN.md)拥有既有`POST /api/v1/plan-facts`的准确新增：可选但非null的`DailyFactCommand.conditionSelection`，仅含`ownerKind`、`ownerId`、`conditionPath`，以及唯一闭合`DailyFactConditionSelection`组件。公开仅准入schema5 ORDINARY_RULE／ORDINARY_CONFIRMATION／TRADE_DATE正式日线或已完成分钟事实。其它owner、reset、SIGNAL scope及schema6–9仍拒绝，不增加目录endpoint或UI。

缺省保持旧命令model／JSON／请求hash字节及既有null字段；显式null、别名／原名双写和嵌套额外字段拒绝422。同一幂等key改变选择器沿用既有FACT422拒绝；过期CAS仍为409。绑定由实际服务端原生／SQL／来源／审核／观察校验派生，保护不可变目标／观察并拒绝擦除／补升／移动。既有contentHash仍必填，不授予权限。客户端目标／源digest和观察对象不是可信输入。已完成且匹配的旧／新回执重放不新增FACT／FACT audit；既有重评及独立动作／发送gate保留。独立写出的旧请求前像为397个UTF-8字节，SHA256为`aa1daa25a90755da03407c0de12d47ed23b506e12ad0ce9e58015097b44115af`。

两套profile产物与C1预渲染字节相符。窄测试投影先验证完整可选非null字段及闭合组件的准确字面形状，再仅移除该属性／组件，恢复准确四个历史U-PMA hash。未变的来源专用投影随后恢复准确U-MLP3 hash，较早P0–P3／schema5投影调用者组合相同链路。不替换历史digest／断言，不改变输入document，无关字段／组件／路由／约束仍须失败。本owner记录不关闭PMA、语料提取、原始03/04、X09／X12／资源阻断、UI、monitor-readiness或实际安装，也不授权provider调用、用户数据库变更、采集或真实发送。

OpenAPI 快照 SHA-256：`8821fa8577e72eab4b607bf18306c0ccca4e30b00fa686616c9f84abcdc66563`

规范监控v2 OpenAPI快照SHA-256：`27f111593d3d95d2df5722122f5ec914c068494c69ef0b0ed6986e6c59d72bba`

生成TypeScript SHA-256：兼容版`0e160cf924a1376893b2b463d6aac4970ca22c33caf4d2f13798dad6a985efb8`；规范版`1780d5e3801ddeef0f7105bfcd70ecfc5bd134bc0859ce010a0d9b396f9621f7`。

### 退役案例专用分钟入场条件（2026-12-09）

两套公开 schema 均退役 `MINUTE_FIRST_BUY_PULLBACK`、其嵌套板块门槛和 `board_known_at`。计划和回放解码仍执行严格契约校验。继续支持通用日线入场路径、确认日指数门槛、按路径止损及 Schema 10 持续禁买。需要查看原始字节和记录时，使用[只读归档查询说明](../../operations/stock-specific-archives.zh-CN.md)。

通用信号截止时间仍使用 `execution_expires_at`（Web 契约中为 `executionExpiresAt`）。具有日内截止时间的信号，在该时间或执行交易日收盘时到期，以较早者为准。[Schema 10 MACD 历史数据例外](SPEC-market-linkage-workflow.zh-CN.md)仍允许以 500 个观察值预热，并用 501 个已完成观察值进行与上一交易日的 `MACD_HIST(12,26,9)` 比较。其他叶子条件仍受 500 个观察值上限约束。

OpenAPI 快照 SHA-256：`73d2c2867cfb842d8d1d21762b099b316ffc991cc299c492f0deb1b82f87b7f7`

安装式监控 v2 OpenAPI 快照 SHA-256：`6d1e2e7c9f482c1707733ee7d2fe08106551482c84dcde30fa5917baff1d84c1`

生成 TypeScript SHA-256 为兼容版 `9baf38b15e4720cee4a412312f669ce376f163cefc47b1600c29f8292fa01a15`，安装式 `195e83d25b6f358b8c7bbf739ad2c82d7992ea8a05ccfee5907bad41c24b49bf`。

### Schema 10 压力区不追审核

Schema 10 编辑器 schema 为 `BUY` 规则提供可选的 `pressure_no_chase` 字段。草稿保存和来源审核支持归属于该规则的字段。生产环境缺少受信盘中成交价来源时，启用以 `PRESSURE_NO_CHASE_TRADE_SOURCE_REQUIRED` 阻断。两套监控配置均通过既有编辑器 schema 字典承载此改动。[压力区不追契约](SPEC-pressure-no-chase.zh-CN.md)

### Schema 10 正式收盘撤销

Schema 10 编辑器 schema 为 `BUY` 规则提供可选的 `official_close_revocation` 和 `revocation_recovery` 字段。来源审核绑定准确的正式收盘条件和归属规则。运行时核验未复权正式价格，并永久记录符合条件的撤销。新规则需要独立来源审核和准确的前驱撤销记录。Schema 10 公开冻结回放继续不可用。[正式收盘撤销契约](SPEC-official-close-rule-revocation.zh-CN.md)

## U-PMA-readiness — 已实施的监控就绪读取契约（2026-11-14）

本实施owner记录依据既有PMA及[monitor-readiness](SPEC-monitor-readiness.zh-CN.md) MRD-S01–MRD-S10授权，登记 `5b35edd` 中的实际双配置owner/生命周期连接及 `0dbdd07` 中的共有公开路由；下列固定实施指纹是回归夹具，不是新的人类签字、策略批准，也不替换U-H04/U-PMA/U-MLP3历史审批。仅增加 `GET /api/v1/plan-versions/{version_id}/monitor-readiness`，只有一个必填UUID路径参数，没有请求体或新全局header规则，沿用既有公开错误封套。

闭合的 `ReadinessAssessment` 携带字面值 `contractVersion=plan-monitor-readiness-v1`、`authorityGranted=false`、实际准入context、六轴、完整规则事实/状态、摘要及可空原始 `freshUntil`。来源/审核、runtime、数据、库存/资金及通知事实保持独立；批准数量/消费、当前比较、持久风险义务/原属/维护、channel配置及准确历史交付均不产生交易或发送权限。原生风险/target字段保留snake_case，其他readiness投影保留既有camelCase别名。缺观察不能转成FALSE或未来WAIT。MRD的窄范围确认及通知子集保持不变。

两套配置复用所选composition唯一保留的物理 `MonitorReadOwner`、真实生命周期进度和冻结proof，边界为8次读取/15s/2次尝试、10个活动symbol、76个owner、总计50个条件叶及1MiB。schema表达六轴及逐数组边界；owner唯一性、总叶数、时间/context/来源绑定和字节边界也继续执行runtime校验。v1桥仅委托readiness及其适用生命周期hook，旧v1直接线程投影未新增此租约保护。GET不采集供应商、不评估、不续心跳、不写业务数据、不迁移、不启用、不通知。缺少/不可调用的能力返回503，准确不存在的版本返回404，UUID格式错误返回422，服务输出无效或版本错误返回脱敏500。合法reader缺当前runtime事实时仍为UNKNOWN。受支持已保存计划缺保证存储时保留UNKNOWN/UPGRADE_REQUIRED；不支持的历史计划沿用503，不补造就绪规则。存储暂停和已停止读取准入拒绝503。既有过期及两次读取撤销不能续期证据。

严格准入27个新增组件：`AxisReadiness`、`ChannelErrorCode`、`ConditionReadiness`、`DailyRiskBirth`、`DailyRiskEvaluation`、`DeliveryAttemptStatus`、`DeliveryChannel`、`ExpectedConfirmation`、`IntradayEvaluationTarget`、`InventoryRequirements`、`OfficialCloseEvaluationTarget`、`OrdinaryRiskCloseObservation`、`ReadinessAssessment`、`ReadinessContext`、`ReadinessDeliveryAttempt`、`ReadinessExecutionState`、`ReadinessMoneyFacts`、`ReadinessNotificationChannel`、`ReadinessNotificationFacts`、`ReadinessObservation`、`ReadinessRiskFacts`、`ReadinessRiskObligation`、`ReadinessRiskOrigin`、`ReadinessSnapshot`、`RecoveryDeliveryStatus`、`RuleReadiness`、`RuleReadinessFacts`。其完整属性、必填字段、引用、闭合枚举、缺省值、可空性和嵌套边界已逐项对照MRD既有模型，作为明确canonical JSON SHA-256值冻结在 `test_plan_readiness_api_projection.py` 中。`DailyOrdinaryEvaluation` 仍为私有，不出现在公开components；被排除的普通证据继续在全部旧daily/monitor响应中隐藏。两个target组件仅通过readiness的准确target字段公开。

严格投影先验证唯一完整GET及上述27个完整组件形状，随后仅剥离该路径/组件集合，复原全部四个固定U-H04 OpenAPI/TypeScript哈希。它位于 `condition_selection_projection()` 之前，覆盖独立prior-coverage调用者。未改动的H04及来源专用投影随后复原U-PMA与U-MLP3历史字节，较早P0–P3/schema5调用者保持同一链。不得修改输入、替换历史digest，无关路径/组件/字段/边界仍保留给固定哈希拒绝。canonical JSON指纹区分bool和数值，不依赖Python的 `false == 0` 或 `true == 1`。增量集成检查使用此准确投影基线及固定H04哈希，因此更新生成产物不会使它退化为与自身比较。

下列候选字节在T17a24中仅渲染到忽略的验证证据；本片四份受跟踪U-H04产物保持未改。下一生成产物配套片必须写出逐字节一致的结果，并通过实际产物/生成器检查。`test_openapi_snapshot.py::test_openapi_contains_only_approved_paths_and_public_error_schemas` 中旧的投影前路径清单断言，也需要在未改动的投影后旧路径断言之前准确登记新路径；它仍为明确待补门禁。本owner不宣称生成/历史契约整链、完整T17、UI、实际用户安装、原03/04、C05或真实提取验收完成。真实提取保持0/48，不授权供应商调用、用户数据库变更、真实发送、push或部署。

候选兼容版OpenAPI 快照 SHA-256：`4b606849eb334bfb19888319ac40ba955d8eae61dd3a7e2204ac52ea76e5e301`

候选规范监控v2 OpenAPI 快照 SHA-256：`57985edb074683be169ea674a8b4c503402fad7a6b55917b839dff566c181464`

候选生成TypeScript SHA-256：兼容版`bc2d5f7e0315490d47d98593843110ce5fab62e4f0c815df6ab1bddeacee8f4b`；规范版`622ead01cea642615080d4e0df75e3567498d2b807fb82fa60ef706d4e1a88a2`。

T17a25产物落地更新：`76031b3`逐字节写入上述四份候选产物，并仅登记投影前的新路径。双配置生成检查及35个唯一实际产物/历史契约检查通过（其中13项与T17a24重叠，不得累加为唯一数）。此前待补的生成/路径门禁已关闭。UI、联合场景、安装及语料/最终验收仍分别待完成；上述权限及能力边界不变。


## U-PBS-extraction — 仅当前契约的持续禁买提取（2026-11-15）

[PBS第6.1节](SPEC-plan-buy-suspension.zh-CN.md#61-pbs-t01冻结的工程契约)拥有已批准契约。显式配置 `ai.prompt_version: plan-extract-v13` 选择 `BuySuspensionPlanExtractionOutput` / `BuySuspensionPlanExtractionResult`，使用 `contract_version="plan-buy-suspension-extraction-v1"`，仅接收Schema10 / `condition-plan-v6`。既有 `POST /api/v1/plan-extractions` 和操作GET通过已配置服务及既有提取记录存储传递仅供审核的结果。不新增请求字段、提供方、第二次自动提取、页面或类型选择器。默认保持 `plan-extract-v12`；历史标签仍使用既有v12路由。既有v12提示词字节及Schema5–9封装准入保持不变。提示词／Schema／封装组合错误时拒绝，不丢字段转换。提取成功仅表示候选完成解析，不代表原文审核或启用通过。

可调用的当前续版入口位于 `ai/plan_update_extraction.py`：`extract_buy_suspension_plan_update(request_id=..., source=..., context=..., config=..., provider=...)`。它要求显式v13配置、一份 `PreparationSource`，以及通过 `context_from_review` 从服务端拥有的前序审核建立的确切 `BuySuspensionPlanUpdateContext`。入口使用 `monitor-loop-update-extract-v2` / `monitor-loop-update-extraction-v2` 执行一次有界提供方调用。既有 `materialize_extraction` 和来源变更审核归属以确定性方式保留完整定义、继承字段证据及普通续版起点。独立的仅当前审核／合并模型保持旧v1联合类型封闭。提供方输出不能解除禁买：提议修改保护或完整接替时，保留 `BUY_SUSPENSION_REPLACEMENT_REVIEW_REQUIRED`。T04负责原文哈希特定澄清／覆盖；T08负责确切已审核接替启用。本入口不使用公共冻结准备工作器。其提取、审核及合并候选调用 `to_preparation_candidate()` 时以 `BUY_SUSPENSION_FROZEN_UNSUPPORTED` 拒绝；历史合并同样拒绝Schema10。

提示词保留触发、持续禁止本计划全部BUY的后果、审核接替恢复及独立风险线／低吸区义务。原文未明确周期／谓词时保留 `buy_suspension.condition=null`；未明确核查起点时保留 `buy_suspension.effective_from=null`。原始03/04直接提取结果继续阻断，包括其他未解决义务。已批准澄清不能由模型编造或写入原文；T04必须绑定确切原文哈希和原始义务身份。瞬时条件、SELL分支、通用审核事实或说明文字不能证明持续义务已完整覆盖。工程样本单独标注，不构成原文正例，也不关闭F083/C05。T03仅实现提取，不代表持久运行状态、BUY约束、启用、生成前端契约或实际监控就绪已经完成。

离线验证入口为 `tests/unit/test_plan_buy_suspension_extraction.py`、`tests/unit/test_plan_buy_suspension_update_extraction.py`、`tests/integration/test_plan_buy_suspension_extraction_route.py` 和 `tests/integration/test_plan_buy_suspension_update_flow.py`。测试使用离线替身覆盖真实有界解析器及已配置HTTP传输、新旧精确准入、原文哈希和缺失值、隔离提取存储、继承证据、确定性派生及冻结拒绝。产物位于 `build/pbs/t03/`；Python异步循环测试需要已授权的localhost执行方式。不需要用户数据库、实际密钥、外部提供方调用或修改用户配置。真实提取调用保持 **0/48**。


## U-PBS-activation — 已审核续版与接替（2026-11-15）

PBS-T08 使用既有 `POST /api/v1/plan-review-supplements`、`POST /api/v1/plan-review-previews`、`POST /api/v1/plan-drafts`、`POST /api/v1/plan-review-confirmations` 和 `POST /api/v1/plan-activations`。有限完整的接替／退役行及 `strategy_effective_from = "<explicit +08:00 timestamp>"` 属于强制 BUY 关系。来源覆盖只证明提议；登记意图须匹配 source／content／span／start／retirement，未知尾句和其他强制义务继续阻断。原文改变后，不继承另一来源按内容登记的意图。

审核写入者在标的事务内解析实际启用前序、原始保护 owner 和真实保护状态，再以新审核身份生成 `BuySuspensionReplacementBinding`／`buy-suspension-replacement-v1`。来源证明不依赖尚未生成的凭据。启用在既有写事务内重核来源／审核、启用修订、owner 绑定、定义和状态修订／hash。批准本身不替换活动计划。复制编号、删除保护、选择 Schema5–9 或停用均不能解除继承权限。恢复来源 hash 必须同时不同于已解析 owner 与运行前序的来源。明确退役后的真正无关上下文及其他标的保持隔离。

明确承认的缺少状态以修订0和 `predecessor_state_hash=null` 表示；起点来自原定义，仅当真实日历证明 target 时才填写未核实截止点。已有状态使用真实正修订／hash。目标／generation 变化或停用后，旧 clear 结果不能证明当前覆盖。记录出现或绑定变化使批准失效。旧缺少／未核实／锁存历史不改写为 clear。新保护须完成自身有界补查；明确无保护退役不要求不存在的区间，但 `strategy_effective_from` 仍阻断提前 BUY。账务、已消耗批次、SELL 和独立风险保留各自规则。

`tests/integration/test_plan_buy_suspension_activation.py` 覆盖真实公共登记／预览／保存／审核／启用、多版本继承、停用／恢复、过期批准、新保护补查、退役、承认未核实／缺少状态、来源／缓存篡改、真实双写顺序及已完成交易幂等。证据位于 `build/pbs/t08/`。不新增接口、worker、provider、通用谱系平台或公共冻结支持。T09–T12 仍为独立任务；不关闭 raw03/04 义务、F083/C05 或实际监控就绪。真实 provider 调用保持 **0/48**；不操作用户数据库，不发送真实通知。

## U-PBS-enforcement — 当前 BUY 提交核验（2026-11-15）

PBS-T07 复用信号生命周期及 `simulate_inventory` 事务。保护授权缺少或拒绝时，`confirm_signal` 在条件求值前跳过 BUY；`check_execution` 将可执行数量设为零，已知锁存还使待执行 BUY 失效。SELL 和独立风险保留各自前提。已完成 `SIMULATED` 消耗、持仓、成本和批次历史不重置、不撤销。受保护计划缺少 `BUY_SUSPENSION` 记录表示未核实，不表示义务不存在。Schema10 即使没有保护字段，也要求运行实例拥有的授权；字段遗漏不能提供接替权限。

既有运行评估可选保留 `buy_suspension_owner_plan_version_id`、`buy_suspension_revision`、`buy_suspension_target`、`buy_suspension_blocker` 和 `buy_suspension_skipped_rules`。阻断值为 `BUY_SUSPENSION_UNVERIFIED` 或 `BUY_SUSPENSION_LATCHED`。owner 表示从实际启用历史解析的原始保护所有者；缺少记录时无修订，日历尚未证明的 target 保持 null。被跳过的 BUY 规则不编造条件证据或真假值。原生序列化省略缺省为 null 的字段，保留旧响应。这些事实供后续只读就绪投影使用，不能授权成交。保护授权结果及实际当前 target 与 T06 的捕获修订围栏共同参与运行缓存身份。

`ProductionMonitorPipeline.buy_suspension_current(work, plan, expected_revision=...)` 仅核验保护条件，读取实际 SQL／来源、当前时钟 target、generation、定义及审核身份。生产环境将它注入既有运行服务。Web 生命周期把计划服务绑定至当前 composition，每次调用都解析当前拥有的 runtime/pipeline。`POST /api/v1/simulated-trades` 将这个服务端回调传给 `simulate_inventory`；公共命令不增加权限字段。直接调用事务参与者时，受保护 BUY 同样需要该 predicate。在既有 cause／symbol 写事务内，BUY 同时比较当前 predicate 和评估捕获的保护修订，并在记账副作用旁再次核验。缓存 READY、过期请求和并发命令均不能绕过。幂等重放返回已提交收据，不再次成交。命令后的本地重评输入过期时，不返回新结果；不撤销已提交命令，也不把捕获修订替换成新许可。

T07 原先验证局部工程身份种子。T08 现已在实际继承 owner／废止及 `strategy_effective_from` 解析保护下，开放既有 Schema10 保存／审核／启用流程。运行元数据和当前 predicate 均使用原始保护 owner，同时独立核验当前启用版本／审核。T07 共用夹具现已使用真实启用事务及其事件／审计链。T09 负责就绪，T10 负责生成公共契约，T12 负责最终公共链／浏览器验收。Schema5–9／v12／冻结语义以及原始03/04／PMA证据保持不变；本变更不关闭 F083/C05。

离线证据位于 `build/pbs/t07/`：`test_plan_buy_suspension_enforcement.py` 以及集成文件 `test_plan_buy_suspension_runtime.py`、`test_plan_buy_suspension_authority_wiring.py`、`test_plan_buy_suspension_simulation.py`、`test_plan_buy_suspension_commit_races.py`、`test_plan_buy_suspension_risk_independence.py`。测试使用临时 SQLite、受控时钟及离线 SDK 响应，覆盖两笔批次、待执行信号、实际更正、缓存／target变化、双写事务顺序、直接 API／事务参与者、幂等、回滚及独立风险评估／通知／SELL。provider 调用保持 **0/48**；不操作用户数据库，不发送真实通知。

## U-PBS-current — 确切的公共当前契约集成（2026-11-15）

PBS-T10在PBS-D01–PBS-D06已有授权下记录具体当前API增量。两种契约保留全部既有路径及操作不变。既有能力及编辑器归属增加 `buySuspensionExecutionVersion=condition-plan-v6` 和可选的 `buySuspensionCandidateSchema`，并在 `supportedSchemaVersions` 中加入10。原普通编辑器及基础分派编号仍为Schema5。既有公共保存／读取／预览／审核／启用流程保留Schema10／`condition-plan-v6`规范JSON、全部保护条件／起点字段和完整计划／内容／原文／审核哈希。能够解析或审核候选不授予启用或BUY权限。

确切新增9个组件：`BuySuspensionCoverage`、`BuySuspensionDefinition`、`BuySuspensionDraftDefinition`、`BuySuspensionPriceBasis`、`BuySuspensionReplacementBinding`、`BuySuspensionReplacementIntent`、`BuySuspensionTrigger`、`DailyBuySuspensionState`、`ReadinessBuySuspension`。确切修改10个既有组件：`AxisReadiness`、`ConditionReadiness`、`DailyEditorSchemaView`、`DailyEvaluationApiView`、`DailyReviewPreview`、`DailySupplement`、`DailySupplementCommand`、`ExplicitPlanCapabilityView`、`ReadinessSnapshot`、`RuleReadiness`。其中前17项结构来自T09冻结交接，另外两个能力／编辑器结构补齐当前公共归属。

来源绑定补充字段保留原生命名；公共命令增加可选的 `sourceText` 和 `buySuspensionReplacementIntent`。原先至少一项补充的限制改为运行时要求存在补充或明确注册的接替意图。空输入仍拒绝，不能产生权限。既有运行元数据保留确切的五个保护所有权／修订／target／阻断／被跳过规则字段。就绪结果增加可选的 `snapshot.buySuspension`、逐规则 `BUY_SUSPENDED`，以及原因 `BUY_SUSPENSION_LATCHED`／`STRATEGY_START_NOT_REACHED`。原生状态／定义／接替证据保留原字段名及校验。无保护投影时省略该字段；保留六轴、76个owner、50个叶子、1MiB、监控健康区分及字面量 `authorityGranted=false`。就绪GET不获取数据、不求值、不修复、不写入。

既有手写AI客户端现已精确校验 `plan-extract-v13`／Schema10／`condition-plan-v6` 组合，包括可空的未解决保护输入及明确五分钟起点。客户端保留完整响应及规范草稿JSON，不强制转成旧类型。旧当前提示词仍限Schema5–9；错误组合、旧类型携带保护字段、混入reference-market输入或伪造人工／接替权限均拒绝。公共载体使用 `promptVersion` 和 `draftPlanJson`；`plan-buy-suspension-extraction-v1` 仍为服务端提取／存储封装，不是新增的公共响应字段。默认仍为 `plan-extract-v12`，不修改配置或凭据。当前update-v2继续独立于旧update-v1和公共冻结准备。

精确PBS测试投影验证全部9个新增及10个修改组件的完整字面结构，仅移除逐项列明的增量，恢复旧补充最小数量及能力默认值，再还原四个固定的PBS之前MRD OpenAPI／TypeScript哈希。随后执行未改变的历史MRD／H04／PMA／MLP3链。未知组件、字段、路径、嵌套约束及布尔／数值替换仍可检测，不替换任何历史指纹。每个profile的两个生成文件均与既有生成器一致，并在TypeScript正负编译中保留原生命名、固定版本及false权限字面量。这是在已有授权下的回归证据，不是新增用户签署或策略批准。

Schema10公共冻结导出／准备／回放继续通过原生 `BUY_SUSPENSION_FROZEN_UNSUPPORTED` 或既有封闭DTO校验拒绝。真实已审核工作台读取器及直接冻结运行器分别在创建兼容冻结选择或打开数据集之前拒绝。旧格式manifest、engine、当前selection校验、载荷及哈希保持原样。不降版转换、不扩大冻结联合类型、不新增provider或worker。

可复现证据位于 `build/pbs/t10/`，包括原始失败、隔离临时数据库、确切JSON／哈希往返、真实服务端生成的前端夹具、历史投影、两种生成契约及前端AI／类型检查。T11工作台准入／展示与T12最终浏览器／联合验收保持独立。原始03/04义务、F083/C05及其余PMA门禁仍未完成。provider调用保持 **0/48**；T10不访问用户数据库、不实际获取／发送、不修改配置、不提交或推送。

OpenAPI 快照 SHA-256：`60e1d73b53f5adde383e8a2e17800f6e32fd8da60c4384af75136550d300daed`

安装式监控v2 OpenAPI快照 SHA-256：`ddbeb849f1dcbb1af507818ea0b863ecc62ca991848d6497ac39df5e0170c41d`

生成TypeScript SHA-256：兼容版 `fff0e93d9ab25b8964143b2ab01fc4dd0a6b99b110a559fabaddedf6f6de55d1`；安装式 `435fd1e0f297c0bfe997fb0baabc0e492bf1cbd8a79bfc904d70d56143a55376`。

## 最小闭环

AI 判断经确定性规则把关后作为覆盖依据；价格和数量只能来自所引原文；用户一键批准是启用的唯一授权。

### 提取与原文覆盖

一个 `plan-extract-v14` 提取任务生成候选计划和逐句映射。`ai.accept_ai_clause_treatments` 为 true 时，Web 按 `source-coverage-rules-v2` 保存草稿。默认值为 false，采用 `source-coverage-rules-v1`。存量证据按各自记录的 `rules_version` 重算，打开开关后读取的 v1 记录也沿用 v1。v12 和 v13 的提示词逐字节保留。v14 相对 v12 更改两处指令文字，并在内嵌来源枚举中增加 `AI_PROPOSED`。

在 v2 下，`CONTEXT` 子句的角色为 `HISTORICAL`、`ACCOUNT` 或 `COMMENTARY`，有具体理由，无绑定路径和操作指令时，可标为 `AI_ACCEPTED_CONTEXT`。对仅因服务端未识别原句表述而尚未解决的已匹配政策绑定，其价格与股数均得到所引原句的字面支持时，可标为 `AI_ACCEPTED_BINDING`。冲突、原文关系不匹配、超出上限仍会阻断。

对于模糊技术条件，`AI_PROPOSED` 将拟议量化值绑定到确切原句。其范围限于 `DAILY_VOLUME_RATIO`、`DAILY_CANDLE_RATIO`、`DAILY_CLOSE_SEQUENCE`、`MINUTE_VOLUME_TO_MEAN_GTE` 和 `DAILY_INDICATOR_COMPARE` 的非价格、非股数叶子字段，包含条件自身的 `type` 叶子。所引子句 ID 列表须非空，且每个 ID 均须存在。价格字段（含 `unit == "FEN"` 的 `.reference.value`）和股数必须有字面依据。符合条件的政策子句在 v2 下可标为 `AI_PROPOSED_QUANTIFICATION`。此类绑定在 v1 下以 `AI_PROPOSED_REQUIRES_V2` 阻断。`SOURCE_INTERPRETATION` 继续执行独立推导与解释匹配检查。模型输出不得声明 `HUMAN_SUPPLEMENT` 或 `HUMAN_SCOPE_SELECTION` 来源。

### 批准与成交登记

已保存的 v2 摘要展示获采纳的背景、`AI_PROPOSED` 参数的数值和理由，以及剩余阻断。批准须具备绑定当前已保存版本的完整有效证据。首次点击**批准并启用**后先发送 `POST /api/v1/plan-review-confirmations`，确认成功后再发送 `POST /api/v1/plan-activations`。若确认成功后启用失败，重试时可复用该版本仍有效的确认。覆盖评估本身不授予执行权限。运行时对已启用的计划求值并发出提醒，用户在交易软件中手动成交。

`POST /api/v1/simulated-trades` 按绑定的触发原因版本和持仓版本登记成交。可选 `actualPriceFen` 为正整数分。填写时允许的含边界区间为 `0.7 * quote.price_fen <= actual_price_fen <= 1.3 * quote.price_fen`。超出区间以 `DAILY_SIMULATION_ACTUAL_PRICE_IMPLAUSIBLE` 拒绝。省略时使用当前行情价，并保留历史请求哈希。实际填写的价格参与请求哈希。同一幂等键、相同请求重放时返回原回执。

**M01 · 2026-12-13 整笔登记规则。** 新登记须使用本次信号的全部授权数量。提示买入 500 股只能登记 500 股，后续分次建仓需要独立满足条件的信号。普通与联动交易取当前为正的 `executableQty`，包含已批准的数量调整。风险退出取本次授权的 `coreQty + tacticalQty`，保留不可卖部分的后续义务。继续校验 T+1、CORE 保护、整手、上限、来源绑定和交易时段。

提醒、已读和过期不改变持仓。用户明确确认后才登记交易软件中的成交。核验准确的交易原因和持仓修订，数量不符时拒绝且不写入。持仓变更、回执及普通信号的 `state="SIMULATED"`、`simulated_qty = quantity`、`executable_qty = 0` 在同一事务中提交。保留历史部分成交回执，同键同请求仍返回原回执，不恢复余量或信号。同键异体拒绝。

### M07–M08 持仓核对

`GET /api/v1/trade-reconciliations/{plan_version_id}` 列出当前普通信号及阻断原因。`POST /api/v1/trade-reconciliations` 要求提交 `planVersionId`、`causeId`、`expectedCauseRevision`、`expectedInventoryRevision`、整笔 `quantity`、`reason` 和 `action`。以下两种写入均支持幂等重试，在 SQLite 写事务内重新核验权限。

- `REGISTER` 要求提交 `Asia/Shanghai` 时区的 `executedAt` 和 `actualPriceFen`。核验成交当时或之前最近一次留存评估、当前版本、审核、未变化的持仓、原 READY 股数、执行窗口、报价和含边界的 30% 价格限制。T+1 按实际交易日计算，单独记录登记时间。不产生新的交易权限。
- `REVERSE` 要求准确的 `simulationId`。以新的持仓修订号恢复原始批次，使原信号失效。保留原回执，在 `WHOLE_TRADE` 中留存冲正时间和原因。无法恢复的策略状态、独立资金账本、证据缺失、后续信号依赖或后续成交均阻止自动冲正。本流程不处理风险退出和计划外交易。

`GET /api/v1/inventory-reviews/{plan_version_id}` 返回核对状态。`POST /api/v1/inventory-reviews` 要求 `planVersionId`、`expectedRevision`、`expectedInventoryRevision`、`paused` 和 `reason`。用户标记账实不符后，按证券以 `INVENTORY_REVIEW_PENDING` 暂停普通可操作提醒、投递和成交确认，保留观察与风险保护。核对持仓后明确恢复。拒绝写入不会改变持仓或自动切换暂停状态。

### M11–M13 观察与通知范围

仅 `alert_rules` 支持 `MINUTE_PRICE_THRESHOLD`，要求 `timeframe_minutes=1`、`field=CLOSE|HIGH|LOW`、`operator=GTE|LTE`、明确的 `price_fen` 和相同周期的 `COMPLETED_BAR_CLOSE`。按版本、规则和交易日首次满足条件的已核实分钟提醒。5 分钟内投递时重新核验原始分钟记录和有效绑定。`delay_seconds` 为 `received_at` 减 `bar_end`。分钟缺失不触发。`REMINDER` 不授予交易权限。5 分钟和日线保持原周期。明确逐笔需求需要独立行情证据。

可选桌面通知按标签页默认关闭，点击只进入提醒中心。换版预览对比规则、持仓与风险义务，仍需明确批准和启用。

### 范围排除项

计划外交易登记、Schema10 停止买入、PMA 语料验收、原始 03 紧凑 v3、长篇原文输出截断均需另行决策。真实 AI、行情和 Webhook 的验收属于 Task 7，需单独授权。[最小闭环操作手册](../../operations/minimal-closed-loop.zh-CN.md)

OpenAPI 快照 SHA-256：`f14c421052c0c0fc1531987eb5917ce5662812f30abc5a3c66cc3e4001ce0916`

安装式监控 v2 OpenAPI 快照 SHA-256：`d94df2d42d41c315c75570e4bebebcee2091bd00ca6f33e68aabf6d3d1496789`

生成 TypeScript SHA-256 为兼容版 `957c0482ac4f0df36a0dd37eb53b582d9f706e25ed62ef26ac5799c98da7e43c`，安装式 `a051aa5f589e69ef64ecee9c53b9cc01c3d8afb0e98f71e44c47b254f4619c0c`。

### 按实际入场路径止损的普通技术风险

Schema 5–9 可声明一个具名普通分支，填写 `evidence_mode=ONE_OFFICIAL_CLOSE` 和 `route_stop`。`entry_rule_id` 引用仅触发一次的首笔日线机动仓 BUY。`lines_fen[0]`、`lines_fen[1]` 按原文顶层 `ANY` 两个子条件的顺序填写。确认证据须能辨别一条成立、一条不成立；已同步的 BUY 成交记录及仍持有的机动仓批次将证据绑定至计划版本。未成交信号、期初持仓或路径不明的入场均不能选线。

正式收盘严格低于对应止损线一次即确认，只能在下一交易所开市日执行。保留 CORE 目标，整笔机动仓退出继续受可卖量及现有成交门禁约束。可选的 `either_after_rule_id` 指向显式 `AFTER_RULE_COMPLETED` 后继。两笔截至该收盘均已成交且仍持有时，跌破任一线即可退出。退出窗口过期后，系统保留待处理记录。省略 `route_stop` 的普通风险沿用原有双收盘、停牌和执行规则。

A 段显式声明路径策略时，v14 提取提示词才提供该结构。每条路径价格与前后规则引用均须有原文精确绑定。v12、v13 和默认 v14 提示词沿用原有契约。

OpenAPI 快照 SHA-256：`d088173d3122f65209beefd2fcdc807148443dccaa3248f72da3bea88676f876`

安装式监控 v2 OpenAPI 快照 SHA-256：`a1e35b37256b5aee8486731d2ffa3147c83121a5784f83e2d527a24fd70f3371`

生成 TypeScript SHA-256 为兼容版 `a8aae22134985ae5f69d68f84a8d5fe0f94b96154c404c4d70184935a0e47c1e`，安装式 `9d4d834a84c766661f467a845bbeb537556aad236e900adc90b6cb48dc773e8e`。

### 首笔买入的双路径日线确认

Schema 5–9 可为首笔机动仓 BUY 选择 `ONCE_PER_RULE` 和 `OFFICIAL_DAILY_CLOSE`，按原文顺序使用顶层 `ANY`。两个子条件为 `DAILY_PULLBACK_ROUTE` 和 `DAILY_BREAKOUT_RETEST_ROUTE`。A 段显式声明它们时，v14 提供相应契约。子条件字段须逐项绑定准确原文。缺失声明、背景段声明或 AI 建议均不能提供路径参数。

- 回踩须触及包含边界的最低价上限，并收在下限或其上。当日全天量不得超过指定日期核实全天量的规定比例。同一根日 K 线须满足任一确认项：下影线占正振幅的比例达到阈值；收盘严格高于开盘和前一交易所开市日的正式收盘；最低价严格跌破下限且收盘收回至下限或其上。从观察起点开始，任何正式收盘低于下限均使该路径失效。
- 首个正式收盘严格高于突破价，且全天量达到此前指定交易日均量的规定倍数，为突破日。从下一交易所开市日至核准窗口最后一日，回踩须触及包含边界的最低价上限，收在下限或其上，全天量不超过该突破日全天量的规定比例。随后须在同一窗口正式收盘严格高于前一交易所开市日的最高价，并达到再转强收盘下限。突破后收盘低于支撑下限，或窗口到期时，本计划版本的该路径失效。之后的突破不重开窗口。
- 已核实的停牌占用窗口交易日。缺失的正式日 K 线不能提供比较值或量能基准。路径确认只使用评估截止时已核实的正式日线，执行仍仅限下一交易日。旧计划的条件沿用原有评估规则。

OpenAPI 快照 SHA-256：`2cb973d79117b8d969048fb262ab15cd4d75df11d0fcde55cc3f43b99ab49a2d`

安装式监控 v2 OpenAPI 快照 SHA-256：`d86b83e91b04cdeedacd720b7a5bce6a46389222cde7c289f44a045be328394c`

生成 TypeScript SHA-256 为兼容版 `fe47ebd9e706b3be7fac071089cfade91eafe9d2cd608493c7e2fbc3ea3803fe`，安装式 `c61ed5d50ac5403da7984c2b4fd53deb428910e97b42446564c4c34870e20257`。

### A1 执行日正式开盘价

A 段显式声明 `ordinary_rules[0].execution_open_max_fen` 时，为具有两条 A1 路径、按日线确认且仅触发一次的首笔机动仓 BUY 增加含等号的开盘价上限。数值为正整数分。A1 仍在正式收盘时确认，只能在分配的下一交易日执行。

执行日评估截止时须取得同一证券、同一交易日的已核实正式开盘价。以未复权的整数分比较。严格高于上限时禁止执行，等于或低于上限通过此项检查。缺少或未核实开盘凭证时仍不可买入。当前报价、聚合 K 线或手填成交价均不能提供正式开盘价。就绪、提醒和成交权限使用同一门禁，且仍须通过交易日、可交易性、数量和风控检查。

v14 来源审核将该上限逐值绑定到 A 段声明。未填写该字段的计划沿用原有执行规则。

开盘价门禁 OpenAPI 快照 SHA-256：`65046c3816b6195de44b42da54411b5bdef8810ecda7024b4a74ea1a706a509b`

安装式监控 v2 OpenAPI 快照 SHA-256：`5f8f8b8945ef30a14b63ec9c79980052a3da93bf4ea6b9954ef87af7a8ce217e`

生成 TypeScript SHA-256 为兼容版 `fb3aaee9fe1b197729b41968fc202f641d021a6d37e365373a81d77e14c59716`，安装式 `e49a5f8fc3c0e1c5c2bfb7c3e129e2942c766032d720fec37062511cb8ebc723`。

### 买入确认日指数条件

固定股数的 Schema 5 机动仓 BUY 可选用 `confirmation_index_gate`，须在正式日线收盘确认并在下一个交易日执行。A 段原文声明匹配的 Tushare 指数代码及 `EXCLUDE_WEAK_BROKEN` 模式。确认日指数状态为 `NORMAL_TRANSITION` 时通过此项门禁。处于 `WEAK`、`BROKEN`、`UNKNOWN`，或正式指数行情缺失、未核实时，不予确认。

可选的 `max_lag_bps` 增加五个交易日的涨幅比较。个股和指数均使用确认日和往前第 5 个交易日的已核实收盘价，个股使用一致的前复权口径。指数涨幅减个股涨幅不得超过声明的基点数。粤桂 A1 使用 `399001.SZ` 的指数状态，A2 还要求个股落后不超过 300 个基点，等于阈值通过。

门禁在确认日核验，并随已接受的买入信号冻结证据。下一交易日执行使用冻结证据，并继续检查原有的交易条件、数量、风控及开盘价。后续指数状态不替代该证据，计划股数不随指数调整。未选择该门禁的计划沿用原规则，包括既有联动数量与例外策略。

OpenAPI 快照 SHA-256：`4691c5ae243389fb1121c4dbe9085efc52a90598e332349b13605273dff4fd28`

安装式监控 v2 OpenAPI 快照 SHA-256：`9d37b83ccd81321dfe85fbd35c27a73fbaf7c1ada908ee186cab4b3ab04b72ca`

生成 TypeScript SHA-256 为兼容版 `6026d6a4b7437b01891c617792699c2771a2934ca388638e28e57dc1d942c64e`，安装式 `a2c54db9b2570aec96ef0e64f2f5749aec84f3cf71ebdeb4b9d769f7e64ef247`。

OpenAPI 快照 SHA-256：`a65e6c448d6d80aeb90be1b453fec62a38b93f130c6f5242fe46bbad8dffc58f`

安装式监控 v2 OpenAPI 快照 SHA-256：`c1029559ef6c6d040e08f210a7a6d84ebb95e17e5c2914147c8a6d9a4688ea24`

生成 TypeScript SHA-256 为兼容版 `6ae9ba14d487972a0a820cbcd07dcb215b902b8af75a01a2bc376fc52e73cf9f`，安装式 `3cc9340a88443f7aea1e6d4112a8c85c77ab15493d75661827269a22b1e9207e`。

开盘价门禁 OpenAPI 快照 SHA-256：`dafbeb25bc16a3ac60b8a76b4c7b2b963af78159721acfbf057af1c0d40993b0`

安装式监控 v2 OpenAPI 快照 SHA-256：`0f614bdb222e3886bdc81d29c6d5ae6e0901059a0bb7df717500bd349779331b`

开盘价门禁生成 TypeScript SHA-256 为兼容版 `9c090d70173ebcd60a31146683b98fe318bd06245ce5fcd0d420fa5c94174025`，安装式 `7865dfa80547c7702bd41b7313c72dc5d782f3a7308a9f351d7eaaa32d9940cc`。

确认日指数条件 OpenAPI 快照 SHA-256：`e65d106eeb46e7f205ea1546a471af6323f7b9b513e6fd8b9c5dbe9500b7d1d1`

安装式监控 v2 OpenAPI 快照 SHA-256：`65ea0c1a4f25af5ac8999d4a81e79525516bc6d4e1ce198cce4f2b1d0a383a44`

生成 TypeScript SHA-256 为兼容版 `cd134444f476712b7176b81c46bdaf85876400d321b9262ce906946fb6267c13`，安装式 `44f677d0c40331110ff6affa8d724103dfd6e88afff1dbe5fc3ac7d49249ce78`。

### A1 首仓路径及风控退出后的买入锁

原生固定股数的 Schema 5 计划可选择 `buy_lifecycle`，在 A 段声明 `entry_rule_id = "A1"`、`entry_paths = "RESTORE_OTHER_ON_EXPIRY"` 及 `after_risk_exit = "LOCK_PLAN_VERSION"`。A1 须有两条正式日线收盘确认路径，在下一个交易日执行，并配置按实际成交路径选择的止损。v14 来源审核将这三个字段逐值绑定到原文声明。未选择该策略的计划沿用既有信号和风控规则。

一条 A1 路径发出有效信号后，在其执行窗口内占用首仓机会。容量或开盘价门禁不会提前恢复另一条路径。信号到期且同步成交量为 0 时，只有另一条路径可以在到期执行日正式收盘或以后，按自身条件确认。暂停期间更早的收盘不计，已过期路径在本版本也没有再次触发的机会。同步任意正数成交量即作废另一条路径。依赖 A1 的 A2 仍要求 A1 完成已批准的股数。

风控退出成交完成后，同一事务随卖出记录买入锁。该锁阻止已启用版本中的新 BUY 确认、待发 BUY 提醒和 BUY 成交同步，包括此前一直未触发的 A2。重新评估和服务重启保留该锁。启用新版后，信号和买入锁按新版本独立记录，仍沿用原有持仓、风控、数量及审核检查。

### A2 的 MA20 按交易所日历取值

启用 `buy_lifecycle` 后，依赖 A1 足量成交且以正式收盘确认的 BUY 按交易所日历定位 MA20 比较日期。粤桂三日条件分别在确认日及紧邻的前两个交易日比较当日收盘和当日 MA20。斜率条件比较确认日 MA20 与往前恰好第 5 个交易日的 MA20。所需日期停牌或没有已核验的正式个股日线时，不予确认。确认日本身也须有正式日线，缺少最新收盘时不会使用旧收盘发出信号。

MA20 仍使用 `daily-ta-v2` 公式。指数门禁继续独立核验各自的证据。信号确认和两条回放的取证使用同一组选取日期。未启用 `buy_lifecycle` 的计划仍按原有日线根数取值。

买入生命周期 OpenAPI 快照 SHA-256：`be56ad658897b4a3aed267844dfb3d48029abd07b332aa5486300f4d157f18e0`

安装式监控 v2 OpenAPI 快照 SHA-256：`de2399c76015dae0916af0923f08ea21f12d63d2ed3b8e664d9773fa74c9c273`

买入生命周期生成 TypeScript SHA-256 为兼容版 `6dc60494762f1d886ecef384ace265fea9142f2c50e1147f7af2dc668b09e966`，安装式 `0f1476d901e949d9dac2b357f6fceba3036cbf312fd7b9628dc72db6463da2eb`。

### 当前提取输入预算

应用、供应商和 API 配置命令的默认上限为 100,000 个 Unicode 字符，适用于完整生成的提取提示词。
调用供应商之前仍会检查此上限。粤桂 v14 回归在默认上限下保留 20% 余量。冻结的 X05 历史配置
继续采用自身的 50,000 字符上限及精确响应投影。

输入预算 OpenAPI 快照 SHA-256：`abb40e332abf21d6886d971af2322f93eeee76209139a75684dbef33ba915fb6`

安装式监控 v2 OpenAPI 快照 SHA-256：`2396dfc98abecc2985649663ce31c1ed99a1f8a2bd101ac6120bdb87e7222d1f`

输入预算生成 TypeScript SHA-256 为兼容版 `6dc60494762f1d886ecef384ace265fea9142f2c50e1147f7af2dc668b09e966`，安装式 `0f1476d901e949d9dac2b357f6fceba3036cbf312fd7b9628dc72db6463da2eb`。

### MTS 契约快照 · 2026-12-13

OpenAPI 快照 SHA-256：`3dd66a74901d29d3d8415b5eaa95b42002306e28e3047c80ba02bce50cc01771`

安装式监控 v2 OpenAPI 快照 SHA-256：`6bb4225b3730bb43c0eac9f7c31485be557cde0f411da69913c38e91e4559fe8`

生成 TypeScript SHA-256 为兼容版 `12b44f24bf7d84a1ef3bed67c18fabe6795c40e30ad9c22462bd01ab45d4b6a1`，安装式 `d9edc32cbfe65e7fdb8391177fab6aef9d2b11b33de33a91b63fd0dcbb73eebe`。

### M10 · 计划起始日与严重风险执行窗口 · 2026-12-14

`FROM_TRADING_DAY` 表示计划自 `trading_day` 当日（含）起持续有效，仍需明确审核并启用。`TRADING_DAY` 沿用仅当日有效的含义。

原文明示仅下一交易日可执行时，`SEVERE_TECHNICAL` 分支可将 `execution_window` 设为 `NEXT_EXCHANGE_SESSION_ONLY`。省略此字段或设为 `null` 时沿用原有行为。该窗口仅限制单次确认的有效期，计划期限和 `holding_scope` 指定的持仓批次保持不变。

正式收盘确认后，依据交易所日历确定下一交易日。若未执行，已确认的操作权限在该交易日收盘时到期，持仓不变。后续收盘再次满足条件时可产生新的确认。窗口随 `DailyRiskState.execution_window` 持久化，并通过 `DailyRiskApiView.executionWindow` 展示。仅移除新增的计划生效选项和上述风险可选字段，必须能逐字节还原 2026-12-13 的两套 MTS 契约。

OpenAPI 快照 SHA-256：`893c50002e7ca821f6374a59cf26e256c44cd08390cc6e7d5d45746f4a7b00b0`

安装式监控 v2 OpenAPI 快照 SHA-256：`b85f0eebae53fd1420701780bb0c58596e3be72f00a9c33bf39c03e3677111a1`

生成 TypeScript SHA-256 为兼容版 `23a4936180acd5c33a2a5df1caa64dab4970f484eb58682cef5c64d2dfd0bc59`，安装式 `e989d80860c21cfa2ddab84605a8e3bb8d812f1121bbdc436faaec9d2e7f588a`。

### P0-1 · 为已保存的草稿准备交易所日历 · 2026-12-14

用户主动点击准备日历时，调用 `POST /api/v1/plan-calendar-preparations`，必须携带 `Idempotency-Key`。`PlanCalendarCommand` 仅接受已保存且处于 `DRAFT` 状态的版本对应的 `planVersionId` 和 `contentHash`。服务端从草稿确定标的和交易所，以当前登记日期为 `asOf`。准备日历不会批准或启用计划，也不会改变持仓。

优先复用已核验的本地日历（`CACHE`）。只有本地覆盖不足时，本次请求才可获取交易所日历（`PROVIDER`）。补录缺失日期前重新核对草稿和日期。草稿或日期不匹配时返回 `PLAN_CALENDAR_STALE`，日历记录冲突时返回 `PLAN_CALENDAR_CONFLICT`，无法核验交易日时返回 `PLAN_CALENDAR_UNAVAILABLE`。登记持仓缺少必要日历时返回 `TRADING_CALENDAR_MISSING`。

成功时，`PlanCalendarReceipt` 返回 `planVersionId`、`symbol`、`exchange`、`asOf`、`previousOpen`、`firstOpen`、`nextOpen` 和 `source`。三个连续交易日满足 `previousOpen < asOf ≤ firstOpen < nextOpen`。仅移除此接口和两个新增类型，必须能逐字节还原 M10 的两套 OpenAPI 和 TypeScript 快照。

OpenAPI 快照 SHA-256：`661aa765207a8a9efd25d6b8d3ab99ec00c4372e10c976a992a306a0d60edc29`

安装式监控 v2 OpenAPI 快照 SHA-256：`f28cc176ae44d790abe9af551e8088672c80978550fba4dddf46c4a7bb5159f7`

生成 TypeScript SHA-256 为兼容版 `bdee9198aa7589086eec5c17b37308d3e13715935631d5e668d1805407ebd6a4`，安装式 `f2a02b13ede9d01540765735f64c5dbab130707da86012307998a4adcc52b6d6`。

### M10 · 工作台区分已保存版本

`GET /api/v1/plan-versions` 的 `PlanVersionSummary` 增加可选的 `activation`，取自已校验的计划。工作台分别展示 `createdAt` 对应的上海创建时间和计划有效期。`FROM_TRADING_DAY` 和 `TRADING_DAY` 分别以 `trading_day` 表示含当日的起始日期和单日有效日期。`DATE_RANGE` 显示 `start_date` 至 `end_date`。`MANUAL` 显示人工启用。缺失日期显示未提供。有效期不授予审核权限，也不改变启用状态。

每行仍按不可变的版本 ID 打开。无需逐项发起详情请求或返回计划原文。仅移除此属性必须能还原此前两套 API 和 TypeScript 快照。详情响应保持不变。

OpenAPI 快照 SHA-256：`cec49b90cfd87f8c1df3e334b8c3be0236d2b37a0726417e3ecc03acdc0b1cdd`

安装式监控 v2 OpenAPI 快照 SHA-256：`aa1b84cbbcb89df030c1490c633dfceef0027fefb47eecdea66c34ad3b48a20b`

生成 TypeScript SHA-256 为兼容版 `86b3d01b8787f4d7f226548b3a1183266e66ce34857690f6a8836a7a95371370`，安装式 `ece0e5deebe95599ca9801051019113082212cb3f0a18d0577b69adbcd8e80ba`。

### M10-D · 正式收盘展示与个股历史

安装式 v2 总览和个股详情可在 `ConditionPlanEntryView` 和 `UnavailablePlanEntryView` 上展示 `closeOverview`。移除该可选字段以及 `CloseOverviewView`、`OfficialCloseView`、`CloseScheduleView` 三个模型，即可复现上一组 v2 指纹。兼容版保持不变。个股历史事件改为独立于 WebSocket 回放读取后，两版 API 的结构均保持不变。

安装式监控 v2 OpenAPI 快照 SHA-256：`136dbe4c0f780a58fe4c19b38aeaec159d6f9fe15df3110c8bc77f678340fca1`

安装式监控 v2 生成 TypeScript SHA-256：`3f420b2fe8a192e396e57f26f59153109291bebe8d4e298588a25b7e8804fce1`

### M1-06 · 本地研究证据快照

`research.enabled` 默认关闭。`POST /api/v1/research/snapshots` 沿用同源、`Idempotency-Key` 和请求关联约束。请求含 `symbol`、默认关闭的 `allowFetch` 和可选的 `supplement`（`research-supplement-v1`）。只有显式 `allowFetch=true` 且缺少可用本地序列时，才经当前运行代次的受控入口准备日线。省略 `news` 表示未配置，`news=[]` 表示无匹配。

提交返回 202、`jobId`、`status` 和 `Location`。同键同请求重放原回执，冲突返回 409。禁止导入返回 403，字段错误返回 422，研究服务不可用返回 503。`GET /api/v1/research/jobs/{jobId}` 返回 `status`、`stage`、`resultId`、`errorCode` 和 `warnings`。取数派发后意外中断的任务恢复为 `UNKNOWN`，不自动重发。

`GET /api/v1/research/snapshots/{snapshotId}` 校验摘要后返回不可变的 `research-snapshot-v1`，包括 `snapshotHash`、`sourceRevision`、`seriesHash`、`basisId`、`asOf`、`retrievedAt`、证据、质量、价位依据与缺口。两个 GET 仅读本地，未知 ID 返回 404。以上接口不派发模型、不改变计划或持仓。两版契约新增相同的 3 条路径和 8 个模式，移除本次增量可复现前版四份摘要。

- 兼容监控 v1 OpenAPI 快照 SHA-256：`1184aacc25c5c8c5b1ed9a673a1ec84f8d6db390196399e3edf61e358f85caf4`
- 兼容监控 v1 生成 TypeScript SHA-256：`5b609ff4ad25ed796ec35db4a4f988c1b6c96b1d62fda8dc08e009ffdb5e9a16`
- 安装式监控 v2 OpenAPI 快照 SHA-256：`a6e7ce5d5457b52c027257a452832d15e823b4434616b00f8486738c547b54e7`
- 安装式监控 v2 生成 TypeScript SHA-256：`49139d1328086511f0c5a7c2f15818a99a7d78d76419bd731c4c338e66587c0f`

### M1C-02 · 本地增强行情图表

`GET /api/v1/charts/capabilities` 只返回当前应用的 `enhancedEnabled` 和 `canPrepare`。`charts.enhanced_enabled` 默认关闭。只有增强图表与研究服务均启用才可显示准备入口。查询失败时使用原分钟图，`GET /api/v1/symbols/{symbol}/bars` 契约不变。

`GET /api/v1/symbols/{symbol}/chart-series` 接受沪深证券代码、`interval`、含两端的上海时间 `startAt` 和 `endAt`，仅 `DAILY` 可指定同股 `snapshotId`。关闭图表返回 503，快照不存在或错股返回 404，查询错误返回 422。返回 `symbol`、`interval`、`asOf`、`basisId`、`formulaVersion`、`seriesHash`、`items` 和 `gaps`。逐行按 `time` 升序返回十进制字符串 `openYuan`、`highYuan`、`lowYuan`、`closeYuan`，整数 `volumeShares` 与 `indicators`。预热缺值为 `null`，缺口按 `time`、`code` 解释。

日线复用前复权 `daily-ta-v2` 全序列。`FIVE_MINUTES` 从固定起点按 `ta-v1` 过滤并预热，再裁剪视窗。`ONE_MINUTE` 只读窗口内原始记录，指标为空。五分钟含预热或一分钟窗口内超过 10000 根，返回 422，`error.details[0].code` 为 `CHART_WINDOW_TOO_LARGE`。两个读取接口均不补数或触发业务操作。用户确认后才通过 M1 提交准备。

- 兼容监控 v1 OpenAPI 快照 SHA-256：`b998a732b62dc88f202799a142a82d319fc3300316144089b3930e7f27ce6831`
- 兼容监控 v1 生成 TypeScript SHA-256：`e04a4ffb50fe17a6aa8cb30d4b7c585d2ba3aac072526cf15a5de3269b8f1aeb`
- 安装式监控 v2 OpenAPI 快照 SHA-256：`b6761043f1582ab1be92fb6e265df71475178c783d387ebce921350ca1f6e9f4`
- 安装式监控 v2 生成 TypeScript SHA-256：`1033bf9a01a03429725629811f1d3f125cd8de9b6cfd85d3b3078610ec8a994c`

### M2-04 · 只读个股投研报告

`GET /api/v1/research/capabilities` 只读本机配置，按 `operation`、`providerId` 提供 `model`、`modelBindingHash`、`available`、`maxInputChars`、`canImport` 和 `reasonCodes`。`RESEARCH_REPORT`、`PLAN_PROPOSAL`、`EXTRACT_PLAN` 分别绑定。`GET /api/v1/ai-runtime` 与原提取契约不变。本阶段只提供报告生成，不提供建议生成或带入命令。

`POST /api/v1/research/report-previews` 接受 `snapshotId`、`snapshotHash`、`providerId` 和 `modelBindingHash`，返回 200、`previewId`、`previewHash`、完整 `requestBody` 和 `omissions`，不发模型请求。用户确认后，`POST /api/v1/research/reports` 按 `previewId`、`previewHash`、`providerId` 和 `modelBindingHash` 返回 202 及 `jobId`。两个写接口要求 `Idempotency-Key`。同键同请求重放回执，冲突或过期返回 409，非法输入返回 422。关闭研究时写入返回 503。

`GET /api/v1/research/jobs/{jobId}` 增加阶段 `MODEL` 和状态 `RECONFIRM_REQUIRED`。发送前重验冻结输入，发送后结果不明标记 `UNKNOWN`，禁止自动重发。完成后 `resultId` 指向 `reportId`。`GET /api/v1/research/reports` 按 `symbol`、`limit`（默认 20，范围 1–100）及可选 `cursor` 翻页，返回 `items` 和 `nextCursor`。`GET /api/v1/research/reports/{reportId}` 返回 `reportHash`、原始和核验后的倾向、风险、引用及冻结快照。停用研究或图表后仍可读取历史报告。

- 兼容监控 v1 OpenAPI 快照 SHA-256：`522c007d352b1ae7bf6ba57233c1bafcdd78bbeb62bfd48573ea920e898959e6`
- 兼容监控 v1 生成 TypeScript SHA-256：`653bfc70b4c715f2b0321eeff9f2dd9cb4594ad118d9a580ab339e548c5f2ae7`
- 安装式监控 v2 OpenAPI 快照 SHA-256：`9163dafa243c6fdb32a8dcb8235145346af99527acde8e1fb55a7a0e84fa4094`
- 安装式监控 v2 生成 TypeScript SHA-256：`2c449d66e278cfc68d8753c9114e7c118278aa7bb0e8de0417eb82371d64b3f9`

### M2N-09 · 外部通知目标与投递记录

`GET /api/v1/notification-targets` 返回 `externalEnabled`、可解析的 `destinations` 和已保存的 `items`。`POST /api/v1/notification-targets` 与 `PUT /api/v1/notification-targets/{targetId}` 仅接受本机配置中的 `alias`、`channel`、`destinationId`、`destinationRevision` 及 `enabled`、`categories`、`symbols`。空标的数组表示全部。类别为 `TRADE`、`RISK`、`REMINDER`。保存不发送。凭据删除后仍可停用。

`POST /api/v1/notification-targets/{targetId}/test` 只对一个已启用目标发送合成消息。`GET /api/v1/notification-deliveries?eventId={eventId}` 按事件返回目标修订、脱敏结果与尝试历史。`POST /api/v1/notification-deliveries/{deliveryId}/retry` 只允许原目标的 `FAILED` 或 `UNKNOWN` 任务经当前准入后重新入队一次。每次发送前仍需实时准入。测试与人工重试均要求 `confirmed=true`、`destinationId` 和 `destinationRevision`，不会确认提醒或交易。

所有写入要求 `Idempotency-Key`。已有对象需 `expectedRevision`，重试使用投递修订。成功 200，版本或身份冲突 409，参数无效 422，外发关闭时新测试或重试返回 503。响应和日志不包含地址、供应商原文或密钥。

- 兼容监控 v1 OpenAPI 快照 SHA-256：`88d82a8d921a5d38c0656ab87e774b29e3e2a2b162e7400569e68615d0134792`
- 兼容监控 v1 生成 TypeScript SHA-256：`f949ea15e15f8c49b07c595bd71611964aded131373208be12b498a6f2790f2c`
- 安装式监控 v2 OpenAPI 快照 SHA-256：`b9081f1ffd4f6e80c38132c3a329f081996fa2a0a18e497b2b0b8db02d414c66`
- 安装式监控 v2 生成 TypeScript SHA-256：`6b5b4ed616d692f3d2a8c7c0bc1990cccb1d16fd56517dda2cd6d779037dd3c6`

### M3-05 · 交易计划建议与带入准备

`POST /api/v1/research/plan-inputs` 接受 `reportId`、`reportHash`、`PLAN_PROPOSAL` 绑定（`providerId`、`modelBindingHash`）、`templateVersion`（`cn-daily-plan-v1`）、`asOfTradeDate`、`positionSource`、`inventoryRevision`、`currentQty` 和 `maxQty`。`maxQty` 为不超过 9 位的正整数，须为 100 股的整数倍，可用上限最大为 999999900 股。`REGISTERED` 要求 `coreQty` 和当前模拟账本修订，零仓也适用。`MANUAL` 要求账本未登记且修订为 `null`。可选的 `tacticalQty` 必须等于当前持仓减核心仓。`costFen` 只在本机使用。查询日仅提供可卖量上下文。服务端冻结启用修订并返回 `PENDING`、`inputId`、`inputHash`、`position` 与 `candidates`。

`POST /api/v1/research/plan-inputs/{inputId}/confirm` 要求当前 `inputHash`、`modelBindingHash`、非空 `selectedCandidates` 及 `excludedCandidateIds`。两组须覆盖全部候选，不得重复或交叠。每个入选 `candidateId` 须匹配其 `levelId`、顺序一致的 `evidenceRefs`、整数分 `priceFen` 和 `purpose`（`SEVERE_EXIT` 或 `REMINDER`）。只有一个修订可成功，返回 `CONFIRMED`、新 `inputId` 和 `inputHash`、实际 `requestBody` 与 `previewHash`。准备及确认均不调用模型。

`POST /api/v1/research/proposals` 要求已确认的 `inputId`、`inputHash`、`previewHash`、`providerId` 和 `modelBindingHash`。返回 202 和 `jobId`。仅确认的候选进入请求。`GET /api/v1/research/jobs/{jobId}` 在成功后提供 `resultId`。将其作为 `proposalId` 调用 `GET /api/v1/research/proposals/{proposalId}`，读取 `proposalHash`、`sectionA`、`sectionB`、`rules`、`importable` 和 `reasonCodes`。模型未选规则或输入已失效时，结果仅供查看。

`POST /api/v1/research/proposals/{proposalId}/prepare-import` 接受 `proposalHash` 与 `EXTRACT_PLAN` 绑定（`providerId`、`modelBindingHash`）。复核报告、行情、模拟账本、启用版本、规则、`canImport` 和 `maxInputChars` 后，返回 `importId`、只含 `sectionA` 的 `sourceText` 及其 UTF-8 字节的 `sourceHash`。此步骤仅记录来源，不执行提取、创建草稿、启用或交易。

所有写入均要求 `Idempotency-Key`。同步成功返回 200。幂等键冲突、修订过期或输入未确认返回 409。参数无效、选择伪造或无可用规则返回 422。

- 兼容监控 v1 OpenAPI 快照 SHA-256：`f43b8c1ae09ab41136d931fbfc83cff4a3f41791a2e10767cd131f6a51d40f0a`
- 兼容监控 v1 生成 TypeScript SHA-256：`242808169028615ce4f73ba7a6d39d177a98a9dc11ff5ab87777b89aada684e2`
- 安装式监控 v2 OpenAPI 快照 SHA-256：`85b9d90df42cd79edd5fad63529b761c1600afd01ee10ff910c0ac129b1afa40`
- 安装式监控 v2 生成 TypeScript SHA-256：`46356c19e466a4fd1512d3c0adaf3bc088b42426bd77ba4a352f9c1fcf25fba9`

### M4-04 · 工作台带入和未启用草稿

`GET /api/v1/research/proposals/{proposalId}` 增加 `requiredInputChars`。它计入 A 段和完整 `plan-extract-v14` 提示词。按所选提取模型的 `canImport`、`reasonCodes`、`modelBindingHash` 和 `maxInputChars` 判断是否允许带入。`ResearchSelection.purpose` 增加 `A1`、`A2`、`REDUCE`、`ORDINARY_EXIT`。普通交易须开启 `research.ordinary_rules_enabled`，默认关闭，依赖 `research.proposal_enabled`。

`POST /api/v1/plan-extractions` 和 `POST /api/v1/plan-drafts` 接受可选 UUID `researchImportId`，取自准备带入回执的 `importId`。手工粘贴可省略此字段。提取的 `expectedRevision` 仍为 0，保存使用标的启用修订。两次写入使用独立的 `Idempotency-Key`。同键同请求重放原回执，异请求返回 409。发送前复核来源、条款开关和模型绑定。`GET /api/v1/plan-extractions/{operation_id}` 可在重启后读取已持久化的成功结果。中断任务返回 `CANCELLED`，不会自动重发。

保存须提交最新 `extractionId`、`sourceText`、`planJson` 和 `dailyMapping`。服务端在同一事务内核对原始与提交摘要、规则、模拟持仓登记状态及修订、启用版本和模型绑定，写入来源及 `DRAFT`。来源过期或不匹配返回 409。编辑后须重新提取和核对。不会自动审核、启用、登记持仓或记录模拟成交。

- 兼容监控 v1 OpenAPI 快照 SHA-256：`0047bb8347e7f870a6ddbdcccd9f646a73ae2cb0cba224d4a653d16f8901697e`
- 兼容监控 v1 生成 TypeScript SHA-256：`6bca7e9f40e63b107b95855773bec407a9baa3d14465bec888f7a308e293fe0c`
- 安装式监控 v2 OpenAPI 快照 SHA-256：`9bb24e14762dd2f4d7327cbaa34e260f4b80e07d408c7a3977f597c45d13ae2b`
- 安装式监控 v2 生成 TypeScript SHA-256：`6a904373baafec8ca8538c57d2ed4bf52fad872f2d06b1be1981a6ea6260e280`

### F14 — 本地补充资料导入

`GET /api/v1/research/capabilities` 增加 `allowSupplementImport`，缺省时兼容旧服务。值为 false 时禁用输入与提交。`POST /api/v1/research/snapshots` 再次核对配置，禁用时返回 403 `RESEARCH_IMPORT_DISABLED`。面板核对标的与 `research-supplement-v1`，即使此前供应商拒绝访问，也只以 `allowFetch=false` 提交 `supplement`。`test_review_api_projection.py` 验证变更前的两个版本。

- 兼容监控 v1 OpenAPI 快照 SHA-256：`18ab8950ab283027abf1bc1cd5f70b0d53d97f93afcd14fa712e805274260197`
- 兼容监控 v1 生成 TypeScript SHA-256：`655c2a64ffc8c74d9a36bdebe3d11ee23673b8f51227eb978e17b78ebea65e3a`
- 安装式监控 v2 OpenAPI 快照 SHA-256：`7952f55f8cde9a0af813044505d760fe33f8bba2e28974d67a0c6d71ce7f600d`
- 安装式监控 v2 生成 TypeScript SHA-256：`4b6a3c785988cf379591fe1ccbc68bbe6ebb728293f7ea549944bd4c5d82763a`

### F18 — 通知当前重试资格

`GET /api/v1/notification-deliveries` 和 `POST /api/v1/notification-deliveries/{deliveryId}/retry` 返回必填且可为空的 `retryBlockReason`。保留 `status`、`reasonCode`、`attempts` 作为原回执。对于 `FAILED` 或 `UNKNOWN`，事件过期、已确认、已撤销、配置禁用、运行实例不可用或许可被拒绝均阻止重试。界面结合 `canRetry` 和独立原因展示，POST 再次核验资格。前后端须同步升级。`test_review_api_projection.py` 验证变更前的两个版本。

- 兼容监控 v1 OpenAPI 快照 SHA-256：`18de3ac63d4ba62fbe4478e59a3738bf680e5c2c174e637fdf5ed67042372422`
- 兼容监控 v1 生成 TypeScript SHA-256：`36c3c17b2014f317b1c8186884e1ced11e68fea953eef4dd2b0e2aeb1d54c2a6`
- 安装式监控 v2 OpenAPI 快照 SHA-256：`d9d2cea8d996ee3f339a499eef6805ada3aaf6001ddb7df9eb36df5303ff6195`
- 安装式监控 v2 生成 TypeScript SHA-256：`5a8e7ae598bc75c50cb2b8ad0c595254a9b4819a4e4bd505ad91f23be7c26fe4`

### P1 · 本地历史记录

`GET /api/v1/system/close-history` 返回本地历史日期，供人工复核，不授予执行权限。

OpenAPI 快照 SHA-256：`e133faf24d24018db4b69c6ea6a4b58c26e1c56d068e681fdd232b8da5800595`

安装式监控 v2 OpenAPI 快照 SHA-256：`5127c6b6300b4fa4e7f2e896bb95e81212731c0bb01a6d644da8082c02551610`

兼容版 v1 生成 TypeScript SHA-256：`37c3a4194209e89298765408b8af9edf818fe5170f66a0a181e2d385807c12bb`

安装式监控 v2 生成 TypeScript SHA-256：`2974d93826c2a04b706653f5a11aebd6d9c82542bc08822b0e2137d9ece270ea`

### P1 · 中断复核

`INTERRUPTION_REVIEW_REQUIRED` 暂停监控。`GET /api/v1/system/interruption-review` 提供最后一次心跳和启用计划清单。在同一路径 `POST` 时须提交指纹和 `CONFIRM_INTERRUPTION_REVIEW`。成功返回 `restartRequired=true` 仅表示复核已记录，上海时间当天安全重启时须重新核对证据未变。

OpenAPI 快照 SHA-256：`7c131c1f2224a19dd63c13e1a6d915112f3328a8eaa8e3e1cf85d9e81c961a06`

安装式监控 v2 OpenAPI 快照 SHA-256：`1029f35bb98c0d4f1a1536fa20c3fb917bf07583d7c17769f4fed5da65d10205`

兼容版 v1 生成 TypeScript SHA-256：`6c5318e6fe25787eda5704d7c92bc6f1bf13b3f2e44c0d1d171f00f6a7118ef6`

安装式监控 v2 生成 TypeScript SHA-256：`8ef5252026c02014097e1f5ad51c44581576880f44a885bbd6663f50c83d638e`

### P7 · 研究与监控连续性联合契约

保留收盘历史与中断复核接口、研究快照、图表、报告、通知、建议和草稿接口。查看历史不依赖 AI 配置。

- 兼容监控 v1 OpenAPI 快照 SHA-256：`ad797d7ef119844495b5c2887b9b1da317942ceb2e6667239c8a1f46c14a2a88`
- 兼容监控 v1 生成的 TypeScript SHA-256：`2ef7f9b13012d4483604d66d73803310c7f550d9b0ccaf0e272dba4b3e84d89d`
- 标准监控 v2 OpenAPI 快照 SHA-256：`65eadea5cc9fdd6e59a562ccaf9e7b072e9d8ff4e5dec2c794172b88e24f05b9`
- 标准监控 v2 生成的 TypeScript SHA-256：`8f2e5823b59e0b96e410e0aa4aabc9397ffb8fd7f0314125de6519a6593377a5`
