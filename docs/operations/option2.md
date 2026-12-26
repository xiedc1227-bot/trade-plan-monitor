# QuantDinger option 2 rollout and rollback

M5-04 covers R08 and the rollback checks in R11, V16 and V17. Run this drill before each pilot and keep the final joint run separate. Stop a pilot at an inactive `DRAFT`. Live market data, model usage and each external recipient require separate authorization and evidence.

## 1. Prepare the release

- Keep the current and compatible wheels, their trusted SHA256 digests, and each build's configuration template together in the release archive. Both historical wheels have the same filename. Separate them by migration revision.
- Start from [the matching template](../../config/app.example.yaml) for local `config/app.yaml`. Keep secrets and backups outside Git. Stop new jobs, inspect in-flight model calls and deliveries, and allow one writer at a time. Record the application build, migration head, enabled batches and target revisions.
- The supported chain is `0031_official_close_revocation` → `0032_research` → `0033_external_delivery`. M5 adds no revision. On an upgraded database, use only a build with the complete matching chain and head. Reject a 0031-only build **before** opening the database.

## 2. Verify a backup before each change

Run this PowerShell example from the project root with the release environment active. Confirm the actual database and destination first. Use the [online backup service](../../src/trade_plan_monitor/state/backup.py) before upgrading, after new writes and before switching builds. Rehearse only on a disposable copy of the verified output. Never copy a live SQLite file or its `-wal` and `-shm` files.

```powershell
@'
from contextlib import closing
from pathlib import Path
import sqlite3
from trade_plan_monitor.state.backup import SQLiteBackupService, verify_sqlite_backup

result = SQLiteBackupService(Path("data/monitor.sqlite3"), Path("data/backups")).create()
checked = verify_sqlite_backup(result.path)
with closing(sqlite3.connect(checked.path.resolve().as_uri() + "?immutable=1", uri=True)) as db:
    if checked.integrity_check != "ok" or db.execute("PRAGMA foreign_key_check").fetchone():
        raise RuntimeError("Backup verification failed")
    revision = db.execute("SELECT version_num FROM alembic_version").fetchall()
print(checked.path, checked.size_bytes, checked.integrity_check, revision)
'@ | python -B -
if ($LASTEXITCODE -ne 0) { throw "Stop rollout" }
```

Record the path, size, `ok` result and revision. Archive the verified copies needed for recovery outside the rotating directory. Retention keeps the latest 30 service backups. Protect access to saved data.

## 3. Disable one batch and restart safely

Use the same build first. Change only the affected batch and its dependents, stop the process cleanly, restart with the updated configuration and verify the unaffected workflows. Keep the active plan, sources, research history, simulation ledger and receipts.

| Batch | Change and check |
|---|---|
| L1 | Set `cache.enabled` to `false`. The process cache clears. SQLite and existing monitoring caches retain their policies. |
| Enhanced charts | Set `charts.enhanced_enabled` to `false`. Check the original minute chart. Research and notifications remain independent. |
| Ordinary trading | Set `research.ordinary_rules_enabled` to `false`. Retain the severe-risk and reminder draft path. |
| Proposals and import | Turn off `research.proposal_enabled` and its dependent ordinary rules. Keep read-only reports and manual entry available. |
| Reports | After stopping proposals, set `research.enabled` to `false`. Check monitoring and manual entry. |
| Supplemental sources | Set `research.auto_fetch_company_data` to `false`. To withdraw all grants, reset `research.tushare_supplements` to `[]` and `research.supplement_scope` to `""`. Manual import has a separate `research.allow_supplement_import` switch. |
| Additional channels | Remove just the `TELEGRAM` or `DISCORD` destination from `notifications.destinations`. Verify that an unaffected `WEBHOOK` continues to work with synthetic events. |
| External delivery | Set `notifications.external_enabled` to `false` to stop claiming and sending across the first batch (`WEBHOOK`, `FEISHU`, `DINGTALK`, `WECOM`, `EMAIL`) and any additions. Verify in-app alerts, desktop notifications and simulation. |

Rotate the non-secret `supplement_scope` when the account, permissions or disclosure revision changes. Verify each listed endpoint individually. Preserve absolute `fetchedAt` and `expiresAt` values. Defaults are 86400 seconds for company and financial data and 900 seconds for news. Reads, restart and expiry never extend validity or trigger a fetch.

Before changing a recipient, increase `destination_revision` and verify `destinationId` and `destinationRevision` on the saved records. Reconcile `UNKNOWN` results with the original recipient before considering a manual retry. A retry may duplicate delivery. On re-enable, verify the cursor starts at the current sequence and skips the disabled interval.

## 4. Rehearse both compatibility builds offline

[Offline acceptance and sample preparation](option2-offline-acceptance.md)

From the project root use Python 3.14, the development dependencies, `pip`, `setuptools==84.0.0` and staged Web assets from `npm run build` in `web/`. The [migration tests](../../tests/integration/test_option2_migration.py) create temporary databases. The [compatibility probe](../../tests/integration/option2_compat.py) installs each wheel offline in a separate directory, checks the migration chain and packaged Web assets, then runs the database-opening paths of `PersistentPlanWebLifecycle` and `create_monitor_composition`. No live consumers start.

For release acceptance supply both archived wheels. Substitute your archive paths and independently trusted digests. The example records the M1 and M4 artifacts tested on 2026-12-20. The archives are outside Git. Use a fresh temporary path for every pytest run.

```powershell
$env:TPM_COMPAT_0032_WHEEL="data/compat-artifacts/0032/trade_plan_monitor-0.1.0-py3-none-any.whl"
$env:TPM_COMPAT_0032_SHA256="24a7829e87af82928cbbbd4539edf5864f64ed1b6e57db06e95089f10382d774"
$env:TPM_COMPAT_0033_WHEEL="data/compat-artifacts/0033/trade_plan_monitor-0.1.0-py3-none-any.whl"
$env:TPM_COMPAT_0033_SHA256="1f1350b7b92fbb95ed41e32973f943bfc602c726052e09e6565d51d0c06fe874"
$base = ".pytest_cache/m5rollback-" + [guid]::NewGuid().ToString("N")
python -B -m pytest -m "not live" -p no:cacheprovider -q -s --tb=short --basetemp=$base tests/integration/test_option2_migration.py tests/integration/test_sqlite_backup.py
if ($LASTEXITCODE -ne 0) { throw "Stop rollout" }
```

Check both `archived wheel SHA256` lines against the trusted digests. Require both `0032_research: both compatible startup paths passed` and `0033_external_delivery: both compatible startup paths passed` in the log. With all four variables unset the development run advances from 0032 using the current code and builds a current wheel for 0033. Record that run separately. It cannot certify either historical artifact.

## 5. Compare writes and recover

1. Start with a verified 0031 copy and compare the existing business rows at each upgrade. After upgrading, save an inactive draft, one full simulated fill and an in-app receipt. At 0033 also save an imported draft from a simulated model, a supplemental snapshot and a synthetic external delivery. Use these **post-write** rows as the rollback baseline.
2. Disable features, start the matching compatible build with new features off, then upgrade again with the current release. Use the historical template for a historical build. Omit unsupported `tushare_supplements` and `supplement_scope` keys. Keep the current database intact. Never downgrade, edit `alembic_version` or restore a pre-upgrade backup over new writes.
3. Compare counts, primary keys, ordered row hashes, foreign keys and deduplication records in 20 business tables, 5 research tables and, at 0033, 3 delivery tables. Check proposal, extraction and source hashes back to the draft. Retrying the same request keys must preserve the returned IDs, the 100-share fill and the 200-share balance. Reading the saved snapshot must make 0 fetches.
4. Require 0 repeat deliveries. Only the expected target activation state, revision and cursor may change at re-enable. Keep a separate log of any untested providers. If any check fails, stop the affected batch and its dependents, preserve the failed copy and the verified post-write backup, and resolve the discrepancy before retrying. Re-enable authorized batches one at a time.
