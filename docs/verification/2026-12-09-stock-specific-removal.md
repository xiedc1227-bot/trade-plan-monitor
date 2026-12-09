# Stock-specific logic removal verification

## Scope

Phase 2 was implemented on `refactor/remove-stock-specific-logic` from `9bb88495fdbaf30bf7d63be99eac4c853fce28e5`. The task plan and Phase 1 inventory were synchronized in English and Chinese before implementation.

| Category | Verification scope |
| --- | --- |
| A | Removed the specialized minute first-buy path from extraction, review, execution, readiness, replay and contracts. Verified confirmation-day index gates, daily entries and route stops, adjusted-price continuity, and ex-rights blocking. |
| B | Generalized source risk and display rules, including deferred-buy scope. Verified overlay v2, the expanded sync action, Schema 10 continuing buy blocks, and market linkage. |
| C | Removed fixed acceptance paths and parameterized stock probes. Added `tests/unit/test_no_stock_specific_identifiers.py` to catch hard-coded stock identifiers in active code. |

The branch holds the task changes relative to the Git base. The full baseline comparison ran in an isolated copy of the Phase 1 working tree because the baseline included pre-existing uncommitted changes. Phase 2 changes were applied there together with the removal of case-only paths present solely in that working tree. The original local changes stayed in place. A comparison of 121 existing source and workspace files recorded before implementation matched their SHA-256 values after implementation, with the explicitly requested task document update tracked separately. The clean branch source also passed 59 focused Python checks.

## Baseline comparison

| Check | Phase 1 | Phase 2 |
| --- | ---: | ---: |
| Python collected nodes | 16,974 | 15,098 |
| Python passed | 16,523 | 14,647 |
| Python failed | 383 | 383 |
| Python fixture errors | 63 | 63 |
| Python skipped | 5 | 5 |
| Ruff findings | 199 | 23 |
| Vitest files passed | 104 | 104 |
| Vitest tests passed | 1,865 | 1,865 |

The 383 failure IDs and 63 fixture-error IDs match the Phase 1 baseline. Missing local predecessor-verification files account for 422 of those outcomes. Phase 2 removes retired case tests and adds generic boundary coverage. The Python counts combine 12 nonoverlapping groups covering 15,090 collected nodes, selective rechecks and eight additional passing source-boundary cases. The Ruff findings all match existing diagnostics. `npm run type-check` passed.

Nine Python cases initially failed during the grouped run. The R22 and R24 preflight tests passed with temporary credential-free configuration. Four frozen V1 fixture checks passed with canonical LF checkout rules and verified original bytes. The shutdown, ten-stock 252-day replay, and 100,000-row export cases passed in a serial recheck with the original 20 ms shutdown, 120 seconds per stock, and 5 MiB/s export thresholds. The final comparison has zero new failures and zero new fixture errors.

## Contracts and archives

- `python scripts/generate_frontend_types.py --check` passed for both OpenAPI snapshots and their generated frontend types. Rendered `plan-extract-v12` and `plan-extract-v14` retained their SHA-256 values. `plan-extract-v13` removed the retired minute first-buy entry type. The packaged V1 minute dictionary retained its original 198 bytes and SHA-256 `649365073c90b34767a6997ac10f1d059c5f9ad29f391de2576ac4162be98933`.
- [`scripts/inspect_trade_archive.py`](../../scripts/inspect_trade_archive.py) supports raw byte copies and SQLite inspection with a read-only connection to a temporary copy, including WAL bytes when present. The private PMA sample exposed `pma_attempt` and `pma_campaign`, and its SHA-256 matched before and after inspection. The [archive guide](../operations/stock-specific-archives.md) documents access and the current runtime's rejection of unsupported historical contracts.
- Verification ran with offline fixtures and loopback-only test connections. No production data was migrated, no real service was called, and no commits were pushed.
