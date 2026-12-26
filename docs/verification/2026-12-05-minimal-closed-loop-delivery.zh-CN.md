# 最小闭环交付评审

> 历史交付评审。下文记录当时版本的结果。临时日志和对比构建已清理。新一轮复验请按[离线验收指南](../operations/option2-offline-acceptance.zh-CN.md)执行。

## 离线范围与起点

用户只粘贴一次原文，查看一页 AI 提取摘要，初始化持仓，再明确批准启用。系统发出盘中提醒，用户在交易软件手动成交，按实际价量登记并同步持仓。Task 7 真实 AI、Tushare 和 Webhook 调用待另行授权。原始 03 验收已退出本轮范围，Task 1 仍运行计划指定的冻结离线投影测试。

开工时位于 `main`，HEAD 为 `a574d91f4c5c33a9a502bd1d7b55d48f488eb25b`。`feat/minimal-closed-loop` 承接已有未提交工作，同文件按任务差异暂存。

## 提交

| 任务 | 变更 | 实施提交 | 后续提交 |
| --- | --- | --- | --- |
| 1 | 原文覆盖 v2 采纳 AI 逐句判断并以规则把关 | `7ccce7d757be5791adaa16c3816dc1b131f76ffa` | `372f112b146758826602d6a364054bb47c426152` |
| 2 | 提取提示词 v14 并按配置启用覆盖 v2 | `0ce13adfe5bf84c44d0a69275566db8e3f7b1d26` | `827b4bd4d58aecd54a67105a3eec4b96e0383f7c` |
| 3 | AI 审核摘要与一键批准启用 | `f570962153e810f35f608aae7acb687b25fd28b0` | `74fc10a89b5496c126ab4ffbcd16c4bf0f1cf47a` |
| 4 | 同步按钮登记实际成交价与数量 | `f573ad4fb2a2e1b557783368b1f7e4911f825c0a` | — |
| 5 | 提醒后按实际成交同步持仓的界面 | `90b35649a08f7171a2759711f8bb5c298d8df2e7` | — |
| 6 | 最小闭环规格与操作手册 | `b70869476c5656529eee2793fb08870fe18f3bf9` | — |

每项主提交采用计划规定的中文标题和 `Plan-Task: N` 标记。Task 1、2、3 各有一笔带标记的后续提交，分别处理超长原文的 v1 诊断与历史 schema 投影、A2 更正的不变量，以及摘要首页读取失败和重试。

## 红绿测试命令

从 `trade-plan-monitor` 运行了下列计划命令。日志名称标识当时的验证项。Windows 下必要时为 pytest 指定可写临时目录。

### Task 1 红测

`.venv/Scripts/python.exe -m pytest tests/unit/test_ai_treatment_acceptance.py -q`

11 项失败，1 项通过，v2 接口尚不存在。加入 A1 用例后，原绑定枚举拒绝 `AI_PROPOSED`，10 项在夹具阶段报错，12 项通过。 task1-red.log · task1-a1-red.log

### Task 1 回归

`.venv/Scripts/python.exe -m pytest tests/unit/test_ai_treatment_acceptance.py tests/unit/test_current_review_contract.py tests/unit/test_august_13_plan_source_fields.py tests/unit/test_dated_report_context.py tests/unit/test_source_coverage_boundaries.py tests/unit/test_pma_original_03_projection.py -q`

683 项通过。早先一次运行有 634 项通过、39 项夹具错误，Windows 拒绝访问 pytest 默认临时目录，改用可写临时目录后通过。 task1-final.log · task1-green.log

### Task 2 红测

`.venv/Scripts/python.exe -m pytest tests/unit/test_prompt_v14.py tests/integration/test_coverage_rules_config.py -q`

5 项失败，3 项通过。失败项涵盖 v14 差异、当时使用的两个历史提示词哈希、提取结果保留 v14，以及开关打开时按 v2 保存草稿。 task2-red.log

### Task 2 回归

`.venv/Scripts/python.exe -m pytest tests/unit/test_prompt_v14.py tests/integration/test_coverage_rules_config.py tests/unit/test_current_review_contract.py tests/integration/test_daily_plan_chain.py -q`

38 项通过。运行 `.venv/Scripts/python.exe scripts/generate_frontend_types.py` 生成前端类型，随后通过 `.venv/Scripts/python.exe scripts/generate_frontend_types.py --check`。后续不变量相关验证 26 项通过。 task2-green.log · a2-invariants.log

### Task 3 红测

`npm --prefix web test -- --run tests/unit/aiReviewSummary.spec.ts`

1 个测试文件未能收集，缺少摘要模块。v14 自动保存的独立用例在实现前失败。随后摘要和工作区两组共 34 项通过。 task3-red.log · task3-auto-red.log · task3-target.log

### Task 3 回归

`npm --prefix web test -- --run && npm --prefix web run type-check && npm --prefix web run build`

104 个文件、1,849 项测试通过，类型检查和生产构建通过。此前的全量运行发现 `Readonly<unknown>` 相关的 TypeScript 错误。后续补充了摘要首页读取失败及重试。 task3-green-all.log · task3-final.log · task3-firstpage-red.log · task3-firstpage-green.log

### Task 4 红测

`.venv/Scripts/python.exe -m pytest tests/integration/test_daily_plan_chain.py -q`

4 项失败，9 项通过。四项失败分别针对实际价格入账、30% 价格带、部分成交量和部分登记幂等性。新增的风险减仓用例在原有整量门禁下已通过。 task4-red.log

### Task 4 回归

`.venv/Scripts/python.exe -m pytest tests/integration/test_daily_plan_chain.py tests/integration/test_market_exception_simulation.py tests/integration/test_p2_concurrency.py tests/integration/test_p3_concurrency.py tests/contract/test_current_plan_surface.py -q`

计划回归 48 项通过，扩展批次 64 项通过。P3 按实际价复核资金上限用例最初失败，回放命令边界也有 3 项失败，修复后回放专项 3 项全部通过。 task4-green.log · task4-final.log · task4-capital-red.log · task4-replay-red.log · task4-replay-final.log

### Task 5 红测

`npm --prefix web test -- --run tests/unit/dailySimulation.spec.ts`

9 项失败，20 项通过。失败涉及同步按钮、实际价量字段、价格精度与整手校验、联动锁量和提醒锚点。成交及提醒兼容性两个文件合计 55 项通过。 task5-red.log · task5-target.log

### Task 5 回归

`npm --prefix web test -- --run && npm --prefix web run type-check && npm --prefix web run build`

104 个文件、1,858 项测试通过，类型检查和生产构建通过。 task5-full.log

### 补充核验

- Task 1 超长原文红测 `.venv/Scripts/python.exe -m pytest tests/unit/test_ai_treatment_acceptance.py::test_oversized_v1_source_preserves_limit_and_each_proposal_diagnostic -q` 失败 1 项。采纳、原文上限及大草稿组合回归 44 项通过。a1-preflight-red.log · a1-preflight-green.log
- Task 3 自动保存红测 `npm --prefix web test -- --run tests/unit/usePlanWorkspaceConcurrency.spec.ts -t "saves the v14"` 失败 1 项，过滤 28 项。`npm --prefix web test -- --run tests/unit/aiReviewSummary.spec.ts tests/unit/usePlanWorkspaceConcurrency.spec.ts` 通过 34 项。首页失败重试用例先失败 1 项，过滤 5 项，修复后摘要文件全部 6 项通过。task3-auto-red.log · task3-target.log · task3-firstpage-red.log · task3-firstpage-green.log
- Task 4 市场联动补充检查 3 项失败、41 项通过，缩小复核范围后 3 项失败、5 项通过。在重建的开工源码上逐项复现了这 3 个失败。两项为早期 OpenAPI schema 对照，涉及已有的 `DailySeries.properties.bars.maxItems` 差异；另一项读投影期待 schema 版本 5–9，而开工代码已有 10。剥离三项获准的契约变更后，当前 schema 相对历史版本的差异与开工树一致。task4-guards.log · task4-historical-final.log · baseline-market-linkage-pytest.log · baseline-market-linkage-schema-start.json · baseline-market-linkage-schema-final.json
- Task 5 组合回归 `npm --prefix web test -- --run tests/unit/dailySimulation.spec.ts tests/unit/dailyAlertCompatibility.spec.ts` 共 55 项通过。task5-target.log

## 已批准修订与实施边界

- **A1。** `AI_PROPOSED` 仅用于五类指定技术条件的量化，价格、股数必须在所引原文中有字面依据。`SOURCE_INTERPRETATION` 继续通过两项原有独立校验。含建议绑定的 v1 草稿仍受阻断，超长原文亦保留对应诊断。历史投影先核对新结构，再仅剥离获准的来源枚举值、v2 规则版本和可选实际成交价，比较其余历史契约。
- **A2。** v14 相对 v12 仅改两处提示语和一个枚举成员。对于相同输入 schema，v12/v13 保持变更前文本。长期测试按下文比对过滤前后渲染不变量。Web 响应、生成类型及解码器同步增加版本支持，确保一次提取直到 API 返回均保留 v14。自动保存及分页面摘要支持受控重试；原“未知规则版本”用例改用 v3，因 v2 现已有效。
- **A3。** 普通计划的普通信号可一次同步不超过可执行量的整手数量，余量作废。市场联动、市场异常、P2、P3、资金策略绑定和风险减仓仍要求完整可执行量。原 `test_daily_simulation.py:284` 中唯一获准的旧用例“计划 200、登记 100”改为验证普通部分成交。联动的部分数量拒绝仍有效。额外涉及信号持久化与重新求值、P3 实际价资金复核及回放，以保证登记终态与幂等。显式成交价用于区分请求，缺省价格保留原哈希，内部回放仍使用历史五字段。
- **A4。** 普通 READY 信号有实际价格和数量两个输入。联动及特殊信号可填价格，数量锁定完整可执行量；风险减仓无输入框，保留原按钮。空价格从精确请求体中省略，四种不可执行状态、重试幂等及历史只读视图的门禁均保留。当前构建使用新按钮及提醒锚点。`build/pbs/t12/a11` 场景以原按钮选择器验证冻结构建。Task 5 提交正文列出获准断言在开工版本中的行号。commit-5.txt

## 提示词 SHA-256 证据

以 `tests/fixtures/ai/current-review-contract/source.txt` 固定原文计算提示词 UTF-8 字节的 SHA-256。原文文件 SHA-256 为 `d672ee69ade8c1cbcee496bf5c88976d305227f9d985be151391c25a16aaab65`。

| 固定原文及输入模型 | 开工 | 完工 |
| --- | --- | --- |
| v12，开工工作树及纯提交 | `a3df13ceb7f81a99f50758730c65e07594e1d510a278ba2273548725a79b97bb` | `a3df13ceb7f81a99f50758730c65e07594e1d510a278ba2273548725a79b97bb` |
| v13，带已有未提交 schema | `51d677a9b932e65464b9c6a84c7380890ad688a0b850f74b4371859437614d9d` | `51d677a9b932e65464b9c6a84c7380890ad688a0b850f74b4371859437614d9d` |
| v13，纯提交 `a574d91`、`f573ad4` | `70c555a803ebb55ec3bb20a2457ce7dd30abe7ace8321d97534d104cb9272c1a` | `70c555a803ebb55ec3bb20a2457ce7dd30abe7ace8321d97534d104cb9272c1a` |

已有未提交 schema 中，`BuySuspensionPlanDraft.ordinary_rules` 的元素类型为 `Schema10DraftRule`，包含 `pressure_no_chase`、`official_close_revocation`、`revocation_recovery`。纯提交的元素类型为 `UnifiedDraftRule`，v13 将相应 schema 写入提示词。当时使用源码叠加副本复算了开工工作树的摘要。该副本已清理。纯提交则分别用 `git archive` 解到不同临时目录，以 `-I -S -B` 运行 Python，显式设定归档根目录、src 和依赖路径，确认导入的项目模块 `__file__` 均位于对应归档。按 UTF-8 读取固定原文，分别调用 `build_plan_extraction_prompt(source, prompt_version="plan-extract-v12")` 及 v13，并计算 `sha256(prompt.encode("utf-8")).hexdigest()`。

长期测试对 v12/v13 断言原始枚举包含新成员，从副本仅删该成员，比较完整 schema，再用一次对应 outline 替换校验其余提示词字节。v14 测试精确重建“两处文案和一处枚举”后逐字比较。仅将更正后的测试覆盖到纯 `f573ad4` 归档，三项均通过。a2-invariants.log

## 离线 Playwright 对照

分别执行 `npm --prefix web run test:e2e -- tests/e2e/<name>.spec.ts`，五组补充 spec 添加 `--trace retain-on-failure`。所有用例使用本地夹具。

| Spec | Task 5 | 开工复现及覆盖 |
| --- | --- | --- |
| `condition-plan` | 1 失败 | v1 缩略原文产生 7 个 `SOURCE_CONTEXT_UNVERIFIED` 阻断，第 79 行审核按钮即禁用，未进入同步区。baseline-condition-e2e.log · task5-e2e.log |
| `plan-readiness` | 11 通过，2 失败 | 正式收盘等待及原始到期两例在开工与当前树均期望 0 个浏览器连接、实际 1 个；冻结 PBS 以旧按钮定位通过。baseline-readiness-official-close.log · baseline-readiness-expiry.log · baseline-readiness-pbs.log · task5-e2e-plan-readiness.log |
| `market-linkage` | 2 通过 | 当前构建验证联动场景下的新普通信号按钮。task5-e2e-market-linkage.log |
| `market-exceptions` | 8 失败 | 开工版本全部复现原第 67 行审核按钮禁用，未到达登记步骤。baseline-e2e-full-market-exceptions.log · task5-e2e-market-exceptions.log |
| `p2-pretrade` | 6 失败 | 开工版本全部复现第 67 行同一审核按钮禁用。baseline-e2e-full-p2-pretrade.log · task5-e2e-p2-pretrade.log |
| `p3-capital` | 8 通过 | 当前构建的 P3 用例通过，覆盖新按钮定位。task5-e2e-p3-capital.log |

合计 21 通过、17 失败。所有失败均已在开工源码复现，当前构建的市场联动和 P3 用例提供 A4 新按钮验收依据。

## 开工基线与最终回归

开工按规定顺序执行。`.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider` 在收集时因 unit/integration 下同名 `test_backtest_service_contract.py` 失败，退出码 2。`.venv/Scripts/python.exe -m ruff check --no-cache src tests` 有 201 条诊断，退出码 1。`npm --prefix web test -- --run` 首次在沙箱因 Windows EPERM 无法写入 Vitest 临时配置，获准后以同一命令重跑，103 个文件、1,843 项全部通过。

## Task 6 交付与验证

双语规格记录了逐句采纳、人工批准的授权边界、实际成交价量、既有门禁和计划排除项。双语手册按用户的实际操作顺序编写，说明期初全部按已结算处理，以及确认成功后可复用有效确认重试启用。[中文规格](../specifications/monitoring/SPEC-unified-plan.zh-CN.md#最小闭环) · [中文操作手册](../operations/minimal-closed-loop.zh-CN.md)

本机忽略文件 `config/app.yaml` 仅新增 `ai.prompt_version: plan-extract-v14` 和 `ai.accept_ai_clause_treatments: true`，应用配置加载器已读取验证。共享覆盖开关默认仍为 `false`。本轮全部运行使用离线夹具，真实 AI、行情、Webhook 和 Task 7 均未执行。

| 最终命令（依次执行） | 开工 | 最终 |
| --- | --- | --- |
| `.venv/Scripts/python.exe -m pytest -q`（开工另带 `-p no:cacheprovider`） | 同名模块，收集退出 2 | 同一对文件、同一收集错误、退出 2；默认命令未执行后端用例。最终 pytest |
| `.venv/Scripts/python.exe -m ruff check --no-cache src tests` | 201 条，退出 1 | 201 条，退出 1；按文件、规则、消息及出现次数逐项一致。最终 Ruff |
| `npm --prefix web test -- --run` | 103 个文件、1,843 通过 | 104 个文件、1,858 通过，增加 15 项。最终 Vitest |

文档契约红测 `.venv/Scripts/python.exe -m pytest tests/integration/test_openapi_snapshot.py::test_openapi_change_requires_bilingual_spec_approval -q` 在本轮规格记录新指纹前失败 1 项，相同测试在开工工作区通过。包含该文件的后端组合回归 **778 项通过，1 条第三方弃用警告**。范围包含 Task 1、2、4 的指定模块、超长原文、回放兼容和 OpenAPI。该结果覆盖列出的模块；受收集错误影响，其他模块的全量结果未知。文档红测 · 开工对照 · 778 项通过

```powershell
.venv/Scripts/python.exe -m pytest tests/unit/test_ai_treatment_acceptance.py tests/unit/test_current_review_contract.py tests/unit/test_august_13_plan_source_fields.py tests/unit/test_dated_report_context.py tests/unit/test_source_coverage_boundaries.py tests/unit/test_pma_original_03_projection.py tests/unit/test_prompt_v14.py tests/integration/test_coverage_rules_config.py tests/integration/test_daily_plan_chain.py tests/integration/test_market_exception_simulation.py tests/integration/test_p2_concurrency.py tests/integration/test_p3_concurrency.py tests/contract/test_current_plan_surface.py tests/integration/test_loop_fill_command_boundary.py tests/integration/test_openapi_snapshot.py tests/unit/test_source_coverage_source_limit.py tests/integration/test_source_coverage_large_draft.py -q
```

当前工作区两套 OpenAPI 和 TypeScript 的生成检查通过。为保护开工改动，本次提交的规格指纹对应提交内的四件工件，工作区规格指纹对应工作区实际工件。另将纯开工提交与纯最终代码从 Git blobs 导出，各自用本版生成器执行 `--check`，两边均报四件过期。两个 profile 各有 53 条既有 OpenAPI 结构差异、每份 TypeScript 各 36 处既有差异，前后逐条一致。纯提交之间的模型契约增量与实际提交的工件增量完全一致。纯提交逐项对照

开工时暂存区为空，已有 71 个已修改跟踪文件及 61 个未跟踪条目。最终暂存区为空，61 个原条目均在；53 个未叠加任务改动的已修改文件逐字节相同，其余 18 个文件保留原有未暂存差异。14 个可用 Git 三方合并双向精确还原，2 个 Python 文件的相邻编辑经双向还原核对，2 份规格分别核对完整原文前缀及各自的四个工件指纹。逐文件审计 · 相邻编辑核验 原始双语计划在工作区中保留。已知缩略原文 E2E 夹具缺口留待单独决策。
