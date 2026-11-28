# PMA-X05 single-rounding proposal

**Approved for the isolated first slice.** This proposal covers the X05 ordinary BUY sizing rule and the first isolated verification slice. The existing X05 expectation remains `PASS_FOR_HUMAN_REVIEW`. The source coverage, output budget and T13 freeze remain open.

## Source and decision

Use the retained 3,388 UTF-8 bytes (1,522 Unicode code points) with SHA-256 `042a9306390fe19da801115f26e14ebf951c94dae77bc9fb2b84cba7e6b9cb29`. The independent `X05-REL-SIZING-SEQUENCE` record fixes the ATR14 input at `[972,1009)`, the 1,000-share base at `[1010,1021)`, the tiers at `[1025,1073)` and the order at `[1089,1118)`. The retained Schema8 witness with content hash `67769d8fd7c344be6d750e28a68320fae6cfba43d8feb145f13f433311c33b4b` is the legacy comparison input. [Retained source](../../tests/fixtures/plan_assurance/pma-x05-source.txt) · [Independent relation](../../tests/fixtures/plan_assurance/pma-x05-sizing-truth.json) · [Existing regression](../../tests/unit/test_pma_x05_sizing_order.py)

Use the exact offline combination `schema_version=12`, `condition-plan-v8` and `pretrade-policy-v2` for the X05 order. The carrier preserves the complete plan shape with one TACTICAL BUY, empty risk and alert lists, both exceptions disabled and no public authority. The explicit JSON codec writes sorted, compact UTF-8 JSON. The content hash uses the `plan-review-content-v9` domain, a NUL separator and that canonical JSON with `plan_id`, `version`, `name` and `metadata` omitted. The first slice covers this model, codec, hash and pure quantity calculation. Each public or persisted entry requires its own later review. [Current P2 contract](../specifications/monitoring/CONTRACT-market-linkage-p2.md#mlp2-k01--version-and-wire-ownership)

## Calculation and preserved rules

Let `B = 1000` shares. Select the multiplier `v` from the exact ratio `ATR14(D) / close(D)` on the same verified, completed official QFQ basis. The left-inclusive, right-exclusive tiers are `[0, 0.03) → 1`, `[0.03, 0.06) → 0.5` and `[0.06, +∞) → 0.25`. Use the existing ATR14 formula and warm-up. Normal or transition uses S0 and `f = 1`. Weak uses S1 and `f = 0.5`. Neither ordinary route adds a relative-strength gate. Broken or unknown conditions block this BUY. Both exceptions remain `DISABLED`. [Retained source](../../tests/fixtures/plan_assurance/pma-x05-source.txt) · [Existing ATR and P2 sizing rules](../specifications/monitoring/SPEC-market-linkage-p2.md#mlp2-s05--quantity-economics-and-timing)

Let `L` be the intersection of the verified official grid `minimum + k × increment` for integers `k ≥ 0` and positive multiples of 100 shares. `minimum` is the official minimum and `increment` is its increment. `floor_L(C)` selects the largest legal quantity at or below the exact bound `C`. It yields no candidate when that set is empty.

| Calculation | Order |
| --- | --- |
| Existing P2 | Compute `Q0 = floor_L(B × v)`. Normal uses `Q0`. Weak computes `floor_L(Q0 × f)`. |
| Proposed X05 | Compute the unrounded tier amount `B × v`, then the exact market-adjusted bound `C = B × v × f`. Compute the ordinary candidate `q = floor_L(C)` once. |

Use exact arithmetic for tier comparisons and factor multiplication. Missing or incomparable observations, missing official grid values and unavailable capacity remain blocking conditions. Once `q` is calculated, apply the 3,000-share cap and whole-quantity capacity check without changing `q`. The sizing model retains a derived quantity and adds no fixed `base_quantity`. Only TACTICAL BUY is in scope. The source retains a freeze on the selected quantity, next-exchange-session validity and one use per opportunity. `PREVIEW_ONLY` stays informational, with no minimum net reward or reward-to-risk gate and empty `level_evidence`. These source rules remain in the model through the isolated slice. [Retained source](../../tests/fixtures/plan_assurance/pma-x05-source.txt) · [Independent relation](../../tests/fixtures/plan_assurance/pma-x05-sizing-truth.json)

`calculate_x05_single_floor` takes already verified same-session ATR14 and close in fen, the market state, the official grid and known total holdings. It returns the exact upper bound, legal quantity candidate and any blocker. The result carries no authority. [Offline sizing](../../src/trade_plan_monitor/decision/x05_single_floor_sizing.py)

### Existing counterexample

With `ATR14 = 60` fen, `close = 1000` fen and WEAK, the tier amount is 250 shares and the proposed bound is 125 shares. Here the supplied prices are test operands. [Existing regression](../../tests/unit/test_pma_x05_sizing_order.py#L63)

| Minimum / increment | Existing P2 tier Q0 | Existing P2 weak bound and result | Proposed bound and legal candidate |
| --- | ---: | --- | --- |
| 100 / 100, local rule for 2026-11-02 | 200 | 100 → 100 shares | 125 → 100 shares |
| 100 / 200, synthetic | 100 | 50 → no ordinary candidate, 0 authorized in the legacy test | 125 → 100 shares |

The synthetic grid distinguishes the two calculations. The proposed 100-share result is an offline quantity candidate with no authority.

## Offline source evidence

`analyze_x05_sizing_source_offline` matches `X05-REL-SIZING-SEQUENCE` and its four retained spans to the Schema12 content hash. It checks the 1,000-share base, exact three tiers, the native single-floor policy and the 3,000-share cap. The cap, market factors and whole-quantity check use supporting spans `[318,329)`, `[745,780)` and `[781,801)`. Changed source bytes, security, base, tiers or cap and a legacy candidate are rejected. The `PARTIAL_OFFLINE` result carries no authority. Market observations, account facts and formal source admission remain separate evidence. [Source check](../../src/trade_plan_monitor/ai/source_x05_offline.py) · [Regression](../../tests/unit/test_pma_x05_sizing_order.py)

`analyze_x05_preview_source_offline` matches `X05-REL-PREVIEW-ENTRY-AND-LEVELS` and verifies two-stage entry pricing, `PREVIEW_ONLY`, 1,200-fen target and 800-fen risk estimates, no gate and empty level evidence. The legacy formal-coverage regressions reject all five global-level fields, and reject promotion to `REQUIRED` with two economic gates. The attempted spans remain `UNRESOLVED` with no bound paths. The legacy witness hash and its three P2 review issues are preserved. The result covers preview price roles. Formal admission and execution remain separately scoped. [Independent preview relation](../../tests/fixtures/plan_assurance/pma-x05-preview-truth.json) · [Preview regressions](../../tests/unit/test_pma_x05_preview_source.py)

`analyze_x05_fee_source_offline` matches `X05-REL-FEE-APPLICATION` to the same Schema12 content hash. It binds identity and applicability to `[1279,1394)` and charges and slippage to `[1396,1520)`. The `CORPUS_FEE` table is `v1`, in `CNY`, applies only to `600000.SH` and is effective from `2026-11-02` through `2026-12-31` inclusive. Its `ESTIMATE` provenance date is `2026-11-01`. Commission is `0.0003` with a 500-fen minimum. The only components are `STAMP` at `0.0005` on `SELL` and `TRANSFER` at `0.00001` on `BOTH`, each with `included_in=null`. Buy and sell slippage are each 1 fen. The analysis rejects changed values, swapped component rates and misbound spans. Its `PARTIAL_OFFLINE` result carries no authority. [Independent fee relation](../../tests/fixtures/plan_assurance/pma-x05-fee-truth.json) · [Fee regressions](../../tests/unit/test_pma_x05_fee_source.py)

## T13 single-case evidence reconciliation

`PMA-X05` remains a Chinese `CONSTRUCTED_NATURAL_LANGUAGE` positive with expected `PASS_FOR_HUMAN_REVIEW`. The retained standalone source covers `[0,1522)` in Unicode code points, occupies 3,388 UTF-8 bytes and has no A/B partition or predecessor. Its source SHA-256 is `042a9306390fe19da801115f26e14ebf951c94dae77bc9fb2b84cba7e6b9cb29`. [Retained source](../../tests/fixtures/plan_assurance/pma-x05-source.txt) · [Acceptance specification](../specifications/monitoring/SPEC-extraction-v12-acceptance.md#eva-s02--frozen-corpus-and-independent-truth)

The clean snapshot at `53de19f` passed 69 focused tests across sizing, preview and fee verification. A separate in-memory check passed one decoded Schema12 candidate and the same retained bytes to all three analyzers, then compared each result with the independently computed source hash, candidate hash and truth fixture quotes. All three returned candidate content SHA-256 `e20561ecc02e17243e40f52507675c435d54783c33bd17cc663d3d645e2a315b` and the source SHA-256 above, with `PARTIAL_OFFLINE` and `authority_granted=False`. The canonical Schema12 JSON occupies 3,386 bytes and has byte SHA-256 `ce95083aa322f45112ddc4f61a1d7c5187447a766ed9c2c4133c9c03c28a82ac`. [Sizing tests](../../tests/unit/test_pma_x05_sizing_order.py) · [Preview tests](../../tests/unit/test_pma_x05_preview_source.py) · [Fee tests](../../tests/unit/test_pma_x05_fee_source.py)

| Verified offline relation | Half-open source spans |
| --- | --- |
| `X05-REL-SIZING-SEQUENCE` | `[972,1009)`, `[1010,1021)`, `[1025,1073)`, `[1089,1118)`. Supporting spans `[318,329)`, `[745,780)`, `[781,801)`. |
| `X05-REL-PREVIEW-ENTRY-AND-LEVELS` | `[1163,1180)`, `[1139,1162)`, `[1181,1197)`, `[1212,1229)`, `[1241,1257)`. |
| `X05-REL-FEE-APPLICATION` | `[1279,1394)`, `[1396,1520)`. |
| `X05-REL-DATE-AND-HUMAN` | `[31,70)`. |
| `X05-R-BOARD-INDEX` (index identity) | `[331,402)` within `[331,413)`. |
| `X05-R-BOARD-INDEX` (trading-date alignment) | `[403,413)` within `[331,413)`. |
| `X05-R-BROKEN-LEAVES` (strict breakdown comparisons) | `[478,494)`. |
| `X05-R-WEAK-LEAVES` (strict weak-state conditions) | `[495,520)`. |

`analyze_x05_activation_source_offline` binds `[31,70)` to the same Schema12 content hash and retained source hash. The plan-level `DATE_RANGE` runs from `2026-11-02` through `2026-12-31`, inclusive. Explicit human enablement is a separate source requirement. Offline examples on both endpoints pass only when the enablement input is true. Even with that input, `2026-11-01` and `2027-01-01` fail the date check. Changed dates, removal of the full range, automatic enablement, rewritten source bytes and misbound spans are rejected. The examples supply hypothetical enablement and carry no authority. The result remains `PARTIAL_OFFLINE`. [Independent activation relation](../../tests/fixtures/plan_assurance/pma-x05-activation-truth.json) · [Activation regressions](../../tests/unit/test_pma_x05_activation_source.py)

`analyze_x05_board_source_offline` checks the retained `[331,413)` clause against the same Schema12 candidate and the local registry. `AUTO_BOARD` with `board-index-map-v1` resolves `600000.SH` to the broad index `000001.SH`. The result binds only the identity and the prohibition on industry-index substitution at `[331,402)`. Schema12 rejects a changed mapping version, an industry-index substitute and another board's broad index. The offline check rejects misbound spans and changed source bytes. It returns `PARTIAL_OFFLINE` with `authority_granted=False`. [Independent source evidence](../../tests/fixtures/plan_assurance/pma-x05-board-truth.json) · [Index identity regressions](../../tests/unit/test_pma_x05_board_source.py)

`analyze_x05_session_alignment_offline` binds `[403,413)` using the same Schema12 candidate, retained source hash and verified board mapping. In isolated examples, `600000.SH` and `000001.SH` pass only with official observations on the same calendar-certified decision session that are both available by the shared cutoff. A supplied observation from another trading date and a misbound clause are rejected. Missing observations, an unverified decision session, late data or an intraday index bar leave `MISSING_INPUT`. The result is `PARTIAL_OFFLINE` with `authority_granted=False`. [Independent source evidence](../../tests/fixtures/plan_assurance/pma-x05-board-truth.json) · [Trading-date regressions](../../tests/unit/test_pma_x05_session_alignment.py)

`analyze_x05_broken_source_offline` binds `[478,494)` to the same Schema12 candidate, retained source and aligned daily observations. It checks `I < L20 AND I < M60`. `I` is the official index close on `D`. `L20` is the minimum low of the preceding 20 trading sessions, excluding `D`. `M60` is the mean of the 60 closes through `D`. Both comparisons must be strictly true. Equality on either side fails when both inputs are available. Missing observations leave the offline result `MISSING_INPUT`, including when the other comparison is false. An `OR` assertion, a source rewrite or a misbound clause is rejected. The result remains `PARTIAL_OFFLINE` with `authority_granted=False`. [Independent breakdown evidence](../../tests/fixtures/plan_assurance/pma-x05-broken-truth.json) · [Breakdown regressions](../../tests/unit/test_pma_x05_broken_source.py)

`analyze_x05_weak_source_offline` binds `[495,520)` to the same Schema12 candidate, retained source and aligned daily observations. It checks `NOT(BROKEN) AND I < M20 AND M20 < M20_5` using the breakdown result and both averages from the same snapshot. `M20` covers 20 closes through `D`. `M20_5` covers 20 closes from `D-24` through `D-5`, inclusive, on the verified trading calendar. A true breakdown or equality in either comparison makes the condition false when inputs are complete. A missing observation leaves the offline result `MISSING_INPUT`, including when another condition is known false. `OR` assertions, source rewrites and misbound clauses are rejected. The result remains `PARTIAL_OFFLINE` with `authority_granted=False`. Normal or transition remains pending. [Independent weak-state evidence](../../tests/fixtures/plan_assurance/pma-x05-weak-truth.json) · [Weak-state regressions](../../tests/unit/test_pma_x05_weak_source.py)

Evidence still needed for the X05 freeze candidate

| Gap | Evidence required |
| --- | --- |
| Complete independent truth and source coverage | The retained unfrozen proposal (`corpus-truth-proposal-semantic-review-unfrozen-20261028.json`, SHA-256 `0f31b793289c24cc123bfffb19326ff1719de2de9b531d3d14ce05b459898c07`) also defines `X05-REL-COMPLETE-P0`. Verify market-state order and its missing-data branch, `S0`/`S1`/`S2` with their own sessions and windows, ordinary-route separation from relative strength, legal grid, whole-quantity rule, frozen signal quantity, next-exchange-session validity, one use and both disabled exceptions. Complete the remaining atomic bindings, including QFQ and formula declarations, T+1, price tick and special-state handling, unknown account facts, conflict/priority/invalidation rules and the TACTICAL-only scope. |
| Versioned representation and admission | `EVA-S03` retains the Schema8 v12 baseline and its original positive expectation. The exact Schema12 single-floor representation has offline evidence. It still needs an approved, versioned extraction representation with complete reproducible source mappings and proof that all required relations survive the output and source review. The historical Schema8 witness and its three P2 diagnostics remain part of the baseline record. |
| Request and output feasibility | The historical full-source v12 preflight recorded 52,253 characters against 50,000, SHA-256 `d4f62e47629df396f8e6423b722cf593412b0222dc242c2dd377fab978fc91ec`, and 0 sends. The selected exact version still needs full assembly, a prompt/contract hash and verified input length under the unchanged cap, plus evidence that the full output with all required bindings fits 4,096 tokens for the selected model and configuration. No new prompt measurement was made in this reconciliation. |
| Case manifest evidence | Complete and independently review the one-case entry. Record the original and redacted hashes (equal in the retained proposal), full text and boundaries, allowed defaults and exclusions, human-only steps, and exact prompt/schema/coverage versions, provider/model and secret-free resource configuration. Keep the original v12 baseline and the offline Schema12 result separately identifiable. |

The X05 reconciliation is `PARTIAL_OFFLINE`. The provider call count for this check is 0. The 12-case T13 freeze remains open. Independent scoring and real-provider acceptance stay in T14 and T15 respectively. [T13 matrix](pma-t13-obligation-matrix-2026-11-16.md#tom-06--twelve-case-preparation-and-campaign-audit) · [T13–T15 task boundaries](../../tasks/plan-monitor-assurance.md#pma-t13--freeze-corpus-provenance-and-independent-truth)

## Compatibility and admission boundaries

| Surface | Acceptance boundary |
| --- | --- |
| Legacy plans and evidence | Schema8 / `condition-plan-v4` / `pretrade-policy-v1` keeps the existing calculation, canonical content and `plan-review-content-v5` hash. Existing `p2-pretrade-evidence-v1`, `p2-economics-v1`, `p2-consumed-v1`, persisted reviews and frozen `backtest-run-v9` inputs keep their original identity and behavior on supported paths. `prepared-loop-plan-v1` and `prepared-loop-plan-v2` keep their respective formats and hashes. Schema9 / `condition-plan-v5` continues using its existing P2 preparation and `backtest-run-v10`. |
| Plan and draft codecs | Existing complete-plan JSON/YAML codecs and the generic JSON draft codec retain their supported versions. Verify rejection of the proposed carrier at their existing read and write entry points. Putting the proposed quantity policy under the legacy Schema8 identifiers must also fail. The proposed explicit offline reader accepts only its exact version combination and rejects legacy or mismatched input. |
| Public and persisted paths | Draft save, review preview and confirmation, activation, economics preview, frozen preparation and selection, and runtime or replay admission remain closed to the proposed carrier in the first slice. Rejection precedes persistence, authority, signal creation or execution. Legacy behavior and rejection diagnostics stay on their respective supported paths. |

The table describes the compatibility checks for the proposed carrier. The retained source and its Schema8 witness already exist. Schema12 uses the explicit offline entry points `load_schema12_plan_json`, `dump_schema12_plan_json` and `schema12_plan_content_sha256`. [Plan readers](../../src/trade_plan_monitor/domain/plan_codec.py) · [Draft reader](../../src/trade_plan_monitor/domain/daily_plan_validation.py) · [P2 evidence contract](../specifications/monitoring/CONTRACT-market-linkage-p2.md#mlp2-k03--evidence-api-and-freezing) · [Frozen preparation](../../src/trade_plan_monitor/backtest/preparation_review.py) · [Frozen replay dispatch](../../src/trade_plan_monitor/backtest/loop_input.py) · [Existing isolation pattern](../specifications/monitoring/SPEC-x09-fixed-indicator-threshold.md)

The retained witness still returns two `P2_LEVEL_EVIDENCE_REQUIRED` issues and one `P2_LEVEL_REFERENCE_MISMATCH` in the existing review. This is a separate admission gap from the `PREVIEW_ONLY` calculation. The sizing slice leaves that review behavior in place and adds no level evidence. [Existing P2 review](../../src/trade_plan_monitor/ai/p2_review.py)

## Minimum offline acceptance

| Check | Required result |
| --- | --- |
| Original and round trip | Verify the source hash, the four spans and the exact rounding relation. Explicit JSON decode → canonical encode → reread preserves the policy and its new content hash. The retained Schema8 witness keeps its existing content hash and two-stage calculation. |
| Branches and tier boundaries | With `close = 1000` fen and grid 100/100, use ATR values `29.999, 30, 59.999, 60` fen. Verify multipliers `1, 0.5, 0.5, 0.25`, normal/S0 candidates `1000, 500, 500, 200` and weak/S1 candidates `500, 200, 200, 100`. |
| Ordering and grid | Reuse both rows of the counterexample and compare the exact unrounded bounds. Minimum/increment 200/100 under the 125-share bound yields no candidate. Both disabled exceptions stay unavailable, including when the other inputs would qualify. |
| Unknowns and whole capacity | Missing or incomparable ATR/close, a zero close, unresolved market state, missing minimum or increment, or unknown capacity blocks. For `q = 100`, remaining capacity 100 fits and 99 blocks the whole candidate. The planned 100 stays visible when only capacity blocks. |
| Preview and old entry rejection | Preserve `PREVIEW_ONLY` and empty `level_evidence`. A missing preview price or inapplicable fee schedule leaves the estimate unknown and adds no sizing gate. Verify the rejection matrix above with the new carrier, a mixed version pair and the new policy disguised as Schema8. Verify existing Schema8/9 compatibility with retained fixtures. All results are offline and carry no authority. |

The first slice is authorized for offline validation. Full X05 source admission and the T13 freeze remain open.
