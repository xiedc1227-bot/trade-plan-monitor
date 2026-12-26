# Claude Code 委派与 Token 统计

[English](claude-delegation.md) · [代理规则](../../AGENTS.zh-CN.md)

## 从最小文件范围开始

使用 Python 3.14、Git 和支持 `--restricted`、`--safe-mode` 的本地 Claude Code CLI。工具仅依赖 Python 标准库。在项目根目录运行。复用当前工具操作其他 Git 项目时，在子命令前添加 `--repo PATH`，先核对该项目的授权范围与开发规则。

每个问题使用独立 ID。简单工作用 `--direct` 登记。较大任务由 Codex 明确目标、可修改文件、一个正例、一个反例、必须保持的行为和排除范围。任务单控制在 8000 字符以内。Claude 负责限定范围的实现和回归测试。无关任务分开会话，减少重复加载的缓存上下文。同一线程按顺序处理任务。

## 委派、审核与验收

以下示例按步骤分别执行。替换真实路径，在 `$endpoint` 中填入已授权的 HTTPS 服务地址，在 `$brief` 中填写任务单，审核差异后将摘要填入 `$review`。提示词不得包含密钥，标准输入使用 UTF-8。任务单可要求补充退出和提醒混合规则的回归测试，保留所有既有断言并禁止联网。

```powershell
$python = ".\.venv\Scripts\python.exe"
& $python -m scripts.delegation start DEMO-01 --risk normal --edit tests/unit/test_example.py --read src/trade_plan_monitor/research/render.py
$brief | & $python -m scripts.delegation run DEMO-01 --endpoint $endpoint
& $python -m scripts.delegation diff DEMO-01 --patch
& $python -m scripts.delegation apply DEMO-01 --review $review
& $python -m scripts.delegation check DEMO-01 -- $python -B -m pytest -q -m "not live" tests/unit/test_example.py
& $python -m scripts.delegation finish DEMO-01 --reviewed
& $python -m scripts.delegation report DEMO-01
```

- `start` 接受明确指定的文件，每个文件为不超过 1 MiB 的 UTF-8 文本。已有源码须受 Git 跟踪且没有本地修改。允许指定尚不存在的新文件。候选目录使用副本，不含 Git 元数据。自行检查所选文件和测试样例是否包含敏感内容，路径与扩展名过滤无法判断任意文本的敏感程度。
- `run` 仅从环境变量或用户设置文件读取指定的服务与认证字段。默认地址为 `https://api.anthropic.com`。自定义地址须与配置的 HTTPS 地址一致，只可使用用户已授权的服务。CLI 在隔离工作目录内读取、编辑和写入，不能执行项目命令。再次调用会恢复同一任务会话。默认超时 900 秒，可用 `--timeout` 调整。
- 审核全部相关差异。`apply` 核对摘要、只读文件和本地基线。越界新增、删除、链接及内容变化会阻止合入。应用后所选文件在本地工作区变更。检查失败保留现场。将最小必要的失败信息交给同一任务的 `run`，再审核和应用。会话丢失时使用 `--fresh`。变更范围时先按受阻关闭原任务，再核对当前文件。
- `check` 命令只由验收方指定，审核后在主机执行，返回退出码和简短日志尾部。不要传入密钥。范围内文件变化后重新运行每条已登记命令。高风险使用 `--risk high`，另验边界后才在结束时添加 `--independent`。这些标记记录人工或 Codex 复核，工具无法判断业务是否正确。
- 受阻使用 `finish ID --blocked`。中断后先检查进程是否仍在运行。无结果的尝试保持未知。直接开发在开始与检查之间完成修改和审核。下例仅演示空白检查，还应核对双语内容并增加适用的测试。

```powershell
& $python -m scripts.delegation start DEMO-02 --direct --risk low --edit README.md README.zh-CN.md
& $python -m scripts.delegation check DEMO-02 -- git diff --check -- README.md README.zh-CN.md
& $python -m scripts.delegation finish DEMO-02 --reviewed
& $python -m scripts.delegation report
```

## 查看用量与统计边界

`finish` 和 `report` 会生成本地 `.delegation/usage.md` 和 `.delegation/usage.zh-CN.md`。SQLite 台账位于 `.delegation/ledger.sqlite3`。`report ID` 显示每次尝试、退出码、各代理计数、已知小计和总计。`report` 列出全部任务。台账不保存提示词、凭据及原始测试日志。独立的 CLI 会话目录 `.delegation/ID/session/` 可能含提示词和源码，整个本地目录须保密。任务关闭后可清理临时 `work/` 和 `session/` 子目录，保留台账。

- Codex 仅读取当前 `CODEX_THREAD_ID` 会话的计量事件。首个任务从本轮起点计量。同轮下一任务以上一任务采样终点为起点。`input` 不含 `cache_read`，推理已包含在输出中。新线程须有前序计数或可核实的首个请求。最新任务在 `task_complete` 前为暂计。下一轮在同一线程运行 `report` 可补齐回复尾部。每项任务限定在一轮内。独立 Codex 子代理及其他线程不计入该口径。
- Claude 按每次调用的 `usage` 计一次，含已返回用量的失败尝试。合计为 `input + cache_read + cache_write + output`。不重复累加模型明细或缓存子项。直接任务的 Claude 调用次数为零。
- 计量缺失或不一致时总计为 `null`，同时显示 `known` 已知小计。`settled` 说明 Codex 计量区间是否结束。统计包含缓存 Token，不代表费用。比较服务时还须考虑缓存口径与计费差异。

## 授权后再发布

按任务需要更新双语清单和评审报告。`publish` 仅在验收通过、分支和提交未变化时处理初始干净的 `--edit` 范围。若同次提交还涉及其他文档，须单独审核并用明确路径执行 Git 提交。不得提交本地台账。只有已获该远端和分支的推送授权才可添加 `--push`。`origin` 须有与本地基线一致的同名分支。工具不强推，推送后核对远端提交。省略该参数仅在本地提交。

```powershell
& $python -m scripts.delegation publish DEMO-01 --subject "test: 补充投研规则回归" --bullet "覆盖空选择与边界输入" --push
```

## 测试工具

测试使用合成会话和临时 Git 仓库，包括本地裸仓库远端。需要本机支持硬链接，无需真实 API 调用。

```powershell
& $python -B -m pytest -q tests/unit/test_delegation.py tests/unit/test_delegation_accounting.py
.\.venv\Scripts\ruff.exe check scripts/delegation tests/unit/test_delegation.py tests/unit/test_delegation_accounting.py
```
