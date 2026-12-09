"""Inspect frozen archive bytes or SQLite rows with no writes to the archive."""
import argparse
import base64
import hashlib
import json
import shutil
import sqlite3
import sys
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory


def _file_signature(path):
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    return stat.st_ino, stat.st_size, stat.st_mtime_ns


def describe_archive(path):
    before = path.stat()
    with path.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    after = path.stat()
    if (before.st_ino, before.st_size, before.st_mtime_ns) != (
        after.st_ino, after.st_size, after.st_mtime_ns
    ):
        raise ValueError("Archive changed during inspection")
    return {"size": after.st_size, "sha256": digest}


@contextmanager
def _archive_snapshot(path):
    # SQLite may create a shared-memory sidecar even for a read-only WAL connection.
    # Only the temporary copy is ever opened by SQLite.
    paths = (path, path.with_name(path.name + "-wal"))
    before = tuple(map(_file_signature, paths))
    if before[0] is None:
        raise FileNotFoundError(path)
    with TemporaryDirectory(prefix="trade-archive-") as directory:
        for source, signature in zip(paths, before, strict=True):
            if signature is not None:
                shutil.copyfile(source, Path(directory) / source.name)
        if before != tuple(map(_file_signature, paths)):
            raise ValueError("Archive changed during inspection")
        yield Path(directory) / path.name


def _json_cell(value):
    if isinstance(value, bytes):
        return {"base64": base64.b64encode(value).decode("ascii")}
    return value


def read_table(path, table, *, limit, offset):
    if not 1 <= limit <= 5000 or not 0 <= offset <= 2**63 - 1:
        raise ValueError("Use a limit from 1 through 5000 and a nonnegative SQLite integer offset")
    with _archive_snapshot(path) as snapshot, closing(
        sqlite3.connect(snapshot.as_uri() + "?mode=ro", uri=True)
    ) as connection:
        connection.execute("PRAGMA query_only=ON")
        connection.execute("PRAGMA trusted_schema=OFF")
        tables = [
            name for (name,) in connection.execute(
                "SELECT name FROM main.sqlite_schema WHERE type='table' ORDER BY name"
            )
        ]
        if table is None:
            return tables
        if table not in tables:
            raise ValueError("Archive does not contain the requested table")
        quoted_table = '"' + table.replace('"', '""') + '"'
        # The quoted identifier must match a table returned by SQLite's own catalog.
        cursor = connection.execute(
            f"SELECT * FROM main.{quoted_table} LIMIT ? OFFSET ?", (limit, offset)
        )
        columns = [column[0] for column in cursor.description]
        return [
            {name: _json_cell(value) for name, value in zip(columns, row, strict=True)}
            for row in cursor
        ]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--raw", action="store_true", help="Copy the exact stored bytes to stdout")
    mode.add_argument("--tables", action="store_true", help="List SQLite archive tables")
    mode.add_argument("--table", help="Print JSON rows from one archive table")
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--offset", type=int, default=0)
    args = parser.parse_args(argv)
    try:
        if args.raw:
            with args.archive.open("rb") as source:
                shutil.copyfileobj(source, sys.stdout.buffer)
            return 0
        if args.tables or args.table is not None:
            result = read_table(args.archive, args.table, limit=args.limit, offset=args.offset)
        else:
            result = describe_archive(args.archive)
        print(json.dumps(result, ensure_ascii=True, indent=2))
    except (OSError, sqlite3.Error, ValueError) as exc:
        parser.exit(2, f"{exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
