# PMA-T13 X02 read-only admission gap

> Historical X02 admission review. The fixed-source verifier and its case-specific regressions were retired. The findings, source evidence and recorded decisions are retained. The current product verifies source admission through its generic review path. See the [read-only archive guide](../operations/stock-specific-archives.md).

The same complete synthetic Schema5 candidate was used for the BUY, SELL and double-close risk. The retained X02 source is a constructed acceptance case. Its expected outcome is still `PASS_FOR_HUMAN_REVIEW`. The three isolated proofs returned `PARTIAL_OFFLINE` with `authority_granted=False`. The existing admission assessment returned `BLOCKED` with `authority_granted=False`. [Independent source truth](pma-t13-x02-source-truth-2026-11-26.md) · [Acceptance matrix](../specifications/monitoring/SPEC-extraction-v12-acceptance.md)

## Fixed inputs

| Input | SHA-256 |
| --- | --- |
| `pma-x02-source.txt`, exact UTF-8 bytes | `de189ccc330601cdb9349f295497f388483dc847f6ee2ee9c18794b63ed11b28` |
| `pma-x02-candidate.json`, exact canonical Schema5 JSON bytes | `217a70f627e1250b00b45277e68a191aad904deb21cde5136eae74132ce4bbb8` |
| Candidate semantic content, identical for the executable plan and review draft | `b6dba5654607d2e08e13888003d935308809bdbe760e7b90133c6201b64e803d` |

The fixture has `schema_version=5`, `execution_version=condition-plan-v1`, and one BUY, one SELL, and one ordinary risk branch. Its synthetic plan and rule IDs let all three checks use the same decoded object. The canonical codec round-trips the exact fixture bytes and both contracts compute the same candidate content hash. [Retained source](../../tests/fixtures/plan_assurance/pma-x02-source.txt) · [Fixed candidate](../../tests/fixtures/plan_assurance/pma-x02-candidate.json)

## Admission gap

The table below records the original unbound baseline. Later results are recorded separately. [Position cap proof](#position-cap-proof) · [Cumulative review mapping](#cumulative-review-mapping)

The half-open ranges use offsets in the retained ASCII source. Counts are existing server clauses, each returned as one `UNRESOLVED` obligation. The ranges include the separator newline after each paragraph. The three offline bindings end immediately before their paragraph separator.

| Source range | Obligations | Checked on the fixed candidate | Remaining admission gap |
| --- | ---: | --- | --- |
| `[0,228)` · Security, dates and position | 4 | `600000.SH` on `SSE`, inclusive `2026-11-02` through `2026-12-31`, 3,000-share cap and unspecified CORE/TACTICAL allocation. | Formal proof of the identity, dates, manual activation and position declarations. Manual activation still needs its own authorized workflow evidence. |
| `[228,596)` · Quote, indicators and settlement | 7 | One-fen tick, QFQ, one verified provider, comparability with the current quote, `daily-ta-v2`, MACD minimum 500, `BLOCK_UNVERIFIED` and T+1 declarations in the candidate. The BUY uses MA20 period 20 and D at offset 0. | Formal proof of the market-data and settlement clauses, including the MA60 and RSI14 observation declarations and 500-observation requirement. Runtime use separately needs authenticated comparable data, verified market state and sellable inventory. |
| `[596,1024)` · BUY | 3 | `[596,1023)` binds 100 TACTICAL, inclusive close 1,000–1,100 fen, same-D MA20 or fixed 20-session volume, official close and `NEXT_EXCHANGE_SESSION_ONLY`. The isolated evaluator uses one certified series, cutoff and D. Missing verified volume yields `MISSING_INPUT` for that leaf. With 20 verified zeros, D volume 0 satisfies it and D volume 1 fails it. | Source-owned proof of the nested relation, exact paths, quantity, one-shot behavior, execution window and risk/review invalidation. An actual action also needs verified inputs and the sizing gates below. |
| `[1024,1432)` · SELL | 4 | `[1024,1431)` binds 100 TACTICAL at `CURRENT_SESSION` using the same completed 5-minute bar, strict close below 950 fen and volume at least 1.5× the mean of the previous 3 contiguous completed bars, without a pressure-zone prerequisite. | Source-owned proof of same-bar identity, thresholds, window, one-shot behavior and independent scope, with actual completed-bar and inventory evidence needed for action. |
| `[1432,1978)` · Levels and double-close risk | 7 | `[1432,1977)` binds two verified official closes strictly below 900 fen. After an intervening verified suspension, the second close is the first official close after resumption. CORE/TACTICAL retained targets are 0/0 and the earliest exit is in the following exchange session. Later native eligibility was reproduced and tracked as `LATER_RISK_ELIGIBILITY`. The candidate has zero severe branches and zero alerts. | Formal proof of zones, strict threshold, confirmation sequence, suspension transition and scope. `X02-R06` passed isolated acceptance for suspension, execution restriction and a synthetic partial fill. Formal source admission remains open. [Decision and isolated acceptance](#x02-r06) |
| `[1978,2285)` · Conflicts, account and sizing | 6 | The candidate declares severe-before-ordinary and blocks conflicting ordinary BUY/SELL. The constructed source supplies no actual account or fill evidence. | Formal proof of conflicts and the grid. The 100-share simulation grid requires intersection with verified official buying minimum and increment. Holdings, sellable lots, available cash, costs, approval and fill evidence are absent. |

## Read-only coverage checks

The exact server clauses, empty bindings and empty supplements gave **31 `UNRESOLVED`, 0 proven paths**. The diagnostics were `SOURCE_CONTEXT_UNVERIFIED` ×31, `DAILY_SOURCE_BINDING_REQUIRED` ×94 and `DAILY_SOURCE_CLAUSE_REQUIRED` ×31. In a separate in-memory attempt, the exact clause `[120,186)` was proposed as a `SOURCE` binding for `position.max_qty=3000` with unit `SHARES`, and its existing server clause was marked `POLICY` for that field in the trial. The result was still **31 `UNRESOLVED`, 0 proven paths**. It produced `SOURCE_RELATION_MISMATCH` at that path, with 31 source-context, 93 field-binding and 30 clause diagnostics. The pinned baseline `20c6a49` and the working-tree source coverage implementation produced identical results on both inputs. [Coverage assessment](../../src/trade_plan_monitor/ai/source_coverage.py) · [Source analysis](../../src/trade_plan_monitor/ai/source_coverage_core.py)

## Position cap proof

At `ef6c6f2`, the legacy field verifier retained the submitted `SOURCE` binding for `position.max_qty=3000` with unit `SHARES`. The independent coverage assessment required that path and its owning clause in `proven_paths`. Neither the existing literal grammar nor the declaration parser recognized the English cap. The server clause `clause-2f5c3eca523022d4` at `[120,186)` also contains the separate manual activation phrase. With no independent path proof, the submitted binding received `SOURCE_RELATION_MISMATCH`.

`bc8c044` recognizes the cap in the complete Schema5 simulated-plan opening paragraph and independently checks the source's security, market and exact share quantity against the candidate. The source and candidate hashes above are unchanged. In the same canonical clause it proves `position.max_qty=3000` at `[144,186)` and leaves manual activation at `[120,144)` as `UNRESOLVED`. With the original single-field trial mapping, the exact cap is the sole proven path and the cap binding no longer raises `SOURCE_RELATION_MISMATCH`. Binding a different clause still raises the mismatch. Changed amounts, securities or markets, qualified or quoted cap text, historical framing and a changed opening-paragraph boundary fail the cap proof.

At `bc8c044` the formal assessment reported **1 `MAPPED` and 31 `UNRESOLVED` obligations**, with status `BLOCKED` and `authority_granted=False`. Run `python -m pytest -q tests/unit/test_x02_admission_gap.py` to reproduce the pinned checks. The clean checkout passed 1,032 focused tests with 20 existing asynchronous extraction cases deselected after the first mock extraction case stalled on Windows. The working tree passed 118 focused tests. [Pinned regression](../../tests/unit/test_x02_admission_gap.py)

## Manual activation evidence

The fixed X02 source says `with manual activation.` in `[120,144)`. At the `ab4f4f2` checkpoint the coverage analyzer returned `SOURCE_CONTEXT_UNVERIFIED` for that span. The cap proof recognizes the following quantity span only. In the candidate, `activation.mode=DATE_RANGE` defines ordinary eligibility from `2026-11-02` to `2026-12-31` inclusive. `MANUAL` is the no-window variant of the same date-eligibility model and rejects the range fields. A trial claiming `activation.mode=DATE_RANGE` from the manual phrase's canonical clause returns `SOURCE_RELATION_MISMATCH`.

| Operation | Required evidence |
| --- | --- |
| Confirm the review via `POST /api/v1/plan-review-confirmations` | Exact `planVersionId`, `contentHash`, `sourceHash`, `reviewEvidenceHash` and current review `expectedRevision`. The server revalidates complete current coverage against `coverageEvidenceHash` and `coverageRulesVersion`. The draft must be executable and clear of review issues. A first successful confirmation writes the review identity, revision and time, and its coverage receipt. |
| Activate via `POST /api/v1/plan-activations` | A separate explicit command carrying the same version and hashes, the current `reviewId` and `reviewRevision`, and the activation state's `expectedRevision`. The activation transaction rereads the current source/coverage receipt. Its source, content and mapping hashes, coverage revision and bundle hash, coverage evidence/rules and review binding must still match. |

The same source and candidate were saved as an inspectable draft in disposable SQLite. The in-window evaluation date was `2026-11-03`. The view reported `canConfirmReview=false` and `canActivate=false`. Review with the exact current inputs returned `SOURCE_COVERAGE_REQUIRED`, and substituting the source hash returned `SOURCE_COVERAGE_STALE`. The activation service rejected the command without a confirmed review. The direct repository call also returned `SOURCE_COVERAGE_REQUIRED`. Rereading the database found review revision 0, zero coverage receipts and no active plan or activation state.

The two isolated X02 checks and the selected review/receipt regressions passed, with **35 passed and 8 deselected** on both the working tree and clean `3e1908f` checkout with the new test. Run `python -m pytest -q tests/integration/test_x02_manual_activation.py` for the two X02 checks. At that checkpoint the manual-activation span was `UNRESOLVED` and the overall source assessment was `BLOCKED`. [Current plan declaration evidence](#plan-declaration-acceptance) [Regression](../../tests/integration/test_x02_manual_activation.py) · [Review writer](../../src/trade_plan_monitor/state/daily_review_store.py) · [Activation service](../../src/trade_plan_monitor/web/plan_service.py) · [Coverage receipt guard](../../src/trade_plan_monitor/state/source_coverage_authority.py)

## Plan declaration acceptance

The fixed source bytes and executable candidate are unchanged. The formal analyzer now proves these plan declarations with separate source spans and retains unsupported neighboring text.

| Implementation | Source range | Proven requirement |
| --- | --- | --- |
| `a4784fb` | `[120,144)` | `with manual activation.` is a plan-level `RELATION` with treatment `EXPLICIT_REVIEWED_ACTIVATION_REQUIRED` and no candidate field paths. The review receipt and separate activation command remain required. Wrong date-field binding and missing or stale review evidence are rejected. |
| `3311212` | `[0,67)`, `[68,119)` | Security and market `600000.SH / SSE` and `DATE_RANGE` from `2026-11-02` through `2026-12-31`, both inclusive. The date-field source binding belongs to the date clause. Changed bounds, identity or exclusive wording fail their proof. |
| `2d0a17a` | `[228,267)`, `[521,557)`, `[558,572)` | One-fen tick, unknown-special-state blocking and T+1 settlement. The neighboring QFQ data clause, D offset and sellable-inventory phrase retain separate unresolved spans. |

The clean checkout and working tree both return **7 `MAPPED`, 28 `UNRESOLVED`, 9 proven field paths** and `BLOCKED` with `authority_granted=False`. Reusing the fixed candidate in the three offline rule binders leaves 3 formal obligations for BUY, 4 for SELL and 7 for double-close risk unresolved in their exact spans. Their existing offline results remain `PARTIAL_OFFLINE`.

The clean checkout passed 299 focused regressions. The review and receipt selection passed 47 cases on the working tree and clean checkout, with 8 deselected. Run `python -m pytest -q tests/unit/test_x02_admission_gap.py tests/integration/test_x02_manual_activation.py` for the pinned checks. [Source regressions](../../tests/unit/test_x02_admission_gap.py) · [Review and activation regressions](../../tests/integration/test_x02_manual_activation.py)

## SELL formal source proof

`a9cb6af` uses the retained X02 source and fixed Schema5 candidate to rebuild one SELL relationship, then assigns only the stated fields to their owning clauses. All four canonical spans at `[1024,1094)`, `[1095,1181)`, `[1182,1391)` and `[1392,1431)` are `MAPPED`. They prove the single independent 100-share TACTICAL SELL, two leaves on the same completed five-minute bar, strict price below 950 fen, volume at least 1.5 times the mean of the preceding 3 contiguous completed bars, `CURRENT_SESSION` and `ONCE_PER_RULE`. The relation requires no pressure-zone precondition and requires the completed minute bar for confirmation. Rule ID, status, validity mode and invalidation still lack formal field proof. The four spans contribute 17 newly proven paths, so whole-plan coverage is **11 `MAPPED`, 24 `UNRESOLVED`, 26 proven paths**, with status `BLOCKED` and `authority_granted=False`.

The exact price binding passed. Wrong scope, clause, window, price, volume threshold, candidate shape and replaced source bytes were rejected. The proof follows the actual leaf paths after equivalent reordering. Independent focused regressions passed on the clean checkout (297) and the working tree (314). Run `python -m pytest -q tests/unit/test_x02_admission_gap.py tests/unit/test_x02_sell_source_offline.py` for the pinned SELL acceptance. [Pinned regressions](../../tests/unit/test_x02_admission_gap.py)

The read-only BUY probe independently reproduced the remaining runtime gap on the same candidate, day and certified series. For an unverified suspended session inside the prior 20, the shared evaluator returned `SATISFIED` and the fixed-window evaluator returned `MISSING_INPUT`. With all 20 verified prior volumes equal to zero, the shared evaluator returned `MISSING_INPUT` both when current volume was 0 and when it was 1. The fixed-window evaluator returned `SATISFIED` and `UNSATISFIED`, respectively.

## BUY execution and double-close confirmation

- `260ea1e` maps the BUY execution clause at `[871,1023)` to the fixed candidate. The separate relation verifies the whole planned quantity only in the next exchange session, one occurrence per rule, and cancellation by risk or reviewed invalidation. It owns only the rule's `execution_window`, `independent_signal.mode` and `invalidation`. The first two BUY clauses stay unresolved. The shared volume check still counts bars across a suspended session and reports missing input for a verified zero baseline. The strict 20-session witness remains isolated.
- `f379228` maps the ordinary technical risk confirmation clause at `[1508,1694)`. It verifies a 900-fen threshold, strict `LT`, and `TWO_OFFICIAL_CLOSES`. A changed cutoff, an inclusive threshold or replaced wording cannot acquire that source proof. The other six risk clauses retain unresolved status. R06 residual exit after suspension, restriction or simulated partial fill keeps its separate isolated acceptance.

The source, candidate bytes and semantic content hashes were rechecked on both copies. Current coverage is **13 `MAPPED`, 22 `UNRESOLVED`, and 33 proven paths**. The three rule spans report SELL 4 mapped, BUY 1 mapped and 2 unresolved, and risk 1 mapped and 6 unresolved. The complete case remains `BLOCKED` with `authority_granted=False`. The independent regression selection passed 305 tests on the clean checkout and 322 on the working tree, including the R06 isolated tests. [Pinned coverage regressions](../../tests/unit/test_x02_admission_gap.py) · [R06 isolated regressions](../../tests/integration/test_x02_deferred_risk.py)

## X02 MA60 candidate field gap

The retained source says `MA60 period 60,` at `[410,425)`. Review of the fixed Schema5 candidate and its executable policy found only one dynamic indicator reference, the BUY's `MA20` with period `20`. The candidate has no MA60 observation field or condition parameter. `[410,425)` remains `UNRESOLVED` with no proven path. [Pinned candidate](../../tests/fixtures/plan_assurance/pma-x02-candidate.json) · [Monitoring and reference models](../../src/trade_plan_monitor/domain/daily_plan_models.py)

The read-only recheck at `a5f81b8` verified the pinned source, candidate bytes and semantic content hashes. Coverage remains **24 `MAPPED`, 12 `UNRESOLVED`, and 53 proven paths**. Overall admission stays `BLOCKED` with `authority_granted=False`. RSI14 and MACD remain separate checks. [Coverage regression](../../tests/unit/test_x02_admission_gap.py)

## X02 RSI14 candidate field gap

The retained source says `RSI14 period 14` at `[426,441)`, within the server clause `[426,510)`. Review of the fixed Schema5 candidate and its executable policy found no RSI14 observation field or condition parameter. The only dynamic indicator reference is the BUY's `MA20`. The RSI14 fragment has no proven path, and `[426,510)` remains `UNRESOLVED`. [Pinned candidate](../../tests/fixtures/plan_assurance/pma-x02-candidate.json)

The read-only recheck verified the pinned source, candidate bytes and semantic content hashes. Coverage remains **24 `MAPPED`, 12 `UNRESOLVED`, and 53 proven paths**. Overall admission stays `BLOCKED` with `authority_granted=False`. MACD and the D offset remain separate checks. [Coverage regression](../../tests/unit/test_x02_admission_gap.py)

## X02 sellable inventory field gap

The retained source says ` and sellableinventory.` at `[572,595)`. The fixed Schema5 candidate has no policy field for this requirement. The adjacent T+1 declaration at `[558,572)` already maps to `trading_rules.settlement`. The sellable inventory fragment remains `UNRESOLVED` with no proven path. [Pinned candidate](../../tests/fixtures/plan_assurance/pma-x02-candidate.json)

An isolated recheck of the existing SELL execution guard used one confirmed 100-share TACTICAL signal. Unknown holdings returned `POSITION_UNKNOWN`. Known holdings with a missing or null sellable quantity returned `SELLABLE_QUANTITY_UNKNOWN`. A verified sellable quantity of zero returned `TACTICAL_SELLABLE_INSUFFICIENT`. Each case blocked execution and preserved the input values. A verified sellable quantity of 100 allowed the planned 100 shares in the same fixture. [SELL execution guard](../../src/trade_plan_monitor/decision/unified_lifecycle.py)

Coverage remains **27 `MAPPED`, 11 `UNRESOLVED`, and 58 proven paths**. Overall admission stays `BLOCKED` with `authority_granted=False`. [Coverage regression](../../tests/unit/test_x02_admission_gap.py)

## X02 buying quantity grid field gap

The retained clause `[2132,2243)` requires the intersection of the verified official minimum and increment with the positive 100-share simulation grid. In the fixed Schema5 candidate, `ordinary_rules[0].quantity=100` is the planned BUY quantity and follows the positive 100-share grid. The candidate has no separate binding field for the verified official minimum, increment, or their intersection. A trial binding of the planned quantity to this clause returned `SOURCE_RELATION_MISMATCH`. The clause remains `UNRESOLVED` with no proven path. [Pinned candidate](../../tests/fixtures/plan_assurance/pma-x02-candidate.json) · [Native quantity and trading policy](../../src/trade_plan_monitor/domain/daily_plan_models.py)

A read-only check of `quantity_preflight` used a planned quantity of 100 and synthetic minimum/increment pairs. `60/20` admitted 100, `60/30` had no valid quantity at or below 100, and `75/50` was incompatible with the simulation grid. These results characterize the existing helper. The official minimum and increment for this case still require evidence tied to the applicable security and session. [Quantity check helper](../../src/trade_plan_monitor/decision/quantity_policy.py)

Coverage remains **36 `MAPPED`, 4 `CONTEXT_VERIFIED`, 6 `UNRESOLVED`, and 77 proven paths**. Overall admission remains `BLOCKED` with `authority_granted=False`. The missing-data clause `[2244,2284)` remains a separate check. [Coverage regression](../../tests/unit/test_x02_admission_gap.py)

## X02 missing quantity data field gap

The retained clause `[2244,2284)` says `missing data blocks instead of resizing.` The fixed Schema5 candidate has no field that binds this behavior to missing official minimum or increment data. Trial bindings to `ordinary_rules[0].quantity`, `trading_rules.special_state_restrictions`, and `execution_policy.same_signal` each returned `SOURCE_RELATION_MISMATCH`. The clause remains `UNRESOLVED` with no proven path. [Pinned candidate](../../tests/fixtures/plan_assurance/pma-x02-candidate.json)

The existing `calculate_quantity` helper was checked in isolation using the fixed BUY quantity of 100. With a synthetic increment and no minimum, or a synthetic minimum and no increment, it returned `MARKET_RULES_UNKNOWN`. In both cases the base quantity remained 100, no candidate execution quantity was calculated, and the authorized quantity was zero. The fixed Schema5 BUY's formal admission for these missing inputs remains open. [Quantity check helper](../../src/trade_plan_monitor/decision/quantity_policy.py)

Coverage remains **36 `MAPPED`, 4 `CONTEXT_VERIFIED`, 6 `UNRESOLVED`, and 77 proven paths**. Overall admission remains `BLOCKED` with `authority_granted=False`. [Coverage regression](../../tests/unit/test_x02_admission_gap.py)

## X02-R06

On 2026-11-26, the user confirmed the deferred exit rule. Once both official closes have confirmed the exit, any outstanding quantity carries forward if a suspension, trading restriction, or partial fill prevents completion on the next exchange session. Continue in later tradable sessions, limited to the outstanding quantity and the verified sellable quantity. Count executed fills toward completion and exclude those shares from subsequent exits.

### Isolated acceptance

The fixed Schema5 candidate, its retained source and both candidate hashes stayed the same. The test used the native risk evaluator and reopened a temporary SQLite ledger to reread the confirmed cause, inventory and verified sellability. Quantities below are CORE/TACTICAL shares.

| Next exchange session | Later tradable session |
| --- | --- |
| Suspension limited the offer to 0/0. The confirmed cause was retained. | Offered 300/100. The ledger reached zero holdings after recording the exit. |
| Restricted liquidity limited the offer to 0/0. | Offered 300/100 after certified tradability returned. The ledger reached zero holdings after recording the exit. |
| The session offered 200/100 and recorded a synthetic partial fill of 100/0. | Offered 100/100. Another 100 CORE shares remained unsellable and the exit obligation stayed confirmed. Replaying the prior fill with its stale inventory revision was rejected. |

Run `python -m pytest -q tests/integration/test_x02_deferred_risk.py`. All 3 scenarios passed within 260 focused regressions on the working tree and on a clean `193b7f5` checkout with the new test. Partial-fill evidence uses whole-lot synthetic debits through native isolated accounting. The public simulation contract still requires the full offered quantity, and formal source admission remains `BLOCKED`. [R06 regression](../../tests/integration/test_x02_deferred_risk.py)

## Cumulative review mapping

On 2026-11-27, the fixed source and candidate at `a7c0678` passed the cumulative offline review check with 90 explicit bindings. The audit gaps fell from 65 required field bindings and 25 required clauses to 6 and 3. Independent coverage counts 41 `MAPPED` obligations, 5 `CONTEXT_VERIFIED` obligations and 84 proven source paths. The risk scope quote requires all three source clauses in order. The clean snapshot passed 507 X02, daily review and source coverage tests. The original candidate and source hashes remain as listed above. [Cumulative regression](../../tests/unit/test_x02_admission_gap.py)

| Remaining requirement | Evidence needed |
| --- | --- |
| Three rule IDs and two ordinary-rule status values | A reviewed basis for the candidate's internal values. The retained source supplies no matching declarations. |
| Ordinary SELL invalidation | An explicit reviewed basis for the SELL policy. The retained BUY invalidation clause owns the BUY field. |
| Legacy clauses `[410,425)`, `[2103,2243)` and `[2244,2284)` | An accepted legacy-review treatment for the proven MA60 declaration, verified quantity grid and missing-grid blocking. Independent source coverage verifies their relations without candidate field paths. |

At that checkpoint, formal review was `BLOCKED` with `authority_granted=False`. The check generated no review receipt or activation, and account facts remained unknown.

## Isolated current review admission

On 2026-11-27, the user approved three pathless clauses and six candidate values. Isolated SQLite first reproduced the historical 6 field gaps and 3 clause gaps. The current review accepted `[410,425)` using the MA60 registry, `[2103,2243)` using the verified BUY quantity grid, and `[2244,2284)` using the missing-grid block. It left 6 field gaps and 0 clause gaps without adding candidate paths.

| Candidate path | Explicit human supplement |
| --- | --- |
| `ordinary_rules[0].rule_id` | `x02-buy` |
| `ordinary_rules[1].rule_id` | `x02-sell` |
| `risk_branches[0].rule_id` | `x02-risk` |
| `ordinary_rules[0].status` | `ENABLED` |
| `ordinary_rules[1].status` | `ENABLED` |
| `ordinary_rules[1].invalidation` | `RISK_OR_REVIEWED_INVALIDATION`. Risk invalidation or reviewed cancellation cancels pending SELL signals. Completed fills remain recorded. |

The existing supplement endpoint recorded all six values at revision 1 as `EXPLICIT_HUMAN_OPERATION`. A subsequent preview and database reread found 0 field gaps and 0 clause gaps. Source coverage was `COMPLETE` and the version stayed `DRAFT`. The receipt table remained empty and no activation existed. Original source bytes and the candidate content hash matched on both saved versions. A missing-grid simulation kept the historical snapshot readable and returned `SOURCE_COVERAGE_STALE` for current coverage. Account facts remain unknown. The clean snapshot passed 430 focused regressions. [Isolated regression](../../tests/integration/test_x02_manual_activation.py)

## X02 offline prompt and output budget

On 2026-11-28, the offline check used the fixed source and candidate above and the committed [X02 independent truth fixture](evidence/2026-12-09-stock-specific-branch-retirement/017-pma-x02-truth.json.archive). It checked the assembled single user message with the full original source. X02 has no predecessor payload. The synthetic request used an input cap of 50,000 characters, an output cap of 4,096 tokens, a 30-second timeout and zero retries. The check loaded no user configuration.

| Prompt snapshot | Characters | UTF-8 bytes | Characters remaining | UTF-8 SHA-256 |
| --- | ---: | ---: | ---: | --- |
| Historical `plan-extract-v12`, reproduced from `81fd9af` | 47,894 | 47,924 | 2,106 | `556985054b35a57166f7e0d1b77ca9085d808e9cbf45f8b379d1476c43450bf2` |
| Committed X02 baseline `b78e18d` | 47,894 | 47,924 | 2,106 | `556985054b35a57166f7e0d1b77ca9085d808e9cbf45f8b379d1476c43450bf2` |
| Working-tree diagnostic on 2026-11-28, including pre-existing uncommitted changes | 49,457 | 49,487 | 543 | `b3fe4943afb5931101012e45573a7b9fc664a0961825157b5a1d542e0bbde697` |

All three survived `PlanExtractionRequest` input validation. A boundary probe accepted 50,000 characters and rejected 50,001. The working-tree prompt adds 1,563 characters in the JSON Schema outline. Its instructions, canonical clauses, review contract and source payload matched the committed baseline. Reproduction used Python 3.14.7 and Pydantic 2.13.4 to run `build_plan_extraction_prompt(..., prompt_version="plan-extract-v12")` against the same UTF-8 source in the two clean snapshots and the working tree. [Prompt builder](../../src/trade_plan_monitor/ai/plan_extraction.py#L234) · [Request validator](../../src/trade_plan_monitor/ai/provider.py#L134)

| Output checked using `b78e18d` | Obligations and result | Compact JSON UTF-8 bytes and SHA-256 |
| --- | --- | --- |
| Synthetic raw `CurrentPlanExtractionOutput` | All 31 canonical clauses and 91 bindings. The native parser and reread passed with the fixed candidate hash. The legacy raw review retained 6 missing field bindings and 3 unresolved clauses. | 30,393 · `a41bd72527e3e809359d85bae1095f9884e5c7cbdc66a23f573888984de42c6a` |
| Human-assisted `draft` plus `daily_mapping` | All 97 required semantic paths bound exactly once, including the six approved `HUMAN_SUPPLEMENT` bindings. In-memory current review had zero issues and coverage was `COMPLETE`. | 33,009 · `d6f59f15f704059cab53f060bec8c2b9fba27e83e81c5f51c01865dd4b332eca` |

For the raw result, apply `_x02_all_supported_review_mapping` and `build_daily_review` to the fixed draft, serialize the resulting clauses, bindings and draft with `CurrentPlanExtractionOutput.model_dump_json()`, and validate it with `_parse_untrusted_output`. The assisted check adds the six approved supplements in fixture order using the established X02 supplement IDs and reasons, then verifies the same source and candidate hashes with `build_current_daily_review`. Attempting to put the assisted bindings in `CurrentPlanExtractionOutput` fails its human-authority validator. R06 remains separately recorded as a user confirmation. [Mapping regression](../../tests/unit/test_x02_admission_gap.py#L2455) · [Supplement inputs](../../tests/integration/test_x02_manual_activation.py#L224) · [Raw output validator](../../src/trade_plan_monitor/ai/plan_extraction.py#L31)

The 4,096-token result remains **unverified**. The retained materials and local environment provided neither a matching tokenizer nor an untruncated X02 response with completion usage from the same model and configuration. These measurements establish UTF-8 byte sizes and local protocol validity. The raw output also still lacks the six field bindings, so the assisted object cannot establish an admissible raw output with all 97 bindings. This check preserved all measured output bytes. The clean snapshot passed 368 prompt-budget, X02 truth and source admission tests. It made zero provider calls, issued no receipt and left the 12-case freeze open.

## X02 ownership of the six raw v12 binding gaps

On 2026-11-28, the committed source and code snapshot `b78e18d` and the working tree gave the same result for the fixed candidate and independent truth. The raw v12 output had 91 bindings. All 6 missing paths were absent from both `daily_contract_bindings` and the independent source proof. Each exact candidate value was tested separately as `PRODUCT_CONTRACT` with an empty clause list. The wire parsed and the review refused each claim with `trading policy cannot be inferred from product contract`. The extraction result was `INVALID_OUTPUT` with `AI_FIELD_EVIDENCE_INVALID`. The registered controls of `PLAN_ACTIVE` for both ordinary-rule validity fields and `3` for ordinary risk priority passed. [Product whitelist](../../src/trade_plan_monitor/ai/daily_review.py#L306) · [Raw review adapter](../../src/trade_plan_monitor/ai/extraction.py#L273)

| Missing path | Fixed value | Independent evidence and disposition |
| --- | --- | --- |
| `ordinary_rules[0].rule_id` | `x02-buy` | The source declares one BUY. The exact rule identifier affects signal ownership and has no registered product value. Requires the existing human supplement. |
| `ordinary_rules[1].rule_id` | `x02-sell` | The source declares one independent SELL. Its exact rule identifier has no registered product value. Requires the existing human supplement. |
| `risk_branches[0].rule_id` | `x02-risk` | The ordinary risk kind and numeric priority are supported. The native fallback to `ORDINARY_TECHNICAL` when the ID is absent changes the fixed candidate hash. The exact `x02-risk` value requires the existing human supplement. |
| `ordinary_rules[0].status` | `ENABLED` | The rule model accepts this literal. The registered `PLAN_ACTIVE` control is the validity mode, and plan activation is a separate action. The BUY status requires the existing human supplement. |
| `ordinary_rules[1].status` | `ENABLED` | The same model and validity distinction applies to SELL. The SELL status requires the existing human supplement. |
| `ordinary_rules[1].invalidation` | `RISK_OR_REVIEWED_INVALIDATION` | The BUY clause at `[933,1023)` owns the pending BUY cancellation. Reusing it for SELL triggered `SOURCE_RELATION_MISMATCH`. The SELL value requires the existing human supplement covering cancellation of pending signals and preservation of completed fills. |

Replaying each approved `HUMAN_SUPPLEMENT` separately in memory reduced the current review's 6 field gaps to 5. All 6 together reached 0. The raw v12 envelope refused the human origin on every path. The original 91-binding wire remains incomplete and its historical 6 field and 3 clause gaps were preserved. The clean source snapshot passed 397 X02 truth, daily review and source coverage tests. The 4,096-token result remains unverified. This check did not register any new supplement or issue a receipt. No provider call, contract change, execution change or corpus freeze occurred. [Independent truth](evidence/2026-12-09-stock-specific-branch-retirement/017-pma-x02-truth.json.archive#L316) · [Source ownership check](../../src/trade_plan_monitor/ai/source_coverage.py#L124)

## T13 pending freeze record for PMA-X02

This record is limited to `PMA-X02` and remains pending freeze. Its source is `CONSTRUCTED_NATURAL_LANGUAGE` in English for Schema5 / `condition-plan-v1`. The full local source covers `[0,2285)` in code points. It has no A/B partition or predecessor. Its original positive expectation remains `PASS_FOR_HUMAN_REVIEW`. The independent fixture still records `UNFROZEN_INDEPENDENT_OFFLINE_ORACLE`.

| Fixed input | Rechecked identity at `b78e18d` |
| --- | --- |
| [Retained source](../../tests/fixtures/plan_assurance/pma-x02-source.txt) | 2,285 UTF-8 bytes and code points. SHA-256 `de189ccc330601cdb9349f295497f388483dc847f6ee2ee9c18794b63ed11b28`. |
| [Schema5 candidate](../../tests/fixtures/plan_assurance/pma-x02-candidate.json) | 2,998 bytes. JSON SHA-256 `217a70f627e1250b00b45277e68a191aad904deb21cde5136eae74132ce4bbb8`. Semantic content SHA-256 `b6dba5654607d2e08e13888003d935308809bdbe760e7b90133c6201b64e803d`. |
| [Independent truth](evidence/2026-12-09-stock-specific-branch-retirement/017-pma-x02-truth.json.archive) | Committed UTF-8 bytes SHA-256 `9ed40705f7009280080a55f934696d8e8ebc89c5164b7ca6bb3029f99b106961`. The 25 obligations and 31 source spans were checked against the retained source. |

| Evidence path | Field / clause gaps | Rechecked outcome |
| --- | --- | --- |
| Synthetic raw v12 output | **6 / 3** | 31 canonical clauses and 91 bindings. Parsed and reread with the fixed candidate hash. Raw review gaps remain visible and no actual provider outcome is recorded. Output SHA-256 `a41bd72527e3e809359d85bae1095f9884e5c7cbdc66a23f573888984de42c6a`. |
| Human-assisted isolated review | **0 / 0** | 97 bindings and coverage `COMPLETE`. The isolated SQLite reread found `DRAFT`, no review ID, 0 receipts and 0 activations. The assisted object SHA-256 is `d6f59f15f704059cab53f060bec8c2b9fba27e83e81c5f51c01865dd4b332eca`. |

The current review's three pathless clause acceptances yielded **6 / 0** before supplementation. The 6 bindings closed by human evidence are the three rule IDs, the two ordinary rule status values, and SELL invalidation. All remain `HUMAN_SUPPLEMENT`. Registered product defaults are separate, and `X02-R06` remains a user confirmation for deferred exits. The BUY invalidation clause belongs to BUY. These records preserve the expected raw positive and the separate observed raw and assisted results. [Evidence definitions](../specifications/monitoring/SPEC-extraction-v12-acceptance.md#L50)

The committed full v12 prompt has 47,894 characters under the 50,000-character cap. Its UTF-8 SHA-256 is `556985054b35a57166f7e0d1b77ca9085d808e9cbf45f8b379d1476c43450bf2`. The working-tree measurement above remains a separate diagnostic. **4,096-token feasibility remains unverified.** A matching tokenizer or a complete X02 response with usage for the same model and configuration is missing. This record leaves the 12-case freeze open. The recheck passed 13 focused offline tests, made 0 provider calls and issued no receipt.

## Reproduction and limits

Run the same-candidate checks from the repository with `python -m pytest -q tests/unit/test_x02_admission_gap.py`. The independent clean regression passed 274 tests, including the 5 new shared-candidate checks. Two existing Windows async cases were deselected (`current_persistent_review_and_activation` and `current_extraction_keeps_missing_review_and_mixed_conditions_visible`). On the synthetic vectors, BUY executable quantities on D, the next session and a later one were 0/100/0. SELL executable quantities on the confirming session and the next session were 100/0. The risk changed from `WAITING` at the second close's session to `RISK_EXIT` on the next session. [Regression](../../tests/unit/test_x02_admission_gap.py)

Zero provider calls were made (0/48 total), with zero automatic retries. The original trial mapping ran in memory. The isolated current review admission above supplies coverage evidence. Issuing a formal review receipt, the 12-case freeze, T14/T15 and actual execution remain open.
