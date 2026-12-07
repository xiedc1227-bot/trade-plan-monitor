# Yuegui QFQ continuity and route-stop verification

Verification date 2026-12-07, Asia/Shanghai. This report follows the [approved QFQ supplement](../specifications/monitoring/SPEC-qfq-factor-equivalence.md) and the [opening attribution](2026-12-07-yuegui-qfq-pre-push-review.md).

## Implementation and scope

- The `QFQ_FACTOR_CONTINUITY_V1` contract is opt-in by executable plan hash. It preserves the strict existing factor path for unselected plans. The selected factor is backed by immediate exchange-session continuity and whole-window integer-fen equivalence, with all OHLC fields checked. Evaluation uses unrounded prices.
- The runtime saves accepted and blocked factor evidence with its evaluation. Same-day reuse is bound to the runtime generation, activation, plan hash and anchor date. A failed factor proof also blocks fact-driven re-evaluation.
- A verified factor change in the admitted window blocks ordinary conditions with fixed nominal price thresholds as `DAILY_NOMINAL_PRICE_REVIEW_REQUIRED`. The UI asks for a post-action price review. A review receipt that would clear a previous action remains outside this change. Thresholds are never automatically converted.
- Route stops compare new official closes once. The persisted checkpoint protects a previously clear close from reinterpretation. A late official close has independent raw-close evidence, so a later adjustment anchor does not suppress the new target.
- `plan_extraction.py` passes the isolated Ruff `I001` check. The exact one-line fix already coexisted with the separate uncommitted prompt changes. The remaining mixed-worktree Ruff findings match the immediate pre-implementation comparison after normalizing line numbers.

## Same-draft offline replays

The 2026-10-08 v2 draft and the original review, source, content and coverage hashes were loaded read-only. Its isolated copies passed all 115 source obligations with 0 blockers and used 100 core, 0 tactical, 100 total shares and a 300-share cap. The formal draft remained unreviewed and inactive throughout.

| Window | Factors and eligibility | Outcome |
| --- | --- | --- |
| 2026-10-08 through 2026-10-23 | Both conflicts select 2.095 and pass fen equivalence. The 2026-10-08 bar is the baseline. Eleven subsequent official closes are evaluated. No data blockers. | A1 closes 2026-10-13 at 20.65 with volume 1.9512× its preceding 5-session mean. It enters `DAILY_BREAKOUT_RETEST_REQUIRED`. On 2026-10-14 the low is 20.02, above 19.95. On 2026-10-15 and 2026-10-16 retest volume exceeds the 60% limit. On 2026-10-19 the close is 18.52, below 19.70. The breakout path returns `DAILY_BREAKOUT_CLOSE_INVALIDATED` for the rest of the window. |
| 2026-12-07 16:39:42 | All 9 conflicts resolve, including the 5 same-precision dates. Reverse row order yields identical evidence. All OHLC comparisons across 500 bars agree in integer fen. Two distinct factor shifts remain, 2025-06-18 from 2.0581 to 2.0789 and 2026-05-29 from 2.0789 to 2.095. | A1 and A2 return `DAILY_NOMINAL_PRICE_REVIEW_REQUIRED`. The archived same-day confirmation-index evidence is unavailable downstream of that independent blocker. |

Both windows produced 0 signals, 0 reminders and 0 simulated fills. End holdings in each copy were 100 core and 0 tactical shares. The positive live closed loop remains part of future new-plan acceptance.

The October replay follows the existing historical availability convention of 15:20 for the official close. The market capture retains its actual download time. The December decision uses its actual capture time.

## Regression comparison

| Check | Opening result | This candidate |
| --- | --- | --- |
| Offline backend pytest | Duplicate module names prevented collection in the original [opening log](../superpowers/plans/2026-12-05-minimal-closed-loop.baseline.txt). | Ran all 16,943 offline tests across eight disjoint file groups with `-m "not live"`, with 4 live tests deselected. Raw results were 16,475 passed, 404 failed, 63 errors and 1 skipped. After the project-local readiness and isolated capacity reruns, 16,493 passed, 386 failed, 63 errors and 1 skipped. |
| Targeted pytest | The historical PBS and market-linkage snapshot failures were already established in the pre-implementation attribution. | 43 targeted tests passed, covering continuity, the production adapter, route stops and current OpenAPI and TypeScript snapshots. |
| Frontend `npm --prefix web test -- --run` | 103 files and 1,843 tests passed after resolving the temporary-file sandbox error. | 104 files and 1,865 tests passed. |
| `ruff check --no-cache src tests` | 201 findings. Immediate mixed-worktree comparison before implementation had 199. | 199 existing findings. No new finding relative to the immediate mixed-worktree comparison. The targeted `I001` passes. |
| Route-stop counterexample | Friday could be retroactively marked as a breach and miss Monday execution. | Friday 1,972 fen remains clear at a 1,970 fen threshold. Monday 1,960 fen confirms on Monday and executes Tuesday for 200 tactical and 0 core shares, including the case where the official close arrives Tuesday at 08:00. |

The readiness browser fixture specifically requires a project-local `.pytest_cache` temporary directory. Its 17 tests all passed on the candidate when rerun there, and all 17 passed in the pre-implementation snapshot under the same condition. The raw full-suite shards also retain the first attempts made with an external temporary directory.

Four X05 tests passed at opening and at `080f4ea`, then first failed at `17add79`. Adding the entry routes to the shared response schema grew the prompt from 49,403 to 52,636 characters, above the 50,000-character ceiling, and changed the evidence hash. The implementation candidate and pre-implementation `ee974cf` generate identical bytes. This earlier branch regression remains open.

The 56 Schema10 preparation-store results comprise 17 failures and 39 setup errors. Their test identities match the earlier full run exactly. The fixture is missing the existing ignored file `data/verification/2026-10-17-predecessor-continuity/02-20260928-092555.txt`. Representative cases reproduce in the opening overlay, pre-implementation commit and candidate.

The ten-symbol 252-session capacity test took 120.87 seconds for one replay in the parallel run against a 120-second threshold. The test passed by itself after all eight groups ended. All 449 remaining failures and errors match exact test identities in archived earlier runs, including historical API projections, missing Schema10 evidence and the four previously introduced X05 failures.

No real v14 or Webhook request was issued. The formal database was opened read-only for replay inputs and proof comparison. There was no commit or push.
