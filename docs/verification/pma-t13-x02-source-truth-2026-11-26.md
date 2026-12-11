# PMA-X02 independent source truth review

> Historical X02 source review. The fixed-source analyzers and their regression tests were retired. Their archived bytes preserve the evidence for the comparisons below. Use the [read-only archive guide](../operations/stock-specific-archives.md) to inspect them.

## X02-T01 — Source identity and scope

This review covers the constructed English positive `PMA-X02` at `3d25b74aa78fd2b4193714461a02ed27c2980fa4` on 2026-11-26. The retained entry is `cases["PMA-X02"].source_text` in `.pytest_cache/pma/corpus-truth-proposal-semantic-review-unfrozen-20261028.json`. The archive SHA-256 is `0f31b793289c24cc123bfffb19326ff1719de2de9b531d3d14ce05b459898c07`. Encoding the decoded field as UTF-8 gives 2,285 bytes and 2,285 code points with SHA-256 `de189ccc330601cdb9349f295497f388483dc847f6ee2ee9c18794b63ed11b28`. All spans below are zero-based and half-open in this exact text. The six line ranges including their LF are `[0,228)`, `[228,596)`, `[596,1024)`, `[1024,1432)`, `[1432,1978)` and `[1978,2285)`.

The assertions and expected vectors come from the raw text. The local witness was assembled after those expectations and used to check existing code. The expected case remains `PASS_FOR_HUMAN_REVIEW`. This review can sign off the source assertions and the scoped local results below. Full native source proof and the 12-case freeze remain open. [Acceptance matrix](../specifications/monitoring/SPEC-extraction-v12-acceptance.md#L24) · [T13 evidence matrix](pma-t13-obligation-matrix-2026-11-16.md#L105)

## X02-T02 — Plan boundaries

| ID | Source span | Independent assertion and native boundary |
| --- | --- | --- |
| X02-P01 | `[0,143)` | Independent simulation for `600000.SH / SSE`. Plan `activation` is `DATE_RANGE` from `2026-11-02` through `2026-12-31`, both inclusive. Manual enablement is a separate reviewed action. For the ordinary rules use `validity.mode=PLAN_ACTIVE` in the witness. The source supplies no separate rule dates. |
| X02-P02 | `[144,227)` | `position.max_qty=3000`. CORE/TACTICAL allocation, its provenance and evidence remain unset. The source supplies neither an opening position nor a target split. |
| X02-P03 | `[228,267)` | Prices are yuan and the tick is one fen. Convert yuan exactly to fen. `trading_rules.tick_size_fen=1`. |
| X02-P04 | `[268,376)` | Complete official QFQ daily bars from one verified provider and comparable with the current quote. `monitoring` carries `QFQ`, `ONE_VERIFIED_PROVIDER` and `CURRENT_QUOTE_BASIS`. Actual provider and basis admission require independent data evidence. |
| X02-P05 | `[377,472)` | `daily-ta-v2`, MA20/MA60/RSI14 periods `20/60/14`, `macd_min_observations=500`. The periods belong to the formula registry. MA20 is the only indicator predicate used here. |
| X02-P06 | `[473,520)` | `D` is the latest completed session, offset `0`. Runtime must establish the actual official period and completed data. |
| X02-P07 | `[521,595)` | Unknown special states block. `trading_rules.special_state_restrictions=BLOCK_UNVERIFIED`. Sales require T+1 and sellable inventory. `settlement=NEXT_EXCHANGE_SESSION` expresses settlement policy. A verified calendar, lots and sellable quantity remain separate evidence. |
| X02-P08 | `[1978,2071)` | `risk_priority=SEVERE_THEN_ORDINARY` and `ordinary_conflict=BLOCK_BOTH`. The priority policy supplies no severe-risk branch. |
| X02-P09 | `[2072,2132)` | The text supplies no holdings, cash, costs, approval or fill. Separate verified account and review evidence is required before any action. |
| X02-P10 | `[2133,2284)` | The whole 100-share BUY must satisfy the verified official minimum/increment and positive 100-share simulation grid. Unknown inputs block without resizing. The fixed rule quantity and the existing grid helpers do not by themselves prove an exact Schema5 runtime grid gate. |

[Native plan contract](../../src/trade_plan_monitor/domain/unified_plan_models.py#L282) · [Formula registry](../../src/trade_plan_monitor/market_data/daily_indicators.py#L10) · [Trading policy fields](../../src/trade_plan_monitor/domain/daily_plan_models.py#L145) · [Explicit activation](../../src/trade_plan_monitor/web/plan_service.py#L421) · [Quantity check helper](../../src/trade_plan_monitor/decision/quantity_policy.py#L56)

## X02-T03 — Ordinary BUY

| ID | Source span | Independent assertion and native representation |
| --- | --- | --- |
| X02-BS01 | `[596,653)` | Exactly one ordinary `TACTICAL BUY 100`. The local witness uses the source close-range leaf and keeps the named observation zones in `levels`. A second execution-time quote-zone gate would add a predicate. |
| X02-BS02 | `[654,704)`, `[705,715)`, `[740,742)`, `[801,837)` | Outer `ALL` requires the price range and an inner `ANY`. Price leaf is `DAILY_PRICE_IN_RANGE`, `field=close`, `offset=0`, `low_fen=1000`, `high_fen=1100`, both inclusive. |
| X02-BS03 | `[716,739)` | Alternative M is `DAILY_PRICE_COMPARE` on close `GTE` same-day MA20. Price offset `0`, `reference.mode=DYNAMIC`, `indicator=MA20`, `formula_version=daily-ta-v2`, period `20`, reference offset `0`. |
| X02-BS04 | `[743,800)` | Alternative V is `DAILY_VOLUME_RATIO`, `offset=0`, `baseline=MEAN`, `window=20`, `comparator=LTE`, `ratio="1"`. Mean uses the previous 20 trading sessions and excludes D. The local vectors use complete comparable observations. |
| X02-BS05 | `[838,870)`, `[871,932)` | `OFFICIAL_DAILY_CLOSE`, `NEXT_EXCHANGE_SESSION_ONLY`, `ONE_PLANNED_QUANTITY`. D can establish a signal and only the next exchange session can execute the full 100 shares. |
| X02-BS06 | `[933,1023)` | `ONCE_PER_RULE` and `RISK_OR_REVIEWED_INVALIDATION`. A qualifying risk or review invalidation cancels the pending BUY. |

The truth formula is `P AND (M OR V)`. Both alternatives may satisfy the signal. For complete data, `(P AND M) OR (P AND V)` is Boolean-equivalent. The source expressly fixes the outer AND and inner OR, so preserve the exact nested Schema5 `ALL(P,ANY(M,V))` for this case. Flat ALL loses either-route positives. Flat ANY bypasses the mandatory range or passes a range-only case.

For the vectors, D close, other closes and thresholds are in fen. Each series has `n` complete observations ending at D. Use the listed oldest close, fill the middle closes with the listed other close and set D close explicitly. Prior volumes are 100 except the explicitly listed oldest volume, and D volume is explicit. With `n=20`, there are only 19 observations before D. Use the same QFQ basis throughout.

| ID | n | D close | Other close | Oldest close | D volume | Oldest volume | Expected root and distinguishing check |
| --- | --- | --- | --- | --- | --- | --- | --- |
| X02-B01 | 21 | 1000 | 1000 | 1000 | 101 | 100 | `SATISFIED`. Price and MA20 equality pass, V fails. Flat ALL fails. |
| X02-B02 | 21 | 1100 | 1120 | 1120 | 100 | 100 | `SATISFIED`. Upper endpoint and V equality pass, M fails. Flat ALL fails. |
| X02-B03 | 21 | 999 | 900 | 900 | 100 | 100 | `UNSATISFIED`. Both alternatives pass below the range. Flat ANY passes incorrectly. |
| X02-B04 | 21 | 1101 | 1150 | 1150 | 90 | 100 | `UNSATISFIED`. V passes above the range. Flat ANY passes incorrectly. |
| X02-B05 | 21 | 1050 | 1060 | 1060 | 101 | 100 | `UNSATISFIED`. Only the range passes. Flat ANY passes incorrectly. |
| X02-B06 | 21 | 1000 | 1050 | 1050 | 100 | 80 | `UNSATISFIED`. Prior mean is 99. Including D and dropping the oldest bar makes it 100 and wrongly passes V. |
| X02-B07 | 20 | 1000 | 1100 | 1100 | 99 | 100 | `MISSING_INPUT`. M fails and one prior volume is missing. |
| X02-B08 | 20 | 1000 | 1000 | 1000 | 101 | 100 | `SATISFIED`. M passes while V lacks history. |
| X02-B09 | 21 | 1000 | 1000 | 1300 | 101 | 100 | `SATISFIED`. Same-day MA20 is 1000. Moving only the reference offset to 1 makes it 1015 and fails the root. |

[Daily price and volume leaves](../../src/trade_plan_monitor/domain/daily_plan_models.py#L179) · [Daily evaluator](../../src/trade_plan_monitor/decision/daily_conditions.py)

## X02-T04 — Ordinary SELL

| ID | Source span | Independent assertion and native representation |
| --- | --- | --- |
| X02-SS01 | `[1024,1129)` | Exactly one independent ordinary `TACTICAL SELL 100`. The source forbids a pressure-zone requirement, so `zone=null`. A BUY occurrence is unnecessary. Sellable inventory remains a separate execution requirement. |
| X02-SS02 | `[1130,1193)`, `[1194,1197)` | On the current completed five-minute bar, close must be strictly below 950 fen. Use `MINUTE_CLOSE_BELOW`, `timeframe_minutes=5`, `price_fen=950`. |
| X02-SS03 | `[1198,1278)`, `[1279,1326)` | `ALL` combines the price leaf with `MINUTE_VOLUME_TO_MEAN_GTE`, `timeframe_minutes=5`, `window_bars=3`, `minimum_ratio="1.5"`, `history_scope=CONTIGUOUS_TRADING_BARS`. Both leaves use the same target end. Volume compares against the mean of the preceding three completed trading bars, excluding the target. A lunch break or session boundary requires valid trading-time adjacency. |
| X02-SS04 | `[1327,1431)` | `COMPLETED_BAR_CLOSE` at five minutes, `CURRENT_SESSION` and `ONCE_PER_RULE`. Daily confirmation or next-session execution changes the source rule. |

9.50 yuan equals 950 fen. `1.5`, `1.50` and 150% express the same numerical ratio. At the original review revision the Schema5 codec accepted and preserved `"1.50"`, while the minute adapter raised a canonical-decimal validation error. Since `2dad6ed`, the minute adapter removes fractional padding before evaluation and both `"1.5"` and `"1.50"` give the same result. The codec keeps each original representation, and evaluation leaves the plan hashes unchanged. A ratio measured in percent must be converted to 1.5 before typing. The source comparison excludes 950 even though a whole-fen predicate `<=949` is mathematically equivalent for positive integer quotes.

Use completed bars ending at 09:35, 09:40, 09:45 and 09:50 Asia/Shanghai on the local test session. Prices are fen and volumes are shares. The first three closes can all be 1000. Treat a fifth bar in X02-S05 as ending at 09:55.

| ID | Prior volumes | Target close / volume | Expected and discriminator |
| --- | --- | --- | --- |
| X02-S01 | `100,100,100` | `949/150` | `SATISFIED` at exact volume-ratio equality. Both evidence leaves have the same target end. |
| X02-S02 | `100,100,100` | `950/150` | `UNSATISFIED` at price equality. |
| X02-S03 | `100,100,100` | `949/149` | `UNSATISFIED` one share below the volume cutoff. |
| X02-S04 | `50,100,100` | `949/130` | `SATISFIED` against 125. Including the target gives 165 and incorrectly fails. |
| X02-S05 | `100,100,100` initially | `949/100`, then `950/150` | Both targets `UNSATISFIED`. Borrowing the first bar's price and second bar's volume would falsely pass. |
| X02-S06 | `100,100,100` | `949/150`, remove an interior bar or the target | `MISSING_INPUT` in both cases. |
| X02-S07 | As X02-S01 | Substitute native ratio text `"1.50"` | Codec round trip retains `"1.50"`. The original review revision raised a canonical-decimal validation error. Since `2dad6ed`, both spellings give `SATISFIED` and retain their own plan representation. |

[Schema5 minute leaves](../../src/trade_plan_monitor/domain/unified_plan_models.py#L59) · [Minute adapter](../../src/trade_plan_monitor/decision/unified_conditions.py#L139) · [Contiguous window](../../src/trade_plan_monitor/decision/explicit_conditions.py#L198) · [Canonical decimal validator](../../src/trade_plan_monitor/domain/plan_models.py#L99)

## X02-T05 — Ordinary technical risk

| ID | Source span | Independent assertion and native representation |
| --- | --- | --- |
| X02-RS01 | `[1432,1533)` | `levels.low_buy=1000..1100` and `levels.pressure=1200..1300` include both endpoints. `risk_line_fen=900`. |
| X02-RS02 | `[1534,1677)` | Exactly one independent `ORDINARY_TECHNICAL` branch, `TWO_OFFICIAL_CLOSES`. Both official closes must be `LT 900` and the second must be in the next exchange session absent the stated suspension exception. Schema5 uses the risk engine with `condition=null`, `levels.risk_comparison=LT` and ordinary priority `3`. |
| X02-RS03 | `[1678,1778)` | The pair precedes the all-CORE and all-TACTICAL exit scheduled for the following exchange session. `involves_core=true`, retained targets `0/0`, no narrower holding scope. Actual sellable lots, price, tradability and execution remain separate. |
| X02-RS04 | `[1779,1917)` | `RESUME_FIRST_CLOSE` preserves the pending first close across verified suspension and uses the first official close on resumption. An unproved missing close cannot stand in for suspension. |
| X02-RS05 | `[1918,1977)` | No severe one-close branch and `alert_rules=[]`. |

Use a synthetic calendar with consecutive listed sessions `d0=2026-11-02`, `d1=2026-11-03`, `d2=2026-11-04`, `d3=2026-11-05`. Prices are fen and basis is stable unless varied.

| ID | Input sequence | Expected native check |
| --- | --- | --- |
| X02-R01 | `d0=900` or `d0=899` | Equality leaves `CLEAR`. 899 leaves `PENDING` with no execution date. |
| X02-R02 | `d0=899, d1=898` | `CONFIRMED` with both retained targets zero and earliest execution on `d2`. Known sellable test lots give `WAITING` on `d1`, `RISK_EXIT` on `d2`. |
| X02-R03 | `d0=899, d1=900` | `OBSERVATION`, without exit. |
| X02-R04 | `d0=899`, `d1` certified suspended, `d2=898` | `CONFIRMED` on first resumed close, earliest execution `d3`. The `RESTART_ADJACENT_PAIR` mutation instead stays `PENDING`. |
| X02-R05 | `d0=899, d2=898` with no suspension proof, or `d1=898` on a changed basis | `PENDING` with `NEXT_OFFICIAL_CLOSE_UNVERIFIED` for the unproved gap. The basis mutation yields `PERSISTED_RISK_BASIS_EQUIVALENCE_REQUIRED`. |
| X02-R06 | X02-R02 with the same known sellable lots and later `d3` | Native `RISK_EXIT` remains eligible. The model provides an earliest date, so this check proves first scheduled eligibility and leaves delayed or unfilled risk lifetime outside signoff. |

[Risk model](../../src/trade_plan_monitor/domain/unified_plan_models.py#L338) · [Pair and resumption evaluator](../../src/trade_plan_monitor/decision/daily_risk.py#L80) · [Earliest execution and retained targets](../../src/trade_plan_monitor/decision/daily_risk.py#L301)

## X02-T06 — Local checks and open evidence

- **X02-W01 and X02-W02.** Bind the X02-B01 daily input and X02-S01 minute input to `2026-11-05` in a synthetic calendar with following sessions `2026-11-06` and `2026-11-09`. The pure confirmation/execution checks gave BUY quantities `0/100/0` and SELL quantities `100/0/0` across those three dates. The SELL confirmed without a daily series and even with the BUY signal present. Each rule suppressed a second occurrence with its own prior signal. The 949-fen SELL test quote was outside the pressure zone. Synthetic inventory/tradability inputs and IDs supplied no account or approval evidence.
- **X02-W03 and X02-W04.** Plan-day comparison for `2026-11-01`, `2026-11-02`, `2026-12-31` and `2027-01-01` gave false/true/true/false. Supplying an explicit `risk_invalidated` flag to the pure BUY execution check gave `INVALIDATED/0`. Actual review invalidation, human enablement and execution integration remain open. [Lifecycle](../../src/trade_plan_monitor/decision/unified_lifecycle.py#L23) · [Date admission](../../src/trade_plan_monitor/runtime/daily_service.py#L232)
- **X02-G01 and X02-G02.** The native ratio window counts prior available bars. With 22 synthetic exchange sessions, one certified suspension among the preceding 20, D close 1000, prior closes 1050 and all volumes 100, it can include an older observation and passes. Calendar-exact handling for the source's previous 20 sessions over that gap remains open. With 21 same-basis bars and zero D/prior volumes, literal `0 <= 0` holds while the native ratio returns `MISSING_INPUT / ZERO_VOLUME_BASELINE` when M fails. The ordinary positive vectors use a positive denominator. [Volume window](../../src/trade_plan_monitor/decision/daily_conditions.py)
- **X02-G03.** Full Schema5 local witness decoded and re-encoded byte-stably. On the retained raw text, `literal_sentences` returned 0 matches. `analyze_source` with exact server clauses and an intentionally unbound mapping returned 31 `UNRESOLVED` obligations and 0 proven paths. This measures that reproducible baseline. Complete mapped source proof, source admission and the other truth obligations still need review. [Source analysis](../../src/trade_plan_monitor/ai/source_coverage_core.py#L139)

The exact local probe ran as `& .venv/Scripts/python.exe -B $x02Audit` from the repository root with the independent input tables above and a temporary script. It recomputed the two hashes, checked 28 source anchor spans, read the three logical connectors and used `load_plan_json`, `evaluate_unified_condition`, `confirm_signal`, `check_execution`, `advance_daily_risks` and `analyze_source`. Modified workspace modules were read in memory with `git show <revision>:<path>` so checks used the stated commit. Probe exit code was 0, with the distinct gaps above retained.

A second temporary entry script applied the same committed-module overlay and called `pytest.main`. The exact invocation was as follows. In a clean checkout of the stated commit, the same test arguments can follow `python -B -m pytest`.

```powershell
& .venv/Scripts/python.exe -B $x02Pytest -p no:cacheprovider --basetemp $x02Temp -q tests/unit/test_explicit_conditions.py tests/unit/test_daily_risk.py tests/unit/test_daily_lifecycle.py tests/unit/test_unified_plan_domain.py::test_current_codec_roundtrip_and_separate_semantic_hash tests/unit/test_unified_plan_domain.py::test_one_condition_tree_preserves_daily_and_minute_timeframes tests/unit/test_unified_plan_domain.py::test_minute_condition_cannot_infer_a_timeframe_or_accept_one_minute --tb=short
```

Result `22 passed`. Scratch files and temporary directories were isolated. The input cap remains 50,000 characters, output cap 4,096 tokens, timeout 30 seconds and shared ceiling 48 physical attempts with zero automatic retries. This slice sent 0 requests. The 12-case corpus remains unfrozen and its 10 positive and 2 blocked expectations are retained. Exact source admission, complete request assembly/output feasibility, real extraction, real execution and account effects remain open. This slice grants no new authority and does not close T13 or start T14/T15. [Campaign rules](../specifications/monitoring/SPEC-extraction-v12-acceptance.md#L42) · [T13 open evidence](pma-t13-obligation-matrix-2026-11-16.md#L117)

## X02-T07 — Offline SELL binding and daily-volume follow-up

`2dad6ed` applies fractional padding removal only when adapting a validated native minute volume ratio. The clean checkout passed 96 regressions, with 2 existing Windows async cases deselected after the broader run stalled. The working tree passed 125 related tests. The selected checks preserve the original plan JSON, plan hashes, and the explicit minute validator's rejection of noncanonical raw input.

`15d5cc7` binds `[1024,1431)` of the exact retained source to the one Schema5 SELL and its actual price and volume leaf paths, together with the candidate content hash. The two leaves can appear in either order. The isolated checks reject source substitution, incorrect thresholds, cross-bar satisfaction, an incorrect window, and additional SELL rules. The clean checkout passed 124 regressions with the same 2 cases deselected. The result is `PARTIAL_OFFLINE` with `authority_granted=False`. The historical unbound-source baseline remains 31 `UNRESOLVED` obligations and 0 proved paths. [Offline SELL binding](evidence/2026-12-09-stock-specific-branch-retirement/008-source_x02_sell_offline.py.archive) · [Retained constructed source](../../tests/fixtures/plan_assurance/pma-x02-source.txt)

The BUY volume clause at `[743,800)` fixes D's volume comparison against the preceding 20 sessions and excludes D. It leaves the volume treatment of a suspended session unspecified. The separate resumption clause governs official-close risk confirmation. With one suspended session, a synthetic probe gave a native mean of 105 by reaching back to an older bar. Assigning zero to the absent session inside a fixed window would give 95. A current volume of 100 distinguishes the two policies. With 20 observed zero-volume bars, direct comparison is true at D volume 0 and false at 1. The existing ratio leaf gives `MISSING_INPUT / ZERO_VOLUME_BASELINE` in both cases. Daily evaluator behavior is unchanged.

## X02-T08 — Offline BUY source binding

`1c45a63` binds the exact retained BUY text `[596,1023)` and the MA20 and D declarations at `[377,408)` and `[473,520)` to the Schema5 candidate content hash and actual leaf paths. The checks cover X02-BS01–06, including the inclusive 1,000–1,100 fen range, same-day MA20, the outer `ALL` and inner `ANY`, and the 100-share next-exchange-session execution after the official close. The volume leaf verifies the declaration for the prior 20 sessions excluding D. Isolated checks exercise each alternative, require the close range for both, reject wrong offsets and windows, and accept equivalent child ordering while keeping the actual paths. The independent clean checkout passed 183 regressions, with 2 existing Windows async cases deselected. [Offline BUY binding](evidence/2026-12-09-stock-specific-branch-retirement/005-source_x02_buy_offline.py.archive) · [BUY regression](evidence/2026-12-09-stock-specific-branch-retirement/117-test_x02_buy_source_offline.py.archive)

The result remains `PARTIAL_OFFLINE` with `authority_granted=False`. When one of the prior 20 sessions is suspended, the reproduced native sample reaches back to a mean of 105. A fixed 20-session window with a hypothetical zero would give 95. If all 20 prior volumes and D are verified, direct comparison against a zero mean would pass for D volume 0 and fail for 1. The native ratio returns `MISSING_INPUT / ZERO_VOLUME_BASELINE` for both. At that review, suspension sampling and handling of a verified zero mean still required an explicit case decision. The daily evaluator and the historical source coverage baseline remain unchanged.

## X02-T09 — Fixed-session volume acceptance

On 2026-11-26, the user confirmed the interpretation of the X02 BUY volume clause `[743,800)`. D is the latest completed session in the certified calendar at the cutoff. Its baseline is the fixed 20 preceding exchange sessions. A suspended session without verified volume makes the leaf return `MISSING_INPUT`. An older bar outside the window cannot satisfy the missing slot, and suspension alone provides no zero observation. D without its own verified volume also returns `MISSING_INPUT`.

When D and all 20 preceding volumes are verified, the offline leaf applies `20 * volume(D) <= sum(prior_volumes)` using integers. With all 20 prior volumes verified as zero, D volume 0 is `SATISFIED` and D volume 1 is `UNSATISFIED`. The isolated observations also cover a positive-mean equality, a one-share excess, a fractional mean, a suspended slot with a large older observation and the 15:00 cutoff boundary.

`ba3d4c3` binds the checked leaf to the exact X02 source and candidate hash, actual volume leaf path, cutoff, certified session dates, and observed bar IDs and volumes. The independent clean checkout passed 200 focused regressions, with 2 existing Windows async cases deselected. The result remains `PARTIAL_OFFLINE` with `authority_granted=False`. The existing `DailySeries` contract has no separate field for verified volume on a suspended date. Current acceptance covers the isolated volume leaf and the admitted data shape. The shared daily evaluator and the T13 freeze gates retain their existing behavior. [Isolated volume evaluator](evidence/2026-12-09-stock-specific-branch-retirement/006-source_x02_buy_volume_offline.py.archive) · [Regression cases](evidence/2026-12-09-stock-specific-branch-retirement/118-test_x02_buy_volume_offline.py.archive)

## X02-T10 — Same-session BUY condition

`cf9eeb7` evaluates the source-bound BUY's close range, same-day MA20 and fixed prior-session volume on one revalidated `DailySeries`, one cutoff and one D. The result preserves each actual leaf path and outcome under `P AND (M OR V)`. A failed close range blocks the condition when volume qualifies. Within the range, a satisfied MA20 branch resolves the inner OR when volume is missing. When MA20 fails and volume is missing, the result is `MISSING_INPUT`. When D has no verified bar, all 3 leaves report missing input and select no earlier D.

The clean checkout passed 212 focused regressions, with 2 existing Windows async cases deselected. Six independent vectors also matched the new entry point, including verified zero-volume cases and the missing-D safeguard. The result remains `PARTIAL_OFFLINE` with `authority_granted=False`. Acceptance covers the BUY condition only. [Same-session BUY entry](evidence/2026-12-09-stock-specific-branch-retirement/004-source_x02_buy_condition_offline.py.archive) · [Combination tests](evidence/2026-12-09-stock-specific-branch-retirement/116-test_x02_buy_condition_offline.py.archive)

## X02-T11 — Offline double-close risk binding

`560b6ab` binds the exact retained source `[1432,1977)` and X02-RS01–05 to the candidate content hash, native branch path, and the effective threshold and comparator paths. The isolated check accepts the declared inclusive observation zones and one ordinary technical branch with 2 official closes strictly below 900 fen. It checks whole CORE and TACTICAL exit with retained targets `0/0`, `RESUME_FIRST_CLOSE`, and the absence of extra branches or alerts. A matching branch-level override points to its own paths. A conflicting override, narrower scope, different target, different suspension handling, or substituted source is rejected.

The synthetic native engine confirms 2 adjacent below-threshold closes, or the first official close after a verified suspension. A threshold-equal close or an unverified gap does not confirm the pair. The first possible exit is the following exchange session. X02-R06 also reproduces eligibility on a later session, so later eligibility stays open as `LATER_RISK_ELIGIBILITY`. The combined clean run passed 246 focused regressions, with 2 existing Windows async cases deselected. The result is `PARTIAL_OFFLINE` with `authority_granted=False`. Formal source admission and the T13 freeze remain open. [Offline risk binding](evidence/2026-12-09-stock-specific-branch-retirement/007-source_x02_risk_offline.py.archive) · [Risk regressions](evidence/2026-12-09-stock-specific-branch-retirement/120-test_x02_risk_source_offline.py.archive)

The historical unbound-source measurement remains 31 unresolved obligations. The new offline checks cover only the declared spans. Residual work includes the other plan-level declarations, formal mapped-source review, and runtime input and execution evidence.
