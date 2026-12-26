# trade-plan-monitor 开发约定

无语言后缀的文档使用英文，`.zh-CN.md` 为中文评审版。方案、规格、任务、指南和报告须成对同步，确保 ID、阈值、命令、路径和验收标准一致。缺失或冲突时先恢复一致。提交主题采用 `type: 中文摘要`，空一行后用 `- ` 逐条列出中文改动。

从本仓库根目录运行 Python 3.14 的 `.venv`。后端使用 `python -m pytest -m "not live"`，前端在 `web/` 使用 `npm run type-check` 和 `npm test -- --run`。未经明确授权不调用真实行情、业务模型或外部通知。

## Codex 与 Claude Code 协作流程

后续每个 `trade-plan-monitor/` 开发任务都执行本流程。其他 Git 项目在获得服务与源码范围授权后，可通过 `--repo` 复用工具。排除无关项目和私有数据。

1. 在仓库根目录运行 `.\.venv\Scripts\python.exe -m scripts.delegation start ID`，开发前指定 `--risk low|normal|high` 和明确的 `--edit` 路径。每个问题使用新 ID，直接开发也登记。每个 Codex 线程同时只处理一个任务。受阻时使用 `finish ID --blocked` 关闭。
2. Codex 定义验收用例、失败边界、测试命令及最小文件范围。简单工作加 `--direct`。普通和复杂任务使用 `run ID` 指定已授权的 HTTPS 服务，通过标准输入提交精简任务单，委派实现和回归测试。只用授权源码和合成样例。不得传递凭据、真实业务记录或无关文件。无法委派时说明原因，可直接处理的工作继续计量。
3. Codex 独立阅读 `diff ID --patch`、检查回归，用 `apply ID --review HASH` 应用已审核内容。通过 `check ID -- COMMAND` 运行验收方选定的测试。复修使用原任务的 `run ID` 恢复会话，只反馈精简失败信息。仅在会话损坏或不适用时使用 `--fresh`。避免将原始日志放入模型上下文。
4. 交易规则、资金、持仓、投递、隐私、并发及迁移按高风险处理，另验独立反例或边界。只有存在具体风险时才增加专项复核。逐项运行针对性检查，阶段结束执行联合回归。保持既有断言和双语文档要求。
5. 复核最终差异、检查通过后执行 `finish ID --reviewed`，高风险加 `--independent`。整合与 Git 操作由 Codex 负责。只在得到用户对应授权时使用 `publish` 或 `--push`。按要求逐项提交，核对远端分支。
6. 交付前运行 `report ID`。汇报 Claude 调用次数、Codex 主线程用量、缓存读取和已知合计。标明部分采样与缺失来源。下一轮刷新 `report`，结算上一轮尾部。Token 数量与价格分开说明。参见[操作指南](docs/development/claude-delegation.zh-CN.md)。
