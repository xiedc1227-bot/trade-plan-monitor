# PMA-T13原文义务与阻断矩阵 — 2026-11-16

> 本表中已退役的案例专用夹具和回归用例链接指向历史证据。对应的义务 ID、状态和审批边界保留在本表中。参见[只读归档查询说明](../operations/stock-specific-archives.zh-CN.md)。

状态：**首片对账；T13/C05开放；不是已冻结语料**。[英文正式输入](pma-t13-obligation-matrix-2026-11-16.md)。

## TOM-01 — 基线、方法与证据边界

已核对`main`，HEAD为`3d7354a485b7f99e5847c2dd475e29af785cbafc`，已跟踪文件干净。保留既有未跟踪`.test-artifacts/`及交接文档对。本片仅新建本文及英文对应版，只读文件、计算散列与跨度；不跑业务测试、生成器，不调用provider，不访问数据库、不启动服务、不审核/启用、不commit或push。

已读上级`AGENTS.md`、双语交接及HND-02限定的规格/任务/报告/清单/补充。历史报告仅用于下述特定前序、范围、准备及验收结论。先从完整03/04独立整理义务，再对照保留真值/witness提案；提取器mapping和模型结构通过均不充当真值。本片复用报告，不重跑，也不将历史证据升级为当前原文验收。

调度方报告Codex会话枚举及已知旧T13读取接口报错。保留调度元数据为`writer=null`、旧T13为`HOLD_CORPUS_SCOPE_BLOCKED_BACKEND_ACCEPTED`；本独立任务会话是已放行唯一写入者。该记录是协调元数据，不是provider账本或当前审核凭据。

| 来源身份 | 准确相对路径 | 原始UTF-8 SHA256 | 原始码点/行数 |
| --- | --- | --- | --- |
| S03 | `tests/fixtures/shengxin_sources/03-20260930-095728.txt` | `ed0addcd166735798111a6a22e9951270a2e4a8b1fc4448d0f49443baf8eb6bc` | 1787 / 55 |
| S04 | `tests/fixtures/shengxin_sources/04-20261009-091956.txt` | `e71ab6dbfda744c92358b14ffd1ef8c09b2af13d6a12f6bc2d0e3255ea4f7d2b` | 2005 / 81 |

下文`L`为原文件闭区间行号；`[start,end)`为准确解码原文中的Unicode码点半开区间，**保留原始CRLF**，所选末行跨度不包含其行终止符。索引前不规范换行。行身份为`(完整原始来源hash,区间,行ID)`；本文审计ID不是引擎obligation ID、稳定rule ID、SQL owner或授权。同行多个原子保留各自语义责任，共用证据跨度不是评分分母。

## TOM-02 — 原始03：完整条款分类

除明确标注获批者，均为原始含义。0股是报告背景，不初始化账户。数量单位为股；原文价格为元、原生比较用分。原文未给到期日，也未给回踩/量能/相对强弱的数值算法。

| ID / 准确来源跨度 | 独立含义、关系及权限 | 时间/数量 | 归属与剩余动作 |
| --- | --- | --- | --- |
| O03-01 · L3 `[19,97)` | 等待；报告持仓0；上限300；反弹不是确认；空仓无可执行SELL。区分报告背景和上限/当前无权限。 | 9月29日历史判断；上限300不是买300指令。 | 持仓政策＋来源/账户背景处理。保留上限，账本确认独立。E1/E3；无需新决定。 |
| O03-02 · L5–9,27–33 | 历史OHLC/量能/指数/MA20/BOLL/资金流及结构失守证据，仅解释结论；不授予独立均线、资金流或相对表现入场。 | 有日期观察，不是持续事实。 | 仅可准确正向识别历史/背景；不得吞掉前向余段。E3；完整有限载体仍待证明。 |
| O03-03 · L15 `[649,708)`；L43 `[1223,1266)` | 25.50–26.00是反压/观察，不独立构成SELL或BUY区。报告0对应历史卖0。 | 未给未来卖出量或重复信号。 | 价位用途＋准确背景；不新增普通SELL。E3。 |
| O03-04 · L16 `[710,764)`；L17 `[766,829)`；L19 `[833,874)` | 低吸观察停用；不得机械下移制造买点；原25.99保持结构参考且不得下移。 | 持续政策约束，不编到期。 | 来源覆盖＋审核保留；单个价格叶子不解除禁止。E1/E3；原文载体验收待办。 |
| O03-05 · L35 `[1099,1173)` | 已确认旧风险失守不能因反弹取消；不能把新低包装为低吸。保留真实早期风险owner/背景。 | 旧保护持续；原句未给新退出数量。 | 既有风险/来源更新归属。须实际前序证明，不能从此句编旧风险字段。E4。 |
| O03-06 · L23 `[899,914)`；L37–43 | 9月29日无确认BUY，买0/卖0。 | 仅历史结果。 | 背景；不关闭所有未来已审核入场，也不记成交。E3。 |
| O03-07 · L47 `[1288,1333)` | IF继续在24.5–25.5附近 THEN空仓；单根反弹阳线不足。“附近”无数值容差。 | 未来条件性禁入，不生成每日BUY0。 | 来源政策/普通入场权限；准确保留定性约束。E3。 |
| O03-08 · L48 `[1335,1390)` | IF反弹进入25.50–26.00 AND受阻回落 THEN空仓；反压触及不是交易。 | 反弹/受阻顺序，未给bar数量。 | 准确定性要求/背景载体；未授权数值受阻公式。E3。 |
| O03-09 · L49 `[1392,1436)` | 完整日K收回25.99“以上”只开始缓解，**不当天追买**。保留来源审查将03解释为`GTE2599`，区别04`GT2599`。 | 正式完整日收盘在后续回踩之前，不能合并为同收盘。 | `DAILY_PRIOR_CLOSE`/日线求值/日历；`since_date`须确认来源背景，不从文件名推断。E2/E4；完整关系证明待办。 |
| O03-10 · L50 `[1438,1516)` | 收复AFTER，至少一次25.5–26.0回踩不破 AND再次向上。 | 后续事件；不编容差、影线/收盘字段、涨幅或根数。 | 原生先后＋准确未满足`PRICE_STRUCTURE`可作候选表示；须证明完整公开/运行归属组合。E2/E5。 |
| O03-11 · 同L50 | 成交不异常放大是首笔独立**硬AND**前提。 | 适用首笔观察；未给比值/窗口。 | 准确`VOLUME_OR_CANDLE`可保留人工；一次定义回答不是每日事实。不编volume1.5或替换日线/分钟。E2/E5。 |
| O03-12 · 同L50 | 相对深证成指不再转弱是首笔另一**硬AND**前提。 | 适用首笔观察；未给5/20窗口。 | 准确`TECHNICAL`，不替换P0`STRONG`或泛化同类事实。E2/E5。 |
| O03-13 · 同L50 | 满足O03-09–12才考虑首笔100；考虑不是批准、信号消费或成交。 | 首笔100；上限300不授予其余批次。 | 普通规则/occurrence/账务；更新须准确首笔稳定身份。E2/E4。 |
| O03-14 · L51 `[1518,1570)` | IF再次跌破24.20创新低 THEN持续空仓等待新底，不下移25.99。原文缺跌破周期/恢复算法。 | **PBS澄清下**为持久本计划全BUY禁令，不是瞬时条件或强制卖出。 | E1已实现来源绑定完整5m close`<2420`，起点`2026-09-30T09:30:00+08:00`，首根结束09:35；仅准确审核接替恢复。原始/辅助分开，无PBS决定待问。 |
| O03-15 · L53 `[1574,1700)` | 有日期披露/无新公告报告，不是新量化入场gate或自动基本面判断。 | 9月29日信息截止。 | 历史/官方背景；仅实际保留规则要求时另需官方事实核验。E3/E4。 |
| O03-16 · L55 `[1704,1785)` | 总结重复不追买/先收复后支撑，不删除量能/相对硬条件，也不另建规则。 | 同一策略顺序。 | O03-09–13别名，不另作评分原子或权限。 |

其余标题、空行、表格分隔及citation是格式。L1/11/21/25/31/37/41/45界定相邻行，无额外交易权限。因此没有整节被静默作为背景排除。

## TOM-03 — 原始04：完整条款分类及继承

必需X12路径中S04是S03续版。“新执行计划”不是PBS明确接替，原文不废止继承禁令。未提义务沿真实已审核前序保留；独立04是另一分支，不能用来绕过前序缺证。

| ID / 准确来源跨度 | 独立含义、关系及权限 | 时间/数量 | 归属与剩余动作 |
| --- | --- | --- | --- |
| O04-01 · L3 `[19,108)` | 等待、报告0、上限300、无确认BUY/当前SELL。 | 10月8日判断，不重置账户。 | 持仓/来源背景，同O03-01。E3/E4。 |
| O04-02 · L5–7,33–41 | 历史OHLC/量能/指数/强弱和收复失败。相对改善不直接授予入场。 | 仅10月8日观察。 | 准确历史/背景；不从背景新增相对/量能硬gate。E3。 |
| O04-03 · L9 `[469,570)` | 一天逆势不能自动恢复旧多头结构。 | 持续禁止捷径。 | 覆盖/审核，不是新数值触发。E3。 |
| O04-04 · L17 `[635,710)` | 25.95–26.40反压，旧价位改用途，不直接授权交易。 | 参考/观察。 | 价位用途处理，保留准确原文。E3/E4。 |
| O04-05 · L18 `[712,780)`；L23 `[867,903)` | 低吸停用，不下移重画；24.2–25只是潜在底部，非确认低吸区。 | 持续限制。 | 来源义务，简单区间BUY不能解除。E1/E3。 |
| O04-06 · L19 `[782,851)` | 25.99是结构修复参考，**不是新仓直接止损**；不撤销旧持仓风险。 | 新cohort排除旧止损，确认更新日10月9日。 | 实际旧风险stable ID＋范围`MODIFY`，见TOM-05。E4；完整实际前序缺证。 |
| O04-07 · L29 `[937,968)`；L39 `[1149,1163)`；L45 `[1232,1246)`；L47 `[1250,1271)` | 10月8日无BUY，不因相对强势在25.14追入。 | 历史买0及该捷径禁令。 | 背景＋政策限制，不记成交/不全局永久关闭。E3。 |
| O04-08 · L51 `[1295,1308)`；L53 `[1312,1385)` | 空仓历史卖0；假设有仓且触压回落，单凭这一点**不能**认定新减仓信号。 | 无新SELL权限或清仓量。 | 准确假设/背景；保留独立继承风险。E4。 |
| O04-09 · L57 `[1396,1414)`；L59 `[1418,1453)`；L61 `[1457,1473)` | 10月9日起；IF当日24.8–25.9震荡 THEN空仓，不因前日抗跌抢跑。 | 日期归属条款，不由文件名重置guard起点。 | 有效期/日历/来源载体，不编重复区间策略。E1/E3。 |
| O04-10 · L63 `[1477,1510)` | 完整日K首次收盘**站上**25.99，仍不当天追。 | `GT2599`，先收复后回踩。 | `DAILY_PRIOR_CLOSE`＋完整原文顺序，不是父03`GTE`。E2/E4。 |
| O04-11 · L65 `[1514,1561)` | 收复仅开始缓解。“最好”量不明显萎缩/不跌回25.99下方是**软偏好**，非新增硬gate。 | 收复背景。 | 偏好/背景；不删除继承O03-11/12首笔硬条件。E4/E5。 |
| O04-12 · L67 `[1565,1619)` | 收复AFTER，一次25.7–26.0附近回踩不破 AND重新收起，才考虑首笔100。 | 后续定性事件；不编容差，不合并同日close+low。 | 顺序＋准确`PRICE_STRUCTURE`普通要求；继承量能/相对AND保留。E2/E5；Schema10日线人工链待证。 |
| O04-13 · L69 `[1623,1671)` | 首笔试探100，**不是一次200**，不在25.1左侧追入。 | 仅首笔100。 | 普通数量/occurrence/账务，不初始化历史200。E2/E4。 |
| O04-14 · L71 `[1675,1712)` | 进一步站稳26.40 **AND**回踩确认，再第二笔100。 | 保留已审核语义要求AFTER准确首条规则实际完整消费，不是首笔批准或自引用。 | `AFTER_RULE_COMPLETED`＋不同的准确`PRICE_STRUCTURE`；不把首笔专属量能/相对条件加到第二笔。E2/E4/E5。 |
| O04-15 · L73 `[1716,1747)` | 最后100保留等更高结构，不机械满300。 | 没有第三条可执行BUY，不重复第二笔。 | 数量/权限限制；“更高结构”不是等待编造的已许可第三笔。E2/E4。 |
| O04-16 · L75 `[1751,1777)`；L77 `[1781,1793)` | 再破24.20创新低持续空仓，不下移低吸区。 | 持久禁令，普通续版继承03起点/状态。 | E1来源绑定PBS澄清已实现。仅独立04起点`2026-10-09T09:30:00+08:00`，首根09:35；反弹/跨日/重启不自动解除。 |
| O04-17 · L79 `[1797,1900)` | 有日期股东会/融资及无新重大公告信息。 | 10月9日下午/10月8日截止。 | 历史/官方背景，不自动基本面gate或新权限。E3。 |
| O04-18 · L81 `[1904,2003)` | 总结重复先收复再由压转撑的首笔顺序。 | 同首笔100。 | 别名，不能删继承AND或编新规则。 |

其余标题/分隔/空行/citation界定以上条目：L1/11/13/15–16/21/25/27/31/37/43/49/55。S03/S04本身无A/B标记，不能通过把整节指定为B/背景来删除前向条款。

## TOM-04 — 证据及准确支持组合

| 引用 | 已有证据/归属 | 已验收范围与限制 |
| --- | --- | --- |
| E1 | PBS规格D01–D06/§6.1、完成任务对、PBS-V01–V06最终报告；`build/pbs/t12/final/handoff.json`、`manifest.json`、`build/pbs/orchestration.json` | PBS-A01–A12/C01–C03接受，准确候选`1fe185470ec2f81f01a6c6c9ae289f3eea49598eae4b6cc0388c4e1b68c3ab41`。复用126运行/78必需+fixture/1841前端/1浏览器，范围重叠，不累加为本轮测试。调度方另核对29项manifest文件hash全部相符。 |
| E2 | `domain/unified_plan_models.py`、`decision/unified_conditions.py`、daily条件/数据、`decision/unified_lifecycle.py` | 原生日线/5m比较、ALL/ANY、`DAILY_PRIOR_CLOSE`、普通数量及`AFTER_RULE_COMPLETED`存在；字段存在不证明完整来源图或准确owner/观察支持。 |
| E3 | PMA C01–C04、有限来源/背景/规范化控制；清单C1–C6 | 正向背景、注册准确控制及有范围排除已存在；准备证据仍缺未改紧凑/NL正例的完整载体证明。不白名单来源hash/整节，不抹未知余段。 |
| E4 | 历史PE01–PE04、RW-V01–V04、CR-V01–V05；保留X12审查；PMA-R140/R144 | 真实早期上限300、全退范围及10月17日明确`RESUME_FIRST_CLOSE`回答已有恢复背景。历史研究与当前证明不同；旧研究成功/0 issues不能认证当前完整03/04。F083仍为未审核03及147历史issues，未到04。本片不测PBS后问题数。 |
| E5 | PMA-R49–R62、R97–R99/T21；`domain/reviewed_fact_targets.py`、`web/daily_service.py::_private_fact_target`、`state/reviewed_fact_authority.py`、runtime/lifecycle消费者；`web/src/components/plans/reviewedFactSelection.ts` | 接受公开准确选择为**Schema5 / ORDINARY_RULE /普通confirmation / REVIEWED_FACT / TRADE_DATE**，含正式日线及已测完整分钟观察，绑定原始版本/content/review/path/observation。T18 selector/UI及有界联合/浏览器工程已有，不等于全部schema/owner/scope。公开`_private_fact_target`明确拒绝非5；必需Schema10日线组合是待验证有界兼容缺口。 |

Schema10（`condition-plan-v6`）只在普通Schema5能力加一个可选guard，不支持全部联动/例外/P2/P3。私有catalog能枚举`ALERT_RULE`、`RISK_BRANCH`、reset或`SIGNAL`，不证明公开登记＋实际生产消费。来源必需定性首/次笔事实使用普通**正式日线TRADE_DATE**；PBS自动5m guard不产生人工分钟事实需求。未建立穷举扩大所有组合的来源必要性。

准确定性要求可以作为未来**未满足**reviewed facts保留，不必编量化门槛；仍须保留每条要求、顺序、日期、规则、极性及不同同类身份。这属于允许工程/必要人工证据，不自动意味着必须重新向用户询问策略定义。若后续提出自动数值解释，该具体新含义才需决定。

## TOM-05 — X09、X12及原始/辅助区别

| 区域 | 必需真值/实际证据 | 阻断及下一步/决策 |
| --- | --- | --- |
| X09分区 | 保留构造NL准确来源795原始码点：PREAMBLE`[0,331)`、A`[331,630)`、B`[630,795)`。前言有来源有效期/模拟/口径/网格/上限政策，不是可丢元数据。B含有日期历史100、报告持仓0及A下限的准确重复。 | 冻结准确边界/处理；移入或新增B强制指令=>`PARTITION_CONFLICT`，不能遗漏或执行B。工程，无新用户政策。 |
| X09关系图 | `ALL(close>=1000, high<=1200, ANY(volumeD<=prior20MeanExcludingD, ALL(close>=1100,RSI14>60)))`；RSI仅分支，例外只免量能。一条TACTICAL BUY100，上限1000，ONCE_PER_RULE，正式日线确认，下一交易所交易日整笔；含到期日2026-12-31。另close<900 RISK_ALERT，无普通SELL/清仓。 | 冻结准确原生表示含timeless RSI；旧witness因缺`as_of`被拒绝，修复前核对当前组合，不能编日期。取消**提醒**不授予自动停用。属于真值/能力工程，不能改预期负例。 |
| X12前序 | 完整未改04＋独立完整/当前已审核03＋真实早期背景。证券身份是已显示附件片段，不是原附件保真或策略/审核权力。保留提案的实际proof/review/stable IDs仍UNBOUND。 | 后续隔离授权片沿正常source/save/review构建验证实际工程前序；审核全部保留permission/risk/alert，不以别名/候选自hash/旧191行快照填owner。缺证是工程前置，不是新策略问题。 |
| X12变更 | 03`GTE2599`到04`GT2599`，回踩2550–2600到2570–2600；保留首笔量能/相对硬AND；两笔100；第二笔在准确首笔实际完成后；最后100保留；“最好”软偏好。 | 冻结完整独立图及变异；不合并同日收复/回踩，不第三笔/重复第二笔。须准确原rule身份/消费，不以review代完成。 |
| X12旧风险 | 04 L19支持对**实际前序ordinary-risk stable ID**部分`MODIFY`：`BEFORE_TRADE_DATE 2026-10-09`与更窄已证明前序scope相交。仅真实背景证实时，保留父2599/LT/两正式收盘/targets0/0/`RESUME_FIRST_CLOSE`。 | 不能仅从03/04编这些旧字段、整条revoke、给新仓2599止损或替换2420止损。复用已有scope风险实现/历史；当前完整父绑定仍缺。 |
| guard续版 | 普通03→04保留原guard owner/起点/latch；明确恢复须新来源、新BUY及策略起点、独立审核、准确启用/回执。 | PBS已接受，不将04改称接替/独立来规避。不重开PBS六决定。 |
| 原始/获批/辅助 | 原始03/04未规定完整5m跌破/起点/准确恢复；PBS提供来源hash/义务绑定获批澄清。准确定性人工事实及实际证据与含义澄清分开。 | 分别报告原始自动、获批澄清输出、人工变更及最终review。PBS初次浏览器是实际v13路径＋离线double，接替为`HUMAN_SYNTHETIC`；自动normalization阻断保留诊断，非自动提取PASS。 |

### 原始 03 条件的历史归属

留存原始 03 响应为 `alert_rules[1].condition` 引用 L51 的三个相邻分句（原始 CRLF 码点 `[1518,1540)`、`[1540,1546)`、`[1546,1555)`）。响应只有一条提醒，这些引用没有第二条提醒可绑定。确切的首次尝试为 `FAILED`，没有存储候选或审核。人工审核的 v2 删去悬空绑定，把三段文字保留在首笔约束中，正式引用则来自 L49–50。L51 紧随的 `[1555,1570)` 另将 `levels.risk_line_fen` 绑定至 03。冻结前驱中唯一的提醒比较符归属 02。上述历史事实仍缺足以确立当前确切 03 前驱的证据。登记的 `INPUT`、`REVIEW`、私有推导和当前覆盖回执仍缺失。`authored_at` 和 `available_at` 保持未知。[留存 03 原文](../../tests/fixtures/shengxin_sources/03-20260930-095728.txt#L51)

### X09 来源分区复核

留存 X09 原文共有 1,749 个 UTF-8 字节、795 个 Unicode 码点。SHA-256 为 `cfe5cc3acdc640f4f3e11c82caa329fb54bffaf6c84b92616fc36b66b23cfcb5`。41 个独立真值锚点均与原文一致。半开码点区间为 `PREAMBLE [0,331)`、`A [331,630)` 和 `B [630,795)`。前言保留计划和市场政策。强制收盘下限归属 A 中的 `[439,453)`。[留存原文](../../tests/fixtures/plan_assurance/pma-x09-source.txt) · [独立真值](../../tests/fixtures/plan_assurance/pma-x09-truth.json)

| B 区跨度 | 独立真值归属 | 已提交源码 `8422249` | 含既有未提交改动的工作树 |
| --- | --- | --- | --- |
| `[638,689)` | 有日期的历史买入 100 股。无当前成交、库存或下单授权。 | `CONTEXT_VERIFIED` | `CONTEXT_VERIFIED` |
| `[690,736)` | 报告持仓 0 股。已核实持仓和初始化库存需独立证据。 | `CONTEXT_VERIFIED` | `CONTEXT_VERIFIED` |
| `[737,771)` | 原样解释复述 A 的收盘 ≥ 10.00 元，无新增条件。 | `UNRESOLVED` | `CONTEXT_VERIFIED`，关联 A 的 `[439,453)` |
| `[771,794)` | 明确排除把历史 100 股计入本次库存，也排除生成第二条 BUY。 | `UNRESOLVED` | `UNRESOLVED` |

B 区四个跨度均无可执行绑定。未解决项返回 `SOURCE_CONTEXT_UNVERIFIED`。隔离分区探针以不完整 Schema5 草稿检查来源分类，整体保持 `BLOCKED` 且无权限。[分区测试](../../tests/unit/test_source_coverage_boundaries.py) · [背景分类](../../src/trade_plan_monitor/ai/source_boundaries.py)

在内存中复跑两种将强制收盘下限移入 B 的变异。一种从 A 移除下限，在 B 的 `[722,741)` 加入独立强制句。另一种将 A 整行 `[433,489)` 原样移动并保持原文长度，下限移至 `[687,701)`。两套快照均阻断变异，且无可执行路径。已提交源码将移入条件标为 `UNRESOLVED`，诊断为 `SOURCE_CONTEXT_UNVERIFIED`。既有工作树将其标为 `CONFLICT`，诊断为 `SOURCE_RELATION_MISMATCH`。失去 A 归属后，原解释性复述在两种变异中均为 `UNRESOLVED`。[覆盖诊断](../../src/trade_plan_monitor/ai/source_coverage_core.py#L464)

独立真值继续预期 `PARTITION_CONFLICT`。本轮实测及匹配的留存运行证据均未返回该确切代码。Schema11 离线分析在来源 SHA-256 校验时即拒绝等长移动。原样启用全部现有分析选项仍为 `PARTIAL_OFFLINE`，整段 B 仍未验证。X09 原始正例预期保留 `PASS_FOR_HUMAN_REVIEW`。确切诊断码及完整 X09 分区证明均待证。[Schema11 来源门槛](../../src/trade_plan_monitor/ai/source_coverage.py#L286)

已提交源码通过 139 项 X09 定向测试，工作树通过 147 项。本轮未调用供应商或签发审核回执，12 例清单仍待冻结。X02 的 4,096 token 输出可行性继续待证。[X02 单例待冻结记录](pma-t13-x02-admission-gap-2026-11-26.zh-CN.md#L199)

#### X09 B 区尾句复核

留存原文 `[771,794)`「历史100股不是本次库存，也不产生第二条买入。」对应独立真值的否定义务 `B-NO-NEW-BUY`。该句排除将历史 100 股作为本次库存证据，并且不授予第二条 BUY。在已提交源码 `3fa4450` 和含既有未提交改动的工作树中分别运行隔离 Schema5 探针，`[771,784)` 和 `[784,794)` 均为 `UNRESOLVED`，诊断为 `SOURCE_CONTEXT_UNVERIFIED`。两段均无路径，也无独立证明的可执行绑定。尾句本身的背景认定仍待证。[独立真值](../../tests/fixtures/plan_assurance/pma-x09-truth.json#L644) · [背景分类测试](../../tests/unit/test_source_coverage_boundaries.py#L82)

在内存中仅将 `[771,794)` 等长替换为「本次必须再买入100股，另生成第二条买入规则。」原文长度、A/B 边界及前接的 `[737,771)` 复述均保持一致。两套快照均返回 `BLOCKED`，无授权。即使提交为 `CONTEXT` / `COMMENTARY`，改写后的 `[771,783)` 和 `[783,794)` 也均为 `UNRESOLVED`，诊断为 `SOURCE_CONTEXT_UNVERIFIED`，无可执行路径。现有范围排除校验拒绝确切改写内容。工作树对前接复述的 `CONTEXT_VERIFIED` 仍止于该复述自身的终点 771。[覆盖诊断](../../src/trade_plan_monitor/ai/source_coverage_core.py#L478) · [范围排除校验](../../src/trade_plan_monitor/domain/daily_scope.py#L44)

Schema11 离线分析对原尾句仍未验证，并在来源哈希校验处拒绝等长改写。确切的 `PARTITION_CONFLICT` 与 X02 的 4,096 token 输出可行性继续待证。本轮在已提交源码通过 2 项定向测试，在工作树通过 3 项。未调用供应商或签发回执，12 例清单仍待冻结。

#### X09 A 区硬条件移入 B 的确切诊断

在已提交源码 `5aa72c7` 和既有工作树中，独立真值与 Schema11 离线分析均确认原文收盘下限 `[439,453)` 归属 A。该条件为正式日收盘 ≥ 1,000 分，位于 `ordinary_rules[0].condition` 的外层 `ALL`。离线结果仍为 `PARTIAL_OFFLINE`，无审核或执行权限。[独立真值](../../tests/fixtures/plan_assurance/pma-x09-truth.json#L439)

探针将完整原行 `[433,489)` 原样移到 B 的 `[681,737)`。移动后，收盘下限仅出现一次，位于 `[687,701)`。变异保留 795 个码点和 1,749 个字节，SHA-256 为 `f00a5ee512f9c907ccdaa8a5b9de2ac28b1601029ff523571f4213c9fb4beca8`。通用来源探针未找到归属该下限的可执行路径或绑定。

| 现有离线路径 | 实测结果 | 确切 `PARTITION_CONFLICT` |
| --- | --- | --- |
| 已提交源码，以不完整 Schema5 草稿做通用来源分类 | `BLOCKED`。包含下限的 `[681,715)` 为 `UNRESOLVED`，诊断为 `SOURCE_CONTEXT_UNVERIFIED`。 | 待证 |
| 使用既有工作树复跑同一探针 | `BLOCKED`。下限 `[687,701)` 为 `CONFLICT`，诊断为 `SOURCE_RELATION_MISMATCH`。 | 待证 |
| 两套快照的 Schema11 离线来源分析 | 在来源哈希校验时拒绝移动后的字节。传入原文哈希或变异哈希均得到同一拒绝。 | 待证 |

独立真值保留确切的 `PARTITION_CONFLICT` 预期。现行诊断路径没有为移入 B 的收盘下限发出该代码。完整验收还需要离线诊断明确为该 B 区强制谓词返回确切代码和跨度，同时保留阻断和空可执行路径。本次保留受信原文哈希门槛与现有诊断契约。[通用诊断](../../src/trade_plan_monitor/ai/source_coverage_core.py#L464) · [Schema11 来源门槛](../../src/trade_plan_monitor/ai/source_coverage.py#L286)

现有定向测试在已提交源码通过 2 项、在工作树通过 3 项。确切代码验收仍待完成。X02 的 4,096 token 输出可行性与 12 例冻结仍待证。本轮未调用供应商或签发回执。

**`97dbf68` 后续复核。** 专用离线诊断已核对原文下限位于 A 的 `[439,453)`，完整原句原样移入 B 后位于 `[687,701)`。移入的义务返回 `CONFLICT` 和 `PARTITION_CONFLICT`，无可执行路径或权限，原文无冲突。Schema11 准入仍要求固定原文字节。本次完成确切移动用例，其余分区义务及 X09 整体验收仍开放。[X09 验收范围](../specifications/monitoring/SPEC-x09-fixed-indicator-threshold.zh-CN.md#x09-ft03--验收用例)

## TOM-06 — 12例准备与活动预算核对

`tests/fixtures/plan_assurance/`及`scripts/run_extraction_acceptance.py`不存在。旧任务中拟定命令/文件不是交付。保留提案为`manifest_frozen=false`、`semantic_completeness_certified=false`、authority false；结构/witness仅准备，不是冻结清单或grader。

| 用例 | 来源/原始预期 | 尚须冻结/证明内容 |
| --- | --- | --- |
| X01 | 原始`FIELD_FORMAT_A`/正例 | 单观察提醒、明示ID/空ordinary+exit；未改紧凑多赋值载体。非NL，也不满足完整交易原文正例要求。 |
| X02 | 构造NL、英文/正例 | 完整日线ALL/ANY BUY、独立同完整5m SELL、风险、日期/窗口/量/机会。 |
| X03 | 构造NL/正例 | Schema6准确四市场状态、对齐5/20、S0/S1/S2、固定Q0/禁用例外。 |
| X04 | 构造NL/正例 | Schema7来源Q0=100、两PER_OCCURRENCE权限；未来Qe输入不是来源缺参或默认批准。 |
| X05 | 构造NL/正例 | Schema8连续ATR14/close档、factor/最终网格顺序、PREVIEW_ONLY费用，不编gate。 |
| X06 | 构造NL/正例 | Schema8 REQUIRED净阈值/费用、四项独立价位证据。 |
| X07 | 构造NL/正例 | Schema9 OPEN_COST_CAP/CAPITAL_ONLY，不编max_qty/现金；economics NONE仍保留买入费用表。 |
| X08 | 构造NL/正例 | Schema9 MARKET_VALUE_CAP/QUANTITY_AND_CAPITAL，整笔股数AND全持仓当前价估值，不加历史成本gate。 |
| X09 | 构造NL/正例 | TOM-05准确分区/嵌套例外/仅提醒取消语义及原生载体。 |
| X10 | 原始01 NL/BLOCKED | 保留缺上限及未定义提高确认标准两源阻断；“例如”非穷举，不编闭合ANY。输入超限不算正确语义阻断。 |
| X11 | 原始02 NL/BLOCKED | 原始退出scope/targets/停牌政策缺失；不能回填之后人工回答。 |
| X12 | 原始04 NL＋前序03背景/正例 | 实际完整已审核前序、全部保留义务、TOM-05变更；不可换独立04或人工浏览器接替seed。 |

提案有12主例：X01/X10/X11/X12四个原始（1 FIELD＋3原始NL），8构造NL，**共11 NL**，含中英文。03只是前序，不是第13例或第五原始主例。数量满足准备最小值（>=4原始、>=4 NL），但**未证明**必需的完整受支持原始交易正例；X12仍取决于完整父版本/忠实表示。保留X01–X09/X12十个正预期，X10/X11预定负例。

保留语义反审查未发现其**新增35主原子＋5前序原子＋6关系**及X10修正的must-fix，但明确不是全语料完整性批准或冻结。534记录/705已核引用及witness494原子记录含别名/聚合，均非独立评分分母。本审计不把计数当真值，不重跑旧probe。

| `.pytest_cache/pma/`下产物 | 原始SHA256/用途 |
| --- | --- |
| `corpus-truth-proposal-semantic-review-unfrozen-20261028.json` | `0f31b793289c24cc123bfffb19326ff1719de2de9b531d3d14ce05b459898c07`；保留12例来源/真值提案 |
| `t13-semantic-revision-counterreview-20261028.txt` | `acf65aa93f2e766383aa00dd095c5cad7c857a519e004e470b6975816d1644f7`；有界独立语义审核 |
| `t13-next-design-reproduction-20261028.txt` | `6536236eb755b381a35cb0f834ee600979a888d2596246f1b4981fdfdcc3acff`；有限载体/背景/资源准备 |
| `t13-native-engineering-witness-audit-20261028.json` | `9ea1b0af3d16ccd749b1a5911fb7ba3baeff9e401ee507f5366a393086a9135c`；仅结构/机械检查 |
| `x12-instrument-provenance-20261028.json` | `1229db3feadb7b7022fe0c4b3127dedb5c185afcf5e8a3669aef64081e87514f`；仅身份私有证明，本文不复制私有locator |

### X01 留存提醒复核

离线回归以 SHA256 固定确切的 `FIELD_FORMAT_A` 原文及留存草稿内容。草稿只有须手动激活的 `A1` `RISK_ALERT`，没有普通交易或风险退出规则。当日正式收盘价须严格低于 `2026-10-15` 的固定参考价 2,659 分。已认证格式的合成收盘 2,658 通过。2,659 和 2,660 均不满足，缺日线证据返回 `MISSING_INPUT`。归档映射对应另一份原文字节。紧凑多赋值原文的独立字段绑定和 4,096 token 预算仍待证。X01 保留正例预期，且不计作原始交易计划正例。[定向离线回归](../../tests/unit/test_daily_conditions.py)

### X03 原文待冻结与隔离复核

留存构造原文共 990 个 Unicode 码点、2,346 个 UTF-8 字节，SHA-256 为 `de27c66ccb665a8b240acef05aa7e657c7010f2e943fb17ae838ce463c3fcea7`。夹具保留提案的 53 个原文锚点和两条关系记录。工程见证独立于来源真值固定。其 Schema6 草稿可编解码往返，保留 `600000.SH` → `000001.SH` 的 `AUTO_BOARD`、`Q0=1000`、含两端的 980–1020 分区间及同日 MA20 比较，两项例外均阻断。在合成输入下，正常和偏弱的普通路径分别选择 S0/1,000 股和 S1/500 股，无需相对强势。明显破位和未知均授权 0 股。S0 在等于 MA20 时接受区间两端，超出区间或低于 MA20 时拒绝。完整原文经 v12 组装后仍在 50,000 字符内。来源覆盖、4,096 token 完整输出和全例冻结仍待验收。`PASS_FOR_HUMAN_REVIEW` 保留为正例预期。[留存原文](../../tests/fixtures/plan_assurance/pma-x03-source.txt) · [独立提案](../../tests/fixtures/plan_assurance/pma-x03-truth.json) · [隔离回归](../../tests/unit/test_pma_x03_truth.py)

### X04 逐次许可待冻结

夹具固定 1,252 个 Unicode 码点、2,950 个 UTF-8 字节、58 个原文锚点和四条关系记录。留存 Schema7 工程草稿往返后保留 `Q0=100`，两条例外均为 `PER_OCCURRENCE`。原文许可两条路线，将每次批准与 Qe 留待实际机会。在合成观察中，`WEAK_MINIMUM` 提出合法最低量 100 股，`BROKEN_STRONG` 的候选数量为空。两条均授权 0 股并返回 `EXCEPTION_APPROVAL_REQUIRED`。单独在数量校验阶段输入缺失的 Qe 返回 `EXCEPTION_QUANTITY_REQUIRED`。保留原始正例预期 `PASS_FOR_HUMAN_REVIEW`，计划级缺失参数仍为空。完整来源覆盖、4,096 token 输出和整例冻结仍待验收。[原文](../../tests/fixtures/plan_assurance/pma-x04-source.txt) · [独立提案](../../tests/fixtures/plan_assurance/pma-x04-truth.json) · [隔离回归](../../tests/unit/test_pma_x04_truth.py)

### X05 数量取整顺序差距

原文 `[1089,1118)` 要求先应用 ATR 档位和大盘因子，再按合法网格取整一次。留存 Schema8 见证在比值恰好为 `0.06` 时命中最高档。现有 P2 先将档位数量取整得到 Q0，再乘大盘因子并按合法网格取整。以基数 1,000 股、乘数 0.25 和 0.5 及当日本地 100/100 网格计算，P2 的 Q0 为 200 股、偏弱上限为 100 股，原文顺序的上限为 125 股，两者最终均为 100 股。换成合成 100/200 网格，P2 授权 0 股，原文顺序得到合法候选 100 股。合成网格只用于区分两种公式。保留原始正例预期。完整验收需要能承载原文单次取整的表示，既有 Schema8 沿用获批顺序。[原文](../../tests/fixtures/plan_assurance/pma-x05-source.txt) · [独立数量关系](evidence/2026-12-09-stock-specific-branch-retirement/055-pma-x05-sizing-truth.json.archive) · [隔离回归](evidence/2026-12-09-stock-specific-branch-retirement/109-test_pma_x05_sizing_order.py.archive)

### X06 参考价与 REQUIRED 经济性差距

固定 Schema8 工程草稿可以解码，当前审核返回 `P2_LEVEL_REFERENCE_MISMATCH`。原文 `[1009,1093)` 给出目标价 1,200 分和风险参考价 800 分，工程见证没有已映射的压力区或风险线。替换候选若加入两项，需要独立的来源证明。在纯 REQUIRED 计算中，1,000 股在 929 分时通过，930 分时因净盈亏比低于 2 而失败。两价均在原文 S0 的含端确认区间 980–1,020 分之外。沿用固定费用表，该区间的 41 个整数价位上，500 股和 1,000 股均未通过经济性检查。原文的 `PASS_FOR_HUMAN_REVIEW` 是忠实表示的预期。这些隔离场景未证明有符合条件的买入。[原文](../../tests/fixtures/plan_assurance/pma-x06-source.txt) · [独立经济性关系](../../tests/fixtures/plan_assurance/pma-x06-economics-truth.json) · [隔离回归](../../tests/unit/test_pma_x06_economics.py)

### X07 与 X08 资本上限隔离复核

- **X07。** 固定 Schema9 见证仅设保留成本上限。按留存费用表，以 1,000 分买入 100 股扣记 100,602 分。合成存量成本为 899,398 分时，买后恰好达到 1,000,000 分上限。报价高 1 分即整笔阻断，计划量仍为 100 股。未知成本保持未知。合成部分卖出按原批次释放 112,500 分成本，保留剩余 337,501 分。
- **X08。** 固定 Schema9 见证同时应用 1,000 股上限和 1,000,000 分当前市值上限。合成持仓 900 股时，同一冻结的 100 股信号在报价 1,000 分时可执行，1,001 分时阻断，999 分时恢复。信号身份和计划数量保持固定。已有 1,000 股时，即使再买 100 股后的市值只有 990,000 分，股数上限仍独立整笔阻断。

原文和两条来源关系均与各自独立的工程见证一同固定。两例保留 `PASS_FOR_HUMAN_REVIEW` 正例预期。完整来源覆盖和输出预算仍待验证。[X07 夹具](../../tests/fixtures/plan_assurance/pma-x07-capital-case.json) · [X08 夹具](../../tests/fixtures/plan_assurance/pma-x08-capital-case.json) · [隔离回归](../../tests/unit/test_pma_capital_cases.py)

### X10 与 X11 留存响应复核

- **X10。** 测试以 SHA256 固定原始 CRLF 字节和两份留存 Compact 响应。缺少 `position.max_qty` 时返回 `PLAN_PARAMETER_REQUIRED`。新增仓位须提高确认要求的原文位于 `[1402,1421)`，LF 分析中的 `[1359,1374)` 和 `[1374,1380)` 两个原子均为 `UNRESOLVED` 且无路径。L37 的例子保持非穷举。第一份响应误写为三者任一即可，第二份误将强制的非异常放量要求写成可选。两轮均为 `BLOCKED`，没有人工补证或权限。
- **X11。** 普通风险原句（原始 `[934,961)`）要求第二次正式收盘，未指定退出范围、两个非负目标数量和停牌确认政策。两份留存响应都曾填入 `involves_core=True`，当前展开时清除该推断。所得四项均无值、无绑定、无来源义务路径。范围及两个目标均返回 `PLAN_PARAMETER_REQUIRED`。停牌政策保持缺失，当前留存响应评估没有该项的单独诊断。两轮均为 `BLOCKED`，没有人工补证或权限。

这些内存回归只验证留存响应中的具体缺项。历史 v12 预检失败另计。完整负例和语料仍未冻结。[定向离线回归](../../tests/integration/test_source_confirmation_review.py)

版本/预算义务保持准确：

- 冻结v12 instruction/template/output-schema契约hash、逐例/次完整prompt hash，以及model/service/config/input/output/time/rules/code hash。`plan-extract-v13`/`plan-buy-suspension-extraction-v1`是明确Schema10初始候选；`monitor-loop-update-extract-v2`/`monitor-loop-update-extraction-v2`为独立更新契约。纯v12仅source输入不能偷偷改成更新协议；已有v13不证明完整全部Schema5–9候选codec。
- 保留24个v12计划结果（12×2）；instruction/template/schema改变须另冻准确候选24（12×2），**共用48物理尝试总上限**。不重试、择优、替失败、换model/judge或重置。未来发送前须查实际共享原子账；本地协调0/48不证明该账存在。本片零发送。
- 保留预检在input50000/output4096/timeout30s下测得v12仅当前来源X05=52253、X06=52022、X07=52652、X08=50089、X10=50803、X11=50129、X12=53700字符。这是历史声明组装测量，本HEAD未重跑。7例对应14个计划零发送失败，不是14正确语义阻断或14物理尝试。完整X12背景更大；最终准确组装/输出可行性未证实。
- 准备配置retries2须仅在活动内将application及SDK/transport均设0，不改用户配置。既有限额内无损版本化codec属于获授权工程。R142离线fixture200000不提高生产/语料50000。实测必须增资源才提交具体决定，不在准确最终证据前预先询问。

### 留存提示预检复算

只读复跑留存组装探针，在 `81fd9af`、`ae1e3af` 和干净 `41be936` 上复现全部 12 组字符数及提示 SHA256。干净快照中有 7 例超过 50,000 字符。单独的工作树诊断复现 8 例超限，其中 X04 为 51,549 字符，干净快照为 49,986。X12 仅组装原始 04 正文，干净快照为 53,700 字符，工作树为 55,263 字符。仍缺确切的已审核 03 前驱，因此这些数字不足以验收完整 X12 输入。无损原型以示例性历史前驱和提议补充测得 48,693 字符，其文本解码、确切前驱和 4,096 token 内的完整输出仍待证。预检仅组装输入，发送请求为零。

### 重复原文引文的离线重建

离线原型完整保留原文和每条 `clause_id/start/end`。它省去重复的 `excerpt`，并计入一段重建说明，按半开 Unicode 码点区间从原文恢复引文。12 份留存输入均重建出完全一致的原始分句表。回归还覆盖原始 CRLF、LF、补充平面字符及提示边界标记文本。每次比较的 schema 和原文载荷均逐字节一致。

计入说明后，X03 在干净快照由 48,187 降至 46,417 字符，在工作树由 49,750 降至 47,980。按 50,000 字符上限，干净快照超限数由 7 降至 1，工作树由 8 降至 4。干净快照仅余 X12 的 04 正文超限，为 50,517 字符。工作树仍有 X05（51,013）、X06（50,668）、X07（51,288）和 X12 的 04 正文（52,080）超限。完整 X12 仍需确切的已审核 03，4,096 token 完整输出仍待验证。本片仅在测试中测量，供应商请求为零。v12 组装继续沿用原格式。[预算回归](../../tests/unit/test_preparation_prompt_budget.py)

## TOM-07 — H01–H05：接受单元与剩余门禁

| 检查 | 可复用准确组合 | 实际剩余义务 |
| --- | --- | --- |
| H01 | 双语补充/清单准备；确定性原生准确量化日线/分钟条件；PBS来源绑定guard | 完整条款分类及未改正例载体/版本验收；不编阈值，不把所有定性词当用户未答问题。 |
| H02 | 既有来源绑定supplement/review及获批PBS澄清/起点/恢复 | 回答绑定准确source/content/review，保留raw/assisted区别及变定义重验；定义不能产生SAT事实。准确未满足定性表示无需新数值定义即可推进。 |
| H03 | T16–T19当前owner/readiness/失数恢复及PBS有界guard采集，区分FALSE/wait/missing | 来源必需日线fact＋guard组合整合；GET不采集/写入，人工不代替可算价格，不重复机会。 |
| H04 | Schema5 准确日线／分钟目标，`d97585a` 的 Schema10 普通正式日线 `REVIEWED_FACT/TRADE_DATE` 加禁买保护隔离路径，以及 `9b9101d` 的确切界面选择器。 | 在必需的真实案例中证明原始 03/04 来源和前驱、当前归属、可信观察及联合验收。保留分钟和其他范围的拒绝。 |
| H05 | 已有离线/浏览器重复求值和有界流程保留人工批准 | 仍缺固定语料自动/人工/未定义/不支持条件数及实际人工步骤测量；逐项解释介入。不宣称普遍零人工，不新遥测/provider活动。 |

五项H整体均开放。适用人工证据仍需真实准确观察；不同同类首/次笔要求与否定事实不能串用。首次review/activation、适用官方/持仓/成本及每次已许可例外批准仍必要，本片不做这些操作。

## TOM-08 — 顺序后续、决定与关闭条件

以下仅是**矩阵独立审核后**供调度方选择的有界放行建议，不授权本写入者继续；尚未实施代码。

| 顺序/类别 | 准确候选路径/范围 | 验证与边界 |
| --- | --- | --- |
| N01 · 可直接文档 | `docs/specifications/monitoring/INVENTORY-plan-condition-automation.md`及对应`.zh-CN.md`，`docs/operations/trade-plan-automation-prompt-supplement.md`及对应`.zh-CN.md`（4） | 有界现在时对账：PAI-14持续guard在PBS澄清下已实现，C7/PAI-S05/PGS-03准确Schema5 UI工程已交付，来源/PMA/语料门禁仍开放。不改历史R48，仅静态双语/链接/状态审计。 |
| N02 · 单独可直接文档 | `tasks/plan-monitor-assurance.md`及对应`.zh-CN.md`；`docs/operations/plan-monitor-assurance.md`及对应`.zh-CN.md`（4） | 仅替代旧持续禁买能力（含PMA-O06）与UI pending表述，链接PBS/R97/T21；保留T13/H/C05及必需原始正例，保留历史里程碑与R48。 |
| N03 · 有界兼容工程候选 | `src/trade_plan_monitor/web/daily_service.py`；`src/trade_plan_monitor/runtime/daily_service.py`；`src/trade_plan_monitor/decision/unified_lifecycle.py`；**新**`tests/integration/test_buy_suspension_reviewed_fact_selection.py`（4） | 独立验证来源必需Schema10**普通OFFICIAL_DAILY_CLOSE / REVIEWED_FACT / TRADE_DATE only**，实际登记/原owner/观察/runtime/signal链，guard clear/unknown/latched及不同准确要求。旧Schema5/旧facts兼容；Schema10人工分钟及其他scope仍拒绝。不预设需改`state/reviewed_fact_authority.py`。先缺支持行为红灯再最小修复，不用用户DB/provider。来源/owner审计后才放行准确diff，本文不代放行。 |
| N04 · 依赖前置验收 | UI配套使用准确`web/src/components/plans/reviewedFactSelection.ts`及聚焦既有测试，另冻<=5路径；完整载体、前序重建、oracle/codec/manifest/grader各自另冻<=5路径子片 | 不整套重建UI，不预定无关`PlanSimulationPanel.vue`修改，其Schema5提醒分类不是selector gate。语料验收前冻准确真值、无损codec/input-output及实际前序；保留T14/T15依赖。 |
| N05 · 后续验收 | 既有T15活动、T21整合、T22最终门禁、T24对账 | T15须T13/T14冻结及实际共享账。PBS后F083未测，历史147不是今天问题数；R140 FAILED与定向修复/PBS通过不是新PMA全量。T20实际事实未收集；用户存储具体只读范围属于独立明确操作决定。 |

N03 实现已进入 `d97585a`，N04 选择器已进入 `9b9101d`。本轮在干净 `71e1f5b` 快照上启用 Windows 本机回环后复跑 N03 集成模块，23 项全部通过，覆盖两套 HTTP profile、禁买保护 clear/unknown/latched、确切归属和观察，以及原有人工分钟及 SIGNAL 拒绝。此前 25 项后端和 75 项前端结果另有记录。H04 整体及原始 03/04 仍待验收。[此前 N03/N04 验收](2026-10-27-plan-monitor-assurance.zh-CN.md#L1269) · [N03 集成](../../tests/integration/test_buy_suspension_reviewed_fact_selection.py)

仅开始N01–N03或保留准确定性人工要求，无需新语义决定。只有**具体变更提案**需要决定：原文没有的数值回踩/站稳/量能/相对算法、第三笔、提醒改自动取消、超出来源必需组合的新manual owner/SIGNAL scope、Schema10公开frozen格式、资源/service/model/budget增加，或实际用户状态操作。已有普通能力＋guard首先是兼容工程问题，不自动是新策略。

只有完整独立真值/来源/边界/表示、实际已审核前序及准确source/config/version可行性全部冻结验证，T13才可关闭。C05另须真实provider必需结果及独立评分，保留原始失败。C07/C08、完整T21/T22/T24及实际安装按各自标准继续开放。本矩阵仅是可审首片，不新增执行PASS。
