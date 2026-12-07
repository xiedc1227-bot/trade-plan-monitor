# Current extraction budget and reviewed price basis verification

Verification date 2026-12-07, Asia/Shanghai. This check supersedes the nominal price result in the [previous replay](2026-12-07-yuegui-qfq-implementation.md). It uses the same archived Yuegui version and the [amended QFQ contract](../specifications/monitoring/SPEC-qfq-factor-equivalence.md).

## Extraction size and X05 attribution

Application, provider and configuration-command defaults now use 100,000 Unicode characters, as do the example and local application configuration. This is the complete rendered prompt budget. The frozen X05 profile remains at 50,000 characters.

The exact formal Yuegui v2 source was checked offline using its immutable archived readback. The source contains 6,301 Unicode characters and produces a 68,554-character v14 prompt. That occupies 68.554% of the default, below the regression ceiling of 80%. The executable preflight regression checks both admission and over-budget rejection. The exact-source test uses the explicitly supplied local readback archive. The regular isolated checkout also has a synthetic headroom check.

`17add79` added both daily entry routes to the shared response types. It grew the frozen X05 prompt from 49,403 to 52,636 characters. One test hit the 50,000-character validation limit. Three tested exact stored prompt, response schema and dependent evidence and failed as a consequence of the same upstream expansion. The repair uses the existing no-daily-entry generator only for the X05 historical contract. It restores the exact prompt and response schema without changing stored snapshots. All four original assertions pass.

The separate frozen Original 03 test harness now explicitly supplies its existing 50,000-character limit in the shared mock fixture. It no longer inherits the live default. The two affected offline test files passed all 325 cases after this fixture correction. Their production guard and frozen evidence retain their original settings.

## Reviewed price basis

Use the exact active reviewed source and prefer its explicit whole-plan effective date, then its explicit writing date. Where the source provides neither, use the bound Shanghai review confirmation date. Compare only actions whose effective trade dates are strictly after the basis date. The proof separately records the basis date and origin, source span when present, source hash, bound review and filtered actions. The existing provider QFQ evidence retains the full window.

The regression checks action dates before, on and after the basis date, independent of whether the basis comes from the source or the bound review. Source-only dates for subordinate rule windows or historical input cannot reset the basis. The scope still requires a post-action review when a later corporate action affects a fixed nominal threshold. Protective route stops continue to use new official closes.

Initial integration testing exposed a return-value mismatch in the existing production review-binding calls. Those calls retain their two-value contract. The new daily QFQ caller uses a separate helper to obtain the active reviewed version. Exact failing production examples then passed.

## Same-draft historical replays

The formal draft remains unreviewed and inactive. Each replay used an isolated SQLite database with the same source, content, mapping and coverage evidence. Each clone passed 115 source obligations with 0 review blockers. Initial and final holdings were 100 core and 0 tactical shares, with a maximum of 300.

| Case | Price basis and verified inputs | Actual result |
| --- | --- | --- |
| 2026-10-08 to 2026-10-23 | The source's relevant dated figures are the 2026-10-08 volume reference and 2026-10-09 path start. The isolated review date 2026-10-09 supplies the price basis. | A1 broke out on 2026-10-13 at 20.65 and entered retest monitoring. The retest failed to qualify before the 18.52 close on 2026-10-19 fell below 19.70. The breakout route stayed invalidated. No data blockers, signals, reminders or simulated fills. |
| 2026-12-07 at 16:39:42, original stock capture | The isolated review date 2026-12-07 supplies the price basis. The provider evidence retains actions dated 2025-06-18 and 2026-05-29. Both predate the basis. | The stock closed at 14.45. No nominal-price or other global blocker. A1 pullback was already invalidated at 18.77 and its breakout at 18.52. A2 has no A1 fill. The technical risk stayed clear and there were 0 signals or events. The independent index gate had no same-day captured source at this cutoff. |
| 2026-12-07 at 21:47:32, separate index receipt | Tushare provided 267 confirmed `399001.SZ` daily bars. The 60-session confirmation evidence was available at the new receipt time. | The independent reference-index result is `CONFIRMATION_INDEX_WEAK`. The actual rule evaluation still produced 0 signals or events and did not reach that gate. The nominal-price blocker stayed clear. |

The October replay retains the existing 15:20 historical observation convention. The supplementary December index snapshot is unavailable at the earlier cutoff and is evaluated only at its actual receipt. Neither replay made an AI or Webhook request.

## Regression and opening comparison

The [opening baseline](../superpowers/plans/2026-12-05-minimal-closed-loop.baseline.txt) stopped at pytest collection because two modules shared a name. The preceding QFQ implementation run provides the full-suite comparison.

| Check | Previous verified result | This candidate |
| --- | --- | --- |
| Backend full offline pytest | 16,943 selected. After isolation reruns, 16,493 passed, 386 failed, 63 errors, 1 skipped and 4 live tests deselected. | 16,970 selected. After the frozen-fixture rerun, 16,524 passed, 382 failed, 63 errors, 1 skipped and 4 live tests deselected. The timing-budget case passed in isolation. |
| Frontend unit tests | 103 files and 1,843 tests passed at opening. The preceding run passed 104 files and 1,865 tests. | 104 files, 1,865 tests passed. |
| Ruff `check --no-cache src tests` | 201 findings at opening and 199 on the preceding implementation. | 199 findings. The normalized finding set matches the preceding implementation. |
| Focused pytest | Current contract and compatibility checks were separately identified in the preceding run. | 234 tests passed in the input and API group, 44 in the price-basis and API group, and 16 in the production scheduling, delivery and binding group after the interface fix. The current OpenAPI/TypeScript snapshots pass. The separate historical projection run retains the same 10 failures. |
| X05 frozen prompt and pending admission | 4 failures first introduced by `17add79` after the opening baseline. | 4 passed with original snapshots and expectations. |
| Yuegui v14 exact archive regression | 68,554 characters exceeded the previous 50,000-character default. | 68,554 characters against the 100,000 default and 80,000 regression ceiling. |

The raw full run recorded 16,514 passes, 390 failures, 65 errors and 1 skip. The two frozen Original 03 files were rerun after the fixture correction, replacing 8 failures and 2 setup errors with 10 passes. Comparing exact identities against the preceding run finds 4 recovered X05 cases and the same remaining 445 failures and errors. The full run still exits 1 for those existing outcomes.

The implementation and evidence are for local review. There was no commit or push.
