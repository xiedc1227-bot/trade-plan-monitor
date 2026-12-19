"""M0-only SQLite fixture. The two fixture tables model M1 publication, not a migration."""

import json
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from hashlib import sha256
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from trade_plan_monitor.cache.keys import CacheKey, Namespace
from trade_plan_monitor.market_data.models import DailyBar
from trade_plan_monitor.state.database import create_sqlite_engine, upgrade_database
from trade_plan_monitor.state.repositories import MarketHistoryRepository

SYMBOL = "001234.SZ"
START = date(2026, 1, 5)
END = START + timedelta(days=277)
MIDDLE = START + timedelta(days=140)


def daily_bar(day: date, *, close: int = 1020, minute: int = 0) -> DailyBar:
    return DailyBar(
        symbol=SYMBOL,
        trade_date=day,
        open_fen=1000,
        low_fen=950,
        high_fen=1100,
        close_fen=close,
        volume_shares=10_000,
        amount_yuan=Decimal("101000"),
        is_official=True,
        received_at=datetime.combine(day, time(16, minute), ZoneInfo("Asia/Shanghai")),
    )


@pytest.fixture
def market_db(tmp_path):
    engine = create_sqlite_engine(tmp_path / "market.sqlite")
    try:
        upgrade_database(engine)
        with Session(engine) as session, session.begin():
            days = (START + timedelta(days=i) for i in range((END - START).days + 1))
            MarketHistoryRepository(session).upsert_daily_bars(
                [daily_bar(day) for day in days if day.weekday() < 5]
            )
            session.execute(
                text(
                    "CREATE TABLE fixture_head (source INTEGER, published INTEGER, "
                    "dirty INTEGER, digest TEXT, factor INTEGER)"
                )
            )
            session.execute(text("INSERT INTO fixture_head VALUES (1, 0, 1, NULL, 100)"))
            session.execute(
                text("CREATE TABLE fixture_series (digest TEXT PRIMARY KEY, body BLOB)")
            )
        yield engine
    finally:
        engine.dispose()


def capture(engine: Engine) -> tuple[CacheKey, bytes]:
    """Read an authoritative source snapshot and compute outside the transaction."""
    with Session(engine) as session:
        revision, factor = session.execute(text("SELECT source, factor FROM fixture_head")).one()
        bars = MarketHistoryRepository(session).list_daily_bars(SYMBOL, start=START, end=END)
    body = json.dumps(
        {
            "bars": [bar.model_dump(mode="json") for bar in bars],
            "factor": factor,
        },
        sort_keys=True,
    ).encode()
    key = CacheKey(
        Namespace.SERIES,
        SYMBOL,
        revision=revision,
        source="fixture",
        interval="DAILY",
        cutoff=END.isoformat(),
        basis_id="fixture-qfq",
        series_hash=sha256(body).hexdigest(),
    )
    return key, body


def publish(engine: Engine, key: CacheKey, body: bytes) -> bool:
    """A stale capture must not advance the pointer or append a history row."""
    with engine.begin() as connection:
        updated = connection.exec_driver_sql(
            "UPDATE fixture_head SET published=source, dirty=0, digest=? "
            "WHERE source=? AND dirty=1",
            (key.series_hash, key.revision),
        )
        if not updated.rowcount:
            return False
        connection.exec_driver_sql(
            "INSERT INTO fixture_series VALUES (?, ?)", (key.series_hash, body)
        )
    return True


def current(engine: Engine, key: CacheKey) -> bool:
    with engine.connect() as connection:
        return connection.exec_driver_sql(
            "SELECT source, published, dirty, digest FROM fixture_head"
        ).one() == (key.revision, key.revision, 0, key.series_hash)


async def load_body(engine: Engine, key: CacheKey) -> bytes:
    with engine.connect() as connection:
        return connection.exec_driver_sql(
            "SELECT body FROM fixture_series WHERE digest=?", (key.series_hash,)
        ).scalar_one()
