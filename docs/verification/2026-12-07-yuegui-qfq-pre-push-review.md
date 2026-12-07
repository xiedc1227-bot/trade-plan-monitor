# Yuegui QFQ decision and pre-push review

Checked 2026-12-07, Asia/Shanghai. Reviewed local `main` at `ee974cf`, nine commits ahead of local `origin/main` at `ad039b2`. The starting worktree already contained unrelated uncommitted changes.

## Current-session decision

At 16:39:42, the captured Tushare response confirmed the 2026-12-07 Shenzhen session and all 500 official stock bars from 2024-11-15 through 2026-12-07. The single production-range factor response held 509 rows for 500 dates. The anchor for 2026-12-07 was 2.095. Nine earlier dates had duplicate values in that same response.

| Trade dates | Candidates |
| --- | --- |
| 2025-03-31, 2025-04-30 | 2.0581 and 2.058 |
| 2025-08-29, 2025-09-30, 2025-12-31, 2026-03-31, 2026-04-29 | 2.0789 and 2.0788 |
| 2026-06-29, 2026-09-30 | 2.095 and 2.0949 |

The existing Tushare adapter accepted the 500 official bars and rejected the factor response with `INVALID_RESPONSE`. The existing production preparation maps that failure to `DAILY_QFQ_PROVIDER_UNAVAILABLE` before obtaining the confirmation index. The captured inputs were passed to the existing decision service in an isolated SQLite database using that mapping and the unmodified 2026-10-08 v2 draft. The clone matched the saved plan and review evidence and passed all 115 source obligations. Today's decision output contained the blocker, 0 signals and 0 events. Holdings stayed at 100 core, 0 tactical, and 100 total shares with a 300-share cap. This confirms that the actual current close was blocked during fresh acquisition. No cached same-day QFQ series was available for this check. The formal draft remained unreviewed and inactive.

The local evidence bundle contains `today/2026-12-07/source-summary.json`, the original response projections, and the isolated `result.json` under `.minimal-loop-work-20261205/yuegui-qfq-contract-dec7/` in the workspace. SHA-256 of the factor response projection is `ce1df66ba3b8d4d1da3efb50caaed789a19c7d88698d3eb097bb295014425e46`.

## Opening baseline attribution

The [original opening baseline](../superpowers/plans/2026-12-05-minimal-closed-loop.baseline.txt) was recorded at `a574d91` with its opening worktree overlay.

| Check | Opening baseline | Current attribution |
| --- | --- | --- |
| Offline pytest collection | Exit 2 due to duplicate test module names. | The mixed worktree collected 16,917 tests and excluded 4 live tests. The Git-only `ee974cf` snapshot stopped on a browser fixture that needs gitignored `build/pbs/t12/a11/build.json`. That fixture predates the nine commits. Ignoring that fixture for collection diagnostics yielded 16,449 tests with 4 live tests excluded. |
| PBS fixed-history projection | Both compatibility profiles fail in a reconstructed opening overlay. | Both still fail in the Git-only and mixed trees. The Git-only projection hashes are identical at `ad039b2` and `ee974cf` for both OpenAPI and TypeScript outputs. The mixed v1 hash also matches the December 6 feature starting point, `52e04e0a…4882a`. |
| Market-linkage compatibility | Three pre-existing failures. The two schema comparisons first reported `DailySeries.bars.maxItems`, and the version list expected 5–9 while returning 5–10. | All three recur. The Git-only snapshot first reports `ResearchConditionEvidence` in both schema comparisons, also observed in the opening Git-only snapshot. The mixed worktree first reports 501 vs 500 at `DailySeries.bars.maxItems`. Both still return 5–10. |
| Current OpenAPI | Reconstructed opening overlay had generated/checked-in differences. | Both current trees passed the three checks for deterministic checked-in OpenAPI, bilingual approval, and generator check. The eight-item subset totals 3 passed and 5 failed in each tree, with the five failures attributed above. |
| Ruff | 201 findings in the opening worktree overlay. | Current mixed tree has 199. The directly comparable Git-only snapshots give 183 at `ad039b2` and 184 at `ee974cf`. The added finding is `I001` at `ai/plan_extraction.py:3`, introduced by `ee974cf`. |
| Frontend unit tests | 103 test files and 1,843 tests passed on rerun after a sandbox `EPERM`. | Opening evidence only. The current verification did not rerun these tests or complete a full pytest run. |
| Condition-plan browser fixture | Line 79 could not confirm review. The abbreviated source triggered 7 `SOURCE_CONTEXT_UNVERIFIED` issues under v1. | `30dd17f` supplied the complete source fixture. The archived offline run passed 3 condition-plan and market-linkage tests, and the sibling run passed 10. |
| Schema11/X09 lifecycle intermediate run | An intermediate run after `d8719ee` produced 18 failures and 23 setup errors, all in `test_daily_conditions.py` because the legacy model lacked `buy_lifecycle`. | `3df177d` restored compatibility. All 48 tests in that file passed in each of the opening overlay, current mixed worktree and Git-only `ee974cf` snapshot with Windows checkout line endings. Four separate X01 checks require the Windows CRLF fixture bytes. The fixture blob has been unchanged since opening. |

Current subset logs and source hashes are kept in the evidence bundle under `baseline-*`. The collection checks used `pytest --collect-only -m "not live"`. The matched subset used `pytest -m "not live"` with the PBS projection, three OpenAPI checks and market-linkage compatibility selectors. The Git-only and mixed trees were checked independently. The opening baseline was preserved.

## Overall review

All 62 targeted tests passed offline on the Git-only `ee974cf` snapshot. The six files cover route stop, v14 risk mapping, confirmation index, alternate entry route lifecycle, A2 MA20 exchange sessions and the post-exit buy lock.

- **P1. A real QFQ anchor change can move an already clear route stop into the past.** In an offline counterexample, Friday's close of 1,972 fen is initially clear of the 1,970 fen route-stop line. Monday's new anchor moves Friday to about 1,952.475 fen in the recomputed history. The service replays candidate closes with the new anchor and the stop can latch Friday. At Monday's official evaluation the Monday execution window is already expired, even though Monday's new close of 1,960 fen should confirm for Tuesday execution. Evaluating Monday alone produced a Tuesday exit for 200 tactical and 0 core shares. This is a reproducible code issue, with the example driven by synthetic inputs. [Daily replay](../../src/trade_plan_monitor/runtime/daily_service.py#L863) · [Route-stop comparison](../../src/trade_plan_monitor/decision/daily_risk.py#L330)
- **Pending contract decision.** Agreement in whole fen can coexist with different strict-threshold outcomes because current QFQ comparisons use prices below fen precision. The draft proposes keeping the chosen higher-precision series for evaluation and reserving whole-fen rounding for admission proof. It also proposes blocking where distinct values tie at highest precision, a case observed in the December 7 response. [QFQ supplement](../specifications/monitoring/SPEC-qfq-factor-equivalence.md)
- **P2. New Ruff import-order finding.** The nine-commit range adds the Git-only `I001` recorded above. The range passes `git diff --check origin/main..HEAD`. [Import group](../../src/trade_plan_monitor/ai/plan_extraction.py#L3)

After the supplement is approved and implemented, rerun the same saved draft against the same historical window. Publish the A1 breakout finding and any remaining data blocker. Positive operational acceptance is deferred to a future new market plan, with current market-index source certification. This review made no runtime code changes, invoked no v14 extraction or Webhook, and performed no push.
