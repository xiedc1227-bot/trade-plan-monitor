# Minimal closed loop delivery review

> Historical review. The results below describe the original checkout. The temporary logs and comparison builds have been retired. Use the [offline acceptance guide](../operations/option2-offline-acceptance.md) for a fresh run.

## Offline scope and starting point

The user pastes the source once, reviews the AI extraction on one page, initializes holdings and explicitly approves activation. The monitor sends intraday alerts. The user trades manually in trading software and registers the actual fill price and quantity to sync holdings. Task 7 requires separate authorization for live AI, Tushare and Webhook calls. Original 03 acceptance was outside this delivery. Task 1 still ran the plan’s frozen offline projection test.

The opening commit was `a574d91f4c5c33a9a502bd1d7b55d48f488eb25b` on `main`. The branch `feat/minimal-closed-loop` carried the existing uncommitted work. Work on shared files was staged by task hunk.

## Commits

| Task | Change | Implementation commit | Follow-up commit |
| --- | --- | --- | --- |
| 1 | AI clause treatments subject to deterministic coverage v2 checks | `7ccce7d757be5791adaa16c3816dc1b131f76ffa` | `372f112b146758826602d6a364054bb47c426152` |
| 2 | v14 prompt and configurable coverage v2 | `0ce13adfe5bf84c44d0a69275566db8e3f7b1d26` | `827b4bd4d58aecd54a67105a3eec4b96e0383f7c` |
| 3 | AI review summary and approval | `f570962153e810f35f608aae7acb687b25fd28b0` | `74fc10a89b5496c126ab4ffbcd16c4bf0f1cf47a` |
| 4 | Register actual fill price and quantity | `f573ad4fb2a2e1b557783368b1f7e4911f825c0a` | — |
| 5 | Sync holdings after an alert | `90b35649a08f7171a2759711f8bb5c298d8df2e7` | — |
| 6 | Minimal closed-loop specification and operations guide | `b70869476c5656529eee2793fb08870fe18f3bf9` | — |

Each primary commit uses the planned Chinese subject and `Plan-Task: N`. Tasks 1–3 have an additional marked commit for the oversized-v1 diagnostics/historical schema projections, the corrected A2 invariants, and first-page read failure/retry, respectively.

## Red and green commands

The original run used the following commands from `trade-plan-monitor`. Log names identify the original checks. For a fresh run on Windows, supply a writable temporary directory as needed.

### Task 1 red test

`.venv/Scripts/python.exe -m pytest tests/unit/test_ai_treatment_acceptance.py -q`

11 failed, 1 passed. v2 was unavailable. The new A1 cases subsequently produced 10 setup errors with 12 passing tests because the original binding enum rejected `AI_PROPOSED`. task1-red.log · task1-a1-red.log

### Task 1 regression

`.venv/Scripts/python.exe -m pytest tests/unit/test_ai_treatment_acceptance.py tests/unit/test_current_review_contract.py tests/unit/test_august_13_plan_source_fields.py tests/unit/test_dated_report_context.py tests/unit/test_source_coverage_boundaries.py tests/unit/test_pma_original_03_projection.py -q`

683 passed. An earlier run had 634 passes and 39 setup errors when Windows denied access to the default pytest temp directory. The successful run used a writable temporary directory. task1-final.log · task1-green.log

### Task 2 red test

`.venv/Scripts/python.exe -m pytest tests/unit/test_prompt_v14.py tests/integration/test_coverage_rules_config.py -q`

5 failed, 3 passed. The failures covered the v14 diff, both historical prompt hashes then in use, v14 retention in extraction and configured v2 draft saving. task2-red.log

### Task 2 regression

`.venv/Scripts/python.exe -m pytest tests/unit/test_prompt_v14.py tests/integration/test_coverage_rules_config.py tests/unit/test_current_review_contract.py tests/integration/test_daily_plan_chain.py -q`

38 passed. Regenerated the frontend types with `.venv/Scripts/python.exe scripts/generate_frontend_types.py` and checked them with `.venv/Scripts/python.exe scripts/generate_frontend_types.py --check`. The later invariant-focused batch passed 26 tests. task2-green.log · a2-invariants.log

### Task 3 red test

`npm --prefix web test -- --run tests/unit/aiReviewSummary.spec.ts`

1 suite failed to collect because the summary module was missing. The separate v14 auto-save test failed before implementation. The summary and workspace suites then passed 34 tests. task3-red.log · task3-auto-red.log · task3-target.log

### Task 3 regression

`npm --prefix web test -- --run && npm --prefix web run type-check && npm --prefix web run build`

104 files and 1,849 tests passed, and the type check and production build passed. An earlier full run caught a TypeScript error involving `Readonly<unknown>`. Follow-up work covered first-page read failure and retry. task3-green-all.log · task3-final.log · task3-firstpage-red.log · task3-firstpage-green.log

### Task 4 red test

`.venv/Scripts/python.exe -m pytest tests/integration/test_daily_plan_chain.py -q`

4 failed, 9 passed. The four failures covered actual price recording, the 30% price band, partial quantities and idempotent partial registration. The new risk-exit case passed against the pre-existing full-quantity gate. task4-red.log

### Task 4 regression

`.venv/Scripts/python.exe -m pytest tests/integration/test_daily_plan_chain.py tests/integration/test_market_exception_simulation.py tests/integration/test_p2_concurrency.py tests/integration/test_p3_concurrency.py tests/contract/test_current_plan_surface.py -q`

48 passed in the planned regression, then 64 passed in the broader batch. An actual-price P3 cap test initially failed and three replay-command tests initially failed. The fixed replay-specific rerun passed all three. task4-green.log · task4-final.log · task4-capital-red.log · task4-replay-red.log · task4-replay-final.log

### Task 5 red test

`npm --prefix web test -- --run tests/unit/dailySimulation.spec.ts`

9 failed, 20 passed. The failures exercised sync-button labels, price/quantity inputs, invalid precision or lot size, linked sizing and the alert anchor. The targeted simulation and alert compatibility rerun passed 55 tests. task5-red.log · task5-target.log

### Task 5 regression

`npm --prefix web test -- --run && npm --prefix web run type-check && npm --prefix web run build`

104 files and 1,858 tests passed. Type checking and the production build passed. task5-full.log

### Supplemental checks

- Task 1 oversized-source red test: `.venv/Scripts/python.exe -m pytest tests/unit/test_ai_treatment_acceptance.py::test_oversized_v1_source_preserves_limit_and_each_proposal_diagnostic -q` failed once. The combined acceptance/source-limit/large-draft run passed 44 tests. a1-preflight-red.log · a1-preflight-green.log
- Task 3 auto-save red test: `npm --prefix web test -- --run tests/unit/usePlanWorkspaceConcurrency.spec.ts -t "saves the v14"` failed once with 28 filtered out. `npm --prefix web test -- --run tests/unit/aiReviewSummary.spec.ts tests/unit/usePlanWorkspaceConcurrency.spec.ts` passed 34 tests. First-page error/retry failed once with five filtered out, then all six summary tests passed. task3-auto-red.log · task3-target.log · task3-firstpage-red.log · task3-firstpage-green.log
- Task 4 supplementary market-linkage checks had 3 failures and 41 passes, then 3 failures and 5 passes in the narrower rerun. All 3 reproduced on reconstructed opening source: two pre-linkage schema comparisons and one read projection that expected schema versions 5–9 while the opening tree already contained 10. The two historical schema comparisons include an existing `DailySeries.properties.bars.maxItems` mismatch. After projecting out the three explicitly approved changes, the schema differences against the historical revision matched the opening tree. task4-guards.log · task4-historical-final.log · baseline-market-linkage-pytest.log · baseline-market-linkage-schema-start.json · baseline-market-linkage-schema-final.json
- Task 5 combined check: `npm --prefix web test -- --run tests/unit/dailySimulation.spec.ts tests/unit/dailyAlertCompatibility.spec.ts` passed 55 tests. task5-target.log

## Approved amendments and implementation details

- **A1.** `AI_PROPOSED` covers a quantification only for the five listed technical condition types. Prices and stock quantities require literal support in the cited source. `SOURCE_INTERPRETATION` still has to pass its two independent checks. A v1 draft with a proposed binding blocks, including when its source is oversized. Historical projections first validate the exact new shapes, then remove only the approved origin enum value, v2 rules version and optional fill price when comparing older contracts.
- **A2.** The v14 prompt differs from v12 in two instructional passages and one enum member. v12/v13 retain the pre-change text for the same input schema. The lasting tests exercise filtered/unfiltered model rendering as specified below. The web response, generated types and decoder needed explicit version support, so a v14 extraction survives the full API round trip. The auto-save and paged review summary include guarded retry. The legacy unknown-version test now uses v3, as v2 is a supported version.
- **A3.** An ordinary signal in an ordinary plan can consume a partial whole-lot quantity once, with the remainder discarded. Market linkage, market exception, P2, P3, capital bindings and risk exits retain exact executable-quantity checks. The single pre-existing ordinary test for a planned 200 shares and recorded 100 was updated at its original `test_daily_simulation.py:284`. Linked partial-quantity rejection is preserved. Signal persistence and reevaluation, actual-price P3 capital checks and replay were included so the public operation stays terminal and idempotent. An explicit actual price distinguishes a changed request; an omitted price preserves the old hash. Internal replay retains the legacy five-field shape.
- **A4.** An ordinary READY signal has price and quantity fields. A linked/special signal allows actual price and locks the executable quantity. Risk exits keep zero inputs and their original button. Empty price is omitted from exact request bodies. Four ineligible states, retry idempotency and historical read-only views retain their guards. Current frontend E2E checks use the new button and the anchored plan link. The `build/pbs/t12/a11` scenario retains its original button selector to verify the frozen bundle. The approved assertion locations are recorded against the opening source in the Task 5 commit. commit-5.txt

## Prompt SHA-256 evidence

Hashes use UTF-8 prompt bytes with `tests/fixtures/ai/current-review-contract/source.txt`. The fixture SHA-256 is `d672ee69ade8c1cbcee496bf5c88976d305227f9d985be151391c25a16aaab65`.

| Fixed source and model input | Before | After |
| --- | --- | --- |
| v12, both the opening working tree and pure commits | `a3df13ceb7f81a99f50758730c65e07594e1d510a278ba2273548725a79b97bb` | `a3df13ceb7f81a99f50758730c65e07594e1d510a278ba2273548725a79b97bb` |
| v13, pre-existing uncommitted schema | `51d677a9b932e65464b9c6a84c7380890ad688a0b850f74b4371859437614d9d` | `51d677a9b932e65464b9c6a84c7380890ad688a0b850f74b4371859437614d9d` |
| v13, pure commits `a574d91` and `f573ad4` | `70c555a803ebb55ec3bb20a2457ce7dd30abe7ace8321d97534d104cb9272c1a` | `70c555a803ebb55ec3bb20a2457ce7dd30abe7ace8321d97534d104cb9272c1a` |

The pre-existing schema uses `Schema10DraftRule` for `BuySuspensionPlanDraft.ordinary_rules` and includes `pressure_no_chase`, `official_close_revocation` and `revocation_recovery`. The pure commit uses `UnifiedDraftRule`. The v13 prompt embeds this schema. The original run calculated the opening hashes using a temporary source overlay. That overlay has been retired. For each pure commit, extract `git archive` into a separate scratch directory and run Python with `-I -S -B` and explicit archive root/src and dependency paths. Verify imported project modules’ `__file__` paths resolve inside that archive. Read the fixture as UTF-8, call `build_plan_extraction_prompt(source, prompt_version="plan-extract-v12")` and again for v13, then compute `sha256(prompt.encode("utf-8")).hexdigest()`.

The permanent v12/v13 tests assert the unfiltered enum has the new member, remove exactly that member in a copy, compare the complete filtered schema with that copy, and compare the entire filtered prompt with a single corresponding outline substitution. The v14 check reconstructs the specified two text changes and one enum change and compares the complete output. These three checks also passed in the pure `f573ad4` archive with only the corrected test overlaid. a2-invariants.log

## Offline Playwright comparison

Run `npm --prefix web run test:e2e -- tests/e2e/<name>.spec.ts` for each spec below. The five supplemental specs used `--trace retain-on-failure`. All tests used local fixtures.

| Spec | Task 5 | Opening-tree reproduction and coverage |
| --- | --- | --- |
| `condition-plan` | 1 failed | At line 79 the abbreviated v1 fixture had seven `SOURCE_CONTEXT_UNVERIFIED` blockers, which disable review before the sync controls. baseline-condition-e2e.log · task5-e2e.log |
| `plan-readiness` | 11 passed, 2 failed | Both the official-close and original-expiry cases expected zero browser sockets and observed one on the opening and current trees. The frozen PBS case passed with the original selector. baseline-readiness-official-close.log · baseline-readiness-expiry.log · baseline-readiness-pbs.log · task5-e2e-plan-readiness.log |
| `market-linkage` | 2 passed | Current build accepted the new ordinary-button selector under linkage. task5-e2e-market-linkage.log |
| `market-exceptions` | 8 failed | All eight failed on the pre-existing disabled review button (line 67), before reaching registration. baseline-e2e-full-market-exceptions.log · task5-e2e-market-exceptions.log |
| `p2-pretrade` | 6 failed | All six reproduced the same disabled review step (line 67). baseline-e2e-full-p2-pretrade.log · task5-e2e-p2-pretrade.log |
| `p3-capital` | 8 passed | The current build passed the P3 scenarios, including the new button selector. task5-e2e-p3-capital.log |

Total: 21 passed and 17 failed. Every failed scenario reproduced on the opening source. Current-build market-linkage and P3 checks supply the A4 new-button acceptance evidence.

## Opening baseline and final comparison

The opening commands ran in the required order. `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider` stopped at collection: the unit/integration files share the basename `test_backtest_service_contract.py` (exit 2). `.venv/Scripts/python.exe -m ruff check --no-cache src tests` produced 201 findings (exit 1). `npm --prefix web test -- --run` hit Windows EPERM writing the temporary Vitest configuration in the first sandboxed run. The permitted rerun of the same command passed all 1,843 tests in 103 files.

## Task 6 delivery and verification

The bilingual specification covers clause treatments, the user's activation authority, fill prices and quantities, inherited gates and plan exclusions. The operations guide follows the user journey, including fully settled opening positions and reuse of a valid confirmation on activation retry. [English specification](../specifications/monitoring/SPEC-unified-plan.md#minimal-closed-loop) · [English operations guide](../operations/minimal-closed-loop.md)

The ignored local `config/app.yaml` gained only `ai.prompt_version: plan-extract-v14` and `ai.accept_ai_clause_treatments: true`, verified through the application configuration loader. The shared coverage default remains `false`. All runs used offline fixtures. Live AI, market data, Webhook delivery and Task 7 remain pending separate authorization.

| Final command, in order | Opening | Final |
| --- | --- | --- |
| `.venv/Scripts/python.exe -m pytest -q` (opening also used `-p no:cacheprovider`) | Duplicate module name, collection exit 2 | Same module pair and collection error, exit 2. The default command executed no backend tests. Final pytest |
| `.venv/Scripts/python.exe -m ruff check --no-cache src tests` | 201 findings, exit 1 | 201 findings, exit 1. File, rule, message and frequency matched exactly. Final Ruff |
| `npm --prefix web test -- --run` | 1,843 passed in 103 files | 1,858 passed in 104 files, an increase of 15. Final Vitest |

The specification contract check `.venv/Scripts/python.exe -m pytest tests/integration/test_openapi_snapshot.py::test_openapi_change_requires_bilingual_spec_approval -q` failed once before the specification recorded the new fingerprints. The opening worktree passed that test. A combined backend regression including that file **passed all 778 cases with one third-party deprecation warning**. Its scope includes the prescribed Task 1, 2 and 4 modules, oversized source handling, replay compatibility and OpenAPI. The collection error leaves the outcome of unexecuted modules unknown. Spec red · Opening comparison · 778 passed

```powershell
.venv/Scripts/python.exe -m pytest tests/unit/test_ai_treatment_acceptance.py tests/unit/test_current_review_contract.py tests/unit/test_august_13_plan_source_fields.py tests/unit/test_dated_report_context.py tests/unit/test_source_coverage_boundaries.py tests/unit/test_pma_original_03_projection.py tests/unit/test_prompt_v14.py tests/integration/test_coverage_rules_config.py tests/integration/test_daily_plan_chain.py tests/integration/test_market_exception_simulation.py tests/integration/test_p2_concurrency.py tests/integration/test_p3_concurrency.py tests/contract/test_current_plan_surface.py tests/integration/test_loop_fill_command_boundary.py tests/integration/test_openapi_snapshot.py tests/unit/test_source_coverage_source_limit.py tests/integration/test_source_coverage_large_draft.py -q
```

Both OpenAPI/TypeScript generation profiles passed in the working tree. To isolate opening changes, the committed spec fingerprints cover the four committed artifacts and the worktree spec fingerprints cover the four worktree artifacts. As a separate check, clean opening and final code were exported from Git blobs and each generator ran with `--check`. Both reported four stale artifacts. Each profile had the same 53 pre-existing OpenAPI structural differences and each TypeScript file had the same 36 pre-existing hunks. The changes between the two commits exactly matched the model-generated contract changes. Clean-commit comparison

The opening index was empty, with 71 modified tracked files and 61 untracked entries. The final index is empty and all 61 opening entries remain. The 53 previously modified files outside the task diff are byte-identical, and all 18 shared files still carry the opening uncommitted changes. Fourteen were reproduced exactly by three-way merges in both directions. Adjacent edits in two Python files were separately verified in both directions, and both specifications retained their complete original prefixes with the four matching artifact hashes. File audit · Adjacent edits The bilingual input plan remains in the worktree. The abbreviated-source E2E fixture is a recorded issue for a separate decision.
