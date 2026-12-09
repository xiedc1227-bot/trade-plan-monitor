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
