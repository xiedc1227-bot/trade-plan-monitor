# 查询退役交易计划归档

当前计划、审核及回放入口按现行 schema 校验。退役条件或紧凑证明仍可作为历史归档查询。历史引用应保留对应文件原始字节及其哈希。

## 查询原始介质

查询已保存的 JSON、JSONL、回放归档或 SQLite 文件的字节数和 SHA-256。

```powershell
.venv/Scripts/python.exe scripts/inspect_trade_archive.py <archive-file>
```

用 `--raw` 将原始字节写入标准输出。脚本不解析也不重新序列化这些字节。对于归档 SQLite 库，用 `--tables` 列表，用 `--table` 以 JSON 读取指定表。

```powershell
.venv/Scripts/python.exe scripts/inspect_trade_archive.py <archived-sqlite-file> --tables
.venv/Scripts/python.exe scripts/inspect_trade_archive.py <archived-sqlite-file> --table plan_version --limit 20 --offset 0
```

SQLite 打开数据库及其配套 WAL 的临时副本。读取启用 SQLite 的只读与仅查询模式，复制时发生变化的归档会被拒绝。如原始数据库和 WAL 同时存在，须一起保留。查询上限为 1 至 5,000 行，默认为 100 行。二进制列以 base64 返回。查询不会赋予审核、启用或回放权限。

本次退役文件按原工作区字节保存在[归档清单](../verification/evidence/2026-12-09-stock-specific-branch-retirement/sha256.tsv)。清单包含原相对路径、字节数和 SHA-256。前一批本地退役文件仍可通过[原归档清单](../verification/evidence/2026-12-09-stock-specific-retirement/sha256.tsv)查询。可将清单中的 `archive_path` 传给本页的只读查询命令。Git 历史可用于查阅提交时保存的版本。

## 本地证据

全新检出可能不包含以下历史文件。请按仓库相对路径在原项目或经过核验的私有归档中查阅。保留中英文版本及原件哈希。相对链接仍可能依赖本机构建产物、缓存或数据，考虑清理前须核实这些依赖。

## HND-04

单写入者和有界路径限制见 `tasks/pma-t13-handoff-2026-11-16.md` 或 `tasks/pma-t13-handoff-2026-11-16.zh-CN.md` 的 HND-04 节。[仓库中的核对记录](../verification/pma-t24-reconciliation-2026-11-16.zh-CN.md)在 T24-06 节列明候选工作。

## YAR-03

X09 原文分区见 `docs/verification/pma-yuegui-acceptance-reconciliation-2026-11-24.md` 或 `docs/verification/pma-yuegui-acceptance-reconciliation-2026-11-24.zh-CN.md` 的 YAR-03 节。[仓库中的义务矩阵](../verification/pma-t13-obligation-matrix-2026-11-16.zh-CN.md)在 TOM-05 节说明证据边界。

## 上下文识别

`docs/verification/yuegui-2026-08-13-schema10-evidence-checklist-2026-11-25.md` 及其 `.zh-CN.md` 副本第 27 行的上下文链接已失效，请查阅[移除前最后一次提交中的实现](https://github.com/xiedc1227-bot/trade-plan-monitor/blob/3cb64550f46d44d6bb826b44a2457d89146da69e/src/trade_plan_monitor/ai/source_report_context.py#L265)。也可在本地查看，无需恢复已退役的模块。

```powershell
git show 3cb64550f46d44d6bb826b44a2457d89146da69e:src/trade_plan_monitor/ai/source_report_context.py
```

该 Git 对象为 15,601 字节，SHA-256 为 `899875a5a31a87db9a8f93a0f626dc9bf96871612a9781a049c876e247f0a573`。第 265 行定义 `dated_report_context`。2026-11-25 当天的工作区原始字节仍无法核实。
