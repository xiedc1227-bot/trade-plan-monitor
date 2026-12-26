# M5-01 · Option 2 supplemental sources and verification

## Coverage and disclosure rules

Each request targets one Shanghai or Shenzhen A-share `ts_code`. D is the snapshot trade date at 15:00 Asia/Shanghai. A date without a time becomes usable at 00:00 the next calendar day. The linked Tushare pages describe access requirements. Verify each grant on the account before enabling it.

| Endpoint | Access | Fields and units | Coverage and earliest use |
| --- | --- | --- | --- |
| [`stock_basic`](https://tushare.pro/document/2?doc_id=25) | ≥2,000 points, 50 calls/min | `name`, `exchange`, `market`, `list_status=L`, `list_date`, `curr_type=CNY` | Listed by D. The current directory uses the real observation time. A lookup after the close cannot supply a historical name. |
| [`namechange`](https://tushare.pro/document/2?doc_id=100) | Page lists no threshold. Verify separately. | `name`, `start_date`, `end_date`, `ann_date` | Prefer the unique active name. Both start and announcement must precede D. The end must be absent or ≥ D. The stock code determines the board. |
| [`daily_basic`](https://tushare.pro/document/2?doc_id=32) | ≥2,000 points | `total_mv` × 10,000 → `market_cap` in CNY. `pe`, `pb` → `pe_ratio`, `pb_ratio` in multiples. | Latest `trade_date` in D−10…D−1. The 15:00–17:00 refresh cannot establish availability at D's close. |
| [`fina_indicator`](https://tushare.pro/document/2?doc_id=79) | ≥2,000 points | `or_yoy` → `revenue_growth` and `roe` in percent. `current_ratio` in multiples at quarter end. | D−400…D−1. Require `end_date` ≤ `ann_date` < D. Growth and ROE use `Q1_YTD`…`Q3_YTD` or `FY`. |
| [`income`](https://tushare.pro/document/2?doc_id=33) | ≥2,000 points | `profit_margin` (%) = 100 × `n_income` / `revenue`, same-period CNY values and positive revenue. | D−400…D−1, consolidated general companies only (`report_type=1`, `comp_type=1`), YTD or FY. Require `end_date` ≤ max(`ann_date`, `f_ann_date`) < D and both dates. |
| [`anns_d`](https://tushare.pro/document/2?doc_id=176) | Separate 公告数据 entitlement | `title`, `ann_date`, `rec_time`. Midnight or missing time means date only. | D−6…D, up to 100 newest distinct issuer headlines by the earlier of collection and close. No PDF, full text or inferred summary. |

## Configuration and fallback

Stop the Web process, merge this example into the existing `config/app.yaml`, then restart. Keep `tushare.token` local. The example omits the current directory to avoid historical ambiguity.

```yaml
research:
  enabled: true
  allow_supplement_import: true
  auto_fetch_company_data: true
  tushare_supplements: [namechange, daily_basic, fina_indicator, income, anns_d]
  supplement_scope: account-v1
```

- Automatic collection defaults to off with an empty list. List each authorized endpoint once. Change the required non-secret `supplement_scope` revision when accounts or grants change.
- Send `POST /api/v1/research/snapshots` with a fresh `Idempotency-Key`, `symbol` and explicit `allowFetch: true` to fill gaps. Stock certification and controller admission still apply. Local-only requests use fresh samples and never probe.
- `SUPPLEMENT_DENIED` and `SUPPLEMENT_FETCH_FAILED` identify the affected source in `diagnostics[].field`. Other sources and quotes remain independent. A permission recheck requires explicit fetch after at least 300 s and any shared cooldown.
- `newsStatus` distinguishes `headline_only`, `no_matches`, `fetch_failed` and `not_configured`. To fall back, submit a new request with a same-symbol `supplement` in `research-supplement-v1` format. This bypasses automatic supplements. Set `auto_fetch_company_data: false` and restart to disable collection.

## Expiry and verification

SQLite commits samples with their snapshot. `evidence.collection.supplementSources` records `source`, `digest`, `fetchedAt` and `expiresAt`. Reads check source, symbol, trade date, access revision and freshness. The optional memory cache cannot extend expiry.

Default and maximum lifetimes are 86,400 s for company and financial data and 900 s for news. Local reads report `SUPPLEMENT_MISSING` or `SUPPLEMENT_EXPIRED` without contacting Tushare. Historical snapshots remain readable.

Run from the project root in PowerShell with the test environment installed and Windows hard links available.

```powershell
$base = ".pytest_cache/m5-sources-" + [guid]::NewGuid().ToString("N")
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider --basetemp=$base -q tests/unit/research/test_providers.py tests/unit/research/test_supplements.py tests/integration/test_research_supplement_access.py tests/integration/test_cache_sqlite.py
```

R11 checks reopening SQLite at 899 s, expiry 1 s later and zero outbound calls during local reads with memory caching on and off. Company and financial tests check 86,399 s and 86,400 s. The suite uses real adapters with simulated SDK responses. Live account grants, quotas and coverage remain unverified.
The M5-01 run passed all 102 tests. FastAPI emitted one deprecation warning for its TestClient dependency.
