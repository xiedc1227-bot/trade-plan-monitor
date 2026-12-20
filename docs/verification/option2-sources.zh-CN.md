# M5-01 · 方案二补充数据源与验证说明

## 覆盖范围与披露规则

每次请求只查询一个沪深 A 股 `ts_code`。D 为快照交易日，截止时点为 Asia/Shanghai 15:00。只有日期的记录从下一自然日 00:00 起可用。下表链接指向 Tushare 官方文档，启用前需逐项核实账号权限。

| 接口 | 权限 | 字段与单位 | 覆盖范围与最早可用时点 |
| --- | --- | --- | --- |
| [`stock_basic`](https://tushare.pro/document/2?doc_id=25) | ≥2,000 积分，每分钟 50 次 | `name`、`exchange`、`market`、`list_status=L`、`list_date`、`curr_type=CNY` | D 日或此前已上市。当前名录采用实际观察时间，收盘后查询的名称不能回填历史。 |
| [`namechange`](https://tushare.pro/document/2?doc_id=100) | 接口页未列门槛，需单独核实 | `name`、`start_date`、`end_date`、`ann_date` | 优先采用唯一有效名称。生效日和公告日均须早于 D，结束日为空或 ≥ D。板块由证券代码确定。 |
| [`daily_basic`](https://tushare.pro/document/2?doc_id=32) | ≥2,000 积分 | `total_mv` 由万元 × 10,000 转为 `market_cap`（CNY）。`pe`、`pb` 对应 `pe_ratio`、`pb_ratio`（倍）。 | 取 D−10…D−1 内最新的 `trade_date`。接口在 15:00–17:00 更新，无法证明 D 日收盘时当日指标已可用。 |
| [`fina_indicator`](https://tushare.pro/document/2?doc_id=79) | ≥2,000 积分 | `or_yoy` 对应 `revenue_growth`，与 `roe` 均为百分数。`current_ratio` 为季末流动比率（倍）。 | D−400…D−1。要求 `end_date` ≤ `ann_date` < D。营收增速和 ROE 按 `Q1_YTD`…`Q3_YTD` 或 `FY` 记录。 |
| [`income`](https://tushare.pro/document/2?doc_id=33) | ≥2,000 积分 | `profit_margin`（%）= 100 × `n_income` / `revenue`，分子分母均为同一期间的 CNY 金额，营收须为正。 | D−400…D−1，仅一般企业合并报表（`report_type=1`、`comp_type=1`），按年初至今或全年记录。两个公告日期均须存在且 `end_date` ≤ max(`ann_date`, `f_ann_date`) < D。 |
| [`anns_d`](https://tushare.pro/document/2?doc_id=176) | 单独开通“公告数据” | `title`、`ann_date`、`rec_time`。零点或时间缺失按仅有日期处理。 | D−6…D，取采集和收盘两者中较早时点前已披露的本股公告，去重后最多保留最新 100 条标题。不下载 PDF 或正文，不推断摘要。 |

## 配置与回退

停止 Web 进程，将示例合并到现有 `config/app.yaml` 后重启。`tushare.token` 仅保存在本地。为避免历史名称歧义，示例省略当前名录接口。

```yaml
research:
  enabled: true
  allow_supplement_import: true
  auto_fetch_company_data: true
  tushare_supplements: [namechange, daily_basic, fina_indicator, income, anns_d]
  supplement_scope: account-v1
```

- 自动采集默认关闭，名单默认为空。每个已授权接口只列一次。名单非空时必须设置非敏感版本号 `supplement_scope`，更换账号或调整授权时更新该值。
- 向 `POST /api/v1/research/snapshots` 提交新的 `Idempotency-Key`、`symbol` 并显式设置 `allowFetch: true` 才能补采。仍须通过股票语义认证及控制器准入。本地请求只复用有效样本，不探测权限。
- 拒权和采集失败分别记为 `SUPPLEMENT_DENIED`、`SUPPLEMENT_FETCH_FAILED`，由 `diagnostics[].field` 定位接口。其他接口和行情独立处理。拒权后至少等待 300 秒且共享冷却结束，才可通过显式允许联网的请求复查权限。
- `newsStatus` 区分仅标题 `headline_only`、无匹配 `no_matches`、失败 `fetch_failed` 和未配置 `not_configured`。回退时新建请求，传入同标的、格式为 `research-supplement-v1` 的 `supplement`，该次将跳过自动补采。设置 `auto_fetch_company_data: false` 并重启可关闭采集。

## 过期与验证

SQLite 将样本与快照一同提交。`evidence.collection.supplementSources` 记录 `source`、`digest`、`fetchedAt`、`expiresAt`。读取时核对来源、标的、交易日、授权版本和有效期。可选内存缓存不会延长有效期。

公司及财务资料默认且最长有效 86,400 秒，公告为 900 秒。本地读取缺失或过期时返回 `SUPPLEMENT_MISSING` 或 `SUPPLEMENT_EXPIRED`，不会请求 Tushare。历史快照仍可读取。

安装测试环境并确保 Windows 可创建硬链接后，在项目根目录用 PowerShell 运行以下命令。

```powershell
$base = ".pytest_cache/m5-sources-" + [guid]::NewGuid().ToString("N")
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider --basetemp=$base -q tests/unit/research/test_providers.py tests/unit/research/test_supplements.py tests/integration/test_research_supplement_access.py tests/integration/test_cache_sqlite.py
```

R11 分别在启用和关闭内存缓存时验证第 899 秒重开 SQLite、再过 1 秒失效、本地读取对外请求为零。公司及财务资料验证第 86,399 秒和第 86,400 秒两个边界。测试使用实际适配器和模拟 SDK 响应，未验证真实账号权限、额度和数据覆盖率。
M5-01 本次复跑 102 项测试全部通过，FastAPI 的 TestClient 依赖产生 1 条弃用警告。
