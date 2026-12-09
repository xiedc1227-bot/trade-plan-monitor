"""Archived evidence can be inspected with no change to original files."""
from hashlib import sha256
import sqlite3
from contextlib import closing

from scripts.inspect_trade_archive import describe_archive, read_table


def test_archive_description_hashes_original_bytes(tmp_path):
    archive = tmp_path / "input.json"
    raw = b'{ "type": "RETIRED_CONDITION" }\r\n'
    archive.write_bytes(raw)

    assert describe_archive(archive) == {"size": len(raw), "sha256": sha256(raw).hexdigest()}
    assert archive.read_bytes() == raw


def test_archive_db_reads_committed_wal_and_preserves_original_files(tmp_path):
    archive = tmp_path / "evidence.sqlite3"
    with closing(sqlite3.connect(archive)) as writer:
        writer.execute("PRAGMA journal_mode=WAL")
        writer.execute("CREATE TABLE archive (evidence BLOB)")
        writer.execute("INSERT INTO archive VALUES (?)", (b"original\xff",))
        writer.commit()
        files = tuple(sorted(tmp_path.iterdir()))
        before = {p.name: p.read_bytes() for p in files}

        assert read_table(archive, None, limit=1, offset=0) == ["archive"]
        assert read_table(archive, "archive", limit=1, offset=0) == [
            {"evidence": {"base64": "b3JpZ2luYWz/"}},
        ]
        assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before
