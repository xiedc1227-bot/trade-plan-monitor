# 个股专用逻辑移除验证报告

## 验证范围

阶段 2 从 `9bb88495fdbaf30bf7d63be99eac4c853fce28e5` 创建 `refactor/remove-stock-specific-logic` 分支实施。实施前已同步任务计划和阶段 1 盘点的中英文版本。

| 类别 | 验证范围 |
| --- | --- |
| A | 移除抽取、审核、执行、就绪判定、回放和契约中的分钟首买专用路径。验证确认日指数门槛、日线入场及路径止损、复权连续性和除权阻断。 |
| B | 通用化原文风险和展示规则，包括递延买入的适用范围。验证覆盖 v2、同步按钮的新增能力、Schema 10 持续禁买和大盘联动。 |
| C | 移除固定验收路径，将股票探针参数化。新增 `tests/unit/test_no_stock_specific_identifiers.py`，检测活动代码中写死的股票标识。 |

分支只包含相对 Git 基点的任务改动。由于阶段 1 基线包含已有的未提交改动，全量基线对比在阶段 1 工作树的隔离副本中执行。该副本应用了阶段 2 改动，并移除了仅存在于原工作树中的案例专用路径。原工作区已有改动保留在原位。实施前记录的 121 个已有源码和工作区文件在实施后通过 SHA-256 比对，用户明确要求更新的任务文档单独记录。干净分支的源码另通过 59 项 Python 定向检查。

## 基线对比

| 检查 | 阶段 1 | 阶段 2 |
| --- | ---: | ---: |
| Python 收集项 | 16,974 | 15,098 |
| Python 通过项 | 16,523 | 14,647 |
| Python 失败项 | 383 | 383 |
| Python 夹具错误 | 63 | 63 |
| Python 跳过项 | 5 | 5 |
| Ruff 发现项 | 199 | 23 |
| Vitest 通过文件 | 104 | 104 |
| Vitest 通过测试 | 1,865 | 1,865 |

383 个失败 ID 和 63 个夹具错误 ID 与阶段 1 基线相同，其中 422 项来自本地前序验证文件缺失。阶段 2 移除了已退役的案例测试，并补充通用边界覆盖。Python 结果由覆盖 15,090 个收集项的 12 个互不重叠的分组、定向复跑以及八条通过的新增原文边界用例汇总而成。Ruff 发现项均可在基线中找到对应项。`npm run type-check` 已通过。

分组首轮有九条 Python 用例失败。R22 和 R24 预检使用无凭证的临时配置后通过。四条冻结 V1 夹具检查在固定 LF 检出规则并核对原始字节后通过。关闭边界、十只股票的 252 日回放和 100,000 行导出用例在串行复跑中通过，阈值仍为关闭 20 ms、每只股票 120 秒、导出 5 MiB/s。最终对比新增失败和夹具错误均为 0。

## 契约与归档

- 两套 OpenAPI 快照及其生成的前端类型均通过 `python scripts/generate_frontend_types.py --check`。`plan-extract-v12` 和 `plan-extract-v14` 渲染结果的 SHA-256 保持原值。`plan-extract-v13` 移除了已退役的分钟首买入场类型。打包的 V1 分钟字典保留原始 198 字节，SHA-256 为 `649365073c90b34767a6997ac10f1d059c5f9ad29f391de2576ac4162be98933`。
- [`scripts/inspect_trade_archive.py`](../../scripts/inspect_trade_archive.py) 可输出原始字节，也可对包含 WAL 字节（如有）的 SQLite 临时副本建立只读连接。私有 PMA 样本可查 `pma_attempt` 和 `pma_campaign`，查询前后 SHA-256 相同。[归档指南](../operations/stock-specific-archives.zh-CN.md) 说明了查询方式以及当前运行时对不支持的历史契约的拒绝行为。
- 验证使用离线夹具，测试连接仅限回环地址。未迁移正式数据，未调用真实接口，未推送提交。

## 2026-12-11 本地 main 复验

**通过约定的离线验收**。提交 `1266819` 移除了 Original01/02 固定复盘识别、专用来源审核绑定和配套测试，并修复 X02 测试行长。工作区原有的通用压力区和正式收盘撤销审核继续有测试覆盖，已有审批的五个原文片段和三个正式收盘撤销审批片段保持一致。两份受退役规则影响的本地测试已对应调整，未纳入提交。

复验使用提交后工作区的隔离副本，包含保留的未提交功能。更新本报告前对验收范围内的 3,680 个文件逐字节核对。隔离构建输入均已核验，执行时排除四项标记为 live 的用例。未调用真实接口、迁移正式数据、推送、删除清理分支或工作目录。

| 检查 | 结果 |
| --- | --- |
| Python | 离线共 15,074 项，通过 14,627 项、失败 382 项、夹具错误 63 项、跳过 2 项。445 个失败或错误 ID 与阶段 1 相同，新增 0 项。仍有 422 项对应相同的前序证据缺失。 |
| 用例范围 | 与 12 月 9 日相比，退役或替换 41 个测试 ID，新增 3 个 ID。无记录原因的移除有 0 项，共有用例结果变化有 0 项。 |
| 性能 | 回放、堆内存、导出和关闭时限四项全部通过，阈值保持原值。 |
| Ruff | 本轮 23 项，阶段 1 有 199 项。按路径、规则和消息比较新增 0 项。X02 的 `E501` 已消除。 |
| 前端 | Vitest 通过 104 个文件和 1,865 项用例。逐项结果与上轮一致，Vue 类型检查通过。 |
| API 契约 | 两套 OpenAPI 和 TypeScript 生成检查通过，四份生成输出的 SHA-256 保持原值。 |
| 保留能力 | 所选 226 项中 226 项通过，覆盖确认日指数门槛、日线入场与路径止损、复权、除权阻断、覆盖 v2、成交同步、持续禁买、大盘联动、B06 证据、压力区禁追和正式收盘撤销。 |
| 归档 | 141 份归档的原始字节与 SHA-256 清单一致。 |

### 已提交源码与测试的完整对照

以下是 `git diff main refactor/remove-stock-specific-logic -- src tests` 的完整输出。对照方向为从 `main` 到清理分支，唯一差异是已确认保留的 X02 行长修复。清理分支仍为 `5660deb`。

```diff
diff --git a/tests/integration/test_x02_manual_activation.py b/tests/integration/test_x02_manual_activation.py
index 944d289..668b4b2 100644
--- a/tests/integration/test_x02_manual_activation.py
+++ b/tests/integration/test_x02_manual_activation.py
@@ -291,10 +291,8 @@ def test_approved_supplements_complete_isolated_draft_review(pinned, workspace,
         active = original(*args, **kwargs)
         fields = active.model_dump(mode="python", exclude={"status", "evidence_hash"})
         fields["obligations"] = active.obligations
-        fields["issues"] = (CoverageIssue(
-            code="SOURCE_COVERAGE_REQUIRED",
-            message="Current source evidence could not be verified.",
-        ),)
+        fields["issues"] = (CoverageIssue(code="SOURCE_COVERAGE_REQUIRED",
+                                          message="Current source evidence could not be verified."),)
         return CoverageAssessment.build(**fields)
 
     monkeypatch.setattr(authority, "assess_source_coverage", reassess)
```
