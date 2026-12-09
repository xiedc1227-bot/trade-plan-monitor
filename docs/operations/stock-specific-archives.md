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

Case fixtures retired from the active test suite remain available from Git at `9bb88495fdbaf30bf7d63be99eac4c853fce28e5`. Use `git archive --format=zip --output=<archive.zip> 9bb88495fdbaf30bf7d63be99eac4c853fce28e5 -- <old-path>` to inspect one without switching branches.
