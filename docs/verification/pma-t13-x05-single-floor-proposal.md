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
