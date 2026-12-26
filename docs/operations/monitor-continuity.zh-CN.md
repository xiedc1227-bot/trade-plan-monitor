# 监控连续性检查

## P0-1 · 核对运行进程

在项目根目录执行以下只读命令。检查不加载应用配置，也不启动服务。

~~~powershell
.\.venv\Scripts\python.exe -B -m scripts.audit_monitor_continuity --database data/monitor.sqlite3
~~~

文件缺失、存在待处理日志或 WAL 配套文件不一致时返回 `UNKNOWN`。WAL 数据库常规检查要求同时存在 `-wal` 和 `-shm`。只有已核实、静止、已完成检查点且没有配套文件的**副本**才能使用 `--offline-copy`。禁止删除配套文件。检查结果包含本机标的和日期，请私下保存。

| 退出码 | 状态 | 处理 |
| --- | --- | --- |
| 0 | `CLEAR` | 另行核对实际运行进程、监控就绪状态和下一次判断时间。 |
| 1 | `ATTENTION` | 同时查看心跳和各组日期，即使其中一项正常。 |
| 2 | `UNKNOWN` | 查明数据库快照、受支持的计划和交易日历是否完整，再下结论。 |

最后一次已提交心跳距今不超过 90 秒为 `RECENT`，超过则为 `STALE`。出现 `FUTURE` 或 `MISSING` 时先查明原因再恢复。心跳正常时调度仍可能受阻。进程停止后无法自行告警。命令只检查一次，不安装外部监控任务。

## P0-2 · 核对应判断的收盘日

通过准入后的首次心跳以及每次越过 17:05（Asia/Shanghai）后的首次心跳，检查含当天在内的近 32 个自然日。末次计划判断后留出 5 分钟。检查异常时记录 `CLOSE_AUDIT_FAILED`，5 分钟后重试。关注 `OFFICIAL_CLOSE_GAP` 和 `OFFICIAL_CLOSE_UNVERIFIED`。

对已启用且仅依赖收盘判断的统一条件计划，结合交易所日历、计划有效期和 15:00 启用边界核对 `expected`。正式判断安排在 15:20、16:00 和 17:00。只认归属匹配的不可变判断记录，重复尝试按日去重。对受支持的固定价量规则，检查会使用目标日已核验的日线重新计算比较结果。

- `missing` 表示没有匹配的判断尝试。
- `incomplete` 表示没有完整、可核验的结果，包括复权基准不一致的情况。
- `late` 表示只在该交易日之后才有可核验的结果。
- `unknownCalendar` 表示日历需要核验。不可按星期推断交易日。

在隔离环境按缺失日逐一核对正式收盘、当日复权基准及所需前序交易日。缺少输入时应明确标记。事后复算无法证明原时点已发布行情、实际执行判断或送达提醒。禁止回拨时钟或把历史信号写入正式提醒队列。

### 在系统健康页复核历史记录

打开**系统健康 → 历史收盘核对**或点击**重新核对历史收盘**。`GET /api/v1/system/close-history` 按需读取本地记录，独立于健康轮询。页面展示核对时间、标的、应判断天数，以及收盘漏判、证据不完整、迟判、交易日历待核验的日期。读取失败或暂无到期判断均不能证明记录完整。请人工核对正式日线价格、成交量、规则、提醒和实际持仓，勿补做过期交易。此视图不请求行情，不改写记录。

页面打开期间，跨上海日期、经过 17:05、监控进程换代或计划绑定变化时，下一次状态更新会重新读取。普通心跳不会重复扫描历史。

## P0-3 · 安全恢复

重启前保留最后心跳和服务日志，确认配置、行情权限、日历覆盖及既有的 [120 小时准入规则](../specifications/monitoring/SPEC-runtime-recovery.zh-CN.md)。获得部署授权后先备份数据库。心跳过期本身不构成重启授权。

调度器丢弃过期任务，在安全唤醒或执行任务跨过收盘判断时点后重新核验依赖。未跨过收盘判断时点时，已到期的权限探测保留优先权。关注 `SCHEDULE_WAKE_INTERRUPTED`、`SCHEDULE_CLOSE_INTERRUPTED` 和 `SCHEDULE_WAKE_RECOVERED`。出现 `PREVIOUS_HEARTBEAT_STALE`、`NEEDS_RESTART` 和 `MARKET_DEADLINE_REVIEW_UNAVAILABLE` 时查明原因。时钟回拨、任务执行期间日期差超过 2 天或观察到单次休眠超过 120 小时，均需复核。

恢复沿用最近合资格收盘及风控维护流程，更早的缺口在检查窗口内继续保留。检查本身不授予执行权限，也不发送提醒。恢复后核对实际启用计划、持仓、已完成判断、提醒记录和下一次判断时间。

### 复核超过 120 小时的中断

首次暂停按对应心跳记录 `INTERRUPTED_MONITOR_PAUSED`。仅校正系统时间不能解除暂停。人工确认后记录 `INTERRUPTED_MONITOR_REVIEWED`。

最后一次已提交的运行所有者心跳距今超过 120 小时且仍有启用计划时，启动后暂停监控，状态为 `BLOCKED`，原因为 `INTERRUPTION_REVIEW_REQUIRED`。保留计划启用状态、持仓、待判收盘和排队提醒。本地仍可读取，心跳不推进。反复重启不能解除暂停。若进程运行中休眠超过 120 小时，唤醒后请安全停止并重启，进入同一核验流程。

1. 打开**系统健康 → 中断后人工复核**。页面通过 `GET /api/v1/system/interruption-review` 预览中断情况。核对启用计划，并将登记持仓与交易客户端实际持仓比对。在**历史收盘核对**中逐项检查漏判和待核验日期，再检查是否存在已过期的买卖指令。发现差异或无法核实时，保持暂停。只读验收到此为止。
2. 连接核验通过且复核完成后，勾选确认框并点击**确认已复核**。页面提交 `POST /api/v1/system/interruption-review`。此操作只写入审计记录，不恢复监控、不改变持仓、不消除漏判，也不授权补做过期交易。
3. 确认当天（`Asia/Shanghai`）安全停止并重启，重新核验准入。跨日、心跳变化、计划或持仓修订变化后，须重新预览并确认。另行核对监控就绪状态、行情访问、最近一次符合条件的收盘判断及下一次判断时间。

恰好 120 小时仍可执行常规恢复核验。没有启用计划时无需确认长时间中断。心跳缺失、损坏或在未来时须另行排查。旧库作废流程仅适用于有启用计划但缺失心跳记录的情况。已经作废的版本仍然无效。

## P1-1 · 行情授权异常时查看历史

两条行情请求路径在 HTTP 2xx 响应中收到精确业务码 `40101`（整数或字符串）时，均归类为 `BLOCKED_PERMISSION`。启动时如果参考数据刷新被拒绝，Web 进程仍可提供本地历史数据和心跳。监控进入 `DEGRADED` 只读状态。v2 总览和系统健康页显示 `BLOCKED`，原因为 `PERMISSION_DENIED`。如果仅日线或复权因子授权受阻，受影响计划的 `provider:stock:daily` 会显示该原因。请核对受影响的范围和下次重试时间。

参考数据授权受阻期间，启动流程跳过收盘判断和待发送提醒。交易日历或日线权限受阻时，人工登记事实不会触发日线重新判断。人工登记与监控授权相互独立。请保留权限检查点。授权恢复后，须核对权限探测、参考数据刷新、启动恢复和当前计划依据。仅凭心跳或缓存收盘数据无法确认就绪。变更凭证后须经授权重启。其他未分类的启动异常仍会报错。

## P1-2 · AI 不可用时查看已保存计划

工作台独立请求 `GET /api/v1/ai-runtime`。请求未返回、HTTP 503、配置无效或没有可用供应商时，暂停提取新计划。已保存版本、原文、持仓和就绪状态仍可在各自读取成功时查看。点击**重新读取 AI 配置**可替换挂起的请求，无需重新加载计划，保留未保存编辑。计划本身的读取错误仍单独显示。对条件计划进行浏览器只读验收时，除读取请求外，还需允许不写入数据的 `POST /api/v1/plan-review-previews`。

## 离线回归

~~~powershell
.\.venv\Scripts\python.exe -B -m pytest -q -m "not live" tests/unit/test_close_gaps.py tests/integration/test_close_coverage.py tests/integration/test_monitor_continuity.py tests/integration/test_runtime_crossed_market_deadline.py tests/integration/test_completed_close_restart.py
.\.venv\Scripts\python.exe -B -m pytest -q -m "not live" tests/unit/test_market_auth_response.py tests/integration/test_authorization_standby.py
.\.venv\Scripts\python.exe -B -m pytest -q -m "not live" tests/integration/test_runtime_plan_expiry.py tests/integration/test_runtime_liveness.py
npm --prefix web run type-check
npm --prefix web test -- --run tests/unit/runtimeOverviewStatus.spec.ts tests/unit/PlanWorkbenchCoverage.spec.ts tests/unit/usePlanWorkspaceConcurrency.spec.ts
~~~
