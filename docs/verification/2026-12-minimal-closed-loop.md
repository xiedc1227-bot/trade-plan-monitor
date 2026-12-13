# Yuegui live acceptance, December 2026

## Run status

On 2026-12-06 (Asia/Shanghai), the user authorized Task 7 for Yuegui (`000833.SZ`) and asked the assistant to draft section A using the README prompt. The local database has no saved version for this symbol. The September research report and the December 1 original-03 verification record both concern earlier plans.

## Preflight

At local commit `30dd17f`, the application loaded `plan-extract-v14` with `accept_ai_clause_treatments: true`. The configured primary model is `deepseek-flash`. The AI and Tushare credentials are present. The packaged Web UI passed its asset check, and all 68 files matched the local Web build by content. A loopback check found no Web listener on port 8765.

## Acceptance steps

| Step | Observed result |
| --- | --- |
| 1. Historical source | Version one contains two ordinary buys. Filled-route stops, A1 daily entry, the A1 execution opening-price ceiling and both confirmation-date index gates passed offline acceptance. Signal lifecycle still blocks full-plan import. |
| 2. One live extraction | On hold at the user's request. Zero live v14 calls. No token usage or `finish_reason`. |
| 3. Review summary | No live candidate was generated. All three summary counts are unavailable. |
| 4. Holdings, activation and fill | Opening holdings apply only to the historical sample. No activation or actual fill synchronization occurred. Live market-data and Webhook calls both total zero. |
| 5. User time and outcome | User time was not measured. Task 7 is on hold at offline source verification. |

## Version-one review draft

The sample uses the close of 2026-10-08. Its revised opening holdings are 100 core shares and zero tactical shares under a total cap of 300. The archived plan retains the original flat position. Its source SHA-256 is `f2edac301009b398a8de10b2d20a548cac03992d6a35248b83d53ea114e37356`. The seven revised instructions have SHA-256 `6a293cf0a1bdb67172b9c682526a1ba8fe20f006ed7990524dd4914b551e57df`. The version-one draft for review is stored locally at `data/research/yuegui-000833-case/2026-10-08-minimal-v1-review.zh-CN.txt`.

A1 grants one 100-share tactical buy across the pullback and breakout-retest routes. A2 grants a separate 100-share tactical buy after the full A1 fill. Ordinary technical risk is a separate branch. With only the first tranche held, the filled entry route determines its stop. With both tranches held, either risk trigger exits all 200 tactical shares. Both cases retain the core. The 100-share pressure-zone sell belongs to a later version, to replace the ordinary rules through a plan update after both buys complete. Buy and sell signals use the official daily close and are actionable in the next trading session only. Five-minute data is for risk reminders only. The draft records the proposed threshold values, daily price and volume conditions and constraints on the Tushare Shenzhen Component Index `399001.SZ`.

## Offline verification

| Check | Observation |
| --- | --- |
| Two buy rules | A minimal fixture with supported predicates passed the actual v14 draft parser, conversion to an executable plan and deserialization. The A1 `ANY` has one shared `ONCE_PER_RULE` opportunity. A2 references A1 via `AFTER_RULE_COMPLETED`. Of synchronized quantities 0, 50 and 100, only 100 unlocked A2. The A2 closing price >20.30, three consecutive closes each ≥ its own day's MA20, and MA20 above its value five trading days earlier are representable. |
| Stops and exit scope | An explicit `route_stop` binds 1855 and 1970 fen to the two top-level A1 `ANY` alternatives. A synchronized fill and surviving lot identify the entry route. A single official close strictly below its line confirms the stop. The complete tactical exit is offered during the next trading session only. An explicitly referenced A2 held alongside A1 permits either line to trigger a full tactical exit. Existing ordinary branches retain `TWO_OFFICIAL_CLOSES`. |
| Two-route fill regression | Each scenario synchronized a 100-share A1 fill at 19.00 on the same date. After the local service reopened the same SQLite ledger, a common official close of 19.00 left the pullback route `CLEAR` and immediately `CONFIRMED` the breakout route. Neither offered a sale that day. The following session offered exits of zero and 100 shares respectively. A third scenario registered the pullback entry and its dependent second buy. The 19.00 close triggered a next-session exit of 200 shares. Both completed sales used the write endpoint and left 100 core and zero tactical shares. |
| A1 daily predicates | Pullback volume uses the official full-day volume from October 8. Retest volume uses the matched breakout day's official volume. Both routes use strict close comparisons where required. The retest and its later strength confirmation use sessions 1–5, count suspensions and respect the route's closing floor. |
| A1 execution-session opening price | Section A declares the ceiling of 1920 fen. An official opening price of 1919 or 1920 passes this gate. An opening of 1921 or an unavailable opening price blocks buy synchronization. A later lower quote or fill price cannot override the gate. |
| Index predicates | A1 and A2 explicitly reference `399001.SZ` on the confirmation date and require a verified `NORMAL_TRANSITION` state. A2 compares five-session returns on matching dates and accepts underperformance of 3 percentage points exactly. A larger lag or missing required data prevents confirmation. |
| Expiry and risk exit | An expired A1 signal consumes its single opportunity. The earlier instruction to restore the other route on expiry is incompatible with this behavior. A confirmed risk blocks new buys, but fulfillment releases that block, so a permanent same-version lock on an unused A2 cannot be guaranteed. |

The local review draft includes source declarations for the two ordered stops, the A1 entry and the dependent A2. The actual v14 prompt builder selected the route-stop contract offline. Each declaration matched its source. An A1 buy requires evidence that one route qualified and the other did not. The source gives no stop assignment when both qualify. The pressure-zone reduction for the second version is in the background section.

The stop regressions used synthetic daily bars, temporary SQLite and local endpoints. The decision logic, public endpoints, both offline replay paths, source review and compatibility contracts passed 141 tests. A separate legacy fill and risk integration group passed 119. The top-level research replay generated 148 events over three synthetic trading sessions and verified the 100-share buy and sell receipts and the final 100-share core position.

The full offline invocation `pytest -m "not live" --maxfail=1` stopped at an existing PBS snapshot assertion (17 passed, 1 failed, 4 live tests deselected). The assertion produced `52e04e0a…4882a` against expected `4b606849…e301` both before and after this change. Projecting only the added fields from both OpenAPI profiles restored the pre-change files byte for byte. Ruff findings decreased from 201 to 200 with no added findings.

All 1,862 frontend tests in 104 files passed. Type checking and the production build passed. Both distribution directories contained the same 68 files by path and SHA-256. The backtest summary shows both stop prices, the single official close and the retained core share count.

## A1 follow-up

The filled-route stop was committed separately to local `main` as `080f4ea`. Section A of the local review draft now declares both A1 daily conditions. The production prompt builder and typed models accepted these declarations offline. This verifies the entry contract; the entire draft still has the import blockers above.

Using synthetic certified bars, the regressions verified strict equality boundaries, the October 8 and breakout-day volume references, the last allowed session, suspension, missing evidence and per-route invalidation. Local loopback tests synchronized the two buy routes only on the next session and confirmed that a common 19.00 close selected different stops by fill route. Removing only the A1 additions reproduced both prior OpenAPI and TypeScript files byte for byte.

The focused backend run passed 290 tests. The separate frozen-data research replay regression passed and confirmed on session five, bought 100 shares in the next session, and sold them in the following session after a 19.00 official close triggered the 19.70 stop. The final position was 100 core shares. All 1,862 frontend tests, type checking and the production build passed again. The full offline invocation stopped at the same PBS snapshot assertion as before (19 passed, 1 failed, 4 live tests deselected, with the same expected and actual digests). No real v14, market or Webhook request was made.

## Opening-price follow-up

The A1 daily-condition work was committed separately to local `main` as `17add79`. The local review draft now declares `ordinary_rules[0].execution_open_max_fen = 1920`. The offline prompt builder selects the gate only in v14 with that declaration. Removing its optional field from the three approved rule schemas recovered both pre-change OpenAPI and TypeScript profiles byte for byte.

The execution gate uses only a verified same-session opening receipt. The live adapter uses an isolated 09:30 print from the verified end-labeled Tushare source. The replay adapters use the isolated frozen opening print after checking it against the archived official opening price, and make only the opening price available from the opening receipt time. The offline checks used local data and test adapters.

The opening-gate and compatibility run passed 128 backend tests. The production evidence, market-source and frozen replay group passed 65 tests, with some overlap between the two runs. All 1,864 frontend tests, type checking and the production build passed. The full offline pytest run stopped at the existing PBS snapshot error with the same actual and expected digests (21 passed, 1 failed, 4 live tests deselected). This round made no live v14, market or Webhook requests.

## Confirmation-index follow-up

The A1 opening-price gate was committed separately to local `main` as `db19fc4`. The local review draft now has explicit index gates for both buys and a 300-basis-point limit for A2. The v14 schema exposes these gates only for a source with the corresponding section-A declarations. Projecting out only the new fields recovered both earlier OpenAPI and TypeScript profiles byte for byte.

Separate cutoff-admitted index evidence adds a confirmation gate to the existing fixed quantities. The accepted reference session and the exact five-session A2 comparison remain attached to the buy for its next-session write. The synthetic replay and local interface checks use admitted data or fail closed when the required evidence is unavailable.

The focused backend run passed 136 tests and the legacy loop and production group passed 29. Another 28-test data run passed. The final daily-only research recheck passed two scenarios, and the frozen loop cutoff check passed. In the replay, the 15:20 stock close was insufficient, the same-day 16:00 official index receipt admitted a qualifying A1, and a missing receipt kept A1 blocked.

The compatibility run found that an old synthetic production adapter was being called for an unconfigured opening gate. The workspace now calls the opening and index adapters only for opted-in plans, and the old case passed its retry. All 1,865 frontend tests, type checking and the production build passed. The fail-fast offline pytest run repeated the existing PBS snapshot failure and the same actual and expected digests (23 passed, 1 failed, 4 live tests deselected). No real v14, market-data or Webhook calls were made.

## Buy-lifecycle follow-up

The confirmation-date index gate was committed separately to local `main` as `ce17c05`. Its isolated candidate passed 92 offline tests. The buy-lifecycle changes are in the working tree.

Local SQLite verified that an unfilled A1 blocks the other path through the execution window. The other path can confirm on a new official close after expiry. Old closes and a third attempt cannot restore it. Synchronizing any actual A1 fill retires the other path. A2 waits for the full A1 quantity, and the route of an actual fill still selects the applicable stop. A completed risk exit kept 100 core shares, locked BUY synchronization and kept the previously unused A2 from confirming after restart. A newly enabled version could confirm its own A1. The opt-out fixture retained the earlier behavior.

The focused backend run passed 197 cases and reproduced the three existing market-linkage failures. Two compare the old `DailySeries` schema, and one expects the supported list to end at Schema 9. The latest decision and frozen replay suite passed 48 tests, and the risk lock and direct synchronization rejection suite passed three. The full offline run stopped at the existing PBS hash assertion (25 passed, 1 failed, 4 live cases deselected, same expected and actual digests). Removing only the published lifecycle additions reproduced both prior OpenAPI and TypeScript outputs byte for byte. All 1,865 frontend tests, type checking and the production build passed.

## A — concise extraction source

The generated local artifact `data/research/yuegui-000833-case/2026-10-08-minimal-v1-native-A.zh-CN.txt` has SHA-256 `3a274389995535bed69f13d789ff0bd584d32bce4852533c1143dac9e1d8f6e6`. Its 115 field bindings passed the independent review. With the static v14 response and a scratch SQLite store, first save using `source-coverage-rules-v2` passed coverage, complete review and activation. The fixture models 100 core shares and a 300-share cap. The scratch activation did not record an account's holdings or cost.

With default v1 coverage, the same source extracts but four issues on `position.allocation_evidence` and `ordinary_rules[1].condition.conditions[0].reference.source` block review. V2 must be configured before the first save. A restart with v2 preserves an already pinned v1 assessment. The README grouped wording still produces independent coverage failures, so the verified A uses individual field declarations.

A2's existing MA20 predicates count certified stock bars. A synthetic suspension on November 4 shifted the three-session sample from November 3–5 to November 2, 3 and 5, and shifted the five-session reference from October 29 to October 28. Both existing predicates still passed. This execution-semantics gap remains after the successful import and activation check. No real v14, market or Webhook call was made.

## A2 exchange-calendar follow-up

The previous buy-lifecycle change was committed separately to local `main` as `d8719ee`. Follow-up `3df177d` keeps the Schema 11 offline codec compatible when its model has no lifecycle field. A2 now uses the exchange's three consecutive sessions through the confirmation close and the exact fifth prior session. A required suspended session or missing official stock close prevents confirmation. MA20 still uses `daily-ta-v2`, and plans without `buy_lifecycle` keep their bar-based offsets.

The isolated pre-fix build reproduced five failures in the new tests. All eight cases passed after the fix, covering a weekend, suspension on a required or unrelated session, a missing latest close, exact recorded evidence dates and compatibility for old plans. The revised working tree passed 98 focused cases, including all eight additions, and the isolated Schema 11 compatibility check passed 62. The full offline run again stopped at the existing PBS projection hash (25 passed, 1 failed, 4 live cases deselected).

The same A source and content hashes passed static v14 import, fresh v2 save, complete review and activation in isolated SQLite. Default v1 coverage still blocks review on the two annotation fields described above. No real v14, market-data or Webhook call was made.

## Single live v14 extraction of the October 8 sample

On 2026-12-07, one authorized `plan-extract-v14` request used `deepseek-flash` with zero retries and returned `finish_reason=stop`. All 115 reviewed executable values and their source clauses matched. The extraction returned `INVALID_OUTPUT` and `AI_FIELD_EVIDENCE_INVALID` because `risk_branches[0].involves_core` was tagged `SOURCE`. The request produced no savable draft, pinned v2 assessment or review summary. Changing only that binding to `SOURCE_SEMANTIC` in an offline copy passed review and v2 coverage with zero issues.

## v14 risk-scope binding correction and first v2 save

The v14 extraction adapter now canonicalizes `SOURCE` to `SOURCE_SEMANTIC` for `risk_branches[0].involves_core` when one cited executable-section declaration exactly matches the draft and binding Boolean. The clause's identity, span and scope are checked. The existing field reviewer and independent source-coverage gate still run. Older prompts and the other risk branches keep their earlier binding behavior.

The exact archived provider response for request `04873b57-38b8-4fbd-aac6-5d0b335db35f` replayed as `SUCCEEDED` with the original source, v14 prompt, 115 executable values and 115 source clauses. Only the first risk-scope binding origin changed. The targeted run passed 176 offline tests, including the nine new cases. The initial extraction's v1 annotation issues remained visible, and the first-save v2 assessment had zero issues.

The local application saved draft `6f76b194-c0cc-4971-98f0-5d9bdbc1b667`, version 1 for `000833.SZ`. Its readback showed `source-coverage-rules-v2`, complete independent coverage over 115 obligations and zero remaining review blockers. The draft can be reviewed and remains unconfirmed and inactive, with both review and activation at revision 0. No new provider, market-data or Webhook request was made.

## Isolated closed-loop replay of the saved v2 draft

The mapping correction was committed to local `main` as `ee974cf`. Its isolated candidate passed 176 offline tests. The scenario loaded the saved production draft and its recorded extraction evidence through a read-only connection. It restored them in a fresh SQLite store with an October 2026 clock and verified the same plan, source, content, review-evidence and v2 coverage hashes. The isolated copy passed review with zero blockers across 115 obligations. Only the isolated copy was activated.

The archive lacked a complete Yuegui price history and the Shenzhen Component Index confirmation window. The scenario used synthetic market observations and simulated manual fills on the October exchange-session sequence. It validates the application workflow. It does not establish actual market triggers or fills.

| Isolated event | Confirmed at close | Next-session simulation | Core / tactical / total shares |
| --- | --- | --- | --- |
| Opening inventory | — | October 9 initialized | 100 / 0 / 100 |
| A1 pullback | October 9 | October 12 BUY 100 at 19.18 | 100 / 100 / 200 |
| A2 following A1 | October 20 | October 21 BUY 100 at 20.53 | 100 / 200 / 300 |
| Tactical risk exit | October 21, 19.00 close below 19.70 | October 22 SELL 200 at 19.02 | 100 / 0 / 100 |

The next-session in-app channel delivered two BUY alerts and one RISK_EXIT alert. Delivery left inventory unchanged. Each fill registered the supplied price and quantity, and repeated use of the same idempotency key returned the original receipt. After the exit, the next official-close evaluation still reported the same-version buy lock. Before and after the run, the production draft remained unconfirmed and inactive at review and activation revision 0. The scenario made no network calls.

## Tushare archive replay of the saved v2 draft

The earlier strict-factor replay rejected the full stock series because 2026-06-29 and 2026-09-30 each returned 2.0949 and 2.095. The replay used a shorter window of unambiguous stock history and produced zero executable signals, zero alerts and zero simulated fills. The original conflicting values were retained.

The subsequent `QFQ_FACTOR_CONTINUITY_V1` verification selected 2.095 for both dates after confirming continuity and integer-fen equivalence. All 11 official closes in the October window were evaluated with no data blockers. The breakout entered `DAILY_BREAKOUT_RETEST_REQUIRED` and was later invalidated by the October 19 official close. The separate 2026-12-07 replay returned `DAILY_NOMINAL_PRICE_REVIEW_REQUIRED`. Both verification windows produced zero signals, zero alerts and zero simulated fills. The formal draft remained unconfirmed and inactive. The positive live closed loop remains pending. [QFQ continuity verification](2026-12-07-yuegui-qfq-implementation.md#same-draft-offline-replays)
