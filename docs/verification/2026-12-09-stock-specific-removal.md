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

## 2026-12-11 local main re-verification

**Passed the agreed offline acceptance.** Commit `1266819` retired the remaining Original01/02 report recognizers and their source-specific review bindings. It also removed the corresponding dedicated tests and fixed the X02 test line wrap. Generic pressure-zone and official-close withdrawal review remain covered in the existing working-tree changes. The exact prior approval proof retained five source spans and three official-close approval fragments. Two local tests affected by the retirement were adjusted in the working tree and excluded from the commit.

The offline run used the verified post-commit working-tree snapshot, including the preserved local features. All 3,680 source and worktree files in scope were checked against the capture before updating this report. The isolated input builds were hash-verified. Test execution excluded the four live-marked nodes. No real interface was called, no production data was migrated, and the cleanup branch and worktree remained in place.

| Check | Result |
| --- | --- |
| Python | 15,074 offline cases. 14,627 passed, 382 failed, 63 setup errors and 2 skipped. 445 failure or error IDs matched Phase 1 and 0 were new. The same 422 outcomes cite missing predecessor evidence. |
| Coverage change | Compared with the December 9 run, 41 retired or replaced node IDs and 3 added node IDs. 0 removals lack a recorded reason. 0 common-node outcomes changed. |
| Performance | All four replay, heap, export and shutdown budget tests passed without changing their limits. |
| Ruff | 23 diagnostics against 199 in Phase 1, with 0 new by path, rule and message. The X02 `E501` has been removed. |
| Frontend | 104 Vitest files and 1,865 cases passed. Exact case outcomes and Vue type checking matched the prior run. |
| API contracts | Both OpenAPI and TypeScript profiles passed. Their four output SHA-256 values are unchanged. |
| Retained capabilities | 226/226 selected tests passed, covering index gating, daily entry and path stops, adjusted prices, ex-rights blocking, overlay v2, fill synchronization, persistent buy suspension, market linkage, B06 evidence, pressure-zone restrictions and official-close withdrawal. |
| Archives | 141 original byte payloads matched the SHA-256 manifests. |

### Exact committed source and test comparison

`git diff main refactor/remove-stock-specific-logic -- src tests` returned the complete output below. The direction is from `main` to the cleanup branch. The only difference is the approved X02 line wrap. The cleanup branch remains at `5660deb`.

```diff
diff --git a/tests/integration/test_x02_manual_activation.py b/tests/integration/test_x02_manual_activation.py
index 944d289..668b4b2 100644
--- a/tests/integration/test_x02_manual_activation.py
+++ b/tests/integration/test_x02_manual_activation.py
@@ -291,10 +291,8 @@ def test_approved_supplements_complete_isolated_draft_review(pinned, workspace,
         active = original(*args, **kwargs)
         fields = active.model_dump(mode="python", exclude={"status", "evidence_hash"})
         fields["obligations"] = active.obligations
-        fields["issues"] = (CoverageIssue(
-            code="SOURCE_COVERAGE_REQUIRED",
-            message="Current source evidence could not be verified.",
-        ),)
+        fields["issues"] = (CoverageIssue(code="SOURCE_COVERAGE_REQUIRED",
+                                          message="Current source evidence could not be verified."),)
         return CoverageAssessment.build(**fields)
 
     monkeypatch.setattr(authority, "assess_source_coverage", reassess)
```
