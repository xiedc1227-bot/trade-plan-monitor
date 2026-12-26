# Inspect retired trading-plan archives

The active plan, review and replay paths validate the current schemas. A retired condition or compact proof can still be inspected as archive evidence. Keep the original files and hashes attached to any historical references.

## Inspect original media

Inspect the size and SHA-256 of a stored JSON, JSONL, replay archive, or SQLite file.

```powershell
.venv/Scripts/python.exe scripts/inspect_trade_archive.py <archive-file>
```

Use `--raw` to stream the original bytes to stdout. The script does not parse or reserialize them. For an archived SQLite database, use `--tables` to list tables and `--table` to read a specific table as JSON.

```powershell
.venv/Scripts/python.exe scripts/inspect_trade_archive.py <archived-sqlite-file> --tables
.venv/Scripts/python.exe scripts/inspect_trade_archive.py <archived-sqlite-file> --table plan_version --limit 20 --offset 0
```

SQLite opens a temporary copy of the database and any matching WAL. Reads use SQLite's read-only and query-only settings. The script refuses an archive that changes during the copy. Preserve the original database and WAL together where both exist. The limit is 1 to 5,000 rows and defaults to 100. Binary columns are returned as base64. Inspection grants no review, activation, or replay authority.

The [archive manifest](../verification/evidence/2026-12-09-stock-specific-branch-retirement/sha256.tsv) lists the original relative paths, byte counts, and SHA-256 digests for the exact working-tree bytes retired in this change. The [previous archive manifest](../verification/evidence/2026-12-09-stock-specific-retirement/sha256.tsv) locates the earlier local retirements. Pass an `archive_path` from either manifest to the read-only inspection command above. Git history provides access to the versions stored in commits.

## Local evidence

The historical files below may be absent from a fresh checkout. Use their repository-relative paths under the original project or a verified private archive. Preserve both language versions and the hashes of the originals. Relative evidence links can still depend on local build output, caches or data. Verify these dependencies before considering removal.

## HND-04

For the single-writer and bounded-path limits, see section HND-04 of `tasks/pma-t13-handoff-2026-11-16.md` or `tasks/pma-t13-handoff-2026-11-16.zh-CN.md`. The [tracked reconciliation](../verification/pma-t24-reconciliation-2026-11-16.md) records the candidate work in T24-06.

## YAR-03

For the X09 source partition, see section YAR-03 of `docs/verification/pma-yuegui-acceptance-reconciliation-2026-11-24.md` or `docs/verification/pma-yuegui-acceptance-reconciliation-2026-11-24.zh-CN.md`. The [tracked obligation matrix](../verification/pma-t13-obligation-matrix-2026-11-16.md) records the evidence limits in TOM-05.

## Context recognition

For the broken context link on line 27 of `docs/verification/yuegui-2026-08-13-schema10-evidence-checklist-2026-11-25.md` and its `.zh-CN.md` copy, use the [last committed implementation before removal](https://github.com/xiedc1227-bot/trade-plan-monitor/blob/3cb64550f46d44d6bb826b44a2457d89146da69e/src/trade_plan_monitor/ai/source_report_context.py#L265). Inspect it locally without restoring the retired module.

```powershell
git show 3cb64550f46d44d6bb826b44a2457d89146da69e:src/trade_plan_monitor/ai/source_report_context.py
```

The Git blob has 15,601 bytes and SHA-256 `899875a5a31a87db9a8f93a0f626dc9bf96871612a9781a049c876e247f0a573`. It defines `dated_report_context` on line 265. The exact working-tree bytes on 2026-11-25 remain unverified.
