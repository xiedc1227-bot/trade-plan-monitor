# Option 2 · Live integration and acceptance plan for M0 through M5

[中文](quantdinger-live-integration-acceptance.zh-CN.md) · [Development tasks](quantdinger-development-tasks.md) · [Review and fixes](quantdinger-implementation-review.md) · [Pilot register](../../docs/verification/option2-pilots.md)

**Pending execution.** Baseline is `trade-plan-monitor` on `feat/quantdinger-m0-infrastructure`, product commit `559bb7d437acb455e48c87324bb931cb25a913fc`. Covers 56 tasks, V01–V17 and F01–F19. Existing offline passes qualify a build for testing. Record the actual commit, build digest and grant revision for each run. Repeat affected batches after changes.

**Scope.** The standalone application uses local SQLite, optional L1, a Tushare-compatible service, the configured business model and individually authorized notification destinations. No QuantDinger server, Redis or separate UI server is required. The live path starts with an empty database and no active plan, and stops at a user-triggered extraction and verified inactive `DRAFT`. No automatic review, activation, order placement or position change. Never inject faults into a user's database.

## 1. Order, ownership and release gates

| Batch | Prerequisite and owner | Action and exit condition | Coverage |
|---|---|---|---|
| P0 | Release lead, DBA, reviewer | Freeze the build. Verify backup, offline rollback, both contracts and an all-off baseline. Stop if restoration fails. | M0-01–M0-09 · V08 V12 V13 V15 V16 |
| P1 | P0, data owner | Certify stock semantics, authorize a cold fetch and retain verifiable snapshots for Shanghai and Shenzhen. Compare L1 modes. | M1-01–M1-06 · V01 V02 V13–V15 |
| P2 | P1, UI and data reviewers | Reconcile daily and minute bars, indicators and tables point by point. Block the minute subtest if real bars are missing. | M1C-01–M1C-06 · V10 V14 V15 |
| P3 | P1, model owner and domain reviewer | Run read-only reports. Submit only after preview and privacy checks. Historical chart checks use P2. | M2-01–M2-06 · V01 V02 V05–V07 V10 V14 V15 |
| P4 | P0, channel owner and named recipient | In a separate database test the first 5 channels individually, then Telegram and Discord separately. Authorize live events independently. | M2N-01–M2N-12 · V06 V07 V11 |
| P5 | P3, domain reviewer | Severe risk and reminder proposals → extraction → inactive draft. Repeat for ordinary rules in a separate batch. | M3-01–M3-06 · M4-01–M4-06 · V01–V09 V14 V15 |
| P6 | P1, per-source approver | Enable 6 supplement APIs one at a time, then together. Repeat P3 and P5 on new enriched evidence. | M5-01 · V02 V13–V15 |
| P7 | All batches, release lead and independent reviewer | Joint faults, switching, rollback, restart, re-upgrade and sign-off. | M5-02–M5-05 · V01–V17 |

Run applicable M5-02 through M5-04 checks before each batch, plus V08, V12, V17 and V16 for migrations. P4 is independent of the model. If P3 lacks evidence for an importable P5 candidate, run P6 first or use a reviewed dated same-symbol import. Make a new snapshot and report. Preserve the original downgrade and keep all quality gates intact.

### 1.1 Authorization and budgets

Before starting, record approver, validity, account alias, permitted data, call or cost cap, stop contact and evidence location per row. Blank means unauthorized. The following are proposed initial samples subject to approval, independent of provider quotas.

| Authorization unit | Minimum scope and budget basis |
|---|---|
| A-MKT | Separate 10-symbol certification, background calendar and minute access, and single-symbol research. Allow about 6 calls for normal stock certification. Expect 3 core calls per cold symbol, up to 1 extra for gaps and 0–6 for supplements. Separate startup, retries, retests, background and index traffic. |
| A-AI | Approve outbound fields, simulated quantities, retention and spend per model. Allow 1 call each for the report, proposal and extraction on the full path. Repeats and ordinary rules are separate. Initially allow 1 in-flight job at a time and stop at the budget limit. |
| A-MSG | Approve test and real event content, symbol, window and attempt limit per destination. Start with 1 synthetic test per destination. Reserve automatic retry capacity for events. Confirm manual retries separately. |
| A-DB | Permit a blank pilot database, sanitized copies, migrations and restore rehearsals. The approver verifies directory isolation and writer ownership. |

## 2. P0 · Prepare a recoverable candidate

### 2.1 Instances and samples

- **LIVE-R** uses an independent clean checkout and a fresh database for market data, supplements and models. Keep outbound notifications off. **LIVE-N** uses a different working directory and blank database with only authorized destinations and initially no active plans. Use a separately authorized isolated monitoring instance with existing eligible samples for real alerts. **LAB** uses a controlled clock, simulated providers and verified sanitized copies with live network access blocked. All fault injection, trade execution, reversals and migrations belong in LAB.
- Separate virtual environments, configurations, data, backups, browser profiles and credentials. Examples share a port, so run them serially. The working directory determines the default `data/monitor.sqlite3`. Changing `--config` alone leaves the database unchanged. Certification output is module-relative. Web locates `data/live-certification/` under the parent of the configuration directory. Use editable installs in separate checkouts. Check module, profile and database paths separately for the installed wheel. Allow one application writer per database.
- Record symbol, exchange, board, disclosed name, trading day D and an independent reference. Select a Shanghai and a Shenzhen main-board stock, plus ChiNext and STAR samples. Choose a trading symbol with enough daily history, factors, recent announcements and financial disclosures for the main flow. Add an adjustment or past full-day suspension, a no-announcement case and persisted one-minute and five-minute samples. Mark unavailable live samples blocked. Count synthetic substitutes separately.

### 2.2 Reproducible preflight

Run only in a new candidate checkout. Use CPython 3.14, Node.js 24.13.1, npm 11.8.0 or supported equivalents. Stop at any failed PowerShell step. Dependency downloads require separate network access. Prepare the pinned test browser per the [README](../../README.md).

```powershell
git branch --show-current
git rev-parse HEAD
git status --short
if ((Test-Path config/app.yaml) -or (Test-Path data/monitor.sqlite3)) { throw 'Use a fresh pilot directory' }
py -3.14 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -e ".[dev]"
npm --prefix web install --include=optional --no-package-lock
npm --prefix web run type-check
npm --prefix web run build:legacy-test
npm --prefix web run build
& $py -B scripts/generate_frontend_types.py --check
git diff --exit-code HEAD -- openapi.json openapi.runtime-status.json web/src/api/generated.ts web/src/api/generated-runtime-status.ts
& $py -B -c "import sys,trade_plan_monitor,tushare; print(sys.version,trade_plan_monitor.__file__,tushare.__version__)"
```

1. Follow [joint verification §4](../../docs/verification/option2.md#commands) for contract projections, UI units, browser tests, isolation and packaging. Include the extra selectors in the [review](../../docs/QuantDinger/quantdinger-implementation-review.md). Execute offline checks only in LAB, excluding `live`. Verify trusted SHA256 digests for archived wheels. The installed application uses v2 and the compatibility fixture uses v1. Test both handoffs. The CLI has no v1 toggle. Ship the matched server and UI together.
2. Check the bundled `research/qd` license, provenance and local prompts. Test all fields present, company and financial data absent, and indicators also absent. Filter invented references. Record results for the environment and cache groups in the [M0 baseline](../../docs/verification/quantdinger-m0.md). The wheel must start without upstream code in the installation directory. Verify the 10 file digests and license against upstream `b7592383`. Require fixture coverage of 100%, 50%, 25% with decisions `BUY/90`, `HOLD/35`, `HOLD/35` respectively. Check legacy configuration loading, instance isolation, shutdown cleanup and absence of raw keys in metrics.
3. First rehearse backup and recovery on a copy per [rollback guide §§2 and 4](../../docs/operations/option2.md). Verify recovery of the previous database. Confirm grants, remaining budget, clock and egress allowlist. Edit secrets locally through an approved editor. Suppress command echo and credential or payload logging.

### 2.3 Strict configuration and batch changes

Use [app.example.yaml](../../config/app.example.yaml) and [config.py](../../src/trade_plan_monitor/config.py). Create `config/app.yaml` in the isolated directory using this parseable **disabled baseline**. The two `null` values represent pending authorization. Nonempty placeholder credentials can misrepresent readiness. The strict schema rejects added database, backup or Redis keys.

```yaml
web: {host: 127.0.0.1, port: 8765}
tushare:
  api_url: https://api.quicksync.cn
  connect_ip: null
  timeout_seconds: 30
  token: null
  stock_probe_symbols: []
ai:
  profile: DEEPSEEK
  display_name: DeepSeek
  base_url: https://api.deepseek.com
  model: deepseek-flash
  additional_models: []
  api_key: null
  timeout_seconds: 30
  max_retries: 0
  max_input_chars: 100000
  max_output_tokens: 8192
  temperature: 0.0
  prompt_version: plan-extract-v14
  accept_ai_clause_treatments: false
cache:
  enabled: false
  max_entries_per_namespace: 64
  company_ttl_seconds: 86400
  financial_ttl_seconds: 86400
  news_ttl_seconds: 900
research:
  enabled: false
  proposal_enabled: false
  ordinary_rules_enabled: false
  allow_supplement_import: true
  auto_fetch_company_data: false
  tushare_supplements: []
  supplement_scope: ""
  max_concurrent_jobs: 1
  template_version: cn-daily-plan-v1
charts: {enhanced_enabled: false}
notifications: {external_enabled: false, destinations: {}}
```

Endpoints and model names illustrate the format. Disable transport retries initially to simplify accounting. Change existing keys per batch without duplicating YAML sections. Drain work and stop the process before editing, restart and confirm effective capabilities. Save redacted configuration changes for every run.

| Batch | Incremental changes | Check |
|---|---|---|
| P0/P1 | After approval set `tushare.token`, verify `api_url` and set `stock_probe_symbols`. After certification set `research.enabled=true`. Compare `cache.enabled=false/true`. | Toggle only L1. Business records and prior monitoring caches stay intact. |
| P2 | `charts.enhanced_enabled=true` | Verify `enhancedEnabled` and `canPrepare` independently. Charts confer no research permission. |
| P3 | Approve `ai.profile`, `base_url`, `model`, `api_key`. | `RESEARCH_REPORT` available, proposals off. |
| P4 | Configure `notifications.destinations` separately per §6 and enable `notifications.external_enabled` last. | Identity, credential, subscription and recipient scope match. |
| P5 | Keep research on. Set `research.proposal_enabled=true`, `ai.accept_ai_clause_treatments=true` and verify v14. Only the ordinary batch enables `research.ordinary_rules_enabled=true`. | Research gates proposals and automatic supplements. Proposals gate ordinary rules. |
| P6 | Keep research on. Set `research.auto_fetch_company_data=true` and add the allowlist and revision per §8. | Omit unauthorized sources. Import is independent. |

Parse configuration locally without printing values.

```powershell
& $py -B -c "from trade_plan_monitor.config import load_application_config; load_application_config('config/app.yaml'); print('CONFIG_OK')"
if ($LASTEXITCODE) { throw 'Invalid configuration' }
```

## 3. Check entitlements, start the app and verify requests

### 3.1 Market and model permissions

Record **endpoint, account, operation, expiration, rate limits, history depth and permitted use**. Official account points are preparation references. Verify actual entitlements on the configured service. Login, historical data and a minute grant prove no other capability. A single-symbol research approval does not authorize a batch probe.

| Feature | Required operations, permissions and proof | If unavailable |
|---|---|---|
| Stock semantics and monitoring | Calendar `trade_cal`, limits `stk_limit`, unadjusted bars `daily`, live equity minutes `rt_min` and intraday recovery `rt_min_daily`. Supply 10 distinct authorized normalized A-share symbols, with a fully traded first symbol. | Incomplete certification blocks live sign-off. Recheck current grants even with compatible semantics. |
| Research history | [trade_cal](https://tushare.pro/document/2?doc_id=26), [daily](https://tushare.pro/document/2?doc_id=27) and same-source [adj_factor](https://tushare.pro/document/2?doc_id=28). The official calendar and factor pages each list 2000 points. | Missing calendar, formal close or factor blocks publication. Certification does not prove factor access. |
| Suspension proof | [suspend_d](https://tushare.pro/document/2?doc_id=214) lists 2000 points. Interior gaps share the `DAILY_BARS` controller. Verify the vendor grant separately. | Record `SUSPENSION_PROOF_BLOCKED_PERMISSION` separately. A partial halt cannot fill an entire day or revoke the general daily grant. |
| Minutes and indexes | Distinguish the live stock pair from historical `stk_mins`, checked only for matching sync scenarios. Authorize `index_daily`, `idx_mins` and `rt_idx_min_daily` separately when applicable. | Record readiness per index. Shanghai and Shenzhen research needs no index permission. Exclude Beijing. |
| Supplements and notifications | Record permitted fields, frequency, recipient rights and redacted receipts per API in §8 and destination in §6. | Disable just the missing scope. Full coverage stays pending. |
| AI | Use `DEEPSEEK` or `OPENAI_COMPATIBLE`. Approve actual model ID, HTTPS host and path, context and output limits, nonstreaming structured responses, spend and retention. The server appends `/chat/completions` to the base URL. Avoid duplicate suffixes. | Record `reasonCodes` per operation. Without authorization use local preflight only. Developer access to a Claude Code relay grants no permission for business data. |

### 3.2 Certification windows

Stop Web first. Follow the [certification procedure](../../docs/operations/live-certification.md) on an open date proven by `trade_cal`. Both commands contact the provider. Run them separately after individual approval. Stock windows in Shanghai time are 13:02–14:55 or 15:20–16:30. Index windows are 09:40–11:25, 13:10–14:55 or 15:20–16:30.

```powershell
& $py scripts/run_tushare_live_contract.py stock --authorize LPC005_STOCK_LIVE_CERTIFICATION --config config/app.yaml
```

```powershell
& $py scripts/run_tushare_live_contract.py index --authorize LPC007_BOARD_INDEX_LIVE_CERTIFICATION --config config/app.yaml
```

- Require `CERTIFIED`, 5 `READY` stock capabilities and verified minute labels. Check the first symbol's 11:30 and 13:01 boundaries, endpoint, SDK 1.4.29, time, scope and integrity. Exit code alone is insufficient. Reschedule `NOT_RUN_MARKET_WINDOW`, investigate `CERTIFIED_VISIBLE_BLOCK` or `BLOCKED_PERMISSION` per item and stop on `RATE_LIMITED`. Serialize certification calls at least 1.25 seconds apart with a 15 second timeout and 0 retries.
- Inspect `data/live-certification/tushare-stock-live.json` and optional `tushare-board-index-live.json`. Distinguish 7-day profile health evidence from `stock-semantic.json` under the [runtime semantics contract](../../src/trade_plan_monitor/runtime/provider_contract.py). Compatible semantics do not expire solely with age. Old status does not prove access today. Recertify mismatches without changing timestamps or manufacturing evidence.

### 3.3 Startup and observation

Start with credential-free P0. A certified runtime may schedule calendar calls even with no active plan. Approve background traffic before startup. Count startup, monitoring, research, model and notification calls separately. Zero calls applies to the named operation or service.

```powershell
.\.venv\Scripts\trade-plan-monitor.exe web --config config/app.yaml --host 127.0.0.1 --port 8765
```

In another PowerShell session on the same machine, read summaries without dumping configuration or responses.

```powershell
$api = 'http://127.0.0.1:8765/api/v1'
$h = @{ 'X-Monitor-Contract-Version' = '2' }
(Invoke-WebRequest "$api/health" -Headers $h -UseBasicParsing).StatusCode
(Invoke-RestMethod "$api/research/capabilities").operations | Select-Object operation,available,canImport,reasonCodes
Invoke-RestMethod "$api/charts/capabilities" | Select-Object enhancedEnabled,canPrepare
(Invoke-RestMethod "$api/notification-targets").externalEnabled
```

- Use the same browser origin `http://127.0.0.1:8765`. Inspect dependencies, runtime progress, data eligibility and heartbeat separately in `/system`. P0 may show explicit degradation without credentials. Live acceptance requires applicable capabilities and advancing timestamps. Health 200 alone is insufficient. Reload old clients and verify incompatible protocols and wrong origins fail before writes.
- Follow the [v2 contract](../../openapi.runtime-status.json). Paths below are relative to `/api/v1`. Generate a separate `Idempotency-Key` per JSON mutation, for example `[guid]::NewGuid().ToString('N')`. Reuse the original key when replaying an identical operation. Require no duplicate charge or record. Reusing the key with changed content must conflict. Investigate unknown results before resubmission.
- For 202 research requests poll `GET /research/jobs/{jobId}` using `jobId`. Continue only on `SUCCEEDED` with a readable `resultId`. Record `stage/status/errorCode/warnings`. Investigate `FAILED`, preview and confirm again on `RECONFIRM_REQUIRED`, and reconcile provider and local evidence on `UNKNOWN`. Extraction uses a separate operation endpoint.
- Inspect requests locally in browser network tools. Never export unredacted requests. Test replay, invalid origins, stale digests and concurrent writes in LAB. Use a single run ID across phases and poll only for status. If the approved waiting window ends, reconcile job and provider records. Keep the original key. Client timeout does not imply server cancellation.

## 4. P1 and P2 · Research without a plan, caching and charts

### 4.1 P1 · From an empty database to traceable evidence

Run V01 and V02 using the [data checks](../../docs/verification/quantdinger-m1.md). D is the latest target session completed in Shanghai with official data. Even after 15:00 wait for upstream publication. Replace example symbols with authorized ones.

1. Open single-stock research at `/plans` with 0 active plans. Submit the body below to `POST /research/snapshots`. Expect `RESEARCH_HISTORY_MISSING` on an empty database, 0 research network calls and no snapshot.

```json
{"symbol":"600000.SH","allowFetch":false}
```

2. With confirmation set `allowFetch=true` and use a fresh key. Follow §3.3. Check the calendar starting 800 calendar days before the target and bars and factors for up to 500 closed sessions. Fetch only the selected equity. Exclude indices, minutes and future data. Same-key replay adds no job or snapshot. A fresh local-only request can build another `snapshotId` with identical `seriesHash` for identical inputs.
3. Record a field summary from `GET /research/snapshots/{snapshotId}`. Check `asOf/tradeDate/retrievedAt/snapshotId/snapshotHash/sourceRevision/seriesHash/basisId/formulaVersion` and `identity/diagnostics/gaps/quality/levels/evidence`. Sample both ends, both sides of corporate actions and an interior day. Independently convert raw CNY ×100 to fen, lots ×100 to shares and thousands ×1000 to CNY. Recalculate adjusted price as raw price × day factor ÷ anchor factor with matching rounding. Prior 20 and 60 day windows exclude D. Never zero-fill insufficient history.
4. F10 uses an interior suspension gap on an equity without a plan. Accept only documented full-day absences. Partial suspensions, missing factors, missing last bars and denied access must never publish incomplete series. Retain proof or the specific blocking code. Replay corrections and races for F03, F04 and F19 in §9.
5. F13 and F14 use both file and paste options at the same entry when provider data is unavailable. For API submission put this object under `supplement` with matching `symbol` and `allowFetch=false` at the top level. Keep this example in LAB. For live use replace it with licensed information visible for that equity at the time. Disable fetching and verify provenance and gaps. Cross Shanghai and Shenzhen main boards, STAR and ChiNext in a 4×4 matrix. Accept 4 correct pairs and reject 12 conflicts with `RESEARCH_IDENTITY_CONFLICT`. Do not infer missing identity. With `research.allow_supplement_import` off the control is unavailable and direct submission returns 403 `RESEARCH_IMPORT_DISABLED`.

```json
{"schemaVersion":"research-supplement-v1","symbol":"600000.SH","company":{"name":"浦发银行","board":"沪市主板","source":"manual-check","exchange":"SSE","asOf":"2026-01-05T15:00:00+08:00"},"news":[]}
```

### 4.2 P2 · Market comparison and browser checks

Run V10 and F12 using the [chart checks](../../docs/verification/quantdinger-m1c.md). Check `GET /charts/capabilities`, then inspect `GET /symbols/{symbol}/chart-series` at `/stocks/:symbol` and report replay. Record `interval/startAt/endAt` with time offsets and encode the plus sign as `%2B`.

For live minute positives use an approved isolated monitor or its verified copy after writes stop. Verify a complete trading calendar and local completed 1-minute and 5-minute rows first. Record first and last timestamps, count and zone, then select the matching span. Neither certification nor daily research fetches populate minute history. With no sample verify the empty state and keep the minute positive blocked.

| Case | Procedure and pass criteria |
|---|---|
| C1 | Compare current `DAILY` to frozen charts by `snapshotId`. Wrong equity or missing snapshot returns 404. Check `seriesHash`, raw and adjusted labels, volume and candle order `[open,close,low,high]`. Recalculate MA20, MACD, RSI14 and ATR14 using that version. Daily histogram is 2×(DIF−DEA). |
| C2 | Switch between `ONE_MINUTE` and `FIVE_MINUTES` on actual authorized monitor data without a snapshot. Use raw prices and shares. Verify aggregation, warm-up, a single `ta-v1` and DIF−DEA bars for five-minute intervals. Read-only switching adds no upstream fetch. In LAB accept 10000 bars including warm-up and reject 10001 with 422 `CHART_WINDOW_TOO_LARGE`. |
| C3 | In LAB omit one session and completed tail minutes. Require breaks and gap labels. Exclude lunch, closures and unfinished intervals. Switch quickly, zoom, use the keyboard and reload at 360, 820 and 1440 px. Stale responses cannot replace the latest choice. Limit table pages to 50 rows with no page overflow. Verify legacy minutes after disabling enhancements. |

### 4.3 L1 and SQLite comparison

- For V13 and V15 compare L1 off and on against identical frozen data, restarting before each series of 20 reads. Using counters from `tests/integration/test_cache_equivalence.py` and `tests/integration/test_option2_cache.py`, require 20 versus 1 body loads, identical digests and 0 upstream calls. Count revision queries separately. Record cold latency, warm p95, peak memory and SQL counts on target hardware. Set budgets first. Keep L1 off if it misses them. No speedup is assumed.
- In LAB set capacity 2. A, B, A, C evicts B. For each resource 10 concurrent cold reads of one key trigger 1 load. Retry after cancellation, errors and invalidation. Bypass failed L1 and minutes without reliable revisions. Prevent cross-account and cross-version reuse. Current reads with failed SQLite revision checks return 503 and never stale values. See §9 for V14.
- Compare charts, reports and proposals separately to the [joint baseline §3](../../docs/verification/option2.md). Also report overall p95 including cold start as the 19th of 20 sorted timings and peak `tracemalloc` delta. Baseline revision checks in each mode are 140, 60 and 60 respectively. Explain deviations. Earlier proposal p95 rose from 34.657 ms to 37.881 ms with L1. Check latency independently of reduced body loads.

## 5. P3 · AI reports and evidence review

Use the [report checks](../../docs/verification/quantdinger-m2.md). Propose 1 live report per Shanghai and Shenzhen market plus 1 incomplete sample. A business reviewer checks each material claim and records passed and total counts.

1. From `GET /research/capabilities` record `providerId/modelBindingHash/available/canImport/reasonCodes` separately for `RESEARCH_REPORT`, `PLAN_PROPOSAL` and `EXTRACT_PLAN`. Use operation-specific values. Refresh them even if the model name stays the same after a configuration change.
2. Submit `snapshotId/snapshotHash/providerId/modelBindingHash` to `POST /research/report-previews`. Inspect `requestBody/omissions` locally for symbol, time, truncation, references and allowed fields. Preview, cancel and switch must each cause 0 inferences. For V07 and F07 use fictitious account, cost and secret markers in an imported summary in LAB. Check rejection or removal and absence in outgoing requests and logs. Never send probes to live models.
3. After human approval submit `previewId/previewHash/providerId/modelBindingHash` to `POST /research/reports` and read `GET /research/reports/{reportId}` per §3.3. Reconcile 1 submission with provider metering. Record a request alias, elapsed time, input and output tokens and cost. Test concurrent replay and stale 409 in LAB.
4. For V02 and F08 compare `rawDecision/rawConfidence` to `decision/confidence` and check `gateReasons/directionalAllowed/evidenceClaims/reportHash`. Missing required evidence, coverage below 60%, freshness below 50% or conflicts above 25% block directional conclusions. Require `HOLD` with confidence at most 35. In LAB Friday to Monday with 5/8 and 20% freshness maps `BUY/90` to `HOLD/35`. Trace dates, level types, units and risks. Remove invalid references and reject unsupported prices and short-selling language. Require traceability for all key facts and 0 invented or future references.
5. Use `GET /research/reports?symbol=600000.SH` to check cursor paging, explicit version selection for the same equity, linked charts and replay after restart. Toggle charts. The earlier report and its snapshot stay unchanged and replay costs nothing. No plan, simulated position, internal event or outbound count increases.

## 6. P4 · End-to-end notification delivery

### 6.1 Targets, credentials and permissions

Follow the [channel setup and pilot sequence](../../docs/verification/quantdinger-m2n.md) and replace the matching LIVE-N section. Do not use the example domain for delivery. Assign a separate reference per target. Process variable `TPM_NOTIFICATION_DESK` corresponds to `notifications/desk` and contains one JSON object with the fields below. Have the credential owner inject it securely and restart for inheritance. Check presence without printing values.

```yaml
notifications:
  external_enabled: false
  destinations:
    desk:
      channel: WEBHOOK
      destination_id: pilot-1
      destination_revision: 1
      credential_ref: notifications/desk
      allowlisted_hosts: [alerts.example.org]
```

| Order | Credential fields | Permissions and receipt proof |
|---|---|---|
| 1 · `WEBHOOK` | `url` | Only here configure exact HTTPS host allowlisting. No query string or redirects. Verify receiver write access, inbound time, redacted digest and response code. |
| 2 · `FEISHU` | `token`, optional `secret` | Test group bot can post. Match signing, clock, origin or keyword rules. Verify business success and the group message. |
| 3 · `DINGTALK` | `token`, optional `secret` | Separate bot and security policy. Check signature, business status and group arrival. |
| 4 · `WECOM` | `token` | Active group bot and authorized origin. Check business status, intended group and content. |
| 5 · `EMAIL` | `host/port/username/password/sender/recipient` | Enable SMTP with an authorized sender and single recipient. Optional integer port, default 465 TLS or 587 STARTTLS. Check inbox, spam, bounces and redacted subject. |
| 6 · `TELEGRAM` | `token/chat_id` | Separately authorize connectivity and bot posting. A numeric conversation ID may be negative. Confirm the intended conversation. |
| 7 · `DISCORD` | `webhook_id/token` | Separately approve a channel Webhook. Check actual channel, time and count. |

### 6.2 V11 · Sign off tests and real events separately

1. At `/system` inspect `GET /notification-targets`. Create a disabled target via `POST /notification-targets` with `alias/channel/categories/symbols/destinationId/destinationRevision/enabled`. Select only the approved equity and categories. An empty symbol list means all. Check `TRADE` for buys and sells, `RISK` for risk exits and `REMINDER` for reminders.
2. **There is no global test-only switch.** Verify absence of eligible events before enabling globally and restarting. Enable targets individually via `PUT /notification-targets/{targetId}` with full target and current `expectedRevision`. Refresh revisions and confirm `confirmed=true` and `expectedRevision/destinationId/destinationRevision` at `POST /notification-targets/{targetId}/test`. Require 1 synthetic message and no business event. Verify each receipt separately and disable the target.
3. On a separately approved monitor wait for a natural eligible `DailyAlertEvent` after activation. At `/alerts` compare targets, attempts, time and content with `GET /notification-deliveries?eventId=...`. Require 1 arrival per intended recipient and 0 elsewhere. Check business status even for HTTP 200. `SENT` establishes service acceptance only. Require independent recipient confirmation. Without a real trigger mark blocked. Never edit time, replay history or activate this draft to force events.
4. Retry only an individually authorized delivery confirmed absent and still marked `canRetry=true`. Use the same confirmation fields at `POST /notification-deliveries/{deliveryId}/retry` with delivery revision for `expectedRevision`. Preserve the original receipt and separate `retryBlockReason`. Reconcile ambiguous outcomes without automatic resend.

### 6.3 LAB · Repeat with real egress blocked

- For F05, F06 and F18 test age reaching 5 minutes, acknowledgement, permission withdrawal and generation changes during queuing, final admission and after SMTP login. Require 0 invalid handoffs, disabled terminal actions and 409 on direct retry. Isolate failures per target.
- For F09 and F16 simulate a target disable write failure, crash and rebinding A→B with increased `destination_revision`. Restart without backfilling disabled-period or old-target events. Use fake tokens, echoes, redirects and DEBUG logs to prove absence of credentials, full addresses and private positions.
- For F17 test transient SMTP 454 and 450, permanent 535 and 550 and `UNKNOWN` for invalid responses or timeouts after body submission. Retryable failures back off 30, 60 and 300 seconds with at most 4 attempts including the first. A fresh event expired at second 390 gets only 3 attempts. Never resend to meet a count.

## 7. P5 · From a report to an inactive draft

### 7.1 First pilot with severe exits and reminders only

Follow the [proposal](../../docs/verification/quantdinger-m3.md) and [workbench](../../docs/verification/quantdinger-m4.md) checks. Operate in the browser and verify the network sequence below. Do not manually repeat requests already sent by the UI.

| Step | Inputs and action | Acceptance |
|---|---|---|
| D1 | `GET /simulation-position-inventory?symbol=600000.SH&asOfTradeDate=YYYY-MM-DD` with actual symbol and report date. | For registered positions including known zero use `REGISTERED` and current `inventoryRevision`. Only unregistered positions use `MANUAL` with `null` revision and no automatic registration. Block `UNSUPPORTED`. Never infer unknown sellable quantity. |
| D2 | Submit `reportId/reportHash/providerId/modelBindingHash/asOfTradeDate/positionSource/inventoryRevision`, `templateVersion=cn-daily-plan-v1` and quantities to `POST /research/plan-inputs`. | Use the proposal binding. Enter multiples of 100 shares with `coreQty+tacticalQty=currentQty` no higher than `maxQty`. The ledger controls registered quantities. Never transmit private `costFen`. Check each candidate's evidence, price unit, rounding and purpose. |
| D3 | Send `inputHash/modelBindingHash/selectedCandidates/excludedCandidateIds` to `POST /research/plan-inputs/{inputId}/confirm`. Verify `candidateId/evidenceRefs/levelId/priceFen/purpose` per retained item. | Retained and excluded sets partition all candidates. Allow only `SEVERE_EXIT` or `REMINDER`. No inference on empty, fully excluded, unconfirmed, duplicate or mismatched inputs. Check approved context only in the latest `requestBody`. |
| D4 | Explicitly submit `POST /research/proposals` using confirmed `inputId/inputHash/previewHash/providerId/modelBindingHash`. Follow the job to `GET /research/proposals/{proposalId}`. | Compare `rules/sectionA/sectionB/issues/proposalHash`. Prices, quantities, direction and evidence must match throughout. B including its title is at most 5 lines. F15 must never describe a severe exit as a mere reminder. Block invalid imports. |
| D5 | Verify `importable`, extraction model `canImport` and capacity for `requiredInputChars`. Submit `proposalHash/providerId/modelBindingHash` with extraction binding to `POST /research/proposals/{proposalId}/prepare-import`. | Cancel overwrite first and retain old text. Then consent. Record `importId/sourceHash`. Require `sourceText` exactly equal to A without B. Block v12, disabled clauses, insufficient capacity and model changes. No truncation. |
| D6 | User triggers `POST /plan-extractions` with `providerId/sourceText/researchImportId`, using `importId` for the link and `expectedRevision=0` on the empty database. Follow the 202 `operationId` via `GET /plan-extractions/{operation_id}`. | On `SUCCEEDED` compare source, extraction and structured preview. Match operators, prices, quantities, volume windows and exit scope. No automatic resend after failure or uncertainty. |
| D7 | Observe automatic `POST /plan-drafts` with current `expectedRevision/extractionId/sourceText/planJson/dailyMapping/researchImportId` for unchanged verified source. For edits re-extract, inspect both digests and differences, explicitly confirm and manually save. | Read `GET /plan-versions/{version_id}`. Require just 1 `DRAFT` per successful path linked to snapshot, report, input, proposal, import and extraction. Reload and restart. No review, activation, position change or outbound delivery. Stop here. |

### 7.2 Independent negative and ordinary-rule pilots

- For V03 and V04 use a fixed LAB v14 sample with 3 rules and 4 quantities. Equality at CNY 11.25 and 15.88 must not trigger strict comparisons. With prior 5-day average 1000, 1499 misses and 1500 qualifies. Mutate equality, direction, quantity by 100 times, completeness, core holdings and mapping separately. Locate each discrepancy with 0 new drafts.
- For V05 and F02 change position limits, activation revision, symbol, close or same-ID model binding after confirmation, after extraction and before save. Old proposals stay read-only. Reject stale writes and return 409 for stale hashes. Concurrency leaves one valid confirmation. Roll back draft and link together on save failure. Refresh never restores consent.
- For V09 separately authorize ordinary rules and repeat D1–D7. Still stop at a draft on the live instance. Use the same verified prior low for buy price and opening cap. Check low touch and equal close and independent risk evidence. Verify `A1/A2/REDUCE/ORDINARY_EXIT`. Record rejection and choose another eligible sample if needed.
- Review and activate a test version only on the LAB simulation ledger. With cap 1800, core 600 and two lots of 600 shares each cover empty, half and full tactical holdings, excessive opening price and unknown fills. For F01 an unconfirmed, reversed or replaced first fill blocks the old second entry. Reject activation after reversal or replacement with 409 and regenerate before checking again. No additions at capacity. Ordinary exits preserve core, severe risk takes precedence and exits prohibit subsequent buying.

## 8. P6 · Authorize and verify each of six supplementary sources

Use the [field and availability map](../../docs/verification/option2-sources.md). This shows the full allowlist. Retain just one authorized source per individual run. Use a cold database or isolated copy missing that sample, then test the combination. Rotate the nonsecret `supplement_scope` whenever account or grants change. Retain other approved settings.

```yaml
research:
  enabled: true
  auto_fetch_company_data: true
  allow_supplement_import: true
  tushare_supplements: [stock_basic, namechange, daily_basic, fina_indicator, income, anns_d]
  supplement_scope: account-v1
```

| API and official reference | Sampling and decision |
|---|---|
| [stock_basic](https://tushare.pro/document/2?doc_id=25) · 2000 points, 50 per minute | Check name, exchange, board, listing date and currency for the same stock. Use actual observation time. Never backdate a name observed after close. |
| [namechange](https://tushare.pro/document/2?doc_id=100) · confirm per account | Require a unique name with `start_date` and `ann_date` before D and `end_date` absent or at least D. Check a renamed symbol and conflicts. |
| [daily_basic](https://tushare.pro/document/2?doc_id=32) · verify separately | Latest in D−10…D−1. Multiply `total_mv` by 10000 for CNY. Keep `pe/pb` as multiples and exclude D values. |
| [fina_indicator](https://tushare.pro/document/2?doc_id=79) · 2000 points | D−400…D−1 and `end_date` ≤ `ann_date` < D. Check year-to-date or full year. Use percentages for `or_yoy/roe` and multiples for `current_ratio`. |
| [income](https://tushare.pro/document/2?doc_id=33) · 2000 points | D−400…D−1, general enterprise consolidated statements with `report_type=1` and `comp_type=1`. Require both `ann_date/f_ann_date`, the later at or after period end and before D. For positive revenue recompute `profit_margin=100*n_income/revenue`. |
| [anns_d](https://tushare.pro/document/2?doc_id=176) · separate announcement entitlement | D−6…D through the earlier of retrieval and 15:00 on D. Missing or midnight times become available at 00:00 on the following calendar day. At most 100 deduplicated headlines. No full-text download. |

1. Repeat §4.1 with a fresh key and the same approved equity, `allowFetch=true` and no `supplement`. For each source verify parameters, row count, visibility, units and `source/digest/fetchedAt/expiresAt` in `evidence.collection.supplementSources`. An empty success proves access only. Include a general enterprise positive sample for financials. A bank cannot cover it.
2. Compare `diagnostics[].field`, `SUPPLEMENT_DENIED` and `SUPPLEMENT_FETCH_FAILED`. After denial wait at least 300 seconds and for shared cooldown to end before an authorized retry. Check `newsStatus` for `headline_only/no_matches/fetch_failed/not_configured`. One failure cannot erase other evidence. Fall back to the same-symbol import object from §4.1 to skip automatic collection.
3. For V13 and F11 read locally and restart. Missing or expired data yields `SUPPLEMENT_MISSING` or `SUPPLEMENT_EXPIRED` with 0 external requests. In LAB restart at second 899 and expire news 1 second later, company and financial data at second 86400. Shorten validity to 300 seconds. At second 301 verify that refresh and old evidence eligibility agree on expiry. Use the earlier of stored expiry and current policy. L1 cannot extend it. Preserve historical replay. After combination tests repeat P3 and P5 and compare evidence versions.

## 9. P7 · Joint faults, rollback and re-upgrade

### 9.1 Joint LAB checks

Rerun the [joint suites](../../docs/verification/option2.md#commands) on the candidate and controlled copies. Record before and after digests, counts and codes below. Limit live work to approved normal flows, read-only replay and controlled feature switches.

| ID | Fault and pass criteria |
|---|---|
| V14 · F03 F04 F19 | Race a daily correction against first publication. Block stale results and check `RESEARCH_SOURCE_CHANGED`. Correct an interior factor through the production observer with count and last date unchanged. Rollback preserves the original chart. After commit block current charts and imports until rebuild and check `SERIES_REFRESH_PENDING`. Rebuild changes revision, digest and MA20 while historical charts and reports remain fixed. Initial equivalent calendar storage causes no collateral invalidation. A real change affects only its market. Repeat across L1 settings and restart. |
| V06 V07 | Stall data and model concurrently with slow and fast targets. In the fixture require heartbeat revision 2, 1 internal event and one booking for a replayed 500-share full simulated fill. Preserve ambiguous sent requests after timeout. Restart without blind retry and retain old reports. Check network, database and logs for unauthorized sends or sensitive values. |
| V08 V12 | Round-trip starting from both v1 and v2. Save manual paste independently each time. Retain existing plans, charts and receipts. Disable research, enhanced charts and external delivery separately. Browsing, backtesting, reports, proposals and drafts must never send notifications. Check monitor continuity, no duplicate extraction and separate internal events and desktop permissions. |

### 9.2 V16 · Backup, cutover and recovery

1. Rehearse the [operations commands](../../docs/operations/option2.md). Before upgrade, after new writes and before switching use `SQLiteBackupService` and `verify_sqlite_backup`. Require `integrity_check` equal to `ok` and no `foreign_key_check` rows. Record path alias, size, time, migration head and digest. Archive outside the rotation of 30 backups. Never copy a running database, `-wal` or `-shm` directly.
2. On isolated copies exercise `0031_official_close_revocation` → `0032_research` → `0033_external_delivery`. Provide trusted archives via `TPM_COMPAT_0032_WHEEL/TPM_COMPAT_0032_SHA256` and `TPM_COMPAT_0033_WHEEL/TPM_COMPAT_0033_SHA256` following operations instructions. Repeat `tests/integration/test_option2_migration.py` and `tests/integration/test_sqlite_backup.py`. Start each matching build sequentially through `PersistentPlanWebLifecycle` and `create_monitor_composition`. Local builds cannot establish historical compatibility if archives are missing.
3. Baseline after new writes. Check counts, keys, digests and lineage across 20 business, 5 research and 3 delivery tables. Require matching migration chain and head before opening with an older build. Block 0031 binaries from upgraded databases. Restore to a new path with egress off. Verify a compatible build then return to the candidate. Preserve fixture drafts, the 100-share simulated fill, 200-share holdings and receipts with 0 repeat deliveries. Record downtime, last write and differences. Never overwrite later writes with a pre-upgrade image. For historical templates remove unsupported configuration keys. Never downgrade migrations or manually modify `alembic_version`.

### 9.3 Emergency stop and recovery order

- On leakage, authorization violations, incorrect trade semantics, duplicate billing or sends, position changes, future evidence or unrecoverable writes, stop affected pilots and freeze release. Block affected egress and new work, isolate accounts and targets, reconcile in-flight and ambiguous receipts. Retain redacted evidence and alert owners. Credential removal alone cannot prove shutdown.
- Disable individual destinations and if necessary all external delivery. Disable ordinary rules, proposals, automatic supplements and research in sequence. Disable enhanced charts and L1 as needed. Recheck capabilities after restart. Preserve in-app alerts, legacy minutes, manual workbench and history. Use verified copies per §9.2 for database failures. After fixes rerun failed cases, adjacent flows and P7. Reauthorize and restore by batch without historical backfill.

## 10. V17 · Evidence and release decision

### 10.1 Scheduling and run sheet

Complete P0 and LAB negatives before the first trading day if possible. Collect certification and minute evidence in approved trading windows, then run P1–P3 after official publication. Reserve a separate P4 receipt window. Complete P5, P6 and P7 in the next eligible window. Rebuild snapshot and confirmations if versions expire across days. Never alter the system clock. Timing and initial sample sizes are recommendations. Apply the rules and permissions above.

Copy this sheet into restricted records by batch, API, model, target and run ID. Start every row pending. Append only redacted summaries to the shared [pilot register](../../docs/verification/option2-pilots.md). Include Shanghai timestamps with offsets and keep failure evidence too.

| Record | Required information |
|---|---|
| Run and owners | ID ____, batch and tasks ____, V/F cases ____, environment ____, start and end ____, operator ____, independent reviewer ____ |
| Baseline | Git SHA ____, wheel and UI digests ____, dependencies ____, configuration delta ____, migration head ____, backup and recovery evidence ____ |
| Approval and budgets | A-MKT/A-AI/A-MSG/A-DB references and expiry ____, data and recipient scope ____, rate, count and cost caps ____, cold latency, warm p95, memory and recovery limits ____ |
| Market and model | Symbol and D ____, API and grant revision ____, actual requests and latency ____, gaps and reconciliation ____, model binding and usage ____, verified claims/total ____ |
| Lineage | Snapshot and series digests ____ → preview and report ____ → input and confirmation ____ → proposal ____ → import and text digest ____ → extraction ____ → draft version and state ____ |
| Per destination | Channel and target alias/revision ____, test or live event ____, event and delivery aliases ____, attempts and receipts ____, expected/received/duplicates ____, recipient confirmation time ____ |
| Decision and cleanup | Expected and observed ____, evidence index ____, deviations and owners ____, retest date ____, accepted and disabled scopes ____, credential withdrawal and expiry cleanup ____, both signatures ____ |

Keep only necessary aliases, digests, sanitized screenshots, command results and metrics. Exclude live databases, backups, unredacted requests, full HAR files, credentials, destination addresses, cost basis and accounts from Git. Disable pilot switches, reconcile pending tasks, retain evidence per approval and revoke temporary grants.

### 10.2 Decision rules

- **Pass** requires every mandatory in-scope case, complete evidence, spending and resource use within approved budgets and independent sign-off. Complete at least 1 live empty-database-to-inactive-draft run with separate confirmation and usage for report, proposal and extraction. Require 0 unauthorized calls, misdeliveries, duplicate side effects and accidental activations in every batch.
- **Blocked** means missing authorization, samples, timing, trusted artifacts, actual receipt evidence or metering. **Failed** means divergence or budget overrun. Record reproduction conditions, owner and retest window. Expected refusals must show no side effects. Offline passes never clear live blockers.
- **Limited release** covers only signed, independently switchable capabilities. Keep failed or blocked items and their dependents disabled. Cross-cutting safety or recovery failure freezes all release. **Full acceptance** requires evidence at the specified level across P0–P7, V01–V17 and F01–F19 plus separate sign-off on 6 data sources, 7 channels, ordinary rules, actual minute data and recovery. State any exclusion of optional indices. No decision authorizes plan activation, trading or expanded outbound access.
