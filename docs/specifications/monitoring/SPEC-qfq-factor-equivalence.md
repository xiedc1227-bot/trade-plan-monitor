# Daily QFQ factor equivalence supplement

Approved for implementation on 2026-12-07. This contract supplements [SPEC-market-data.md](SPEC-market-data.md). A push requires separate approval.

## QFQ-01 Scope

Apply the policy only when a daily stock QFQ evaluation explicitly selects this contract version. An isolated replay may select this version without altering the saved plan, source-coverage evidence, or formal activation state. Existing plan versions and replay evidence without this version continue to use their current contract. The live opt-in will be verified on a future new market plan.

For an installation, `tushare.qfq_factor_continuity_plan_hashes` selects the executable plan hashes that use `QFQ_FACTOR_CONTINUITY_V1`. The default selection is empty.

The comparison window is the exact set of official daily bars admitted for one evaluation, including warm-up bars and their certified exchange-session context. Use the same current-quote anchor date, as-of cutoff and no-look-ahead rules as ordinary QFQ admission. Execution-day official nominal open, stock and index volume, index series, source-review gates and independently specified QFQ checks retain their current contracts. No new volume evidence source is introduced.

## QFQ-02 Admission and precision

1. Before collapsing factors into a date map, retain all candidates from the same provider, symbol and applicable evidence window. Validate timestamps, identity, required date coverage and finite positive decimal values under the current admission rules. Numerically identical values are equivalent for the calculation. Preserve their supplied forms in evidence. Missing or invalid data, including a missing quote anchor, still block the calculation.
2. For each candidate configuration, calculate all four adjusted prices (open, high, low and close) for every bar. The formula in fen is `official_raw_fen × factor(bar_trade_date) ÷ factor(anchor_date)`. Round for the comparison to the nearest integer fen, with half up. Use exact decimal or rational arithmetic for this check. When a bar is on the anchor date its factor is the same numerator and denominator. When the anchor has candidates, changing it affects every other bar.
3. Every rounded price in the full window must agree across all candidate configurations. The proof may compare exact lower and upper bounds per price when the bounds account for the shared factor on the anchor day and cover every admissible configuration. A single different fen value blocks the QFQ series. Date-to-date changes from real corporate actions remain in the series. The equivalence test applies to conflicting values for one date. Factor values are never copied between dates.
4. Establish continuity before applying the fen comparison in clauses 2–3. For a conflicting date, the immediately preceding and following exchange sessions must each have a single numerical factor and those two factors must agree. On the latest exchange trading date at the evaluation cutoff, compare with the immediately preceding session alone. Select the candidate equal to the observed neighbor factor only if the match is unique. A missing or conflicted neighbor, disagreement between the two neighbors, or no unique match blocks. Preserve both supplied values and the supporting session dates and values. Equal precision and row order play no part in choosing a candidate. The whole-window fen comparison must still pass.
5. The runtime continues to use unrounded Decimal QFQ prices from the selected factors. Integer fen are for admission comparison only. On a conflict date resolved as continuous, the ratio of the selected factor to its adjacent common factor is exactly 1, so resolving the conflict introduces no sub-fen price difference relative to that factor. QFQ across genuine changes still uses the existing anchor and unrounded arithmetic.

## QFQ-03 Evidence and failure

Bind the proof to the contract version, provider response identity or digest, symbol, acquisition and evaluation cutoffs, comparison window and anchor date. Record each conflict date, all supplied candidate values, the adjacent-session evidence, selected value or reason for blocking, the rounding rule, and the per-bar OHLC comparison results or reproducible extrema. A divergent result records at least the first bar and field that differ and each value used to demonstrate the difference. Missing data or an unresolved continuity check records the affected dates and available values.

Persist the evidence for accepted and blocked evaluations under the existing evidence ownership and expiry rules. The same immutable evidence and evaluation window must produce the same decision regardless of row order. A blocked series cannot confirm an A1 or A2 signal through a fallback.

## QFQ-04 Acceptance

| Case | Expected result |
| --- | --- |
| Continuity with equal fen prices | Compare all actual window bars and all OHLC fields. The 9 conflicts captured on 2026-12-07, including 5 same-precision dates, all have a unique continuity match. Prove fen equivalence and candidate row order invariance, including a latest-session conflict. |
| Price differs at fen precision | A difference in just one historical or current OHLC field blocks even when continuity selects a candidate. Cover an anchor candidate that changes earlier bars. |
| Missing factor | An absent in-window bar factor or quote-anchor factor blocks. A verified suspension without a bar follows the existing calendar contract. |
| Genuine corporate action | Preserve a verified factor change on its actual dates. A conflicting date with different factors on its two adjacent dates is blocked. For ordinary conditions with fixed nominal thresholds, an action before or on the reviewed price-basis date passes this gate. An action after the basis date returns `DAILY_NOMINAL_PRICE_REVIEW_REQUIRED`. |
| Old plan compatibility | The same duplicate-date evidence is still rejected under the old contract. Conflict-free legacy outputs and stored evidence retain their existing meaning. |
| Route stop across a new QFQ anchor | Friday at 1,972 fen stays clear of the 1,970 fen stop. Monday at 1,960 fen confirms the stop on Monday, with execution Tuesday for 200 tactical shares and 0 core shares. |

Use the same saved 2026-10-08 Yuegui draft for the historical window through 2026-10-23 and the 2026-12-07 official close. Keep initial holdings at 100 core shares and 0 tactical shares, with a maximum 300 shares. Report the exact A1 breakout disposition, evidence and remaining blockers. Positive live closed-loop acceptance is reserved for a future new market plan. Keep the formal draft at its current state.

## QFQ-05 Corporate actions and route stops

A genuine factor change inside the admitted window blocks ordinary price conditions that depend on fixed nominal thresholds only when the change occurred after the reviewed plan's price-basis date. For the exact active reviewed version, prefer an explicit plan-wide effective date in its saved source, then an explicit writing date. Use the bound review's Shanghai confirmation date when the source has no unambiguous plan date. A reporting period, volume reference, route start or individual execution date does not establish the plan-wide price basis. An action on the price-basis date is already inside that basis and does not trigger this gate.

Generic date labels apply to the primary plan metadata. A canonical standalone root activation date also qualifies there when it matches the reviewed activation. Dates in the background or research attachment carry no decision authority. Persist the price-basis date and its source or review provenance with the action dates after it. Keep the original QFQ proof for the full input window. A blocked ordinary nominal threshold requires plan review at post-action prices. No threshold is automatically converted. Measurements independent of fixed nominal thresholds can still use certified inputs under their existing contracts.

A held route stop confirms against a new official close once. Preserve the outcome of an already evaluated official close when a later anchor changes. A newly certified close can still trigger protective exit under the route's existing stop and next-session execution rules. If it arrives after the evaluation anchor has advanced, use the target's independently identified official nominal close.
