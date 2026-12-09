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

已退出活动测试套件的案例夹具可在 Git 的 `9bb88495fdbaf30bf7d63be99eac4c853fce28e5` 中查询。执行 `git archive --format=zip --output=<archive.zip> 9bb88495fdbaf30bf7d63be99eac4c853fce28e5 -- <old-path>` 提取单个路径，无需切换分支。
