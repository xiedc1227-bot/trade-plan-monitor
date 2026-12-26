"""Audit heartbeat and official-close coverage from one existing database, read-only.

Usage: python -m scripts.audit_monitor_continuity --database <path> [--offline-copy]
Exit codes: 0 clear, 1 attention, 2 unknown.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

_SHANGHAI = ZoneInfo("Asia/Shanghai")
_STALE_AFTER = timedelta(seconds=90)
_BUSY_SECONDS = 2.0
_ACTIVE_PLAN_READ_LIMIT = 11
_EXIT_CODES = {"CLEAR": 0, "ATTENTION": 1, "UNKNOWN": 2}


class _Refused(Exception):
    """Carry one fixed reason category."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _sidecars(path: Path) -> set[str]:
    return {
        suffix for suffix in ("-wal", "-shm", "-journal")
        if Path(f"{path}{suffix}").exists()
    }


def _database_uri(database: Path, *, offline_copy: bool) -> tuple[Path, str]:
    """Check the file and its sidecars before SQLite can create or recover anything."""
    if not database.is_file():
        raise _Refused("DATABASE_MISSING")
    path = database.resolve(strict=True)
    with path.open("rb") as stream:
        header = stream.read(100)
    if len(header) < 100 or not header.startswith(b"SQLite format 3\x00"):
        raise _Refused("DATABASE_MALFORMED")
    sidecars = _sidecars(path)
    uri = f"{path.as_uri()}?mode=ro"
    if offline_copy:
        if sidecars:
            raise _Refused("OFFLINE_COPY_HAS_SIDECARS")
        return path, f"{uri}&immutable=1"
    if "-journal" in sidecars:
        raise _Refused("JOURNAL_PENDING")
    required = {"-wal", "-shm"} if header[18:20] == b"\x02\x02" else set()
    if sidecars != required:
        raise _Refused("WAL_SIDECARS_INCONSISTENT")
    return path, uri


def _connect(uri: str) -> sqlite3.Connection:
    connection = sqlite3.connect(
        uri, uri=True, timeout=_BUSY_SECONDS, isolation_level=None,
    )
    try:
        # Even a read-only last connection may otherwise checkpoint and unlink the WAL.
        connection.setconfig(sqlite3.SQLITE_DBCONFIG_NO_CKPT_ON_CLOSE, True)
        connection.execute("PRAGMA query_only = ON")
    except BaseException:
        connection.close()
        raise
    return connection


def _heartbeat(last: datetime | None, now: datetime) -> dict:
    if last is None:
        return {"lastAliveAt": None, "ageSeconds": None, "state": "MISSING"}
    age = now - last
    state = "FUTURE" if age < timedelta(0) else "STALE" if age > _STALE_AFTER else "RECENT"
    return {"lastAliveAt": last.isoformat(), "ageSeconds": age.total_seconds(), "state": state}


def _read(uri: str, now: datetime) -> tuple[dict, dict, int]:
    from sqlalchemy import create_engine, event
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import NullPool

    from trade_plan_monitor.runtime.close_coverage import audit_closes
    from trade_plan_monitor.state.models import PlanVersionStatus, RuntimeLiveness
    from trade_plan_monitor.state.runtime_liveness import liveness_snapshot
    from trade_plan_monitor.state.unit_of_work import SqlAlchemyUnitOfWork

    engine = create_engine("sqlite://", creator=lambda: _connect(uri), poolclass=NullPool)

    @event.listens_for(engine, "begin")
    def _begin(connection) -> None:
        # The driver does not open a transaction for SELECT; hold one snapshot explicitly.
        connection.exec_driver_sql("BEGIN")

    try:
        with SqlAlchemyUnitOfWork(sessionmaker(engine), clock=lambda: now) as work:
            row = work.daily.session.get(RuntimeLiveness, 1)
            snapshot = None if row is None else liveness_snapshot(row)
            heartbeat = _heartbeat(None if snapshot is None else snapshot.last_alive_at, now)
            active, _ = work.plans.list_version_details(
                offset=0, limit=_ACTIVE_PLAN_READ_LIMIT, status=PlanVersionStatus.ACTIVE,
            )
            coverage = {
                symbol: {
                    name: [day.isoformat() for day in days]
                    for name, days in (
                        ("expected", item.expected),
                        ("missing", item.missing),
                        ("incomplete", item.incomplete),
                        ("late", item.late),
                        ("unknownCalendar", item.unknown_calendar),
                    )
                }
                for symbol, item in audit_closes(work, now).items()
            }
            return heartbeat, coverage, len(active)
    finally:
        engine.dispose()


def _classify(heartbeat: dict, coverage: dict, active: int) -> tuple[str, str | None]:
    """Incomplete evidence outranks findings; the findings stay visible in the result."""
    if not coverage:
        return "UNKNOWN", "NO_SUPPORTED_PLANS"
    if active != len(coverage):
        return "UNKNOWN", "UNSUPPORTED_PLANS"
    if any(item["unknownCalendar"] for item in coverage.values()):
        return "UNKNOWN", "CALENDAR_UNKNOWN"
    if any(item[name] for item in coverage.values() for name in ("missing", "incomplete", "late")):
        return "ATTENTION", "CLOSE_GAPS"
    if heartbeat["state"] != "RECENT":
        return "ATTENTION", f"HEARTBEAT_{heartbeat['state']}"
    return "CLEAR", None


def audit_database(database: Path, now: datetime, *, offline_copy: bool = False) -> dict:
    """Return a JSON-safe result; failures become fixed categories without raw detail."""
    try:
        if now.utcoffset() is None:
            raise _Refused("TIME_INVALID")
        now = now.astimezone(_SHANGHAI)
        path, uri = _database_uri(database, offline_copy=offline_copy)
        heartbeat, coverage, active = _read(uri, now)
        if offline_copy and _sidecars(path):
            raise _Refused("OFFLINE_COPY_HAS_SIDECARS")
        status, reason = _classify(heartbeat, coverage, active)
    except Exception as error:
        reason = error.reason if isinstance(error, _Refused) else "READ_FAILED"
        return {"status": "UNKNOWN", "reason": reason, "heartbeat": None, "coverage": {}}
    return {"status": status, "reason": reason, "heartbeat": heartbeat, "coverage": coverage}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only monitor continuity audit")
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument(
        "--offline-copy", action="store_true",
        help="the path is a static copy that no process writes and that has no sidecar files",
    )
    arguments = parser.parse_args(argv)
    result = audit_database(
        arguments.database, datetime.now(_SHANGHAI), offline_copy=arguments.offline_copy,
    )
    print(json.dumps(result, sort_keys=True))
    return _EXIT_CODES[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
