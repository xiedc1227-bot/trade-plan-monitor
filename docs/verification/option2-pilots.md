# Option 2 · Pilot register

2026-12-20 (UTC+8) · `feat/quantdinger-m0-infrastructure` · `08df9e4165e0` · V17 / R11

**See §16 for the latest status.** STAGE6-D1 passed on the offline candidate. The running instance still uses the original package with only L1 and enhanced charts enabled. AI reports and proposals are pending release. Live market and six-source checks remain paused.

**Local P0 technical checks passed. Release signatures are pending.** P1 verified daily data for two stocks. The full batch remains blocked. P2 failed acceptance on stock detail. See §5. P3 produced no usable live reports. See §6. P4 ran in isolation. Live delivery is blocked. See §7. P5 passed in isolation and lacks a usable live report. See §8. Local P6-B1 authorization handling is fixed. Live checks of all six sources are paused. See §9.1. The table preserves historical offline evidence. M5 checked switches, contracts, failure recovery and rollback on the earlier candidate. See [integrated acceptance](option2.md). Repeat affected checks before piloting a different build, account, grant or destination.

This page publishes redacted summaries under §10 of the [live integration and acceptance plan](../QuantDinger/quantdinger-live-integration-acceptance.md). Itemized records and evidence remain in the controlled environment.

## 1. Batch readiness

Each row includes V08, V12 and V17. Migrations also require V16. The candidate was checked with the M5-02 through M5-04 commands in [section 4 of integrated acceptance](option2.md#commands). Keep undelivered features disabled.

| Batch and earliest prerequisite | Original record and build | Offline result |
|---|---|---|
| L1 · M0-09 | [M0](quantdinger-m0.md) `1c9124af` | V13–V15 passed for cold reads, expiry, disablement, bypass and restart. |
| Enhanced charts · M1C-06 | [M1](quantdinger-m1.md) `af61fc40` / [M1C](quantdinger-m1c.md) `3ffb7b51` | V01, V10, V14 and V15 passed. The original minute chart survived disablement. |
| Reports · M2-06 | [M2](quantdinger-m2.md) `2fd2928a` | V01–V02, V05–V07, V10, V14 and V15 passed for frozen evidence, model requests, timeouts and restart. |
| First 5 channels · M2N-11 | [M2N](quantdinger-m2n.md) `ca180f88` | V06, V07 and V11 passed. No misdelivery after rebinding or shutdown. |
| Severe risk and alert drafts · M4-05 | [M3](quantdinger-m3.md) `30ed5df8` / [M4](quantdinger-m4.md) `0d2bb0bb` | V01–V07, V14 and V15 passed. Transfer produced disabled drafts only. |
| Telegram / Discord · M2N-12 | [M2N](quantdinger-m2n.md) `d7e6bb0d` | Repeated delivery checks and V11. Independent revocation without backfill passed. |
| Ordinary trades · M4-06 | [M4](quantdinger-m4.md) `0d2bb0bb` | Repeated draft checks and V09. Execution passed on isolated simulated ledgers only. |
| Supplemental data · M5-01 | [M5-01](option2-sources.md) `a37c2b22` | V02 and V13–V15 passed. Explicit grants, no automatic fetch after expiry or restart. |

## 2. Authorization and delivery evidence

The original offline batch had no grant for external calls. The limited P1 market grant is recorded in §4. Mock market SDK checks covered cold start and denial. See the [source record](option2-sources.md) for the 6 mock endpoints. Models used simulated transports. That batch did not verify live market availability, supplement timeliness, model quality, cost or latency.

| Channel | Mock | Provider accepted | Test recipient confirmed |
|---|---|---|---|
| `WEBHOOK` | Passed | Unsent | Unconfirmed |
| `FEISHU` | Passed | Unsent | Unconfirmed |
| `DINGTALK` | Passed | Unsent | Unconfirmed |
| `WECOM` | Passed | Unsent | Unconfirmed |
| `EMAIL` | Passed | Unsent | Unconfirmed |
| `TELEGRAM` | Passed | Unsent | Unconfirmed |
| `DISCORD` | Passed | Unsent | Unconfirmed |

After separate approval, append date, build, scope, masked target and revision, synthetic message ID, attempts, provider receipt and recipient feedback per batch. Record one symbol and available dates for market data. Record model binding, usage, elapsed time, discrepancies and `DRAFT` state. End the pilot there without activation or execution.

## 3. P0 · Environment, configuration and backup

2026-12-20 (UTC+08:00) · `QD-LIVE-P0-001` · `559bb7d437ac`

- Rechecked applicable M0-01–M0-09 and M5-02–M5-04 items plus V08 and V12–V17. LAB, LIVE-R and LIVE-N started and restarted independently with new features off and 0 external business calls. Passed 2068 joint regressions, 2249 frontend unit checks and 40 browser checks.
- Backed up the original 0031 business database online. The independent restore matched its digest and passed integrity and foreign key checks. The original was not upgraded. Isolated rehearsals covered 0031 → 0032 → 0033 and both verified historical wheels.
- P0-D4 remains open. The current wheel lacks `favicon.svg`. Local technical checks stand. Retest before distributing the package. At P0 close, P1–P7 live pilots and human signatures were pending.

## 4. P1 · Live market data, evidence snapshots and caching

2026-12-20 (UTC+08:00) · `QD-LIVE-P1-001` → `QD-P1-FACTOR-001` → `QD-LIVE-P1-002` · `559bb7d437ac` plus the research factor fix

- Checked applicable M1-01–M1-06, V01 V02 V08 V12–V17. A-MKT covered only the two sample stocks and calendars. Used 16/20 calls with a minimum interval of 1.35 seconds. Identical same-day factor duplicates caused the initial failures. After preserving duplicate evidence, verified 500 bars per stock through the latest close on 2026-12-18.
- The isolated database retains 2 series and 8 snapshots. Restarts and local rebuilds made no external calls. L1 off → on reduced body loads per stock from 20 → 1 with identical results. Both stocks had 50% coverage and 0% freshness. Directional conclusions blocked. No activation or delivery.
- P1-D1 retested. P1-B1–P1-B3 remain open for 10-stock real-time certification, a live F10 suspension sample, performance retest and independent signatures. LAB covered F03 F04 F13 F14 F19 and F10 boundaries. Market authorization ended. Live P2–P7 pilots were disabled at P1 close.

## 5. P2 · Enhanced charts and technical indicators

2026-12-20 (UTC+08:00) · `QD-LIVE-P2-001` · `559bb7d437ac` with P1-D1 remediation

- **P2 failed acceptance.** P2-D1 affects M1C-06. For 3 symbols without a saved plan version, v2 stock detail returned 404 and issued no chart query. Recorded only as requested. LAB controls with inactive versions passed.
- See the controlled record, §8, for applicable M1C-01–M1C-05, V08 V10 V12 V14–V17 and F12 evidence. Verified 1000 daily bars and 8 snapshots across two stocks. User-approved read-only P0 backup checks supplied 720 one-minute and 144 five-minute bars for 1 stock. Indicators and aggregation passed. Table rows matched at 3 widths. A-MKT, A-AI and A-MSG used 0 calls each. Original database excluded and temporary databases removed.
- L1 body loads 20 → 1 and revision checks 140 → 140. Shenzhen sample p95 increased in both runs. Default remains off. P2-D1 and real report replay need retesting. At P2 close, live P3–P7 pilots had not run.

## 6. P3 · AI stock research reports

2026-12-20 (UTC+08:00) · `QD-LIVE-P3-001` · `559bb7d437ac` plus P1-D1

- **P3 failed.** P3-D1 affects M2-03. Authorized 1 `deepseek-flash` call for each of the two sample stocks. Both returned HTTP 200 and failed with `RESEARCH_RESPONSE_INVALID`. Live reports generated 0/2. Shenzhen technical analysis and two claims triggered numeric validation. The precise Shanghai rejection reason remains unknown.
- A-AI 2/2 calls, no retries. Input 7168 (including 128 cache hits), output 2434, total 9602 tokens. Failed jobs lacked usage. Totals came from local provider receipts. A-MKT and A-MSG each used 0 calls. No new plans, positions, alerts or deliveries.
- See the controlled record, §9, for applicable M2-01–M2-06, V01 V02 V05–V08 V10 V12 V14–V17, F07 F08 checks. Only the 3 simulated LAB reports changed from `BUY/90` to `HOLD/35`, with 6/6 retained claims traceable. P3-B1 requires new preview and budget approval to retest live reports, two versions of one stock and chart navigation. P2-D1 remains open. At P3 close, P4–P7 had not run. P5 lacks a live report.

## 7. P4 · Multi-channel notifications

2026-12-20 (UTC+08:00) · `QD-LIVE-P4-001` · LIVE-N at `559bb7d437ac`, LAB plus P1-D1

- **Live P4 delivery blocked.** The user limited this run to isolated checks. LIVE-N had 0 targets or sends. A-MSG, A-MKT and A-AI each used 0 calls. P4-B1 live test receipts 0/7, P4-B2 natural-event receipts 0/7. Neither was attempted. No release approval.
- See the controlled record, §10, for applicable M2N-01–M2N-12, V06 V07 V08 V11 V12 V16 V17, F05 F06 F09 F16 F17 F18 checks. On v1 and v2 each, 7 mock tests and 10 simulated business deliveries matched expectations. Independent browser integration triggered 1 mock Webhook after explicit confirmation. The target stayed disabled after shutdown and restart.
- P4-R1 concerns in-flight synthetic test mail. Disabling global delivery or the target during mock SMTP login still allowed confirmed test content to be submitted in 4/4 cases across ports 465 and 587. Subsequent requests were blocked. Post-login checks passed for business events. At P4 close, P5–P7 had not run and P5 lacked a live report.

## 8. P5 · Trading plan proposals and workbench import

2026-12-20 (UTC+08:00) · `QD-LIVE-P5-001` · `559bb7d437ac` plus P1-D1

- **Isolated checks passed. Live flow blocked.** The user authorized isolated checks only. The P3 backup contained 0 usable reports. D1 prechecks on the snapshot date found both symbols unregistered with unknown sellable quantities. Live D2–D7 did not run. A-MKT, A-AI and A-MSG used 0 calls each.
- See the controlled record, §11, for M3-01–M3-06, M4-01–M4-06, V01–V09 V12 V14–V17, F01 F02 F15. In browser checks against the local LAB backend, automatic saving of section A and confirmed saving after editing each produced 1 independent `DRAFT`. Both stayed unreviewed and inactive after restart. All 13 mutations and 4 stale requests were blocked without draft writes.
- P5-B1 awaits a valid P3 report, eligible candidates, business review and per-call authorization. P5-B2 ordinary rules need separate approval and retesting. At P5 close, P6 and P7 had not run.

## 9. P6 · Supplementary sources

2026-12-26 (UTC+08:00) · `QD-LIVE-P6-001` · `ea34a0c78978` · M5-01–M5-04 · V02 V08 V12–V17 · F11

- **Live P6 blocked.** The user authorized `stock_basic`, `namechange`, `daily_basic`, `fina_indicator`, `income` and `anns_d` separately. P6-B1 stopped the run on the initial `trade_cal` error after 1/20 calls. No retry. Each source received 0 live requests. Provider entitlements verified for 0/6. The combination and P6-B2 live P3 and P5 reruns remain pending. No model calls or deliveries.
- LAB passed all 6 single-source cold runs and the standard combination. The combination produced 6 references, 7 metrics and headline-only news. Passed 196 focused checks and 31 independent cases including failure isolation, manual fallback and expiry. Historical reads made 0 external calls.
- P6-R1 covers combined capacity. Among 11 exploratory cases, 9 passed and 2 exceeded the 100-entry limit before deduplication. At 101 and 102 entries the request failed with `RESEARCH_EVIDENCE_INVALID`. All 8 additional contract checks passed. No partial evidence was published and history was unchanged. See controlled record §12. P7 has not run.

### 9.1 P6-B1 · Expired authorization handling retest

2026-12-26 (UTC+08:00) · `QD-P6-B1-LOCAL-001` · `ea34a0c78978` with the authorization handling fix in the current branch

- Live market checks paused at the user's request. This round made 0 live requests. Entitlements verified for 0/6. The old client could produce the same `ERROR` for `40101` and an unknown code. The original business code is unavailable, so expiry remains unconfirmed.
- Both default and direct routes now block access on exact `40101`. Read-only history, cooldown and simulated recovery verified. Passed 64 authorization regressions, 14 independent checks, 196 source and permission checks, 31 isolated matrix checks and 414 related regressions. Groups overlap. Each of the six sources and their standard combination passed on synthetic data. Live verification and signatures remain pending. See controlled record §12.5.

## 10. P7 · Offline integration before merge

**2026-12-26 (UTC+08:00). Offline technical checks passed. Live acceptance and release signatures are outstanding.** `QD-P7-OFFLINE-001` integrated `main` at `cb2ed972535a` into the feature branch in merge `95f2daaa`. Review baseline `c9119275`. Synthetic data, temporary databases and mock transports produced 0 calls each to A-MKT, A-AI and A-MSG. No business database changes or merge back to `main`.

| Scope | Result |
|---|---|
| P0-D1 / P0-D4 | Preserved upstream license bytes. All 79 frontend files in the package matched production output. The 2 icon requests returned 200. |
| P2-D1 / P3-D1 | For Shanghai or Shenzhen symbols absent from the snapshot, v2 handles detail 404 `NOT_FOUND` with a local read-only enhanced chart. Chart returned 200 with no preparation. Heartbeats can repeat the 404. `cn-research-v2` asks for qualitative analysis and references. Old previews require renewed confirmation. Rejections retain fixed reasons and available usage under unchanged gates. The cause of the 2 prior live report failures remains uncertain. |
| P4-R1 / P6-R1 | SMTP authorization is rechecked after login. All 6 simulated revocations prevented body submission. Automatic combinations over the limit fold only identical records. Synthetic inputs of 100, 101 and 102 entries retained 4, 5 and 6 metrics. Conflict detection and the limit of 100 distinct records remain. |
| V06 V07 V08 V12 | Slow jobs did not stall monitoring. Heartbeat revision reached 2 with 1 in-app event. A 500-share simulated fill posted once. Timeout retained `UNKNOWN` without replay after restart. Profile round trips, manual workflows and switch rollback passed. |
| V13 V14 · F03 F04 F19 | Source changes blocked stale publication. Dirty revisions blocked current chart and transfer. Rebuild changed MA20 while preserving history. Each of three resources had 20 reads per mode. L1 reduced loads from 20 to 1 with identical responses. Cold report reads were slower in this run. Production performance remains unverified. |
| V16 V17 | Trusted historical and candidate runs passed 14 migration and backup checks each. The installed build passed another 43 checks. The 0031 → 0032 → 0033 path included fresh-path restore, both startup paths and re-upgrade. The 20 + 5 + 3 tables matched at applicable versions. Draft, 100-share simulated fill, 200-share inventory and receipts survived with 0 duplicate deliveries. |

All 2439 joint backend cases, 127 contract checks and 2320 frontend unit tests passed. Generated types, type checking and both builds passed. The first browser run passed 39/43. After correcting the expected 404 and v2 close history fixtures, a concurrent Vite 504 left 42/43. The standalone run passed 43/43. Focused and joint checks overlap.

**Remaining scope.** P1 certification and suspension sample, the original P2 scenario, a valid live P3 report, P4 receipts across seven channels, the live P5 draft path and all six P6 sources await retest under the plan. Live market access remains paused with related switches off. Independent signatures under acceptance plan §10.2 remain mandatory for release.

## 11. Stage 2 · Target-host L1 verification and activation

**2026-12-27 (UTC+08:00), `main` / `e23c3c76a36f`. Offline acceptance passed on this host. Only L1 was enabled with user authorization.** See controlled record §14. Earlier sections retain their original results.

- Under acceptance plan §4.3 / V14, 2 frozen daily samples and synthetic history covered 9 paths. Each setting had 3 rounds of 20 reads, totaling 1,080. The highest three-round medians were 343.85 ms cold (limit 1,000) and 146.07 ms for both warm p95 and overall p95 including the cold read in the latter (limit 300 each). The largest single-round `tracemalloc` increase was 7,731,414 B (limit 16 MiB). Outputs matched per group, payload loads fell from 20 to 1, revision counts held constant and external and model calls were 0.
- Isolated chart warm p95 fell from 146.07 / 144.76 to 82.20 / 82.28 ms. Cold reads took about 25 ms longer each. With only L1 enabled, synthetic proposal warm p95 rose from 32.71 to 34.46 ms and overall p95 from 32.71 to 34.25 ms, within budget. Trading-session gains remain unverified. The 118 focused and 297 broader regression checks passed with overlapping coverage.
- The database was already at `0033` before cutover. No migration was repeated. Three backups passed independent restoration, integrity and foreign key checks. All 20 + 5 + 3 tables matched. Both settings and shutdown were rehearsed on an empty database. Process, cache instance, endpoints, heartbeats and offline isolation were verified after cutover. The dedicated profile has no credentials. SQLite and WAL were `READY`, the service was `RUNNING` and market monitoring was `BLOCKED / CREDENTIAL_MISSING` as expected.
- Only this offline instance has `cache.enabled` on. Repository defaults remain off. AI research and proposals, enhanced charts and indicators, external notifications and automatic supplements remain off. For rollback keep isolation, set the switch to `false` and restart per controlled record §14.4, preserving SQLite. Open items in §10 and full sign-off requirements remain unchanged.

## 12. Stage 3 · Enhanced charts and technical indicators

**2026-12-27 (UTC+08:00), `main` / `e23c3c76a36f`. The target-host offline retest passed.** Only `charts.enhanced_enabled` was newly enabled. L1 stayed on. See controlled record §15. Section §11 retains the prior state.

- **P2-D1 closed.** The installed package served 3 Shanghai and Shenzhen stocks in an isolated database without plan versions. Detail still returned 404. Stock pages displayed local history without requesting monitor events, data preparation or writes. At 360 / 820 / 1440 px, checks covered rapid switching, zoom, keyboard controls, refresh and up to 50 rows per page. Gap tests also passed. Rollback restored the legacy minute chart for a symbol with a monitor projection.
- C1–C3 / V10 / F12 passed. The checks covered 2 daily series of 500 bars each, 8 snapshots, 720 one-minute and 144 five-minute bars. All 10,964 indicator values and 620 warm-up nulls matched. All 168 backend checks, 2,320 frontend unit tests, 12 focused browser tests and type checking passed. A local connection reset occurred during isolated rapid switching. The rerun showed no page exceptions or business writes.
- Independent restores of 2 backups at `0033` before and after cutover matched across 28 tables. Actual capabilities were `enhancedEnabled=true` and `canPrepare=false`. The running page displayed locally stored minute bars with indicator toggles on five-minute bars and raw data only on one-minute bars. **The business database has no verified daily series yet.** Positive daily tests used isolated samples. No import or remote preparation occurred.
- AI research, proposals, external notifications, automatic supplements and live data remain off. Real report replay and the remaining approvals are pending. To roll back just the charts, restart per controlled record §15.4 and retain `cache.enabled=true`.

## 13. Stage 4 · Multichannel external notifications

**2026-12-27 (UTC+08:00), `main` / `e23c3c76a36f`. Isolated verification passed. Live delivery remains blocked and outbound notifications remain off.** See controlled record §16. L1 and enhanced charts were restored. AI research, proposals, automatic supplements and live data remain disabled.

- Both v1 and v2 covered 7 simulated channels. Each version had 7 confirmed tests and 10 simulated business deliveries. Out-of-scope recipients received 0. Key replay produced no duplicates. Cancelling a test in the isolated installed UI sent nothing. Confirmation yielded 1 mock receipt. No catch-up occurred after disabling and restarting.
- P4-R1 was reverified and closed for the pre-submission guard. Across 16 in-flight changes on SMTP 465 / 587, old requests and replays submitted 0 messages after revocation, revision changes or rebinding. Recall after mail server submission cannot be guaranteed.
- Passed 521 notification checks, 218 contract, cache and chart regressions, 29 independent checks each for source and installed package, 2,320 frontend unit tests, 13 focused browser tests and type checking. Independent restoration passed for 3 backups at `0033`, with 28 matching tables.
- **P4-B1 / P4-B2 remain blocked.** Live sends were excluded. Live tests and natural-event receipts are both 0/7. The business instance has 0 targets and `notifications.external_enabled=false`. Future acceptance requires individual approval and separate receipt verification under acceptance plan §6. Simulations do not count toward live receipts.

## 14. Stage 5 · Market certification, minute charts and six supplemental sources

**2026-12-27 (UTC+08:00), `main` / `e2433112be6c`. Core offline checks passed. Live market and individual source checks remain paused.** See controlled record §17. Only L1 and enhanced charts remain enabled on the running instance. AI research, plan proposals, ordinary rules, imports, automatic supplements and outbound notifications remain off. There was no service restart or configuration change.

- Simulations covered 10-stock certification, permission degradation, full-session suspension evidence and conflicting factors. Local read-only access survived `40101` denial. Account expiry remains unconfirmed. P1-B1 through P1-B3 still need live certification, suspension evidence and signatures.
- After the synthetic 13:05 minute arrived in an isolated database, the installed application was manually reread and the interval switched. The 1-minute count rose from 124 to 125, the 5-minute count from 24 to 25 and MA20 from 10 to 10.05. No false lunch gap appeared. A fixed window does not reload on each heartbeat. Actual latency and intraday progression remain untested.
- Individual offline checks passed for 6/6 sources. The combination retained 6 sources and 7 financial metrics. Each denial or failure preserved the other 5. Checks covered disclosure times, concurrent probes, scope isolation and expiry at 300 / 900 / 86400 seconds. P6-B1 / P6-B2 live checks remain at 0/6. Combined live tests and later P3 / P5 integration need separate approval.
- Frontend type checks, 2,320 unit tests and 32 primary and source coverage browser checks passed. **STAGE5-T1** The original extended suite failed with abbreviated source text and after-close activation. Isolated fixtures with complete mapping and intraday activation passed 8 exception and 2 linkage cases plus 2 negative review checks. Repository tests still need updating. Product logic was unchanged.

### 14.1 STAGE5-T1 · Focused acceptance passed

2026-12-27 (UTC+08:00), based on `main` / `e2433112be6c`. The browser fixture issue first recorded in §14 is closed. See controlled record §17.6. Exception cases register complete source evidence by field and retain negative checks that block review of abbreviated text. Standalone linkage and exception fixtures activate at 10:00 and confirm the close at 16:00. Production logic and runtime flags are unchanged. Only L1 and enhanced charts remain enabled. Live market access stays paused.

- Repository browser tests passed 12/12. Installed package and related browser checks passed 44/44, including the same 12 cases. Shared fixture boundaries passed 6/6. All 2,320 frontend unit tests and type checking passed.
- Of 417 extended backend cases, 398 passed. All 19 failures reproduced on the pre-fix baseline. Separate issues cover 16 exception replay and frozen data worker cases, 2 API version expectations and 1 local build manifest mismatch with source. Full acceptance remains pending.

### 14.2 Stage 5 · All 19 baseline failures passed on rerun

2026-12-27 (UTC+08:00), against `main` / `46a5ed2f07b3`. Matching test identities confirmed all 19 cases from §14.1 passed.

- Restoring the order of synthetic plan activation and close evidence fixed 16 replay and frozen worker cases. Updated 2 exact API version assertions. The 1 buy suspension fixture case now builds current sources in isolation. Historical builds and shared distribution directories remain unchanged.
- The two offline groups passed 424/424, covering the original 417 cases and 7 additions without skips. Chrome passed 1/1 buy suspension journey, including persistence after a rebound, a simulated sale of 100 shares and replacement by a new plan. Frontend type checks and 2,320 unit tests passed.
- Changes cover tests, test builds and records only. The business service stayed up with unchanged switches. Only L1 and enhanced charts are enabled. Live market and six-source checks remain paused. No business model calls or notification deliveries occurred.

## 15. Stage 6 · AI equity reports and proposal handoff

**Offline acceptance failed. Release remains blocked.** 2026-12-27 (UTC+08:00), `main` / `74fab3a353bc`. Only L1 and enhanced charts are enabled. The business instance stayed up with all other new features off. No live market, model or notification calls occurred.

- **STAGE6-D1 · V02, F08.** Under acceptance plan §5, missing mandatory evidence requires `HOLD` at confidence no higher than 35. Removing 1 of 8 required metrics in turn at 100% freshness and 0% conflicts left `BUY`, `SELL` and `HOLD` unchanged at confidence 75. All 24/24 cases failed. Another 5 of 7 coverage controls failed. An older report at 6/8 coverage could still produce a `SEVERE_EXIT` candidate. That candidate was neither confirmed nor executed.
- **Passed checks.** Unsupported synthetic levels were rejected with field diagnostics and mock usage. Restart caused no resend. New previews, low-coverage downgrade, same-symbol history paging and chart navigation passed. With 8/8 evidence, the original and edited paths each produced 1 unreviewed, inactive `DRAFT` with no inventory or delivery changes.
- Existing installation and source suites passed 1,122 and 1,199 cases with overlap. Frontend type checks, 2,320 unit tests and 13 browser tests with mocked APIs passed. The new missing-evidence cases are reported separately.
- After repair, recheck downgrades, new reports from prior snapshots and new candidates from prior reports. The live cause of P3-D1 remains unresolved. P3-B1, P5-B1, P5-B2 and P6-B2 require separate authorization for live checks.

### 15.1 STAGE6-D1 · V02 and F08 retest

**2026-12-27 (UTC+08:00), all three paths passed on the offline candidate.** §15 records the initial failure on the installed package. The running instance was not upgraded. Only L1 and enhanced charts are enabled.

- A new report missing any required metric blocks direction and yields `HOLD` with confidence capped at 35. The 8/8 control retained `BUY/90`. The original 32 checks went from 2 passes and 30 failures to 32/32 passing.
- Regeneration from a historical snapshot downgraded a mock `BUY/90` to `HOLD/35`. Historical reports and snapshots remained readable and unchanged. For new proposals from historical reports, both held and empty positions rejected old confirmations. Queued, unsent work required reconfirmation. New candidates and proposals contained only 0-share `REMINDER` rules.
- Added 25 unit cases and 2 API cases. Targeted candidate checks passed 39/39, with another 4/4 threshold controls. Candidate regression passed 1,149/1,149 and source regression passed 1,226/1,226 with overlapping scope. Frontend type checks, 2,320 unit tests, 13 browser tests with mock APIs and 3 candidate browser flows passed.
- No live market, model or delivery calls were made. The live cause of P3-D1 remains unknown. P3-B1, P5-B1, P5-B2, P6-B2 and sign-off remain pending. AI reports and proposals remain disabled.

## 16. Offline acceptance after retiring test environments

**2026-12-27 (UTC+08:00) · Local changes based on `7ee2155c`.** No deployment or live calls. Only L1 and enhanced charts remain enabled. See the [offline acceptance guide](../operations/option2-offline-acceptance.md).

- Added 53 cases covering required metrics, quality thresholds, precision, restart of an unsent proposal, six-source timing and calendar refusal. Tests use synthetic inputs, isolated SQLite and mock responses.
- With the old path unavailable, 1,335 backend cases passed, including 88 focused cases. All 21 browser cases passed. The same 14 migration and backup tests passed on both a current build and the pinned 0032/0033 wheels. Historical compatibility needs those verified packages.
- After deletion 90 focused and isolation cases passed, including the same 88 cases. Counts overlap. The existing `StarletteDeprecationWarning` remains. All 11 business backups matched their SHA-256 digests and passed SQLite integrity and foreign key checks. The running process, configuration checksums and all 626 installed files were unchanged.
- Future live checks require new samples, separate authorization and fresh evidence. The status of P3-B1, P5-B1, P5-B2 and P6-B2 is unchanged.
