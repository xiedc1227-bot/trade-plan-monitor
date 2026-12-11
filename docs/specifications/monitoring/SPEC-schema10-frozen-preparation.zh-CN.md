# Schema10冻结准备：证明映射与契约候选

> 当前准备流程使用与个股无关的输入证据。案例专用紧凑捕获按原始字节只读归档，不授予当前准备或回放权限。
状态：**FROZEN PRIVATE SYNTHETIC CONTRACT — 独立复核PASS；实际准入PENDING**。
日期：2026-11-17，Asia/Shanghai。切片：`PMA-T22-FP01-S01` / `PMA-T22-FP01-S02`。
[英文正式输入](SPEC-schema10-frozen-preparation.md)。

前驱选择澄清`PMA-T22-FP01-S02-C1`：**私有合成澄清已冻结 — S02-C1-R01 PASS；root已接受**。Root于2026-11-17、Asia/Shanghai确认本澄清；原私有契约冻结及实际准入门禁保持不变。

## SFP-01 — 范围与证据层级

本文细化已批准的[PBS-FP-D01 / PBS-FP01–PBS-FP08](SPEC-plan-buy-suspension.zh-CN.md#62-pbs-fp-d01--后续最小冻结准备增补)及[PMA-S09](SPEC-plan-monitor-assurance.zh-CN.md#pma-s09--后续最小schema10冻结准备增补)。准确私有synthetic准备契约已于2026-11-17、Asia/Shanghai通过独立复核并由root冻结。本次冻结仅允许另行派工private synthetic model/codec实现。本文不实现serializer、producer、store、projection或composition adapter；ACTUAL adapter/source/corpus/F083/PMA验收仍PENDING。

三层证据保持分开：

1. **本次已测量**：完整指定原始审计输入可经既有source/canonical JSON容器往返；真实历史补充可由`SourceBoundField`保留；既有合成current-assurance、review-receipt、lineage-placement及guard-state验证器保持边界。
2. **已冻结的private synthetic契约**：下文准确manifest、分离review/lineage文件、canonicalization、hash顺序及受信重读规则已冻结，用于私有model/codec切片。在原契约冻结提交`d97e453c87a724bd57b94430b63318a88a8a0640`时，尚无测试实现此格式；不授予ACTUAL准入。
3. **PENDING**：完整类型化实际03/04载荷、最终prompt/output codec与组装、实际当前审核/前序绑定、实际新格式03冻结/重读、实际04组合及原F083验收。

S01/S02/R2只改本文档对及`tests/unit/test_schema10_preparation_proof_mapping.py`。`build/pma/t22-fp01/s01/`、`build/pma/t22-fp01/s02/`及`build/pma/t22-fp01/s02-r2/`内既有证据不变。冻结登记只改管理状态，并获授权准确三文件本地提交；复用已接受30测，不重复运行。不调用provider、不操作数据库、不启动service、不采行情、不真实review/activate、不通知、不push或部署。PBS验收复用，协调方独立匹配其29/29源码manifest项。历史dispatch元数据不是当前写入者/活动权限。

## SFP-02 — 原始证据与准确身份

| 输入 | 原始UTF-8 SHA256 | 字节/码点 | 含义与边界 |
| --- | --- | --- | --- |
| `tests/fixtures/shengxin_sources/03-20260930-095728.txt` | `ed0addcd166735798111a6a22e9951270a2e4a8b1fc4448d0f49443baf8eb6bc` | 3775 / 1787 | 完整未改03，保留原CRLF。 |
| `tests/fixtures/shengxin_sources/04-20261009-091956.txt` | `e71ab6dbfda744c92358b14ffd1ef8c09b2af13d6a12f6bc2d0e3255ea4f7d2b` | 4203 / 2005 | 完整未改04，普通后继，不是接替/独立计划。 |
| `data/verification/2026-10-17-predecessor-continuity/02-20260928-092555.txt` | `1c88a566aa06a093bbc930154d0193c94c171285a8ac98ff76d746ea45923ed2` | 3236 / 1522 | 带背景02，在第43行追加更早引文；不是未改原始fixture。 |
| 同目录`predecessor-evidence.json` | `995c43311aa4ee77e6bb4881083d342240966ef43b8755a5ce19566b59093420` | 645 / 469 | 历史会话引文，不是当前审核。 |
| 同目录`user-confirmation.json` | `0bfcad1e1c72443ce8ad207aa935beeef027f663770e3c5879554cb90f0a56d8` | 44767 / 42419 | 历史明确回答及完整draft/mapping，不是当前receipt。 |

原始字节按UTF-8解码，哈希或定位跨度前不规范化换行。来源跨度用Unicode码点半开区间`[start,end)`，保留CRLF。`LoopSource.source_hash = SHA256(text.encode('utf-8'))`。`PreparationSource.binding_hash`则对`canonical_json({'domain':'preparation-source-v1','value':source})`求哈希，同时绑定元数据。既有`SourceBoundField.source_hash`实际携带此**binding hash**；来源义务则携带原始文本hash，不能互换。

独立[T13矩阵](../../verification/pma-t13-obligation-matrix-2026-11-16.zh-CN.md)TOM-02/03/05提供34个分类条目及所有关系/剩余阻断。审计ID不是engine obligation hash或stable rule ID。保留每行、每个来源原子及关系；不能把矩阵或来源hash当语义白名单。历史AI fixture整份保留为诊断输入，不是当前正例。

## SFP-03 — 现存owner与证明路线

下表路径相对`src/trade_plan_monitor/`。

| 层次 | 实际owner/验证入口 | 必须保留内容及当前边界 |
| --- | --- | --- |
| 完整原文/时间 | `backtest/loop_input.py::LoopSource`；`backtest/preparation_models.py::PreparationSource` | 准确text、ID、日期、authored/available时间及两个hash。明确effective date提供声明的09:30可用时间，不是实际审核时间。 |
| 原始mapping与补充 | `ai/daily_review.py::DailyMapping`、`DailySupplement`；`ai/update_review.py::SourceBoundField`、`_bound_fields` | 原始/当前path、原source ID/binding hash、candidate content hash、binding、clauses及完整可选supplement。验证器绑定supplement ID/content/path/value，不认证用户操作。 |
| 当前candidate | `ai/update_review.py::BuySuspensionPlanCandidateReview`、`build_initial_review`、`build_update_review` | 仅当前使用的`monitor-loop-candidate-evidence-v2`保留Schema10，明确拒绝`to_preparation_candidate()`。不复用v1，不绕过拒绝。 |
| 更新context | `ai/update_review.py::context_from_review`；`ai/plan_update_extraction.py::PriorPlanEvidence`、`BuySuspensionPlanUpdateContext` | 从无issues前序重建context，仅从`bound.clauses`产生excerpt；snapshot中的值不证明supplement出处或审核。 |
| 当前原文覆盖 | `ai/source_initial_assurance.py::assess_initial_current`；`ai/source_change_composition.py::assess_change_current`；`ai/source_candidate_models.py::SourceCandidateAssurance`；`ai/source_assurance_binding.py::CandidateBinding` | 保留完整准确source assessment、owners、global obligations、prefix、parent、inputs/attempt身份及raw/assisted/human origin。`COMPLETE`仍为`authority_granted=false`；缺已捕获derivation/human receipt继续阻断。 |
| current-plan审核 | `state/source_coverage_authority.py::require_current_coverage(require_review=True)`；`state/source_coverage_values.py::CoverageReviewReceipt` | 将实际server version/review/revision/time与coverage revision/bundle/evidence/source/content/mapping/rules比较。这是可用既有证据路线，不是本次已采03/04证据；不读用户store。 |
| preparation当前审核 | `backtest/preparation_current_assurance.py::require_current_reviewed_preparation`；`preparation_review_assurance_models.py::PreparationReviewAssurance` | 实际record、重算完整proof、原review hash、frozen manifest及原idempotency response必须一致。既有`_manifest(record)`产出旧格式，新Schema10 adapter缺失。 |
| owner与复制leaf | `backtest/preparation_lineage_models.py::LineagePlacement`；`preparation_lineage_authority.py::resolve_creation_lineage`、`_selected`、`_registered_creation`、`_placements` | 保留全部container/leaf binding、revision、proof/review/manifest hash。结构不足以认证：须在受信store复查实际选定owner、creation command/response、current receipt及递归leaf。不能按content相等搜索并发明owner。 |
| 冻结version/schedule | `backtest/plan_schedule.py::LoopPlanVersion`、`ScheduledPlanVersion`、`ScheduledLoopSchedule`；`preparation_review.py::FrozenCollectionItem`、`FrozenPreparedCollection`、`frozen_collection` | 旧整模validator拒绝Schema10。单独旧snapshot union字段可接受native子类；拒绝由完整version validator执行，须保留真实边界。 |
| 组合 | `backtest/plan_library.py::reviewed_entry`、`compose_reviewed_plans`、`_composition_record` | create与compose均复用reviewed_entry：选中owner必须为SINGLE/REVIEWED且无legacy work_claim。检查原文日期顺序、单一asset及首account；current lineage另认证选中owner，与其复制leaf分开。新格式adapter须保留检查，不提升旧格式权限。 |

10月17日回答为`HUMAN_SUPPLEMENT`，ID `user-suspension-20261017`，原path `risk_branches[0].suspension_confirmation_policy`，值`RESUME_FIRST_CLOSE`，`clause_ids`为空。须在`SourceBoundField.supplement`保留完整`DailySupplement`、reason中的实际回答日期及candidate content身份。它不是02原文excerpt，不能回填到03/04可用时间。新item须保留继承的`SourceBoundField`并独立认证原human operation。既有`context_from_review`可携带结果policy值，但**不会为该空clause字段生成`PriorPlanEvidence`**；update assessment须使用保留的base review/supplement及真实human receipt，不能伪造excerpt。历史回答针对普通risk的停牌确认政策，不是PBS持续BUY guard澄清，也不是每日已满足事实。

## SFP-04 — 准确内容与输入契约

独立冻结后的候选owner：`backtest/schema10_preparation_models.py`、`backtest/schema10_preparation_codec.py`，之后单独为`backtest/schema10_preparation_store.py`、`backtest/schema10_preparation_authority.py`。原契约冻结时不交付这些实现；后续私有内容代码验收见[进度报告](../../verification/schema10-frozen-preparation-2026-11-17.zh-CN.md)。这是有限Schema10准备profile，不是通用proof/state平台。

记号： `ID=StableIdentifier`, `Hash=Sha256Hex`, `Rev=strict int[1,9007199254740991]`, `Index=strict int[0,255]`, `Time=LoopTimestamp`, `Text=str[1,2000]`, `JSON=str[2,1048576 UTF-8 bytes]`. `?`表示必填可空； `T[n..m]`是有序tuple。新字段全部必填，新模型不可变/extra-forbid/保留空白/重验嵌套实例/拒绝bool充整数；既有嵌套类型保留准确省略规则。

不可变不只靠frozen=True：嵌套DailyFieldBinding.value / DailySupplement.value的JSON list/dict仍可变。每次hash/序列化/重读前，须经完整typed validation复制、重验嵌套签名及准确交叉绑定，再与实际record/input/operation response独立捕获的expected身份比较规范字节/hash。不得从已变对象重算expected身份或重签变化的嵌套内容。私有codec验收须拒绝单边mutation，也须按原expected hash拒绝双边自洽mutation；不需通用frozen-JSON框架。

### SFP-04A — 三个candidate层次

| 类型 | 准确字段 |
| --- | --- |
| `Schema10Candidate` | `schema_version='schema10-preparation-candidate-v1'`; `payload_kind: INITIAL_RESULT|MATERIALIZED_UPDATE|HUMAN_REVIEW`; `payload_json: JSON`; `validation: VALID|INVALID|UNRESOLVED`; `evidence_hash: Hash`; `issues: str[1,512][0..128]`; `source_revision: Rev`; `source_hash: Hash`; `base_hash: Hash?`. source_hash为binding hash，不含自身hash字段。 |
| `Schema10Item` | `source: PreparationSource`; `source_revision: Rev`; `candidate_revision: Rev`; `candidate: Schema10Candidate`; `mapping: BuySuspensionPlanCandidateReview`; `base_hash: Hash?`; `independent: bool`; `attempts: CollectionPreparationAttempt[0..3]`. |
| `Schema10PreparedItem` | 准确包含上列Schema10Item字段，加上 `version: Schema10PreparedVersion`. 只有有效、无issues、完整证明的item可准备。 |

`payload_json`是规范server payload，**不是provider字节**。INITIAL_RESULT解析为`BuySuspensionPlanExtractionResult`，保留contract/request/provider/model/prompt/source text hash/draft/daily mapping/assumptions/warnings/validation issues/usage/status，使用`plan-buy-suspension-extraction-v1` / `plan-extract-v13`。MATERIALIZED_UPDATE解析为`BuySuspensionMaterializedUpdateCandidate` / `monitor-loop-materialized-update-v2`，保留完整extraction+review。其`BuySuspensionPlanUpdateExtractionResult`保留schema/request/provider/model/prompt/source text hash/source ID/source binding hash/base hash/authored/available/effective date/output/evidence hash/usage/status；output/prompt为`monitor-loop-update-extraction-v2` / `monitor-loop-update-extract-v2`。HUMAN_REVIEW为完整`BuySuspensionPlanCandidateReview` / `monitor-loop-candidate-evidence-v2`，明确是human/server checkpoint，不能由review反造provider output。

全部wrapper字段进入hash：payload kind/JSON、validation、issues、evidence hash、source revision/binding及base。Opaque `PreparationCandidateInput`可存Schema10 JSON；拒绝边界是旧typed转换/整模validator，不是opaque JSON存储。

每次已观察attempt在manifest/record的`inputs`中保留完整不可变`PreparationInputEvidence`；其`candidate_json`等于原wrapper payload_json，candidate/source/index/attempt/hash在人工修正后仍须对应原checkpoint。准确provider JSON为`CoverageInputs.derivation.raw_json`，对未规范化UTF-8字节求hash。保留完整CoverageInputs normalization/initial coverage/derivation/context/stages/issues。必须在排除字段的序列化之前捕获：update result省略source_derivation/derivation_issues/diagnostic；`BuySuspensionPlanExtractionResult`携带coverage/normalization_trace，但没有source_derivation。新initial producer必须在实际provider-response边界保留准确`RawAIResponse.content`，在normalization边界保留规范的`BuySuspensionPlanExtractionOutput` stage；当场构造FULL_DRAFT `SourceDerivationEvidence`，绑定实际原source hash、null context/base及一个SOURCE_NORMALIZED stage，再将现场derivation、既有`extraction_inputs`捕获的coverage/normalization/issues及实际owned source binding组合成完整`CoverageInputs`。仅result的extraction_inputs即使补上source binding也不提供raw derivation。若错过现场捕获，不得事后由序列化result或review反造provider JSON/stage；保持输入缺失及automatic-fidelity阻断。Diagnostic是不可变attempt证据，不是权限。

私有入口 `_extract_schema10_initial_capture` 接收调用方持有的 `PreparationSource`，仅接受 `plan-extract-v13` 且重试配置为零。应用校验前，由调用方的同步回调保留提供方返回的原始 `RawAIResponse`，包括被截断或无效的内容。回调失败即中止捕获。结果失败或缺少规范化轨迹时，无法形成完整 `CoverageInputs`。结果成功时，入口要求报告的尝试次数恰好为一次，并在审核前保留 `SOURCE_NORMALIZED` 阶段。返回响应前的传输失败由调用方处理。 [离线捕获测试](../../../tests/unit/test_schema10_initial_derivation.py)

新initial adapter明确将raw和normalized stage解析为`BuySuspensionPlanExtractionOutput`，比较contract/draft/clauses/bindings/assumptions/warnings，重放normalization并比较完整result/mapping/source。FULL_DRAFT准入恰好一个SOURCE_NORMALIZED stage，context/base为null。既有`_verify_initial_derivation`选择旧`CurrentPlanExtractionOutput`，不能验证v13。Update v2复用`source_derivation_replay.expand_update_with_evidence` / `verify_update_derivation`及准确`BuySuspensionPlanUpdateContext`，保留DELTA_EXPANDED/SOURCE_NORMALIZED/MATERIALIZED及完整重放。不回退v12，不绕过旧to_preparation_candidate。人工辅助不成为自动raw fidelity。

准确hash对应：INITIAL_RESULT的wrapper evidence_hash为build_initial_review(result.draft,result.daily_mapping,source).evidence_hash，MATERIALIZED_UPDATE为materialized.review.evidence_hash，HUMAN_REVIEW为review.evidence_hash。嵌入update extraction evidence仍为SHA256(canonical_json({domain:monitor-loop-update-evidence-v2,source_binding_hash,context,output}).encode())，不变。CandidateBinding.inputs_hash指CoverageInputs.evidence_hash，HumanOperation.original_input_key/hash指PreparationInputEvidence.evidence_key/evidence_hash。CandidateBinding.candidate_hash是当前wrapper，input evidence candidate_hash是原已观察wrapper，不能互换。

> Original 03 历史证据。固定案例的紧凑推导、`INPUT` 注册和 v2 响应格式已退役。现行通用准备路径遵循本节的归属和证据规则。退役证明见[只读归档查询说明](../../operations/stock-specific-archives.zh-CN.md)。

### SFP-04B — 辅助来源、version与manifest

| 类型 | 准确字段 |
| --- | --- |
| `Schema10CurrentPlanAnchor` | `plan_version_id: ID`; `review_id: ID`; `review_revision: Rev`; `coverage_revision: Rev`; `coverage_bundle_hash: Hash`; `coverage_evidence_hash: Hash`; `receipt_hash: Hash`. 仅source-owner锚，不是preparation receipt。 |
| `Schema10AuxiliarySource` | `source: PreparationSource`; `role: HISTORICAL_CONTEXT|HUMAN_CONFIRMATION`; `documents: str[1,1048576 UTF-8 bytes][0..8]`; `legacy_preparation: ReviewedPlanReference?`; `current_plan: Schema10CurrentPlanAnchor?`. 最多一个current路线非null；两者null即仅历史证据。 |
| `Schema10PreparedVersion` | `version_id: ID`; `plan_hash: Hash`; `snapshot: BuySuspensionTradePlan`; `source_hashes: Hash[1..256]`; `evidence_hash: Hash`; `authored_at: Time?`; `authored_date: date?`; `available_at: Time`; `information_cutoff: Time`; `review: LoopPlanReview`; `account_context: LoopAccountContext?`. 无自身hash字段。 |
| `Schema10ScheduleEntry` | `effective_trade_date: date`; `item_index: Index`; `version_hash: Hash`. 不复制snapshot。 |
| `Schema10PreparationManifest` | `schema_version='schema10-preparation-manifest-v1'`; `evidence_class: SYNTHETIC_CONTRACT|ACTUAL_SOURCE`; `preparation_id: ID`; `revision: Rev`; `items: Schema10PreparedItem[1..256]`; `auxiliary_sources: Schema10AuxiliarySource[0..256]`; `inputs: PreparationInputEvidence[0..768]`; `schedule: Schema10ScheduleEntry[1..256]`; `account: LoopAccountInput?`; `account_origin: SOURCE|HUMAN_REVIEW|ABSENT`; `opening_evidence: OpeningAccountFacts?`; `continuity: Schema10ContinuityRecord[0..1000]`; `reviewed_at: Time`; `authority_granted: Literal[False]`. 内容中不放manifest hash/current sidecar。 |

辅助02及其完整引文/10月17日confirmation是原始辅助证据，不是第三个可执行item或current review。继承SourceBoundField须解析到准确item/auxiliary source及独立验证的原owner。新initial bridge只能保留与原owner的value/path/source/clause/supplement完全相等的字段，并保留来源义务/关系；不能将更早证据改成新03声明或豁免完整03覆盖。缺current auxiliary owner阻断依赖的实际准备。空clause supplement不能伪造PriorPlanEvidence。

Source execution availability/version available_at保留声明的来源时间线。Guard从9月30日09:30开始，首收09:35。information_cutoff是实际准备证据截止点<=review时间，可晚于available_at。全部capture/operation/receipt时间<=cutoff。10月17日回答、11月15日澄清与当前review分别保留；历史精确timestamp未知则保持未知，不回填到9月30日。cutoff/已知辅助日期晚于source availability时派生retrospective，不授予execution/replay权限。不把旧information_cutoff<=available_at约束继承到此仅准备类型。

### SFP-04C — 有限的实际DailyRecord连续性

`Schema10ContinuityRecord` 准确包含 `id: ID`, `kind: BUY_SUSPENSION|RISK|SIGNAL|POSITION`, `symbol: AShareSymbol`, `lineage: ID`, `revision: strict int[0,9007199254740991]`, `created_at: str[1,40]`, `updated_at: str[1,40]`, `payload_json: JSON`, kind-selected `payload`, and required nullable `owner_plan_version_id: ID?`, `owner_review_id: ID?`, `owner_content_hash: Hash?`, `owner_source_hash: Hash?`, `owner_rule_id: ID?`. Preserve timestamp strings, parse as aware, require created<=updated<=capture cutoff. Decoded original payload JSON equals complete typed payload in JSON mode, preserving original omissions.

| Kind | typed payload及实际出处 |
| --- | --- |
| BUY_SUSPENSION | `DailyBuySuspensionState`; actual ID equals `buy_suspension_record_id(symbol,owner_plan_version_id)`, metadata lineage original owner; payload owner/review/content/source/definition agree. Record revision is independent, not inside payload. |
| RISK | `DailyRiskState`; retain scope/rule/risk/consumed evidence/payload revision. Full plan/review owner is absent from this type; only actual original record/evaluation/current owner may populate nullable anchors, never nearby item/lineage inference. |
| SIGNAL | `DailySignalState`; retain plan/review/rule/lineage/occurrence/quantities/consumption/basis/payload revision and separate record revision. Present owner fields must agree. |
| POSITION | `DailyPositionState`; preserve initialization/all batches. No cost field. Known cost comes only from actual `LoopAccountInput.lots[].cost_basis_fen` / supplied account owner; missing stays unknown. |

所有record使用manifest资产，原owner可早于schedule。Null anchor保留缺失输入，依赖owner的权限继续阻断。不新增采集或模拟消费。其他已表示kind不得悄悄丢弃：保留完整原source/account文档并拒绝不支持连续性，不宣称完整验收。本有限profile不新增通用state平台。

## SFP-05 — 命令、record与分离权限证据

只按准确新schema_version分派；transport独立提供`command_id: ID`幂等key并匹配preparation ID。旧入口不回退新入口。

| 命令/schema_version | discriminator之外准确字段 |
| --- | --- |
| `Schema10CreateCommand` / `schema10-preparation-create-v1` | `preparation_id: ID`; `source: PreparationSource`; `auxiliary_sources: Schema10AuxiliarySource[0..256]`; `reviewed_base: ReviewedPlanReference?`; `evidence_class: SYNTHETIC_CONTRACT|ACTUAL_SOURCE`. 不因此调用provider。 |
| `Schema10CandidateCommand` / `schema10-preparation-candidate-command-v1` | `preparation_id: ID`; `expected_revision: Rev`; `item_index: Index`; `candidate: Schema10Candidate`; `mapping: BuySuspensionPlanCandidateReview`; `input: PreparationInputEvidence?`; `attempt: CollectionPreparationAttempt?`. 仅owned producer能登记已观察输入。 |
| `Schema10CorrectCommand` / `schema10-preparation-correct-v1` | `preparation_id: ID`; `expected_revision: Rev`; `item_index: Index`; `binding: PreparationItemReview`; `confirmed: Literal[True]` exact bool; `evidence: Text`; `draft: BuySuspensionPlanDraft?`; `mapping: DailyMapping?`; `update: BuySuspensionPlanUpdateExtractionOutput?`. Initial: draft+mapping/null update; dependent: update+mapping/null draft. |
| `Schema10ReviewCommand` / `schema10-preparation-review-command-v1` | `preparation_id: ID`; `expected_revision: Rev`; `items: PreparationItemReview[1..256]`; `confirmed: Literal[True]`; `evidence: Text`; `account: LoopAccountInput?`; `account_origin: SOURCE|HUMAN_REVIEW|ABSENT`; `opening_evidence: OpeningAccountFacts?`; `continuity: Schema10ContinuityRecord[0..1000]`. 不隐含修正policy。 |
| `Schema10ComposeCommand` / `schema10-preparation-compose-v1` | `preparation_id: ID`; `plans: ReviewedPlanReference[1..256]`; `evidence_class: SYNTHETIC_CONTRACT|ACTUAL_SOURCE`. 选择唯一、前序链准确、结果按时间。 |

### SFP-05A — 选定准备归属

对`Schema10CreateCommand.reviewed_base`及每个`Schema10ComposeCommand.plans`引用，只能选择实际当前为REVIEWED且workflow为SINGLE的record。COMPOSITION不能用于任一种选择，即使它有有效manifest/creation lineage或真实复制的version review。这保留既有`backtest/plan_library.py::reviewed_entry`（create_single_preparation与compose_reviewed_plans共用）及`preparation_lineage_authority.py::_selected`，不是新策略或范围决定。其中legacy `work_claim`排除属于后续trusted-store并发检查；不得给新command/record增加work_claim字段，本澄清也不实现selector。

受信选择必须按SFP-06认证选中SINGLE容器自身的正`review_revision`、显式declaration、准确manifest/reference hash、当前REVIEW receipt、完整current proof及原operation/response。`LineagePlacement.owner_binding`指向该选中容器及准确item；`owner_revision`及`owner_review_revision`是其实际revision，且`owner_review_revision>=1`。`owner_review_hash`等于选中容器经认证的自身REVIEW receipt evidence_hash，不能用原declaration hash或复制leaf receipt替代。`owner_manifest_hash`及`owner_proof_hash`也绑定同一owner。另行递归解析并认证leaf binding/hash；leaf证据不能代替选中容器自身审核，也不能使不合格容器获得被选择资格。

COMPOSITION结果继续按既有workflow分支保持review=null/review_revision=0且无自身REVIEW receipt。不得伪造revision0 receipt、派生显式declaration，或选其leaf冒充被引用owner。普通03→04仍可实现：独立将03作为SINGLE review/freeze/trusted-reread，再将04作为其dependent SINGLE创建／审核，最后选择这两个实际SINGLE owner组合。实际原文前置继续UNBOUND直至另行证明；synthetic type工作不要求先有该实际链。

| 类型 | 准确字段 |
| --- | --- |
| `Schema10RecordItem` | `source: PreparationSource`; `source_revision: Rev`; `candidate_revision: strict int[0,9007199254740991]`; `candidate: Schema10Candidate?`; `mapping: BuySuspensionPlanCandidateReview?`; `base_hash: Hash?`; `independent: bool`; `attempts: CollectionPreparationAttempt[0..3]`; `status: DRAFT|CANDIDATE|FAILED`. Revision0当且仅当candidate/mapping都null。 |
| `Schema10ReviewDeclaration` | `items: PreparationItemReview[1..256]`; `confirmed: Literal[True]`; `evidence: Text`; `reviewed_at: Time`. 仅SINGLE的原显式human review，不是current receipt；COMPOSITION不派生declaration。 |
| `Schema10PreparationRecord` | `schema_version='schema10-preparation-record-v1'`; `preparation_id: ID`; `revision: Rev`; `workflow: SINGLE|COMPOSITION`; `evidence_class: SYNTHETIC_CONTRACT|ACTUAL_SOURCE`; `reviewed_base: ReviewedPlanReference?`; `items: Schema10RecordItem[1..256]`; `auxiliary_sources: Schema10AuxiliarySource[0..256]`; `inputs: PreparationInputEvidence[0..768]`; `status: DRAFT|CANDIDATE|REVIEWED|FAILED`; `review_revision: strict int[0,9007199254740991]`; `review: Schema10ReviewDeclaration?`; `manifest: Schema10PreparationManifest?`; `created_at: Time`; `updated_at: Time`. 无最终sidecar pointer。 |
| `Schema10OperationResponse` | `schema_version='schema10-preparation-response-v1'`; `operation: CREATE_SINGLE|PUT_CANDIDATE|CORRECT_ITEM|REVIEW_AND_FREEZE|COMPOSE_REVIEWED`; `command_id: ID`; `request_hash: Hash`; `record: Schema10PreparationRecord`. 无最终proof/receipt/lineage引用。 |

后续版本化存储沿既有preparation事务/幂等/不可变证据边界，使用固定专用表`schema10_preparation(preparation_id,document_json)`、`schema10_preparation_idempotency(command_id,request_hash,command_json,response_json)`、`schema10_preparation_evidence(evidence_key,preparation_id,kind,payload_json,evidence_hash)`，metadata domain为`schema10-preparation-store-v1`。Kind限定INPUT/HUMAN_OPERATION/REVIEW/LINEAGE，不是可扩展registry。后续初始化/migration须另片实现，不在读取时升级，不迁移用户DB。旧lookup/listing/decoder不变。

`Schema10HumanOperation` / 版本 `schema10-preparation-human-operation-v1` 准确字段： `kind='HUMAN_OPERATION'`; `operation: CORRECT_ITEM|REVIEW_AND_FREEZE`; `preparation_id: ID`; `item_index: Index`; `source: PreparationSource`; `source_revision: Rev`; `before_revision: Rev`; `after_revision: Rev`; `before_candidate_revision: Rev`; `before_candidate_hash: Hash`; `before_evidence_hash: Hash`; `after_candidate_revision: Rev`; `after_candidate_hash: Hash`; `after_evidence_hash: Hash`; `attempt_id: ID?`; `original_input_state: PRESENT|MISSING`; `original_input_key: Hash?`; `original_input_hash: Hash?`; `original_candidate: Schema10Candidate`; `original_candidate_revision: Rev`; `command_json: JSON`; `resolved_draft: BuySuspensionPlanDraft`; `resolved_mapping: DailyMapping`; `resolved_update: BuySuspensionPlanUpdateExtractionOutput?`; `resolved_review: BuySuspensionPlanCandidateReview`; `assessment_binding: CandidateBinding`; `prefix: PrefixAssuranceRef[0..256]`; `prefix_hash: Hash`; `parent_hash: Hash?`; `independent: bool`; `final_frozen_hash: Hash?`; `previous_human_ref: Hash?`; `command_id: ID`; `command_request_hash: Hash`; `after_record_hash: Hash`; `created_at: Time`; `authority_granted: Literal[False]`; `evidence_key: Hash`; `evidence_hash: Hash`.

after_record_hash绑定完整operation response。Correction将record/candidate revision增加1；review将record/review revision增加1，candidate不变。PRESENT要求准确原input key/hash/attempt；MISSING的key/hash为null，不发明已观察输入。首operation保留实际原checkpoint；后续保留checkpoint+previous_human_ref。Review绑定final manifest hash，correction用null。Resolved source/mapping/review/content/prefix/parent及实际command/response必须相符。既有PreparationHumanOperation/human函数硬分派旧类型，native字段接受不足；必须新typed适配。

新human adapter对initial复用`assess_source_coverage(origin='HUMAN')`和SourceCandidateAssurance owner字段；update复用`analyze_source_changes`、`HumanSourceChangeAssessment`、`compose_source_change_assurance`。只替换旧operation/wrapper转换检查，保留所有semantic/parent/owner blocker。Human owner绑定已registered新operation hash，auxiliary BASE owner保留原证据。Current-plan source anchor经实际`require_current_coverage(require_review=True)`解析得到`PlanVersionDetailsRecord`、`StoredCoverage`、`CoverageReviewReceipt`及原`DailyHumanSupplementState` / review record。补充登记用`daily-human-supplements-v1(symbol,content_hash)`、准确完整list及source obligation。它不是新preparation operation/receipt，本片不做current-plan审核。

`Schema10ReviewReceipt` / 版本 `schema10-preparation-review-v1`: `kind='REVIEW'`; `preparation_id: ID`; `command_id: ID`; `command_request_hash: Hash`; `response_hash: Hash`; `previous_revision: Rev`; `reviewed_revision: Rev`; `review_revision: Rev`; `original_review_hash: Hash`; `frozen_manifest_hash: Hash`; `proofs: SourceCandidateAssurance[1..256]`; `created_at: Time`; `authority_granted: Literal[False]`; `evidence_key: Hash`; `evidence_hash: Hash`. 绑定实际command/response/原review/新manifest/完整准确有序prefix，不能迁移/重签旧receipt。

`Schema10Lineage` / 版本 `schema10-preparation-lineage-v1`: `kind='LINEAGE'`; `operation: CREATE_SINGLE|COMPOSE_REVIEWED`; `preparation_id: ID`; `command_id: ID`; `command_request_hash: Hash`; `command_json: JSON`; `created_revision: Literal[1]`; `creation_response_hash: Hash`; `selection_order: Index[1..256]`; `placements: LineagePlacement[1..256]`; `created_at: Time`; `authority_granted: Literal[False]`; `evidence_key: Hash`; `evidence_hash: Hash`. 仅解码新create/compose command。

| 工作流 | 必需证据/复制内容 |
| --- | --- |
| 无base的初始SINGLE | 不含lineage；auxiliary owner不是选定preparation parent。SINGLE REVIEWED当且仅当显式declaration+manifest且review_revision>0，由其新REVIEW receipt/逐item完整proof认证。只有此情况允许缺lineage。 |
| 带base的SINGLE | 创建时必须CREATE_SINGLE LINEAGE：完整准确parent prefix加一个nonindependent tail，selection_order=(0,)。保留复制item/input/auxiliary/account/continuity，tail base为前wrapper hash。其SINGLE REVIEWED条件除creation lineage外，还要求显式declaration+manifest/review_revision>0及覆盖全proof的新REVIEW receipt。 |
| COMPOSITION | REVIEWED当且仅当manifest加真实COMPOSE_REVIEWED lineage；review=null，review_revision=0。不新增HUMAN_OPERATION或REVIEW receipt/declaration。所选SINGLE当前已审/受信重读且前序链准确。复制各selected末entry并保留各parent version原review不变，经lineage保留完整source/proof依赖。Manifest reviewed_at为组合核验时间，不是新human-review时间。Selection全排列，每output item一placement。保留首account/已表示连续性，不reset consumption。 |

旧`backtest/plan_library.py::_composition_record`为旧carrier自动构造CollectionPreparationReview。新COMPOSITION分支不照搬该旧review要求，不制造派生显式declaration；既有旧格式/行为保持不变。

## SFP-06 — Canonical/hash DAG、重读与不变量

`C(v)=backtest.canonical.canonical_json(v).encode('utf-8')`；`H(d,v)=SHA256(d.encode('utf-8')+b'\0'+C(v))`。新文件用C，无BOM/换行；拒绝重复key/非有限值/float/额外字段/未知或缺version/非规范字节。Canonical helper要求aware datetime并**保留所给offset**；typed Time要求显式+08:00。规范datetime含六位小数。既有Decimal/UUID/enum/date/string规则不变。嵌套已签模型保留准确`daily_hash(version,model_dump(mode='json',exclude={'evidence_hash'}))`，外层序列化不得用Python-mode重签。

| 身份 | 准确原像 |
| --- | --- |
| Source/binding/native plan-content | Existing raw source SHA256, PreparationSource.binding_hash, plan_sha256/daily_plan_content_sha256 unchanged. |
| New candidate/version/manifest | `H('schema10-preparation-candidate-v1',candidate)` / `H('schema10-prepared-version-v1',version)` / `H('schema10-preparation-manifest-v1',manifest)`; no self-hash field. |
| Request/response/original review | `H('schema10-preparation-command-v1',{'operation':operation,'preparation_id':ID,'payload':command})`; `H('schema10-preparation-response-v1',full_response)`; `H('schema10-preparation-original-review-v1',record.review)`. Command ID单独匹配真实幂等slot。Original-review原像仅用于具有非null显式declaration的SINGLE；COMPOSITION不计算该hash，也不以null/派生review替代。 |
| Human/review/lineage keys | `daily_hash('schema10-preparation-human-key-v1',{preparation_id,item_index,after_revision})`; `daily_hash('schema10-preparation-review-key-v1',{preparation_id,review_revision})`; `daily_hash('schema10-preparation-lineage-key-v1',{preparation_id})`. Braces mean objects with exact named keys. |
| New sidecar evidence | `daily_hash(exact_new_version,sidecar.model_dump(mode='json',exclude={'evidence_hash'}))`; creation_response_hash uses full concrete creation response and response domain above. |

SINGLE审核的无循环顺序：原input/checkpoint → candidate/mapping → manifest内容 → record core/response → 人工时HUMAN_OPERATION → 重算proof → REVIEW receipt。带base的CREATE_SINGLE另以creation LINEAGE绑定已验证parent/current receipt及其准确creation response；无base创建不含lineage。COMPOSITION顺序：独立受信重读selected parent → 保留各parent原version review的复制manifest内容 → review=null/review_revision=0的record core及creation response → 真实COMPOSE_REVIEWED LINEAGE → 已验证proof alias。不生成HUMAN_OPERATION、显式declaration、original-review hash或新REVIEW receipt。Lineage存于response旁边，不放入response。Record/response/必要sidecar原子提交。重读按workflow分派：SINGLE须当前REVIEW receipt（有base还须creation lineage）；COMPOSITION核验lineage/选定current parent，不能请求自身revision0的review slot。Projection在提交后暴露core hash外ref；envelope checksum不授予权限。

受信接口共用一个transaction-local server connection：`read_schema10_record(preparation_id)->Schema10PreparationRecord`；`read_schema10_operation(command_id)->(typed_command,Schema10OperationResponse)`；`read_schema10_input(preparation_id,item_index,attempt_id)->PreparationInputEvidence|None`；`read_schema10_human(preparation_id,item_index,after_revision)->Schema10HumanOperation|None`；`read_schema10_review(preparation_id,review_revision)->Schema10ReviewReceipt|None`；`read_schema10_lineage(preparation_id)->Schema10Lineage|None`。`reread_schema10(preparation_id,expected_manifest_hash,context)`在全部比较后返回manifest+已验证review/lineage+完整SourceCandidateAssurance tuple。Synthetic模式不能满足ACTUAL_SOURCE。Auxiliary legacy resolver经既有require_current_reviewed_preparation返回实际CollectionPreparationRecord、旧frozen manifest及已验证PreparationReviewAssurance/lineage；current-plan resolver在实际当前检查后返回准确SFP-05类型。缺失/过期/替换事实即使自洽重hash也拒绝。不许调用方自选信任根/按content相等找owner；保留拒绝字节/诊断。已审核 `ACTUAL_SOURCE` 记录的完整受信复读和下游实际来源适配仍待完成。

私有入口 `register_actual_initial_operation` 接受 `CREATE_SINGLE`，创建一份独立且无基准和辅助来源的 `ACTUAL_SOURCE` 草稿。随后可接受一次 `PUT_CANDIDATE`，要求 v13 尝试成功，并提供确切的 `PreparationInputEvidence` 和独立保留的 `InitialDerivationCheckpoint`。入口在调用方事务内核对请求和响应哈希，验证捕获的 `FULL_DRAFT` 证据，原子登记候选操作、记录和不可变 `INPUT`。完全一致的重试返回已登记响应。一个尝试 UUID 只能归属一份实际准备记录。覆盖受阻时保留全部阻断项，候选不可标记为 `VALID`。

`read_actual_initial_input` 在调用方的同一份读取快照中选择已登记候选及其 `INPUT`，并依据独立检查点复核。`regenerate_actual_initial_assurance` 按相同的归属查询和重放路径重建 `SourceCandidateAssurance`，保留重放确认的 `BLOCKED` 结果和未解决义务。两个读取入口均零行写入。检查点绑定完整输入证据哈希，`CandidateBinding.inputs_hash` 标识其内部覆盖输入。实际提供方身份及审核准入仍需独立证据。 [隔离登记测试](../../../tests/integration/test_schema10_registered_derivation.py)

私有离线编码器 `_encode_actual_initial_review` 校验一份独立 `ACTUAL_SOURCE` `SINGLE` 的首次自动审核。准备修订须从 2 到 3，审核修订须从 0 到 1，且来源和候选修订保持为 1。成功尝试、原始 `INITIAL_RESULT` 和已登记 `INPUT` 均绑定同一份准备记录、来源和候选。编码器核对独立保留的变更前记录字节、命令和响应哈希、以及回执键和哈希。候选须为 `VALID`，记录的覆盖须完整，独立重建的自动证明须逐字节符合规范编码并且没有复用引用。证明必须保留全部已记录义务及字段路径。回执绑定操作、原始声明和清单，在内存中以规范字节返回。实际审核验收另需认证提供方身份、登记审核、以及受信复读当前已审核记录。 [离线审核编码测试](../../../tests/unit/test_schema10_preparation_codec.py)

私有 `reread_synthetic_initial_review(reference)` 核对无辅助来源的独立当前 `SINGLE`/`REVIEWED` 记录。在调用方已有事务内，通过单份快照选择确切 manifest、登记审核操作和回执。重建完整证明组，并逐字节比对其规范表示与回执。此入口保持现有事务且零行写入。它拒绝依赖型 `SINGLE`、`COMPOSITION`、`ACTUAL_SOURCE`、缺失或替换的归属以及重算哈希的残缺证明。 [私有存储](../../../src/trade_plan_monitor/backtest/schema10_preparation_store.py#L638)

私有 `reread_synthetic_dependent_review(reference)` 对当前合成依赖型 `SINGLE`/`REVIEWED` 沿用相同的事务和确切引用要求，并核对其自身的 `CREATE_SINGLE` 谱系。它要求确切的已审核祖先链且不含辅助来源，重建父证明和子记录的继承前缀与尾项，再与相应当前登记回执逐字节比对完整证明组。事务保持打开，读取零行写入。初始记录继续使用单独的初始入口。 [依赖型审核回归](../../../tests/integration/test_schema10_registered_derivation.py)

私有 `reread_synthetic_composition_review(reference)` 在同一个调用方事务内核验确切的合成 `COMPOSITION` 及登记的 `COMPOSE_REVIEWED` 谱系。它重建每个所选 `SINGLE` 归属方的证明，将所选尾项的证明按经认证的输出顺序放入组合，并保留原归属方和回执身份。首项必须独立，每个依赖项绑定组合中的上一项证明。组合自身审核为空，`review_revision=0`。读取要求链中没有辅助来源，并且零行写入。 [组合审核回归](../../../tests/integration/test_schema10_registered_derivation.py)

独立的旧版辅助来源解析器在调用方事务内核验确切的当前 `SINGLE`/`REVIEWED` 归属方及其回执。引文必须与原文匹配，并由引文区间内完整且已证明的子句连续覆盖。登记的人工确认命令按文档精确匹配。请求字段已独立核验时，文档列表可以为空。后续使用时还须核验这些字段与候选的确切关系。 [旧版辅助来源解析器](../../../src/trade_plan_monitor/backtest/schema10_preparation_authority.py)

私有 `resolve_current_plan_anchor` 核验 `Schema10CurrentPlanAnchor` 的全部 7 项字段，并返回相应的当前 `PlanVersionDetailsRecord`、`StoredCoverage` 和 `CoverageReviewReceipt`。调用方提供已登记在单一绑定状态库 UoW 内的确切连接，并持有活动 SQLite 原生事务。读取关闭自动刷写，刷新确切的存储归属方，并复用既有当前覆盖与审核核验。调用方事务保持开启，读取零写入。连接核验使用仓库锁定的 SQLAlchemy 2.0.52 的连接登记元数据。原始 `PreparationSource` 身份和时间、引文、人答归属、继承使用和跨库绑定仍需单独证据。 [锚点核验入口](../../../src/trade_plan_monitor/backtest/schema10_preparation_authority.py#L56)

私有 `resolve_current_plan_source_identity` 在锚点读取基础上，精确核对关联的状态库 `PlanSource.id` 和原文的 UTF-8 字节。调用方提供 `expected_state_source_id` 和 `expected_source_bytes`。字节相同的另一条本地来源、替换版本后的锚点或任何字节变化均返回 `SOURCE_COVERAGE_STALE`。读取保持已有事务开启且零行写入。原生提取及其覆盖输入未保存原始 `PreparationSource` ID 或时间绑定。`PlanSource.created_at` 记录导入时间。该路径的来源 `authored_at`、`available_at` 和 `effective_trade_date` 仍为未知。旧版已审核归属方精确比对来源及其三项原始时间字段，包括已保存的空值。 [定向测试](../../../tests/integration/test_schema10_auxiliary_authority.py)

私有 `resolve_current_plan_extraction_input` 在同一个状态库事务内，按已核验版本登记的 `extraction_id` 查找其原生提取记录、登记投影和输入槽位。登记的提取记录、原始输入、当前覆盖输入和审核回执的原文哈希必须一致。支持正常版本分配时重建的覆盖输入。原生提取没有原始来源时间绑定。这一路径上的任一 `source_binding_hash` 被填入时，读取会拒绝该声明，原始时间保留为未知。测试覆盖两处输入的非空哈希相同且当前回执有效的情况。

回执绑定 `StoredCoverage.evidence_hash`，覆盖包哈希再绑定输入及其中可选的 `source_binding_hash`，后者绑定 `PreparationSource` 的内容。两个分别通过审核的旧版准备实例可以共享该内容，包括时间和空值，同时拥有各自的准备 ID、清单和审核证明。实际跨库绑定仍需受信登记，将确切的旧版归属方及其原始输入与当前回执配对，并明确两个快照的一致性条件。 [跨库边界测试](../../../tests/integration/test_schema10_auxiliary_authority.py)

私有 `resolve_legacy_auxiliary_input` 先认证确切的旧制已审核尾项，再按证明登记的 `preparation_id`、`item_index` 和 `attempt_id` 解析原始输入。输入载体、规范证据键和哈希、覆盖输入哈希及来源绑定均与登记归属比对。原始输入缺失的旧制已审核记录仍可使用既有辅助来源解析入口。此原始输入读取要求输入实际存在。

隔离配对测试在登记时固定预期坐标，将状态库当前版本和审核回执，与旧库准备记录修订、冻结清单、审核证明、选中尾项证明、确切原始输入槽位与载体，以及来源绑定配对。在读取任何一侧归属前，先在状态库执行 `BEGIN IMMEDIATE`，再在旧库执行 `BEGIN IMMEDIATE`。两个写入锁提供共同稳定窗口。竞争写入连接收到 `SQLITE_BUSY`，第二把锁获取失败会释放第一把锁，且不会返回配对。跨过一次提交的两个独立延迟读可以分别通过。稳定窗口只覆盖双锁同时持有的期间。登记器位于隔离测试内，实际跨库准入仍需受信的服务端登记。 [定向测试](../../../tests/integration/test_schema10_auxiliary_authority.py)

私有 `Schema10AuxiliaryPairing` 服务配置两份不同且已存在的 SQLite 文件。显式调用 `install()` 会在状态库创建仅可追加的 `schema10_auxiliary_pairing` 表，并核验不可变约束。表内保存证据坐标的规范编码及其摘要。

`register(pair_id, current_plan, legacy_preparation)` 先取得状态库写入锁，再取得旧库写入锁。两把锁均持有时读取指定的当前回执与旧库确切原始输入，固定准备记录修订、清单、审核和证明哈希、原始输入槽位及哈希和来源绑定。登记只在状态库提交，提交时旧库锁仍在持有。同一份当前证据重试返回同一登记。同一编号换配对会被拒绝。`reread(pair_id)` 在同样的双锁内加载已登记引用，重新解析两侧归属并比对全部登记证据。重读零行写入。过期回执、替换或损坏的证据及缺失输入均会被拒绝。原有的空时间保持为空。 [服务实现](../../../src/trade_plan_monitor/backtest/schema10_auxiliary_pairing.py) · [隔离测试](../../../tests/integration/test_schema10_auxiliary_pairing.py)

私有 `Schema10PairedInitialReviewReader` 接收服务端选定的 `pair_id`、确切的预期 `Schema10CurrentPlanAnchor` 和确切的 Schema10 `ReviewedPlanReference`。它在持有状态库和旧库写入锁时重核持久登记的两侧证据，再对已配置的 Schema10 准备库开启新连接，在选择记录前取得 `BEGIN IMMEDIATE`。在重新生成完整 Schema10 证明并与本地登记回执比对期间，两把配对锁持续持有，三份快照因此具有共同稳定窗口。

此入口覆盖 `SYNTHETIC_CONTRACT` 模式下的独立初始 `SINGLE`/`REVIEWED` 记录，要求一个旧制 `HISTORICAL_CONTEXT` 辅助来源且文档列表为空。读取核对完整当前锚点、确切的旧制准备记录与清单、辅助来源 ID 与绑定哈希。候选证明使用自身来源，继承字段仍不获证明。操作零行写入，保留来源的空时间。实际来源准入、继承字段、依赖型审核和组合仍需单独证据和实现。 [配对读取入口](../../../src/trade_plan_monitor/backtest/schema10_auxiliary_pairing.py) · [隔离测试](../../../tests/integration/test_schema10_auxiliary_paired_reread.py)

私有 `Schema10PairedDependentReviewReader` 共用同一持锁读取窗口，核验恰有一个独立已审核父项和一个物化 v2 尾项的合成直接继承记录。子项必须逐字保留父项唯一且文档列表为空的 `HISTORICAL_CONTEXT` 辅助记录。读取在使用前核对确切的当前配对锚点及旧库引用。3 把锁同时持有时，读取沿所选 `CREATE_SINGLE` 谱系定位确切的当前父项并重建其证明。子项复制的前缀别名须与父项回执及清单一致，尾项的父证明哈希须绑定此别名。重新生成的完整证明组须与子项当前回执完全一致。`BASE` 字段归属须解析至实际父项来源，各项证明来源与字段归属均须指向允许的父项或尾项来源。辅助上下文不参与字段证明。读取保留原有的空时间，零行写入。 [重读入口](../../../src/trade_plan_monitor/backtest/schema10_auxiliary_pairing.py) · [隔离测试](../../../tests/integration/test_schema10_auxiliary_paired_reread.py)

私有 `Schema10PairedCompositionReviewReader` 共用 3 库持锁窗口。登记的 `COMPOSE_REVIEWED` 谱系按输出顺序须恰好选中 2 个已审核 `SINGLE` 归属记录，依次为独立初始项及其确切 v2 直接后继。两项归属记录及组合必须携带同一条文档列表为空的 `HISTORICAL_CONTEXT` 辅助引用。3 把锁同时持有时，读取核验当前配对和确切当前锚点，依照各选中项自己的当前回执和清单重建证明，再按登记顺序重建输出别名。第二项别名以第一项别名为父证明。`BASE` 继承归属解析到实际初始来源。辅助上下文不参与字段证明。组合的 `review_revision=0`，没有自己的审核回执。重读零行写入，保留未知时间，覆盖隔离的 `SYNTHETIC_CONTRACT` 证据。现有未配对入口拒绝同一含辅助来源的组合。 [配对入口](../../../src/trade_plan_monitor/backtest/schema10_auxiliary_pairing.py) · [隔离验证](../../../tests/integration/test_schema10_auxiliary_paired_reread.py)

交叉不变量：

- 每个选中reviewed_base/plans owner须满足SFP-05A：实际当前SINGLE/REVIEWED、自身正review revision及经认证REVIEW/manifest/proof。COMPOSITION或复制leaf证据不能满足该owner条件，不得在revision0伪造自身review。
- Items/auxiliaries的source ID唯一；item symbol/market相同。Wrapper source revision/binding/base等于item；mapping source ID/binding/availability等于source。Mapped draft等于version snapshot转换；native plan/content/review/evidence一致。每个原bound source/clause/span/path/value/supplement都对完整source及准确owner重验。
- 每item恰一proof且顺序相同；binding preparation/index/source/candidate/review/input/attempt/revision/independent对应实际checkpoint。Prefix等于全部前序proof。Independent parent为null；dependent parent为紧邻前proof/candidate。既有nested0..511的index在新consumer/binding/input/placement中必须0..255且小于实际新item数量；原legacy leaf index保留已验证原范围，不能当consumer index。
- 初始base为null；dependent tail base等于前wrapper hash。Copied prefix不可变。Correction增加tail candidate/record，失效review/manifest/依赖工作，不改source。REVIEW要求VALID/无issues candidate、完整mapping/COMPLETE current proof/准确origin。对SINGLE，REVIEWED当且仅当显式declaration+manifest非null/review_revision>0并有新REVIEW receipt；其他SINGLE status两者null/review_revision0。对COMPOSITION，REVIEWED当且仅当manifest加真实COMPOSE_REVIEWED lineage，review=null/review_revision=0，不新增HUMAN_OPERATION/REVIEW receipt；复制version保留原review，manifest.reviewed_at记录组合核验。Version ID为`schema10-prepared-`加`H('schema10-prepared-version-id-v1',{'source_id':source.source_id,'source_binding_hash':source.binding_hash,'candidate_hash':candidate_hash,'reviewed_at':version.review.reviewed_at})`；information_cutoff等于该review时间，authored_at等于source.authored_at，authored_date为其日期或null。复制version保留准确原身份/时间。
- Schedule数量=item数量，index为0..n-1，date/version hash准确等于item，日期严格递增。已知source authored/availability不倒退。Version review时间<=manifest review；本次直接新审entry用当前时间，复制entry保留原时间。source_hashes先自身binding再按首次出现序保留继承binding一次；account-context rule存在。来源时间线和更晚cutoff分开。
- ABSENT当且仅当account null，此时opening evidence null，不推断已知inventory/cash/cost。SOURCE要求account+经source验证opening evidence及`_source_account`确定性等价。HUMAN_REVIEW要求显式command account/evidence；非null原source opening evidence仍重验。Unknown保持unknown。Composition保留首account/全部已表示连续性；仅同ID/revision且字节相同可去重，冲突拒绝。不reset account/consumption。
- Guard严格完整5m<2420，保留原owner/起点`2026-09-30T09:30:00+08:00`、首收`2026-09-30T09:35:00+08:00`及计划全部后续BUY暂停。缺失/跨日/反弹/重启/文件名/独立或接替改标均不能clear。保留03 GTE2599/04 GT2599、后续回踩、继承首笔量能/相对强弱硬AND、实际完成后首100/次100、末100不授予第三笔、真实更早risk/旧持仓scope。

复制parent input保留原preparation_id/item_index/attempt身份和evidence key，经准确LineagePlacement owner解析；只移动consumer binding。0..255 consumer边界不能改写原0..511 evidence index。子SINGLE审核必须使用准确parent account/origin/opening evidence并保留parent continuity；子尚无manifest时由reviewed_base+creation lineage提供。

| 限额 | 准确计量/拒绝 |
| --- | --- |
| Source | 单text150000码点，全部item/auxiliary text+document共8MiB UTF-8；items1..256，auxiliaries0..256。 |
| Embedded candidate/command/raw/context/stage | 单document1048576 UTF-8字节；depth64/nodes10000，root depth1，每container/value计1，key不计。参考既有PreparationCandidateInput遍历；嵌入JSON独立decode/检查。 |
| Derivation/input/proof | 既有document1MiB，stage<=8，derivation共8MiB；input/proof8MiB，嵌套更小界限保留。 |
| New record/manifest/response/sidecar | 单文件完整canonical UTF-8为8MiB，outer depth64/nodes10000，使用相同root/value计量。嵌入JSON string外层计1后独立decode。完整形状超限即拒绝，不截断、不提高provider资源。 |
| Parent graph | 既有CurrentAssuranceContext active depth256/每事务512个不同preparation ID；cycle拒绝，计实际解析ID而非重复cache hit。Auxiliary owner读共用context，无global cache。 |

字节/node原像彼此独立：provider raw/context/stage及candidate payload各按嵌入文档单独检查；新本地record/manifest/response/sidecar按该单个文件计量，不按完整transport inspection archive计量。本地outer10000-node是独立codec限额，不是声称provider raw限制适用于package。Whole inspection计量仅为诊断。

## SFP-07 — 实验与完整合成形状

S01完整八输入archive为126512规范码点/135556字节，SHA256 `d8e1b04a04e90aa5f1d68ee0117b750a70775d7dfe2565dfe94fb9f0dd7350b4`，**不是最终压缩wire下界**。改名archive测试保留每个原检查。S01首轮13 PASS/1 FAIL及修正14/15 PASS保留；最终15 PASS/exit0/3.16s，独立reviewer15 PASS/3.03s。S02 baseline保留准确三份S01文件。

S02纯实验覆盖wrapper字段/hash、被排除v2 derivation捕获、四种DailyRecord元数据/payload、Schema10 HUMAN StoredCoverage/CoverageReviewReceipt/DailyHumanSupplementState兼容与持久化legacy human拒绝，以及v13 FULL_DRAFT表示与准确缺失旧initial dispatch。首次扩展27 PASS/1 FAIL是native字段适配器假设错误，不是业务RED；修正为整份持久化decode。Normalization前置及相同direct Legacy/helper schema错误定位v13 dispatch拒绝。

已测检查形状：791676 UTF-8字节/791316码点/8032 nodes/depth12；manifest preview321385字节/2809 nodes/depth11。这是完整合成样本，不是实际原文或provider限额声明。

S02 `synthetic-shape-final-measurement.json`保留完整candidate检查形状：record/全部manifest-content字段/wrapper/mapping/version/inputs/normalization/有限record元数据/分离proof slot。仅既有typed component+普通字段形状mapping，不实现新codec/validator。明确保留BLOCKED proof/null未registered receipt，完整检查形状不是可准入冻结正例。文件/handoff记录准确字节/node/hash，不代造实际03/04 current证据。

S02最终focused验证：`pytest-04.log/xml`，30 PASS，exit0，3.37s；Ruff/AST/双语标识-code-number-link/UTF-8空白/受保护hash记录在最终handoff。嵌套JSON mutation实验证明frozen模型仍需独立expected hash，不能静默重签。

实际最终typed载荷与最终prompt/output codec/50000 input/4096 output/30s继续PENDING。存储测量/JSON往返不是provider prompt/output/全链证据，离线200000不是生产限额。不估token、不调provider、不声称timeout PASS。

## SFP-08 — 实际UNBOUND与受保护关卡

| 实际证据 | 状态 |
| --- | --- |
| Complete03/04 current candidate/mapping/coverage/derivation | UNBOUND |
| Exact plan/version/content/source/current-review/revision/time/receipt/new manifest | UNBOUND |
| Historical02 answer's currently authenticated original operation/owner | UNBOUND; historical meaning recovered, no new answer requested. |
| Earlier risk stable ID/scope; first100 stable ID/actual consumption | UNBOUND |
| New-format03 review/freeze/reread; actual04 lineage | UNBOUND |
| Runtime record/proof/revision/consumption/holdings/cost | 未采集；保留实际表示内容，缺失不等于CLEAR/unused/zero/known。 |

PBS复用不重做。N03因环境阻断，无业务RED/GREEN；保留测试未改，FACT422不改409。历史F083147/R140 FAILED保持历史。PMA-T13/T14/T15/T20/T21/T22/T24、H01–H05、C05/C07/C08仍开放。保留独立12例真值/共用48物理尝试/零自动重试，历史0/48不是原子账。不做provider/用户DB/WAL/default service/activation/market/notification/real extraction/push。本次冻结仅授权准确三文件本地stage/commit。公共dataset/run/execution replay仍拒绝Schema10；获批新preparation/projection/composition仅在自身前置通过后准入。

## SFP-09 — 审核结论与实施顺序

独立复核链：S01审计交付接受、契约冻结暂缓；S02审计/30测接受，private P1-2/P1-4闭合；S02-R2-R01 PASS闭合剩余P1-1捕获责任及P1-3组合分支。Root验收准确已审候选，于2026-11-17冻结PRIVATE SYNTHETIC契约。这是指挥方工程验收，不是source current-review receipt、全部PBS-FP验收或实际03/04/corpus/F083/PMA关闭。原冻结时，实际凭据/格式实现继续如实PENDING；后续私有内容代码验收不关闭实际凭据，也不撤销本私有合同冻结。

| Must-fix | S02解决 |
| --- | --- |
| P1-1 | SFP-04A layers/fields/input/derivation, SFP-05 operation/resolver types; wrapper/derivation/exact v13 dispatch tests. |
| P1-2 | SFP-04C finite metadata/payload, nullable actual owner anchors, record/payload revisions and real lot-cost boundary; four-kind tests. |
| P1-3 | SFP-05 commands/record/response/initial-parent-composition matrix; SFP-06 hash DAG/trusted reads, no old promotion. |
| P1-4 | SFP-06 time/account/schedule/source/proof/index/byte/node/graph invariants; SFP-07 full shape, separate actual/provider PENDING. |

已冻结契约允许另行派工私有synthetic格式片：`src/trade_plan_monitor/backtest/schema10_preparation_models.py`、`src/trade_plan_monitor/backtest/schema10_preparation_codec.py`、`tests/unit/test_schema10_preparation_codec.py`（3文件）。另片store/authority/tests最多5路径，再按前置推进版本化producer/projection/composition。旧格式/golden/拒绝不变。实际new03 review/freeze/trusted reread是实际04组合前置，不是synthetic单元前置。Source/T13/T14/corpus/provider/F083/总体门禁仍须独立证据。
